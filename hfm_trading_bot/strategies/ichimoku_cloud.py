"""
strategies/ichimoku_cloud.py
============================
Strategi Ichimoku Kinko Hyo (Kumo Cloud Breakout & TK Crossover).
"""

from __future__ import annotations

from typing import List

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class IchimokuCloudStrategy:
    name = "ICHIMOKU_CLOUD"

    def __init__(self, tenkan_period: int = 9, kijun_period: int = 26, span_b_period: int = 52, min_candles: int = 55):
        self.tenkan_period = tenkan_period
        self.kijun_period = kijun_period
        self.span_b_period = span_b_period
        self.min_candles = min_candles

    def _calc_hl_mid(self, candles: List[Candle], period: int) -> float:
        window = candles[-period:]
        hh = max(c.high for c in window)
        ll = min(c.low for c in window)
        return (hh + ll) / 2.0

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        tenkan = self._calc_hl_mid(candles, self.tenkan_period)
        kijun = self._calc_hl_mid(candles, self.kijun_period)
        span_b = self._calc_hl_mid(candles, self.span_b_period)
        span_a = (tenkan + kijun) / 2.0

        kumo_top = max(span_a, span_b)
        kumo_bottom = min(span_a, span_b)

        current = candles[-1]
        current_close = current.close
        atr = simple_atr(candles, 14)

        # 1. Bullish Kumo Signal (Price > Kumo Cloud DAN Tenkan >= Kijun)
        if current_close > kumo_top and tenkan >= kijun:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=(
                    f"Ichimoku Bullish: Close {current_close:.2f} di atas Kumo Cloud {kumo_top:.2f} "
                    f"+ Tenkan {tenkan:.2f} >= Kijun {kijun:.2f}"
                ),
                confidence=0.88,
                metadata={
                    "pattern": "BULLISH_KUMO_BREAKOUT",
                    "tenkan": tenkan,
                    "kijun": kijun,
                    "span_a": span_a,
                    "span_b": span_b,
                    "kumo_top": kumo_top,
                    "kumo_bottom": kumo_bottom,
                    "atr": atr,
                },
            )

        # 2. Bearish Kumo Signal (Price < Kumo Cloud DAN Tenkan <= Kijun)
        if current_close < kumo_bottom and tenkan <= kijun:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=(
                    f"Ichimoku Bearish: Close {current_close:.2f} di bawah Kumo Cloud {kumo_bottom:.2f} "
                    f"+ Tenkan {tenkan:.2f} <= Kijun {kijun:.2f}"
                ),
                confidence=0.88,
                metadata={
                    "pattern": "BEARISH_KUMO_BREAKDOWN",
                    "tenkan": tenkan,
                    "kijun": kijun,
                    "span_a": span_a,
                    "span_b": span_b,
                    "kumo_top": kumo_top,
                    "kumo_bottom": kumo_bottom,
                    "atr": atr,
                },
            )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Harga di dalam Kumo Cloud atau TK Netral (Close={current_close:.2f}, Kumo={kumo_bottom:.2f}-{kumo_top:.2f})",
            metadata={"tenkan": tenkan, "kijun": kijun, "kumo_top": kumo_top, "kumo_bottom": kumo_bottom, "atr": atr},
        )
