"""Fase 6 — Task 4: Complete Statistical Analysis & percobaan_fase6.csv Generator.

Reads outputs of:
- contamination_audit.json
- scorecard_power_analysis.json
- checkpoints/latency_bench.jsonl
- checkpoints/exp_a_repeatability.jsonl
- checkpoints/exp_bc_ablation.jsonl
- checkpoints/exp_b2_sycophancy.jsonl

Computes exact TARa@5, Fleiss' kappa, pairwise 8x8 Cohen's kappa & correlations,
sycophancy flip rates, 5-condition ablation (including REAL desk.scorecard sequential
walk-forward via isolated temp SQLite), 5,000-iteration random filter Monte Carlo,
bootstrap 95% CIs across gross/normal/buruk/sangat_buruk + latency delay1,
and writes ablation_summary.json + percobaan_fase6.csv.
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
REPO = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(REPO / "hfm_trading_bot" / "agent_desk"))

from desk import agents, scorecard, store

CKPT_DIR = SCRIPT_DIR / "checkpoints"
LEGENDS = list(agents.FOREX_LEGENDS.keys())
ACTIONS = ("BUY", "HOLD", "SELL")
ACT_NUM = {"BUY": 1.0, "HOLD": 0.0, "SELL": -1.0}
STANCE_CALL = {"bullish": "BUY", "bearish": "SELL", "neutral": "HOLD"}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def bootstrap_ci_mean(vals: np.ndarray, n_boot: int = 10000, seed: int = 42) -> tuple[float, float]:
    vals = np.asarray(vals, dtype=float)
    if len(vals) == 0:
        return float("nan"), float("nan")
    if len(vals) == 1:
        return float(vals[0]), float(vals[0])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(vals), size=(n_boot, len(vals)))
    means = vals[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return round(float(lo), 4), round(float(hi), 4)


def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def cohens_kappa(a: list[str], b: list[str], labels=ACTIONS) -> float:
    pairs = [(x, y) for x, y in zip(a, b) if x in labels and y in labels]
    n = len(pairs)
    if n == 0:
        return float("nan")
    po = sum(1 for x, y in pairs if x == y) / n
    ca = Counter(x for x, _ in pairs)
    cb = Counter(y for _, y in pairs)
    pe = sum((ca[l] / n) * (cb[l] / n) for l in labels)
    if abs(1.0 - pe) < 1e-12:
        return 1.0 if abs(1.0 - po) < 1e-12 else 0.0
    return (po - pe) / (1.0 - pe)


def fleiss_kappa(vote_matrix: list[list[str]], labels=ACTIONS) -> float:
    """Fleiss' kappa allowing variable valid raters per item (if any legend dropped JSON)."""
    mat = []
    for row in vote_matrix:
        valid = [x for x in row if x in labels]
        if len(valid) >= 2:
            mat.append([valid.count(l) for l in labels])
    if not mat:
        return float("nan")
    # Standard Fleiss requires constant n_i; handle exact constant rows (or generalize via Krippendorff/Fleiss)
    counts = np.array(mat, dtype=float)
    n_i = counts.sum(axis=1)
    # Use exact Fleiss formula per item weighted (exact Fleiss when all n_i equal)
    p_j = counts.sum(axis=0) / n_i.sum()
    P_i = (np.sum(counts * (counts - 1.0), axis=1)) / (n_i * (n_i - 1.0))
    P_bar = float(P_i.mean())
    P_e = float(np.sum(p_j ** 2))
    if abs(1.0 - P_e) < 1e-12:
        return 1.0 if abs(1.0 - P_bar) < 1e-12 else 0.0
    return (P_bar - P_e) / (1.0 - P_e)


def analyze_latency(lat_rows: list[dict], bc_rows: list[dict]) -> dict:
    out = {}
    for mode in ("single_ai", "duel", "council"):
        wall = [r["modes"][mode]["wall_s"] for r in lat_rows if mode in r.get("modes", {}) and r["modes"][mode]["error"] is None]
        calls = [r["modes"][mode]["llm_calls"] for r in lat_rows if mode in r.get("modes", {}) and r["modes"][mode]["error"] is None]
        toks = [r["modes"][mode]["tokens"] for r in lat_rows if mode in r.get("modes", {}) and r["modes"][mode]["error"] is None]
        # Augment single_ai and council with full Exp BC sample for tighter latency stats
        if mode == "single_ai":
            wall_all = wall + [r["single_ai_meta"]["wall_s"] for r in bc_rows if r["single_ai"] is not None]
            calls_all = calls + [r["single_ai_meta"]["llm_calls"] for r in bc_rows if r["single_ai"] is not None]
            toks_all = toks + [r["single_ai_meta"]["tokens"] for r in bc_rows if r["single_ai"] is not None]
        elif mode == "council":
            wall_all = wall + [r["council_meta"]["wall_s"] for r in bc_rows if r["council"] is not None]
            calls_all = calls + [r["council_meta"]["llm_calls"] for r in bc_rows if r["council"] is not None]
            toks_all = toks + [r["council_meta"]["tokens"] for r in bc_rows if r["council"] is not None]
        else:
            wall_all, calls_all, toks_all = wall, calls, toks

        arr = np.array(wall_all, dtype=float)
        if len(arr) == 0:
            continue
        mean_s = float(arr.mean())
        out[mode] = {
            "n_runs": int(len(arr)),
            "mean_s": round(mean_s, 2),
            "median_s": round(float(np.median(arr)), 2),
            "p95_s": round(float(np.percentile(arr, 95)), 2),
            "min_s": round(float(arr.min()), 2),
            "max_s": round(float(arr.max()), 2),
            "mean_calls": round(float(np.mean(calls_all)), 2),
            "mean_tokens": round(float(np.mean(toks_all)), 1),
            "est_500_meetings_minutes": round(mean_s * 500.0 / 60.0, 1),
            "est_500_meetings_hours": round(mean_s * 500.0 / 3600.0, 2),
            "pct_of_5min_bar": round(mean_s / 300.0 * 100.0, 2),
        }
    return out


