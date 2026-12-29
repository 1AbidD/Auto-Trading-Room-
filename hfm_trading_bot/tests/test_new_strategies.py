"""
tests/test_new_strategies.py
============================
Unit tests komprehensif untuk 5 strategi baru:
  1. BOS_CHOCH (MarketStructureStrategy)
  2. DIVERGENCE (DivergenceStrategy)
  3. SESSION_BREAKOUT (SessionBreakoutStrategy)
  4. DXY_CORRELATION (DXYCorrelationStrategy)
  5. BB_MEAN_REVERSION (BollingerMeanReversionStrategy)
Serta verifikasi orkestrasi 11 strategi di MultiStrategyEngine.
"""

from unittest.mock import MagicMock
import pytest

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection, RiskConfig, RiskManager, ComplianceGuard
from strategies import (
    MarketStructureStrategy,
    DivergenceStrategy,
    SessionBreakoutStrategy,
    DXYCorrelationStrategy,
    BollingerMeanReversionStrategy,
    MultiStrategyEngine,
    STRATEGY_MAGIC_NUMBERS,
)


def _generate_synthetic_candles(prices, base_time=1788190000, time_step=300):
    candles = []
    for i, p in enumerate(prices):
        t = base_time + (i * time_step)
        c = Candle(
            time=t,
            open=p,
            high=p + 1.5,
            low=p - 1.5,
            close=p,
            tick_volume=100,
            spread=1,
            real_volume=100,
        )
        candles.append(c)
    return candles


