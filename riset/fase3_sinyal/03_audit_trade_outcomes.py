"""Fase 3 — Task 6: Strictly Descriptive Audit of trade_outcomes.csv & Reconciliation
vs agent_desk run_desk_quant M5.

CRITICAL HOLDOUT COMPLIANCE NOTICE:
  Fase 1 proved 100.0% (456/456) of rows in trade_outcomes.csv occur in 2026-08-19 .. 2026-12-23
  (strictly INSIDE/AFTER the locked 6-month holdout >= 2026-06-07T00:00:00Z).
  This script performs ONLY a descriptive audit of trade_outcomes.csv to explain WHY its
  recorded demo trades differ structurally from run_desk_quant M5. ZERO parameters, thresholds,
  or strategy decisions are tuned from trade_outcomes.csv.
"""
from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT_DIR = Path(r"d:\trading + github")
OUT_DIR = Path(__file__).resolve().parent
TRADE_OUTCOMES_PATH = ROOT_DIR / "hfm_trading_bot" / "ml_pipeline" / "data" / "trade_outcomes.csv"
HOLDOUT_LOCK_PATH = ROOT_DIR / "riset" / "fase1_data" / "holdout_lock.json"
COST_SCENARIOS_PATH = ROOT_DIR / "riset" / "fase2_eksekusi" / "cost_scenarios.json"
TZ_SERVER = ZoneInfo("Europe/Athens")


def bootstrap_ci_mean(vals: np.ndarray, n_boot: int = 2000, seed: int = 42) -> list[float]:
    vals = vals[np.isfinite(vals)]
    if len(vals) < 5:
        return [float("nan"), float("nan")]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(vals), size=(n_boot, len(vals)))
    bm = vals[idx].mean(axis=1)
    lo, hi = np.percentile(bm, [2.5, 97.5])
    return [round(float(lo), 4), round(float(hi), 4)]