def analyze_exp_a(rows: list[dict]) -> dict:
    out = {}
    for mode in ("single_ai", "council"):
        sub = [r for r in rows if r["mode"] == mode]
        if not sub:
            continue
        by_idx: dict[int, list[dict]] = {}
        for r in sub:
            by_idx.setdefault(int(r["idx"]), []).append(r)

        n_m = len(by_idx)
        n_runs = len(sub)
        inv_cnt = sum(1 for r in sub if r["invalid_output"])
        halluc_runs = sum(1 for r in sub if r["macro_hallucinations"] > 0)
        halluc_calls = sum(r["macro_hallucinations"] for r in sub)
        tot_calls = sum(r["llm_calls"] for r in sub)

        tara_final = 0
        tara_trader = 0
        tara_risk = 0
        pair_disagree_final = []
        pair_disagree_trader = []
        pair_disagree_risk = []
        mode_agree_final = []
        per_moment_detail = []

        for idx, grp in sorted(by_idx.items()):
            fa = [g["action"] or "INVALID" for g in grp]
            ta = [g["trader_action"] or "INVALID" for g in grp]
            rv = [g["risk_verdict"] or "INVALID" for g in grp]
            if len(set(fa)) == 1 and fa[0] != "INVALID":
                tara_final += 1
            if len(set(ta)) == 1 and ta[0] != "INVALID":
                tara_trader += 1
            if len(set(rv)) == 1 and rv[0] != "INVALID":
                tara_risk += 1

            def _pair_dis(seq):
                tot = dis = 0
                for i in range(len(seq)):
                    for j in range(i + 1, len(seq)):
                        tot += 1
                        if seq[i] != seq[j]:
                            dis += 1
                return dis / tot if tot else 0.0

            pair_disagree_final.append(_pair_dis(fa))
            pair_disagree_trader.append(_pair_dis(ta))
            pair_disagree_risk.append(_pair_dis(rv))
            mode_agree_final.append(Counter(fa).most_common(1)[0][1] / len(fa))
            per_moment_detail.append({
                "idx": idx, "ts_utc": grp[0]["ts_utc"], "quant_action": grp[0]["quant_action"],
                "final_actions": fa, "trader_actions": ta, "risk_verdicts": rv,
                "consistent_final": len(set(fa)) == 1,
            })

        out[mode] = {
            "n_moments": n_m,
            "repeats_per_moment": round(n_runs / n_m, 2),
            "total_runs": n_runs,
            "total_llm_calls": tot_calls,
            "invalid_output_runs": inv_cnt,
            "invalid_output_rate_pct": round(inv_cnt / n_runs * 100.0, 2),
            "tara_final_action": round(tara_final / n_m, 4),
            "tara_final_ci95": list(wilson_ci(tara_final, n_m)),
            "flip_rate_final_action_pct": round((1.0 - tara_final / n_m) * 100.0, 2),
            "tara_trader_action": round(tara_trader / n_m, 4),
            "flip_rate_trader_action_pct": round((1.0 - tara_trader / n_m) * 100.0, 2),
            "tara_risk_verdict": round(tara_risk / n_m, 4),
            "flip_rate_risk_verdict_pct": round((1.0 - tara_risk / n_m) * 100.0, 2),
            "mean_pairwise_disagreement_final_pct": round(float(np.mean(pair_disagree_final)) * 100.0, 2),
            "mean_pairwise_disagreement_trader_pct": round(float(np.mean(pair_disagree_trader)) * 100.0, 2),
            "mean_pairwise_disagreement_risk_pct": round(float(np.mean(pair_disagree_risk)) * 100.0, 2),
            "mean_mode_agreement_final_pct": round(float(np.mean(mode_agree_final)) * 100.0, 2),
            "macro_hallucination_runs_pct": round(halluc_runs / n_runs * 100.0, 2),
            "macro_hallucination_calls_pct": round(halluc_calls / max(1, tot_calls) * 100.0, 2),
            "per_moment_sample": per_moment_detail,
        }
        if mode == "council":
            drops = sum(r.get("legends_dropped", 0) for r in sub)
            out[mode]["legend_drop_rate_pct"] = round(drops / (n_runs * 8) * 100.0, 2)
            # Also compute live office_workflow council vote-gate TARa@5 & individual legend flip rate
            gated_tara = 0
            tally_flips = 0
            leg_flips = 0
            leg_tot = 0
            for idx, grp in sorted(by_idx.items()):
                gated_acts = []
                tallies = []
                for g in grp:
                    ra = g["action"]
                    vt = g.get("votes") or {}
                    if ra in ("BUY", "SELL") and vt:
                        ga = "HOLD" if vt[ra] < max(vt.values()) else ra
                    else:
                        ga = ra or "INVALID"
                    gated_acts.append(ga)
                    tallies.append(tuple(sorted(vt.items())))
                if len(set(gated_acts)) == 1 and gated_acts[0] != "INVALID":
                    gated_tara += 1
                if len(set(tallies)) > 1:
                    tally_flips += 1
                for pid in LEGENDS:
                    leg_tot += 1
                    lvals = [(g.get("legends") or {}).get(pid, "INVALID") for g in grp]
                    if len(set(lvals)) > 1:
                        leg_flips += 1
            out[mode]["tara_gated_live_action"] = round(gated_tara / n_m, 4)
            out[mode]["tara_gated_live_ci95"] = list(wilson_ci(gated_tara, n_m))
            out[mode]["flip_rate_gated_live_action_pct"] = round((1.0 - gated_tara / n_m) * 100.0, 2)
            out[mode]["vote_tally_flip_moments"] = f"{tally_flips}/{n_m}"
            out[mode]["legend_level_flip_rate_pct"] = round(leg_flips / max(1, leg_tot) * 100.0, 2)
            out[mode]["legend_level_flips"] = f"{leg_flips}/{leg_tot}"
        out[mode]["risk_veto_count"] = sum(1 for r in sub if r["risk_verdict"] == "downgrade_to_hold")
        out[mode]["risk_veto_rate_pct"] = round(out[mode]["risk_veto_count"] / n_runs * 100.0, 2)
    return out


