"""
strategies/donchian_breakout.py
===============================
Strategi Donchian Channel Breakout (Turtle Trading System Klasik).
"""

from __future__ import annotations

from typing import List, Tuple

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class DonchianBreakoutStrategy:
    name = "DONCHIAN_BREAKOUT"

    def __init__(self, period: int = 20, min_candles: int = 25):
        self.period = period
        self.min_candles = min_candles

    def _calc_donchian(self, candles: List[Candle]) -> Tuple[float, float, float]:
        window = candles[-(self.period + 1):-1]
        upper = max(c.high for c in window)
        lower = min(c.low for c in window)
        middle = (upper + lower) / 2.0
        return upper, middle, lower

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        upper, middle, lower = self._calc_donchian(candles)
        current = candles[-1]
        prev = candles[-2]
        current_close = current.close
        atr = simple_atr(candles, 14)

        # 1. Bullish Breakout
        if current_close > upper and prev.close <= upper:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=(
                    f"Donchian 20-Period Breakout: Close {current_close:.2f} menembus di atas "
                    f"Upper Channel {upper:.2f} (Channel: {lower:.2f} - {upper:.2f})"
                ),
                confidence=0.80,
                metadata={"pattern": "BULLISH_DONCHIAN_BREAKOUT", "upper": upper, "lower": lower, "middle": middle, "atr": atr},
            )

        # 2. Bearish Breakdown
        if current_close < lower and prev.close >= lower:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=(
                    f"Donchian 20-Period Breakdown: Close {current_close:.2f} menembus di bawah "
                    f"Lower Channel {lower:.2f} (Channel: {lower:.2f} - {upper:.2f})"
                ),
                confidence=0.80,
                metadata={"pattern": "BEARISH_DONCHIAN_BREAKDOWN", "upper": upper, "lower": lower, "middle": middle, "atr": atr},
            )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Harga di dalam Donchian Channel ({lower:.2f} - {upper:.2f}), Close={current_close:.2f}",
            metadata={"upper": upper, "middle": middle, "lower": lower, "atr": atr},
        )
