"""
core/execution_engine.py
==========================
ExecutionEngine -- titik integrasi utama tempat RiskManager & ComplianceGuard
BENAR-BENAR dipanggil sebelum order dikirim ke MT5.

Alur eksekusi satu sinyal (execute_signal):
    1. Rate limiter check      -- cegah order flooding (bug/loop tak terduga).
    2. ComplianceGuard checks  -- news blackout, opposite position, gap anomaly.
    3. RiskManager checks      -- daily drawdown limit, max concurrent positions.
    4. RiskManager kalkulasi   -- dynamic SL/TP (ATR-based), position size.
    5. Kirim order ke MT5      -- dengan retry logic untuk requote & trade
                                   context busy, fallback filling mode untuk
                                   invalid fill.
    6. Audit log               -- setiap keputusan (lolos atau diblokir)
                                   dicatat via ComplianceGuard.audit_log().

Trailing stop (update_trailing_stops) dipanggil terpisah oleh MainLoop di
setiap iterasi, memakai RiskManager.compute_trailing_stop().
"""

from __future__ import annotations

import logging
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Deque, List, Optional

from core.account_manager import AccountManager
from core.mt5_connector import HFM_MT5_Connector, SymbolResolution
from core.risk_manager import (
    BlockReason,
    ComplianceGuard,
    NewsEvent,
    OpenPosition,
    RiskManagementError,
    RiskManager,
    TradeBlockedError,
    TradeDirection,
)


logger = logging.getLogger("execution_engine")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #
class ExecutionEngineError(Exception):
    """Base exception untuk error di layer eksekusi."""


class OrderSendError(ExecutionEngineError):
    """Order gagal dikirim / ditolak broker setelah semua retry habis."""


class RateLimitExceededError(ExecutionEngineError):
    """Order flooding terdeteksi -- rate limit per menit terlampaui."""


# --------------------------------------------------------------------------- #
# Data classes
# --------------------------------------------------------------------------- #
@dataclass
class OrderResult:
    success: bool
    ticket: Optional[int]
    retcode: Optional[int]
    retcode_description: str
    volume: float
    price: float
    sl: float
    tp: float
    comment: str


@dataclass
class ExecutionConfig:
    max_orders_per_minute: int = 10
    max_send_retries: int = 3
    retry_backoff_seconds: float = 1.0
    slippage_points: int = 20  # deviation max saat order_send


# --------------------------------------------------------------------------- #
# Simple in-memory rate limiter
# --------------------------------------------------------------------------- #
class _RateLimiter:
    def __init__(self, max_per_minute: int):
        self.max_per_minute = max_per_minute
        self._timestamps: Deque[float] = deque()

    def check_and_record(self) -> None:
        now = time.monotonic()
        window_start = now - 60.0
        while self._timestamps and self._timestamps[0] < window_start:
            self._timestamps.popleft()

        if len(self._timestamps) >= self.max_per_minute:
            raise RateLimitExceededError(
                f"Order rate limit terlampaui: {len(self._timestamps)} order dalam 60 detik "
                f"terakhir (max={self.max_per_minute}). Kemungkinan bug/infinite-loop sinyal. "
                f"Eksekusi diblokir demi keamanan akun."
            )
        self._timestamps.append(now)