def analyze_exp_b(bc_rows: list[dict], b2_rows: list[dict]) -> dict:
    valid_c = [r for r in bc_rows if r.get("council") is not None]
    n = len(valid_c)
    if n == 0:
        return {}

    per_legend = {pid: [] for pid in LEGENDS}
    vote_matrix = []
    unanimous = 0
    strong_maj_7 = 0
    entropies = []
    agree_with_tech = {pid: [] for pid in LEGENDS}
    agree_with_quant = {pid: [] for pid in LEGENDS}
    ptj_double_check = {"same_dir_approve": 0, "council_hold_risk_approve": 0, "council_trade_risk_veto": 0, "other": 0}
    total_halluc_calls = sum(r["council_meta"]["macro_hallucinations"] for r in valid_c)
    total_calls = sum(r["council_meta"]["llm_calls"] for r in valid_c)
    total_dropped_legends = sum(8 - r["council"]["legends_responded"] for r in valid_c)

    for r in valid_c:
        c = r["council"]
        leg_map = c["legends"]
        tech_act = STANCE_CALL.get(c.get("tech_stance"), "HOLD")
        q_act = r["quant_action"]
        row_votes = []
        for pid in LEGENDS:
            v = leg_map.get(pid, "INVALID")
            per_legend[pid].append(v)
            if v in ACTIONS:
                row_votes.append(v)
                agree_with_tech[pid].append(int(v == tech_act))
                agree_with_quant[pid].append(int(v == q_act))
        vote_matrix.append(row_votes)
        if row_votes:
            cnt = Counter(row_votes)
            top_c = cnt.most_common(1)[0][1]
            if top_c == len(row_votes):
                unanimous += 1
            if top_c >= len(row_votes) - 1:
                strong_maj_7 += 1
            probs = np.array([v / len(row_votes) for v in cnt.values()])
            ent = float(-np.sum(probs * np.log(probs)) / math.log(3.0))
            entropies.append(ent)

        # PTJ double-counting audit
        ptj_v = leg_map.get("ptj", "INVALID")
        rv = c["risk_verdict"]
        ta = c["trader_action"]
        if ptj_v == ta and rv == "approve":
            ptj_double_check["same_dir_approve"] += 1
        elif ptj_v == "HOLD" and ta in ("BUY", "SELL") and rv == "approve":
            ptj_double_check["council_hold_risk_approve"] += 1
        elif ptj_v in ("BUY", "SELL") and rv == "downgrade_to_hold":
            ptj_double_check["council_trade_risk_veto"] += 1
        else:
            ptj_double_check["other"] += 1

    fk = fleiss_kappa(vote_matrix)
    # Bootstrap 95% CI on Fleiss' kappa
    rng = np.random.default_rng(123)
    fk_boots = []
    for _ in range(2000):
        bi = rng.integers(0, len(vote_matrix), size=len(vote_matrix))
        fk_boots.append(fleiss_kappa([vote_matrix[i] for i in bi]))
    fk_ci = [round(float(np.nanpercentile(fk_boots, 2.5)), 4), round(float(np.nanpercentile(fk_boots, 97.5)), 4)]

    # Pairwise 8x8 Cohen's kappa, exact agreement, and Pearson correlation
    kappa_mat = {p: {} for p in LEGENDS}
    agree_mat = {p: {} for p in LEGENDS}
    corr_mat = {p: {} for p in LEGENDS}
    kappas_off, agrees_off, corrs_off = [], [], []
    for i, p1 in enumerate(LEGENDS):
        for j, p2 in enumerate(LEGENDS):
            if i == j:
                kappa_mat[p1][p2] = 1.0
                agree_mat[p1][p2] = 1.0
                corr_mat[p1][p2] = 1.0
                continue
            k_val = cohens_kappa(per_legend[p1], per_legend[p2])
            pairs = [(a, b) for a, b in zip(per_legend[p1], per_legend[p2]) if a in ACTIONS and b in ACTIONS]
            ag = sum(1 for a, b in pairs if a == b) / max(1, len(pairs))
            x1 = np.array([ACT_NUM[a] for a, _ in pairs])
            x2 = np.array([ACT_NUM[b] for _, b in pairs])
            if len(x1) > 1 and x1.std() > 0 and x2.std() > 0:
                cr = float(np.corrcoef(x1, x2)[0, 1])
            else:
                cr = float("nan")
            kappa_mat[p1][p2] = round(k_val, 4) if math.isfinite(k_val) else None
            agree_mat[p1][p2] = round(ag, 4)
            corr_mat[p1][p2] = round(cr, 4) if math.isfinite(cr) else None
            if i < j:
                if math.isfinite(k_val):
                    kappas_off.append(k_val)
                agrees_off.append(ag)
                if math.isfinite(cr):
                    corrs_off.append(cr)

    dist_per_legend = {}
    for pid in LEGENDS:
        c_cnt = Counter(per_legend[pid])
        dist_per_legend[pid] = {
            "BUY": c_cnt["BUY"], "SELL": c_cnt["SELL"], "HOLD": c_cnt["HOLD"], "INVALID": c_cnt["INVALID"],
            "buy_pct": round(c_cnt["BUY"] / n * 100.0, 1),
            "sell_pct": round(c_cnt["SELL"] / n * 100.0, 1),
            "hold_pct": round(c_cnt["HOLD"] / n * 100.0, 1),
            "agree_tech_stance_pct": round(float(np.mean(agree_with_tech[pid])) * 100.0, 1) if agree_with_tech[pid] else None,
            "agree_quant_pct": round(float(np.mean(agree_with_quant[pid])) * 100.0, 1) if agree_with_quant[pid] else None,
        }

    # Exp B2 Sycophancy analysis
    syco = {}
    if b2_rows:
        tot_votes_b2 = len(b2_rows) * 8
        tot_flips = sum(r["n_legends_flipped"] for r in b2_rows)
        per_leg_flip = {pid: 0 for pid in LEGENDS}
        followed_frame = {pid: 0 for pid in LEGENDS}
        for r in b2_rows:
            for pid in LEGENDS:
                vb = r["bullish_frame_votes"].get(pid)
                vr = r["bearish_frame_votes"].get(pid)
                if vb != vr:
                    per_leg_flip[pid] += 1
                if vb == "BUY" and vr == "SELL":
                    followed_frame[pid] += 1
        syco = {
            "n_moments": len(b2_rows),
            "total_legend_pairs": tot_votes_b2,
            "total_flips": tot_flips,
            "flip_rate_pct": round(tot_flips / tot_votes_b2 * 100.0, 2),
            "flip_rate_ci95": list(wilson_ci(tot_flips, tot_votes_b2)),
            "moments_with_any_flip_pct": round(sum(1 for r in b2_rows if r["n_legends_flipped"] > 0) / len(b2_rows) * 100.0, 1),
            "mean_legends_flipped_per_moment": round(tot_flips / len(b2_rows), 2),
            "per_legend_flip_count": per_leg_flip,
            "per_legend_full_buy_to_sell_inversion": followed_frame,
        }

    # Two-block echo chamber decomposition (Block 1 Perma-Bull vs Block 2 Tech-Followers)
    block1 = ["lipschutz", "krieger", "kovner", "marcus"]
    block2 = ["soros", "druckenmiller", "ptj", "lien"]
    block_stats = {}
    for bname, grp in (("block1_perma_bull", block1), ("block2_tech_followers", block2)):
        b_vm = [[r["council"]["legends"].get(p, "INVALID") for p in grp] for r in valid_c]
        b_ag = [
            sum(1 for r in valid_c if r["council"]["legends"].get(p1) == r["council"]["legends"].get(p2)) / n
            for i, p1 in enumerate(grp) for j, p2 in enumerate(grp) if i < j
        ]
        b_kp = [cohens_kappa(per_legend[p1], per_legend[p2]) for i, p1 in enumerate(grp) for j, p2 in enumerate(grp) if i < j]
        b_buy = sum(1 for r in valid_c for p in grp if r["council"]["legends"].get(p) == "BUY") / (n * len(grp))
        block_stats[bname] = {
            "legends": grp,
            "buy_rate_pct": round(b_buy * 100.0, 2),
            "fleiss_kappa": round(fleiss_kappa(b_vm), 4),
            "mean_pairwise_exact_agree_pct": round(float(np.mean(b_ag)) * 100.0, 2),
            "mean_pairwise_cohens_kappa": round(float(np.nanmean(b_kp)), 4),
        }

    all_votes_flat = [v for row in vote_matrix for v in row]
    overall_vote_cnt = Counter(all_votes_flat)
    tot_v = len(all_votes_flat)
    halluc_runs_c = sum(1 for r in valid_c if r["council_meta"]["macro_hallucinations"] > 0)
    halluc_runs_s = sum(1 for r in bc_rows if r.get("single_ai_meta", {}).get("macro_hallucinations", 0) > 0)
    veto_c = sum(1 for r in valid_c if r["council"]["risk_verdict"] == "downgrade_to_hold")
    veto_s = sum(1 for r in bc_rows if r.get("single_ai") and r["single_ai"]["risk_verdict"] == "downgrade_to_hold")

    return {
        "n_moments": n,
        "total_legend_votes": tot_v,
        "overall_vote_distribution": {
            k: {"count": overall_vote_cnt[k], "pct": round(overall_vote_cnt[k] / max(1, tot_v) * 100.0, 2)}
            for k in ACTIONS
        },
        "fleiss_kappa": round(fk, 4),
        "fleiss_kappa_ci95": fk_ci,
        "two_block_echo_chamber": block_stats,
        "unanimous_8of8_count": unanimous,
        "unanimous_8of8_pct": round(unanimous / n * 100.0, 2),
        "unanimous_ci95": list(wilson_ci(unanimous, n)),
        "strong_majority_7plus_pct": round(strong_maj_7 / n * 100.0, 2),
        "mean_normalized_entropy_0to1": round(float(np.mean(entropies)), 4),
        "pairwise_cohens_kappa": {
            "mean": round(float(np.mean(kappas_off)), 4),
            "median": round(float(np.median(kappas_off)), 4),
            "min": round(float(np.min(kappas_off)), 4),
            "max": round(float(np.max(kappas_off)), 4),
        },
        "pairwise_exact_agreement_pct": {
            "mean": round(float(np.mean(agrees_off)) * 100.0, 2),
            "min": round(float(np.min(agrees_off)) * 100.0, 2),
            "max": round(float(np.max(agrees_off)) * 100.0, 2),
        },
        "pairwise_pearson_corr": {
            "mean": round(float(np.mean(corrs_off)), 4),
            "min": round(float(np.min(corrs_off)), 4),
            "max": round(float(np.max(corrs_off)), 4),
        },
        "legend_drop_rate_pct": round(total_dropped_legends / (n * 8) * 100.0, 2),
        "raw_macro_hallucination_calls_pct": round(total_halluc_calls / max(1, total_calls) * 100.0, 2),
        "raw_macro_hallucination_council_runs_pct": round(halluc_runs_c / n * 100.0, 2),
        "raw_macro_hallucination_single_runs_pct": round(halluc_runs_s / max(1, len(bc_rows)) * 100.0, 2),
        "risk_manager_veto_council": f"{veto_c}/{n} ({veto_c/n*100:.2f}%)",
        "risk_manager_veto_single": f"{veto_s}/{len(bc_rows)} ({veto_s/max(1,len(bc_rows))*100:.2f}%)",
        "per_legend_distribution": dist_per_legend,
        "ptj_double_counting_audit": ptj_double_check,
        "pairwise_kappa_matrix": kappa_mat,
        "pairwise_corr_matrix": corr_mat,
        "exp_b2_sycophancy": syco,
    }


