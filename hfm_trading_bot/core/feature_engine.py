"""
core/feature_engine.py
========================
FeatureEngine -- menghitung indikator teknikal dari data OHLCV yang diambil
HFM_MT5_Connector, untuk dipakai oleh LocalAIEngine (sinyal) dan RiskManager
(ATR untuk SL/TP dinamis).

Indikator yang dihitung:
    - EMA (Exponential Moving Average) -- fast, slow, dan trend filter,
      termasuk dukungan multi-timeframe (mis. EMA H1 sebagai filter trend
      untuk sinyal M15).
    - RSI (Relative Strength Index) -- Wilder's smoothing method (sama
      dengan implementasi standar MT5/TradingView).
    - ATR (Average True Range) -- Wilder's smoothing, dipakai RiskManager
      untuk SL/TP dinamis.

Semua kalkulasi pakai pandas untuk vectorized operation (jauh lebih cepat
dibanding loop manual per-candle, penting untuk latency inference real-time).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from core.mt5_connector import Candle


logger = logging.getLogger("feature_engine")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #
class FeatureEngineError(Exception):
    """Base exception untuk error di layer feature engineering."""


class InsufficientDataError(FeatureEngineError):
    """Jumlah candle tidak cukup untuk menghitung indikator dengan valid (non-NaN)."""


# --------------------------------------------------------------------------- #
# Config & Data classes
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class FeatureConfig:
    ema_fast_period: int = 9
    ema_slow_period: int = 21
    ema_trend_period: int = 50
    rsi_period: int = 14
    atr_period: int = 14


@dataclass
class FeatureSnapshot:
    """Nilai indikator terbaru (candle paling akhir yang sudah closed)."""
    time: int
    close: float
    ema_fast: float
    ema_slow: float
    ema_trend: float
    rsi: float
    atr: float
    ema_fast_above_slow: bool
    price_above_trend_ema: bool


# --------------------------------------------------------------------------- #
# FeatureEngine
# --------------------------------------------------------------------------- #
class FeatureEngine:
    """Menghitung EMA multi-timeframe, RSI, dan ATR dari data candle."""

    def __init__(self, config: Optional[FeatureConfig] = None):
        self.config = config or FeatureConfig()

    # ------------------------------------------------------------------ #
    @staticmethod
    def candles_to_dataframe(candles: List[Candle]) -> pd.DataFrame:
        """Konversi List[Candle] (dari mt5_connector) ke pandas DataFrame."""
        if not candles:
            raise InsufficientDataError("List candle kosong, tidak bisa dikonversi ke DataFrame.")

        df = pd.DataFrame(
            [
                {
                    "time": c.time,
                    "open": c.open,
                    "high": c.high,
                    "low": c.low,
                    "close": c.close,
                    "tick_volume": c.tick_volume,
                }
                for c in candles
            ]
        )
        df["datetime"] = pd.to_datetime(df["time"], unit="s", utc=True)
        df = df.sort_values("time").reset_index(drop=True)
        return df

    # ------------------------------------------------------------------ #
    def calculate_ema(self, series: pd.Series, period: int) -> pd.Series:
        """EMA standar (span-based), identik dengan cara MT5/TradingView menghitung EMA."""
        return series.ewm(span=period, adjust=False, min_periods=period).mean()

    # ------------------------------------------------------------------ #
    def calculate_rsi(self, series: pd.Series, period: Optional[int] = None) -> pd.Series:
        """
        RSI dengan Wilder's smoothing (metode standar, sama dengan RSI bawaan MT5).

        Formula:
            RS = avg_gain / avg_loss (Wilder smoothing, alpha = 1/period)
            RSI = 100 - (100 / (1 + RS))
        """
        period = period or self.config.rsi_period
        delta = series.diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        # Wilder's smoothing == EWM dengan alpha = 1/period
        avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
        avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))

        # Kalau avg_loss == 0 (harga naik terus), RSI = 100
        rsi = rsi.where(avg_loss != 0, 100.0)
        return rsi

    # ------------------------------------------------------------------ #
    def calculate_atr(self, df: pd.DataFrame, period: Optional[int] = None) -> pd.Series:
        """
        ATR dengan Wilder's smoothing.

        True Range = max(high-low, |high-prev_close|, |low-prev_close|)
        ATR = Wilder-smoothed moving average dari True Range.
        """
        period = period or self.config.atr_period

        prev_close = df["close"].shift(1)
        tr1 = df["high"] - df["low"]
        tr2 = (df["high"] - prev_close).abs()
        tr3 = (df["low"] - prev_close).abs()

        true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = true_range.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
        return atr

    # ------------------------------------------------------------------ #
    def compute_features(self, candles: List[Candle], min_required: Optional[int] = None) -> pd.DataFrame:
        """
        Hitung semua indikator (EMA fast/slow/trend, RSI, ATR) dan kembalikan
        DataFrame lengkap dengan kolom tambahan.

        Args:
            candles: data OHLCV dari HFM_MT5_Connector.fetch_ohlcv().
            min_required: jumlah candle minimum yang dibutuhkan supaya baris
                terakhir tidak NaN. Default: max(ema_trend_period, atr_period, rsi_period) + 5.

        Raises:
            InsufficientDataError: kalau jumlah candle kurang dari minimum.
        """
        cfg = self.config
        min_required = min_required or (
            max(cfg.ema_trend_period, cfg.atr_period, cfg.rsi_period) + 5
        )

        if len(candles) < min_required:
            raise InsufficientDataError(
                f"Jumlah candle ({len(candles)}) kurang dari minimum yang dibutuhkan "
                f"({min_required}) supaya indikator valid (non-NaN) di candle terakhir. "
                f"Naikkan parameter 'count' saat fetch_ohlcv()."
            )

        df = self.candles_to_dataframe(candles)

        df["ema_fast"] = self.calculate_ema(df["close"], cfg.ema_fast_period)
        df["ema_slow"] = self.calculate_ema(df["close"], cfg.ema_slow_period)
        df["ema_trend"] = self.calculate_ema(df["close"], cfg.ema_trend_period)
        df["rsi"] = self.calculate_rsi(df["close"], cfg.rsi_period)
        df["atr"] = self.calculate_atr(df, cfg.atr_period)

        return df

    # ------------------------------------------------------------------ #
    def compute_multi_timeframe_trend(
        self,
        candles_by_timeframe: Dict[str, List[Candle]],
        ema_period: Optional[int] = None,
    ) -> Dict[str, str]:
        """
        Hitung arah trend per timeframe berdasarkan posisi close terhadap EMA
        trend filter -- berguna sebagai filter konfirmasi multi-timeframe
        (mis. hanya BUY di M15 kalau H1 juga bullish).

        Returns:
            dict {timeframe: "bullish" | "bearish" | "neutral"}
        """
        ema_period = ema_period or self.config.ema_trend_period
        result: Dict[str, str] = {}

        for tf, candles in candles_by_timeframe.items():
            try:
                df = self.candles_to_dataframe(candles)
                if len(df) < ema_period + 1:
                    result[tf] = "neutral"
                    logger.warning(
                        f"Timeframe {tf}: candle tidak cukup ({len(df)}) untuk EMA({ema_period}), "
                        f"trend diset neutral."
                    )
                    continue

                ema = self.calculate_ema(df["close"], ema_period)
                latest_close = df["close"].iloc[-1]
                latest_ema = ema.iloc[-1]

                if pd.isna(latest_ema):
                    result[tf] = "neutral"
                elif latest_close > latest_ema:
                    result[tf] = "bullish"
                elif latest_close < latest_ema:
                    result[tf] = "bearish"
                else:
                    result[tf] = "neutral"

            except InsufficientDataError:
                result[tf] = "neutral"

        return result

    # ------------------------------------------------------------------ #
    def get_latest_snapshot(self, df: pd.DataFrame) -> FeatureSnapshot:
        """Ambil nilai indikator dari candle terakhir (sudah closed) sebagai snapshot siap pakai."""
        if df.empty:
            raise InsufficientDataError("DataFrame kosong, tidak bisa ambil snapshot.")

        last = df.iloc[-1]
        for col in ("ema_fast", "ema_slow", "ema_trend", "rsi", "atr"):
            if col not in df.columns:
                raise FeatureEngineError(
                    f"Kolom '{col}' tidak ada di DataFrame. Panggil compute_features() dulu."
                )
            if pd.isna(last[col]):
                raise InsufficientDataError(
                    f"Nilai '{col}' di candle terakhir masih NaN -- data historis kurang panjang."
                )

        return FeatureSnapshot(
            time=int(last["time"]),
            close=float(last["close"]),
            ema_fast=float(last["ema_fast"]),
            ema_slow=float(last["ema_slow"]),
            ema_trend=float(last["ema_trend"]),
            rsi=float(last["rsi"]),
            atr=float(last["atr"]),
            ema_fast_above_slow=bool(last["ema_fast"] > last["ema_slow"]),
            price_above_trend_ema=bool(last["close"] > last["ema_trend"]),
        )


# --------------------------------------------------------------------------- #
# Simulasi manual dengan data sintetis (jalankan: python -m core.feature_engine)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    import math
    import random

    random.seed(42)

    def generate_synthetic_candles(n: int, base_price: float = 2400.0) -> List[Candle]:
        """Generate candle sintetis dengan trend naik + noise, untuk uji indikator."""
        candles = []
        price = base_price
        t = 1_710_000_000
        for i in range(n):
            drift = 0.15  # trend naik pelan
            noise = random.uniform(-1.5, 1.5)
            open_p = price
            close_p = price + drift + noise
            high_p = max(open_p, close_p) + random.uniform(0, 1.0)
            low_p = min(open_p, close_p) - random.uniform(0, 1.0)
            candles.append(
                Candle(
                    time=t + i * 900,
                    open=open_p,
                    high=high_p,
                    low=low_p,
                    close=close_p,
                    tick_volume=random.randint(50, 200),
                    spread=2,
                    real_volume=0,
                )
            )
            price = close_p
        return candles

    engine = FeatureEngine()

    print("=== Test 1: Insufficient data (harus raise InsufficientDataError) ===")
    short_candles = generate_synthetic_candles(10)
    try:
        engine.compute_features(short_candles)
    except InsufficientDataError as e:
        print(f"EXPECTED ERROR: {e}\n")

    print("=== Test 2: Data cukup (100 candle) ===")
    candles = generate_synthetic_candles(100)
    df = engine.compute_features(candles)
    print(df[["time", "close", "ema_fast", "ema_slow", "ema_trend", "rsi", "atr"]].tail(5))

    snapshot = engine.get_latest_snapshot(df)
    print(f"\nSnapshot terbaru: {snapshot}")

    # Sanity checks
    assert not df["rsi"].tail(20).isna().any(), "RSI tidak boleh NaN di 20 candle terakhir"
    assert (df["rsi"].dropna() >= 0).all() and (df["rsi"].dropna() <= 100).all(), "RSI harus 0-100"
    assert (df["atr"].dropna() >= 0).all(), "ATR tidak boleh negatif"
    print("\nSemua sanity check LULUS (RSI 0-100, ATR >= 0, tidak ada NaN di tail).")

    print("\n=== Test 3: Multi-timeframe trend ===")
    candles_m15 = generate_synthetic_candles(80, base_price=2400.0)
    candles_h1 = generate_synthetic_candles(80, base_price=2380.0)
    trend = engine.compute_multi_timeframe_trend({"M15": candles_m15, "H1": candles_h1})
    print(f"Trend per timeframe: {trend}")

    print("\nSimulasi selesai.")