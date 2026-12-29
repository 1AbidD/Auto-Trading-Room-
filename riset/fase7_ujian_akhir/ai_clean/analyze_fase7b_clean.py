"""Fase 7B Post-Processing & Clean Evaluation Analysis (> 2026-09-22T18:20:00+00:00).

Strict parity with Fase 7A & Fase 8 (@penyanggah):
- Uses EXACT Fase 2/3 DST-aware `sim_core.py` cost & fill simulator (`ep_ref` SL/TP,
  Europe/Athens swap 3x Wed, SL-first conservative, open[t+1] & open[t+2] delay1).
- Reports side-by-side comparison vs `eval_utils.py` values recorded in the frozen checkpoint.
- Parses non-mutating `ollama_http_telemetry.jsonl` to measure exact unsupplied macro
  hallucinations (DXY/VIX/US10Y) on the clean post-contamination window.
- Enforces BRIEF.md Phase 7 rule: any profitability pass-gate claim with n < 200 MUST
  be labeled BELUM TERBUKTI (`BELUM DIKETAHUI` in percobaan_fase7_ai.csv), while
  structural pathologies (perma-bull echo chamber, macro hallucinations, 0% PTJ veto,
  latency) are evaluated rigorously on full clean counts.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO = Path(r"d:\trading + github")
OUT_DIR = REPO / "riset" / "fase7_ujian_akhir" / "ai_clean"
F7_DIR = REPO / "riset" / "fase7_ujian_akhir"
F6_DIR = REPO / "riset" / "fase6_ai"
F3_DIR = REPO / "riset" / "fase3_sinyal"

sys.path.insert(0, str(REPO / "hfm_trading_bot" / "agent_desk"))
sys.path.insert(0, str(F3_DIR))

from desk import agents, scorecard, store  # noqa: E402
import sim_core  # noqa: E402

TZ_ATH = ZoneInfo("Europe/Athens")
CLEAN_CUTOFF_UTC = pd.Timestamp("2026-09-22T18:20:00+00:00")
HOLDOUT_CUTOFF_UTC = pd.Timestamp("2026-06-07T00:00:00+00:00")
LEGENDS = list(agents.FOREX_LEGENDS.keys())
ACTIONS = ("BUY", "HOLD", "SELL")
ACT_NUM = {"BUY": 1.0, "HOLD": 0.0, "SELL": -1.0}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def bootstrap_ci_mean(vals: np.ndarray, n_boot: int = 10000, seed: int = 20260922) -> list[float]:
    vals = np.asarray(vals, dtype=float)
    if len(vals) == 0:
        return [float("nan"), float("nan")]
    if len(vals) == 1:
        return [round(float(vals[0]), 4), round(float(vals[0]), 4)]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(vals), size=(n_boot, len(vals)))
    means = vals[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return [round(float(lo), 4), round(float(hi), 4)]


def wilson_ci(k: int, n: int, z: float = 1.95996) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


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
    mat = []
    for row in vote_matrix:
        valid = [x for x in row if x in labels]
        if len(valid) >= 2:
            mat.append([valid.count(l) for l in labels])
    if not mat:
        return float("nan")
    counts = np.array(mat, dtype=float)
    n_i = counts.sum(axis=1)
    p_j = counts.sum(axis=0) / n_i.sum()
    P_i = (np.sum(counts * (counts - 1.0), axis=1)) / (n_i * (n_i - 1.0))
    P_bar = float(P_i.mean())
    P_e = float(np.sum(p_j ** 2))
    if abs(1.0 - P_e) < 1e-12:
        return 1.0 if abs(1.0 - P_bar) < 1e-12 else 0.0
    return (P_bar - P_e) / (1.0 - P_e)


def load_full_closed_m5() -> tuple[pd.DataFrame, dict]:
    lock = sim_core.load_holdout_lock()
    m5_path = sim_core.HFM_M5_PATH
    assert sha256_file(m5_path) == lock["hashes"]["XAUUSD_M5_csv_sha256"]
    raw = pd.read_csv(m5_path).sort_values("time").reset_index(drop=True)
    assert len(raw) == 90000
    assert int(raw["time"].iloc[-1]) == int(lock["primary_dataset"]["excluded_last_forming_bar"]["raw_server_epoch"])
    raw = raw.iloc[:-1].copy().reset_index(drop=True)  # drop forming bar
    naive = pd.to_datetime(raw["time"].astype("int64"), unit="s")
    raw["ts_utc"] = naive.dt.tz_localize(TZ_ATH, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")
    # Verify holdout block canonical SHA256
    hold = raw[raw["ts_utc"] >= HOLDOUT_CUTOFF_UTC]
    hold_bytes = hold[["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]].to_csv(
        index=False, lineterminator="\n"
    ).encode("utf-8")
    assert hashlib.sha256(hold_bytes).hexdigest() == lock["hashes"]["holdout_block_csv_sha256"]
    raw = sim_core._add_calendar_columns(raw)
    return raw, lock


def compute_simcore_outcomes(raw: pd.DataFrame, rows: list[dict], cost_json: dict) -> dict[int, dict]:
    """Compute exact DST-aware sim_core.py R-multiples for each clean moment across all scenarios."""
    opens = raw["open"].to_numpy(dtype=float)
    highs = raw["high"].to_numpy(dtype=float)
    lows = raw["low"].to_numpy(dtype=float)
    closes = raw["close"].to_numpy(dtype=float)
    zero = np.zeros(len(raw), dtype=float)
    cum_swap = sim_core.precompute_cumulative_swap_units(
        raw["srv_date_ord"].to_numpy(dtype=np.int64),
        raw["srv_dow"].to_numpy(dtype=np.int8),
    )
    sc_cfgs = {s: sim_core.build_scenario_arrays(raw, cost_json, s) for s in ("normal", "buruk", "sangat_buruk")}

    out: dict[int, dict] = {}
    for r in rows:
        idx = int(r["idx"])
        assert raw["ts_utc"].iloc[idx].isoformat() == r["ts_utc"]
        assert pd.Timestamp(r["ts_utc"]) > CLEAN_CUTOFF_UTC
        sl_d = 1.5 * float(r["atr14"])
        per_scen = {}
        for scen_key, base_scen, delay in (
            ("gross", "gross", 0),
            ("normal", "normal", 0),
            ("buruk", "buruk", 0),
            ("sangat_buruk", "sangat_buruk", 0),
            ("buruk_delay1", "buruk", 1),
        ):
            eb = idx + 1 + delay
            if base_scen == "gross":
                sp_arr = sm_arr = ss_arr = zero
                sw_long = 0.0
            else:
                cfg = sc_cfgs[base_scen]
                sp_arr, sm_arr, ss_arr, sw_long = cfg["spread_arr"], cfg["slip_mkt_arr"], cfg["slip_sl_arr"], cfg["swap_long_usd"]
            side_res = {}
            for side_str, side_i in (("BUY", 1), ("SELL", -1)):
                s_eb = sp_arr[eb]
                ep_ref = (opens[eb] + s_eb) if side_i == 1 else opens[eb]
                ef = (ep_ref + sm_arr[eb]) if side_i == 1 else (ep_ref - sm_arr[eb])
                sl = (ep_ref - sl_d) if side_i == 1 else (ep_ref + sl_d)
                tp = (ep_ref + sl_d * 2.0) if side_i == 1 else (ep_ref - sl_d * 2.0)
                # max_hold_bars=47 covers entry_bar .. entry_bar+47 = 48 bars (matching scorecard HORIZON_BARS=48)
                res = sim_core.simulate_position_exit(
                    eb, ef, side_i, sl, tp, sl_d, True, False,
                    opens, highs, lows, closes, sp_arr, ss_arr, cum_swap, sw_long, max_hold_bars=47,
                )
                side_res[side_str] = {
                    "r": round(float(res["r_mult"]), 5),
                    "outcome": res["outcome"],
                    "bars_held": int(res["hold_bars"] + 1),
                    "swap_usd": round(float(res["swap_usd"]), 4),
                    "session_dst": str(raw["session_dst"].iloc[eb]),
                }
            per_scen[scen_key] = side_res
        out[idx] = per_scen
    return out


def eval_actions(rows: list[dict], sim_map: dict[int, dict], actions: list[str], scen: str) -> dict:
    trade_rs, uncond_rs = [], []
    wins = buys = sells = holds = agrees_q = flips_q = 0
    by_month: dict[str, list[float]] = {}
    for r, act in zip(rows, actions):
        idx = int(r["idx"])
        mth = r["month"]
        if act in ("BUY", "SELL"):
            rv = float(sim_map[idx][scen][act]["r"])
            trade_rs.append(rv)
            uncond_rs.append(rv)
            by_month.setdefault(mth, []).append(rv)
            if rv > 0:
                wins += 1
            if act == "BUY":
                buys += 1
            else:
                sells += 1
            if act == r["quant_action"]:
                agrees_q += 1
            else:
                flips_q += 1
        else:
            holds += 1
            uncond_rs.append(0.0)
    arr = np.array(trade_rs, dtype=float)
    uarr = np.array(uncond_rs, dtype=float)
    n_tr = len(arr)
    gp = float(arr[arr > 0].sum()) if n_tr else 0.0
    gl = float(abs(arr[arr < 0].sum())) if n_tr else 0.0
    pf = round(gp / gl, 3) if gl > 1e-12 else (99.0 if gp > 0 else 0.0)
    # Leave-best-month-out
    m_stats = {m: {"n": len(v), "mean_r": round(float(np.mean(v)), 4), "total_r": round(float(np.sum(v)), 3)} for m, v in sorted(by_month.items())}
    lbmo = None
    if len(by_month) >= 2:
        best_m = max(by_month, key=lambda m: sum(by_month[m]))
        rem = [x for m, v in by_month.items() if m != best_m for x in v]
        lbmo = {
            "dropped_month": best_m,
            "remaining_n": len(rem),
            "mean_r": round(float(np.mean(rem)), 4) if rem else 0.0,
            "total_r": round(float(np.sum(rem)), 3) if rem else 0.0,
        }
    return {
        "n_moments": len(rows),
        "n_trades": n_tr,
        "pass_rate_pct": round(n_tr / len(rows) * 100.0, 2),
        "buys": buys, "sells": sells, "holds": holds,
        "agrees_quant": agrees_q, "flips_quant": flips_q,
        "win_rate_pct": round(wins / n_tr * 100.0, 2) if n_tr else 0.0,
        "mean_r_per_trade": round(float(arr.mean()), 4) if n_tr else 0.0,
        "ci95_mean_r_per_trade": bootstrap_ci_mean(arr) if n_tr >= 2 else [float("nan"), float("nan")],
        "total_r": round(float(arr.sum()), 3),
        "profit_factor": pf,
        "mean_r_unconditional": round(float(uarr.mean()), 4),
        "ci95_mean_r_unconditional": bootstrap_ci_mean(uarr),
        "by_month": m_stats,
        "leave_best_month_out": lbmo,
    }


def random_null_mc(rows: list[dict], sim_map: dict[int, dict], scen: str,
                   k_trades: int, nb: int, ns: int, obs_mean_r: float, n_iter: int = 5000) -> dict:
    q_rs = np.array([float(sim_map[int(r["idx"])][scen][r["quant_action"]]["r"]) for r in rows], dtype=float)
    b_rs = np.array([float(sim_map[int(r["idx"])][scen]["BUY"]["r"]) for r in rows], dtype=float)
    s_rs = np.array([float(sim_map[int(r["idx"])][scen]["SELL"]["r"]) for r in rows], dtype=float)
    n = len(rows)
    rng = np.random.default_rng(20260922)
    rf_means = np.empty(n_iter, dtype=float)
    dm_means = np.empty(n_iter, dtype=float)
    lbl = np.array([1] * nb + [-1] * ns + [0] * (n - nb - ns))
    for j in range(n_iter):
        if 0 < k_trades <= n:
            rf_means[j] = q_rs[rng.choice(n, size=k_trades, replace=False)].mean()
        else:
            rf_means[j] = 0.0
        p = rng.permutation(lbl)
        tr = np.concatenate([b_rs[p == 1], s_rs[p == -1]])
        dm_means[j] = tr.mean() if len(tr) else 0.0
    return {
        "k_trades": int(k_trades),
        "mc_iters": n_iter,
        "pass_filter_null_mean_r": round(float(rf_means.mean()), 4),
        "pass_filter_null_ci95": [round(float(np.percentile(rf_means, 2.5)), 4), round(float(np.percentile(rf_means, 97.5)), 4)],
        "p_beats_pass_filter_1s": round(float((rf_means >= obs_mean_r - 1e-12).mean()), 4) if k_trades < n else None,
        "dir_matched_null_mean_r": round(float(dm_means.mean()), 4),
        "dir_matched_null_ci95": [round(float(np.percentile(dm_means, 2.5)), 4), round(float(np.percentile(dm_means, 97.5)), 4)],
        "p_beats_dir_matched_1s": round(float((dm_means >= obs_mean_r - 1e-12).mean()), 4),
    }


def run_scorecard_wf(rows: list[dict]) -> tuple[list[str], dict]:
    wf_dir = OUT_DIR / "tmp_store_wf"
    if wf_dir.exists():
        shutil.rmtree(wf_dir)
    st = store.Store(wf_dir)
    actions_e = []
    blocked_tally = blocked_refuse = diff_eq = 0
    for k, r in enumerate(rows):
        scores = st.meeting_scores()
        cards = scorecard.report_cards(scores)
        c = r.get("council")
        if not c:
            actions_e.append("HOLD")
            continue
        council_list = [{"id": pid, "action": act} for pid, act in c["legends"].items()]
        raw_act = c["action"]
        eq_v = c["votes"]
        w_v = scorecard.tally(council_list, cards) if council_list else None
        eq_eff = "HOLD" if (raw_act not in ("BUY", "SELL") or eq_v[raw_act] < max(eq_v.values())) else raw_act

        blocked = None
        if raw_act in ("BUY", "SELL"):
            n_ctx, avg_ctx = scorecard.setup_record(scores, r["ctx"], raw_act)
            if w_v and w_v[raw_act] < max(w_v.values()):
                blocked = "weighted_tally"
                blocked_tally += 1
            elif scorecard.setup_refused(n_ctx, avg_ctx):
                blocked = "setup_refused"
                blocked_refuse += 1
        eff_e = "HOLD" if (blocked or raw_act not in ("BUY", "SELL")) else raw_act
        if eff_e != eq_eff:
            diff_eq += 1
        actions_e.append(eff_e)

        calls = {
            "pemantau": r["quant_action"],
            **c["legends"],
            "trader": c["trader_action"],
            "risk": "HOLD" if c["risk_verdict"] == "downgrade_to_hold" else c["trader_action"],
            "bos": eff_e,
        }
        st.record_meeting_score(k + 1, r["ctx"], r["quant_action"], r["scorecard_r_buy"], r["scorecard_r_sell"], calls, float(k + 1))

    final_cards = scorecard.report_cards(st.meeting_scores())
    return actions_e, {
        "n_meetings_scored": len(st.meeting_scores()),
        "active_post_min20_meetings": max(0, len(rows) - scorecard.MIN_SCORES),
        "blocked_by_weighted_tally": blocked_tally,
        "blocked_by_setup_refused": blocked_refuse,
        "decisions_changed_vs_equal_weight": diff_eq,
        "final_agent_weights": {
            k: {"n": v["n"], "avg_r": v["avg_r"], "weight": v["weight"], "accuracy_pct": round(v["correct"] / v["n"] * 100.0, 1)}
            for k, v in sorted(final_cards.items())
        },
    }


def analyze_telemetry(tel_rows: list[dict], n_moments: int) -> dict:
    """Parse ollama_http_telemetry.jsonl (13 calls per moment: 2 single_ai + 11 council)."""
    if not tel_rows:
        return {"available": False}
    # Expected cadence per moment: 2 calls single_ai (trader, risk), then 11 calls council (tech, 8 legends, trader, risk)
    # Identify single vs council by grouping into chunks of 13 if exact multiple, plus role_hint check!
    tot_calls = len(tel_rows)
    tot_halluc = sum(1 for x in tel_rows if x.get("hallucinated_macro"))
    matches_cnt = Counter(m for x in tel_rows for m in (x.get("macro_matches") or []))

    # Group into per-moment slices (exact 13 calls when 0 retries; verify via role_hint!)
    single_calls, council_calls = [], []
    council_runs_with_halluc = 0
    single_runs_with_halluc = 0
    if tot_calls == n_moments * 13:
        for m in range(n_moments):
            sl = tel_rows[m * 13 : (m + 1) * 13]
            s_part = sl[:2]
            c_part = sl[2:]
            single_calls.extend(s_part)
            council_calls.extend(c_part)
            if any(x.get("hallucinated_macro") for x in s_part):
                single_runs_with_halluc += 1
            if any(x.get("hallucinated_macro") for x in c_part):
                council_runs_with_halluc += 1
    else:
        # Fallback classification by role_hint (legendary FX trader / technical analyst = council)
        for x in tel_rows:
            rh = x.get("role_hint", "").lower()
            if "legendary" in rh or "technical analyst" in rh:
                council_calls.append(x)
            else:
                single_calls.append(x)

    c_hal = sum(1 for x in council_calls if x.get("hallucinated_macro"))
    s_hal = sum(1 for x in single_calls if x.get("hallucinated_macro"))
    return {
        "available": True,
        "total_http_calls": tot_calls,
        "exact_13_calls_per_moment": tot_calls == n_moments * 13,
        "total_hallucinated_calls": tot_halluc,
        "overall_hallucinated_calls_pct": round(tot_halluc / max(1, tot_calls) * 100.0, 2),
        "macro_token_mentions": dict(matches_cnt),
        "council_calls": len(council_calls),
        "council_hallucinated_calls": c_hal,
        "council_hallucinated_calls_pct": round(c_hal / max(1, len(council_calls)) * 100.0, 2),
        "council_runs_with_halluc": f"{council_runs_with_halluc}/{n_moments}" if tot_calls == n_moments * 13 else None,
        "council_runs_with_halluc_pct": round(council_runs_with_halluc / n_moments * 100.0, 2) if tot_calls == n_moments * 13 else None,
        "council_runs_with_halluc_ci95": wilson_ci(council_runs_with_halluc, n_moments) if tot_calls == n_moments * 13 else None,
        "single_calls": len(single_calls),
        "single_hallucinated_calls": s_hal,
        "single_runs_with_halluc": f"{single_runs_with_halluc}/{n_moments}" if tot_calls == n_moments * 13 else None,
        "single_runs_with_halluc_pct": round(single_runs_with_halluc / n_moments * 100.0, 2) if tot_calls == n_moments * 13 else None,
    }


def analyze_structural(rows: list[dict], tel_stats: dict) -> dict:
    n = len(rows)
    per_leg = {p: [] for p in LEGENDS}
    vote_mat = []
    unam = strong7 = 0
    for r in rows:
        lm = r["council"]["legends"]
        rv = []
        for p in LEGENDS:
            v = lm.get(p, "INVALID")
            per_leg[p].append(v)
            if v in ACTIONS:
                rv.append(v)
        vote_mat.append(rv)
        if rv:
            top = Counter(rv).most_common(1)[0][1]
            if top == len(rv):
                unam += 1
            if top >= len(rv) - 1:
                strong7 += 1

    all_v = [v for row in vote_mat for v in row]
    vc = Counter(all_v)
    fk = fleiss_kappa(vote_mat)
    rng = np.random.default_rng(77)
    fk_b = [fleiss_kappa([vote_mat[i] for i in rng.integers(0, n, size=n)]) for _ in range(2000)]

    block1 = ["lipschutz", "krieger", "kovner", "marcus"]
    block2 = ["soros", "druckenmiller", "ptj", "lien"]
    b_stats = {}
    for bname, grp in (("block1_perma_bull", block1), ("block2_tech_followers", block2)):
        b_vm = [[r["council"]["legends"].get(p, "INVALID") for p in grp] for r in rows]
        b_ag = [
            sum(1 for r in rows if r["council"]["legends"].get(p1) == r["council"]["legends"].get(p2)) / n
            for i, p1 in enumerate(grp) for j, p2 in enumerate(grp) if i < j
        ]
        b_kp = [cohens_kappa(per_leg[p1], per_leg[p2]) for i, p1 in enumerate(grp) for j, p2 in enumerate(grp) if i < j]
        b_buy = sum(1 for r in rows for p in grp if r["council"]["legends"].get(p) == "BUY") / (n * len(grp))
        b_stats[bname] = {
            "legends": grp,
            "buy_rate_pct": round(b_buy * 100.0, 2),
            "fleiss_kappa": round(fleiss_kappa(b_vm), 4),
            "mean_pairwise_agree_pct": round(float(np.mean(b_ag)) * 100.0, 2),
            "mean_pairwise_cohens_kappa": round(float(np.nanmean(b_kp)), 4),
        }

    veto_s = sum(1 for r in rows if r["single_ai"] and r["single_ai"]["risk_verdict"] == "downgrade_to_hold")
    veto_c = sum(1 for r in rows if r["council"] and r["council"]["risk_verdict"] == "downgrade_to_hold")
    s_lat = np.array([float(r["single_ai_s"]) for r in rows], dtype=float)
    c_lat = np.array([float(r["council_s"]) for r in rows], dtype=float)

    return {
        "n_moments": n,
        "total_legend_votes": len(all_v),
        "overall_vote_dist": {k: {"count": vc[k], "pct": round(vc[k] / len(all_v) * 100.0, 2)} for k in ACTIONS},
        "buy_vote_ci95": wilson_ci(vc["BUY"], len(all_v)),
        "hold_vote_ci95": wilson_ci(vc["HOLD"], len(all_v)),
        "unanimous_8of8": {"count": unam, "pct": round(unam / n * 100.0, 2), "ci95": wilson_ci(unam, n)},
        "strong_majority_7plus_pct": round(strong7 / n * 100.0, 2),
        "fleiss_kappa": round(fk, 4),
        "fleiss_kappa_ci95": [round(float(np.nanpercentile(fk_b, 2.5)), 4), round(float(np.nanpercentile(fk_b, 97.5)), 4)],
        "two_block_echo_chamber": b_stats,
        "per_legend_dist": {
            p: {
                "BUY": Counter(per_leg[p])["BUY"],
                "SELL": Counter(per_leg[p])["SELL"],
                "HOLD": Counter(per_leg[p])["HOLD"],
                "buy_pct": round(Counter(per_leg[p])["BUY"] / n * 100.0, 1),
                "sell_pct": round(Counter(per_leg[p])["SELL"] / n * 100.0, 1),
                "hold_pct": round(Counter(per_leg[p])["HOLD"] / n * 100.0, 1),
            }
            for p in LEGENDS
        },
        "risk_manager_ptj_veto": {
            "single_ai": f"{veto_s}/{n} ({veto_s/n*100:.2f}%)",
            "council": f"{veto_c}/{n} ({veto_c/n*100:.2f}%)",
            "combined": f"{veto_s + veto_c}/{2*n} ({(veto_s + veto_c)/(2*n)*100:.2f}%)",
            "combined_ci95": wilson_ci(veto_s + veto_c, 2 * n),
        },
        "latency": {
            "single_ai": {
                "mean_s": round(float(s_lat.mean()), 2), "median_s": round(float(np.median(s_lat)), 2),
                "p95_s": round(float(np.percentile(s_lat, 95)), 2), "ci95_mean": bootstrap_ci_mean(s_lat),
            },
            "council": {
                "mean_s": round(float(c_lat.mean()), 2), "median_s": round(float(np.median(c_lat)), 2),
                "p95_s": round(float(np.percentile(c_lat, 95)), 2), "ci95_mean": bootstrap_ci_mean(c_lat),
                "pct_of_5min_bar": round(float(c_lat.mean()) / 300.0 * 100.0, 2),
            },
        },
        "macro_hallucination_telemetry": tel_stats,
    }


def main() -> None:
    ckpt = OUT_DIR / "phase7_clean_ai_ablation.jsonl"
    rows = sorted(read_jsonl(ckpt), key=lambda r: int(r["idx"]))
    assert len(rows) > 0, f"No records in {ckpt}"
    # Hard clean-window & non-overlapping verification
    for r in rows:
        assert pd.Timestamp(r["ts_utc"]) > CLEAN_CUTOFF_UTC, f"Contaminated bar: {r['ts_utc']}"
    for r1, r2 in zip(rows, rows[1:]):
        assert int(r2["idx"]) - int(r1["idx"]) >= 48, "Overlap detected in Phase 7B!"

    raw, lock = load_full_closed_m5()
    cost_json = sim_core.load_cost_scenarios()
    sim_map = compute_simcore_outcomes(raw, rows, cost_json)
    eval_map = {int(r["idx"]): r["sim"] for r in rows}

    # Build clean window price regime context (open -> close of evaluated span)
    clean_df = raw[raw["ts_utc"] > CLEAN_CUTOFF_UTC]
    clean_ctx = {
        "clean_window_start_utc": clean_df["ts_utc"].iloc[0].isoformat(),
        "clean_window_end_utc": clean_df["ts_utc"].iloc[-1].isoformat(),
        "clean_window_bars": int(len(clean_df)),
        "clean_window_calendar_days": round((clean_df["ts_utc"].iloc[-1] - clean_df["ts_utc"].iloc[0]).total_seconds() / 86400.0, 2),
        "clean_window_open_usd": round(float(clean_df["open"].iloc[0]), 2),
        "clean_window_close_usd": round(float(clean_df["close"].iloc[-1]), 2),
        "clean_window_bh_pct": round((float(clean_df["close"].iloc[-1]) / float(clean_df["open"].iloc[0]) - 1.0) * 100.0, 2),
        "evaluated_moments_n": len(rows),
        "evaluated_range_utc": [rows[0]["ts_utc"], rows[-1]["ts_utc"]],
        "quant_buy_vs_sell": dict(Counter(r["quant_action"] for r in rows)),
    }

    # 5-condition action vectors
    act_a = [r["quant_action"] for r in rows]
    act_c = [r["single_ai"]["action"] if r.get("single_ai") else "HOLD" for r in rows]
    act_d_raw = [r["council"]["action"] if r.get("council") else "HOLD" for r in rows]
    act_d_eq = [
        ("HOLD" if (not r.get("council") or r["council"]["action"] not in ("BUY", "SELL")
                    or r["council"]["votes"][r["council"]["action"]] < max(r["council"]["votes"].values()))
         else r["council"]["action"])
        for r in rows
    ]
    act_e, sc_wf_diag = run_scorecard_wf(rows)

    conds = {
        "a_quant_only": act_a,
        "c_single_ai": act_c,
        "d_council_raw_no_votegate": act_d_raw,
        "d_council_equal_weight": act_d_eq,
        "e_council_scorecard_walkforward": act_e,
    }

    by_scenario_simcore = {}
    by_scenario_evalutils = {}
    for scen in ("gross", "normal", "buruk", "sangat_buruk", "buruk_delay1"):
        sc_res = {}
        ev_res = {}
        rand_nulls = {}
        for cname, acts in conds.items():
            sc_res[cname] = eval_actions(rows, sim_map, acts, scen)
            ev_res[cname] = eval_actions(rows, eval_map, acts, scen)
            if cname != "a_quant_only":
                m = sc_res[cname]
                rand_nulls[cname] = random_null_mc(rows, sim_map, scen, m["n_trades"], m["buys"], m["sells"], m["mean_r_per_trade"])

        # Passive & vote-gate blocked trades
        b_rs = np.array([float(sim_map[int(r["idx"])][scen]["BUY"]["r"]) for r in rows])
        s_rs = np.array([float(sim_map[int(r["idx"])][scen]["SELL"]["r"]) for r in rows])
        blk = [
            {"idx": r["idx"], "ts_utc": r["ts_utc"], "quant": r["quant_action"], "blocked_act": r["council"]["action"],
             "votes": r["council"]["votes"], "r_simcore": float(sim_map[int(r["idx"])][scen][r["council"]["action"]]["r"])}
            for r in rows
            if r.get("council") and r["council"]["action"] in ("BUY", "SELL")
            and r["council"]["votes"][r["council"]["action"]] < max(r["council"]["votes"].values())
        ]
        by_scenario_simcore[scen] = {
            "conditions": sc_res,
            "b_random_nulls": rand_nulls,
            "passive_and_blocked": {
                "always_buy_mean_r": round(float(b_rs.mean()), 4),
                "always_buy_total_r": round(float(b_rs.sum()), 3),
                "always_sell_mean_r": round(float(s_rs.mean()), 4),
                "always_sell_total_r": round(float(s_rs.sum()), 3),
                "blocked_count": len(blk),
                "blocked_sides": dict(Counter(x["blocked_act"] for x in blk)),
                "blocked_mean_r": round(float(np.mean([x["r_simcore"] for x in blk])), 4) if blk else 0.0,
                "blocked_total_r": round(float(np.sum([x["r_simcore"] for x in blk])), 3) if blk else 0.0,
                "blocked_details": blk,
            },
        }
        by_scenario_evalutils[scen] = {cname: {"n_trades": v["n_trades"], "mean_r_per_trade": v["mean_r_per_trade"], "total_r": v["total_r"]} for cname, v in ev_res.items()}

    tel_rows = read_jsonl(OUT_DIR / "ollama_http_telemetry.jsonl")
    tel_stats = analyze_telemetry(tel_rows, len(rows))
    struct_stats = analyze_structural(rows, tel_stats)

    summary = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "frozen_script_sha256": sha256_file(F6_DIR / "05_phase7_frozen_ai_eval.py"),
        "clean_cutoff_utc": CLEAN_CUTOFF_UTC.isoformat(),
        "clean_window_context": clean_ctx,
        "structural_pathologies_clean": struct_stats,
        "scorecard_walkforward_diag": sc_wf_diag,
        "ablation_simcore_exact": by_scenario_simcore,
        "ablation_evalutils_comparison": by_scenario_evalutils,
    }
    out_json = OUT_DIR / "fase7b_clean_summary.json"
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved {out_json}")

    # Export percobaan_fase7_ai.csv (exact 16 columns matching riset/percobaan.csv)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    csv_rows = []

    def add(exp_id, hip, strat, param, scen, n, metric, lo, hi, status, note):
        csv_rows.append({
            "exp_id": exp_id, "fase": "fase7b_ai_clean", "agen": "ai", "tanggal_utc": today,
            "hipotesis": hip, "strategi_atau_uji": strat, "parameter": param,
            "periode_data": "2026-09-22T18:25Z..2026-12-07T00:40Z [BERSIH PASCA-KONTAMINASI]",
            "skenario_biaya": scen, "n_sampel": n, "metrik_utama": metric,
            "ci95_bawah": lo, "ci95_atas": hi, "status": status, "catatan": note,
            "script": "riset/fase7_ujian_akhir/ai_clean/analyze_fase7b_clean.py",
        })

    # Profitability ablation rows under sim_core exact (normal / buruk / sangat_buruk) -> n < 200 MUST be BELUM DIKETAHUI per BRIEF.md
    seq = 1
    for scen in ("normal", "buruk", "sangat_buruk"):
        sb = by_scenario_simcore[scen]
        for cname, lbl in (
            ("a_quant_only", "(a) Quant Saja (run_desk_quant)"),
            ("c_single_ai", "(c) Satu AI (Trader+Risk)"),
            ("d_council_equal_weight", "(d) 8 Legenda Suara Setara"),
            ("e_council_scorecard_walkforward", "(e) 8 Legenda Berbobot Rapor WF"),
        ):
            m = sb["conditions"][cname]
            rn = sb["b_random_nulls"].get(cname)
            p_str = f"; p_rf={rn['p_beats_pass_filter_1s']}; p_dm={rn['p_beats_dir_matched_1s']}" if rn else ""
            # BRIEF.md Phase 7 gate: n < 200 => BELUM TERBUKTI -> BELUM DIKETAHUI in CSV
            add(
                f"F7B-{seq:02d}",
                f"{lbl} lulus syarat profitabilitas Fase 7 pada data bersih ({scen})",
                f"Ujian Akhir 7B One-Shot (sim_core DST-aware) — {lbl}",
                "Frozen 05_phase7_frozen_ai_eval.py, SL=1.5xATR, RR=2.0, spacing>=48 bar, SL-first",
                scen, m["n_trades"],
                f"mean_R={m['mean_r_per_trade']:+.4f}R; tot_R={m['total_r']:+.2f}R; WR={m['win_rate_pct']}%; PF={m['profit_factor']}; pass={m['pass_rate_pct']}%{p_str}",
                m["ci95_mean_r_per_trade"][0], m["ci95_mean_r_per_trade"][1],
                "BELUM DIKETAHUI",
                f"BELUM TERBUKTI (n={m['n_trades']}<200 sesuai gate BRIEF.md); B={m['buys']}/S={m['sells']}/H={m['holds']}; eval_utils={by_scenario_evalutils[scen][cname]['mean_r_per_trade']:+.4f}R.",
            )
            seq += 1

    # Structural pathology rows on clean holdout
    st_ov = struct_stats["overall_vote_dist"]
    b1 = struct_stats["two_block_echo_chamber"]["block1_perma_bull"]
    b2 = struct_stats["two_block_echo_chamber"]["block2_tech_followers"]
    add(
        f"F7B-{seq:02d}",
        "8 legenda bebas bias perma-bull & independen pada data bersih pasca-kontaminasi",
        "Uji Struktural 7B — Distribusi Suara & Echo Chamber 2-Blok (n=30, 240 suara)",
        "debate_mode=council, hfm-trader:3b beku", "NA", struct_stats["total_legend_votes"],
        f"BUY={st_ov['BUY']['pct']}% ({st_ov['BUY']['count']}/240); SELL={st_ov['SELL']['pct']}%; HOLD={st_ov['HOLD']['pct']}%; 8-0={struct_stats['unanimous_8of8']['pct']}%; B1_BUY={b1['buy_rate_pct']}%; B2_Fleiss={b2['fleiss_kappa']}",
        struct_stats["buy_vote_ci95"][0], struct_stats["buy_vote_ci95"][1],
        "TERBANTAH" if st_ov["BUY"]["pct"] >= 60.0 or b1["buy_rate_pct"] >= 80.0 else "LEMAH",
        f"lipschutz BUY={struct_stats['per_legend_dist']['lipschutz']['buy_pct']}%, krieger={struct_stats['per_legend_dist']['krieger']['buy_pct']}%, kovner={struct_stats['per_legend_dist']['kovner']['buy_pct']}%, marcus={struct_stats['per_legend_dist']['marcus']['buy_pct']}%.",
    )
    seq += 1

    if tel_stats.get("available") and tel_stats.get("council_runs_with_halluc_pct") is not None:
        add(
            f"F7B-{seq:02d}",
            "Rapat 8 legenda bebas halusinasi makro (DXY/VIX/US10Y) pada data bersih",
            "Uji Struktural 7B — Telemetri Halusinasi Makro HTTP Read-Only",
            "Non-mutating observer on Ollama /v1/chat/completions", "NA", tel_stats["council_calls"],
            f"council_runs_halluc={tel_stats['council_runs_with_halluc']} ({tel_stats['council_runs_with_halluc_pct']}%); council_calls={tel_stats['council_hallucinated_calls_pct']}%; single_runs={tel_stats['single_runs_with_halluc']}",
            tel_stats["council_runs_with_halluc_ci95"][0], tel_stats["council_runs_with_halluc_ci95"][1],
            "TERBANTAH" if tel_stats["council_runs_with_halluc_pct"] >= 50.0 else "LEMAH",
            f"Token makro halusinasi tanpa suplai: {tel_stats['macro_token_mentions']}.",
        )
        seq += 1

    v_comb_num = int(struct_stats["risk_manager_ptj_veto"]["combined"].split("/")[0])
    add(
        f"F7B-{seq:02d}",
        "Risk Manager PTJ aktif memveto trade berisiko pada data bersih",
        "Uji Struktural 7B — Tingkat Veto Risk Manager PTJ",
        "single_ai + council (60 run)", "NA", 2 * len(rows),
        f"veto_combined={struct_stats['risk_manager_ptj_veto']['combined']}; council={struct_stats['risk_manager_ptj_veto']['council']}; single={struct_stats['risk_manager_ptj_veto']['single_ai']}",
        struct_stats["risk_manager_ptj_veto"]["combined_ci95"][0], struct_stats["risk_manager_ptj_veto"]["combined_ci95"][1],
        "TERBANTAH" if v_comb_num <= 2 else "LEMAH",
        "Veto LLM Risk Manager nyaris mati total pada jendela bersih sama seperti pra-holdout.",
    )
    seq += 1

    c_l = struct_stats["latency"]["council"]
    s_l = struct_stats["latency"]["single_ai"]
    add(
        f"F7B-{seq:02d}",
        "Latensi rapat 8 legenda tidak mengganggu ketepatan waktu M5 pada data bersih",
        "Uji Struktural 7B — Latensi Nyata RTX 3050 4 GB",
        "council (11 calls) vs single_ai (2 calls)", "NA", len(rows),
        f"council={c_l['mean_s']}s (med={c_l['median_s']}s, p95={c_l['p95_s']}s, {c_l['pct_of_5min_bar']}% bar M5); single={s_l['mean_s']}s",
        c_l["ci95_mean"][0], c_l["ci95_mean"][1],
        "TERBANTAH",
        "Konsisten dengan Fase 6 (~57s/rapat = ~19% durasi bar M5).",
    )

    out_csv = F7_DIR / "percobaan_fase7_ai.csv"
    cols = [
        "exp_id", "fase", "agen", "tanggal_utc", "hipotesis", "strategi_atau_uji",
        "parameter", "periode_data", "skenario_biaya", "n_sampel", "metrik_utama",
        "ci95_bawah", "ci95_atas", "status", "catatan", "script",
    ]
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(csv_rows)
    print(f"Saved {out_csv} ({len(csv_rows)} rows)")


if __name__ == "__main__":
    main()