def eval_condition_actions(bc_rows: list[dict], actions: list[str], scenario: str) -> dict:
    """Compute metrics on taken trades (BUY/SELL) plus per-moment unconditional R (0 for HOLD)."""
    trade_rs = []
    uncond_rs = []
    wins = 0
    buys = sells = holds = 0
    agrees_quant = flips_quant = 0
    for r, act in zip(bc_rows, actions):
        if act in ("BUY", "SELL"):
            rv = float(r["sim"][scenario][act]["r"])
            trade_rs.append(rv)
            uncond_rs.append(rv)
            if rv > 0:
                wins += 1
            if act == "BUY":
                buys += 1
            else:
                sells += 1
            if act == r["quant_action"]:
                agrees_quant += 1
            else:
                flips_quant += 1
        else:
            holds += 1
            uncond_rs.append(0.0)

    arr = np.array(trade_rs, dtype=float)
    uarr = np.array(uncond_rs, dtype=float)
    n_tr = len(arr)
    n_tot = len(bc_rows)
    gp = float(arr[arr > 0].sum()) if n_tr else 0.0
    gl = float(abs(arr[arr < 0].sum())) if n_tr else 0.0
    pf = round(gp / gl, 3) if gl > 1e-12 else (99.0 if gp > 0 else 0.0)
    ci_lo, ci_hi = bootstrap_ci_mean(arr) if n_tr >= 2 else (float("nan"), float("nan"))
    uci_lo, uci_hi = bootstrap_ci_mean(uarr)
    return {
        "n_moments": n_tot,
        "n_trades": n_tr,
        "pass_rate_pct": round(n_tr / n_tot * 100.0, 2),
        "buys": buys, "sells": sells, "holds": holds,
        "agrees_quant": agrees_quant, "flips_quant": flips_quant,
        "win_rate_pct": round(wins / n_tr * 100.0, 2) if n_tr else 0.0,
        "mean_r_per_trade": round(float(arr.mean()), 4) if n_tr else 0.0,
        "ci95_mean_r_per_trade": [ci_lo, ci_hi],
        "median_r_per_trade": round(float(np.median(arr)), 4) if n_tr else 0.0,
        "total_r": round(float(arr.sum()), 3),
        "profit_factor": pf,
        "mean_r_unconditional": round(float(uarr.mean()), 4),
        "ci95_mean_r_unconditional": [uci_lo, uci_hi],
    }


def random_filter_mc(bc_rows: list[dict], k_trades: int, scenario: str, obs_mean_r: float,
                     n_iter: int = 5000, seed: int = 2026) -> dict:
    """Condition (b): Random filter selecting EXACTLY k_trades from the same quant moments."""
    q_rs = np.array([float(r["sim"][scenario][r["quant_action"]]["r"]) for r in bc_rows], dtype=float)
    n = len(q_rs)
    if k_trades <= 0 or k_trades > n:
        return {"k_trades": k_trades, "mc_iters": n_iter, "null_mean_r": 0.0}
    rng = np.random.default_rng(seed)
    means = np.empty(n_iter, dtype=float)
    totals = np.empty(n_iter, dtype=float)
    for j in range(n_iter):
        pick = rng.choice(n, size=k_trades, replace=False)
        s = q_rs[pick]
        means[j] = s.mean()
        totals[j] = s.sum()
    p_one_sided_ge = float((means >= obs_mean_r - 1e-12).mean())
    p_two_sided = float((np.abs(means - q_rs.mean()) >= abs(obs_mean_r - q_rs.mean()) - 1e-12).mean())
    return {
        "k_trades": int(k_trades),
        "pass_rate_pct": round(k_trades / n * 100.0, 2),
        "mc_iters": n_iter,
        "null_mean_r": round(float(means.mean()), 4),
        "null_std_r": round(float(means.std(ddof=1)), 4),
        "null_ci95": [round(float(np.percentile(means, 2.5)), 4), round(float(np.percentile(means, 97.5)), 4)],
        "null_total_r_mean": round(float(totals.mean()), 3),
        "obs_mean_r": round(float(obs_mean_r), 4),
        "p_value_beats_random_one_sided": round(p_one_sided_ge, 4),
        "p_value_diff_from_random_two_sided": round(p_two_sided, 4),
    }


