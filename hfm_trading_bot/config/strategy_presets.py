"""
config/strategy_presets.py
===========================
Pusat konfigurasi parameter strategi trading.
Menyediakan default parameters, fungsi build/instansiasi strategi,
serta load/save presets dari/ke file JSON hasil Bayesian Optimization (Optuna).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from strategies.base import StrategyProvider

logger = logging.getLogger("strategy_presets")

DEFAULT_PRESETS_FILE = Path("config/strategy_presets.json")

# Parameter bawaan awal (default baseline) untuk ke-16 strategi teknikal
DEFAULT_PRESETS: Dict[str, Dict[str, Any]] = {
    "SNR": {
        "fractal_lookback": 3,
        "zone_tolerance_atr_mult": 0.5,
        "min_touches": 2,
    },
    "FVG": {
        "lookback_candles": 50,
        "min_gap_atr_mult": 0.3,
    },
    "ORDER_BLOCK": {
        "lookback_candles": 50,
        "displacement_atr_mult": 1.5,
        "max_mitigations": 1,
    },
    "LIQUIDITY": {
        "lookback_candles": 40,
        "sweep_tolerance_atr_mult": 0.2,
        "equal_level_atr_mult": 0.3,
    },
    "ELLIOTT_WAVE": {
        "pivot_depth": 4,
    },
    "BOS_CHOCH": {
        "swing_window": 3,
        "min_candles": 30,
    },
    "DIVERGENCE": {
        "rsi_period": 14,
        "min_candles": 35,
    },
    "SESSION_BREAKOUT": {
        "asian_start_utc": 0,
        "asian_end_utc": 8,
        "trade_end_utc": 18,
        "min_candles": 25,
    },
    "DXY_CORRELATION": {
        "fast_ema": 9,
        "slow_ema": 21,
        "min_candles": 30,
    },
    "BB_MEAN_REVERSION": {
        "period": 20,
        "num_std": 2.0,
        "min_candles": 25,
    },
    "PREMIUM_DISCOUNT": {
        "lookback": 40,
        "min_candles": 25,
    },
    "FIBONACCI_RETRACE": {
        "swing_window": 3,
        "min_candles": 30,
    },
    "ICT_KILLZONE": {
        "min_candles": 20,
    },
    "CANDLE_PATTERN": {
        "min_candles": 20,
    },
    "DONCHIAN_BREAKOUT": {
        "period": 20,
        "min_candles": 25,
    },
    "ICHIMOKU_CLOUD": {
        "tenkan_period": 9,
        "kijun_period": 26,
        "span_b_period": 52,
        "min_candles": 55,
    },
}


def load_strategy_presets(preset_path: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """
    Memuat preset parameter dari file JSON jika ada, atau mengembalikan DEFAULT_PRESETS.
    """
    path = preset_path or DEFAULT_PRESETS_FILE
    presets = {k: dict(v) for k, v in DEFAULT_PRESETS.items()}

    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    for strat_name, params in saved.items():
                        if strat_name in presets and isinstance(params, dict):
                            presets[strat_name].update(params)
                    logger.info(f"Berhasil memuat preset parameter dari {path}")
        except Exception as e:
            logger.warning(f"Gagal membaca preset dari {path}: {e}. Menggunakan default presets.")

    return presets


def save_strategy_presets(presets: Dict[str, Dict[str, Any]], preset_path: Optional[Path] = None) -> None:
    """
    Menyimpan parameter preset ke file JSON.
    """
    path = preset_path or DEFAULT_PRESETS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(presets, f, indent=2)
    logger.info(f"Preset parameter berhasil disimpan ke {path}")


def build_strategy_instance(strategy_name: str, params: Optional[Dict[str, Any]] = None) -> Any:
    """
    Instansiasi objek strategi teknikal berdasarkan nama dan dictionary parameter.
    Menggunakan lazy import untuk mencegah cyclic dependency.
    """
    p = dict(params) if params else {}

    if strategy_name == "SNR":
        from strategies.snr import SNRConfig, SNRStrategy
        return SNRStrategy(SNRConfig(**p)) if p else SNRStrategy()
    elif strategy_name == "FVG":
        from strategies.fvg import FVGConfig, FVGStrategy
        return FVGStrategy(FVGConfig(**p)) if p else FVGStrategy()
    elif strategy_name == "ORDER_BLOCK":
        from strategies.order_block import OrderBlockConfig, OrderBlockStrategy
        return OrderBlockStrategy(OrderBlockConfig(**p)) if p else OrderBlockStrategy()
    elif strategy_name == "LIQUIDITY":
        from strategies.liquidity import LiquidityConfig, LiquidityStrategy
        return LiquidityStrategy(LiquidityConfig(**p)) if p else LiquidityStrategy()
    elif strategy_name == "ELLIOTT_WAVE":
        from strategies.elliott_wave import ElliottWaveStrategy
        return ElliottWaveStrategy(**p)
    elif strategy_name == "BOS_CHOCH":
        from strategies.market_structure import MarketStructureStrategy
        return MarketStructureStrategy(**p)
    elif strategy_name == "DIVERGENCE":
        from strategies.divergence import DivergenceStrategy
        return DivergenceStrategy(**p)
    elif strategy_name == "SESSION_BREAKOUT":
        from strategies.session_breakout import SessionBreakoutStrategy
        return SessionBreakoutStrategy(**p)
    elif strategy_name == "DXY_CORRELATION":
        from strategies.dxy_correlation import DXYCorrelationStrategy
        return DXYCorrelationStrategy(**p)
    elif strategy_name == "BB_MEAN_REVERSION":
        from strategies.bollinger_reversion import BollingerMeanReversionStrategy
        return BollingerMeanReversionStrategy(**p)
    elif strategy_name == "PREMIUM_DISCOUNT":
        from strategies.premium_discount import PremiumDiscountStrategy
        return PremiumDiscountStrategy(**p)
    elif strategy_name == "FIBONACCI_RETRACE":
        from strategies.fibonacci_retrace import FibonacciRetraceStrategy
        return FibonacciRetraceStrategy(**p)
    elif strategy_name == "ICT_KILLZONE":
        from strategies.ict_killzone import ICTKillZoneStrategy
        return ICTKillZoneStrategy(**p)
    elif strategy_name == "CANDLE_PATTERN":
        from strategies.candle_pattern import CandlePatternStrategy
        return CandlePatternStrategy(**p)
    elif strategy_name == "DONCHIAN_BREAKOUT":
        from strategies.donchian_breakout import DonchianBreakoutStrategy
        return DonchianBreakoutStrategy(**p)
    elif strategy_name == "ICHIMOKU_CLOUD":
        from strategies.ichimoku_cloud import IchimokuCloudStrategy
        return IchimokuCloudStrategy(**p)
    else:
        raise ValueError(f"Strategi tidak dikenal: {strategy_name}")
