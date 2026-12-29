"""
strategies/bollinger_reversion.py
=================================
Strategi Bollinger Bands Mean-Reversion.

Logika Strategi:
    1. Menghitung 20-period SMA (Middle Band), Upper Band (+2.0 SD), dan Lower Band (-2.0 SD).
    2. Mengidentifikasi kondisi overextension ekstrim di luar band yang disertai rejection candlestick:
       - Bullish Mean-Reversion (BUY):
         * Low candle sebelumnya menembus keluar Lower Band (< -2.0 SD).
         * Candle terkini close KEMBALI DI DALAM band dengan pola bullish (Pin bar / Bullish close).
         * Target mean-reversion menuju Middle Band (SMA 20). Sinyal BUY (Confidence: 86%).
       - Bearish Mean-Reversion (SELL):
         * High candle sebelumnya menembus keluar Upper Band (> +2.0 SD).
         * Candle terkini close KEMBALI DI DALAM band dengan pola bearish (Shooting star / Bearish close).
         * Target mean-reversion menuju Middle Band (SMA 20). Sinyal SELL (Confidence: 86%).
"""

from __future__ import annotations

import math
from typing import List, Tuple

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class BollingerMeanReversionStrategy:
    """Strategi Bollinger Bands Overextension Mean-Reversion."""

    name = "BB_MEAN_REVERSION"

    def __init__(self, period: int = 20, num_std: float = 2.0, min_candles: int = 25):
        self.period = period
        self.num_std = num_std
        self.min_candles = min_candles

    def _calc_bands(self, closes: List[float]) -> Tuple[float, float, float]:
        window = closes[-self.period:]
        sma = sum(window) / self.period
        variance = sum((x - sma) ** 2 for x in window) / self.period
        std = math.sqrt(variance)
        upper = sma + (self.num_std * std)
        lower = sma - (self.num_std * std)
        return upper, sma, lower

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        closes = [c.close for c in candles]
        upper, middle, lower = self._calc_bands(closes)

        current = candles[-1]
        prev = candles[-2]
        atr = simple_atr(candles, 14)

        current_body = abs(current.close - current.open)
        current_lower_wick = min(current.close, current.open) - current.low
        current_upper_wick = current.high - max(current.close, current.open)

        # 1. Bullish Mean-Reversion (Rejection di Lower Band)
        # Prev tembus Lower Band, lalu Current close kembali di atas Lower Band dengan bullish rejection
        pierced_lower = prev.low < lower or prev.close < lower or current.low < lower
        closed_inside_lower = current.close >= lower
        has_bullish_rejection = (current.close >= current.open) or (current_lower_wick >= current_body * 0.3) or (current.close > prev.close)

        if pierced_lower and closed_inside_lower and has_bullish_rejection:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=(
                    f"Bollinger Mean-Reversion: Rejection di Lower Band {lower:.2f} + Bullish close "
                    f"kembali di dalam band (Close {current.close:.2f}, Target SMA20 {middle:.2f})"
                ),
                confidence=0.86,
                metadata={
                    "pattern": "BULLISH_BB_REVERSION",
                    "upper_band": upper,
                    "middle_band": middle,
                    "lower_band": lower,
                    "target_sma": middle,
                    "atr": atr,
                },
            )

        # 2. Bearish Mean-Reversion (Rejection di Upper Band)
        # Prev tembus Upper Band, lalu Current close kembali di bawah Upper Band dengan bearish rejection
        pierced_upper = prev.high > upper or prev.close > upper or current.high > upper
        closed_inside_upper = current.close <= upper
        has_bearish_rejection = (current.close <= current.open) or (current_upper_wick >= current_body * 0.3) or (current.close < prev.close)

        if pierced_upper and closed_inside_upper and has_bearish_rejection:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=(
                    f"Bollinger Mean-Reversion: Rejection di Upper Band {upper:.2f} + Bearish close "
                    f"kembali di dalam band (Close {current.close:.2f}, Target SMA20 {middle:.2f})"
                ),
                confidence=0.86,
                metadata={
                    "pattern": "BEARISH_BB_REVERSION",
                    "upper_band": upper,
                    "middle_band": middle,
                    "lower_band": lower,
                    "target_sma": middle,
                    "atr": atr,
                },
            )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Harga di dalam Bollinger Bands normal (Upper={upper:.2f}, Middle={middle:.2f}, Lower={lower:.2f}, Close={current.close:.2f})",
            metadata={"upper_band": upper, "middle_band": middle, "lower_band": lower, "atr": atr},
        )
