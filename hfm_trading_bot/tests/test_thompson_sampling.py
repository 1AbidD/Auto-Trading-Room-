"""
tests/test_thompson_sampling.py
===============================
Unit tests untuk Multi-Armed Bandit (Thompson Sampling) di StrategyTrustManager & SignalConsensusPrioritizer.
"""

import pytest
from core.feature_engine import FeatureSnapshot
from core.risk_manager import TradeDirection
from core.strategy_trust_manager import StrategyTrustManager
from core.signal_prioritizer import SignalConsensusPrioritizer
from strategies.base import StrategySignal


@pytest.fixture
def trust_manager(tmp_path):
    tm = StrategyTrustManager(state_path=tmp_path / "trust.json", vault_path=tmp_path / "vault")
    return tm


def test_thompson_sampling_initial_state(trust_manager):
    """Memastikan nilai prior awal adalah alpha=1.0, beta=1.0, dan E[theta]=0.50."""
    strat = "DONCHIAN_BREAKOUT"
    dossier = trust_manager.dossiers[strat]
    assert dossier.bandit_alpha == 1.0
    assert dossier.bandit_beta == 1.0
    assert dossier.expected_bandit_prob == 0.50

    # Draw probability should be between 0 and 1
    theta = trust_manager.sample_thompson_probability(strat)
    assert 0.0 < theta < 1.0


def test_thompson_sampling_reward_and_decay(trust_manager):
    """Memastikan kemenangan meningkatkan alpha dan recency decay bekerja."""
    strat = "ICHIMOKU_CLOUD"
    
    # 3x Win
    trust_manager.record_trade_outcome(strat, "WIN", profit=100000.0)
    trust_manager.record_trade_outcome(strat, "WIN", profit=50000.0)
    trust_manager.record_trade_outcome(strat, "WIN", profit=80000.0)

    dossier = trust_manager.dossiers[strat]
    assert dossier.bandit_alpha > 3.0
    assert dossier.expected_bandit_prob > 0.70  # Expected win rate should be high

    # Sampling 50x should yield an average around the expected win rate
    samples = [trust_manager.sample_thompson_probability(strat) for _ in range(50)]
    avg_sample = sum(samples) / len(samples)
    assert avg_sample > 0.55


def test_thompson_sampling_punishment(trust_manager):
    """Memastikan kekalahan meningkatkan beta dan menurunkan probabilitas eksploitasi."""
    strat = "PREMIUM_DISCOUNT"

    # 3x Loss
    trust_manager.record_trade_outcome(strat, "LOSS", profit=-80000.0)
    trust_manager.record_trade_outcome(strat, "LOSS", profit=-90000.0)
    trust_manager.record_trade_outcome(strat, "LOSS", profit=-85000.0)

    dossier = trust_manager.dossiers[strat]
    assert dossier.bandit_beta > 3.0
    assert dossier.expected_bandit_prob < 0.35  # Expected win rate should drop
