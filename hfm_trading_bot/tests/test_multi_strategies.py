"""
tests/test_multi_strategies.py
==============================
Unit & integration tests untuk:
  - OrderBlockStrategy
  - LiquidityStrategy
  - ElliottWaveStrategy
  - MultiStrategyEngine
  - ExecutionEngine (close_position & close_all_positions)
  - TradeOutcomeTracker (get_strategy_performance)
"""

from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
import numpy as np

from core.mt5_connector import Candle
from core.risk_manager import RiskConfig, RiskManager, ComplianceGuard, TradeDirection
from core.execution_engine import ExecutionConfig, ExecutionEngine, OrderResult
from core.trade_tracker import TradeOutcomeTracker
from core.feature_engine import FeatureSnapshot
from strategies.base import simple_atr
from strategies.order_block import OrderBlockStrategy, OrderBlockConfig
from strategies.liquidity import LiquidityStrategy, LiquidityConfig
from strategies.elliott_wave import ElliottWaveStrategy
from strategies.multi_strategy_engine import MultiStrategyEngine, STRATEGY_MAGIC_NUMBERS


def make_test_candles(n=60, base_price=2400.0, step=0.1):
    candles = []
    t = 1_710_000_000
    for i in range(n):
        p = base_price + i * step
        candles.append(Candle(
            time=t + i * 900,
            open=p,
            high=p + 1.0,
            low=p - 1.0,
            close=p + 0.5,
            tick_volume=100,
            spread=2,
            real_volume=0,
        ))
    return candles


# --------------------------------------------------------------------------- #
# 1. Order Block Strategy Tests
# --------------------------------------------------------------------------- #
def test_order_block_insufficient_data():
    strat = OrderBlockStrategy()
    sig = strat.generate_signal(make_test_candles(10), "XAUUSD")
    assert sig.direction is None
    assert "Data kurang" in sig.reason


def test_order_block_bullish_displacement_and_retest():
    strat = OrderBlockStrategy(OrderBlockConfig(lookback_candles=30, displacement_atr_mult=1.0))
    candles = make_test_candles(40, base_price=2400.0)

    # Base price before displacement ~2400
    # Candle 24: bearish setup candle (open 2405, close 2402, low 2401, high 2406) -> OB zone [2401, 2405]
    candles[24] = Candle(time=1710024000, open=2405.0, high=2406.0, low=2401.0, close=2402.0, tick_volume=100, spread=2, real_volume=0)
    # Candle 25: huge bullish displacement candle (open 2402, close 2415, high 2416, low 2402)
    candles[25] = Candle(time=1710024900, open=2402.0, high=2416.0, low=2402.0, close=2415.0, tick_volume=200, spread=2, real_volume=0)

    # Candles 26 to 38: price stays high (2415 - 2420) so OB is not mitigated yet
    for idx in range(26, 39):
        candles[idx] = Candle(time=1710000000 + idx*900, open=2416.0, high=2420.0, low=2414.0, close=2418.0, tick_volume=100, spread=2, real_volume=0)

    # Candle 39 (last candle): price retraces to OB zone [2401, 2405] with bullish rejection
    candles[-1] = Candle(time=1710036000, open=2403.0, high=2406.0, low=2402.0, close=2405.5, tick_volume=150, spread=2, real_volume=0)

    sig = strat.generate_signal(candles, "XAUUSD")
    assert sig.direction == TradeDirection.BUY
    assert "Bullish OB" in sig.reason


# --------------------------------------------------------------------------- #
# 2. Liquidity Strategy Tests
# --------------------------------------------------------------------------- #
def test_liquidity_insufficient_data():
    strat = LiquidityStrategy()
    sig = strat.generate_signal(make_test_candles(10), "XAUUSD")
    assert sig.direction is None


def test_liquidity_sell_side_sweep():
    strat = LiquidityStrategy(LiquidityConfig(lookback_candles=30, sweep_tolerance_atr_mult=0.1))
    candles = make_test_candles(40, base_price=2400.0)

    # Create a swing low at candle 10 (price low 2390.0)
    candles[10] = Candle(time=1710010000, open=2395.0, high=2396.0, low=2390.0, close=2393.0, tick_volume=100, spread=2, real_volume=0)

    # Last candle sweeps below 2390.0 (low 2388.0) and closes strongly at 2392.0 (bullish rejection)
    candles[-1] = Candle(time=1710036000, open=2389.0, high=2393.0, low=2388.0, close=2392.0, tick_volume=200, spread=2, real_volume=0)

    sig = strat.generate_signal(candles, "XAUUSD")
    assert sig.direction == TradeDirection.BUY
    assert "Sell-Side Liquidity Sweep" in sig.reason


# --------------------------------------------------------------------------- #
# 3. Elliott Wave Strategy Tests
# --------------------------------------------------------------------------- #
def test_elliott_wave_insufficient_data():
    strat = ElliottWaveStrategy()
    sig = strat.generate_signal(make_test_candles(15), "XAUUSD")
    assert sig.direction is None


def test_elliott_wave_pivots_extraction():
    strat = ElliottWaveStrategy(pivot_depth=2)
    candles = make_test_candles(50, base_price=2400.0)
    pivots = strat._extract_pivots(candles)
    assert isinstance(pivots, list)


