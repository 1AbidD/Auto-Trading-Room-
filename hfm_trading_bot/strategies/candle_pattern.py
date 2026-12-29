"""
strategies/candle_pattern.py
============================
Strategi Candlestick Reversal Patterns Klasik.
"""

from __future__ import annotations

from typing import List

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class CandlePatternStrategy:
    name = "CANDLE_PATTERN"

    def __init__(self, min_candles: int = 20):
        self.min_candles = min_candles

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        c1 = candles[-3]
        c2 = candles[-2]
        c3 = candles[-1]
        atr = simple_atr(candles, 14)

        body3 = abs(c3.close - c3.open)
        range3 = c3.high - c3.low
        lower_wick3 = min(c3.close, c3.open) - c3.low
        upper_wick3 = c3.high - max(c3.close, c3.open)

        body2 = abs(c2.close - c2.open)
        body1 = abs(c1.close - c1.open)

        if range3 <= 0:
            return StrategySignal(strategy_name=self.name, direction=None, reason="Candle range 0")

        # 1. Bullish Pin Bar / Hammer
        if lower_wick3 >= (body3 * 1.8) and upper_wick3 <= (range3 * 0.3) and lower_wick3 >= (atr * 0.25):
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=f"Candlestick Reversal: Bullish Pin Bar / Hammer (Lower wick {lower_wick3:.2f} >= 1.8x body {body3:.2f})",
                confidence=0.86,
                metadata={"pattern": "BULLISH_PIN_BAR", "atr": atr},
            )

        # 2. Bearish Shooting Star
        if upper_wick3 >= (body3 * 1.8) and lower_wick3 <= (range3 * 0.3) and upper_wick3 >= (atr * 0.25):
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=f"Candlestick Reversal: Bearish Shooting Star (Upper wick {upper_wick3:.2f} >= 1.8x body {body3:.2f})",
                confidence=0.86,
                metadata={"pattern": "BEARISH_SHOOTING_STAR", "atr": atr},
            )

        # 3. Bullish Engulfing
        if c2.close < c2.open and c3.close > c3.open:
            if c3.open <= c2.close + (atr * 0.1) and c3.close >= c2.open and body3 >= body2:
                return StrategySignal(
                    strategy_name=self.name,
                    direction=TradeDirection.BUY,
                    reason=f"Candlestick Reversal: Bullish Engulfing (Green body {body3:.2f} menelan Red body {body2:.2f})",
                    confidence=0.84,
                    metadata={"pattern": "BULLISH_ENGULFING", "atr": atr},
                )

        # 4. Bearish Engulfing
        if c2.close > c2.open and c3.close < c3.open:
            if c3.open >= c2.close - (atr * 0.1) and c3.close <= c2.open and body3 >= body2:
                return StrategySignal(
                    strategy_name=self.name,
                    direction=TradeDirection.SELL,
                    reason=f"Candlestick Reversal: Bearish Engulfing (Red body {body3:.2f} menelan Green body {body2:.2f})",
                    confidence=0.84,
                    metadata={"pattern": "BEARISH_ENGULFING", "atr": atr},
                )

        # 5. Morning Star
        if c1.close < c1.open and body1 >= (atr * 0.4):
            if body2 <= (body1 * 0.5) and c3.close > c3.open:
                if c3.close >= (c1.open + c1.close) / 2.0:
                    return StrategySignal(
                        strategy_name=self.name,
                        direction=TradeDirection.BUY,
                        reason="Candlestick Reversal: Morning Star 3-Bar Pattern terkonfirmasi",
                        confidence=0.88,
                        metadata={"pattern": "MORNING_STAR", "atr": atr},
                    )

        # 6. Evening Star
        if c1.close > c1.open and body1 >= (atr * 0.4):
            if body2 <= (body1 * 0.5) and c3.close < c3.open:
                if c3.close <= (c1.open + c1.close) / 2.0:
                    return StrategySignal(
                        strategy_name=self.name,
                        direction=TradeDirection.SELL,
                        reason="Candlestick Reversal: Evening Star 3-Bar Pattern terkonfirmasi",
                        confidence=0.88,
                        metadata={"pattern": "EVENING_STAR", "atr": atr},
                    )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason="Tidak ada pola candlestick reversal terkonfirmasi",
            metadata={"atr": atr},
        )
