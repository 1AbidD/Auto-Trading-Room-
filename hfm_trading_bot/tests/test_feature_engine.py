"""
tests/test_feature_engine.py
===============================
Test suite untuk core/feature_engine.py -- EMA, RSI, ATR, dan validasi data.
"""

from __future__ import annotations

import random

import pytest

from core.feature_engine import FeatureEngine, InsufficientDataError
from core.mt5_connector import Candle


def generate_synthetic_candles(n: int, base_price: float = 2400.0, seed: int = 42) -> list[Candle]:
    rng = random.Random(seed)
    candles = []
    price = base_price
    t = 1_710_000_000
    for i in range(n):
        drift = 0.15
        noise = rng.uniform(-1.5, 1.5)
        open_p = price
        close_p = price + drift + noise
        high_p = max(open_p, close_p) + rng.uniform(0, 1.0)
        low_p = min(open_p, close_p) - rng.uniform(0, 1.0)
        candles.append(
            Candle(time=t + i * 900, open=open_p, high=high_p, low=low_p, close=close_p,
                   tick_volume=rng.randint(50, 200), spread=2, real_volume=0)
        )
        price = close_p
    return candles


@pytest.fixture
def engine() -> FeatureEngine:
    return FeatureEngine()


class TestInsufficientData:
    def test_raises_when_too_few_candles(self, engine):
        candles = generate_synthetic_candles(10)
        with pytest.raises(InsufficientDataError):
            engine.compute_features(candles)

    def test_empty_candle_list_raises(self, engine):
        with pytest.raises(InsufficientDataError):
            engine.candles_to_dataframe([])


class TestIndicatorComputation:
    def test_no_nan_in_tail(self, engine):
        candles = generate_synthetic_candles(100)
        df = engine.compute_features(candles)
        assert not df[["ema_fast", "ema_slow", "ema_trend", "rsi", "atr"]].tail(20).isna().any().any()

    def test_rsi_within_bounds(self, engine):
        candles = generate_synthetic_candles(100)
        df = engine.compute_features(candles)
        valid_rsi = df["rsi"].dropna()
        assert (valid_rsi >= 0).all() and (valid_rsi <= 100).all()

    def test_atr_non_negative(self, engine):
        candles = generate_synthetic_candles(100)
        df = engine.compute_features(candles)
        assert (df["atr"].dropna() >= 0).all()

    def test_ema_ordering_reasonable(self, engine):
        # EMA fast harus lebih reaktif ke harga terbaru dibanding EMA slow
        candles = generate_synthetic_candles(150, seed=1)
        df = engine.compute_features(candles)
        # Tidak assert arah spesifik (tergantung random), cukup pastikan beda nilai & tidak NaN
        assert df["ema_fast"].iloc[-1] != df["ema_slow"].iloc[-1]


class TestSnapshot:
    def test_snapshot_matches_last_row(self, engine):
        candles = generate_synthetic_candles(100)
        df = engine.compute_features(candles)
        snapshot = engine.get_latest_snapshot(df)
        assert snapshot.close == pytest.approx(df["close"].iloc[-1])
        assert snapshot.rsi == pytest.approx(df["rsi"].iloc[-1])

    def test_snapshot_boolean_flags_consistent(self, engine):
        candles = generate_synthetic_candles(100)
        df = engine.compute_features(candles)
        snapshot = engine.get_latest_snapshot(df)
        assert snapshot.ema_fast_above_slow == (snapshot.ema_fast > snapshot.ema_slow)
        assert snapshot.price_above_trend_ema == (snapshot.close > snapshot.ema_trend)


class TestMultiTimeframeTrend:
    def test_returns_trend_per_timeframe(self, engine):
        candles_m15 = generate_synthetic_candles(80, base_price=2400.0, seed=2)
        candles_h1 = generate_synthetic_candles(80, base_price=2380.0, seed=3)
        trend = engine.compute_multi_timeframe_trend({"M15": candles_m15, "H1": candles_h1})
        assert set(trend.keys()) == {"M15", "H1"}
        assert all(v in ("bullish", "bearish", "neutral") for v in trend.values())

    def test_insufficient_data_yields_neutral(self, engine):
        short_candles = generate_synthetic_candles(5)
        trend = engine.compute_multi_timeframe_trend({"M15": short_candles})
        assert trend["M15"] == "neutral"