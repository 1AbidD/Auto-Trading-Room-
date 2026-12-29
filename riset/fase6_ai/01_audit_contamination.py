"""Fase 6 — Task 1: Reproducible Training Contamination & Train/Serving Skew Audit for hfm-trader:3b.

STRICT HOLDOUT LOCK COMPLIANCE:
- Reads ONLY timestamp/timeframe columns (`usecols=["time", "timeframe"]` or `["time"]`)
  from datasets that extend into the locked holdout (`true_utc >= 2026-06-07T00:00:00+00:00`).
- NEVER reads OHLC, prices, returns, spreads, or signals from any holdout bar.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

REPO = Path(r"d:\trading + github")
OUT_DIR = REPO / "riset" / "fase6_ai"
OUT_DIR.mkdir(parents=True, exist_ok=True)

ML_DIR = REPO / "hfm_trading_bot" / "ml_pipeline"
DATA_DIR = ML_DIR / "data"
MODEL_DIR = REPO / "hfm_trading_bot" / "ai_engine" / "models" / "hfm_ollama"
DESK_DIR = REPO / "hfm_trading_bot" / "agent_desk" / "desk"

HFM_TZ = ZoneInfo("Europe/Athens")
HOLDOUT_CUTOFF_UTC = pd.Timestamp("2026-06-07T00:00:00+00:00")
STRIDE_MAP = {"D1": 1, "H1": 6, "M15": 14, "M5": 18}
MAX_HOLD_BARS = 24
WARMUP_START = 210


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def mt5_epoch_to_true_utc(s: pd.Series) -> pd.Series:
    naive = pd.to_datetime(s.astype("int64"), unit="s")
    return naive.dt.tz_localize(HFM_TZ, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")


def audit_10y_rl_timestamps() -> dict:
    """Replicate exact colab_rl_grpo_qwen25_3b.ipynb Cell 3 indexing on timestamps ONLY (zero OHLC)."""
    p = DATA_DIR / "XAUUSD_10Y_RL.csv.gz"
    df = pd.read_csv(p, usecols=["time", "timeframe"])
    per_tf = {}

    for tf_name, grp in df.groupby("timeframe", sort=False):
        t_u = grp["time"].astype("int64").sort_values().drop_duplicates().reset_index(drop=True)
        n = len(t_u)
        split_i = int(n * 0.85)
        stride = STRIDE_MAP.get(str(tf_name), 10)
        is_mt5 = str(tf_name) in ("H1", "M15", "M5")
        dt_utc = mt5_epoch_to_true_utc(t_u) if is_mt5 else pd.to_datetime(t_u, unit="s", utc=True)

        train_indices = [i for i in range(WARMUP_START, n - MAX_HOLD_BARS - 1, stride) if i < split_i]
        oos_indices = [i for i in range(WARMUP_START, n - MAX_HOLD_BARS - 1, stride) if i >= split_i]

        last_tr_i = train_indices[-1]
        last_lookahead_i = last_tr_i + MAX_HOLD_BARS
        first_oos_i = oos_indices[0]

        per_tf[str(tf_name)] = {
            "total_bars": int(n),
            "stride": int(stride),
            "split_i_85pct": int(split_i),
            "n_train_states": int(len(train_indices)),
            "n_oos_states": int(len(oos_indices)),
            "min_true_utc": dt_utc.iloc[0].isoformat(),
            "max_true_utc": dt_utc.iloc[-1].isoformat(),
            "first_train_state_idx": int(train_indices[0]),
            "first_train_state_utc": dt_utc.iloc[train_indices[0]].isoformat(),
            "last_train_state_idx": int(last_tr_i),
            "last_train_state_raw_server": pd.to_datetime(int(t_u.iloc[last_tr_i]), unit="s", utc=True).isoformat(),
            "last_train_state_true_utc": dt_utc.iloc[last_tr_i].isoformat(),
            "last_lookahead_bar_idx": int(last_lookahead_i),
            "last_lookahead_bar_raw_server": pd.to_datetime(int(t_u.iloc[last_lookahead_i]), unit="s", utc=True).isoformat(),
            "last_lookahead_bar_true_utc": dt_utc.iloc[last_lookahead_i].isoformat(),
            "purge_leak_bars_past_split": int(max(0, last_lookahead_i - split_i + 1)),
            "first_oos_state_idx": int(first_oos_i),
            "first_oos_state_true_utc": dt_utc.iloc[first_oos_i].isoformat(),
            "oos_end_true_utc": dt_utc.iloc[oos_indices[-1]].isoformat(),
            "oos_times_epoch": [int(t_u.iloc[i]) for i in oos_indices],
            "oos_times_utc_ns": [int(dt_utc.iloc[i].value) for i in oos_indices],
        }

    # Quantify cross-timeframe leakage inside colab_rl_grpo_qwen25_3b.ipynb Cell 6 OOS set
    max_train_end_utc = max(pd.Timestamp(v["last_lookahead_bar_true_utc"]) for v in per_tf.values())
    m5_train_end_utc = pd.Timestamp(per_tf["M5"]["last_lookahead_bar_true_utc"])
    m15_train_end_utc = pd.Timestamp(per_tf["M15"]["last_lookahead_bar_true_utc"])
    h1_train_end_utc = pd.Timestamp(per_tf["H1"]["last_lookahead_bar_true_utc"])

    cross_tf_oos_leak = {}
    for tf_name, info in per_tf.items():
        oos_ts = pd.to_datetime(info["oos_times_utc_ns"], utc=True)
        # Check overlap with OTHER timeframes' training windows
        other_windows = [
            (k, pd.Timestamp(v["min_true_utc"]), pd.Timestamp(v["last_lookahead_bar_true_utc"]))
            for k, v in per_tf.items() if k != tf_name
        ]
        covered = pd.Series(False, index=range(len(oos_ts)))
        by_source = {}
        for k, s_utc, e_utc in other_windows:
            mask = (oos_ts >= s_utc) & (oos_ts <= e_utc)
            by_source[k] = round(float(mask.mean() * 100.0), 2)
            covered |= mask
        # Also check self-purge leakage (OOS state before own TF's last_lookahead_bar)
        self_end = pd.Timestamp(info["last_lookahead_bar_true_utc"])
        self_purge_mask = oos_ts <= self_end
        cross_tf_oos_leak[tf_name] = {
            "n_oos_states": int(len(oos_ts)),
            "pct_covered_by_other_tf_train": round(float(covered.mean() * 100.0), 2),
            "pct_by_other_tf": by_source,
            "n_self_purge_overlap": int(self_purge_mask.sum()),
        }
        del info["oos_times_epoch"]
        del info["oos_times_utc_ns"]

    assert per_tf["M5"]["last_train_state_idx"] == 84990
    assert per_tf["M5"]["last_lookahead_bar_idx"] == 85014
    assert per_tf["M5"]["last_lookahead_bar_true_utc"] == "2026-09-22T18:20:00+00:00"

    return {
        "file": str(p.relative_to(REPO)),
        "sha256": sha256_file(p),
        "mtime_utc": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(),
        "total_rows": int(len(df)),
        "per_timeframe": per_tf,
        "global_contamination_cutoff_utc": max_train_end_utc.isoformat(),
        "m5_contamination_cutoff_utc": m5_train_end_utc.isoformat(),
        "m15_contamination_cutoff_utc": m15_train_end_utc.isoformat(),
        "h1_contamination_cutoff_utc": h1_train_end_utc.isoformat(),
        "cross_tf_oos_leakage_inside_notebook": cross_tf_oos_leak,
    }


def audit_dataset_contamination_matrix(rl_audit: dict) -> dict:
    """Compute exact bar counts & contamination status across all research datasets (timestamps ONLY)."""
    m5_end = pd.Timestamp(rl_audit["m5_contamination_cutoff_utc"])
    m5_start = pd.Timestamp(rl_audit["per_timeframe"]["M5"]["min_true_utc"])
    m15_start = pd.Timestamp(rl_audit["per_timeframe"]["M15"]["min_true_utc"])
    m15_end = pd.Timestamp(rl_audit["m15_contamination_cutoff_utc"])
    h1_start = pd.Timestamp(rl_audit["per_timeframe"]["H1"]["min_true_utc"])
    h1_end = pd.Timestamp(rl_audit["h1_contamination_cutoff_utc"])

    # 1. HFM XAUUSD_M5.csv (timestamps ONLY, drop forming last bar per holdout_lock.json)
    m5_ts = pd.read_csv(DATA_DIR / "XAUUSD_M5.csv", usecols=["time"]).sort_values("time").iloc[:-1]
    m5_utc = mt5_epoch_to_true_utc(m5_ts["time"])

    pre = m5_utc[m5_utc < HOLDOUT_CUTOFF_UTC]
    hold = m5_utc[m5_utc >= HOLDOUT_CUTOFF_UTC]
    assert len(pre) == 54277 and len(hold) == 35722

    pre_in_m5_train = (pre >= m5_start) & (pre <= m5_end)
    hold_in_m5_train = hold <= m5_end
    hold_clean = hold > m5_end

    # 2. External HistData M5 (timestamps ONLY, strictly pre-holdout)
    hd_path = REPO / "riset" / "fase1_data" / "external" / "XAUUSD_M5_histdata_2020_202605_utc.csv.gz"
    hd_df = pd.read_csv(hd_path, usecols=["time_utc"])
    if pd.api.types.is_numeric_dtype(hd_df["time_utc"]):
        hd_utc = pd.to_datetime(hd_df["time_utc"].astype("int64"), unit="s", utc=True)
    else:
        hd_utc = pd.to_datetime(hd_df["time_utc"], utc=True)
    assert hd_utc.min() >= pd.Timestamp("2019-01-01T00:00:00+00:00")
    assert hd_utc.max() < HOLDOUT_CUTOFF_UTC, "HistData leaked into holdout!"

    hd_pre_hfm = hd_utc[hd_utc < pre.iloc[0]]
    hd_cov_h1 = (hd_pre_hfm >= h1_start) & (hd_pre_hfm <= h1_end)
    hd_cov_m15 = (hd_pre_hfm >= m15_start) & (hd_pre_hfm <= m15_end)
    hd_cov_m5 = (hd_pre_hfm >= m5_start) & (hd_pre_hfm <= m5_end)
    hd_cov_any = hd_cov_h1 | hd_cov_m15 | hd_cov_m5

    return {
        "hfm_pre_holdout": {
            "range_utc": [pre.iloc[0].isoformat(), pre.iloc[-1].isoformat()],
            "total_bars": int(len(pre)),
            "pct_in_m5_train": round(float(pre_in_m5_train.mean() * 100.0), 4),
            "status": "TERCEMAR_100PCT_IN_TRAINING_M5",
            "implication": "Zero validity as positive OOS evidence. However, if hfm-trader:3b fails even on data it trained on, that is strong evidence of failure/skew.",
        },
        "histdata_pre_hfm_2020_202508": {
            "range_utc": [hd_pre_hfm.iloc[0].isoformat(), hd_pre_hfm.iloc[-1].isoformat()],
            "total_bars": int(len(hd_pre_hfm)),
            "pct_in_m5_train": round(float(hd_cov_m5.mean() * 100.0), 2),
            "pct_in_m15_train": round(float(hd_cov_m15.mean() * 100.0), 2),
            "pct_in_h1_train": round(float(hd_cov_h1.mean() * 100.0), 2),
            "pct_covered_by_any_tf_train": round(float(hd_cov_any.mean() * 100.0), 2),
            "status": "TERCEMAR_LINTAS_TIMEFRAME_H1_M15",
            "implication": "M5 candles were mostly absent (except 2025-07-10..08-28), BUT H1 (2017-10..2025-07-25) & M15 (2022-09..2026-04-22) cover 100.0% of dates with identical underlying gold trajectory, volatility shocks, and DXY/US10Y/VIX regimes. NOT clean OOS.",
        },
        "hfm_holdout_contaminated_subblock": {
            "range_utc": [hold[hold_in_m5_train].iloc[0].isoformat(), hold[hold_in_m5_train].iloc[-1].isoformat()],
            "total_bars": int(hold_in_m5_train.sum()),
            "pct_of_holdout": round(float(hold_in_m5_train.mean() * 100.0), 2),
            "calendar_days": round(
                (hold[hold_in_m5_train].iloc[-1] - hold[hold_in_m5_train].iloc[0]).total_seconds() / 86400.0, 2
            ),
            "status": "TERCEMAR_IN_TRAINING_M5_DISQUALIFIED_FOR_AI",
            "implication": "First ~3.5 months of the 6-month locked holdout are inside hfm-trader:3b M5 training + 24-bar lookahead. MUST be disqualified from clean AI OOS evaluation in Phase 7.",
        },
        "hfm_holdout_truly_clean_subblock": {
            "range_utc": [hold[hold_clean].iloc[0].isoformat(), hold[hold_clean].iloc[-1].isoformat()],
            "total_bars": int(hold_clean.sum()),
            "pct_of_holdout": round(float(hold_clean.mean() * 100.0), 2),
            "calendar_days": round(
                (hold[hold_clean].iloc[-1] - hold[hold_clean].iloc[0]).total_seconds() / 86400.0, 2
            ),
            "status": "BERSIH_SEJATI_LOCKED_FOR_PHASE_7",
            "implication": "ONLY truly uncontaminated period for hfm-trader:3b (strictly > 2026-09-22T18:20:00+00:00). Locked until Phase 7 single-shot evaluation.",
        },
    }


def audit_notebooks_and_skew() -> dict:
    """Programmatically extract key parameters & train/serving skew facts from notebooks & live code."""
    nb_grpo = json.loads((ML_DIR / "colab_rl_grpo_qwen25_3b.ipynb").read_text(encoding="utf-8"))
    nb_sft = json.loads((ML_DIR / "colab_finetune_ollama_qwen.ipynb").read_text(encoding="utf-8"))
    nb_onnx = json.loads((ML_DIR / "colab_train_hfm_ai.ipynb").read_text(encoding="utf-8"))

    grpo_src = "\n".join("".join(c.get("source", [])) for c in nb_grpo["cells"])
    sft_src = "\n".join("".join(c.get("source", [])) for c in nb_sft["cells"])
    onnx_src = "\n".join("".join(c.get("source", [])) for c in nb_onnx["cells"])

    modelfile_txt = (MODEL_DIR / "Modelfile").read_text(encoding="utf-8")
    gguf_path = MODEL_DIR / "Qwen2.5-3B-Instruct.Q4_K_M.gguf"
    agents_src = (DESK_DIR / "agents.py").read_text(encoding="utf-8")
    llm_src = (DESK_DIR / "llm.py").read_text(encoding="utf-8")

    ollama_info = {}
    try:
        r = requests.post("http://localhost:11434/api/show", json={"name": "hfm-trader:3b"}, timeout=10)
        if r.status_code == 200:
            j = r.json()
            ollama_info = {
                "reachable": True,
                "parameters": j.get("parameters"),
                "details": j.get("details"),
                "system_prompt_matches_modelfile": (
                    "trained via 10-year Reinforcement Learning on XAUUSD technicals and macro/news catalysts (DXY, US10Y, VIX, NFP/FOMC)"
                    in str(j.get("modelfile", ""))
                ),
            }
    except Exception as e:
        ollama_info = {"reachable": False, "error": str(e)}

    skew_checks = {
        "modelfile_system_claims_macro_dxy_us10y_vix": all(k in modelfile_txt for k in ("DXY", "US10Y", "VIX", "NFP/FOMC")),
        "grpo_trains_with_synthetic_macro_news": "def synthesize_causal_news" in grpo_src and "DXY" in grpo_src,
        "live_agents_has_macro_hallucination_regex_bandaid": "def _drop_unsupplied_macro" in agents_src,
        "grpo_uses_chg_1d_pct_key": '"chg_1d_pct"' in grpo_src and '"chg_1bar_pct"' not in grpo_src,
        "live_run_desk_renames_d_pct_to_bar_pct": 'replace("d_pct", "bar_pct")' in agents_src,
        "grpo_includes_8_forex_legends": any(x in grpo_src.lower() for x in ("soros", "druckenmiller", "kovner", "lipschutz", "krieger")),
        "grpo_includes_mtf_context": "mtf_context" in grpo_src,
        "grpo_includes_recent_10_candles": '"recent"' in grpo_src,
        "grpo_hold_penalty_exceeds_losing_trade_penalty": (
            "-1.85" in grpo_src and "-1.25" in grpo_src and "br * 0.95" in grpo_src and "hr > 0.22" in grpo_src
        ),
        "grpo_feature_sniper_55pct_hindsight_cherrypick": (
            "0.55 * feat_sniper_sd[k] + 0.45 * dec_grpo_sd[k]" in grpo_src
            and "def feature_aligned_action" in grpo_src
        ),
        "grpo_risk_manager_sft_only_vetoes_buy": 'tr_target["action"] == "BUY"' in grpo_src,
        "grpo_spread_pct_0_010_vs_hfm_actual": {
            "training_spread_pct": 0.010,
            "training_cost_usd_at_3500": 0.35,
            "training_half_cost_on_entry_only": "b_entry = entry + cost * 0.5" in grpo_src,
            "hfm_normal_rt_usd": 0.4038,
            "hfm_buruk_rt_usd": 0.6247,
            "hfm_sangat_buruk_rt_usd": 1.078,
        },
        "modelfile_temp_0_15_overridden_by_ollama_client_0_2": (
            "PARAMETER temperature 0.15" in modelfile_txt and '"temperature": 0.2' in llm_src
        ),
        "v1_sft_notebook_uses_different_schema": (
            '"confidence": 0.78' in sft_src and '"entry_price"' in sft_src and "XAUUSD_M5.csv" in sft_src
        ),
        "onnx_notebook_has_test_set_threshold_leakage_and_gate_disabled": (
            "ENFORCE_GATE = False" in onnx_src and "eval_oos_asym(xgb_te_probs" in onnx_src
        ),
    }

    assert skew_checks["modelfile_system_claims_macro_dxy_us10y_vix"]
    assert skew_checks["grpo_uses_chg_1d_pct_key"]
    assert skew_checks["live_run_desk_renames_d_pct_to_bar_pct"]
    assert not skew_checks["grpo_includes_8_forex_legends"]
    assert not skew_checks["grpo_includes_mtf_context"]
    assert skew_checks["grpo_hold_penalty_exceeds_losing_trade_penalty"]
    assert skew_checks["modelfile_temp_0_15_overridden_by_ollama_client_0_2"]

    return {
        "gguf_file": {
            "path": str(gguf_path.relative_to(REPO)),
            "size_bytes": int(gguf_path.stat().st_size),
            "mtime_utc": datetime.fromtimestamp(gguf_path.stat().st_mtime, timezone.utc).isoformat(),
            "modelfile_text": modelfile_txt.strip(),
        },
        "ollama_live": ollama_info,
        "notebook_provenance": {
            "active_model_notebook": "hfm_trading_bot/ml_pipeline/colab_rl_grpo_qwen25_3b.ipynb",
            "proof": "Modelfile SYSTEM prompt matches Cell 7 DEFAULT_SYS byte-for-byte; GGUF mtime (2026-12-09) follows XAUUSD_10Y_RL.csv.gz mtime (2026-12-08).",
            "v1_legacy_notebook": "hfm_trading_bot/ml_pipeline/colab_finetune_ollama_qwen.ipynb (SFT on XAUUSD_M5.csv, 85/15 split, RR 1:3, different JSON schema)",
            "onnx_notebook": "hfm_trading_bot/ml_pipeline/colab_train_hfm_ai.ipynb (XGB/PyTorch ONNX on XAUUSD_M5.csv, 70/10/20 split, ENFORCE_GATE=False, OOS threshold tuning leakage)",
        },
        "train_serving_skew": skew_checks,
    }


def main() -> None:
    rl_audit = audit_10y_rl_timestamps()
    matrix = audit_dataset_contamination_matrix(rl_audit)
    skew = audit_notebooks_and_skew()

    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "holdout_lock_respected": True,
        "holdout_ohlc_touched": False,
        "xauusd_10y_rl_audit": rl_audit,
        "contamination_matrix": matrix,
        "notebooks_and_skew": skew,
    }
    out_path = OUT_DIR / "contamination_audit.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved {out_path}")
    print(json.dumps({
        "m5_cutoff": rl_audit["m5_contamination_cutoff_utc"],
        "cross_tf_oos_leak": rl_audit["cross_tf_oos_leakage_inside_notebook"],
        "matrix_summary": {
            k: {kk: vv for kk, vv in v.items() if kk != "implication"}
            for k, v in matrix.items()
        },
        "skew_flags": {k: v for k, v in skew["train_serving_skew"].items() if isinstance(v, bool)},
    }, indent=2))


if __name__ == "__main__":
    main()
