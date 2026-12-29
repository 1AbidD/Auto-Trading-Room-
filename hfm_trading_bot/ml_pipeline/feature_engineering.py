"""
ml_pipeline/feature_engineering.py
=====================================
Bangun fitur ML dari data historis untuk training.

KEPUTUSAN DESAIN PENTING -- baca ini sebelum ubah apapun di file ini:

    Fitur yang dipakai untuk TRAINING harus 100% IDENTIK dengan fitur yang
    dipakai saat LIVE INFERENCE (ai_engine/local_ai_engine.py, FEATURE_COLUMNS
    = ema_fast, ema_slow, ema_trend, rsi, atr, close). Kalau training pakai
    fitur A tapi live inference kasih fitur B, model akan mengalami
    "train/serving skew" -- prediksi di live trading jadi tidak masuk akal
    dibanding hasil training, dan bug ini SULIT terdeteksi karena kode tidak
    crash, cuma prediksinya salah diam-diam.

    Karena itu, modul ini SENGAJA jadi wrapper tipis di atas
    core.feature_engine.FeatureEngine (single source of truth), bukan
    implementasi paralel dengan rumus sendiri.

    Kolom EKSTRA (return, log_return, bb_percent_b, session Tokyo/London/NY)
    tetap dihitung & disimpan di dataset untuk EXPLORATORY ANALYSIS (mis. lihat
    korelasi fitur, uji hipotesis session-based), TAPI TIDAK dipakai sebagai
    input model XGBoost -- supaya kontrak fitur live tetap konsisten. Kalau
    nanti kamu mau menambah salah satu dari fitur ekstra ini ke model
    sungguhan, itu HARUS dilakukan sebagai perubahan tersinkronisasi di DUA
    tempat sekaligus: FEATURE_COLUMNS (local_ai_engine.py) DAN
    FeatureEngine.compute_features() (core/feature_engine.py) -- supaya live
    snapshot juga menghasilkan kolom yang sama.
"""

from __future__ import annotations

import logging
from typing import List

import numpy as np
import pandas as pd

from ai_engine.local_ai_engine import FEATURE_COLUMNS
from core.feature_engine import FeatureEngine, InsufficientDataError
from core.mt5_connector import Candle


logger = logging.getLogger("ml_feature_engineering")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


# --------------------------------------------------------------------------- #
# Session UTC hour ranges (approx, forex market convention)
# --------------------------------------------------------------------------- #
SESSION_HOURS_UTC = {
    "session_tokyo": (0, 9),
    "session_london": (7, 16),
    "session_ny": (12, 21),
}


def _add_exploratory_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Tambah kolom untuk eksplorasi/analisis -- TIDAK dipakai sebagai model input."""
    df = df.copy()
    df["extra_return"] = df["close"].pct_change()
    df["extra_log_return"] = np.log(df["close"] / df["close"].shift(1))

    bb_period = 20
    bb_std_mult = 2.0
    ma = df["close"].rolling(bb_period).mean()
    std = df["close"].rolling(bb_period).std()
    upper = ma + bb_std_mult * std
    lower = ma - bb_std_mult * std
    df["extra_bb_percent_b"] = (df["close"] - lower) / (upper - lower)

    hour = df["datetime"].dt.hour
    for col, (start, end) in SESSION_HOURS_UTC.items():
        df[f"extra_{col}"] = ((hour >= start) & (hour < end)).astype(int)

    return df


def build_training_dataframe(
    candles: List[Candle],
    feature_engine: FeatureEngine | None = None,
    include_exploratory: bool = True,
) -> pd.DataFrame:
    """
    Bangun DataFrame training lengkap: fitur inti (identik dengan live) +
    kolom eksploratif opsional.

    Args:
        candles: data historis OHLCV.
        feature_engine: instance FeatureEngine yang dipakai -- WAJIB sama
            konfigurasinya (FeatureConfig) dengan yang dipakai live, supaya
            EMA fast/slow/trend period identik. Default: FeatureConfig() bawaan.
        include_exploratory: kalau True, tambahkan kolom extra_* untuk analisis.

    Returns:
        DataFrame dengan kolom OHLCV + FEATURE_COLUMNS (kontrak live) +
        (opsional) kolom extra_*.

    Raises:
        InsufficientDataError: kalau candle historis kurang dari minimum
            yang dibutuhkan FeatureEngine.
    """
    engine = feature_engine or FeatureEngine()
    df = engine.compute_features(candles)

    missing_core = [c for c in FEATURE_COLUMNS if c not in df.columns]
    if missing_core:
        raise RuntimeError(
            f"FeatureEngine.compute_features() tidak menghasilkan kolom {missing_core} "
            f"yang dibutuhkan kontrak FEATURE_COLUMNS di local_ai_engine.py. "
            f"Cek kembali sinkronisasi antara core/feature_engine.py dan ai_engine/local_ai_engine.py."
        )

    if include_exploratory:
        df = _add_exploratory_columns(df)

    logger.info(
        f"Training dataframe dibangun: {len(df)} baris, kolom fitur inti={list(FEATURE_COLUMNS)}"
        + (f", kolom eksploratif ditambahkan." if include_exploratory else "")
    )
    return df


# --------------------------------------------------------------------------- #
# Simulasi manual (jalankan: python -m ml_pipeline.feature_engineering)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    import random

    random.seed(7)

    def generate_synthetic_candles(n: int, base_price: float = 2400.0) -> List[Candle]:
        candles = []
        price = base_price
        t = 1_700_000_000
        for i in range(n):
            drift = 0.02
            noise = random.uniform(-1.2, 1.2)
            open_p = price
            close_p = price + drift + noise
            high_p = max(open_p, close_p) + random.uniform(0, 0.8)
            low_p = min(open_p, close_p) - random.uniform(0, 0.8)
            candles.append(
                Candle(time=t + i * 900, open=open_p, high=high_p, low=low_p, close=close_p,
                       tick_volume=random.randint(50, 200), spread=2, real_volume=0)
            )
            price = close_p
        return candles

    candles = generate_synthetic_candles(500)
    df = build_training_dataframe(candles)

    print(f"Shape: {df.shape}")
    print(f"Kolom FEATURE_COLUMNS (dipakai model): {list(FEATURE_COLUMNS)}")
    print(df[list(FEATURE_COLUMNS)].tail(5))
    print(f"\nKolom eksploratif tersedia: {[c for c in df.columns if c.startswith('extra_')]}")

    assert all(c in df.columns for c in FEATURE_COLUMNS), "Kontrak fitur live TIDAK terpenuhi!"
    assert not df[list(FEATURE_COLUMNS)].tail(50).isna().any().any(), "Ada NaN di kolom fitur inti!"
    print("\nSanity check LULUS: kontrak FEATURE_COLUMNS terpenuhi, tidak ada NaN di tail.")