# --------------------------------------------------------------------------- #
# ExecutionEngine
# --------------------------------------------------------------------------- #
class ExecutionEngine:
    """
    Menjembatani sinyal AI -> guard RiskManager/ComplianceGuard -> order MT5.
    """

    def __init__(
        self,
        connector: HFM_MT5_Connector,
        account_manager: AccountManager,
        risk_manager: RiskManager,
        compliance_guard: ComplianceGuard,
        magic_number: int = 990101,
        exec_config: Optional[ExecutionConfig] = None,
    ):
        self.connector = connector
        self.account_manager = account_manager
        self.risk_manager = risk_manager
        self.compliance_guard = compliance_guard
        self.magic_number = magic_number
        self.exec_config = exec_config or ExecutionConfig()
        self.mt5 = connector.mt5
        self._rate_limiter = _RateLimiter(self.exec_config.max_orders_per_minute)

    # ------------------------------------------------------------------ #
    def _log(self, message: str, level: int = logging.INFO) -> None:
        self.account_manager.log(message, level=level)

    def _order_send(self, request: dict) -> Any:
        self.account_manager.ensure_demo()
        return self.mt5.order_send(request)

    # ------------------------------------------------------------------ #
    def get_open_positions(self, symbol: str) -> List[OpenPosition]:
        """Ambil posisi terbuka untuk symbol tertentu, dikonversi ke OpenPosition (risk_manager)."""
        resolution = self.connector.resolve_symbol(symbol)
        raw_positions = self.mt5.positions_get(symbol=resolution.resolved)

        if raw_positions is None:
            return []

        order_buy_value = getattr(self.mt5, "ORDER_TYPE_BUY", 0)
        point = getattr(resolution, "point", 0.01) or 0.01

        result = []
        for p in raw_positions:
            direction = TradeDirection.BUY if p.type == order_buy_value else TradeDirection.SELL

            # Hitung initial risk distance yang stabil (tidak terdistorsi saat SL digeser ke profit)
            if p.tp and abs(p.tp - p.price_open) > 0:
                # TP diatur 2R (1:2), jadi initial risk = TP_distance / 2.0
                risk_distance = abs(p.tp - p.price_open) / 2.0
            elif p.sl and ((direction == TradeDirection.BUY and p.sl < p.price_open) or (direction == TradeDirection.SELL and p.sl > p.price_open)):
                # SL masih di zona loss awal
                risk_distance = abs(p.price_open - p.sl)
            else:
                # Fallback ke fixed SL points dari risk config
                risk_distance = self.risk_manager.config.fixed_sl_points * point

            result.append(
                OpenPosition(
                    ticket=p.ticket,
                    symbol=p.symbol,
                    direction=direction,
                    volume=p.volume,
                    price_open=p.price_open,
                    sl=p.sl,
                    tp=p.tp,
                    r_multiple_risk=risk_distance,
                )
            )
        return result

    # ------------------------------------------------------------------ #
    def execute_signal(
        self,
        symbol: str,
        direction: TradeDirection,
        equity: float,
        atr_value: float,
        news_events: Optional[List[NewsEvent]] = None,
        previous_close: Optional[float] = None,
        magic_number: Optional[int] = None,
        comment: Optional[str] = None,
    ) -> OrderResult:
        """
        Jalankan alur lengkap: rate limit -> compliance guard -> risk guard ->
        kalkulasi SL/TP/volume -> kirim order.

        Raises:
            RateLimitExceededError, TradeBlockedError: kalau order diblokir
                sebelum sempat dikirim ke broker.
            OrderSendError: kalau broker menolak order setelah semua retry.
        """
        news_events = news_events or []
        resolution = self.connector.resolve_symbol(symbol)
        open_positions = self.get_open_positions(symbol)

        # --- 1. Rate limiter ---
        self._rate_limiter.check_and_record()

        # --- 2 & 3. Compliance & Risk guards ---
        resolved_symbol = resolution.resolved  # PENTING: posisi terbuka & tick pakai nama resolved (mis. "XAUUSD.m")

        try:
            self.risk_manager.check_daily_drawdown(equity)
            self.risk_manager.check_max_concurrent_positions(open_positions)

            self.compliance_guard.check_opposite_position(resolved_symbol, direction, open_positions)

            now_utc = datetime.now(timezone.utc)
            self.compliance_guard.check_news_blackout(symbol, now_utc, news_events)

            if previous_close is not None:
                tick = self.connector.get_current_tick(symbol)
                current_price = tick.bid
                self.compliance_guard.check_gap_anomaly(
                    resolved_symbol, previous_close, current_price, resolution.point
                )
        except TradeBlockedError as e:
            self._log(f"ORDER DIBLOKIR [{e.reason.value}]: {e}", level=logging.WARNING)
            self.compliance_guard.audit_log(
                "ORDER_BLOCKED",
                {"symbol": resolved_symbol, "direction": direction.value, "reason": e.reason.value, "message": str(e)},
            )
            raise

        # --- 4. Kalkulasi SL/TP & position size ---
        resolution = self.connector.resolve_symbol(symbol, force=True)

        tick = self.connector.get_current_tick(symbol)
        entry_price = tick.ask if direction == TradeDirection.BUY else tick.bid

        sl, tp = self.risk_manager.determine_sl_tp(entry_price, atr_value, direction, resolution.point)
        sl_distance = abs(entry_price - sl)

        try:
            volume = self.risk_manager.calculate_position_size(equity, sl_distance, resolution)
        except TradeBlockedError as e:
            self._log(f"ORDER DIBLOKIR [{e.reason.value}]: {e}", level=logging.WARNING)
            self.compliance_guard.audit_log(
                "ORDER_BLOCKED",
                {"symbol": resolved_symbol, "direction": direction.value, "reason": e.reason.value, "message": str(e)},
            )
            raise
        except RiskManagementError as e:
            self._log(
                f"Gagal hitung position size untuk {resolved_symbol} -- symbol_info dari broker "
                f"kemungkinan belum lengkap: {e}. Order dilewati untuk candle ini, dicoba lagi "
                f"di candle berikutnya.",
                level=logging.ERROR,
            )
            self.compliance_guard.audit_log(
                "ORDER_FAILED",
                {"symbol": resolved_symbol, "direction": direction.value, "reason": "INVALID_SYMBOL_INFO", "message": str(e)},
            )
            raise OrderSendError(f"Gagal hitung position size: {e}") from e

        # --- 5. Kirim order (dengan retry) ---
        target_magic = magic_number if magic_number is not None else self.magic_number
        target_comment = comment if comment is not None else "hfm_bot_auto"
        result = self._send_order_with_retry(
            resolution, direction, volume, entry_price, sl, tp,
            magic_number=target_magic, comment=target_comment
        )

        # --- 6. Audit log ---
        self.compliance_guard.audit_log(
            "ORDER_EXECUTED" if result.success else "ORDER_FAILED",
            {
                "symbol": resolution.resolved,
                "direction": direction.value,
                "volume": result.volume,
                "entry": result.price,
                "sl": result.sl,
                "tp": result.tp,
                "retcode": result.retcode,
                "retcode_description": result.retcode_description,
                "ticket": result.ticket,
                "magic": target_magic,
                "comment": target_comment,
            },
        )

        level = logging.INFO if result.success else logging.ERROR
        self._log(
            f"Order {direction.value} {resolution.resolved} vol={result.volume} "
            f"entry={result.price} sl={result.sl} tp={result.tp} -> "
            f"{'SUKSES' if result.success else 'GAGAL'} (ticket={result.ticket}, "
            f"retcode={result.retcode_description})",
            level=level,
        )

        if not result.success:
            raise OrderSendError(
                f"Order {direction.value} {resolution.resolved} gagal: {result.retcode_description}"
            )

        return result

    # ------------------------------------------------------------------ #
    def _send_order_with_retry(
        self,
        resolution: SymbolResolution,
        direction: TradeDirection,
        volume: float,
        price: float,
        sl: float,
        tp: float,
        magic_number: Optional[int] = None,
        comment: Optional[str] = None,
    ) -> OrderResult:
        """
        Kirim order via mt5.order_send() dengan retry untuk kondisi transient:
            - TRADE_RETCODE_REQUOTE       -> ambil harga terbaru, retry.
            - TRADE_RETCODE_TRADE_CONTEXT_BUSY -> tunggu sebentar, retry.
            - TRADE_RETCODE_INVALID_FILL  -> coba filling mode alternatif.
        """
        retcode_done = getattr(self.mt5, "TRADE_RETCODE_DONE", 10009)
        retcode_requote = getattr(self.mt5, "TRADE_RETCODE_REQUOTE", 10004)
        retcode_context_busy = getattr(self.mt5, "TRADE_RETCODE_TRADE_CONTEXT_BUSY", 10024)
        retcode_invalid_fill = getattr(self.mt5, "TRADE_RETCODE_INVALID_FILL", 10030)

        order_type_buy = getattr(self.mt5, "ORDER_TYPE_BUY", 0)
        order_type_sell = getattr(self.mt5, "ORDER_TYPE_SELL", 1)
        trade_action_deal = getattr(self.mt5, "TRADE_ACTION_DEAL", 1)
        order_time_gtc = getattr(self.mt5, "ORDER_TIME_GTC", 0)

        filling_mode = resolution.supported_filling_mode
        fallback_fillings = [
            getattr(self.mt5, "ORDER_FILLING_IOC", 1),
            getattr(self.mt5, "ORDER_FILLING_FOK", 0),
            getattr(self.mt5, "ORDER_FILLING_RETURN", 2),
        ]

        current_price = price
        last_result = None
        target_magic = magic_number if magic_number is not None else self.magic_number
        target_comment = comment if comment is not None else "hfm_bot_auto"

        for attempt in range(1, self.exec_config.max_send_retries + 1):
            request = {
                "action": trade_action_deal,
                "symbol": resolution.resolved,
                "volume": volume,
                "type": order_type_buy if direction == TradeDirection.BUY else order_type_sell,
                "price": current_price,
                "sl": sl,
                "tp": tp,
                "deviation": self.exec_config.slippage_points,
                "magic": target_magic,
                "comment": target_comment,
                "type_time": order_time_gtc,
                "type_filling": filling_mode,
            }

            send_result = self._order_send(request)
            last_result = send_result

            if send_result is None:
                logger.warning(
                    f"order_send() mengembalikan None (attempt {attempt}). Error: {self.mt5.last_error()}"
                )
                time.sleep(self.exec_config.retry_backoff_seconds * attempt)
                continue

            if send_result.retcode == retcode_done:
                return OrderResult(
                    success=True,
                    ticket=getattr(send_result, "order", None),
                    retcode=send_result.retcode,
                    retcode_description="DONE",
                    volume=volume,
                    price=getattr(send_result, "price", current_price),
                    sl=sl,
                    tp=tp,
                    comment=getattr(send_result, "comment", ""),
                )

            if send_result.retcode == retcode_requote:
                logger.warning(f"REQUOTE (attempt {attempt}), ambil harga terbaru & retry...")
                tick = self.connector.get_current_tick(resolution.requested)
                current_price = tick.ask if direction == TradeDirection.BUY else tick.bid
                time.sleep(self.exec_config.retry_backoff_seconds)
                continue

            if send_result.retcode == retcode_context_busy:
                logger.warning(f"TRADE_CONTEXT_BUSY (attempt {attempt}), tunggu & retry...")
                time.sleep(self.exec_config.retry_backoff_seconds * attempt)
                continue

            if send_result.retcode == retcode_invalid_fill:
                if fallback_fillings:
                    filling_mode = fallback_fillings.pop(0)
                    logger.warning(
                        f"INVALID_FILL (attempt {attempt}), coba filling_mode alternatif={filling_mode}..."
                    )
                    continue
                break  # sudah tidak ada alternatif filling mode lagi

            # Retcode lain yang tidak transient -> berhenti, jangan retry buta
            logger.error(
                f"order_send() gagal dengan retcode={send_result.retcode} "
                f"comment={getattr(send_result, 'comment', '')}. Tidak retry lebih lanjut."
            )
            break

        retcode = getattr(last_result, "retcode", None)
        comment = getattr(last_result, "comment", "unknown error / no response")
        return OrderResult(
            success=False,
            ticket=None,
            retcode=retcode,
            retcode_description=str(comment),
            volume=volume,
            price=current_price,
            sl=sl,
            tp=tp,
            comment=str(comment),
        )

    # ------------------------------------------------------------------ #
    def update_trailing_stops(self, symbol: str) -> List[OrderResult]:
        """
        Cek semua posisi terbuka di symbol ini, hitung trailing stop baru via
        RiskManager, dan kirim modify request (TRADE_ACTION_SLTP) kalau perlu.
        """
        resolution = self.connector.resolve_symbol(symbol)
        positions = self.get_open_positions(symbol)
        results: List[OrderResult] = []

        point = getattr(resolution, "point", 0.01) or 0.01
        digits = getattr(resolution, "digits", 2) or 2

        for pos in positions:
            tick = self.connector.get_current_tick(symbol)
            current_price = tick.bid if pos.direction == TradeDirection.BUY else tick.ask

            new_sl = self.risk_manager.compute_trailing_stop(pos, current_price, point=point, digits=digits)
            if new_sl is None:
                continue

            trade_action_sltp = getattr(self.mt5, "TRADE_ACTION_SLTP", 6)
            request = {
                "action": trade_action_sltp,
                "symbol": resolution.resolved,
                "position": pos.ticket,
                "sl": new_sl,
                "tp": pos.tp,
                "magic": self.magic_number,
            }
            send_result = self._order_send(request)
            retcode_done = getattr(self.mt5, "TRADE_RETCODE_DONE", 10009)

            success = send_result is not None and send_result.retcode == retcode_done
            result = OrderResult(
                success=success,
                ticket=pos.ticket,
                retcode=getattr(send_result, "retcode", None),
                retcode_description="DONE" if success else str(getattr(send_result, "comment", "failed")),
                volume=pos.volume,
                price=current_price,
                sl=new_sl,
                tp=pos.tp,
                comment="trailing_stop_update",
            )
            results.append(result)

            self._log(
                f"Trailing stop ticket={pos.ticket}: SL -> {new_sl:.5f} "
                f"({'OK' if success else 'GAGAL: ' + result.retcode_description})",
                level=logging.INFO if success else logging.WARNING,
            )
            self.compliance_guard.audit_log(
                "TRAILING_STOP_UPDATE",
                {"ticket": pos.ticket, "new_sl": new_sl, "success": success},
            )

        return results

    # ------------------------------------------------------------------ #
    def close_position(self, ticket: int) -> OrderResult:
        """
        Tutup posisi terbuka tertentu berdasarkan nomor tiket (digunakan untuk manual close di dashboard).
        """
        positions = self.mt5.positions_get(ticket=ticket)
        if not positions:
            return OrderResult(
                success=False,
                ticket=ticket,
                retcode=None,
                retcode_description="Posisi tidak ditemukan di MT5",
                volume=0.0,
                price=0.0,
                sl=0.0,
                tp=0.0,
                comment="position_not_found",
            )

        pos = positions[0]
        order_buy_value = getattr(self.mt5, "ORDER_TYPE_BUY", 0)
        order_type_sell = getattr(self.mt5, "ORDER_TYPE_SELL", 1)
        close_type = order_type_sell if pos.type == order_buy_value else order_buy_value

        tick = self.connector.get_current_tick(pos.symbol)
        close_price = tick.bid if pos.type == order_buy_value else tick.ask

        resolution = self.connector.resolve_symbol(pos.symbol)
        filling_mode = resolution.supported_filling_mode
        trade_action_deal = getattr(self.mt5, "TRADE_ACTION_DEAL", 1)
        retcode_done = getattr(self.mt5, "TRADE_RETCODE_DONE", 10009)

        request = {
            "action": trade_action_deal,
            "position": ticket,
            "symbol": pos.symbol,
            "volume": pos.volume,
            "type": close_type,
            "price": close_price,
            "deviation": self.exec_config.slippage_points,
            "magic": getattr(pos, "magic", self.magic_number),
            "comment": "manual_close_dashboard",
            "type_time": getattr(self.mt5, "ORDER_TIME_GTC", 0),
            "type_filling": filling_mode,
        }

        send_result = self._order_send(request)
        success = send_result is not None and getattr(send_result, "retcode", None) == retcode_done

        result = OrderResult(
            success=success,
            ticket=ticket,
            retcode=getattr(send_result, "retcode", None),
            retcode_description="DONE" if success else str(getattr(send_result, "comment", "failed")),
            volume=pos.volume,
            price=getattr(send_result, "price", close_price) if send_result else close_price,
            sl=pos.sl,
            tp=pos.tp,
            comment="manual_close",
        )

        self._log(
            f"Manual close ticket={ticket} {pos.symbol} vol={pos.volume} -> "
            f"{'SUKSES' if success else 'GAGAL: ' + result.retcode_description}",
            level=logging.INFO if success else logging.WARNING,
        )
        self.compliance_guard.audit_log(
            "MANUAL_CLOSE_POSITION",
            {"ticket": ticket, "symbol": pos.symbol, "volume": pos.volume, "success": success},
        )
        return result

    # ------------------------------------------------------------------ #
    def close_all_positions(self, symbol: Optional[str] = None) -> List[OrderResult]:
        """
        Tutup SEMUA posisi terbuka (untuk emergency stop dari dashboard).
        """
        if symbol:
            resolution = self.connector.resolve_symbol(symbol)
            positions = self.mt5.positions_get(symbol=resolution.resolved) or []
        else:
            positions = self.mt5.positions_get() or []

        results: List[OrderResult] = []
        for pos in positions:
            res = self.close_position(pos.ticket)
            results.append(res)

        return results