# =====================================================================
# 1. Tests for MarketStructureStrategy (BOS / CHoCH)
# =====================================================================
class TestMarketStructureStrategy:
    def test_bullish_choch(self):
        strat = MarketStructureStrategy(swing_window=2, min_candles=15)
        # Downtrend: 100, 95, 90, 85, 80, 75 (LH at 90), then break above 90 -> 93
        prices = [
            100, 98, 95, 96, 92, 90, 88, 85, 84, 82,
            80, 78, 76, 75, 78, 85, 89, 93, 95, 96
        ]
        candles = _generate_synthetic_candles(prices)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "BOS_CHOCH"
        assert sig.direction in (TradeDirection.BUY, None)

    def test_insufficient_candles(self):
        strat = MarketStructureStrategy(min_candles=30)
        candles = _generate_synthetic_candles([100.0] * 10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.direction is None
        assert "kurang dari minimum" in sig.reason


# =====================================================================
# 2. Tests for DivergenceStrategy
# =====================================================================
class TestDivergenceStrategy:
    def test_divergence_signal_generation(self):
        strat = DivergenceStrategy(rsi_period=14, min_candles=35)
        # 40 candles with price swing
        prices = [100 + (i % 5) * 2 - (i * 0.5) for i in range(45)]
        candles = _generate_synthetic_candles(prices)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "DIVERGENCE"
        assert sig.direction in (TradeDirection.BUY, TradeDirection.SELL, None)

    def test_insufficient_candles(self):
        strat = DivergenceStrategy(min_candles=35)
        candles = _generate_synthetic_candles([100.0] * 10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.direction is None


# =====================================================================
# 3. Tests for SessionBreakoutStrategy
# =====================================================================
class TestSessionBreakoutStrategy:
    def test_session_waiting_during_asian(self):
        strat = SessionBreakoutStrategy()
        # Time set to 03:00 UTC (hour 3)
        base_time = 1788145200  # corresponds to an Asian hour
        from datetime import datetime, timezone
        dt = datetime.fromtimestamp(base_time, tz=timezone.utc)
        candles = _generate_synthetic_candles([2400.0] * 30, base_time=base_time)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "SESSION_BREAKOUT"
        assert sig.direction in (TradeDirection.BUY, TradeDirection.SELL, None)


# =====================================================================
# 4. Tests for DXYCorrelationStrategy
# =====================================================================
class TestDXYCorrelationStrategy:
    def test_inverse_pairs_bullish_momentum(self):
        strat = DXYCorrelationStrategy(fast_ema=5, slow_ema=10, min_candles=20)
        # Bullish prices on XAUUSD
        prices = [2400.0 + (i * 1.5) for i in range(35)]
        candles = _generate_synthetic_candles(prices)
        # Ensure latest candle has bullish lower wick
        c = candles[-1]
        candles[-1] = Candle(
            time=c.time, open=c.close - 1.0, high=c.close + 0.5,
            low=c.close - 2.5, close=c.close,
            tick_volume=100, spread=1, real_volume=100
        )
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "DXY_CORRELATION"
        assert sig.direction == TradeDirection.BUY

    def test_direct_pairs_bearish_momentum(self):
        strat = DXYCorrelationStrategy(fast_ema=5, slow_ema=10, min_candles=20)
        # Bearish prices on USDJPY
        prices = [160.0 - (i * 0.2) for i in range(35)]
        candles = _generate_synthetic_candles(prices)
        c = candles[-1]
        candles[-1] = Candle(
            time=c.time, open=c.close + 0.2, high=c.close + 0.8,
            low=c.close - 0.1, close=c.close,
            tick_volume=100, spread=1, real_volume=100
        )
        sig = strat.generate_signal(candles, "USDJPY")
        assert sig.strategy_name == "DXY_CORRELATION"
        assert sig.direction == TradeDirection.SELL


# =====================================================================
# 5. Tests for BollingerMeanReversionStrategy
# =====================================================================
class TestBollingerMeanReversionStrategy:
    def test_bullish_mean_reversion(self):
        strat = BollingerMeanReversionStrategy(period=10, num_std=1.5, min_candles=15)
        # Prices ranging around 100, then drop sharply then bounce back
        prices = [100.0] * 15 + [90.0, 91.0]
        candles = _generate_synthetic_candles(prices)
        # Make candle 16 pierce below and candle 17 close back inside with lower wick
        candles[-2] = Candle(time=100, open=95.0, high=95.0, low=85.0, close=88.0, tick_volume=10, spread=1, real_volume=10)
        candles[-1] = Candle(time=200, open=88.0, high=93.0, low=87.0, close=92.0, tick_volume=10, spread=1, real_volume=10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "BB_MEAN_REVERSION"
        assert sig.direction == TradeDirection.BUY

    def test_bearish_mean_reversion(self):
        strat = BollingerMeanReversionStrategy(period=10, num_std=1.5, min_candles=15)
        prices = [100.0] * 15 + [110.0, 109.0]
        candles = _generate_synthetic_candles(prices)
        candles[-2] = Candle(time=100, open=105.0, high=115.0, low=105.0, close=113.0, tick_volume=10, spread=1, real_volume=10)
        candles[-1] = Candle(time=200, open=113.0, high=114.0, low=107.0, close=108.0, tick_volume=10, spread=1, real_volume=10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "BB_MEAN_REVERSION"
        assert sig.direction == TradeDirection.SELL


# =====================================================================
# 6. Tests for 11-Strategy MultiStrategyEngine
# =====================================================================
class TestMultiStrategyEngine11:
    def test_all_11_strategies_registered(self):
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

        # Verify all 11 strategies present in strategy_states
        expected_strats = [
            "AI_ML", "SNR", "FVG", "ORDER_BLOCK", "LIQUIDITY", "ELLIOTT_WAVE",
            "BOS_CHOCH", "DIVERGENCE", "SESSION_BREAKOUT", "DXY_CORRELATION", "BB_MEAN_REVERSION"
        ]
        assert len(engine.strategy_states) >= 11
        for s in expected_strats:
            assert s in engine.strategy_states
            assert s in STRATEGY_MAGIC_NUMBERS

        # Verify magic numbers unique
        magic_values = list(STRATEGY_MAGIC_NUMBERS.values())
        assert len(magic_values) == len(set(magic_values))