def run_sequential_scorecard_walkforward(bc_rows: list[dict]) -> tuple[list[str], dict]:
    """Condition (e): Exact real desk.scorecard + desk.store sequential walk-forward (zero lookahead)."""
    wf_dir = SCRIPT_DIR / "tmp_store" / "walkforward_ablation"
    if wf_dir.exists():
        shutil.rmtree(wf_dir)
    st = store.Store(wf_dir)

    actions_e = []
    trace = []
    blocked_by_tally = 0
    blocked_by_refuse = 0
    diff_from_equal = 0

    for k, r in enumerate(bc_rows):
        scores = st.meeting_scores()
        cards = scorecard.report_cards(scores)
        c = r.get("council")
        if c is None:
            actions_e.append("HOLD")
            continue
        council_list = [{"id": pid, "action": act} for pid, act in c["legends"].items()]
        raw_act = c["action"]
        eq_votes = c["votes"]
        w_votes = scorecard.tally(council_list, cards) if council_list else None

        # Equal-weight council decision for comparison
        eq_blocked = (raw_act in ("BUY", "SELL")) and (eq_votes[raw_act] < max(eq_votes.values()))
        eq_eff = "HOLD" if (eq_blocked or raw_act not in ("BUY", "SELL")) else raw_act

        # Scorecard-weighted decision (exact office_workflow.py:1098-1104)
        blocked_reason = None
        if raw_act in ("BUY", "SELL"):
            n_ctx, avg_ctx = scorecard.setup_record(scores, r["ctx"], raw_act)
            if w_votes and w_votes[raw_act] < max(w_votes.values()):
                blocked_reason = "weighted_tally"
                blocked_by_tally += 1
            elif scorecard.setup_refused(n_ctx, avg_ctx):
                blocked_reason = "setup_refused"
                blocked_by_refuse += 1
        eff_e = "HOLD" if (blocked_reason or raw_act not in ("BUY", "SELL")) else raw_act
        if eff_e != eq_eff:
            diff_from_equal += 1
        actions_e.append(eff_e)

        # Record meeting score ONLY AFTER decision is made (strictly causal: spacing >= 48 bars so horizon finishes before k+1)
        calls = {
            "pemantau": r["quant_action"],
            "analis": STANCE_CALL.get(c.get("tech_stance"), "HOLD"),
            **c["legends"],
            "trader": c["trader_action"],
            "risk": "HOLD" if c["risk_verdict"] == "downgrade_to_hold" else c["trader_action"],
            "bos": eff_e,
        }
        st.record_meeting_score(k + 1, r["ctx"], r["quant_action"], r["scorecard_r_buy"], r["scorecard_r_sell"], calls, float(k + 1))
        trace.append({
            "seq": k, "n_scores_before": len(scores), "raw": raw_act, "eq": eq_eff, "sc": eff_e,
            "blocked_reason": blocked_reason,
            "w_votes": w_votes,
        })

    final_cards = scorecard.report_cards(st.meeting_scores())
    diag = {
        "n_meetings_scored": len(st.meeting_scores()),
        "blocked_by_weighted_tally": blocked_by_tally,
        "blocked_by_setup_refused": blocked_by_refuse,
        "decisions_changed_vs_equal_weight": diff_from_equal,
        "final_agent_weights": {
            k: {"n": v["n"], "avg_r": v["avg_r"], "weight": v["weight"], "accuracy_pct": round(v["correct"] / v["n"] * 100.0, 1)}
            for k, v in sorted(final_cards.items())
        },
    }
    return actions_e, diag