# --------------------------------------------------------------------------- #
# 4. MultiStrategyEngine Tests
# --------------------------------------------------------------------------- #
def test_multi_strategy_engine_toggle_and_execution(tmp_path):
    mock_connector = MagicMock()
    mock_connector.resolve_symbol.return_value = SimpleNamespace(resolved="XAUUSD.m", point=0.01)
    mock_connector.mt5.positions_get.return_value = []
    mock_connector.mt5.order_send.return_value = SimpleNamespace(retcode=10009, order=12345, price=2400.5, comment="OK")

    mock_account_mgr = MagicMock()
    risk_config = RiskConfig(audit_log_path=str(tmp_path / "audit.log"))
    risk_manager = RiskManager(risk_config)
    compliance_guard = ComplianceGuard(risk_config)
    execution_engine = ExecutionEngine(mock_connector, mock_account_mgr, risk_manager, compliance_guard)

    engine = MultiStrategyEngine(
        execution_engine=execution_engine,
        risk_manager=risk_manager,
        compliance_guard=compliance_guard,
    )

    # Test sequential evaluation of all 6 strategies
    snapshot = FeatureSnapshot(
        time=1710000000, close=2400.0, ema_fast=2401.0, ema_slow=2398.0,
        ema_trend=2395.0, rsi=50.0, atr=3.5, ema_fast_above_slow=True, price_above_trend_ema=True,
    )
    mock_signal_provider = MagicMock()
    mock_signal_provider.generate_signal.return_value = SimpleNamespace(direction=None, reason="No trend", confidence=None)
    engine.signal_provider = mock_signal_provider

    candles = make_test_candles(40, base_price=2400.0)
    executed = engine.evaluate_and_execute_all(candles, "XAUUSD", snapshot, equity=10000.0, previous_close=2400.0)
    assert isinstance(executed, list)


# --------------------------------------------------------------------------- #
# 5. ExecutionEngine Close Positions Tests
# --------------------------------------------------------------------------- #
def test_execution_engine_close_position(tmp_path):
    mock_mt5 = MagicMock()
    mock_mt5.ORDER_TYPE_BUY = 0
    mock_mt5.ORDER_TYPE_SELL = 1
    mock_mt5.TRADE_ACTION_DEAL = 1
    mock_mt5.ORDER_TIME_GTC = 0
    mock_mt5.TRADE_RETCODE_DONE = 10009

    mock_pos = SimpleNamespace(ticket=888, symbol="XAUUSD.m", type=0, volume=0.02, price_open=2400.0, sl=2395.0, tp=2410.0, magic=990102)
    mock_mt5.positions_get.return_value = [mock_pos]
    mock_mt5.order_send.return_value = SimpleNamespace(retcode=10009, order=888, price=2405.0, comment="closed")

    mock_connector = MagicMock()
    mock_connector.mt5 = mock_mt5
    mock_connector.resolve_symbol.return_value = SimpleNamespace(resolved="XAUUSD.m", supported_filling_mode=2, point=0.01)
    mock_connector.get_current_tick.return_value = SimpleNamespace(bid=2405.0, ask=2405.2)

    risk_cfg = RiskConfig(audit_log_path=str(tmp_path / "audit.log"))
    rm = RiskManager(risk_cfg)
    guard = ComplianceGuard(risk_cfg)
    acc_mgr = MagicMock()

    engine = ExecutionEngine(mock_connector, acc_mgr, rm, guard)
    res = engine.close_position(888)

    assert res.success is True
    assert res.ticket == 888

    # Test close all
    all_res = engine.close_all_positions("XAUUSD")
    assert len(all_res) == 1
    assert all_res[0].success is True


# --------------------------------------------------------------------------- #
# 6. TradeOutcomeTracker Strategy Performance Aggregation
# --------------------------------------------------------------------------- #
def test_trade_tracker_strategy_performance(tmp_path):
    csv_file = tmp_path / "trades_perf.csv"
    mock_connector = MagicMock()
    tracker = TradeOutcomeTracker(mock_connector, storage_path=str(csv_file))

    snapshot = FeatureSnapshot(
        time=1710000000, close=2400.0, ema_fast=2401.0, ema_slow=2398.0,
        ema_trend=2395.0, rsi=55.0, atr=3.5, ema_fast_above_slow=True, price_above_trend_ema=True,
    )

    # Record entries for 2 different strategies
    tracker.record_entry(ticket=1, symbol="XAUUSD.m", direction=TradeDirection.BUY, entry_price=2400.0,
                         sl=2395.0, tp=2410.0, volume=0.01, snapshot=snapshot, ml_confidence=0.8,
                         signal_reason="SNR bounce", strategy_name="SNR", magic_number=990102)

    tracker.record_entry(ticket=2, symbol="XAUUSD.m", direction=TradeDirection.SELL, entry_price=2400.0,
                         sl=2405.0, tp=2390.0, volume=0.01, snapshot=snapshot, ml_confidence=0.75,
                         signal_reason="FVG fill", strategy_name="FVG", magic_number=990103)

    # Mark ticket 1 as closed WIN (+20.0) and ticket 2 as closed LOSS (-10.0)
    df = tracker._load_df()
    df.loc[df["ticket"] == 1, ["status", "outcome", "profit"]] = ["CLOSED", "WIN", 20.0]
    df.loc[df["ticket"] == 2, ["status", "outcome", "profit"]] = ["CLOSED", "LOSS", -10.0]
    tracker._save_df(df)

    perf = tracker.get_strategy_performance()
    assert len(perf) == 2

    snr_perf = next(p for p in perf if p["strategy_name"] == "SNR")
    assert snr_perf["win_rate"] == 1.0
    assert snr_perf["total_profit"] == 20.0
    assert snr_perf["wins"] == 1

    fvg_perf = next(p for p in perf if p["strategy_name"] == "FVG")
    assert fvg_perf["win_rate"] == 0.0
    assert fvg_perf["total_profit"] == -10.0
    assert fvg_perf["losses"] == 1
