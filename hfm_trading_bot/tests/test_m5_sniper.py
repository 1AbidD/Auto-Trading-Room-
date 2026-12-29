"""
tests/test_m5_sniper.py
=======================
Unit tests untuk SpreadAtrGuard, VWAPEngine, RoundNumberLevels, dan M5ConfluenceTrigger.
"""

from unittest.mock import MagicMock
import pytest

from core.m5_sniper import (
    M5ConfluenceResult,
    M5ConfluenceTrigger,
    RoundNumberLevels,
    SpreadAtrGuard,
    VWAPEngine,
)
from core.mt5_connector import Candle
from core.risk_manager import TradeDirection


def make_m5_candles(count: int = 30, base_price: float = 2400.0) -> list[Candle]:
    candles = []
    for i in range(count):
        p = base_price + (i * 0.5)
        candles.append(
            Candle(
                time=1700000000 + i * 300,
                open=p - 0.2,
                high=p + 1.0,
                low=p - 1.0,
                close=p,
                tick_volume=200,
            )
        )
    return candles


class TestSpreadAtrGuard:
    def test_spread_safe(self):
        # Spread 20 points (0.20), ATR 2.0 -> ratio 0.10 (< 0.40)
        is_safe, msg, ratio = SpreadAtrGuard.evaluate(current_spread_points=20.0, atr_m5=2.0)
        assert is_safe is True
        assert ratio == pytest.approx(0.10)

    def test_spread_too_wide_rejected(self):
        # Spread 90 points (0.90), ATR 1.5 -> ratio 0.60 (> 0.40)
        is_safe, msg, ratio = SpreadAtrGuard.evaluate(current_spread_points=90.0, atr_m5=1.5)
        assert is_safe is False
        assert ratio == pytest.approx(0.60)
        assert "SPREAD MELEBAR" in msg


class TestVWAPEngine:
    def test_vwap_calculation(self):
        candles = make_m5_candles(30, 2400.0)
        vwap, std_dev = VWAPEngine.compute_intraday_vwap(candles)
        assert vwap > 2390.0 and vwap < 2420.0
        assert std_dev >= 0.0

    def test_vwap_bullish_confluence(self):
        candles = make_m5_candles(30, 2400.0)
        # Harga di atas VWAP
        ok, msg, vwap = VWAPEngine.get_vwap_confluence(candles, current_price=2430.0, proposed_direction=TradeDirection.BUY)
        assert ok is True
        assert "Bullish Confluence" in msg


class TestRoundNumberLevels:
    def test_near_round_number_detection(self):
        # Harga 2400.80 -> dekat dengan $2400.00 (jarak 0.80 <= 2.0)
        is_near, level, desc = RoundNumberLevels.is_near_round_number(2400.80, tolerance=2.0)
        assert is_near is True
        assert level == 2400.0
        assert "$2400" in desc

    def test_far_from_round_number(self):
        # Harga 2405.50 -> jauh dari $2400 dan $2410 (jarak > 2.0)
        is_near, level, desc = RoundNumberLevels.is_near_round_number(2405.50, tolerance=2.0)
        assert is_near is False


class TestM5ConfluenceTrigger:
    def test_full_confluence_evaluation(self):
        candles = make_m5_candles(30, 2400.0)
        res = M5ConfluenceTrigger.evaluate_confluence(
            candles_m5=candles,
            proposed_direction=TradeDirection.BUY,
            current_spread_points=15.0,
        )
        assert res.is_triggered is True
        assert res.spread_ok is True
        assert res.score_boost > 0.0
