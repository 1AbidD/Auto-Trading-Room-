"""
tests/test_execution_engine.py
=================================
Test suite untuk core/execution_engine.py -- integrasi RiskManager +
ComplianceGuard sebelum order dikirim, retry logic, dan trailing stop.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.account_manager import AccountModeMismatchError
from core.execution_engine import ExecutionConfig, ExecutionEngine, RateLimitExceededError
from core.risk_manager import ComplianceGuard, RiskConfig, RiskManager, TradeBlockedError, TradeDirection


@pytest.fixture
def execution_setup(connected_connector, connected_account_manager, mock_mt5, tmp_path):
    risk_config = RiskConfig(audit_log_path=str(tmp_path / "audit.log"))
    risk_manager = RiskManager(risk_config)
    risk_manager.set_daily_equity_baseline(1000.0)
    compliance_guard = ComplianceGuard(risk_config)

    engine = ExecutionEngine(connected_connector, connected_account_manager, risk_manager, compliance_guard)
    return engine, risk_manager, compliance_guard, mock_mt5


class TestSuccessfulExecution:
    def test_order_executes_successfully(self, execution_setup):
        engine, *_ = execution_setup
        result = engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5)
        assert result.success
        assert result.ticket is not None

    def test_audit_log_written_on_success(self, execution_setup):
        engine, _, compliance_guard, _ = execution_setup
        engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5)
        assert compliance_guard._audit_path.exists()
        assert "ORDER_EXECUTED" in compliance_guard._audit_path.read_text()


class TestRequoteRetry:
    def test_retries_on_requote_then_succeeds(self, execution_setup):
        engine, _, _, mock_mt5 = execution_setup
        call_count = {"n": 0}

        def order_send_with_requote(request):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return SimpleNamespace(retcode=10004, order=None, price=None, comment="Requote")
            return SimpleNamespace(retcode=10009, order=999, price=2400.25, comment="OK")

        mock_mt5.order_send.side_effect = order_send_with_requote
        result = engine.execute_signal("XAUUSD", TradeDirection.SELL, equity=1000.0, atr_value=3.5)
        assert result.success
        assert call_count["n"] == 2


class TestGuardIntegration:
    def test_blocked_by_daily_drawdown(self, execution_setup):
        engine, *_ = execution_setup
        with pytest.raises(TradeBlockedError):
            engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=960.0, atr_value=3.5)  # rugi 4%

    def test_min_lot_over_risk_is_reported_as_blocked(self, execution_setup):
        engine, _, compliance_guard, mock_mt5 = execution_setup
        with pytest.raises(TradeBlockedError):  # target risiko $10, lot minimum merisikokan $105
            engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=70.0)
        assert "MIN_LOT_EXCEEDS_RISK" in compliance_guard._audit_path.read_text()
        mock_mt5.order_send.assert_not_called()

    @pytest.mark.parametrize("write", [
        lambda e: e.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5),
        lambda e: e.update_trailing_stops("XAUUSD"),
        lambda e: e.close_position(1),
    ])
    def test_no_order_after_terminal_switches_to_real(self, execution_setup, write):
        engine, _, _, mock_mt5 = execution_setup
        mock_mt5.symbol_info_tick.return_value = SimpleNamespace(bid=2409.0, ask=2409.2)
        mock_mt5.positions_get.return_value = [
            SimpleNamespace(ticket=1, symbol="XAUUSD.m", type=0, volume=0.01,
                             price_open=2400.0, sl=2394.75, tp=2410.5)
        ]
        mock_mt5.account_info.return_value = SimpleNamespace(login=222, trade_mode=2)
        with pytest.raises(AccountModeMismatchError):
            write(engine)
        mock_mt5.order_send.assert_not_called()

    def test_blocked_by_opposite_position(self, execution_setup):
        engine, _, _, mock_mt5 = execution_setup
        mock_mt5.positions_get.return_value = [
            SimpleNamespace(ticket=1, symbol="XAUUSD.m", type=0, volume=0.01,
                             price_open=2400.0, sl=2394.75, tp=2410.5)
        ]
        with pytest.raises(TradeBlockedError):
            engine.execute_signal("XAUUSD", TradeDirection.SELL, equity=1000.0, atr_value=3.5)

    def test_blocked_by_max_concurrent_positions(self, execution_setup):
        engine, risk_manager, _, mock_mt5 = execution_setup
        mock_mt5.positions_get.return_value = [
            SimpleNamespace(ticket=i, symbol="XAUUSD.m", type=0, volume=0.01,
                             price_open=2400.0, sl=2394.75, tp=2410.5)
            for i in range(risk_manager.config.max_concurrent_positions)
        ]
        with pytest.raises(TradeBlockedError):
            engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5)


class TestRateLimiter:
    def test_rate_limit_blocks_excessive_orders(self, connected_connector, connected_account_manager, tmp_path):
        risk_config = RiskConfig(audit_log_path=str(tmp_path / "audit2.log"))
        risk_manager = RiskManager(risk_config)
        risk_manager.set_daily_equity_baseline(1000.0)
        compliance_guard = ComplianceGuard(risk_config)

        engine = ExecutionEngine(
            connected_connector, connected_account_manager, risk_manager, compliance_guard,
            exec_config=ExecutionConfig(max_orders_per_minute=2),
        )
        engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5)
        engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5)
        with pytest.raises(RateLimitExceededError):
            engine.execute_signal("XAUUSD", TradeDirection.BUY, equity=1000.0, atr_value=3.5)


class TestTrailingStop:
    def test_trailing_stop_updates_when_in_profit(self, execution_setup):
        engine, _, _, mock_mt5 = execution_setup
        mock_mt5.positions_get.return_value = [
            SimpleNamespace(ticket=1, symbol="XAUUSD.m", type=0, volume=0.01,
                             price_open=2400.0, sl=2394.75, tp=2410.5)
        ]
        mock_mt5.symbol_info_tick.return_value = SimpleNamespace(bid=2409.0, ask=2409.2)
        results = engine.update_trailing_stops("XAUUSD")
        assert len(results) == 1
        assert results[0].success
        assert results[0].sl > 2394.75  # SL sudah bergeser naik

    def test_no_update_when_no_positions(self, execution_setup):
        engine, *_ = execution_setup
        results = engine.update_trailing_stops("XAUUSD")
        assert results == []