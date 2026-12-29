"""
tests/test_phase2_router.py
===========================
Unit tests untuk Fase 2:
  1. MarketRegimeClassifier
  2. DynamicStrategyRouter
  3. Integrasi AI Auto-Pilot pada MultiStrategyEngine
"""

from unittest.mock import MagicMock
import pytest

from core.dynamic_router import DynamicStrategyRouter
from core.feature_engine import FeatureSnapshot
from core.mt5_connector import Candle
from core.regime_classifier import MarketRegimeClassifier, MarketRegimeType
from core.risk_manager import ComplianceGuard, RiskConfig, RiskManager, TradeDirection
from strategies import MultiStrategyEngine


def _make_snapshot(rsi=50.0, atr=3.5, close=2400.0, ema_fast=2400.0, ema_slow=2400.0, ema_trend=2400.0):
    return FeatureSnapshot(
        time=1710000000,
        close=close,
        ema_fast=ema_fast,
        ema_slow=ema_slow,
        ema_trend=ema_trend,
        rsi=rsi,
        atr=atr,
        ema_fast_above_slow=(ema_fast > ema_slow),
        price_above_trend_ema=(close > ema_trend),
    )


class TestMarketRegimeClassifier:
    def test_bullish_trend_detection(self):
        snap = _make_snapshot(rsi=60.0, atr=2.0, close=2450.0, ema_fast=2445.0, ema_slow=2430.0, ema_trend=2400.0)
        res = MarketRegimeClassifier.classify(snap, close_price=2450.0)
        assert res.regime == MarketRegimeType.BULLISH_TREND

    def test_bearish_trend_detection(self):
        snap = _make_snapshot(rsi=40.0, atr=2.0, close=2350.0, ema_fast=2360.0, ema_slow=2380.0, ema_trend=2400.0)
        res = MarketRegimeClassifier.classify(snap, close_price=2350.0)
        assert res.regime == MarketRegimeType.BEARISH_TREND

    def test_exhaustion_overbought_detection(self):
        snap = _make_snapshot(rsi=75.0, atr=3.0, close=2500.0, ema_fast=2490.0, ema_slow=2470.0, ema_trend=2400.0)
        res = MarketRegimeClassifier.classify(snap, close_price=2500.0)
        assert res.regime == MarketRegimeType.EXHAUSTION_REVERSAL

    def test_exhaustion_oversold_detection(self):
        snap = _make_snapshot(rsi=25.0, atr=3.0, close=2300.0, ema_fast=2310.0, ema_slow=2330.0, ema_trend=2400.0)
        res = MarketRegimeClassifier.classify(snap, close_price=2300.0)
        assert res.regime == MarketRegimeType.EXHAUSTION_REVERSAL

    def test_choppy_sideways_detection(self):
        snap = _make_snapshot(rsi=50.0, atr=1.5, close=2400.0, ema_fast=2400.2, ema_slow=2400.1, ema_trend=2400.0)
        res = MarketRegimeClassifier.classify(snap, close_price=2400.0)
        assert res.regime == MarketRegimeType.CHOPPY_SIDEWAYS


class TestDynamicStrategyRouter:
    def test_router_recommendations(self):
        router = DynamicStrategyRouter()
        snap = _make_snapshot(rsi=58.0, atr=2.0, close=2450.0, ema_fast=2445.0, ema_slow=2430.0, ema_trend=2400.0)
        manual_states = {
            "SNR": True,
            "DONCHIAN_BREAKOUT": True,
            "BOS_CHOCH": True,
            "BB_MEAN_REVERSION": True,
        }

        detection, active, filtered = router.route_strategies(
            snapshot=snap,
            close_price=2450.0,
            manual_enabled=manual_states,
            enable_ai_autopilot=True,
        )

        assert detection.regime == MarketRegimeType.BULLISH_TREND
        assert isinstance(active, list)
        assert len(active) > 0

    def test_router_disabled_autopilot(self):
        router = DynamicStrategyRouter()
        snap = _make_snapshot(rsi=50.0)
        manual_states = {"SNR": True, "FVG": False, "ORDER_BLOCK": True}

        detection, active, filtered = router.route_strategies(
            snapshot=snap,
            close_price=2400.0,
            manual_enabled=manual_states,
            enable_ai_autopilot=False,
        )

        assert active == ["SNR", "ORDER_BLOCK"]
        assert filtered == []


class TestMultiStrategyEnginePhase2:
    def test_engine_with_ai_router_enabled(self):
        exec_engine = MagicMock()
        exec_engine.get_open_positions.return_value = []
        exec_engine.mt5.positions_get.return_value = []

        risk_cfg = RiskConfig()
        risk_mgr = RiskManager(risk_cfg)
        comp_guard = ComplianceGuard(risk_cfg)

        engine = MultiStrategyEngine(
            execution_engine=exec_engine,
            risk_manager=risk_mgr,
            compliance_guard=comp_guard,
        )
        engine.enable_ai_router = True

        snap = _make_snapshot(rsi=55.0, atr=2.5, close=2420.0, ema_fast=2415.0, ema_slow=2405.0, ema_trend=2390.0)
        candles = [
            Candle(time=100 + i*60, open=2400.0 + i, high=2402.0 + i, low=2399.0 + i, close=2401.0 + i, tick_volume=10, spread=1, real_volume=10)
            for i in range(40)
        ]

        executed = engine.evaluate_and_execute_all(
            candles=candles,
            symbol="XAUUSD",
            snapshot=snap,
            equity=10000.0,
            previous_close=2420.0,
        )

        assert isinstance(executed, list)
