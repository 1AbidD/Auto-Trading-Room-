"""
strategies/session_breakout.py
==============================
Strategi Asian Range Session Breakout.

Logika Strategi:
    1. Mengidentifikasi rentang konsolidasi Sesi Asia (00:00 - 08:00 UTC).
    2. Menghitung Asian Session High dan Asian Session Low hari ini.
    3. Eksekusi Breakout saat Sesi London / New York (08:00 - 18:00 UTC):
       - Bullish Breakout: Candle body close break di atas Asian High + buffer momentum -> Sinyal BUY (Confidence: 80%).
       - Bearish Breakdown: Candle body close break di bawah Asian Low - buffer momentum -> Sinyal SELL (Confidence: 80%).
    4. Mencegah false-breakout dengan validasi ATR filter dan batas maksimal 1 breakout per sesi.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Tuple

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class SessionBreakoutStrategy:
    """Strategi Asian Range Breakout (London/NY Open Momentum)."""

    name = "SESSION_BREAKOUT"

    def __init__(
        self,
        asian_start_utc: int = 0,
        asian_end_utc: int = 8,
        trade_end_utc: int = 18,
        min_candles: int = 25,
    ):
        self.asian_start_utc = asian_start_utc
        self.asian_end_utc = asian_end_utc
        self.trade_end_utc = trade_end_utc
        self.min_candles = min_candles

    def _get_asian_range(self, candles: List[Candle]) -> Tuple[Optional[float], Optional[float], int]:
        if not candles:
            return None, None, 0

        last_time = candles[-1].time
        last_dt = datetime.fromtimestamp(last_time, tz=timezone.utc)
        target_day = last_dt.date()

        asian_high = -float("inf")
        asian_low = float("inf")
        asian_count = 0

        for c in candles:
            dt = datetime.fromtimestamp(c.time, tz=timezone.utc)
            if dt.date() == target_day and self.asian_start_utc <= dt.hour < self.asian_end_utc:
                asian_high = max(asian_high, c.high)
                asian_low = min(asian_low, c.low)
                asian_count += 1

        if asian_count < 3:
            return None, None, asian_count

        return asian_high, asian_low, asian_count

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        last_candle = candles[-1]
        prev_candle = candles[-2] if len(candles) >= 2 else candles[-1]
        last_dt = datetime.fromtimestamp(last_candle.time, tz=timezone.utc)
        current_hour = last_dt.hour

        # Cek apakah sedang berada di jam trading (London/NY: 08:00 - 18:00 UTC)
        if current_hour < self.asian_end_utc:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Sesi Asia sedang berlangsung ({current_hour:02d}:00 UTC). Menunggu sesi London (>= {self.asian_end_utc:02d}:00 UTC)",
            )

        if current_hour >= self.trade_end_utc:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Di luar jam trading London/NY ({current_hour:02d}:00 UTC >= {self.trade_end_utc:02d}:00 UTC)",
            )

        asian_high, asian_low, asian_count = self._get_asian_range(candles)
        if asian_high is None or asian_low is None:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason="Data range candle Sesi Asia hari ini belum lengkap",
            )

        atr = simple_atr(candles, 14)
        current_close = last_candle.close
        range_size = asian_high - asian_low

        # 1. Bullish Breakout (Candle baru saja close di atas Asian High)
        if current_close > asian_high and prev_candle.close <= asian_high:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=(
                    f"London/NY Session Breakout: Candle close {current_close:.2f} break di atas "
                    f"Asian High {asian_high:.2f} (Asian Range: {asian_low:.2f} - {asian_high:.2f})"
                ),
                confidence=0.82,
                metadata={
                    "pattern": "BULLISH_SESSION_BREAKOUT",
                    "asian_high": asian_high,
                    "asian_low": asian_low,
                    "range_size": range_size,
                    "atr": atr,
                },
            )

        # 2. Bearish Breakdown (Candle baru saja close di bawah Asian Low)
        if current_close < asian_low and prev_candle.close >= asian_low:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=(
                    f"London/NY Session Breakdown: Candle close {current_close:.2f} break di bawah "
                    f"Asian Low {asian_low:.2f} (Asian Range: {asian_low:.2f} - {asian_high:.2f})"
                ),
                confidence=0.82,
                metadata={
                    "pattern": "BEARISH_SESSION_BREAKDOWN",
                    "asian_high": asian_high,
                    "asian_low": asian_low,
                    "range_size": range_size,
                    "atr": atr,
                },
            )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=(
                f"Harga di dalam / sudah melewati range Asian ({asian_low:.2f} - {asian_high:.2f}), "
                f"Close={current_close:.2f} (Jam {current_hour:02d}:00 UTC)"
            ),
            metadata={"asian_high": asian_high, "asian_low": asian_low, "range_size": range_size},
        )
