"""
historical_backtest.py
======================
Historical Multi-Strategy Backtest Batch Simulator.

Fitur:
    1. Mengambil data candle historis M1/M5/M15/H1 dari MetaTrader 5 (ratusan hingga puluhan ribu bar).
    2. Mensimulasikan evaluasi 17 strategi trading secara berurutan di setiap bar masa lalu.
    3. Mensimulasikan manajemen risiko realistis:
       - Fixed 500 / 1000 point (1:2 Risk/Reward).
       - 3-Tier Profit-Locking Trailing Stop (+250->+50, +500->+250, +780->+400).
       - Intrabar high/low evaluation untuk deteksi TP/SL tanpa bias lookahead.
    4. Menyajikan laporan statistik lengkap performa tiap strategi (Win Rate %, Profit Factor, PnL).
    5. Menyimpan seluruh snapshot kondisi market saat entry ke CSV sebagai dataset pelatihan Fase 2.
"""

from __future__ import annotations

import argparse
import logging
import math
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import MetaTrader5 as mt5

from config.config import load_config
from core.account_manager import AccountManager
from core.feature_engine import FeatureSnapshot
from core.mt5_connector import Candle, HFM_MT5_Connector
from core.risk_manager import TradeDirection
from strategies import (
    BollingerMeanReversionStrategy,
    CandlePatternStrategy,
    DivergenceStrategy,
    DonchianBreakoutStrategy,
    DXYCorrelationStrategy,
    ElliottWaveStrategy,
    FibonacciRetraceStrategy,
    FVGStrategy,
    IchimokuCloudStrategy,
    ICTKillZoneStrategy,
    LiquidityStrategy,
    MarketStructureStrategy,
    OrderBlockStrategy,
    PremiumDiscountStrategy,
    SessionBreakoutStrategy,
    SNRStrategy,
    STRATEGY_MAGIC_NUMBERS,
    StrategyProvider,
    StrategySignal,
    simple_atr,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("backtest_simulator")


@dataclass
class SimulatedPosition:
    ticket: int
    strategy_name: str
    symbol: str
    direction: TradeDirection
    entry_time: int
    entry_price: float
    initial_sl: float
    initial_tp: float
    current_sl: float
    point: float
    initial_risk_dist: float
    trailing_tier: int = 0
    exit_time: Optional[int] = None
    exit_price: Optional[float] = None
    outcome: str = "OPEN"  # WIN, LOSS, BREAKEVEN
    profit_points: float = 0.0
    profit_money: float = 0.0
    duration_bars: int = 0
    snapshot: Optional[Dict[str, float]] = None


def compute_indicators(candles: List[Candle]) -> Tuple[List[float], List[float], List[float], List[float], List[float]]:
    """Menghitung EMA9, EMA21, EMA50, RSI14, ATR14 untuk seluruh bar."""
    n = len(candles)
    closes = [c.close for c in candles]
    highs = [c.high for c in candles]
    lows = [c.low for c in candles]

    # EMA Helper
    def calc_ema_series(data: List[float], span: int) -> List[float]:
        alpha = 2.0 / (span + 1.0)
        ema = [data[0]]
        for val in data[1:]:
            ema.append(alpha * val + (1.0 - alpha) * ema[-1])
        return ema

    ema9 = calc_ema_series(closes, 9)
    ema21 = calc_ema_series(closes, 21)
    ema50 = calc_ema_series(closes, 50)

    # ATR 14
    atr14 = [0.0] * n
    tr_list = []
    for i in range(n):
        if i == 0:
            tr = highs[0] - lows[0]
        else:
            tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        tr_list.append(tr)

    for i in range(14, n):
        atr14[i] = sum(tr_list[i - 14:i]) / 14.0

    # RSI 14
    rsi14 = [50.0] * n
    deltas = [closes[i] - closes[i - 1] for i in range(1, n)]
    gains = [max(0.0, d) for d in deltas]
    losses = [max(0.0, -d) for d in deltas]

    if len(deltas) >= 14:
        avg_gain = sum(gains[:14]) / 14.0
        avg_loss = sum(losses[:14]) / 14.0
        first_rs = avg_gain / avg_loss if avg_loss > 0 else 100.0
        rsi14[14] = 100.0 - (100.0 / (1.0 + first_rs))

        for i in range(14, len(deltas)):
            avg_gain = (avg_gain * 13.0 + gains[i]) / 14.0
            avg_loss = (avg_loss * 13.0 + losses[i]) / 14.0
            rs = avg_gain / avg_loss if avg_loss > 0 else 100.0
            rsi14[i + 1] = 100.0 - (100.0 / (1.0 + rs))

    return ema9, ema21, ema50, rsi14, atr14


class HistoricalBacktestSimulator:
    """Simulator Backtesting Multi-Strategi Berkecepatan Tinggi."""

    def __init__(
        self,
        symbol: str = "XAUUSD",
        timeframe_str: str = "M5",
        candles_count: int = 5000,
        fixed_sl_points: float = 500.0,
        fixed_tp_points: float = 1000.0,
        lot_size: float = 0.01,
        max_positions_per_strategy: int = 2,
    ):
        self.symbol = symbol
        self.timeframe_str = timeframe_str
        self.candles_count = candles_count
        self.fixed_sl_points = fixed_sl_points
        self.fixed_tp_points = fixed_tp_points
        self.lot_size = lot_size
        self.max_positions_per_strategy = max_positions_per_strategy

        # Inisialisasi 16 strategi teknikal
        self.strategies: Dict[str, StrategyProvider] = {
            "SNR": SNRStrategy(),
            "FVG": FVGStrategy(),
            "ORDER_BLOCK": OrderBlockStrategy(),
            "LIQUIDITY": LiquidityStrategy(),
            "ELLIOTT_WAVE": ElliottWaveStrategy(),
            "BOS_CHOCH": MarketStructureStrategy(),
            "DIVERGENCE": DivergenceStrategy(),
            "SESSION_BREAKOUT": SessionBreakoutStrategy(),
            "DXY_CORRELATION": DXYCorrelationStrategy(),
            "BB_MEAN_REVERSION": BollingerMeanReversionStrategy(),
            "PREMIUM_DISCOUNT": PremiumDiscountStrategy(),
            "FIBONACCI_RETRACE": FibonacciRetraceStrategy(),
            "ICT_KILLZONE": ICTKillZoneStrategy(),
            "CANDLE_PATTERN": CandlePatternStrategy(),
            "DONCHIAN_BREAKOUT": DonchianBreakoutStrategy(),
            "ICHIMOKU_CLOUD": IchimokuCloudStrategy(),
        }

        self.closed_trades: List[SimulatedPosition] = []

    def fetch_historical_candles(self) -> Tuple[List[Candle], float, int]:
        """Mengambil data candle historis nyata dari MT5."""
        if not mt5.initialize():
            logger.warning("MT5 initialize gagal, mencoba fallback akun default...")

        tf_map = {
            "M1": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
            "M30": mt5.TIMEFRAME_M30,
            "H1": mt5.TIMEFRAME_H1,
            "H4": mt5.TIMEFRAME_H4,
            "D1": mt5.TIMEFRAME_D1,
        }
        tf_enum = tf_map.get(self.timeframe_str, mt5.TIMEFRAME_M5)

        # Cek symbol resolution
        sym_info = mt5.symbol_info(self.symbol)
        active_sym = self.symbol
        if sym_info is None:
            for alt in [self.symbol + ".m", self.symbol + "m", "#" + self.symbol, self.symbol.lstrip("#")]:
                si = mt5.symbol_info(alt)
                if si is not None:
                    active_sym = alt
                    sym_info = si
                    break

        if sym_info is None:
            raise RuntimeError(f"Symbol {self.symbol} tidak ditemukan di broker MT5!")

        point = sym_info.point
        digits = sym_info.digits

        logger.info(f"Mengunduh {self.candles_count} bar candle {self.timeframe_str} untuk {active_sym}...")
        rates = mt5.copy_rates_from_pos(active_sym, tf_enum, 0, self.candles_count)
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"Gagal mengunduh rates historis untuk {active_sym}")

        candles: List[Candle] = []
        for r in rates:
            c = Candle(
                time=int(r["time"]),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                tick_volume=int(r["tick_volume"]),
                spread=int(r["spread"]),
                real_volume=int(r["real_volume"]),
            )
            candles.append(c)

        logger.info(f"Berhasil memuat {len(candles)} candle historis ({datetime.fromtimestamp(candles[0].time, tz=timezone.utc):%Y-%m-%d} s/d {datetime.fromtimestamp(candles[-1].time, tz=timezone.utc):%Y-%m-%d}).")
        return candles, point, digits

    def run(self, output_path: Optional[str] = None) -> None:
        """Menjalankan simulasi historical backtest secara penuh."""
        candles, point, digits = self.fetch_historical_candles()
        n = len(candles)
        if n < 60:
            logger.error("Data candle tidak mencukupi untuk backtest (minimal 60 bar).")
            return

        ema9, ema21, ema50, rsi14, atr14 = compute_indicators(candles)

        open_positions: List[SimulatedPosition] = []
        ticket_seq = 100000

        start_time = time.time()
        logger.info("Memulai simulasi candle demi candle...")

        # Evaluasi mulai dari candle ke-50 agar indikator dan pivot siap
        for i in range(50, n - 1):
            current_bar = candles[i]
            next_bar = candles[i + 1]
            current_close = current_bar.close

            # --------------------------------------------------------- #
            # 1. Update Posisi yang Sedang Berjalan (Trailing Stop & TP/SL)
            # --------------------------------------------------------- #
            active_positions = []
            for pos in open_positions:
                pos.duration_bars += 1

                # Evaluasi 3-Tier Trailing Stop
                if pos.direction == TradeDirection.BUY:
                    running_profit_dist = next_bar.high - pos.entry_price
                    r_multiple = running_profit_dist / pos.initial_risk_dist if pos.initial_risk_dist > 0 else 0.0

                    if r_multiple >= 1.56 and pos.trailing_tier < 3:
                        candidate_sl = pos.entry_price + (0.80 * pos.initial_risk_dist)
                        if candidate_sl > pos.current_sl:
                            pos.current_sl = round(candidate_sl, digits)
                            pos.trailing_tier = 3
                    elif r_multiple >= 1.00 and pos.trailing_tier < 2:
                        candidate_sl = pos.entry_price + (0.50 * pos.initial_risk_dist)
                        if candidate_sl > pos.current_sl:
                            pos.current_sl = round(candidate_sl, digits)
                            pos.trailing_tier = 2
                    elif r_multiple >= 0.50 and pos.trailing_tier < 1:
                        candidate_sl = pos.entry_price + (0.10 * pos.initial_risk_dist)
                        if candidate_sl > pos.current_sl:
                            pos.current_sl = round(candidate_sl, digits)
                            pos.trailing_tier = 1

                    # Cek Hit TP atau Hit SL di bar ini
                    if next_bar.high >= pos.initial_tp:
                        pos.exit_time = next_bar.time
                        pos.exit_price = pos.initial_tp
                        pos.outcome = "WIN"
                        pos.profit_points = (pos.exit_price - pos.entry_price) / point
                        pos.profit_money = pos.profit_points * point * self.lot_size * 100.0  # standard FX/Gold lot estimate
                        self.closed_trades.append(pos)
                    elif next_bar.low <= pos.current_sl:
                        pos.exit_time = next_bar.time
                        pos.exit_price = pos.current_sl
                        diff_pts = (pos.exit_price - pos.entry_price) / point
                        pos.profit_points = diff_pts
                        pos.profit_money = diff_pts * point * self.lot_size * 100.0
                        pos.outcome = "WIN" if diff_pts > 20 else ("BREAKEVEN" if diff_pts >= -20 else "LOSS")
                        self.closed_trades.append(pos)
                    else:
                        active_positions.append(pos)

                elif pos.direction == TradeDirection.SELL:
                    running_profit_dist = pos.entry_price - next_bar.low
                    r_multiple = running_profit_dist / pos.initial_risk_dist if pos.initial_risk_dist > 0 else 0.0

                    if r_multiple >= 1.56 and pos.trailing_tier < 3:
                        candidate_sl = pos.entry_price - (0.80 * pos.initial_risk_dist)
                        if candidate_sl < pos.current_sl:
                            pos.current_sl = round(candidate_sl, digits)
                            pos.trailing_tier = 3
                    elif r_multiple >= 1.00 and pos.trailing_tier < 2:
                        candidate_sl = pos.entry_price - (0.50 * pos.initial_risk_dist)
                        if candidate_sl < pos.current_sl:
                            pos.current_sl = round(candidate_sl, digits)
                            pos.trailing_tier = 2
                    elif r_multiple >= 0.50 and pos.trailing_tier < 1:
                        candidate_sl = pos.entry_price - (0.10 * pos.initial_risk_dist)
                        if candidate_sl < pos.current_sl:
                            pos.current_sl = round(candidate_sl, digits)
                            pos.trailing_tier = 1

                    if next_bar.low <= pos.initial_tp:
                        pos.exit_time = next_bar.time
                        pos.exit_price = pos.initial_tp
                        pos.outcome = "WIN"
                        pos.profit_points = (pos.entry_price - pos.exit_price) / point
                        pos.profit_money = pos.profit_points * point * self.lot_size * 100.0
                        self.closed_trades.append(pos)
                    elif next_bar.high >= pos.current_sl:
                        pos.exit_time = next_bar.time
                        pos.exit_price = pos.current_sl
                        diff_pts = (pos.entry_price - pos.exit_price) / point
                        pos.profit_points = diff_pts
                        pos.profit_money = diff_pts * point * self.lot_size * 100.0
                        pos.outcome = "WIN" if diff_pts > 20 else ("BREAKEVEN" if diff_pts >= -20 else "LOSS")
                        self.closed_trades.append(pos)
                    else:
                        active_positions.append(pos)

            open_positions = active_positions

            # --------------------------------------------------------- #
            # 2. Evaluasi Sinyal Strategi di Bar Saat Ini (Candle Close)
            # --------------------------------------------------------- #
            history_slice = candles[: i + 1]
            strat_counts = {s: 0 for s in self.strategies}
            for p in open_positions:
                strat_counts[p.strategy_name] = strat_counts.get(p.strategy_name, 0) + 1

            for strat_name, strat_obj in self.strategies.items():
                if strat_counts.get(strat_name, 0) >= self.max_positions_per_strategy:
                    continue

                try:
                    sig = strat_obj.generate_signal(history_slice, self.symbol)
                except Exception:
                    continue

                if sig.direction is None:
                    continue

                # Cek Clause 26 HFM (Hindari hedging berlawanan)
                has_opposite = any(p.direction != sig.direction for p in open_positions)
                if has_opposite:
                    continue

                # Buka Simulasi Posisi
                entry_p = current_close
                sl_dist = self.fixed_sl_points * point
                tp_dist = self.fixed_tp_points * point

                if sig.direction == TradeDirection.BUY:
                    sl_val = round(entry_p - sl_dist, digits)
                    tp_val = round(entry_p + tp_dist, digits)
                else:
                    sl_val = round(entry_p + sl_dist, digits)
                    tp_val = round(entry_p - tp_dist, digits)

                snapshot_data = {
                    "rsi": rsi14[i],
                    "atr": atr14[i],
                    "ema_fast": ema9[i],
                    "ema_slow": ema21[i],
                    "ema_trend": ema50[i],
                    "close": current_close,
                }

                ticket_seq += 1
                pos = SimulatedPosition(
                    ticket=ticket_seq,
                    strategy_name=strat_name,
                    symbol=self.symbol,
                    direction=sig.direction,
                    entry_time=current_bar.time,
                    entry_price=entry_p,
                    initial_sl=sl_val,
                    initial_tp=tp_val,
                    current_sl=sl_val,
                    point=point,
                    initial_risk_dist=sl_dist,
                    snapshot=snapshot_data,
                )
                open_positions.append(pos)
                strat_counts[strat_name] += 1

        elapsed = time.time() - start_time
        logger.info(f"Simulasi selesai dalam {elapsed:.2f} detik! Menganalisis hasil...")
        self.print_report()
        self.export_to_csv(output_path=output_path)

    def print_report(self) -> None:
        """Mencetak laporan ASCII komprehensif performa strategi."""
        total_trades = len(self.closed_trades)
        if total_trades == 0:
            print("\n[!] Tidak ada transaksi yang tereksekusi selama periode simulasi ini.")
            return

        wins = [t for t in self.closed_trades if t.outcome == "WIN"]
        losses = [t for t in self.closed_trades if t.outcome == "LOSS"]
        bes = [t for t in self.closed_trades if t.outcome == "BREAKEVEN"]

        total_profit_pts = sum(t.profit_points for t in self.closed_trades)
        total_profit_money = sum(t.profit_money for t in self.closed_trades)

        gross_win_money = sum(t.profit_money for t in wins)
        gross_loss_money = abs(sum(t.profit_money for t in losses))
        profit_factor = (gross_win_money / gross_loss_money) if gross_loss_money > 0 else 999.0
        overall_wr = (len(wins) / total_trades) * 100.0

        print("\n" + "=" * 95)
        print(f"       HASIL SIMULASI HISTORICAL BACKTEST ({self.symbol} {self.timeframe_str})       ")
        print("=" * 95)
        print(f"Total Bar Disimulasikan : {self.candles_count} candle")
        print(f"Total Posisi Selesai    : {total_trades} trade (Wins: {len(wins)}, Losses: {len(losses)}, BE: {len(bes)})")
        print(f"Overall Win Rate        : {overall_wr:.1f}%")
        print(f"Profit Factor           : {profit_factor:.2f}")
        print(f"Total Net Points        : {total_profit_pts:+.0f} points")
        print(f"Total Net Profit (Est)  : ${total_profit_money:+,.2f}")
        print("-" * 95)
        print(f"{'STRATEGY':<20} | {'TRADES':<7} | {'WINS':<5} | {'LOSS':<5} | {'WIN RATE':<9} | {'NET PTS':<10} | {'PROFIT ($)':<12} | {'PF':<5}")
        print("-" * 95)

        # Breakdown per strategi
        strat_names = sorted(list(self.strategies.keys()))
        for s in strat_names:
            st = [t for t in self.closed_trades if t.strategy_name == s]
            if not st:
                print(f"{s:<20} | {0:<7} | {0:<5} | {0:<5} | {'-':<9} | {'0':<10} | {'$0.00':<12} | {'-':<5}")
                continue

            s_wins = [t for t in st if t.outcome == "WIN"]
            s_losses = [t for t in st if t.outcome == "LOSS"]
            s_wr = (len(s_wins) / len(st)) * 100.0 if len(st) > 0 else 0.0
            s_pts = sum(t.profit_points for t in st)
            s_money = sum(t.profit_money for t in st)
            s_gwin = sum(t.profit_money for t in s_wins)
            s_gloss = abs(sum(t.profit_money for t in s_losses))
            s_pf = (s_gwin / s_gloss) if s_gloss > 0 else (999.0 if s_gwin > 0 else 0.0)

            print(
                f"{s:<20} | {len(st):<7} | {len(s_wins):<5} | {len(s_losses):<5} | "
                f"{s_wr:6.1f}%   | {s_pts:+9.0f} | ${s_money:+10.2f} | {s_pf:4.2f}"
            )

        print("=" * 95)

    def export_to_csv(self, output_path: Optional[str] = None) -> None:
        """Menyimpan data hasil simulasi lengkap dengan fitur pasar ke CSV untuk Fase 2."""
        if not self.closed_trades:
            return

        clean_sym = self.symbol.replace("#", "")
        if output_path is None:
            output_path = f"ml_pipeline/data/trade_outcomes_backtest_{clean_sym}_{self.timeframe_str}.csv"

        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)

        lines = [
            "ticket,symbol,direction,entry_time,entry_price,exit_time,exit_price,sl,tp,outcome,profit_points,profit_money,strategy_name,rsi,atr,ema_fast,ema_slow,ema_trend\n"
        ]

        for t in self.closed_trades:
            snap = t.snapshot or {}
            line = (
                f"{t.ticket},{t.symbol},{t.direction.value},{t.entry_time},{t.entry_price:.5f},"
                f"{t.exit_time or 0},{t.exit_price or 0.0:.5f},{t.initial_sl:.5f},{t.initial_tp:.5f},"
                f"{t.outcome},{t.profit_points:.1f},{t.profit_money:.2f},{t.strategy_name},"
                f"{snap.get('rsi', 50.0):.2f},{snap.get('atr', 1.0):.4f},{snap.get('ema_fast', 0.0):.4f},"
                f"{snap.get('ema_slow', 0.0):.4f},{snap.get('ema_trend', 0.0):.4f}\n"
            )
            lines.append(line)

        p.write_text("".join(lines), encoding="utf-8")
        logger.info(f"Dataset hasil simulasi ({len(self.closed_trades)} baris) berhasil disimpan ke: {p.resolve()}")


def main():
    parser = argparse.ArgumentParser(description="Historical Multi-Strategy Backtest Batch Simulator")
    parser.add_argument("--symbol", default="XAUUSD", help="Symbol trading (default: XAUUSD)")
    parser.add_argument("--timeframe", default="M5", help="Timeframe (default: M5)")
    parser.add_argument("--candles", type=int, default=5000, help="Jumlah bar candle historis (default: 5000)")
    parser.add_argument("--sl-points", type=float, default=500.0, help="Fixed SL Points (default: 500)")
    parser.add_argument("--tp-points", type=float, default=1000.0, help="Fixed TP Points (default: 1000)")
    parser.add_argument("--lot", type=float, default=0.01, help="Lot size simulasi (default: 0.01)")
    parser.add_argument("--output", default=None, help="Custom output CSV file path")
    args = parser.parse_args()

    simulator = HistoricalBacktestSimulator(
        symbol=args.symbol,
        timeframe_str=args.timeframe,
        candles_count=args.candles,
        fixed_sl_points=args.sl_points,
        fixed_tp_points=args.tp_points,
        lot_size=args.lot,
    )
    simulator.run(output_path=args.output)


if __name__ == "__main__":
    main()
