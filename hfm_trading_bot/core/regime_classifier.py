"""
core/regime_classifier.py
=========================
Real-time Market Regime Classifier untuk Fase 2.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional

from core.feature_engine import FeatureSnapshot


class MarketRegimeType(str, Enum):
    BULLISH_TREND = "BULLISH_TREND"
    BEARISH_TREND = "BEARISH_TREND"
    CHOPPY_SIDEWAYS = "CHOPPY_SIDEWAYS"
    VOLATILE_EXPANSION = "VOLATILE_EXPANSION"
    EXHAUSTION_REVERSAL = "EXHAUSTION_REVERSAL"


@dataclass
class RegimeDetectionResult:
    regime: MarketRegimeType
    description: str
    confidence: float
    features: Dict[str, float]


class MarketRegimeClassifier:
    """Classifier Real-time Rezim Pasar."""

    @staticmethod
    def classify(snapshot: FeatureSnapshot, close_price: float) -> RegimeDetectionResult:
        rsi = snapshot.rsi
        atr = snapshot.atr
        ema_fast = snapshot.ema_fast
        ema_slow = snapshot.ema_slow
        ema_trend = snapshot.ema_trend

        features = {
            "rsi": rsi,
            "atr": atr,
            "close": close_price,
            "ema_fast": ema_fast,
            "ema_slow": ema_slow,
            "ema_trend": ema_trend,
        }

        # 1. Exhaustion Reversal (RSI Ekstrim)
        if rsi >= 70.0:
            return RegimeDetectionResult(
                regime=MarketRegimeType.EXHAUSTION_REVERSAL,
                description=f"Overbought Jenuh Ekstrim (RSI {rsi:.1f} >= 70.0) -> Reversal Bearish",
                confidence=0.88,
                features=features,
            )
        if rsi <= 30.0:
            return RegimeDetectionResult(
                regime=MarketRegimeType.EXHAUSTION_REVERSAL,
                description=f"Oversold Jenuh Ekstrim (RSI {rsi:.1f} <= 30.0) -> Reversal Bullish",
                confidence=0.88,
                features=features,
            )

        # 2. Strong Bullish Trend
        is_bullish_spread = (ema_fast > ema_slow > ema_trend) and ((ema_fast - ema_trend) >= (atr * 0.25))
        if is_bullish_spread and (close_price >= ema_trend) and rsi >= 50.0:
            return RegimeDetectionResult(
                regime=MarketRegimeType.BULLISH_TREND,
                description=f"Bullish Trend Rally (EMA 9>21>50, Close > Trend EMA, RSI {rsi:.1f})",
                confidence=0.88,
                features=features,
            )

        # 3. Strong Bearish Trend
        is_bearish_spread = (ema_fast < ema_slow < ema_trend) and ((ema_trend - ema_fast) >= (atr * 0.25))
        if is_bearish_spread and (close_price <= ema_trend) and rsi <= 50.0:
            return RegimeDetectionResult(
                regime=MarketRegimeType.BEARISH_TREND,
                description=f"Bearish Trend Rally (EMA 9<21<50, Close < Trend EMA, RSI {rsi:.1f})",
                confidence=0.88,
                features=features,
            )

        # 4. Volatile Expansion
        if abs(ema_fast - ema_slow) > (atr * 1.5):
            return RegimeDetectionResult(
                regime=MarketRegimeType.VOLATILE_EXPANSION,
                description=f"High Volatility Expansion (Fast-Slow EMA Spread {abs(ema_fast - ema_slow):.2f} > 1.5x ATR)",
                confidence=0.80,
                features=features,
            )

        # 5. Choppy Sideways (Default)
        return RegimeDetectionResult(
            regime=MarketRegimeType.CHOPPY_SIDEWAYS,
            description=f"Choppy / Sideways Range (EMA Rapat, RSI Netral {rsi:.1f})",
            confidence=0.75,
            features=features,
        )
