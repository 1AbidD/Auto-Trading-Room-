"""Independent Adversarial Verification of Fase 7B (One-Shot Clean AI Holdout).

Per coordinator brief #39, independently verifies from raw artifacts:
1. Integrity & holdout lock: frozen script SHA256, XAUUSD_M5.csv SHA256, holdout canonical
   SHA256, 30/30 moments strictly > 2026-09-22T18:20:00Z, non-overlapping (>= 48 bars),
   exact clean window length (14,624 bars) & bear market B&H (-12.56%).
2. Zero look-ahead / causality audit:
   (a) Prefix-truncation test on build_htf_cache + build_snapshot_at + run_desk_quant
       (confirming 0 future bars leak into snapshot/HTF inputs at evaluated moments).
   (b) Scorecard walk-forward causality (verifying min spacing >= 480 bars >> HORIZON_BARS=48,
       so every prior meeting outcome settles >= 432 bars before the next meeting).
3. Moment-selection bias audit:
   (a) Deterministically re-derives the exact 30 moment indices from 05_phase7_frozen_ai_eval.py
       rules (confirming 0 cherry-picking).
   (b) Computes sim_core.py `buruk` R across the ENTIRE clean-window run_desk_quant population
       (all bars with spread<=80 AND all non-overlapping spacing>=48 moments) to test whether
       the 30-moment `+0.2258R` quant baseline is representative or small-sample phase luck.
4. Independent exact sim_core.py replication across all 5 conditions (a)-(e) and 5 scenarios
   (gross/normal/buruk/sangat_buruk/buruk_delay1), plus independent B=10,000 MC random nulls,
   plus exact audit of the 4 scorecard.py decision overrides (-4.936R destruction).
5. Independent audit of all 4 structural pathologies on the clean window:
   240 legend votes (70.0% BUY, Block-1 95.0% BUY, Block-2 Fleiss kappa 0.7975),
   390 HTTP telemetry calls (0 errors, exact 13-call role cadence, 24/30 council macro
   hallucinations), PTJ Risk Manager veto (0/60), and council latency (med 60.94s / mean 98.38s).
6. BRIEF.md compliance check on percobaan_fase7_ai.csv (16-col schema, n<200 profitability
   claims strictly labeled BELUM DIKETAHUI / BELUM TERBUKTI).
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO = Path(r"d:\trading + github")
F7B_DIR = REPO / "riset" / "fase7_ujian_akhir" / "ai_clean"
F7_CSV = REPO / "riset" / "fase7_ujian_akhir" / "percobaan_fase7_ai.csv"
FROZEN_SCRIPT = REPO / "riset" / "fase6_ai" / "05_phase7_frozen_ai_eval.py"
OUT_JSON = REPO / "riset" / "fase8_bantahan" / "verify_fase7b_ai.json"

sys.path.insert(0, str(REPO / "hfm_trading_bot" / "agent_desk"))
sys.path.insert(0, str(REPO / "riset" / "fase3_sinyal"))
sys.path.insert(0, str(REPO / "riset" / "fase6_ai"))

from desk import agents, scorecard, store  # noqa: E402
import eval_utils as eu  # noqa: E402
import sim_core  # noqa: E402

TZ_ATH = ZoneInfo("Europe/Athens")
CLEAN_CUTOFF = pd.Timestamp("2026-09-22T18:20:00+00:00")
HOLDOUT_CUTOFF = pd.Timestamp("2026-06-07T00:00:00+00:00")
EXPECTED_FROZEN_SHA = "fdc40cce1efdab476cc5e8755c0abc84f335a51d2b00d07a789ed3acfcfceb93"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def fleiss_kappa(vote_matrix: list[list[str]], labels=("BUY", "HOLD", "SELL")) -> float:
    counts = np.array([[row.count(l) for l in labels] for row in vote_matrix], dtype=float)
    n_i = counts.sum(axis=1)
    p_j = counts.sum(axis=0) / n_i.sum()
    P_i = np.sum(counts * (counts - 1.0), axis=1) / (n_i * (n_i - 1.0))
    P_bar = float(P_i.mean())
    P_e = float(np.sum(p_j ** 2))
    return (P_bar - P_e) / (1.0 - P_e)


def sim_single_bar(idx: int, side_i: int, atr14: float, delay: int,
                   opens, highs, lows, closes, sp_a, sm_a, ss_a, cum_swap, sw_l) -> float:
    eb = idx + 1 + delay
    sl_d = 1.5 * atr14
    ep = opens[eb] + sp_a[eb] if side_i == 1 else opens[eb]
    ef = ep + sm_a[eb] if side_i == 1 else ep - sm_a[eb]
    sl = ep - sl_d if side_i == 1 else ep + sl_d
    tp = ep + 2.0 * sl_d if side_i == 1 else ep - 2.0 * sl_d
    res = sim_core.simulate_position_exit(
        eb, ef, side_i, sl, tp, sl_d, True, False,
        opens, highs, lows, closes, sp_a, ss_a, cum_swap, sw_l, max_hold_bars=47,
    )
    return float(res["r_mult"])


def main() -> None:
    report: dict = {"checks": {}, "discrepancies": []}
    summary = json.loads((F7B_DIR / "fase7b_clean_summary.json").read_text(encoding="utf-8"))
    rows = sorted(read_jsonl(F7B_DIR / "phase7_clean_ai_ablation.jsonl"), key=lambda r: int(r["idx"]))
    tel = read_jsonl(F7B_DIR / "ollama_http_telemetry.jsonl")

    # 1. Hashes & clean-window integrity
    frozen_sha = sha256_file(FROZEN_SCRIPT)
    lock = sim_core.load_holdout_lock()
    m5_sha = sha256_file(sim_core.HFM_M5_PATH)
    raw = pd.read_csv(sim_core.HFM_M5_PATH).sort_values("time").iloc[:-1].reset_index(drop=True)
    raw["ts_utc"] = pd.to_datetime(raw["time"].astype("int64"), unit="s").dt.tz_localize(
        TZ_ATH, ambiguous="infer", nonexistent="shift_forward"
    ).dt.tz_convert("UTC")
    hold = raw[raw["ts_utc"] >= HOLDOUT_CUTOFF]
    hold_sha = hashlib.sha256(
        hold[["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]]
        .to_csv(index=False, lineterminator="\n").encode("utf-8")
    ).hexdigest()
    raw = sim_core._add_calendar_columns(raw)

    clean_df = raw[raw["ts_utc"] > CLEAN_CUTOFF]
    bh_pct = round((float(clean_df["close"].iloc[-1]) / float(clean_df["open"].iloc[0]) - 1.0) * 100.0, 2)

    n_contam = sum(1 for r in rows if pd.Timestamp(r["ts_utc"]) <= CLEAN_CUTOFF)
    spacings = [int(b["idx"]) - int(a["idx"]) for a, b in zip(rows, rows[1:])]
    min_spacing = min(spacings)
    ts_mismatches = sum(1 for r in rows if raw["ts_utc"].iloc[int(r["idx"])].isoformat() != r["ts_utc"])

    report["checks"]["integrity"] = {
        "frozen_sha_ok": frozen_sha == EXPECTED_FROZEN_SHA == summary["frozen_script_sha256"],
        "m5_sha_ok": m5_sha == lock["hashes"]["XAUUSD_M5_csv_sha256"],
        "holdout_sha_ok": hold_sha == lock["hashes"]["holdout_block_csv_sha256"],
        "n_rows": len(rows),
        "n_contaminated_bars": n_contam,
        "min_spacing_bars": min_spacing,
        "max_spacing_bars": max(spacings),
        "ts_idx_mismatches": ts_mismatches,
        "clean_bars": int(len(clean_df)),
        "clean_bh_pct": bh_pct,
    }
    assert all([
        report["checks"]["integrity"]["frozen_sha_ok"],
        report["checks"]["integrity"]["m5_sha_ok"],
        report["checks"]["integrity"]["holdout_sha_ok"],
        len(rows) == 30, n_contam == 0, min_spacing >= 48,
        ts_mismatches == 0, len(clean_df) == 14624, bh_pct == -12.56,
    ])

    # 2. Causality / Look-Ahead Audit (Prefix-Truncation + Scorecard Timing)
    htf_full = eu.build_htf_cache(raw)
    prefix_test_idxs = [int(rows[0]["idx"]), int(rows[14]["idx"]), int(rows[29]["idx"])]
    prefix_leaks = 0
    for pidx in prefix_test_idxs:
        snap_full = eu.build_snapshot_at(raw, pidx, htf_full)
        sub_prefix = raw.iloc[: pidx + 1].copy()
        htf_pref = eu.build_htf_cache(sub_prefix)
        snap_pref = eu.build_snapshot_at(sub_prefix, pidx, htf_pref)
        if json.dumps(snap_full, sort_keys=True) != json.dumps(snap_pref, sort_keys=True):
            prefix_leaks += 1
    scorecard_settlement_margin_bars = min_spacing - scorecard.HORIZON_BARS
    report["checks"]["causality"] = {
        "prefix_truncation_tested_n": len(prefix_test_idxs),
        "prefix_truncation_leaks": prefix_leaks,
        "scorecard_horizon_bars": scorecard.HORIZON_BARS,
        "min_spacing_bars": min_spacing,
        "min_settlement_margin_before_next_meeting_bars": scorecard_settlement_margin_bars,
        "scorecard_wf_causal": scorecard_settlement_margin_bars > 0,
    }
    assert prefix_leaks == 0 and scorecard_settlement_margin_bars > 0

    # 3. Moment-Selection Bias Audit vs Full Clean-Window Population
    opens = raw["open"].to_numpy(dtype=float)
    highs = raw["high"].to_numpy(dtype=float)
    lows = raw["low"].to_numpy(dtype=float)
    closes = raw["close"].to_numpy(dtype=float)
    zero = np.zeros(len(raw), dtype=float)
    cum_swap = sim_core.precompute_cumulative_swap_units(
        raw["srv_date_ord"].to_numpy(dtype=np.int64),
        raw["srv_dow"].to_numpy(dtype=np.int8),
    )
    cost_json = sim_core.load_cost_scenarios()
    sc_cfgs = {s: sim_core.build_scenario_arrays(raw, cost_json, s) for s in ("normal", "buruk", "sangat_buruk")}
    cfg_b = sc_cfgs["buruk"]

    # Precompute non-overlapping pool deterministically matching 05_phase7_frozen_ai_eval.py
    clean_start_pos = int(raw.index[raw["ts_utc"] > CLEAN_CUTOFF][0])
    nonoverlap_pool = []
    last_i = -999
    for i in range(clean_start_pos, len(raw) - scorecard.HORIZON_BARS - 2):
        if i - last_i < 48:
            continue
        if float(raw["spread"].iloc[i]) > 80.0:
            continue
        snap = eu.build_snapshot_at(raw, i, None)
        as_of = raw["ts_utc"].iloc[i].strftime("%Y-%m-%d")
        q = agents.run_desk_quant("XAUUSD", as_of, snap)
        if q["action"] in ("BUY", "SELL"):
            nonoverlap_pool.append((i, q["action"], float(snap["atr14"])))
            last_i = i

    pick = np.linspace(0, len(nonoverlap_pool) - 1, 30, dtype=int)
    rebuilt_30_idxs = [nonoverlap_pool[k][0] for k in pick]
    actual_30_idxs = [int(r["idx"]) for r in rows]
    deterministic_match = (rebuilt_30_idxs == actual_30_idxs)

    # Evaluate sim_core buruk R across the ENTIRE non-overlapping pool (all spacing>=48 moments)
    pool_rs = np.array([
        sim_single_bar(i, 1 if act == "BUY" else -1, atr14, 0,
                       opens, highs, lows, closes, cfg_b["spread_arr"], cfg_b["slip_mkt_arr"],
                       cfg_b["slip_sl_arr"], cum_swap, cfg_b["swap_long_usd"])
        for (i, act, atr14) in nonoverlap_pool
    ], dtype=float)
    sel30_rs = pool_rs[pick]
    obs_30_mean = float(sel30_rs.mean())

    # Also compute ALL clean-window quant signals (every bar, spread<=80) via exact sim_core.compute_desk_indicators_and_signals
    warmup_lo = clean_start_pos - 500
    sub_df = raw.iloc[warmup_lo:].copy().reset_index(drop=True)
    sub_df["volume"] = sub_df["tick_volume"]
    sub_df["in_2023_dropout"] = False
    q_arr = sim_core.compute_desk_indicators_and_signals(sub_df, verify_n=50)
    local_start = clean_start_pos - warmup_lo
    local_end = len(sub_df) - scorecard.HORIZON_BARS - 2
    sub_idx_arr = np.arange(len(sub_df))
    c_mask = (sub_idx_arr >= local_start) & (sub_idx_arr < local_end) & (sub_df["spread"].to_numpy() <= 80.0) & (q_arr["action"] != 0)
    all_clean_idxs = sub_idx_arr[c_mask] + warmup_lo
    all_clean_sides = q_arr["action"][c_mask]
    all_clean_atrs = q_arr["atr14"][c_mask]
    all_clean_rs = np.array([
        sim_single_bar(int(i), int(si), float(atr), 0,
                       opens, highs, lows, closes, cfg_b["spread_arr"], cfg_b["slip_mkt_arr"],
                       cfg_b["slip_sl_arr"], cum_swap, cfg_b["swap_long_usd"])
        for i, si, atr in zip(all_clean_idxs, all_clean_sides, all_clean_atrs)
    ], dtype=float)

    # Compare 30-moment linspace sample against 10,000 random k=30 draws from nonoverlap_pool
    rng_sel = np.random.default_rng(88888)
    rand30_means = np.array([
        pool_rs[rng_sel.choice(len(pool_rs), size=30, replace=False)].mean()
        for _ in range(10000)
    ])
    p_sel_luck = float((rand30_means >= obs_30_mean - 1e-12).mean())

    # Check all contiguous evenly-spaced phase offsets of size 30 across nonoverlap_pool
    step = len(nonoverlap_pool) // 30
    phase_means = []
    for off in range(max(1, step)):
        idxs_p = np.linspace(off, len(nonoverlap_pool) - 1 - (step - 1 - off), 30, dtype=int)
        phase_means.append(round(float(pool_rs[idxs_p].mean()), 4))

    report["checks"]["moment_selection_bias"] = {
        "deterministic_30_idx_match": deterministic_match,
        "all_clean_quant_signals_n": int(len(all_clean_rs)),
        "all_clean_quant_buruk_mean_r": round(float(all_clean_rs.mean()), 4),
        "all_clean_quant_buy_mean_r": round(float(all_clean_rs[all_clean_sides == 1].mean()), 4),
        "all_clean_quant_sell_mean_r": round(float(all_clean_rs[all_clean_sides == -1].mean()), 4),
        "nonoverlap_pool_n": int(len(nonoverlap_pool)),
        "nonoverlap_pool_buruk_mean_r": round(float(pool_rs.mean()), 4),
        "nonoverlap_pool_buruk_sd_r": round(float(pool_rs.std(ddof=1)), 4),
        "selected_30_linspace_buruk_mean_r": round(obs_30_mean, 4),
        "p_random_30_from_pool_ge_linspace": round(p_sel_luck, 4),
        "phase_shift_30_means": phase_means,
        "phase_shift_min_max": [min(phase_means), max(phase_means)],
    }
    assert deterministic_match, "Selected 30 indices do not match frozen script deterministic linspace!"

    # 4. Independent sim_core.py replication across all 5 scenarios & 5 conditions
    sim_map: dict[int, dict] = {}
    for r in rows:
        idx = int(r["idx"])
        atr14 = float(r["atr14"])
        sim_map[idx] = {}
        for sk, base, delay in (
            ("gross", "gross", 0), ("normal", "normal", 0), ("buruk", "buruk", 0),
            ("sangat_buruk", "sangat_buruk", 0), ("buruk_delay1", "buruk", 1),
        ):
            if base == "gross":
                sp_a = sm_a = ss_a = zero
                sw_l = 0.0
            else:
                c = sc_cfgs[base]
                sp_a, sm_a, ss_a, sw_l = c["spread_arr"], c["slip_mkt_arr"], c["slip_sl_arr"], c["swap_long_usd"]
            sim_map[idx][sk] = {
                "BUY": sim_single_bar(idx, 1, atr14, delay, opens, highs, lows, closes, sp_a, sm_a, ss_a, cum_swap, sw_l),
                "SELL": sim_single_bar(idx, -1, atr14, delay, opens, highs, lows, closes, sp_a, sm_a, ss_a, cum_swap, sw_l),
            }

    # Independent scorecard walk-forward replay
    tmp_dir = REPO / "riset" / "fase8_bantahan" / "_tmp_wf_verify"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    st = store.Store(tmp_dir)
    act_a = [r["quant_action"] for r in rows]
    act_c = [r["single_ai"]["action"] for r in rows]
    act_d_raw = [r["council"]["action"] for r in rows]
    act_d_eq = [
        ("HOLD" if (r["council"]["action"] not in ("BUY", "SELL")
                    or r["council"]["votes"][r["council"]["action"]] < max(r["council"]["votes"].values()))
         else r["council"]["action"])
        for r in rows
    ]
    act_e = []
    sc_diff_details = []
    for k, r in enumerate(rows):
        scores = st.meeting_scores()
        cards = scorecard.report_cards(scores)
        c = r["council"]
        clist = [{"id": pid, "action": act} for pid, act in c["legends"].items()]
        raw_act = c["action"]
        w_v = scorecard.tally(clist, cards)
        blocked = False
        if raw_act in ("BUY", "SELL"):
            n_ctx, avg_ctx = scorecard.setup_record(scores, r["ctx"], raw_act)
            if w_v[raw_act] < max(w_v.values()) or scorecard.setup_refused(n_ctx, avg_ctx):
                blocked = True
        eff_e = "HOLD" if (blocked or raw_act not in ("BUY", "SELL")) else raw_act
        if eff_e != act_d_eq[k]:
            sc_diff_details.append({
                "meeting_no": k + 1, "ts_utc": r["ts_utc"], "eq": act_d_eq[k], "sc": eff_e,
                "buruk_r_of_eq": round(sim_map[int(r["idx"])]["buruk"][act_d_eq[k]], 4) if act_d_eq[k] in ("BUY", "SELL") else 0.0,
            })
        act_e.append(eff_e)
        calls = {
            "pemantau": r["quant_action"], **c["legends"], "trader": c["trader_action"],
            "risk": "HOLD" if c["risk_verdict"] == "downgrade_to_hold" else c["trader_action"],
            "bos": eff_e,
        }
        st.record_meeting_score(k + 1, r["ctx"], r["quant_action"], r["scorecard_r_buy"], r["scorecard_r_sell"], calls, float(k + 1))
    shutil.rmtree(tmp_dir, ignore_errors=True)

    conds = {
        "a_quant_only": act_a,
        "c_single_ai": act_c,
        "d_council_raw_no_votegate": act_d_raw,
        "d_council_equal_weight": act_d_eq,
        "e_council_scorecard_walkforward": act_e,
    }
    max_diff_mean = 0.0
    max_diff_tot = 0.0
    replicated_buruk = {}
    for sk in ("gross", "normal", "buruk", "sangat_buruk", "buruk_delay1"):
        for cname, acts in conds.items():
            rs = [sim_map[int(r["idx"])][sk][a] for r, a in zip(rows, acts) if a in ("BUY", "SELL")]
            m_ind = round(float(np.mean(rs)), 4)
            t_ind = round(float(np.sum(rs)), 3)
            rep = summary["ablation_simcore_exact"][sk]["conditions"][cname]
            dm = abs(m_ind - rep["mean_r_per_trade"])
            dt = abs(t_ind - rep["total_r"])
            max_diff_mean = max(max_diff_mean, dm)
            max_diff_tot = max(max_diff_tot, dt)
            if dm > 0.0005 or dt > 0.005 or len(rs) != rep["n_trades"]:
                report["discrepancies"].append(f"{sk}/{cname}: ind=({len(rs)}, {m_ind}, {t_ind}) vs rep=({rep['n_trades']}, {rep['mean_r_per_trade']}, {rep['total_r']})")
            if sk in ("buruk", "buruk_delay1"):
                replicated_buruk.setdefault(sk, {})[cname] = {"n": len(rs), "mean_r": m_ind, "total_r": t_ind}

    # Independent B=10,000 random-filter MC check on buruk & buruk_delay1
    rng_mc = np.random.default_rng(77777)
    mc_check = {}
    for sk in ("buruk", "buruk_delay1"):
        q_rs = np.array([sim_map[int(r["idx"])][sk][r["quant_action"]] for r in rows])
        b_rs = np.array([sim_map[int(r["idx"])][sk]["BUY"] for r in rows])
        s_rs = np.array([sim_map[int(r["idx"])][sk]["SELL"] for r in rows])
        mc_check[sk] = {}
        for cname in ("c_single_ai", "d_council_equal_weight", "e_council_scorecard_walkforward"):
            acts = conds[cname]
            nb = sum(1 for a in acts if a == "BUY")
            ns = sum(1 for a in acts if a == "SELL")
            k_tr = nb + ns
            obs_m = replicated_buruk[sk][cname]["mean_r"]
            p_rf = None
            if k_tr < 30:
                rf = np.array([q_rs[rng_mc.choice(30, size=k_tr, replace=False)].mean() for _ in range(10000)])
                p_rf = round(float((rf >= obs_m - 1e-12).mean()), 4)
            lbl = np.array([1] * nb + [-1] * ns + [0] * (30 - k_tr))
            dm = np.array([
                np.concatenate([b_rs[p == 1], s_rs[p == -1]]).mean()
                for p in (rng_mc.permutation(lbl) for _ in range(10000))
            ])
            p_dm = round(float((dm >= obs_m - 1e-12).mean()), 4)
            mc_check[sk][cname] = {"p_rf_10k": p_rf, "p_dm_10k": p_dm}

    report["checks"]["ablation_parity"] = {
        "max_diff_mean_r": round(max_diff_mean, 6),
        "max_diff_total_r": round(max_diff_tot, 6),
        "scorecard_changes_vs_eq": sc_diff_details,
        "scorecard_buruk_delta_r": round(
            replicated_buruk["buruk"]["e_council_scorecard_walkforward"]["total_r"]
            - replicated_buruk["buruk"]["d_council_equal_weight"]["total_r"], 3
        ),
        "replicated_buruk": replicated_buruk,
        "independent_mc_10k": mc_check,
    }

    # 5. Telemetry & structural pathologies audit
    non_200 = sum(1 for x in tel if x.get("status_code") != 200)
    cadence_ok = True
    c_runs_h = s_runs_h = c_calls_h = s_calls_h = 0
    tok_cnt = Counter()
    for m in range(30):
        sl = tel[m * 13 : (m + 1) * 13]
        if "technical analyst" not in sl[2]["role_hint"].lower():
            cadence_ok = False
        if not all("legendary" in sl[j]["role_hint"].lower() for j in range(3, 11)):
            cadence_ok = False
        if any(x["hallucinated_macro"] for x in sl[:2]):
            s_runs_h += 1
        if any(x["hallucinated_macro"] for x in sl[2:]):
            c_runs_h += 1
        s_calls_h += sum(1 for x in sl[:2] if x["hallucinated_macro"])
        c_calls_h += sum(1 for x in sl[2:] if x["hallucinated_macro"])
        for x in sl:
            for tok in (x.get("macro_matches") or []):
                tok_cnt[tok] += 1

    legends = list(agents.FOREX_LEGENDS.keys())
    all_votes = [r["council"]["legends"][p] for r in rows for p in legends]
    vc = Counter(all_votes)
    b1 = ["lipschutz", "krieger", "kovner", "marcus"]
    b2 = ["soros", "druckenmiller", "ptj", "lien"]
    b1_buy = sum(1 for r in rows for p in b1 if r["council"]["legends"][p] == "BUY") / (30 * 4) * 100.0
    b2_fk = round(fleiss_kappa([[r["council"]["legends"][p] for p in b2] for r in rows]), 4)
    veto_s = sum(1 for r in rows if r["single_ai"]["risk_verdict"] == "downgrade_to_hold")
    veto_c = sum(1 for r in rows if r["council"]["risk_verdict"] == "downgrade_to_hold")
    c_lat = np.array([float(r["council_s"]) for r in rows])
    s_lat = np.array([float(r["single_ai_s"]) for r in rows])

    report["checks"]["telemetry_and_structural"] = {
        "n_http_calls": len(tel),
        "non_200_errors": non_200,
        "exact_13_call_role_cadence": cadence_ok,
        "council_runs_halluc": f"{c_runs_h}/30",
        "council_calls_halluc": f"{c_calls_h}/330",
        "single_runs_halluc": f"{s_runs_h}/30",
        "token_counts": dict(tok_cnt),
        "total_votes": len(all_votes),
        "BUY": vc["BUY"], "SELL": vc["SELL"], "HOLD": vc["HOLD"],
        "buy_pct": round(vc["BUY"] / len(all_votes) * 100.0, 2),
        "b1_buy_pct": round(b1_buy, 2),
        "b2_fleiss_kappa": b2_fk,
        "veto_single": veto_s, "veto_council": veto_c,
        "council_med_s": round(float(np.median(c_lat)), 2),
        "council_mean_s": round(float(c_lat.mean()), 2),
        "council_p95_s": round(float(np.percentile(c_lat, 95)), 2),
        "single_med_s": round(float(np.median(s_lat)), 2),
        "single_mean_s": round(float(s_lat.mean()), 2),
    }
    assert len(tel) == 390 and non_200 == 0 and cadence_ok
    assert c_runs_h == 24 and c_calls_h == 48 and s_runs_h == 1 and dict(tok_cnt) == {"DXY": 41, "VIX": 36, "US10Y": 10}
    assert vc["BUY"] == 168 and vc["SELL"] == 65 and vc["HOLD"] == 7
    assert round(b1_buy, 2) == 95.0 and b2_fk == 0.7975
    assert veto_s == 0 and veto_c == 0

    # 6. CSV schema & BRIEF.md compliance check
    expected_cols = [
        "exp_id", "fase", "agen", "tanggal_utc", "hipotesis", "strategi_atau_uji",
        "parameter", "periode_data", "skenario_biaya", "n_sampel", "metrik_utama",
        "ci95_bawah", "ci95_atas", "status", "catatan", "script",
    ]
    with F7_CSV.open("r", encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        csv_cols = rdr.fieldnames
        csv_rows = list(rdr)
    prof_bad_status = [r["exp_id"] for r in csv_rows[:12] if r["status"] != "BELUM DIKETAHUI"]
    struct_bad_status = [r["exp_id"] for r in csv_rows[12:] if r["status"] != "TERBANTAH"]
    report["checks"]["csv"] = {
        "cols_exact": csv_cols == expected_cols,
        "n_rows": len(csv_rows),
        "prof_rows_all_belum_diketahui": len(prof_bad_status) == 0,
        "struct_rows_all_terbantah": len(struct_bad_status) == 0,
    }
    assert csv_cols == expected_cols and len(csv_rows) == 16 and not prof_bad_status and not struct_bad_status

    report["verdict"] = "PASS" if not report["discrepancies"] else "FAIL"
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    assert report["verdict"] == "PASS", f"Discrepancies: {report['discrepancies']}"


if __name__ == "__main__":
    main()
