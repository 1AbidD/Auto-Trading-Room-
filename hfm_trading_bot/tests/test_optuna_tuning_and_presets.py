"""
tests/test_optuna_tuning_and_presets.py
========================================
Unit tests untuk Strategy Presets (JSON load/save), Strategy Builder,
serta Optuna Fast Backtest & Tuning Logic.
"""

import json
import pytest
from pathlib import Path

from config.strategy_presets import (
    DEFAULT_PRESETS,
    build_strategy_instance,
    load_strategy_presets,
    save_strategy_presets,
)
from core.mt5_connector import Candle
from scripts.tune_strategies_optuna import FastBacktester, define_optuna_search_space, tune_strategy
from strategies.multi_strategy_engine import MultiStrategyEngine


@pytest.fixture
def sample_candles():
    """Membuat 100 candle sintetis untuk pengujian backtester cepat."""
    candles = []
    base_price = 2500.0
    for i in range(120):
        # Trend naik bertahap dengan osilasi
        p = base_price + (i * 0.5) + (5.0 if i % 4 == 0 else -3.0)
        candles.append(
            Candle(
                time=1700000000 + (i * 900),
                open=p - 1.0,
                high=p + 3.0,
                low=p - 3.0,
                close=p + 0.5,
                tick_volume=1000,
                spread=20,
                real_volume=0,
            )
        )
    return candles


def test_strategy_builder_all_16():
    """Memastikan semua 16 strategi dapat di-build dengan benar dari default/custom parameter."""
    for strat_name, default_params in DEFAULT_PRESETS.items():
        inst = build_strategy_instance(strat_name, default_params)
        assert inst.name == strat_name


def test_presets_save_and_load(tmp_path):
    """Memastikan save dan load presets JSON bekerja mulus tanpa korupsi data."""
    custom_presets = {
        "SNR": {"fractal_lookback": 4, "zone_tolerance_atr_mult": 0.8, "min_touches": 3},
        "DONCHIAN_BREAKOUT": {"period": 35, "min_candles": 30},
    }
    preset_file = tmp_path / "custom_presets.json"
    save_strategy_presets(custom_presets, preset_file)
    assert preset_file.exists()

    loaded = load_strategy_presets(preset_file)
    assert loaded["SNR"]["fractal_lookback"] == 4
    assert loaded["SNR"]["zone_tolerance_atr_mult"] == 0.8
    assert loaded["DONCHIAN_BREAKOUT"]["period"] == 35
    # Strategi lain tetap fallback ke default
    assert "FVG" in loaded
    assert loaded["FVG"]["lookback_candles"] == 50


def test_fast_backtester_execution(sample_candles):
    """Memastikan FastBacktester menghasilkan metrik yang valid."""
    fb = FastBacktester(sample_candles)
    res = fb.backtest("DONCHIAN_BREAKOUT", {"period": 15, "min_candles": 20})
    assert isinstance(res, dict)
    assert "total_trades" in res
    assert "win_rate" in res
    assert "net_pnl" in res
    assert "score" in res


def test_optuna_tuning_loop(sample_candles):
    """Memastikan tune_strategy dapat menjalankan Optuna study (3 trial) dan mengembalikan best parameters."""
    fb = FastBacktester(sample_candles)
    best_params, default_stats, best_stats = tune_strategy("DONCHIAN_BREAKOUT", fb, n_trials=3)
    assert isinstance(best_params, dict)
    assert "period" in best_params
    assert isinstance(default_stats, dict)
    assert isinstance(best_stats, dict)


def test_multi_strategy_engine_custom_presets():
    """Memastikan MultiStrategyEngine menginisialisasi strategi dengan preset kustom."""
    custom_presets = {
        "DONCHIAN_BREAKOUT": {"period": 42, "min_candles": 25},
    }
    from unittest.mock import MagicMock
    engine = MultiStrategyEngine(
        execution_engine=MagicMock(),
        risk_manager=MagicMock(),
        compliance_guard=MagicMock(),
        strategy_params=custom_presets,
    )
    donchian_strat = engine.strategies["DONCHIAN_BREAKOUT"]
    assert donchian_strat.period == 42