# --------------------------------------------------------------------------- #
# Simulasi manual dengan mock mt5 (jalankan: python -m core.execution_engine)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from config.config import (
        AccountCredentials as _Creds,
        AppConfig as _AppConfig,
        MT5TerminalConfig as _MT5Cfg,
        TradingConfig as _TradingCfg,
    )
    from core.risk_manager import RiskConfig as _RiskCfg

    mock_config = _AppConfig(
        account_mode="DEMO",
        demo_credentials=_Creds(login=111, password="x", server="HFMarkets-Demo", label="DEMO"),
        mt5_terminal=_MT5Cfg(terminal_path="/fake/terminal64.exe"),
        risk=_RiskCfg(),
        trading=_TradingCfg(),
    )

    mock_mt5 = MagicMock()
    mock_mt5.ACCOUNT_TRADE_MODE_DEMO = 0
    mock_mt5.ACCOUNT_TRADE_MODE_REAL = 2
    mock_mt5.SYMBOL_FILLING_IOC = 2
    mock_mt5.SYMBOL_FILLING_FOK = 1
    mock_mt5.ORDER_FILLING_IOC = 1
    mock_mt5.ORDER_FILLING_FOK = 0
    mock_mt5.ORDER_FILLING_RETURN = 2
    mock_mt5.ORDER_TYPE_BUY = 0
    mock_mt5.ORDER_TYPE_SELL = 1
    mock_mt5.TRADE_ACTION_DEAL = 1
    mock_mt5.TRADE_ACTION_SLTP = 6
    mock_mt5.ORDER_TIME_GTC = 0
    mock_mt5.TRADE_RETCODE_DONE = 10009
    mock_mt5.TRADE_RETCODE_REQUOTE = 10004
    mock_mt5.TRADE_RETCODE_TRADE_CONTEXT_BUSY = 10024
    mock_mt5.TRADE_RETCODE_INVALID_FILL = 10030

    mock_mt5.initialize.return_value = True
    mock_mt5.last_error.return_value = (0, "no error")
    mock_mt5.account_info.return_value = SimpleNamespace(
        login=111, server="HFMarkets-Demo", balance=1000.0, equity=1000.0,
        currency="USD", trade_mode=0,
    )
    mock_mt5.terminal_info.return_value = SimpleNamespace(connected=True)

    def fake_symbol_info(name):
        if name == "XAUUSD.m":
            return SimpleNamespace(
                name="XAUUSD.m", visible=True, point=0.01,
                trade_tick_value=1.0, trade_tick_size=0.01, trade_contract_size=100.0,
                volume_min=0.01, volume_max=50.0, volume_step=0.01,
                filling_mode=2,
            )
        return None

    mock_mt5.symbol_info.side_effect = fake_symbol_info
    mock_mt5.symbol_select.return_value = True
    mock_mt5.symbol_info_tick.return_value = SimpleNamespace(bid=2400.00, ask=2400.20)
    mock_mt5.positions_get.return_value = []

    from core.account_manager import AccountManager
    from core.mt5_connector import HFM_MT5_Connector
    from core.risk_manager import ComplianceGuard, RiskConfig, RiskManager

    account_manager = AccountManager(mock_config, mt5_module=mock_mt5)
    account_manager.connect(mode="DEMO")
    connector = HFM_MT5_Connector(account_manager)
    connector.connect(mode="DEMO")

    risk_config = RiskConfig(audit_log_path="/tmp/audit_trail_test.log")
    risk_manager = RiskManager(risk_config)
    risk_manager.set_daily_equity_baseline(1000.0)
    compliance_guard = ComplianceGuard(risk_config)

    engine = ExecutionEngine(connector, account_manager, risk_manager, compliance_guard)

    print("=== Skenario 1: Order sukses langsung (retcode DONE) ===")
    mock_mt5.order_send.return_value = SimpleNamespace(
        retcode=10009, order=555001, price=2400.20, comment="OK"
    )
    result = engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5)
    print(f"Result: {result}\n")

    print("=== Skenario 2: Requote sekali lalu sukses ===")
    call_count = {"n": 0}

    def order_send_with_requote(request):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return SimpleNamespace(retcode=10004, order=None, price=None, comment="Requote")
        return SimpleNamespace(retcode=10009, order=555002, price=2400.25, comment="OK")

    mock_mt5.order_send.side_effect = order_send_with_requote
    result2 = engine.execute_signal("XAUUSD", TradeDirection.SELL, equity=1000.0, atr_value=3.5)
    print(f"Result (setelah requote retry): {result2}\n")
    mock_mt5.order_send.side_effect = None

    print("=== Skenario 3: Diblokir daily drawdown ===")
    try:
        engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=960.0, atr_value=3.5)  # rugi 4%
    except TradeBlockedError as e:
        print(f"BLOCKED (as expected): {e.reason.value} - {e}\n")

    print("=== Skenario 4: Diblokir opposite position ===")
    mock_mt5.positions_get.return_value = [
        SimpleNamespace(ticket=1, symbol="XAUUSD.m", type=0, volume=0.01,
                         price_open=2400.0, sl=2394.75, tp=2410.5)
    ]
    mock_mt5.order_send.return_value = SimpleNamespace(retcode=10009, order=555003, price=2400.2, comment="OK")
    try:
        engine.execute_signal("XAUUSD", TradeDirection.SELL, equity=1000.0, atr_value=3.5)
    except TradeBlockedError as e:
        print(f"BLOCKED (as expected): {e.reason.value} - {e}\n")

    print("=== Skenario 5: Trailing stop update ===")
    mock_mt5.positions_get.return_value = [
        SimpleNamespace(ticket=1, symbol="XAUUSD.m", type=0, volume=0.01,
                         price_open=2400.0, sl=2394.75, tp=2410.5)
    ]
    mock_mt5.symbol_info_tick.return_value = SimpleNamespace(bid=2409.00, ask=2409.20)
    mock_mt5.order_send.return_value = SimpleNamespace(retcode=10009, order=1, price=2409.0, comment="OK")
    trailing_results = engine.update_trailing_stops("XAUUSD")
    print(f"Trailing results: {trailing_results}\n")

    print("=== Skenario 6: Rate limit exceeded ===")
    mock_mt5.positions_get.return_value = []
    mock_mt5.order_send.return_value = SimpleNamespace(retcode=10009, order=999, price=2400.2, comment="OK")
    small_limit_engine = ExecutionEngine(
        connector, account_manager, risk_manager, compliance_guard,
        exec_config=ExecutionConfig(max_orders_per_minute=2),
    )
    try:
        for i in range(3):
            small_limit_engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5)
    except RateLimitExceededError as e:
        print(f"BLOCKED (as expected): {e}\n")

    connector.shutdown()
    print("Simulasi selesai.")