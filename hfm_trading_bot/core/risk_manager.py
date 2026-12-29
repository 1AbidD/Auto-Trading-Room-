"""
risk_manager.py
================
Modul Risk Management + Compliance Guard untuk trading bot Python di MetaTrader 5
(broker HFM / HF Markets).

Komponen:
    - RiskManager     : position sizing, daily drawdown guard, dynamic SL/TP, trailing stop.
    - ComplianceGuard  : mitigasi terhadap Clause 26 "Prohibited Trading" HFM Account
                         Opening Agreement -- mencegah pola opposite-order riskless-profit,
                         trading di sekitar rilis berita besar, dan gap-open ekstrem.

Referensi kepatuhan (ringkasan, bukan nasihat hukum):
    HF Markets (SV) Ltd, Account Opening Agreement, Clause 26 "Prohibited Trading":
    melarang "arbitrage trading", "picking/sniping", dan strategi yang membuka opposite
    orders untuk riskless profit saat volatilitas tinggi / rilis berita / gap harga.
    EA / automated trading sendiri DIIZINKAN (lihat "Trading and Execution Risks", Clause 14).

Author: Quant Trading Architecture
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

from agent_desk.desk.executor import size_volume


# --------------------------------------------------------------------------- #
# Logging setup
# --------------------------------------------------------------------------- #
logger = logging.getLogger("risk_manager")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


# --------------------------------------------------------------------------- #
# Enums & Data classes
# --------------------------------------------------------------------------- #
class TradeDirection(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class BlockReason(str, Enum):
    NONE = "NONE"
    DAILY_DRAWDOWN = "DAILY_DRAWDOWN_LIMIT_REACHED"
    MAX_CONCURRENT_POSITIONS = "MAX_CONCURRENT_POSITIONS_REACHED"
    NEWS_BLACKOUT = "NEWS_TIME_BLACKOUT"
    OPPOSITE_POSITION = "OPPOSITE_POSITION_DETECTED"
    GAP_ANOMALY = "PRICE_GAP_ANOMALY_DETECTED"
    INVALID_SL_DISTANCE = "INVALID_SL_DISTANCE"
    MIN_LOT_EXCEEDS_RISK = "MIN_LOT_EXCEEDS_RISK"


@dataclass
class RiskConfig:
    """Konfigurasi risk management. Jangan hardcode di kode bisnis, load dari config/.env."""
    risk_percent_per_trade: float = 1.0          # % equity per trade
    max_daily_drawdown_percent: float = 3.0      # % equity, batas rugi harian
    max_concurrent_positions: int = 10
    atr_sl_multiplier: float = 1.5
    risk_reward_ratio: float = 3.0
    breakeven_trigger_r: float = 1.0             # pindah SL ke BE saat profit capai 1R
    trailing_step_r: float = 0.5                 # trailing tiap kelipatan 0.5R setelah BE

    # --- SL/TP mode: "ATR" (dinamis, default) atau "FIXED" (jarak tetap dalam points) ---
    sl_tp_mode: str = "ATR"
    fixed_sl_points: float = 500.0   # default setara ~50 "pip" (asumsi 1 pip = 10 points)
    fixed_tp_points: float = 1500.0  # default setara ~100 "pip"

    # --- Compliance guard ---
    news_blackout_buffer_minutes: int = 15       # jeda sebelum & sesudah high-impact news
    max_gap_points: float = 500.0                # ambang gap harga dianggap "abnormal" (points)
    enable_opposite_position_guard: bool = True
    enable_news_blackout: bool = True
    enable_gap_guard: bool = True
    audit_log_path: str = "audit_trail.log"


@dataclass
class SymbolInfoLite:
    """Subset data dari mt5.symbol_info() yang dibutuhkan kalkulasi risk."""
    name: str
    point: float
    trade_tick_value: float
    trade_tick_size: float
    trade_contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float


@dataclass
class OpenPosition:
    ticket: int
    symbol: str
    direction: TradeDirection
    volume: float
    price_open: float
    sl: float
    tp: float
    r_multiple_risk: float  # jarak SL dalam price units, dipakai basis 1R


@dataclass
class NewsEvent:
    name: str
    time_utc: datetime
    impact: str = "high"  # high/medium/low
    symbols: list = field(default_factory=list)  # kosong = semua simbol terpengaruh


# --------------------------------------------------------------------------- #
# Custom Exceptions
# --------------------------------------------------------------------------- #
class RiskManagementError(Exception):
    """Base exception untuk error di layer risk management."""


class TradeBlockedError(RiskManagementError):
    """Dilempar saat sebuah order diblokir oleh guard (drawdown, compliance, dll)."""

    def __init__(self, reason: BlockReason, message: str):
        self.reason = reason
        super().__init__(message)


# --------------------------------------------------------------------------- #
# RiskManager
# --------------------------------------------------------------------------- #
class RiskManager:
    """
    Menghitung position sizing, dynamic SL/TP, dan menjaga batas risiko akun
    (daily drawdown, max concurrent positions).
    """

    def __init__(self, config: RiskConfig):
        self.config = config
        self._equity_start_of_day: Optional[float] = None
        self._current_trading_day: Optional[str] = None

    # ------------------------------------------------------------------ #
    def set_daily_equity_baseline(self, equity: float, as_of: Optional[datetime] = None) -> None:
        """Panggil sekali di awal setiap hari trading untuk menetapkan baseline drawdown."""
        as_of = as_of or datetime.now(timezone.utc)
        day_key = as_of.strftime("%Y-%m-%d")
        if self._current_trading_day != day_key:
            self._current_trading_day = day_key
            self._equity_start_of_day = equity
            logger.info(f"Daily equity baseline diset: {equity:.2f} untuk tanggal {day_key}")

    # ------------------------------------------------------------------ #
    def check_daily_drawdown(self, current_equity: float) -> None:
        """Raise TradeBlockedError kalau daily drawdown limit sudah tercapai."""
        if self._equity_start_of_day is None:
            logger.warning("Baseline equity harian belum diset, drawdown check dilewati.")
            return

        loss_percent = (
            (self._equity_start_of_day - current_equity) / self._equity_start_of_day * 100.0
        )
        if loss_percent >= self.config.max_daily_drawdown_percent:
            raise TradeBlockedError(
                BlockReason.DAILY_DRAWDOWN,
                f"Daily drawdown {loss_percent:.2f}% >= limit "
                f"{self.config.max_daily_drawdown_percent:.2f}%. Trading dihentikan hari ini.",
            )

    # ------------------------------------------------------------------ #
    def check_max_concurrent_positions(self, open_positions: list[OpenPosition]) -> None:
        if len(open_positions) >= self.config.max_concurrent_positions:
            raise TradeBlockedError(
                BlockReason.MAX_CONCURRENT_POSITIONS,
                f"Sudah ada {len(open_positions)} posisi terbuka, "
                f"limit = {self.config.max_concurrent_positions}.",
            )

    # ------------------------------------------------------------------ #
    def calculate_position_size(
        self,
        equity: float,
        sl_distance_price: float,
        symbol_info: SymbolInfoLite,
    ) -> float:
        """
        Hitung lot size berbasis fixed risk percentage.

        Args:
            equity: current account equity.
            sl_distance_price: jarak SL dari entry dalam satuan harga (bukan pips).
            symbol_info: info simbol (tick value, contract size, dsb) dari mt5.symbol_info().

        Returns:
            Volume lot, dibulatkan TURUN ke volume_step broker.

        Raises:
            TradeBlockedError: kalau lot minimum broker saja sudah melebihi batas risiko.
        """
        if sl_distance_price <= 0:
            raise TradeBlockedError(
                BlockReason.INVALID_SL_DISTANCE,
                "Jarak SL harus lebih besar dari 0.",
            )

        risk_amount = equity * (self.config.risk_percent_per_trade / 100.0)

        if min(symbol_info.trade_tick_value, symbol_info.trade_tick_size) <= 0:
            raise RiskManagementError(
                f"trade_tick_value/trade_tick_size tidak valid untuk symbol {symbol_info.name}"
            )

        volume = size_volume(
            equity, self.config.risk_percent_per_trade, sl_distance_price,
            {
                "tick_size": symbol_info.trade_tick_size,
                "tick_value_loss": symbol_info.trade_tick_value,
                "volume_min": symbol_info.volume_min,
                "volume_max": symbol_info.volume_max,
                "volume_step": symbol_info.volume_step,
            },
            lot_cap=symbol_info.volume_max,
        )
        if volume is None:
            raise TradeBlockedError(
                BlockReason.MIN_LOT_EXCEEDS_RISK,
                f"Lot minimum {symbol_info.volume_min} {symbol_info.name} dengan SL {sl_distance_price} "
                f"melebihi batas risiko {risk_amount:.2f}.",
            )

        logger.info(
            f"[{symbol_info.name}] Position sizing: equity={equity:.2f}, "
            f"risk={risk_amount:.2f}, sl_distance={sl_distance_price} -> volume={volume}"
        )
        return volume

    # ------------------------------------------------------------------ #
    def calculate_dynamic_sl_tp(
        self,
        entry_price: float,
        atr_value: float,
        direction: TradeDirection,
        atr_multiplier: Optional[float] = None,
    ) -> tuple[float, float]:
        """
        SL = entry -/+ (ATR * multiplier)
        TP = entry -/+ (SL_distance * risk_reward_ratio)
        """
        mult = atr_multiplier if atr_multiplier is not None else self.config.atr_sl_multiplier
        base_dist = atr_value * mult
        # Minimum safe distance: for crypto (>10000 like BTCUSD) at least 0.25%, for Gold/Forex ATR-based
        min_dist = entry_price * 0.0025 if entry_price > 10000 else max(atr_value * 0.8, 0.50)
        sl_distance = max(base_dist, min_dist)
        tp_distance = sl_distance * self.config.risk_reward_ratio

        if direction == TradeDirection.BUY:
            sl = entry_price - sl_distance
            tp = entry_price + tp_distance
        else:
            sl = entry_price + sl_distance
            tp = entry_price - tp_distance

        logger.info(
            f"Dynamic SL/TP [{direction.value}]: entry={entry_price:.5f}, "
            f"ATR={atr_value:.5f} (mult={mult}x), SL={sl:.5f}, TP={tp:.5f}"
        )
        return round(sl, 5), round(tp, 5)

    # ------------------------------------------------------------------ #
    def calculate_fixed_sl_tp(
        self,
        entry_price: float,
        direction: TradeDirection,
        point: float,
    ) -> tuple[float, float]:
        """
        SL/TP dengan jarak TETAP dalam satuan points (bukan ATR-based).

        Args:
            point: symbol_info.point broker (mis. 0.01 untuk XAUUSD 2-desimal).
                Dipakai untuk konversi fixed_sl_points/fixed_tp_points ke price.
        """
        sl_distance = self.config.fixed_sl_points * point
        tp_distance = self.config.fixed_tp_points * point

        if direction == TradeDirection.BUY:
            sl = entry_price - sl_distance
            tp = entry_price + tp_distance
        else:
            sl = entry_price + sl_distance
            tp = entry_price - tp_distance

        logger.info(
            f"Fixed SL/TP [{direction.value}]: entry={entry_price:.5f}, "
            f"sl_points={self.config.fixed_sl_points}, tp_points={self.config.fixed_tp_points}, "
            f"SL={sl:.5f}, TP={tp:.5f}"
        )
        return round(sl, 5), round(tp, 5)

    # ------------------------------------------------------------------ #
    def determine_sl_tp(
        self,
        entry_price: float,
        atr_value: float,
        direction: TradeDirection,
        point: float,
    ) -> tuple[float, float]:
        """
        Dispatcher: pilih ATR-based atau FIXED-points sesuai config.sl_tp_mode.
        Ini yang dipanggil ExecutionEngine, bukan dua method di atas langsung.
        """
        if self.config.sl_tp_mode == "FIXED":
            return self.calculate_fixed_sl_tp(entry_price, direction, point)
        return self.calculate_dynamic_sl_tp(entry_price, atr_value, direction)

    # ------------------------------------------------------------------ #
    def compute_trailing_stop(
        self,
        position: OpenPosition,
        current_price: float,
        point: float = 0.01,
        digits: int = 2,
    ) -> Optional[float]:
        """
        Step-by-Step Dynamic R-Multiple Profit-Locking Ladder:
          - Initial SL: -1.00R (-Rp 50.000 max risk)
          - Tier 1: Running >= +1.00R (+Rp 50.000) -> SL geser ke +0.40R (+Rp 20.000 terkunci)
          - Tier 2: Running >= +1.40R (+Rp 70.000) -> SL geser ke +1.00R (+Rp 50.000 terkunci)
          - Tier 3: Running >= +2.00R (+Rp 100.000) -> SL geser ke +1.60R (+Rp 80.000 terkunci)
          - Tier 4: Running >= +2.40R (+Rp 120.000) -> SL geser ke +2.00R (+Rp 100.000 terkunci)
          - Final TP Target: +3.00R (+Rp 150.000 profit penuh)
        """
        risk_distance = position.r_multiple_risk
        if risk_distance <= 0:
            return None

        if position.direction == TradeDirection.BUY:
            profit_distance = current_price - position.price_open
        else:
            profit_distance = position.price_open - current_price

        r_multiple = profit_distance / risk_distance
        new_sl = None

        if position.direction == TradeDirection.BUY:
            candidate_sl = None
            if r_multiple >= 2.40:       # Tier 4: Running >= +120rb (+2.40R) -> Kunci +100rb (+2.00R)
                candidate_sl = position.price_open + (2.00 * risk_distance)
            elif r_multiple >= 2.00:     # Tier 3: Running >= +100rb (+2.00R) -> Kunci +80rb (+1.60R)
                candidate_sl = position.price_open + (1.60 * risk_distance)
            elif r_multiple >= 1.40:     # Tier 2: Running >= +70rb (+1.40R)  -> Kunci +50rb (+1.00R)
                candidate_sl = position.price_open + (1.00 * risk_distance)
            elif r_multiple >= 1.00:     # Tier 1: Running >= +50rb (+1.00R)  -> Kunci +20rb (+0.40R)
                candidate_sl = position.price_open + (0.40 * risk_distance)

            if candidate_sl is not None:
                candidate_sl = round(candidate_sl, digits)
                if candidate_sl > position.sl and (candidate_sl - position.sl) >= (point * 0.5):
                    new_sl = candidate_sl

        elif position.direction == TradeDirection.SELL:
            candidate_sl = None
            if r_multiple >= 2.40:       # Tier 4: Running >= +120rb (+2.40R) -> Kunci +100rb (+2.00R)
                candidate_sl = position.price_open - (2.00 * risk_distance)
            elif r_multiple >= 2.00:     # Tier 3: Running >= +100rb (+2.00R) -> Kunci +80rb (+1.60R)
                candidate_sl = position.price_open - (1.60 * risk_distance)
            elif r_multiple >= 1.40:     # Tier 2: Running >= +70rb (+1.40R)  -> Kunci +50rb (+1.00R)
                candidate_sl = position.price_open - (1.00 * risk_distance)
            elif r_multiple >= 1.00:     # Tier 1: Running >= +50rb (+1.00R)  -> Kunci +20rb (+0.40R)
                candidate_sl = position.price_open - (0.40 * risk_distance)

            if candidate_sl is not None:
                candidate_sl = round(candidate_sl, digits)
                if candidate_sl < position.sl and (position.sl - candidate_sl) >= (point * 0.5):
                    new_sl = candidate_sl

        if new_sl is not None:
            logger.info(
                f"Multi-Tier Trailing Stop [ticket={position.ticket} {position.direction.value}]: "
                f"Profit R={r_multiple:.2f} ({profit_distance:.2f} price diff), "
                f"SL digeser {position.sl:.{digits}f} -> {new_sl:.{digits}f} (Lock Profit)"
            )
        return new_sl


# --------------------------------------------------------------------------- #
# ComplianceGuard
# --------------------------------------------------------------------------- #
class ComplianceGuard:
    """
    Mitigasi teknis terhadap Clause 26 "Prohibited Trading" HFM Account Opening
    Agreement. Guard ini TIDAK menjamin kepatuhan hukum penuh -- tetap wajib
    dibaca manual T&C terbaru dari HFM. Guard ini hanya mencegah bot secara
    tidak sengaja (bug atau sinyal AI yang whipsaw) menghasilkan pola yang
    menyerupai abusive trading strategy.
    """

    def __init__(self, config: RiskConfig):
        self.config = config
        self._audit_path = Path(config.audit_log_path)

    # ------------------------------------------------------------------ #
    def check_news_blackout(
        self,
        symbol: str,
        current_time_utc: datetime,
        news_events: list[NewsEvent],
    ) -> None:
        """
        Blokir eksekusi order beberapa menit sebelum & sesudah rilis berita
        high-impact (mis. NFP, FOMC, CPI) untuk symbol terkait.
        """
        if not self.config.enable_news_blackout:
            return

        buffer = timedelta(minutes=self.config.news_blackout_buffer_minutes)

        for event in news_events:
            if event.impact != "high":
                continue
            if event.symbols and symbol not in event.symbols:
                continue

            window_start = event.time_utc - buffer
            window_end = event.time_utc + buffer

            if window_start <= current_time_utc <= window_end:
                raise TradeBlockedError(
                    BlockReason.NEWS_BLACKOUT,
                    f"Blokir order {symbol}: dalam window blackout berita "
                    f"'{event.name}' ({event.time_utc.isoformat()} UTC ± "
                    f"{self.config.news_blackout_buffer_minutes} menit).",
                )

    # ------------------------------------------------------------------ #
    def check_opposite_position(
        self,
        symbol: str,
        new_direction: TradeDirection,
        open_positions: list[OpenPosition],
    ) -> None:
        """
        Cegah bot membuka posisi berlawanan (BUY & SELL) di symbol yang sama
        secara bersamaan -- pola ini menyerupai "opposite orders riskless
        profit" yang dilarang HFM, dan biasanya juga indikasi bug sinyal.
        """
        if not self.config.enable_opposite_position_guard:
            return

        for pos in open_positions:
            if pos.symbol == symbol and pos.direction != new_direction:
                raise TradeBlockedError(
                    BlockReason.OPPOSITE_POSITION,
                    f"Blokir order {new_direction.value} {symbol}: sudah ada posisi "
                    f"{pos.direction.value} terbuka (ticket={pos.ticket}) di symbol yang sama. "
                    f"Membuka posisi berlawanan berisiko masuk kategori 'Prohibited Trading' "
                    f"(Clause 26 HFM Account Opening Agreement).",
                )

    # ------------------------------------------------------------------ #
    def check_gap_anomaly(
        self,
        symbol: str,
        previous_close: float,
        current_price: float,
        point: float,
    ) -> None:
        """
        Deteksi gap harga ekstrem (mis. Senin pagi setelah weekend, atau
        setelah suspensi instrumen). Skip eksekusi otomatis kalau gap
        melampaui ambang batas -- mencegah entry di kondisi harga abnormal
        yang berisiko dianggap 'gap exploitation'.
        """
        if not self.config.enable_gap_guard:
            return
        if point <= 0:
            return

        gap_points = abs(current_price - previous_close) / point
        gap_percent = (abs(current_price - previous_close) / previous_close) * 100.0

        # Penyesuaian ambang batas dinamis untuk crypto (mis. #BTCUSD, #ETHUSD, BTCUSD)
        clean_sym = symbol.upper().lstrip("#")
        is_crypto = clean_sym.startswith(("BTC", "ETH", "SOL", "XRP", "LTC", "DOGE", "BNB", "ADA")) or symbol.startswith("#")

        if is_crypto:
            # Untuk Crypto: gunakan ambang batas persentase (3.5%) agar pergerakan normal Bitcoin tidak memicu false positive
            if gap_percent >= 3.5:
                raise TradeBlockedError(
                    BlockReason.GAP_ANOMALY,
                    f"Blokir order {symbol}: gap harga {gap_percent:.2f}% ({gap_points:.1f} points, >= ambang 3.5%). "
                    f"Kemungkinan gap-open/weekend gap/instrument suspension.",
                )
        else:
            # Untuk Forex & Komoditas (XAUUSD): gunakan ambang batas points dari konfigurasi (default: 500 points)
            if gap_points >= self.config.max_gap_points:
                raise TradeBlockedError(
                    BlockReason.GAP_ANOMALY,
                    f"Blokir order {symbol}: gap harga {gap_points:.1f} points "
                    f"(>= ambang {self.config.max_gap_points}). "
                    f"Kemungkinan gap-open/weekend gap/instrument suspension.",
                )

    # ------------------------------------------------------------------ #
    def audit_log(self, event_type: str, details: dict) -> None:
        """
        Tulis audit trail terstruktur (JSON lines) untuk setiap keputusan AI +
        eksekusi. Berguna sebagai bukti bahwa aktivitas akun adalah strategi
        sistematis yang wajar, bukan exploit, jika broker meminta klarifikasi.
        """
        entry = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "details": details,
        }
        try:
            with self._audit_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, default=str) + "\n")
        except OSError as exc:
            logger.error(f"Gagal menulis audit log: {exc}")


# --------------------------------------------------------------------------- #
# Contoh pemakaian / simulasi manual (jalankan langsung: python risk_manager.py)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    config = RiskConfig(
        risk_percent_per_trade=1.0,
        max_daily_drawdown_percent=3.0,
        max_concurrent_positions=3,
        atr_sl_multiplier=1.5,
        risk_reward_ratio=2.0,
    )
    rm = RiskManager(config)
    guard = ComplianceGuard(config)

    # --- Simulasi position sizing untuk XAUUSD ---
    xauusd_info = SymbolInfoLite(
        name="XAUUSD",
        point=0.01,
        trade_tick_value=1.0,     # contoh nilai, ambil dari mt5.symbol_info() asli
        trade_tick_size=0.01,
        trade_contract_size=100.0,
        volume_min=0.01,
        volume_max=50.0,
        volume_step=0.01,
    )
    equity = 1000.0
    entry_price = 2400.00
    atr_14 = 3.50  # contoh nilai ATR(14) M15

    sl, tp = rm.calculate_dynamic_sl_tp(entry_price, atr_14, TradeDirection.BUY)
    sl_distance = abs(entry_price - sl)
    volume = rm.calculate_position_size(equity, sl_distance, xauusd_info)
    print(f"Entry={entry_price} SL={sl} TP={tp} Volume={volume} lot")

    # --- Simulasi daily drawdown guard ---
    rm.set_daily_equity_baseline(equity)
    try:
        rm.check_daily_drawdown(current_equity=965.0)  # rugi 3.5% -> harus blokir
    except TradeBlockedError as e:
        print(f"BLOCKED: {e.reason.value} - {e}")

    # --- Simulasi opposite-position guard ---
    open_positions = [
        OpenPosition(
            ticket=1001,
            symbol="XAUUSD",
            direction=TradeDirection.BUY,
            volume=0.05,
            price_open=2400.00,
            sl=sl,
            tp=tp,
            r_multiple_risk=sl_distance,
        )
    ]
    try:
        guard.check_opposite_position("XAUUSD", TradeDirection.SELL, open_positions)
    except TradeBlockedError as e:
        print(f"BLOCKED: {e.reason.value} - {e}")

    # --- Simulasi news blackout guard ---
    news = [
        NewsEvent(
            name="NFP Release",
            time_utc=datetime.now(timezone.utc) + timedelta(minutes=5),
            impact="high",
            symbols=["XAUUSD", "EURUSD"],
        )
    ]
    try:
        guard.check_news_blackout("XAUUSD", datetime.now(timezone.utc), news)
    except TradeBlockedError as e:
        print(f"BLOCKED: {e.reason.value} - {e}")

    # --- Simulasi trailing stop ---
    trail_sl = rm.compute_trailing_stop(open_positions[0], current_price=2408.00)
    print(f"Trailing SL suggestion: {trail_sl}")

    # --- Audit log ---
    guard.audit_log(
        "TRADE_SIGNAL_EVALUATED",
        {"symbol": "XAUUSD", "direction": "BUY", "volume": volume, "sl": sl, "tp": tp},
    )
    print("Simulasi selesai. Cek file audit_trail.log untuk audit trail.")