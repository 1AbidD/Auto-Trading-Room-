"""
ml_pipeline/validation.py
============================
Purged Walk-Forward Time Series Split -- validasi yang benar untuk data
trading time-series dengan label Triple Barrier.

Kenapa TIDAK BOLEH pakai sklearn KFold/train_test_split biasa:
    Label di bar i (dari labeling.py) dihitung memakai harga BAR MASA DEPAN
    (sampai max_holding_bars ke depan). Kalau split train/test dilakukan
    acak (KFold biasa), ada risiko besar TRAIN dan TEST saling "mengintip"
    -- bar training bisa memakai info yang overlap dengan window label bar
    test (atau sebaliknya). Ini disebut label leakage, dan hasilnya:
    akurasi validasi kelihatan bagus di backtest, tapi HANCUR saat live.

Solusi -- Purged Walk-Forward Split:
    1. Walk-forward: split selalu berurutan waktu (train selalu SEBELUM
       test secara kronologis), bukan diacak seperti KFold biasa.
    2. Purge: buang (purge) sejumlah bar tertentu tepat SEBELUM test-set
       start dari training set, sebesar `purge_bars` (minimal =
       max_holding_bars dari TripleBarrierConfig) -- supaya tidak ada label
       training yang window masa depannya overlap ke dalam test set.
    3. Embargo (opsional): buang beberapa bar tepat SETELAH test-set selesai
       dari fold training berikutnya, mencegah leakage arah sebaliknya.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Iterator, Tuple

import numpy as np


logger = logging.getLogger("validation")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


class ValidationError(Exception):
    """Base exception untuk error di layer validasi."""


@dataclass(frozen=True)
class PurgedWalkForwardConfig:
    n_splits: int = 5
    purge_bars: int = 16   # minimal = max_holding_bars di TripleBarrierConfig
    embargo_bars: int = 16
    min_train_size: int = 200


class PurgedWalkForwardSplit:
    """
    Generator split (train_idx, test_idx) berurutan waktu, dengan purge &
    embargo untuk mencegah label leakage dari Triple Barrier Method.

    Mengikuti pola API mirip sklearn splitter (bisa dipakai serupa
    TimeSeriesSplit), tapi custom karena butuh purge/embargo yang tidak
    ada di scikit-learn bawaan.
    """

    def __init__(self, config: PurgedWalkForwardConfig | None = None):
        self.config = config or PurgedWalkForwardConfig()

    # ------------------------------------------------------------------ #
    def split(self, n_samples: int) -> Iterator[Tuple[np.ndarray, np.ndarray]]:
        """
        Yield (train_indices, test_indices) untuk tiap fold, berurutan waktu.

        Skema: bagi data jadi (n_splits + 1) blok berurutan waktu. Fold ke-k
        pakai blok 1..k sebagai kandidat train (dengan purge di ekornya) dan
        blok (k+1) sebagai test.
        """
        cfg = self.config
        if n_samples < cfg.min_train_size + cfg.n_splits * 10:
            raise ValidationError(
                f"Jumlah sample ({n_samples}) terlalu sedikit untuk {cfg.n_splits} splits "
                f"dengan min_train_size={cfg.min_train_size}."
            )

        block_size = n_samples // (cfg.n_splits + 1)
        if block_size <= cfg.purge_bars + cfg.embargo_bars:
            raise ValidationError(
                f"block_size ({block_size}) terlalu kecil dibanding purge_bars+embargo_bars "
                f"({cfg.purge_bars + cfg.embargo_bars}). Kurangi n_splits atau tambah data."
            )

        for k in range(1, cfg.n_splits + 1):
            train_end = k * block_size
            test_start = train_end
            test_end = min((k + 1) * block_size, n_samples)

            # --- Purge: buang purge_bars terakhir dari training set ---
            purged_train_end = max(0, train_end - cfg.purge_bars)

            if purged_train_end < cfg.min_train_size:
                logger.warning(
                    f"Fold {k}: training set setelah purge ({purged_train_end}) "
                    f"< min_train_size ({cfg.min_train_size}), fold dilewati."
                )
                continue

            train_idx = np.arange(0, purged_train_end)

            # --- Embargo: buang embargo_bars pertama dari test set ---
            embargoed_test_start = min(test_start + cfg.embargo_bars, test_end)
            test_idx = np.arange(embargoed_test_start, test_end)

            if len(test_idx) == 0:
                logger.warning(f"Fold {k}: test set kosong setelah embargo, fold dilewati.")
                continue

            logger.info(
                f"Fold {k}: train=[0:{purged_train_end}] ({len(train_idx)} bar), "
                f"test=[{embargoed_test_start}:{test_end}] ({len(test_idx)} bar), "
                f"purge={cfg.purge_bars}, embargo={cfg.embargo_bars}"
            )
            yield train_idx, test_idx

    # ------------------------------------------------------------------ #
    def get_n_splits(self) -> int:
        return self.config.n_splits


# --------------------------------------------------------------------------- #
# Simulasi manual (jalankan: python -m ml_pipeline.validation)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    n_samples = 1000
    config = PurgedWalkForwardConfig(n_splits=5, purge_bars=16, embargo_bars=16, min_train_size=200)
    splitter = PurgedWalkForwardSplit(config)

    fold_count = 0
    for train_idx, test_idx in splitter.split(n_samples):
        fold_count += 1
        # --- Sanity check: pastikan tidak ada overlap & train selalu sebelum test ---
        assert train_idx.max() < test_idx.min(), "Train harus selalu sebelum test (kronologis)!"
        assert len(set(train_idx) & set(test_idx)) == 0, "Train dan test tidak boleh overlap!"
        gap = test_idx.min() - train_idx.max()
        print(f"Fold {fold_count}: train_size={len(train_idx)}, test_size={len(test_idx)}, "
              f"gap(train_end -> test_start)={gap} bar")

    print(f"\nTotal fold dihasilkan: {fold_count}")
    print("Sanity check LULUS: semua fold kronologis & tidak overlap.")