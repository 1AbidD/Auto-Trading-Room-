"""
strategies/fibonacci_retrace.py
===============================
Strategi Fibonacci Golden Pocket Retracement (61.8% - 78.6%).
"""

from __future__ import annotations

from typing import List

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class FibonacciRetraceStrategy:
    name = "FIBONACCI_RETRACE"

    def __init__(self, swing_window: int = 3, min_candles: int = 30):
        self.swing_window = swing_window
        self.min_candles = min_candles

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        n = len(candles)
        w = self.swing_window
        lows = [c.low for c in candles]
        highs = [c.high for c in candles]

        swing_lows = []
        swing_highs = []
        for i in range(w, n - w):
            if all(lows[j] >= lows[i] for j in range(i - w, i + w + 1) if j != i):
                swing_lows.append((i, lows[i]))
            if all(highs[j] <= highs[i] for j in range(i - w, i + w + 1) if j != i):
                swing_highs.append((i, highs[i]))

        if not swing_lows or not swing_highs:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason="Pivot swing high / low belum cukup",
            )

        last_low_idx, last_low_price = swing_lows[-1]
        last_high_idx, last_high_price = swing_highs[-1]
        current = candles[-1]
        current_close = current.close
        atr = simple_atr(candles, 14)

        current_body = abs(current.close - current.open)
        lower_wick = min(current.close, current.open) - current.low
        upper_wick = current.high - max(current.close, current.open)

        # 1. Impulse Bullish Leg
        if last_low_idx < last_high_idx:
            impulse_size = last_high_price - last_low_price
            if impulse_size > 0:
                fib_50 = last_high_price - (0.50 * impulse_size)
                fib_618 = last_high_price - (0.618 * impulse_size)
                fib_786 = last_high_price - (0.786 * impulse_size)

                in_golden_pocket = (current.low <= fib_618 + (0.15 * atr)) and (current_close >= fib_786 - (0.15 * atr))
                has_bullish_bounce = (current.close >= current.open) or (lower_wick >= current_body * 0.3)

                if in_golden_pocket and has_bullish_bounce:
                    return StrategySignal(
                        strategy_name=self.name,
                        direction=TradeDirection.BUY,
                        reason=(
                            f"Fibonacci Golden Pocket: Pullback di zona 61.8%-78.6% ({fib_786:.2f} - {fib_618:.2f}) "
                            f"dari impulse {last_low_price:.2f}->{last_high_price:.2f} + Bullish bounce"
                        ),
                        confidence=0.88,
                        metadata={
                            "impulse": "bullish",
                            "fib_618": fib_618,
                            "fib_786": fib_786,
                            "fib_50": fib_50,
                            "swing_high": last_high_price,
                            "swing_low": last_low_price,
                            "atr": atr,
                        },
                    )

        # 2. Impulse Bearish Leg
        if last_high_idx < last_low_idx:
            impulse_size = last_high_price - last_low_price
            if impulse_size > 0:
                fib_50 = last_low_price + (0.50 * impulse_size)
                fib_618 = last_low_price + (0.618 * impulse_size)
                fib_786 = last_low_price + (0.786 * impulse_size)

                in_golden_pocket = (current.high >= fib_618 - (0.15 * atr)) and (current_close <= fib_786 + (0.15 * atr))
                has_bearish_bounce = (current.close <= current.open) or (upper_wick >= current_body * 0.3)

                if in_golden_pocket and has_bearish_bounce:
                    return StrategySignal(
                        strategy_name=self.name,
                        direction=TradeDirection.SELL,
                        reason=(
                            f"Fibonacci Golden Pocket: Pullback di zona 61.8%-78.6% ({fib_618:.2f} - {fib_786:.2f}) "
                            f"dari impulse {last_high_price:.2f}->{last_low_price:.2f} + Bearish bounce"
                        ),
                        confidence=0.88,
                        metadata={
                            "impulse": "bearish",
                            "fib_618": fib_618,
                            "fib_786": fib_786,
                            "fib_50": fib_50,
                            "swing_high": last_high_price,
                            "swing_low": last_low_price,
                            "atr": atr,
                        },
                    )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Harga di luar Golden Pocket (H={last_high_price:.2f}, L={last_low_price:.2f}, Close={current_close:.2f})",
            metadata={"last_high": last_high_price, "last_low": last_low_price, "atr": atr},
        )
