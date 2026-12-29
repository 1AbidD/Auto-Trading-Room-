"""
tests/test_risk_manager.py
============================
Test suite untuk core/risk_manager.py -- RiskManager (position sizing,
drawdown guard, SL/TP, trailing stop) dan ComplianceGuard (opposite position,
news blackout, gap anomaly).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from core.risk_manager import (
    BlockReason,
    ComplianceGuard,
    NewsEvent,
    OpenPosition,
    RiskConfig,
    RiskManager,
    SymbolInfoLite,
    TradeBlockedError,
    TradeDirection,
)


@pytest.fixture
def risk_config(tmp_path) -> RiskConfig:
    return RiskConfig(
        risk_percent_per_trade=1.0,
        max_daily_drawdown_percent=3.0,
        max_concurrent_positions=3,
        atr_sl_multiplier=1.5,
        risk_reward_ratio=2.0,
        breakeven_trigger_r=1.0,
        trailing_step_r=0.5,
        audit_log_path=str(tmp_path / "audit_trail.log"),
    )


@pytest.fixture
def risk_manager(risk_config) -> RiskManager:
    return RiskManager(risk_config)


@pytest.fixture
def compliance_guard(risk_config) -> ComplianceGuard:
    return ComplianceGuard(risk_config)


@pytest.fixture
def xauusd_symbol_info() -> SymbolInfoLite:
    return SymbolInfoLite(
        name="XAUUSD", point=0.01, trade_tick_value=1.0, trade_tick_size=0.01, trade_contract_size=100.0,
        volume_min=0.01, volume_max=50.0, volume_step=0.01,
    )


# --------------------------------------------------------------------------- #
# Position sizing
# --------------------------------------------------------------------------- #
class TestPositionSizing:
    def test_calculate_position_size_basic(self, risk_manager, xauusd_symbol_info):
        volume = risk_manager.calculate_position_size(
            equity=1000.0, sl_distance_price=5.25, symbol_info=xauusd_symbol_info
        )
        # Risiko $10; SL $5.25 = $525 per lot -> 0.019 lot, dibulatkan TURUN
        assert volume == 0.01

    def test_position_size_risks_the_configured_percent(self, risk_manager, xauusd_symbol_info):
        # 1% dari $10,000 = $100; SL $5 = $500 per lot -> 0.20 lot
        assert risk_manager.calculate_position_size(10_000.0, 5.0, xauusd_symbol_info) == 0.20

    def test_position_size_uses_tick_size_not_point(self, risk_manager, xauusd_symbol_info):
        # Tick 10x lebih besar dari point: $1 per 0.10 -> SL $5 = $50 per lot -> 2 lot
        info = replace(xauusd_symbol_info, trade_tick_size=0.10)
        assert risk_manager.calculate_position_size(10_000.0, 5.0, info) == 2.0

    def test_blocks_when_minimum_lot_exceeds_risk(self, risk_manager, xauusd_symbol_info):
        # Akun $200: target risiko $2, tapi lot minimum sudah merisikokan $5
        with pytest.raises(TradeBlockedError) as exc_info:
            risk_manager.calculate_position_size(200.0, 5.0, xauusd_symbol_info)
        assert exc_info.value.reason == BlockReason.MIN_LOT_EXCEEDS_RISK

    def test_invalid_sl_distance_raises(self, risk_manager, xauusd_symbol_info):
        with pytest.raises(TradeBlockedError) as exc_info:
            risk_manager.calculate_position_size(1000.0, 0.0, xauusd_symbol_info)
        assert exc_info.value.reason == BlockReason.INVALID_SL_DISTANCE

    def test_volume_respects_broker_limits(self, risk_manager, xauusd_symbol_info):
        # SL sangat kecil -> raw volume akan sangat besar -> harus di-clamp ke volume_max
        volume = risk_manager.calculate_position_size(
            equity=1_000_000.0, sl_distance_price=0.01, symbol_info=xauusd_symbol_info
        )
        assert volume <= xauusd_symbol_info.volume_max


# --------------------------------------------------------------------------- #
# Dynamic SL/TP
# --------------------------------------------------------------------------- #
class TestDynamicSLTP:
    def test_buy_sl_below_entry_tp_above(self, risk_manager):
        sl, tp = risk_manager.calculate_dynamic_sl_tp(2400.0, atr_value=3.5, direction=TradeDirection.BUY)
        assert sl < 2400.0
        assert tp > 2400.0

    def test_sell_sl_above_entry_tp_below(self, risk_manager):
        sl, tp = risk_manager.calculate_dynamic_sl_tp(2400.0, atr_value=3.5, direction=TradeDirection.SELL)
        assert sl > 2400.0
        assert tp < 2400.0

    def test_risk_reward_ratio_applied(self, risk_manager):
        entry = 2400.0
        atr = 3.5
        sl, tp = risk_manager.calculate_dynamic_sl_tp(entry, atr, TradeDirection.BUY)
        sl_distance = entry - sl
        tp_distance = tp - entry
        assert tp_distance == pytest.approx(sl_distance * risk_manager.config.risk_reward_ratio, rel=1e-3)


# --------------------------------------------------------------------------- #
# Daily drawdown guard
# --------------------------------------------------------------------------- #
class TestDailyDrawdownGuard:
    def test_no_block_within_limit(self, risk_manager):
        risk_manager.set_daily_equity_baseline(1000.0)
        risk_manager.check_daily_drawdown(current_equity=980.0)  # rugi 2%, limit 3%

    def test_block_when_limit_reached(self, risk_manager):
        risk_manager.set_daily_equity_baseline(1000.0)
        with pytest.raises(TradeBlockedError) as exc_info:
            risk_manager.check_daily_drawdown(current_equity=965.0)  # rugi 3.5%
        assert exc_info.value.reason == BlockReason.DAILY_DRAWDOWN

    def test_baseline_resets_on_new_day(self, risk_manager):
        day1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        day2 = datetime(2026, 1, 2, tzinfo=timezone.utc)
        risk_manager.set_daily_equity_baseline(1000.0, as_of=day1)
        risk_manager.set_daily_equity_baseline(900.0, as_of=day2)  # hari baru, baseline reset
        risk_manager.check_daily_drawdown(current_equity=880.0)  # cuma rugi 2.2% dari baseline baru


# --------------------------------------------------------------------------- #
# Max concurrent positions
# --------------------------------------------------------------------------- #
class TestMaxConcurrentPositions:
    def test_block_when_limit_reached(self, risk_manager):
        positions = [
            OpenPosition(ticket=i, symbol="XAUUSD", direction=TradeDirection.BUY,
                         volume=0.01, price_open=2400.0, sl=2395.0, tp=2410.0, r_multiple_risk=5.0)
            for i in range(risk_manager.config.max_concurrent_positions)
        ]
        with pytest.raises(TradeBlockedError) as exc_info:
            risk_manager.check_max_concurrent_positions(positions)
        assert exc_info.value.reason == BlockReason.MAX_CONCURRENT_POSITIONS


# --------------------------------------------------------------------------- #
# Trailing stop
# --------------------------------------------------------------------------- #
class TestTrailingStop:
    def test_multi_tier_trailing_stop_buy(self, risk_manager):
        # Entry 2400.0, Initial SL 2395.0 (risk distance 5.0 = 1.0R = 500 points / 50rb)
        pos = OpenPosition(ticket=1, symbol="XAUUSD", direction=TradeDirection.BUY,
                            volume=0.01, price_open=2400.0, sl=2395.0, tp=2415.0, r_multiple_risk=5.0)

        # Before Tier 1 (profit +2.0 -> 2402.0): no change (breathing room)
        assert risk_manager.compute_trailing_stop(pos, current_price=2402.0) is None

        # Tier 1 (+5.0 profit / +1.0R -> 2405.00): SL moves to +0.40R (2402.00)
        sl_tier1 = risk_manager.compute_trailing_stop(pos, current_price=2405.00)
        assert sl_tier1 == pytest.approx(2402.00)
        pos.sl = sl_tier1

        # Tier 2 (+7.0 profit / +1.4R -> 2407.00): SL moves to +1.00R (2405.00)
        sl_tier2 = risk_manager.compute_trailing_stop(pos, current_price=2407.00)
        assert sl_tier2 == pytest.approx(2405.00)
        pos.sl = sl_tier2

        # Tier 3 (+10.0 profit / +2.0R -> 2410.00): SL moves to +1.60R (2408.00)
        sl_tier3 = risk_manager.compute_trailing_stop(pos, current_price=2410.00)
        assert sl_tier3 == pytest.approx(2408.00)
        pos.sl = sl_tier3

        # Tier 4 (+12.0 profit / +2.4R -> 2412.00): SL moves to +2.00R (2410.00)
        sl_tier4 = risk_manager.compute_trailing_stop(pos, current_price=2412.00)
        assert sl_tier4 == pytest.approx(2410.00)

    def test_multi_tier_trailing_stop_sell(self, risk_manager):
        # Entry 2400.0, Initial SL 2405.0 (risk distance 5.0 = 1.0R = 500 points / 50rb)
        pos = OpenPosition(ticket=2, symbol="XAUUSD", direction=TradeDirection.SELL,
                            volume=0.01, price_open=2400.0, sl=2405.0, tp=2385.0, r_multiple_risk=5.0)

        # Before Tier 1 (profit +2.0 -> 2398.0): no change (breathing room)
        assert risk_manager.compute_trailing_stop(pos, current_price=2398.0) is None

        # Tier 1 (+5.0 profit / +1.0R -> 2395.00): SL moves to +0.40R profit (2398.00)
        sl_tier1 = risk_manager.compute_trailing_stop(pos, current_price=2395.00)
        assert sl_tier1 == pytest.approx(2398.00)
        pos.sl = sl_tier1

        # Tier 2 (+7.0 profit / +1.4R -> 2393.00): SL moves to +1.00R profit (2395.00)
        sl_tier2 = risk_manager.compute_trailing_stop(pos, current_price=2393.00)
        assert sl_tier2 == pytest.approx(2395.00)
        pos.sl = sl_tier2

        # Tier 3 (+10.0 profit / +2.0R -> 2390.00): SL moves to +1.60R profit (2392.00)
        sl_tier3 = risk_manager.compute_trailing_stop(pos, current_price=2390.00)
        assert sl_tier3 == pytest.approx(2392.00)
        pos.sl = sl_tier3

        # Tier 4 (+12.0 profit / +2.4R -> 2388.00): SL moves to +2.00R profit (2390.00)
        sl_tier4 = risk_manager.compute_trailing_stop(pos, current_price=2388.00)
        assert sl_tier4 == pytest.approx(2390.00)


# --------------------------------------------------------------------------- #
# ComplianceGuard
# --------------------------------------------------------------------------- #
class TestComplianceGuard:
    def test_opposite_position_blocked(self, compliance_guard):
        existing = [OpenPosition(ticket=1, symbol="XAUUSD", direction=TradeDirection.BUY,
                                  volume=0.01, price_open=2400.0, sl=2395.0, tp=2410.0, r_multiple_risk=5.0)]
        with pytest.raises(TradeBlockedError) as exc_info:
            compliance_guard.check_opposite_position("XAUUSD", TradeDirection.SELL, existing)
        assert exc_info.value.reason == BlockReason.OPPOSITE_POSITION

    def test_same_direction_not_blocked(self, compliance_guard):
        existing = [OpenPosition(ticket=1, symbol="XAUUSD", direction=TradeDirection.BUY,
                                  volume=0.01, price_open=2400.0, sl=2395.0, tp=2410.0, r_multiple_risk=5.0)]
        compliance_guard.check_opposite_position("XAUUSD", TradeDirection.BUY, existing)  # tidak raise

    def test_news_blackout_blocks_within_window(self, compliance_guard):
        now = datetime.now(timezone.utc)
        news = [NewsEvent(name="NFP", time_utc=now + timedelta(minutes=5), impact="high", symbols=["XAUUSD"])]
        with pytest.raises(TradeBlockedError) as exc_info:
            compliance_guard.check_news_blackout("XAUUSD", now, news)
        assert exc_info.value.reason == BlockReason.NEWS_BLACKOUT

    def test_news_blackout_allows_outside_window(self, compliance_guard):
        now = datetime.now(timezone.utc)
        news = [NewsEvent(name="NFP", time_utc=now + timedelta(hours=5), impact="high", symbols=["XAUUSD"])]
        compliance_guard.check_news_blackout("XAUUSD", now, news)  # tidak raise, di luar window

    def test_gap_anomaly_detected(self, compliance_guard):
        # Standard XAUUSD point-based gap anomaly
        with pytest.raises(TradeBlockedError) as exc_info:
            compliance_guard.check_gap_anomaly("XAUUSD", previous_close=2400.0, current_price=2410.0, point=0.01)
        assert exc_info.value.reason == BlockReason.GAP_ANOMALY

        # Crypto #BTCUSD percent-based gap anomaly (10% gap)
        with pytest.raises(TradeBlockedError) as exc_info_crypto:
            compliance_guard.check_gap_anomaly("#BTCUSD", previous_close=78000.0, current_price=70000.0, point=0.01)
        assert exc_info_crypto.value.reason == BlockReason.GAP_ANOMALY

    def test_normal_gap_not_flagged(self, compliance_guard):
        # Normal move in XAUUSD
        compliance_guard.check_gap_anomaly("XAUUSD", previous_close=2400.0, current_price=2400.5, point=0.01)
        # Normal move in #BTCUSD (36 dollars / 0.04% move on 78k asset)
        compliance_guard.check_gap_anomaly("#BTCUSD", previous_close=78170.0, current_price=78207.0, point=0.01)

    def test_audit_log_writes_file(self, compliance_guard, tmp_path):
        compliance_guard.audit_log("TEST_EVENT", {"foo": "bar"})
        log_path = compliance_guard._audit_path
        assert log_path.exists()
        content = log_path.read_text()
        assert "TEST_EVENT" in content