def main() -> None:
    lock = json.loads(HOLDOUT_LOCK_PATH.read_text(encoding="utf-8"))
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])
    cost_json = json.loads(COST_SCENARIOS_PATH.read_text(encoding="utf-8"))
    usd_idr = float(cost_json["contract_specs"]["implied_usd_idr_rate"])

    df = pd.read_csv(TRADE_OUTCOMES_PATH)
    n_total = len(df)

    # Convert MT5 server timestamps (proven Europe/Athens in Fase 1) to True UTC
    entry_naive = pd.to_datetime(df["entry_time"], unit="s")
    exit_naive = pd.to_datetime(df["exit_time"], unit="s", errors="coerce")
    df["entry_utc"] = entry_naive.dt.tz_localize(TZ_SERVER, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")
    df["exit_utc"] = exit_naive.dt.tz_localize(TZ_SERVER, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")

    n_in_holdout = int((df["entry_utc"] >= cutoff).sum())
    assert n_in_holdout == n_total, "Unexpected pre-holdout row in trade_outcomes.csv"

    # Compute exact price-based R-multiple & planned R:R ONLY when sl > 0 (never treat sl==0 as sl_dist=entry_price!)
    is_buy = df["direction"].str.upper() == "BUY"
    has_sl = (df["sl"] > 0) & df["sl"].notna()
    has_tp = (df["tp"] > 0) & df["tp"].notna()
    sl_dist = (df["entry_price"] - df["sl"]).abs().where(has_sl, np.nan)
    tp_dist = (df["tp"] - df["entry_price"]).abs().where(has_tp, np.nan)
    df["sl_dist_usd"] = sl_dist
    df["tp_dist_usd"] = tp_dist
    df["planned_rr"] = tp_dist / sl_dist.replace(0, np.nan)
    signed_move = np.where(is_buy, df["exit_price"] - df["entry_price"], df["entry_price"] - df["exit_price"])
    df["price_pnl_usd_per_oz"] = signed_move
    df["r_price"] = signed_move / sl_dist.replace(0, np.nan)
    df["profit_usd_approx"] = df["profit"] / usd_idr

    # Classify exit type: near SL, near TP, or early/trailing/manual between SL and TP
    tol = 0.60  # $0.60 tolerance for slippage at SL/TP
    hit_sl_est = has_sl & ((df["exit_price"] - df["sl"]).abs() <= tol)
    hit_tp_est = has_tp & ((df["exit_price"] - df["tp"]).abs() <= tol)
    df["exit_kind_est"] = np.where(
        ~has_sl, "NO_SL_RECORDED_MT5_HISTORY",
        np.where(hit_sl_est, "NEAR_SL", np.where(hit_tp_est, "NEAR_TP", "EARLY_OR_TRAILING_OR_MANUAL")),
    )
    # Assign clean cohort labels
    df["cohort"] = np.where(
        df["strategy_name"] == "MANUAL",
        "B_MANUAL_magic0_sl0",
        np.where(
            df["magic_number"].fillna(-1).astype(int) == 99001,
            "C_MT5_HISTORY_magic99001_sl0",
            "A_LEGACY_MAINLOOP_BOT_sl_gt_0",
        ),
    )

    # Parse feature_snapshot_json to inspect timeframe & engine clues
    snap_keys_set = set()
    has_fallback_heuristic = df["signal_reason"].fillna("").str.contains("FALLBACK HEURISTIK", case=False)
    df["is_fallback_heuristic"] = has_fallback_heuristic
    for js in df["feature_snapshot_json"].dropna().head(50):
        try:
            snap_keys_set.update(json.loads(js).keys())
        except Exception:
            pass

    # Infer timeframe from entry_time modulo (300s=M5, 900s=M15, 3600s=H1)
    et_int = df["entry_time"].dropna().astype(np.int64)
    mod_m5 = float(np.mean((et_int % 300) == 0) * 100.0)
    mod_m15 = float(np.mean((et_int % 900) == 0) * 100.0)
    mod_h1 = float(np.mean((et_int % 3600) == 0) * 100.0)

    # Measure concurrent open position stacking (max simultaneous positions vs agent_desk limit = 1)
    events = []
    for _, row in df.dropna(subset=["entry_time", "exit_time"]).iterrows():
        events.append((float(row["entry_time"]), 1))
        events.append((float(row["exit_time"]), -1))
    events.sort(key=lambda x: (x[0], x[1]))
    cur = max_conc = 0
    for _, delta in events:
        cur += delta
        max_conc = max(max_conc, cur)

    # Entries per UTC day (vs agent_desk max 5/day)
    df["entry_date_utc"] = df["entry_utc"].dt.strftime("%Y-%m-%d")
    daily_counts = df.groupby("entry_date_utc").size()

    def _group_stats(sub: pd.DataFrame) -> dict:
        n_s = len(sub)
        wins = int((sub["outcome"] == "WIN").sum())
        losses = int((sub["outcome"] == "LOSS").sum())
        be = int((sub["outcome"] == "BREAKEVEN").sum())
        r_vals = sub["r_price"].to_numpy(dtype=float)
        r_clean = r_vals[np.isfinite(r_vals)]
        pos_idr = float(sub.loc[sub["profit"] > 0, "profit"].sum())
        neg_idr = float(-sub.loc[sub["profit"] < 0, "profit"].sum())
        pf_idr = (pos_idr / neg_idr) if neg_idr > 0 else float("inf")
        return {
            "n": int(n_s),
            "wins": wins,
            "losses": losses,
            "breakeven": be,
            "win_rate_pct": round(wins / max(1, n_s) * 100.0, 2),
            "total_profit_idr": round(float(sub["profit"].sum()), 2),
            "mean_profit_idr": round(float(sub["profit"].mean()), 2),
            "total_profit_usd_approx": round(float(sub["profit_usd_approx"].sum()), 2),
            "profit_factor_idr": round(pf_idr, 4),
            "mean_R_price": round(float(np.mean(r_clean)), 4) if len(r_clean) else None,
            "median_R_price": round(float(np.median(r_clean)), 4) if len(r_clean) else None,
            "ci95_R_price": bootstrap_ci_mean(r_clean),
            "median_sl_usd": round(float(sub["sl_dist_usd"].median()), 3) if sub["sl_dist_usd"].notna().any() else None,
            "median_tp_usd": round(float(sub["tp_dist_usd"].median()), 3) if sub["tp_dist_usd"].notna().any() else None,
            "median_planned_rr": round(float(sub["planned_rr"].median()), 3) if sub["planned_rr"].notna().any() else None,
            "n_valid_R": int(len(r_clean)),
            "mean_win_R": round(float(r_clean[r_clean > 0].mean()), 4) if np.any(r_clean > 0) else None,
            "mean_loss_R": round(float(r_clean[r_clean < 0].mean()), 4) if np.any(r_clean < 0) else None,
            "median_hold_min": round(float(sub["holding_seconds"].median() / 60.0), 2),
            "p90_hold_min": round(float(sub["holding_seconds"].quantile(0.90) / 60.0), 2),
            "early_or_trailing_exit_pct": round(float((sub["exit_kind_est"] == "EARLY_OR_TRAILING_OR_MANUAL").mean() * 100.0), 2),
        }

    # Breakdown by cohort, strategy_name, direction, month, magic_number
    by_cohort = {str(k): _group_stats(g) for k, g in df.groupby("cohort")}
    by_strategy = {str(k): _group_stats(g) for k, g in df.groupby(df["strategy_name"].fillna("MISSING"))}
    by_direction = {str(k): _group_stats(g) for k, g in df.groupby(df["direction"].fillna("MISSING"))}
    by_magic = {str(k): _group_stats(g) for k, g in df.groupby(df["magic_number"].fillna(-1).astype(int))}
    by_month = {str(k): _group_stats(g) for k, g in df.groupby(df["entry_utc"].dt.strftime("%Y-%m"))}
    by_exit_kind = df["exit_kind_est"].value_counts().to_dict()

    # Date ranges per cohort
    cohort_dates = {
        str(k): {
            "n": int(len(g)),
            "start_utc": g["entry_utc"].min().isoformat(),
            "end_utc": g["entry_utc"].max().isoformat(),
        }
        for k, g in df.groupby("cohort")
    }

    # Check exact sub-breakdown of AI_ML (fallback heuristic vs ONNX/other)
    ai_ml = df[df["strategy_name"] == "AI_ML"]
    ai_ml_fallback_n = int(ai_ml["is_fallback_heuristic"].sum())

    audit = {
        "holdout_quarantine_notice": (
            "100% of trade_outcomes.csv (456/456 rows) lies inside/after the locked 6-month holdout "
            "(>= 2026-06-07T00:00:00Z). Strictly descriptive audit only — ZERO parameter tuning."
        ),
        "overview": {
            "total_rows": int(n_total),
            "rows_in_or_after_holdout": int(n_in_holdout),
            "symbols": df["symbol"].value_counts().to_dict(),
            "statuses": df["status"].value_counts().to_dict(),
            "entry_start_utc": df["entry_utc"].min().isoformat(),
            "entry_end_utc": df["entry_utc"].max().isoformat(),
            "exit_end_utc": df["exit_utc"].max().isoformat(),
            "volumes": df["volume"].value_counts().to_dict(),
            "entry_time_mod_300s_M5_pct": round(mod_m5, 2),
            "entry_time_mod_900s_M15_pct": round(mod_m15, 2),
            "entry_time_mod_3600s_H1_pct": round(mod_h1, 2),
            "max_concurrent_open_positions": int(max_conc),
            "trading_days_count": int(len(daily_counts)),
            "max_entries_single_utc_day": int(daily_counts.max()),
            "median_entries_per_active_day": float(daily_counts.median()),
            "days_exceeding_5_entries": int((daily_counts > 5).sum()),
            "feature_snapshot_keys": sorted(snap_keys_set),
            "ai_ml_total_rows": int(len(ai_ml)),
            "ai_ml_fallback_heuristic_rows": ai_ml_fallback_n,
            "ai_ml_fallback_heuristic_pct": round(ai_ml_fallback_n / max(1, len(ai_ml)) * 100.0, 2),
            "exit_kind_distribution": {str(k): int(v) for k, v in by_exit_kind.items()},
        },
        "overall_stats": _group_stats(df),
        "by_cohort": by_cohort,
        "cohort_dates": cohort_dates,
        "by_strategy": by_strategy,
        "by_direction": by_direction,
        "by_magic_number": by_magic,
        "by_month_utc": by_month,
    }

    (OUT_DIR / "03_trade_outcomes_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(f"trade_outcomes.csv audit complete: n={n_total}, WR={audit['overall_stats']['win_rate_pct']}%, mean_R={audit['overall_stats']['mean_R_price']}, max_concurrent={max_conc}")
    print("Strategies:", list(by_strategy.keys()))


if __name__ == "__main__":
    main()
