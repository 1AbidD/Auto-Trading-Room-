"""
tests/test_macro_filter.py
==========================
Unit tests untuk MacroTrendFilter & Gold Seasonality Analyzer.
"""

from unittest.mock import MagicMock
import pytest

from core.macro_filter import (
    MacroBiasResult,
    MacroBiasType,
    MacroTrendFilter,
    SeasonalityBias,
)
from core.mt5_connector import Candle


def make_d1_candles(count: int = 220, start_price: float = 2000.0, trend_step: float = 2.0) -> list[Candle]:
    candles = []
    p = start_price
    for i in range(count):
        p += trend_step
        candles.append(
            Candle(
                time=1700000000 + i * 86400,
                open=p - 1.0,
                high=p + 5.0,
                low=p - 5.0,
                close=p,
                tick_volume=1000,
            )
        )
    return candles


class TestMacroTrendFilter:
    def test_strong_bullish_detection(self):
        # Trend naik kencang (Close > EMA50 > EMA200)
        candles = make_d1_candles(count=220, start_price=2000.0, trend_step=3.0)
        mf = MacroTrendFilter()
        res = mf.evaluate_daily_bias(candles, force_refresh=True)

        assert res.bias == MacroBiasType.STRONG_BULLISH
        assert res.is_bullish_favored is True
        assert res.direction_score > 0.5
        assert res.current_close > res.ema_50 > res.ema_200

    def test_strong_bearish_detection(self):
        # Trend turun tajam (Close < EMA50 < EMA200)
        candles = make_d1_candles(count=220, start_price=2600.0, trend_step=-3.0)
        mf = MacroTrendFilter()
        res = mf.evaluate_daily_bias(candles, force_refresh=True)

        assert res.bias == MacroBiasType.STRONG_BEARISH
        assert res.is_bearish_favored is True
        assert res.direction_score < -0.5
        assert res.current_close < res.ema_50 < res.ema_200

    def test_seasonality_mapping(self):
        mf = MacroTrendFilter()
        # Jan & Feb -> Strong Bullish
        b_jan, desc_jan, score_jan = mf.get_gold_seasonality_bias(1)
        assert b_jan == SeasonalityBias.STRONG_BULLISH
        assert score_jan > 0.0

        # Juli -> Bearish
        b_jul, desc_jul, score_jul = mf.get_gold_seasonality_bias(7)
        assert b_jul == SeasonalityBias.BEARISH
        assert score_jul < 0.0

        # Oktober -> Bullish
        b_oct, desc_oct, score_oct = mf.get_gold_seasonality_bias(10)
        assert b_oct == SeasonalityBias.BULLISH
        assert score_oct > 0.0

    def test_insufficient_data_fallback(self):
        mf = MacroTrendFilter()
        res = mf.evaluate_daily_bias([], force_refresh=True)
        assert res.bias == MacroBiasType.NEUTRAL_CHOPPY
        assert res.ema_200 == 0.0
