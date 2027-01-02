"""
tests/test_signal_prioritizer.py
================================
Unit tests untuk SignalConsensusPrioritizer (Voting Konsensus & Perankingan Prioritas).
"""

import pytest
from core.feature_engine import FeatureSnapshot
from core.risk_manager import TradeDirection
from core.strategy_trust_manager import StrategyDossier, StrategyTrustManager
from core.signal_prioritizer import SignalConsensusPrioritizer, CandidateSignal
from strategies.base import StrategySignal


@pytest.fixture
def mock_snapshot():
    return FeatureSnapshot(
        time=1742451300,
        close=3050.0,
        ema_fast=3055.0,
        ema_slow=3045.0,
        ema_trend=3030.0,
        rsi=55.0,
        atr=3.5,
        ema_fast_above_slow=True,
        price_above_trend_ema=True,
    )


@pytest.fixture
def mock_trust_manager(tmp_path):
    import random
    random.seed(42)  # the trust manager draws with random, not numpy
    tm = StrategyTrustManager(state_path=tmp_path / "trust.json", vault_path=tmp_path / "vault")
    tm.dossiers["DONCHIAN_BREAKOUT"] = StrategyDossier(
        strategy_name="DONCHIAN_BREAKOUT", trust_score=150.0, net_profit=200000.0, bandit_alpha=15.0, bandit_beta=3.0
    )
    tm.dossiers["PREMIUM_DISCOUNT"] = StrategyDossier(
        strategy_name="PREMIUM_DISCOUNT", trust_score=80.0, net_profit=-50000.0, bandit_alpha=3.0, bandit_beta=10.0
    )
    tm.dossiers["ICHIMOKU_CLOUD"] = StrategyDossier(
        strategy_name="ICHIMOKU_CLOUD", trust_score=130.0, net_profit=100000.0, bandit_alpha=8.0, bandit_beta=5.0
    )
    return tm


def test_directional_consensus_resolution(mock_trust_manager, mock_snapshot):
    """Memastikan sinyal minoritas SELL dibatalkan jika mayoritas konsensus adalah BUY."""
    detected = [
        ("PREMIUM_DISCOUNT", StrategySignal("PREMIUM_DISCOUNT", TradeDirection.SELL, "Deep Premium", confidence=0.70)),
        ("DONCHIAN_BREAKOUT", StrategySignal("DONCHIAN_BREAKOUT", TradeDirection.BUY, "Breakout", confidence=0.85)),
        ("ICHIMOKU_CLOUD", StrategySignal("ICHIMOKU_CLOUD", TradeDirection.BUY, "Kumo Breakout", confidence=0.80)),
    ]

    consensus_dir, candidates, rejected = SignalConsensusPrioritizer.prioritize_signals(
        detected_signals=detected,
        trust_manager=mock_trust_manager,
        snapshot=mock_snapshot,
    )

    assert consensus_dir == TradeDirection.BUY
    assert len(candidates) == 2
    assert len(rejected) == 1
    assert rejected[0].strategy_name == "PREMIUM_DISCOUNT"
    assert "Kalah Konsensus" in rejected[0].rejection_reason


def test_priority_ranking_order(mock_trust_manager, mock_snapshot):
    """Memastikan strategi dengan Trust Score lebih tinggi & trend-aligned berada di Rank #1."""
    detected = [
        ("ICHIMOKU_CLOUD", StrategySignal("ICHIMOKU_CLOUD", TradeDirection.BUY, "Kumo Breakout", confidence=0.80)),
        ("DONCHIAN_BREAKOUT", StrategySignal("DONCHIAN_BREAKOUT", TradeDirection.BUY, "Breakout", confidence=0.85)),
    ]

    consensus_dir, candidates, rejected = SignalConsensusPrioritizer.prioritize_signals(
        detected_signals=detected,
        trust_manager=mock_trust_manager,
        snapshot=mock_snapshot,
    )

    assert consensus_dir == TradeDirection.BUY
    assert len(candidates) == 2
    # DONCHIAN_BREAKOUT punya trust 150 & conf 0.85 -> skor lebih tinggi dari ICHIMOKU (trust 130 & conf 0.80)
    assert candidates[0].strategy_name == "DONCHIAN_BREAKOUT"
    assert candidates[0].priority_score > candidates[1].priority_score


def test_macro_and_m5_priority_boost(mock_trust_manager, mock_snapshot):
    """Memastikan Macro D1 Bullish dan M5 Confluence memberikan dorongan skor prioritas."""
    from core.macro_filter import MacroBiasResult, MacroBiasType, SeasonalityBias
    from core.m5_sniper import M5ConfluenceResult

    macro = MacroBiasResult(
        bias=MacroBiasType.STRONG_BULLISH,
        direction_score=0.85,
        ema_50=3000.0,
        ema_200=2900.0,
        current_close=3050.0,
        seasonality=SeasonalityBias.STRONG_BULLISH,
        seasonality_desc="Januari Bullish",
        summary_reason="D1 Strong Bullish",
    )

    m5_conf = M5ConfluenceResult(
        is_triggered=True,
        spread_ok=True,
        spread_atr_ratio=0.15,
        vwap_aligned=True,
        vwap_price=3045.0,
        near_round_number=True,
        round_number_desc="$3050 Level",
        rejection_detected=True,
        score_boost=0.35,
        summary="M5 Confluence Full OK",
    )

    detected = [
        ("DONCHIAN_BREAKOUT", StrategySignal("DONCHIAN_BREAKOUT", TradeDirection.BUY, "Breakout", confidence=0.85)),
    ]

    _, cand_base, _ = SignalConsensusPrioritizer.prioritize_signals(
        detected_signals=detected,
        trust_manager=mock_trust_manager,
        snapshot=mock_snapshot,
    )

    _, cand_boosted, _ = SignalConsensusPrioritizer.prioritize_signals(
        detected_signals=detected,
        trust_manager=mock_trust_manager,
        snapshot=mock_snapshot,
        macro_bias=macro,
        m5_confluence=m5_conf,
    )

    assert cand_boosted[0].is_macro_aligned is True
    assert cand_boosted[0].priority_score > cand_base[0].priority_score
    assert cand_boosted[0].m5_confluence_summary == "M5 Confluence Full OK"
