"""
strategies/premium_discount.py
==============================
Strategi SMC Premium / Discount Zone & 50% Equilibrium.
"""

from __future__ import annotations

from typing import List

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class PremiumDiscountStrategy:
    name = "PREMIUM_DISCOUNT"

    def __init__(self, lookback: int = 40, min_candles: int = 25):
        self.lookback = lookback
        self.min_candles = min_candles

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        window = candles[-self.lookback:] if len(candles) >= self.lookback else candles
        swing_high = max(c.high for c in window)
        swing_low = min(c.low for c in window)
        range_size = swing_high - swing_low

        if range_size <= 0:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason="Dealing range flat",
            )

        equilibrium = swing_low + (0.50 * range_size)
        optimal_discount = swing_low + (0.382 * range_size)
        optimal_premium = swing_low + (0.618 * range_size)

        current = candles[-1]
        prev = candles[-2] if len(candles) >= 2 else candles[-1]
        current_close = current.close
        atr = simple_atr(candles, 14)

        current_body = abs(current.close - current.open)
        lower_wick = min(current.close, current.open) - current.low
        upper_wick = current.high - max(current.close, current.open)

        # 1. BUY di Discount Zone (<50% Equilibrium)
        in_discount = current_close < equilibrium
        is_bullish_rejection = (current.close >= current.open) or (lower_wick >= current_body * 0.3) or (current.close > prev.close)

        if in_discount and is_bullish_rejection:
            is_deep = current_close <= optimal_discount
            conf = 0.88 if is_deep else 0.78
            zone_desc = "Optimal Deep Discount (<38.2%)" if is_deep else "Discount Zone (<50%)"

            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=(
                    f"SMC {zone_desc}: Harga {current_close:.2f} di bawah Equilibrium {equilibrium:.2f} "
                    f"(Range {swing_low:.2f} - {swing_high:.2f}) + Bullish rejection"
                ),
                confidence=conf,
                metadata={
                    "zone": "discount",
                    "equilibrium": equilibrium,
                    "swing_high": swing_high,
                    "swing_low": swing_low,
                    "optimal_discount": optimal_discount,
                    "atr": atr,
                },
            )

        # 2. SELL di Premium Zone (>50% Equilibrium)
        in_premium = current_close > equilibrium
        is_bearish_rejection = (current.close <= current.open) or (upper_wick >= current_body * 0.3) or (current.close < prev.close)

        if in_premium and is_bearish_rejection:
            is_deep = current_close >= optimal_premium
            conf = 0.88 if is_deep else 0.78
            zone_desc = "Optimal Deep Premium (>61.8%)" if is_deep else "Premium Zone (>50%)"

            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=(
                    f"SMC {zone_desc}: Harga {current_close:.2f} di atas Equilibrium {equilibrium:.2f} "
                    f"(Range {swing_low:.2f} - {swing_high:.2f}) + Bearish rejection"
                ),
                confidence=conf,
                metadata={
                    "zone": "premium",
                    "equilibrium": equilibrium,
                    "swing_high": swing_high,
                    "swing_low": swing_low,
                    "optimal_premium": optimal_premium,
                    "atr": atr,
                },
            )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Harga di sekitar Equilibrium {equilibrium:.2f} (Close={current_close:.2f}, Range={swing_low:.2f}-{swing_high:.2f})",
            metadata={"equilibrium": equilibrium, "swing_high": swing_high, "swing_low": swing_low, "atr": atr},
        )
