"""
tests/test_main_loop.py
==========================
Test suite untuk core/main_loop.py -- fokus ke logic paling kritikal:
bot HANYA boleh proses saat candle baru benar-benar closed.
"""

from __future__ import annotations

import pytest

from core.execution_engine import ExecutionEngine
from core.feature_engine import FeatureEngine
from core.main_loop import EmaCrossoverSignalProvider, MainLoop, MainLoopConfig
from core.risk_manager import ComplianceGuard, RiskConfig, RiskManager
from tests.conftest import make_synthetic_rates


@pytest.fixture
def main_loop_setup(connected_connector, connected_account_manager, mock_mt5, tmp_path):
    risk_config = RiskConfig(audit_log_path=str(tmp_path / "audit.log"))
    risk_manager = RiskManager(risk_config)
    compliance_guard = ComplianceGuard(risk_config)
    execution_engine = ExecutionEngine(connected_connector, connected_account_manager, risk_manager, compliance_guard)
    feature_engine = FeatureEngine()
    signal_provider = EmaCrossoverSignalProvider()

    config = MainLoopConfig(symbol="XAUUSD", timeframe="M15", poll_interval_seconds=0.01, ohlcv_count=100)
    loop = MainLoop(
        connected_connector, feature_engine, execution_engine, risk_manager,
        compliance_guard, signal_provider, config=config,
    )
    return loop, mock_mt5


class TestCandleCloseDetection:
    def test_first_poll_sets_baseline_no_trigger(self, main_loop_setup):
        loop, mock_mt5 = main_loop_setup
        mock_mt5.copy_rates_from_pos.return_value = make_synthetic_rates(2, start_time=1_000_000)

        is_new, closed_time = loop._check_new_candle()
        assert is_new is False
        assert loop._last_closed_candle_time is not None

    def test_second_poll_same_candle_no_trigger(self, main_loop_setup):
        loop, mock_mt5 = main_loop_setup
        mock_mt5.copy_rates_from_pos.return_value = make_synthetic_rates(2, start_time=1_000_000)
        loop._check_new_candle()  # baseline

        is_new, _ = loop._check_new_candle()  # data sama persis
        assert is_new is False

    def test_new_candle_triggers(self, main_loop_setup):
        loop, mock_mt5 = main_loop_setup
        mock_mt5.copy_rates_from_pos.return_value = make_synthetic_rates(2, start_time=1_000_000)
        loop._check_new_candle()  # baseline

        mock_mt5.copy_rates_from_pos.return_value = make_synthetic_rates(2, start_time=1_000_900)  # candle baru
        is_new, closed_time = loop._check_new_candle()
        assert is_new is True
        assert closed_time is not None

    def test_process_new_candle_full_flow(self, main_loop_setup):
        loop, mock_mt5 = main_loop_setup

        def fake_rates(symbol, tf, start_pos, count):
            return make_synthetic_rates(count, start_time=1_000_000)

        mock_mt5.copy_rates_from_pos.side_effect = fake_rates
        # Tidak boleh raise exception apapun -- full flow: fetch, features, signal, execute/trailing
        loop._process_new_candle()


class TestThreadedLifecycle:
    def test_start_and_stop(self, main_loop_setup):
        loop, mock_mt5 = main_loop_setup

        def fake_rates(symbol, tf, start_pos, count):
            return make_synthetic_rates(count, start_time=1_000_000)

        mock_mt5.copy_rates_from_pos.side_effect = fake_rates

        loop.start()
        import time
        time.sleep(0.1)
        loop.stop(join_timeout=2.0)
        assert loop._running is False