"""
ml_pipeline/labeling.py
=========================
Triple Barrier Method -- teknik labeling standar untuk trading ML (dipakai
luas di literatur quant, mis. "Advances in Financial Machine Learning" -
Marcos Lopez de Prado) untuk menghasilkan label SELL/HOLD/BUY yang
memperhitungkan volatilitas (ATR) dan batas waktu holding, BUKAN cuma
"harga naik/turun di N-bar ke depan" yang naif.

Cara kerja untuk tiap bar i:
    - Upper barrier = close[i] + (tp_atr_multiplier * ATR[i])
    - Lower barrier = close[i] - (sl_atr_multiplier * ATR[i])
    - Vertical barrier = i + max_holding_bars

    Scan forward dari bar i+1 sampai vertical barrier:
        - Kalau high menyentuh upper barrier DULUAN -> label BUY (barrier atas
          tersentuh duluan, sinyal bullish akan profitable).
        - Kalau low menyentuh lower barrier DULUAN -> label SELL (barrier bawah
          tersentuh duluan, sinyal bearish akan profitable).
        - Kalau sampai vertical barrier tidak ada yang tersentuh -> label HOLD
          (market tidak bergerak cukup jauh ke arah manapun dalam batas waktu).

Label index HARUS sinkron dengan CLASS_LABELS di ai_engine/local_ai_engine.py:
    CLASS_LABELS = ("SELL", "HOLD", "BUY")  -> index 0=SELL, 1=HOLD, 2=BUY
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd


logger = logging.getLogger("labeling")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


# HARUS sinkron persis dengan ai_engine.local_ai_engine.CLASS_LABELS
LABEL_SELL = 0
LABEL_HOLD = 1
LABEL_BUY = 2
LABEL_NAMES = {LABEL_SELL: "SELL", LABEL_HOLD: "HOLD", LABEL_BUY: "BUY"}


class LabelingError(Exception):
    """Base exception untuk error di layer labeling."""


@dataclass(frozen=True)
class TripleBarrierConfig:
    tp_atr_multiplier: float = 2.0   # jarak upper barrier, kelipatan ATR
    sl_atr_multiplier: float = 1.5   # jarak lower barrier, kelipatan ATR (selaras RiskManager)
    max_holding_bars: int = 16       # vertical barrier, mis. 16 bar M15 = 4 jam


class TripleBarrierLabeler:
    """Menghasilkan label SELL/HOLD/BUY (0/1/2) memakai Triple Barrier Method."""

    def __init__(self, config: TripleBarrierConfig | None = None):
        self.config = config or TripleBarrierConfig()

    # ------------------------------------------------------------------ #
    def label(self, df: pd.DataFrame, atr_col: str = "atr") -> pd.DataFrame:
        """
        Tambahkan kolom 'label' (0/1/2) dan 'label_name' ke DataFrame.

        Baris di ekor data (dalam jarak max_holding_bars dari akhir) tidak
        punya cukup data masa depan untuk dievaluasi -- diberi label NaN dan
        HARUS di-drop sebelum training (lihat drop_unlabeled_tail()).

        Args:
            df: DataFrame hasil build_training_dataframe(), harus punya
                kolom 'high', 'low', 'close', dan kolom ATR.

        Returns:
            DataFrame yang sama + kolom 'label' (Int64, nullable) & 'label_name'.
        """
        required = {"high", "low", "close", atr_col}
        missing = required - set(df.columns)
        if missing:
            raise LabelingError(f"Kolom wajib hilang untuk labeling: {missing}")

        cfg = self.config
        n = len(df)
        highs = df["high"].to_numpy()
        lows = df["low"].to_numpy()
        closes = df["close"].to_numpy()
        atrs = df[atr_col].to_numpy()

        labels = np.full(n, fill_value=-1, dtype=np.int64)  # -1 = belum dilabel (placeholder)

        for i in range(n):
            if i + cfg.max_holding_bars >= n or np.isnan(atrs[i]):
                continue  # tidak cukup data masa depan / ATR masih NaN

            entry_price = closes[i]
            upper_barrier = entry_price + cfg.tp_atr_multiplier * atrs[i]
            lower_barrier = entry_price - cfg.sl_atr_multiplier * atrs[i]

            label = LABEL_HOLD  # default kalau sampai vertical barrier tidak tersentuh
            for j in range(i + 1, i + 1 + cfg.max_holding_bars):
                hit_upper = highs[j] >= upper_barrier
                hit_lower = lows[j] <= lower_barrier

                if hit_upper and hit_lower:
                    # Ambigu (bar volatil menyentuh dua-duanya) -- pakai jarak
                    # relatif open bar itu ke tiap barrier sebagai tie-breaker
                    # sederhana: barrier yang lebih dekat ke open dianggap tersentuh duluan.
                    open_j = df["open"].iloc[j]
                    dist_upper = abs(upper_barrier - open_j)
                    dist_lower = abs(open_j - lower_barrier)
                    label = LABEL_BUY if dist_upper <= dist_lower else LABEL_SELL
                    break
                elif hit_upper:
                    label = LABEL_BUY
                    break
                elif hit_lower:
                    label = LABEL_SELL
                    break

            labels[i] = label

        df = df.copy()
        df["label"] = pd.array(labels, dtype="Int64")
        df.loc[df["label"] == -1, "label"] = pd.NA
        df["label_name"] = df["label"].map(LABEL_NAMES)

        label_counts = df["label_name"].value_counts(dropna=True)
        logger.info(f"Distribusi label: {label_counts.to_dict()}")

        return df

    # ------------------------------------------------------------------ #
    @staticmethod
    def drop_unlabeled_tail(df: pd.DataFrame) -> pd.DataFrame:
        """Buang baris yang label-nya NaN (ekor data tanpa cukup future bar)."""
        before = len(df)
        result = df.dropna(subset=["label"]).reset_index(drop=True)
        result["label"] = result["label"].astype(int)
        logger.info(f"Drop {before - len(result)} baris tanpa label (ekor data).")
        return result


# --------------------------------------------------------------------------- #
# Simulasi manual (jalankan: python -m ml_pipeline.labeling)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    import random

    random.seed(11)
    n = 300
    prices = [2400.0]
    for _ in range(n - 1):
        prices.append(prices[-1] + random.uniform(-2.0, 2.2))  # sedikit bias naik

    df = pd.DataFrame({
        "time": [1_700_000_000 + i * 900 for i in range(n)],
        "open": prices,
        "high": [p + random.uniform(0, 1.5) for p in prices],
        "low": [p - random.uniform(0, 1.5) for p in prices],
        "close": [p + random.uniform(-0.3, 0.3) for p in prices],
        "atr": [3.0 + random.uniform(-0.3, 0.3) for _ in range(n)],
    })

    labeler = TripleBarrierLabeler(TripleBarrierConfig(tp_atr_multiplier=2.0, sl_atr_multiplier=1.5, max_holding_bars=16))
    labeled_df = labeler.label(df)
    clean_df = labeler.drop_unlabeled_tail(labeled_df)

    print(clean_df[["time", "close", "atr", "label", "label_name"]].head(10))
    print(f"\nTotal baris setelah drop tail: {len(clean_df)} (dari {len(df)})")
    print(f"Distribusi label:\n{clean_df['label_name'].value_counts()}")

    assert clean_df["label"].isin([0, 1, 2]).all(), "Ada label di luar {0,1,2}!"
    assert len(clean_df) == n - labeler.config.max_holding_bars, "Jumlah baris setelah drop tail tidak sesuai!"
    print("\nSanity check LULUS.")