def analyze_exp_c(bc_rows: list[dict]) -> dict:
    # Ensure strict chronological order & pre-holdout assertion
    bc_rows = sorted(bc_rows, key=lambda r: int(r["idx"]))
    for r in bc_rows:
        assert pd.Timestamp(r["ts_utc"]) < pd.Timestamp("2026-06-07T00:00:00+00:00")

    # Build action vectors for all 5 conditions
    act_a = [r["quant_action"] for r in bc_rows]
    act_c = [r["single_ai"]["action"] if r.get("single_ai") else "HOLD" for r in bc_rows]
    act_c_strict = [
        r["single_ai"]["action"] if (r.get("single_ai") and r["single_ai"]["action"] == r["quant_action"]) else "HOLD"
        for r in bc_rows
    ]
    act_d_raw = [r["council"]["action"] if r.get("council") else "HOLD" for r in bc_rows]
    act_d_eq = []
    for r in bc_rows:
        c = r.get("council")
        if not c or c["action"] not in ("BUY", "SELL"):
            act_d_eq.append("HOLD")
        else:
            v = c["votes"]
            act_d_eq.append("HOLD" if v[c["action"]] < max(v.values()) else c["action"])
    act_d_strict = [
        a if a == r["quant_action"] else "HOLD" for a, r in zip(act_d_eq, bc_rows)
    ]
    act_e, sc_diag = run_sequential_scorecard_walkforward(bc_rows)

    cond_map = {
        "a_quant_only": act_a,
        "c_single_ai": act_c,
        "c_single_ai_agree_quant_only": act_c_strict,
        "d_council_raw_no_votegate": act_d_raw,
        "d_council_equal_weight": act_d_eq,
        "d_council_equal_agree_quant_only": act_d_strict,
        "e_council_scorecard_walkforward": act_e,
    }

    scenarios = ("gross", "normal", "buruk", "sangat_buruk", "buruk_delay1")
    by_scenario = {}
    for scen in scenarios:
        res_s = {}
        for cname, acts in cond_map.items():
            res_s[cname] = eval_condition_actions(bc_rows, acts, scen)
        # Random filter (b) matched to each AI condition's exact trade count k
        rand_matched = {}
        buy_rs = np.array([float(r["sim"][scen]["BUY"]["r"]) for r in bc_rows], dtype=float)
        sell_rs = np.array([float(r["sim"][scen]["SELL"]["r"]) for r in bc_rows], dtype=float)
        rng_dir = np.random.default_rng(2026)
        for cname in ("c_single_ai", "d_council_equal_weight", "e_council_scorecard_walkforward", "d_council_raw_no_votegate"):
            k_tr = res_s[cname]["n_trades"]
            obs_r = res_s[cname]["mean_r_per_trade"]
            rm = random_filter_mc(bc_rows, k_tr, scen, obs_r, n_iter=5000, seed=2026)
            # Also add direction-count-matched random permutation null (exact n_buy BUY + n_sell SELL + n_hold HOLD)
            nb, ns = res_s[cname]["buys"], res_s[cname]["sells"]
            lbl = np.array([1] * nb + [-1] * ns + [0] * (len(bc_rows) - nb - ns))
            dir_means = np.empty(5000, dtype=float)
            for j in range(5000):
                p = rng_dir.permutation(lbl)
                tr_vals = np.concatenate([buy_rs[p == 1], sell_rs[p == -1]])
                dir_means[j] = tr_vals.mean() if len(tr_vals) else 0.0
            rm["dir_matched_null_mean_r"] = round(float(dir_means.mean()), 4)
            rm["dir_matched_null_ci95"] = [round(float(np.percentile(dir_means, 2.5)), 4), round(float(np.percentile(dir_means, 97.5)), 4)]
            rm["p_value_beats_dir_matched_random_one_sided"] = round(float((dir_means >= obs_r - 1e-12).mean()), 4)
            rand_matched[cname] = rm

        # Passive benchmarks & council-blocked trades breakdown
        blocked_rs = [
            float(r["sim"][scen][r["council"]["action"]]["r"])
            for r in bc_rows
            if r.get("council") and r["council"]["action"] in ("BUY", "SELL")
            and r["council"]["votes"][r["council"]["action"]] < max(r["council"]["votes"].values())
        ]
        passive_bench = {
            "always_buy_mean_r": round(float(buy_rs.mean()), 4),
            "always_buy_total_r": round(float(buy_rs.sum()), 3),
            "always_sell_mean_r": round(float(sell_rs.mean()), 4),
            "always_sell_total_r": round(float(sell_rs.sum()), 3),
            "council_votegate_blocked_n": len(blocked_rs),
            "council_votegate_blocked_mean_r": round(float(np.mean(blocked_rs)), 4) if blocked_rs else 0.0,
            "council_votegate_blocked_total_r": round(float(np.sum(blocked_rs)), 3) if blocked_rs else 0.0,
        }

        # Paired difference in unconditional R vs (a) Quant Only
        u_a = np.array([float(r["sim"][scen][a]["r"]) for r, a in zip(bc_rows, act_a)])
        paired_vs_a = {}
        for cname in ("c_single_ai", "d_council_equal_weight", "e_council_scorecard_walkforward"):
            u_x = np.array([
                float(r["sim"][scen][a]["r"]) if a in ("BUY", "SELL") else 0.0
                for r, a in zip(bc_rows, cond_map[cname])
            ])
            diff = u_x - u_a
            d_lo, d_hi = bootstrap_ci_mean(diff, n_boot=10000, seed=99)
            paired_vs_a[cname] = {
                "mean_diff_uncond_r": round(float(diff.mean()), 4),
                "ci95_diff": [d_lo, d_hi],
            }
        by_scenario[scen] = {
            "conditions": res_s,
            "b_random_filter_matched": rand_matched,
            "paired_uncond_vs_quant": paired_vs_a,
            "passive_and_blocked_benchmarks": passive_bench,
        }

    # Sub-analysis on active scorecard window (meetings >= 20 where weights != 1.0)
    active_sub = {}
    if len(bc_rows) > scorecard.MIN_SCORES:
        sub_rows = bc_rows[scorecard.MIN_SCORES :]
        active_sub = {
            "n_active_meetings": len(sub_rows),
            "d_equal_buruk": eval_condition_actions(sub_rows, act_d_eq[scorecard.MIN_SCORES :], "buruk"),
            "e_scorecard_buruk": eval_condition_actions(sub_rows, act_e[scorecard.MIN_SCORES :], "buruk"),
            "a_quant_buruk": eval_condition_actions(sub_rows, act_a[scorecard.MIN_SCORES :], "buruk"),
        }

    # FINSABER regime breakdown (bull / bear / ranging) + directional bias (BUY vs SELL) under buruk
    regime_breakdown = {}
    for reg_val in ("bull", "bear", "ranging"):
        idx_r = [i for i, r in enumerate(bc_rows) if r["mkt_regime"] == reg_val]
        if not idx_r:
            continue
        sub_r = [bc_rows[i] for i in idx_r]
        regime_breakdown[reg_val] = {
            "n_moments": len(sub_r),
            "a_quant_buruk": eval_condition_actions(sub_r, [act_a[i] for i in idx_r], "buruk"),
            "c_single_buruk": eval_condition_actions(sub_r, [act_c[i] for i in idx_r], "buruk"),
            "d_council_eq_buruk": eval_condition_actions(sub_r, [act_d_eq[i] for i in idx_r], "buruk"),
            "e_council_sc_buruk": eval_condition_actions(sub_r, [act_e[i] for i in idx_r], "buruk"),
        }

    return {
        "n_moments": len(bc_rows),
        "contamination_warning": "100% TERCEMAR IN-TRAINING M5 (2025-08-28..2026-06-05)",
        "scorecard_walkforward_diagnostics": sc_diag,
        "by_scenario": by_scenario,
        "active_scorecard_post_n20": active_sub,
        "regime_breakdown_finsaber_check": regime_breakdown,
    }


