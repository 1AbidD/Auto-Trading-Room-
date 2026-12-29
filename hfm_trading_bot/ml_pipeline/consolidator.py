"""
ml_pipeline/consolidator.py
===========================
Dataset Consolidator & Market Regime Matrix Generator (Fase 2).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("consolidator")


def classify_regime_row(row: pd.Series) -> str:
    """Mengklasifikasikan kondisi market pada baris trade."""
    rsi = float(row.get("rsi", 50.0))
    atr = float(row.get("atr", 1.0))
    close = float(row["entry_price"]) if "entry_price" in row else float(row.get("close", 1.0))
    ema_fast = float(row.get("ema_fast", close))
    ema_slow = float(row.get("ema_slow", close))
    ema_trend = float(row.get("ema_trend", close))

    # 1. Exhaustion Reversal (RSI Ekstrim)
    if rsi >= 70.0 or rsi <= 30.0:
        return "EXHAUSTION_REVERSAL"

    # 2. Strong Bullish Trend
    if ema_fast > ema_slow and ema_slow > ema_trend and close >= ema_trend:
        return "BULLISH_TREND"

    # 3. Strong Bearish Trend
    if ema_fast < ema_slow and ema_slow < ema_trend and close <= ema_trend:
        return "BEARISH_TREND"

    # 4. Volatile Expansion
    if abs(ema_fast - ema_slow) > (atr * 1.5):
        return "VOLATILE_EXPANSION"

    # 5. Choppy Sideways (Default)
    return "CHOPPY_SIDEWAYS"


def consolidate_and_generate_matrix(
    data_dir: str = "ml_pipeline/data",
    output_matrix_path: str = "ml_pipeline/data/strategy_regime_matrix.json",
    master_csv_path: str = "ml_pipeline/data/master_strategy_outcomes.csv",
) -> Dict[str, Any]:
    p_dir = Path(data_dir)
    csv_files = list(p_dir.glob("trade_outcomes_backtest*.csv"))

    if not csv_files:
        logger.warning("Tidak ada file trade_outcomes_backtest*.csv ditemukan!")
        return {}

    logger.info(f"Ditemukan {len(csv_files)} file dataset backtest untuk digabungkan:")
    dfs = []
    for f in csv_files:
        try:
            df = pd.read_csv(f)
            if not df.empty and "strategy_name" in df.columns:
                logger.info(f"  -> Memuat {f.name}: {len(df):,} baris")
                dfs.append(df)
        except Exception as e:
            logger.warning(f"  -> Gagal membaca {f.name}: {e}")

    if not dfs:
        logger.error("Semua file CSV kosong atau tidak valid.")
        return {}

    master_df = pd.concat(dfs, ignore_index=True)
    master_df = master_df.dropna(subset=["strategy_name", "outcome", "profit_points"])
    logger.info(f"Total Master Dataset Terpadu: {len(master_df):,} transaksi!")

    logger.info("Mengklasifikasikan rezim pasar untuk setiap transaksi...")
    master_df["regime"] = master_df.apply(classify_regime_row, axis=1)

    p_master = Path(master_csv_path)
    p_master.parent.mkdir(parents=True, exist_ok=True)
    master_df.to_csv(p_master, index=False)
    logger.info(f"Master dataset berhasil disimpan ke: {p_master.resolve()}")

    regimes = ["BULLISH_TREND", "BEARISH_TREND", "CHOPPY_SIDEWAYS", "VOLATILE_EXPANSION", "EXHAUSTION_REVERSAL"]
    matrix: Dict[str, Any] = {
        "generated_at": pd.Timestamp.now().isoformat(),
        "total_samples": len(master_df),
        "regimes": {},
    }

    for reg in regimes:
        reg_df = master_df[master_df["regime"] == reg]
        reg_stats: Dict[str, Any] = {
            "sample_count": len(reg_df),
            "strategies": {},
            "recommended_strategies": [],
        }

        strat_groups = reg_df.groupby("strategy_name")
        for s_name, s_df in strat_groups:
            total_t = len(s_df)
            wins = len(s_df[s_df["outcome"] == "WIN"])
            losses = len(s_df[s_df["outcome"] == "LOSS"])
            wr = (wins / total_t) * 100.0 if total_t > 0 else 0.0

            s_gwin = s_df[s_df["profit_points"] > 0]["profit_points"].sum()
            s_gloss = abs(s_df[s_df["profit_points"] < 0]["profit_points"].sum())
            pf = (s_gwin / s_gloss) if s_gloss > 0 else (999.0 if s_gwin > 0 else 0.0)
            net_pts = float(s_df["profit_points"].sum())

            reg_stats["strategies"][s_name] = {
                "total_trades": total_t,
                "wins": wins,
                "losses": losses,
                "win_rate": round(wr, 1),
                "profit_factor": round(pf, 2),
                "net_points": round(net_pts, 1),
            }

            if wr >= 62.0 and pf >= 0.98 and total_t >= 10:
                reg_stats["recommended_strategies"].append(s_name)

        reg_stats["recommended_strategies"].sort(
            key=lambda sn: (
                reg_stats["strategies"][sn]["profit_factor"],
                reg_stats["strategies"][sn]["win_rate"],
            ),
            reverse=True,
        )

        matrix["regimes"][reg] = reg_stats

    p_json = Path(output_matrix_path)
    p_json.parent.mkdir(parents=True, exist_ok=True)
    with open(p_json, "w", encoding="utf-8") as f:
        json.dump(matrix, f, indent=2)

    logger.info(f"Matriks Profil Strategi Fase 2 berhasil disimpan ke: {p_json.resolve()}")
    return matrix


if __name__ == "__main__":
    consolidate_and_generate_matrix()
