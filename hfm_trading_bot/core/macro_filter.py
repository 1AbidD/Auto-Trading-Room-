"""
core/macro_filter.py
====================
Macro Trend Guard & Gold Seasonality Analyzer untuk bot XAUUSD.

Menghitung bias arah makro jangka panjang (Daily / D1):
  1. 200 EMA & 50 EMA pada timeframe Daily (D1)
  2. Siklus musiman tahunan emas (Gold Seasonality Index)
  3. Menghasilkan MacroBiasResult yang dipakai sebagai pembobot prioritas
     oleh SignalConsensusPrioritizer dan DynamicStrategyRouter.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from core.mt5_connector import Candle

logger = logging.getLogger("macro_filter")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


class MacroBiasType(str, Enum):
    STRONG_BULLISH = "STRONG_BULLISH"  # Close > EMA50 > EMA200
    MILD_BULLISH = "MILD_BULLISH"      # Close > EMA200 tapi < EMA50
    NEUTRAL_CHOPPY = "NEUTRAL_CHOPPY"  # Di sekitar EMA200 / sideways
    MILD_BEARISH = "MILD_BEARISH"      # Close < EMA200 tapi > EMA50
    STRONG_BEARISH = "STRONG_BEARISH"  # Close < EMA50 < EMA200


class SeasonalityBias(str, Enum):
    STRONG_BULLISH = "STRONG_BULLISH"  # Q1 (Jan-Feb: Lunar New Year & Wedding Season)
    BULLISH = "BULLISH"                # Q4 (Sept-Nov: Diwali & Year-end demand)
    NEUTRAL = "NEUTRAL"                # Mar-May, Dec
    BEARISH = "BEARISH"                # Q3 (Jun-Aug: Summer doldrums)


@dataclass
class MacroBiasResult:
    bias: MacroBiasType
    direction_score: float  # +1.0 (Strong Bullish) s/d -1.0 (Strong Bearish)
    ema_50: float
    ema_200: float
    current_close: float
    seasonality: SeasonalityBias
    seasonality_desc: str
    summary_reason: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def is_bullish_favored(self) -> bool:
        return self.bias in (MacroBiasType.STRONG_BULLISH, MacroBiasType.MILD_BULLISH)

    @property
    def is_bearish_favored(self) -> bool:
        return self.bias in (MacroBiasType.STRONG_BEARISH, MacroBiasType.MILD_BEARISH)


class MacroTrendFilter:
    """
    Filter Tren Makro Timeframe D1 & Musiman untuk instrumen XAUUSD / FX.
    Dilengkapi caching harian agar komputasi tidak diulang-ulang di setiap candle M15.
    """

    # Data empiris musiman emas 30 tahun (World Gold Council / Historical Gold Tendency)
    SEASONALITY_MAP: Dict[int, Tuple[SeasonalityBias, str, float]] = {
        1: (SeasonalityBias.STRONG_BULLISH, "Januari: Reli Tahun Baru & Pembelian Emas Fisik Imlek", 0.35),
        2: (SeasonalityBias.STRONG_BULLISH, "Februari: Puncak Musim Festival & Safe Haven Awal Tahun", 0.30),
        3: (SeasonalityBias.NEUTRAL, "Maret: Rebalancing Portofolio Akhir Q1", 0.0),
        4: (SeasonalityBias.NEUTRAL, "April: Konsolidasi Pasca-Q1", 0.05),
        5: (SeasonalityBias.NEUTRAL, "Mei: Akka Trikai Festival (India) - Permintaan Moderat", 0.05),
        6: (SeasonalityBias.BEARISH, "Juni: Summer Doldrums (Aktivitas Institusi Melambat)", -0.20),
        7: (SeasonalityBias.BEARISH, "Juli: Periode Terlemah Musiman Emas Tahunan", -0.25),
        8: (SeasonalityBias.NEUTRAL, "Agustus: Awal Akumulasi Menjelang Musim Gugur", 0.0),
        9: (SeasonalityBias.BULLISH, "September: Musim Festival India & Pembelian Perhiasan", 0.25),
        10: (SeasonalityBias.BULLISH, "Oktober: Permintaan Emas Festival Diwali & Dhanteras", 0.25),
        11: (SeasonalityBias.BULLISH, "November: Permintaan Pernikahan India & Akhir Tahun", 0.30),
        12: (SeasonalityBias.NEUTRAL, "Desember: Likuiditas Tipis Akhir Tahun / Holiday Mode", 0.0),
    }

    def __init__(self, ema_fast_period: int = 50, ema_slow_period: int = 200):
        self.ema_fast_period = ema_fast_period
        self.ema_slow_period = ema_slow_period
        self._cached_result: Optional[MacroBiasResult] = None
        self._last_evaluated_day: Optional[str] = None

    def get_gold_seasonality_bias(self, month: Optional[int] = None) -> Tuple[SeasonalityBias, str, float]:
        """Mengembalikan bias musiman emas untuk bulan tertentu (1-12)."""
        if month is None:
            month = datetime.now(timezone.utc).month
        return self.SEASONALITY_MAP.get(
            month, (SeasonalityBias.NEUTRAL, "Bulan Netral", 0.0)
        )

    def evaluate_daily_bias(
        self,
        candles_d1: List[Candle],
        force_refresh: bool = False,
    ) -> MacroBiasResult:
        """
        Mengevaluasi tren D1 dari daftar candle harian.
        Membutuhkan minimal ~50-200 candle D1.
        """
        today_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if not force_refresh and self._cached_result and self._last_evaluated_day == today_key:
            return self._cached_result

        if not candles_d1 or len(candles_d1) < 20:
            # Fallback jika candle D1 belum tersedia
            seas_bias, seas_desc, seas_score = self.get_gold_seasonality_bias()
            res = MacroBiasResult(
                bias=MacroBiasType.NEUTRAL_CHOPPY,
                direction_score=seas_score,
                ema_50=0.0,
                ema_200=0.0,
                current_close=candles_d1[-1].close if candles_d1 else 0.0,
                seasonality=seas_bias,
                seasonality_desc=seas_desc,
                summary_reason="Data D1 belum cukup (<20 candle), fallback ke netral.",
            )
            self._cached_result = res
            self._last_evaluated_day = today_key
            return res

        closes = pd.Series([c.close for c in candles_d1], dtype=float)
        current_close = float(closes.iloc[-1])

        # Hitung EMA 50 & 200
        fast_period = min(self.ema_fast_period, len(closes))
        slow_period = min(self.ema_slow_period, len(closes))

        ema_50_series = closes.ewm(span=fast_period, adjust=False).mean()
        ema_200_series = closes.ewm(span=slow_period, adjust=False).mean()

        ema_50_val = float(ema_50_series.iloc[-1])
        ema_200_val = float(ema_200_series.iloc[-1])

        # Klasifikasi Bias
        if current_close > ema_50_val > ema_200_val:
            bias = MacroBiasType.STRONG_BULLISH
            base_score = 0.85
            reason = f"D1 Strong Bullish (Harga {current_close:.2f} > EMA50 {ema_50_val:.2f} > EMA200 {ema_200_val:.2f})"
        elif current_close > ema_200_val:
            bias = MacroBiasType.MILD_BULLISH
            base_score = 0.50
            reason = f"D1 Mild Bullish (Harga {current_close:.2f} > EMA200 {ema_200_val:.2f})"
        elif current_close < ema_50_val < ema_200_val:
            bias = MacroBiasType.STRONG_BEARISH
            base_score = -0.85
            reason = f"D1 Strong Bearish (Harga {current_close:.2f} < EMA50 {ema_50_val:.2f} < EMA200 {ema_200_val:.2f})"
        elif current_close < ema_200_val:
            bias = MacroBiasType.MILD_BEARISH
            base_score = -0.50
            reason = f"D1 Mild Bearish (Harga {current_close:.2f} < EMA200 {ema_200_val:.2f})"
        else:
            bias = MacroBiasType.NEUTRAL_CHOPPY
            base_score = 0.0
            reason = f"D1 Sideways / Range-bound di sekitar EMA ({current_close:.2f})"

        # Tambahkan pengaruh musiman emas
        seas_bias, seas_desc, seas_score = self.get_gold_seasonality_bias()
        final_score = float(np.clip(base_score + (seas_score * 0.3), -1.0, 1.0))

        full_reason = f"{reason} | Musiman: {seas_desc}"

        res = MacroBiasResult(
            bias=bias,
            direction_score=round(final_score, 2),
            ema_50=round(ema_50_val, 2),
            ema_200=round(ema_200_val, 2),
            current_close=round(current_close, 2),
            seasonality=seas_bias,
            seasonality_desc=seas_desc,
            summary_reason=full_reason,
        )

        self._cached_result = res
        self._last_evaluated_day = today_key
        logger.info(f"🏛️ [MACRO D1 BIAS] {res.bias.value} (Skor: {res.direction_score:+.2f}) -> {full_reason}")
        return res