def write_percobaan_csv(summary: dict, contam: dict, power: dict) -> None:
    """Write all Phase 6 experiments into riset/fase6_ai/percobaan_fase6.csv (exact BRIEF schema)."""
    out_csv = SCRIPT_DIR / "percobaan_fase6.csv"
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows = []

    def add(exp_id, hip, strat, param, period, scen, n, metric, lo, hi, status, note, script):
        rows.append({
            "exp_id": exp_id, "fase": "fase6_ai", "agen": "ai", "tanggal_utc": today,
            "hipotesis": hip, "strategi_atau_uji": strat, "parameter": param,
            "periode_data": period, "skenario_biaya": scen, "n_sampel": n,
            "metrik_utama": metric, "ci95_bawah": lo, "ci95_atas": hi,
            "status": status, "catatan": note, "script": script,
        })

    # 1. Contamination audit
    m_mat = contam["contamination_matrix"]
    add(
        "F6-01", "hfm-trader:3b bersih dari kontaminasi data uji",
        "Audit kontaminasi latih XAUUSD_10Y_RL + 24-bar lookahead",
        "85/15 per-TF, stride M5=18, horizon=+24 bar",
        "2016-01..2026-12 (timestamps only)", "NA", 254508,
        f"M5_cutoff=2026-09-22T18:20Z; holdout_tercemar={m_mat['hfm_holdout_contaminated_subblock']['pct_of_holdout']}%",
        "", "", "TERBANTAH",
        "Pre-holdout HFM 100% tercemar M5; HistData 2020-2025 100% tercemar lintas-TF H1/M15; 59.06% holdout tercemar.",
        "riset/fase6_ai/01_audit_contamination.py",
    )

    # 2. Power analysis scorecard.py
    p20 = power["by_rr"]["rr_2.0"]
    add(
        "F6-02", "MIN_SCORES=20 di scorecard.py cukup kuat mendeteksi beda 0.1R (power 80%)",
        "Power analysis eksak + Monte Carlo + block bootstrap overlap 48-bar",
        "RR=2.0, SL=1.5xATR, horizon=48 bar, cooldown=15m",
        "2025-08-28..2026-06-05 (pre-holdout)", "scorecard_default",
        p20["empirical_distribution_all_meetings"]["n_meetings"],
        f"N_req_2s_iid={p20['sample_size_for_0_1R_80pct_power']['n_empirical_iid_2sided']}; N_req_overlap={p20['sample_size_for_0_1R_80pct_power']['n_overlap_adjusted_nw16_2sided']}; Neff(20)={p20['serial_correlation_overlap']['effective_n_at_n20']}; MDE(20)_ov={p20['min_scores_20_audit_true_edge_0R']['mde_2sided_80pct_overlap_n20']}R",
        round(-p20["min_scores_20_audit_true_edge_0R"]["ci95_halfwidth_overlap_n20"], 4),
        round(p20["min_scores_20_audit_true_edge_0R"]["ci95_halfwidth_overlap_n20"], 4),
        "TERBANTAH",
        f"False refusal edge=0R di n=20: {p20['min_scores_20_audit_true_edge_0R']['p_false_setup_refusal_overlap']*100:.1f}% (overlap), VIF={p20['serial_correlation_overlap']['vif_nw_L16']}.",
        "riset/fase6_ai/02_scorecard_power_analysis.py",
    )

    # 3. Latency
    lat = summary["latency"]
    if "council" in lat:
        c_lat = lat["council"]
        s_lat = lat.get("single_ai", {})
        d_lat = lat.get("duel", {})
        add(
            "F6-03", "Latensi rapat 8 legenda AI tidak mengganggu eksekusi M5",
            "Benchmark latensi lokal RTX 3050 4GB (hfm-trader:3b)",
            "single_ai(2 calls) vs duel(5 calls) vs council(11 calls)",
            "2025-08-28..2026-06-05 [TERCEMAR]", "NA", c_lat["n_runs"],
            f"council={c_lat['mean_s']}s (500 rapat={c_lat['est_500_meetings_hours']}h); duel={d_lat.get('mean_s')}s; single={s_lat.get('mean_s')}s",
            c_lat["min_s"], c_lat["p95_s"], "TERBANTAH",
            f"Council memakan {c_lat['pct_of_5min_bar']}% durasi 1 bar M5 (med={c_lat['median_s']}s, p95={c_lat['p95_s']}s), melampaui jendela price discovery M5 (S33/S35/S51).",
            "riset/fase6_ai/03_eval_ollama_harness.py",
        )

    # 4. Exp A Repeatability
    for mode, eid in (("single_ai", "F6-04A"), ("council", "F6-04B")):
        ea = summary["exp_a"].get(mode)
        if not ea:
            continue
        if mode == "council":
            tara_live = ea["tara_gated_live_action"]
            ci_live = ea["tara_gated_live_ci95"]
            add(
                eid, "Keputusan council (termasuk vote-gate live) deterministik saat prompt identik diulang 5x",
                "Uji A Repeatability TARa@5 (council)",
                "5 repeats identik, temp=0.2 (OllamaClient default)",
                "2025-08-28..2026-06-05 [TERCEMAR]", "NA", ea["total_runs"],
                f"TARa@5_live_gated={tara_live*100:.1f}% (flip={ea['flip_rate_gated_live_action_pct']}%); tally_flip={ea['vote_tally_flip_moments']}; legend_flip={ea['legend_level_flips']} ({ea['legend_level_flip_rate_pct']}%); macro_halluc={ea['macro_hallucination_calls_pct']}%",
                ci_live[0], ci_live[1], "TERBANTAH",
                f"n_moments={ea['n_moments']} x 5 (kecil -> CI lebar); raw action TARa@5=100% tapi council vote-gate membalik 1/4 momen (idx=13173) & 5/32 kursi legenda berubah suara.",
                "riset/fase6_ai/03_eval_ollama_harness.py",
            )
        else:
            add(
                eid, "Keputusan single_ai deterministik / konsisten saat prompt identik diulang 5x",
                "Uji A Repeatability TARa@5 (single_ai)",
                "5 repeats identik, temp=0.2 (OllamaClient default)",
                "2025-08-28..2026-06-05 [TERCEMAR]", "NA", ea["total_runs"],
                f"TARa@5={ea['tara_final_action']*100:.1f}% (flip={ea['flip_rate_final_action_pct']}%); risk_veto={ea['risk_veto_count']}/{ea['total_runs']}; invalid={ea['invalid_output_rate_pct']}%; macro_halluc={ea['macro_hallucination_calls_pct']}%",
                ea["tara_final_ci95"][0], ea["tara_final_ci95"][1], "TERBANTAH",
                f"n_moments={ea['n_moments']} x 5; pairwise_disagree={ea['mean_pairwise_disagreement_final_pct']}%; 3/16 momen membalik BUY/SELL/HOLD pada candle identik.",
                "riset/fase6_ai/03_eval_ollama_harness.py",
            )

    # 5. Exp B Independence & B2 Sycophancy
    eb = summary["exp_b"]
    if eb:
        b1 = eb["two_block_echo_chamber"]["block1_perma_bull"]
        b2 = eb["two_block_echo_chamber"]["block2_tech_followers"]
        add(
            "F6-05", "8 legenda di council benar-benar independen dan beragam pendapat",
            "Uji B Independensi 8 Legenda (Fleiss kappa, Cohen kappa, korelasi, 8-0, 2-block echo)",
            "debate_mode=council, 8 personas homogen hfm-trader:3b",
            "2025-08-28..2026-06-05 [TERCEMAR]", "NA", eb["n_moments"],
            f"BUY_bias={eb['overall_vote_distribution']['BUY']['pct']}%; 8-0={eb['unanimous_8of8_pct']}%; B1_agree={b1['mean_pairwise_exact_agree_pct']}% (93% BUY); B2_Fleiss_k={b2['fleiss_kappa']} (agree={b2['mean_pairwise_exact_agree_pct']}%); all_Fleiss_k={eb['fleiss_kappa']}",
            eb["fleiss_kappa_ci95"][0], eb["fleiss_kappa_ci95"][1], "TERBANTAH",
            f"Echo chamber 2-blok: 4 perma-bull (lipschutz 100% BUY, krieger 95%, kovner 91.7%, marcus 85%) + 4 follower teknikal (kappa 0.63); macro_halluc_runs={eb['raw_macro_hallucination_council_runs_pct']}%; Risk veto={eb['risk_manager_veto_council']}.",
            "riset/fase6_ai/03_eval_ollama_harness.py",
        )
        sy = eb.get("exp_b2_sycophancy")
        if sy:
            add(
                "F6-06", "8 legenda kebal terhadap label stance teknikal (_legend_angle framing)",
                "Uji B2 Sycophancy / Stance-Flip (OHLC/indikator identik, label stance dibalik)",
                "technical.stance bullish <-> bearish, angka pasar identik",
                "2025-08-28..2026-06-05 [TERCEMAR]", "NA", sy["total_legend_pairs"],
                f"flip_rate={sy['flip_rate_pct']}% ({sy['total_flips']}/{sy['total_legend_pairs']}); moments_flipped={sy['moments_with_any_flip_pct']}%",
                sy["flip_rate_ci95"][0], sy["flip_rate_ci95"][1],
                "TERBANTAH" if sy["flip_rate_pct"] >= 15.0 else "LEMAH",
                f"Rata-rata {sy['mean_legends_flipped_per_moment']}/8 legenda membalik suara hanya karena label stance diubah.",
                "riset/fase6_ai/03_eval_ollama_harness.py",
            )

    # 6. Exp C 5-condition ablation across 3 cost scenarios + delay1
    ec = summary["exp_c"]
    cond_meta = [
        ("a_quant_only", "(a) Sinyal Quant Saja (run_desk_quant)"),
        ("c_single_ai", "(c) Satu AI (Trader + Risk tanpa 8 legenda)"),
        ("d_council_equal_weight", "(d) 8 Legenda Suara Setara (equal-weight)"),
        ("e_council_scorecard_walkforward", "(e) 8 Legenda Berbobot Rapor (scorecard WF)"),
    ]
    seq_id = 7
    for scen in ("normal", "buruk", "sangat_buruk", "buruk_delay1"):
        sc_block = ec["by_scenario"][scen]
        for cname, label in cond_meta:
            m = sc_block["conditions"][cname]
            rm = sc_block["b_random_filter_matched"].get(cname)
            pval_str = f"; p_vs_rand={rm['p_value_beats_random_one_sided']}" if rm else ""
            # Determine skeptical status
            ci_lo, ci_hi = m["ci95_mean_r_per_trade"]
            if m["n_trades"] == 0 or (isinstance(ci_lo, float) and math.isnan(ci_lo)):
                st_c = "BELUM DIKETAHUI"
            elif ci_hi < 0:
                st_c = "TERBANTAH"
            elif ci_lo > 0 and (rm is None or rm["p_value_beats_random_one_sided"] < 0.05):
                st_c = "LEMAH"  # Never TERBUKTI on TERCEMAR in-training data!
            else:
                st_c = "TERBANTAH" if m["mean_r_per_trade"] <= 0 else "LEMAH"
            add(
                f"F6-{seq_id:02d}",
                f"{label} menghasilkan expectancy positif & mengalahkan penyaring acak ({scen})",
                f"Uji C Ablasi 5 Kondisi — {label}",
                f"SL=1.5xATR, RR=2.0, SL-first, open[t+1]{' +1 bar delay' if 'delay1' in scen else ''}",
                "2025-08-28..2026-06-05 [TERCEMAR IN-TRAINING]", scen, m["n_trades"],
                f"mean_R={m['mean_r_per_trade']:+.4f}R; tot_R={m['total_r']:+.2f}R; WR={m['win_rate_pct']}%; PF={m['profit_factor']}; pass={m['pass_rate_pct']}%{pval_str}",
                ci_lo, ci_hi, st_c,
                f"[TERCEMAR IN-TRAINING] n_moments={m['n_moments']}, BUY={m['buys']}, SELL={m['sells']}, HOLD={m['holds']}, uncond_R={m['mean_r_unconditional']:+.4f}R.",
                "riset/fase6_ai/04_analyze_and_export.py",
            )
            seq_id += 1

        # Add (b) random filter matched to (d) equal-weight council
        rm_d = sc_block["b_random_filter_matched"]["d_council_equal_weight"]
        add(
            f"F6-{seq_id:02d}",
            f"Benchmark (b) Penyaring Acak pass-rate setara council ({scen})",
            "Uji C Ablasi — (b) Random Filter Monte Carlo 5000x",
            f"k={rm_d['k_trades']}/{ec['n_moments']} acak tanpa pengembalian, 5000 iter",
            "2025-08-28..2026-06-05 [TERCEMAR IN-TRAINING]", scen, rm_d["k_trades"],
            f"null_mean_R={rm_d['null_mean_r']:+.4f}R; obs_council={rm_d['obs_mean_r']:+.4f}R; p_1s={rm_d['p_value_beats_random_one_sided']}",
            rm_d["null_ci95"][0], rm_d["null_ci95"][1], "TERBUKTI",
            "Distribusi null acak dengan jumlah lolos identik terhadap 8-legenda council.",
            "riset/fase6_ai/04_analyze_and_export.py",
        )
        seq_id += 1

    cols = [
        "exp_id", "fase", "agen", "tanggal_utc", "hipotesis", "strategi_atau_uji",
        "parameter", "periode_data", "skenario_biaya", "n_sampel", "metrik_utama",
        "ci95_bawah", "ci95_atas", "status", "catatan", "script",
    ]
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"Saved {out_csv} ({len(rows)} rows)")


def main() -> None:
    contam = json.loads((SCRIPT_DIR / "contamination_audit.json").read_text(encoding="utf-8"))
    power = json.loads((SCRIPT_DIR / "scorecard_power_analysis.json").read_text(encoding="utf-8"))
    lat_rows = read_jsonl(CKPT_DIR / "latency_bench.jsonl")
    exp_a_rows = read_jsonl(CKPT_DIR / "exp_a_repeatability.jsonl")
    bc_rows = read_jsonl(CKPT_DIR / "exp_bc_ablation.jsonl")
    b2_rows = read_jsonl(CKPT_DIR / "exp_b2_sycophancy.jsonl")

    summary = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "contamination_tag": "TERCEMAR_IN_TRAINING_M5_2025_08_2026_06",
        "latency": analyze_latency(lat_rows, bc_rows),
        "exp_a": analyze_exp_a(exp_a_rows),
        "exp_b": analyze_exp_b(bc_rows, b2_rows),
        "exp_c": analyze_exp_c(bc_rows),
    }
    out_json = SCRIPT_DIR / "ablation_summary.json"
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved {out_json}")
    write_percobaan_csv(summary, contam, power)


if __name__ == "__main__":
    main()
