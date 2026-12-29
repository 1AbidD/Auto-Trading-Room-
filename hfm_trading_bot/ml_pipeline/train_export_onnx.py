"""
ml_pipeline/train_export_onnx.py
===================================
Pipeline end-to-end: data historis -> fitur (identik dgn live) -> label
(Triple Barrier) -> training XGBoost dengan Purged Walk-Forward CV ->
export ke ONNX -> verifikasi inference minimal.

Jalankan:
    python -m ml_pipeline.train_export_onnx --csv ml_pipeline/data/XAUUSD_M15.csv

Kalau --csv tidak diberikan, script akan connect ke MT5 (perlu .env valid)
dan fetch data historis langsung.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import List, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, f1_score
from xgboost import XGBClassifier

from ai_engine.local_ai_engine import CLASS_LABELS, FEATURE_COLUMNS
from core.feature_engine import FeatureEngine
from core.mt5_connector import Candle
from ml_pipeline.data_acquisition import HistoricalDataFetcher
from ml_pipeline.feature_engineering import build_training_dataframe
from ml_pipeline.labeling import TripleBarrierConfig, TripleBarrierLabeler
from ml_pipeline.validation import PurgedWalkForwardConfig, PurgedWalkForwardSplit


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("train_export_onnx")


class TrainingPipelineError(Exception):
    """Base exception untuk error di pipeline training."""


# --------------------------------------------------------------------------- #
# Step 1: Load / fetch data
# --------------------------------------------------------------------------- #
def load_candles_from_csv(csv_path: str) -> List[Candle]:
    return HistoricalDataFetcher.load_from_csv(csv_path)


# --------------------------------------------------------------------------- #
# Step 2-3: Fitur + Label
# --------------------------------------------------------------------------- #
def prepare_dataset(
    candles: List[Candle],
    triple_barrier_config: TripleBarrierConfig,
) -> pd.DataFrame:
    feature_engine = FeatureEngine()
    df = build_training_dataframe(candles, feature_engine=feature_engine, include_exploratory=True)

    labeler = TripleBarrierLabeler(triple_barrier_config)
    df = labeler.label(df, atr_col="atr")
    df = TripleBarrierLabeler.drop_unlabeled_tail(df)

    # Buang juga baris awal yang fitur EMA/RSI/ATR-nya masih NaN (warm-up period)
    df = df.dropna(subset=list(FEATURE_COLUMNS)).reset_index(drop=True)

    return df


# --------------------------------------------------------------------------- #
# Step 4: Training dengan Purged Walk-Forward CV
# --------------------------------------------------------------------------- #
def train_with_walk_forward_cv(
    df: pd.DataFrame,
    validation_config: PurgedWalkForwardConfig,
) -> Tuple[XGBClassifier, List[dict]]:
    """
    Latih XGBoost dengan Purged Walk-Forward CV untuk evaluasi yang jujur
    (bebas leakage), lalu fit model FINAL di seluruh data untuk di-export.

    Returns:
        (final_model, list_of_fold_metrics)
    """
    X = df[list(FEATURE_COLUMNS)].to_numpy(dtype=np.float32)
    y = df["label"].to_numpy(dtype=np.int64)

    splitter = PurgedWalkForwardSplit(validation_config)
    fold_metrics = []

    for fold_i, (train_idx, test_idx) in enumerate(splitter.split(len(df)), start=1):
        X_train, y_train = X[train_idx], y[train_idx]
        X_test, y_test = X[test_idx], y[test_idx]

        unique_train_classes = np.unique(y_train)
        if len(unique_train_classes) < 2:
            logger.warning(
                f"Fold {fold_i} DILEWATI: training set cuma punya {len(unique_train_classes)} kelas unik "
                f"{unique_train_classes.tolist()} (kemungkinan window market terlalu sideways/tanpa variasi "
                f"label). Butuh minimal 2 kelas untuk training yang valid."
            )
            continue

        model = XGBClassifier(
            n_estimators=200,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            objective="multi:softprob",
            num_class=len(CLASS_LABELS),
            eval_metric="mlogloss",
            n_jobs=-1,
            random_state=42,
        )
        model.fit(X_train, y_train)

        y_pred = model.predict(X_test)
        acc = accuracy_score(y_test, y_pred)
        f1_macro = f1_score(y_test, y_pred, average="macro", zero_division=0)

        logger.info(f"Fold {fold_i}: accuracy={acc:.4f}, f1_macro={f1_macro:.4f}")
        logger.info(
            "\n" + classification_report(
                y_test, y_pred, target_names=list(CLASS_LABELS), zero_division=0
            )
        )

        fold_metrics.append({"fold": fold_i, "accuracy": acc, "f1_macro": f1_macro})

    if not fold_metrics:
        raise TrainingPipelineError(
            "Tidak ada fold valid dihasilkan PurgedWalkForwardSplit. "
            "Data terlalu sedikit atau konfigurasi validasi terlalu ketat."
        )

    avg_acc = float(np.mean([m["accuracy"] for m in fold_metrics]))
    avg_f1 = float(np.mean([m["f1_macro"] for m in fold_metrics]))
    logger.info(f"Rata-rata CV -- accuracy={avg_acc:.4f}, f1_macro={avg_f1:.4f}")

    if avg_acc < (1.0 / len(CLASS_LABELS)) * 1.05:
        logger.warning(
            f"PERINGATAN: rata-rata accuracy ({avg_acc:.4f}) mendekati random-guess "
            f"({1.0/len(CLASS_LABELS):.4f} untuk {len(CLASS_LABELS)} kelas). "
            f"Model kemungkinan belum punya predictive power yang berarti -- "
            f"JANGAN dipakai live sebelum evaluasi lebih lanjut / feature engineering tambahan."
        )

    # --- Fit final model di SELURUH data (dipakai untuk export) ---
    unique_full_classes = np.unique(y)
    if len(unique_full_classes) < 2:
        raise TrainingPipelineError(
            f"Seluruh dataset cuma punya {len(unique_full_classes)} kelas unik "
            f"{unique_full_classes.tolist()}. Tidak cukup variasi label untuk training model yang berarti "
            f"-- cek konfigurasi Triple Barrier (mungkin tp/sl multiplier atau max_holding_bars perlu "
            f"disesuaikan) atau tambah data historis."
        )

    final_model = XGBClassifier(
        n_estimators=200, max_depth=4, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8,
        objective="multi:softprob", num_class=len(CLASS_LABELS),
        eval_metric="mlogloss", n_jobs=-1, random_state=42,
    )
    final_model.fit(X, y)

    return final_model, fold_metrics


# --------------------------------------------------------------------------- #
# Step 5: Export ke ONNX
# --------------------------------------------------------------------------- #
def export_to_onnx(model: XGBClassifier, output_path: str) -> str:
    from onnxmltools.convert import convert_xgboost
    from onnxmltools.convert.common.data_types import FloatTensorType

    initial_types = [("float_input", FloatTensorType([None, len(FEATURE_COLUMNS)]))]
    onnx_model = convert_xgboost(model, initial_types=initial_types)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(onnx_model.SerializeToString())

    logger.info(f"Model ONNX di-export ke: {output_path}")
    return output_path


# --------------------------------------------------------------------------- #
# Step 6: Verifikasi inference minimal (single-row, ONNX vs XGBoost asli)
# --------------------------------------------------------------------------- #
def verify_onnx_inference(model: XGBClassifier, onnx_path: str, sample_row: np.ndarray) -> None:
    """
    Bandingkan output XGBoost asli vs ONNX untuk 1 baris sample -- pastikan
    hasil export konsisten sebelum dipakai live.
    """
    import onnxruntime as ort

    sklearn_proba = model.predict_proba(sample_row.reshape(1, -1))[0]

    session = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    outputs = session.run(None, {input_name: sample_row.reshape(1, -1).astype(np.float32)})

    onnx_proba_raw = outputs[1]
    if isinstance(onnx_proba_raw, list) and isinstance(onnx_proba_raw[0], dict):
        onnx_proba = np.array([onnx_proba_raw[0][i] for i in range(len(CLASS_LABELS))])
    else:
        onnx_proba = np.asarray(onnx_proba_raw).reshape(-1)

    logger.info(f"Sklearn/XGBoost proba : {sklearn_proba}")
    logger.info(f"ONNX proba            : {onnx_proba}")

    max_diff = np.max(np.abs(sklearn_proba - onnx_proba))
    if max_diff > 0.01:
        raise TrainingPipelineError(
            f"Perbedaan proba XGBoost vs ONNX terlalu besar (max_diff={max_diff:.4f}). "
            f"Export ONNX kemungkinan tidak akurat -- JANGAN dipakai live."
        )
    logger.info(f"Verifikasi ONNX vs XGBoost LULUS (max_diff={max_diff:.6f} < 0.01).")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main() -> None:
    parser = argparse.ArgumentParser(description="Training XGBoost + export ONNX untuk HFM trading bot")
    parser.add_argument("--csv", required=True, help="Path ke CSV data historis (hasil data_acquisition.py)")
    parser.add_argument("--output", default="ai_engine/models/xauusd_m15.onnx", help="Path output model .onnx")
    parser.add_argument("--tp-atr-mult", type=float, default=2.0)
    parser.add_argument("--sl-atr-mult", type=float, default=1.5)
    parser.add_argument("--max-holding-bars", type=int, default=16)
    parser.add_argument("--n-splits", type=int, default=5)
    args = parser.parse_args()

    logger.info(f"=== STEP 1: Load data historis dari {args.csv} ===")
    candles = load_candles_from_csv(args.csv)
    logger.info(f"{len(candles)} candle dimuat.")

    logger.info("=== STEP 2-3: Bangun fitur + label (Triple Barrier) ===")
    tb_config = TripleBarrierConfig(
        tp_atr_multiplier=args.tp_atr_mult,
        sl_atr_multiplier=args.sl_atr_mult,
        max_holding_bars=args.max_holding_bars,
    )
    df = prepare_dataset(candles, tb_config)
    logger.info(f"Dataset siap: {len(df)} baris berlabel.")

    logger.info("=== STEP 4: Training dengan Purged Walk-Forward CV ===")
    val_config = PurgedWalkForwardConfig(
        n_splits=args.n_splits,
        purge_bars=args.max_holding_bars,
        embargo_bars=args.max_holding_bars,
    )
    model, fold_metrics = train_with_walk_forward_cv(df, val_config)

    logger.info("=== STEP 5: Export ke ONNX ===")
    onnx_path = export_to_onnx(model, args.output)

    logger.info("=== STEP 6: Verifikasi inference ===")
    sample_row = df[list(FEATURE_COLUMNS)].iloc[-1].to_numpy(dtype=np.float32)
    verify_onnx_inference(model, onnx_path, sample_row)

    logger.info(f"=== SELESAI. Model siap dipakai: {onnx_path} ===")
    logger.info(f"Jalankan bot dengan: python run_bot.py --onnx-model {onnx_path}")


if __name__ == "__main__":
    main()