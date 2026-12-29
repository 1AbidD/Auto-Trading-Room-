"""
core/dynamic_router.py
======================
AI Dynamic Strategy Router & Meta-Controller (Fase 2).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.feature_engine import FeatureSnapshot
from core.regime_classifier import MarketRegimeClassifier, MarketRegimeType, RegimeDetectionResult


logger = logging.getLogger("dynamic_router")


DEFAULT_REGIME_STRATEGIES: Dict[str, List[str]] = {
    "BULLISH_TREND": [
        "DONCHIAN_BREAKOUT", "BOS_CHOCH", "ELLIOTT_WAVE", "ICT_KILLZONE",
        "ICHIMOKU_CLOUD", "CANDLE_PATTERN", "AI_ML"
    ],
    "BEARISH_TREND": [
        "DONCHIAN_BREAKOUT", "BOS_CHOCH", "ELLIOTT_WAVE", "ICT_KILLZONE",
        "ICHIMOKU_CLOUD", "CANDLE_PATTERN", "AI_ML"
    ],
    "CHOPPY_SIDEWAYS": [
        "ORDER_BLOCK", "BB_MEAN_REVERSION", "SNR", "FVG", "CANDLE_PATTERN", "AI_ML"
    ],
    "VOLATILE_EXPANSION": [
        "ICT_KILLZONE", "SESSION_BREAKOUT", "BOS_CHOCH", "DONCHIAN_BREAKOUT", "DXY_CORRELATION", "AI_ML"
    ],
    "EXHAUSTION_REVERSAL": [
        "DIVERGENCE", "BB_MEAN_REVERSION", "CANDLE_PATTERN", "SNR", "FIBONACCI_RETRACE", "AI_ML"
    ],
}


class DynamicStrategyRouter:
    """Meta-Controller Pengarah Strategi Dinamis Berdasarkan Rezim Pasar."""

    def __init__(self, matrix_path: str = "ml_pipeline/data/strategy_regime_matrix.json"):
        self.matrix_path = Path(matrix_path)
        self.regime_matrix: Dict[str, Any] = {}
        self.load_matrix()

    def load_matrix(self) -> None:
        if self.matrix_path.exists():
            try:
                with open(self.matrix_path, "r", encoding="utf-8") as f:
                    self.regime_matrix = json.load(f)
                logger.info(f"DynamicStrategyRouter: Matriks performa dimuat ({len(self.regime_matrix.get('regimes', {}))} rezim).")
            except Exception as e:
                logger.warning(f"Gagal memuat {self.matrix_path}: {e}")
                self.regime_matrix = {}
        else:
            logger.info("DynamicStrategyRouter: File matriks belum ada, menggunakan konfigurasi fallback bawaan.")

    def get_recommended_strategies(self, regime: MarketRegimeType) -> List[str]:
        regime_str = regime.value
        reg_data = self.regime_matrix.get("regimes", {}).get(regime_str, {})
        recs = reg_data.get("recommended_strategies", [])

        if recs and len(recs) >= 2:
            return recs

        return DEFAULT_REGIME_STRATEGIES.get(regime_str, [
            "SNR", "ORDER_BLOCK", "DONCHIAN_BREAKOUT", "BOS_CHOCH", "ELLIOTT_WAVE", "AI_ML"
        ])

    def route_strategies(
        self,
        snapshot: FeatureSnapshot,
        close_price: float,
        manual_enabled: Dict[str, bool],
        enable_ai_autopilot: bool = True,
    ) -> Tuple[RegimeDetectionResult, List[str], List[str]]:
        detection = MarketRegimeClassifier.classify(snapshot, close_price)

        if not enable_ai_autopilot:
            active = [name for name, is_on in manual_enabled.items() if is_on]
            return detection, active, []

        ai_recommended = set(self.get_recommended_strategies(detection.regime))
        active: List[str] = []
        filtered_out: List[str] = []

        for strat_name, is_manual_on in manual_enabled.items():
            if not is_manual_on:
                continue

            if strat_name in ai_recommended or strat_name == "AI_ML":
                active.append(strat_name)
            else:
                filtered_out.append(strat_name)

        if not active:
            active = [name for name, is_on in manual_enabled.items() if is_on][:3]

        return detection, active, filtered_out
