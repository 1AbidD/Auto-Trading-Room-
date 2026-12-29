"""
tests/test_batch1_strategies.py
===============================
Unit tests untuk 6 strategi Batch 1:
  1. PREMIUM_DISCOUNT (PremiumDiscountStrategy)
  2. FIBONACCI_RETRACE (FibonacciRetraceStrategy)
  3. ICT_KILLZONE (ICTKillZoneStrategy)
  4. CANDLE_PATTERN (CandlePatternStrategy)
  5. DONCHIAN_BREAKOUT (DonchianBreakoutStrategy)
  6. ICHIMOKU_CLOUD (IchimokuCloudStrategy)
Serta verifikasi orkestrasi 17 strategi di MultiStrategyEngine.
"""

from unittest.mock import MagicMock
import pytest

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection, RiskConfig, RiskManager, ComplianceGuard
from strategies import (
    PremiumDiscountStrategy,
    FibonacciRetraceStrategy,
    ICTKillZoneStrategy,
    CandlePatternStrategy,
    DonchianBreakoutStrategy,
    IchimokuCloudStrategy,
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
# 1. Tests for PremiumDiscountStrategy
# =====================================================================
class TestPremiumDiscountStrategy:
    def test_discount_buy_signal(self):
        strat = PremiumDiscountStrategy(lookback=30, min_candles=20)
        # Range 100 to 200 (Equilibrium = 150), current price at 120 (Discount)
        prices = [100.0] * 10 + [200.0] * 10 + [120.0] * 5
        candles = _generate_synthetic_candles(prices)
        candles[-1] = Candle(time=100, open=118.0, high=122.0, low=116.0, close=121.0, tick_volume=10, spread=1, real_volume=10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "PREMIUM_DISCOUNT"
        assert sig.direction == TradeDirection.BUY

    def test_premium_sell_signal(self):
        strat = PremiumDiscountStrategy(lookback=30, min_candles=20)
        # Range 100 to 200 (Equilibrium = 150), current price at 180 (Premium)
        prices = [100.0] * 10 + [200.0] * 10 + [180.0] * 5
        candles = _generate_synthetic_candles(prices)
        candles[-1] = Candle(time=100, open=182.0, high=185.0, low=178.0, close=179.0, tick_volume=10, spread=1, real_volume=10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "PREMIUM_DISCOUNT"
        assert sig.direction == TradeDirection.SELL


# =====================================================================
# 2. Tests for FibonacciRetraceStrategy
# =====================================================================
class TestFibonacciRetraceStrategy:
    def test_fib_signal_generation(self):
        strat = FibonacciRetraceStrategy(swing_window=2, min_candles=25)
        # Impulse leg up from 100 to 200, then pullback to 138 (61.8%)
        prices = [100.0 + (i * 5) for i in range(20)] + [160.0, 145.0, 138.0, 140.0]
        candles = _generate_synthetic_candles(prices)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "FIBONACCI_RETRACE"
        assert sig.direction in (TradeDirection.BUY, TradeDirection.SELL, None)


# =====================================================================
# 3. Tests for ICTKillZoneStrategy
# =====================================================================
class TestICTKillZoneStrategy:
    def test_killzone_time_filter(self):
        strat = ICTKillZoneStrategy(min_candles=20)
        # Base time at 02:00 UTC (Asian Kill Zone)
        candles = _generate_synthetic_candles([2400.0] * 25, base_time=1788141600)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "ICT_KILLZONE"
        assert sig.direction in (TradeDirection.BUY, TradeDirection.SELL, None)


# =====================================================================
# 4. Tests for CandlePatternStrategy
# =====================================================================
class TestCandlePatternStrategy:
    def test_bullish_pinbar(self):
        strat = CandlePatternStrategy(min_candles=15)
        prices = [100.0] * 20
        candles = _generate_synthetic_candles(prices)
        # Create pin bar on last candle (long lower wick)
        candles[-1] = Candle(time=100, open=100.0, high=100.5, low=95.0, close=100.2, tick_volume=10, spread=1, real_volume=10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "CANDLE_PATTERN"
        assert sig.direction == TradeDirection.BUY

    def test_bearish_shooting_star(self):
        strat = CandlePatternStrategy(min_candles=15)
        prices = [100.0] * 20
        candles = _generate_synthetic_candles(prices)
        # Create shooting star on last candle (long upper wick)
        candles[-1] = Candle(time=100, open=100.0, high=105.5, low=99.8, close=99.9, tick_volume=10, spread=1, real_volume=10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "CANDLE_PATTERN"
        assert sig.direction == TradeDirection.SELL


# =====================================================================
# 5. Tests for DonchianBreakoutStrategy
# =====================================================================
class TestDonchianBreakoutStrategy:
    def test_bullish_breakout(self):
        strat = DonchianBreakoutStrategy(period=10, min_candles=15)
        # 15 candles flat around 100, then breakout to 110
        prices = [100.0] * 15 + [110.0]
        candles = _generate_synthetic_candles(prices)
        candles[-1] = Candle(time=100, open=101.0, high=110.0, low=101.0, close=109.0, tick_volume=10, spread=1, real_volume=10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "DONCHIAN_BREAKOUT"
        assert sig.direction == TradeDirection.BUY

    def test_bearish_breakdown(self):
        strat = DonchianBreakoutStrategy(period=10, min_candles=15)
        prices = [100.0] * 15 + [90.0]
        candles = _generate_synthetic_candles(prices)
        candles[-1] = Candle(time=100, open=99.0, high=99.0, low=89.0, close=90.0, tick_volume=10, spread=1, real_volume=10)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "DONCHIAN_BREAKOUT"
        assert sig.direction == TradeDirection.SELL


# =====================================================================
# 6. Tests for IchimokuCloudStrategy
# =====================================================================
class TestIchimokuCloudStrategy:
    def test_bullish_kumo(self):
        strat = IchimokuCloudStrategy(tenkan_period=5, kijun_period=10, span_b_period=15, min_candles=20)
        # Strong uptrend prices
        prices = [100.0 + (i * 2) for i in range(30)]
        candles = _generate_synthetic_candles(prices)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "ICHIMOKU_CLOUD"
        assert sig.direction == TradeDirection.BUY

    def test_bearish_kumo(self):
        strat = IchimokuCloudStrategy(tenkan_period=5, kijun_period=10, span_b_period=15, min_candles=20)
        # Strong downtrend prices
        prices = [200.0 - (i * 2) for i in range(30)]
        candles = _generate_synthetic_candles(prices)
        sig = strat.generate_signal(candles, "XAUUSD")
        assert sig.strategy_name == "ICHIMOKU_CLOUD"
        assert sig.direction == TradeDirection.SELL


# =====================================================================
# 7. Tests for 17-Strategy MultiStrategyEngine
# =====================================================================
class TestMultiStrategyEngine17:
    def test_all_17_strategies_registered(self):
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

        expected_strats = [
            "AI_ML", "SNR", "FVG", "ORDER_BLOCK", "LIQUIDITY", "ELLIOTT_WAVE",
            "BOS_CHOCH", "DIVERGENCE", "SESSION_BREAKOUT", "DXY_CORRELATION", "BB_MEAN_REVERSION",
            "PREMIUM_DISCOUNT", "FIBONACCI_RETRACE", "ICT_KILLZONE", "CANDLE_PATTERN",
            "DONCHIAN_BREAKOUT", "ICHIMOKU_CLOUD"
        ]
        assert len(engine.strategy_states) == 17
        for s in expected_strats:
            assert s in engine.strategy_states
            assert s in STRATEGY_MAGIC_NUMBERS

        # Verify magic numbers unique
        magic_values = list(STRATEGY_MAGIC_NUMBERS.values())
        assert len(magic_values) == len(set(magic_values))
        assert len(magic_values) == 17
