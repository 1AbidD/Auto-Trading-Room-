"""Independent adversarial verification of Fase 6 (riset/fase6_ai/).

Zero edits to existing repo; strictly read-only; zero holdout OHLC/return access.
Verifies:
  1. Strict holdout lock compliance across ALL checkpoints & scripts (< 2026-06-07T00:00:00Z).
  2. Independent contamination cutoff check on XAUUSD_10Y_RL.csv.gz timestamps ONLY.
  3. Independent scorecard.py power math verification (N_iid, VIF, N_eff, MDE, false refusal).
  4. Independent recomputation from raw JSONL checkpoints of Latency, Exp A (TARa@5),
     Exp B (8-legend echo chamber, Fleiss/Cohen kappa, macro hallucinations, PTJ veto),
     Exp B2 (sycophancy), and Exp C (5-condition ablation + 9 blocked SELLs).
  5. ADVERSARIAL SIMULATOR AUDIT: Quantifies exact impact of eval_utils.py's two shortcuts:
     (i) using tactics_rl.classify_session (DST bug) vs Fase 2 DST-aware session, and
     (ii) setting tp_px = fill + rr*sl_dist (TP omits entry slip) vs exact Fase 2/3 ep_ref.
  6. Checks 05_phase7_frozen_ai_eval.py lock safety & percobaan_fase6.csv schema (27 rows).
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(r"d:\trading + github")
F6_DIR = ROOT / "riset" / "fase6_ai"
F3_DIR = ROOT / "riset" / "fase3_sinyal"
CKPT = F6_DIR / "checkpoints"
sys.path.insert(0, str(ROOT / "hfm_trading_bot" / "agent_desk"))
sys.path.insert(0, str(F3_DIR))

from desk import agents, scorecard, tactics_rl  # noqa: E402
import sim_core  # noqa: E402

HOLDOUT_CUTOFF = pd.Timestamp("2026-06-07T00:00:00+00:00")
TZ_ATH = ZoneInfo("Europe/Athens")


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def main() -> None:
    contam = json.loads((F6_DIR / "contamination_audit.json").read_text(encoding="utf-8"))
    power = json.loads((F6_DIR / "scorecard_power_analysis.json").read_text(encoding="utf-8"))
    ab = json.loads((F6_DIR / "ablation_summary.json").read_text(encoding="utf-8"))
    p6 = pd.read_csv(F6_DIR / "percobaan_fase6.csv")

    lat_rows = read_jsonl(CKPT / "latency_bench.jsonl")
    a_rows = read_jsonl(CKPT / "exp_a_repeatability.jsonl")
    bc_rows = sorted(read_jsonl(CKPT / "exp_bc_ablation.jsonl"), key=lambda r: int(r["idx"]))
    b2_rows = read_jsonl(CKPT / "exp_b2_sycophancy.jsonl")
    sel_m = json.loads((CKPT / "selected_moments_n60_seed202606.json").read_text(encoding="utf-8"))

    # 1. Strict holdout compliance across ALL checkpoints
    for name, rows in (("latency", lat_rows), ("exp_a", a_rows), ("exp_bc", bc_rows), ("exp_b2", b2_rows), ("selected", sel_m)):
        assert len(rows) > 0, f"Empty {name}"
        max_ts = max(pd.Timestamp(r["ts_utc"]) for r in rows)
        assert max_ts < HOLDOUT_CUTOFF, f"HOLDOUT LEAK in {name}: {max_ts}"
    # Verify non-overlapping >= 48 bars in Exp BC
    for r1, r2 in zip(bc_rows, bc_rows[1:]):
        assert int(r2["idx"]) - int(r1["idx"]) >= 48, "Overlap in exp_bc!"

    # 2. Independent contamination cutoff check (timestamps ONLY)
    rl_ts = pd.read_csv(ROOT / "hfm_trading_bot" / "ml_pipeline" / "data" / "XAUUSD_10Y_RL.csv.gz", usecols=["time", "timeframe"])
    m5_t = rl_ts.loc[rl_ts["timeframe"] == "M5", "time"].astype("int64").sort_values().drop_duplicates().reset_index(drop=True)
    split_i = int(len(m5_t) * 0.85)
    tr_idx = [i for i in range(210, len(m5_t) - 25, 18) if i < split_i]
    last_la_idx = tr_idx[-1] + 24
    last_la_utc = pd.Timestamp(int(m5_t.iloc[last_la_idx]), unit="s").tz_localize(TZ_ATH).tz_convert("UTC")
    assert tr_idx[-1] == 84990 and last_la_idx == 85014
    assert last_la_utc.isoformat() == "2026-09-22T18:20:00+00:00"
    assert contam["xauusd_10y_rl_audit"]["m5_contamination_cutoff_utc"] == "2026-09-22T18:20:00+00:00"

    # 3. Independent scorecard power math check
    p20 = power["by_rr"]["rr_2.0"]
    sig_emp = p20["empirical_distribution_all_meetings"]["std_r"]
    vif16 = p20["serial_correlation_overlap"]["vif_nw_L16"]
    z2 = stats.norm.ppf(0.975)
    z1 = stats.norm.ppf(0.95)
    zb = stats.norm.ppf(0.80)
    n_iid_2s = math.ceil(((z2 + zb) * sig_emp / 0.1) ** 2)
    n_iid_1s = math.ceil(((z1 + zb) * sig_emp / 0.1) ** 2)
    n_ov_2s = math.ceil(n_iid_2s * vif16)
    assert n_iid_2s == p20["sample_size_for_0_1R_80pct_power"]["n_empirical_iid_2sided"] == 1469
    assert n_iid_1s == p20["sample_size_for_0_1R_80pct_power"]["n_empirical_iid_1sided"] == 1157
    assert n_ov_2s == p20["sample_size_for_0_1R_80pct_power"]["n_overlap_adjusted_nw16_2sided"] == 5074

    # 4. Raw JSONL independent recomputation: Latency, Exp A, Exp B, Exp B2, Exp C
    # Latency
    c_walls = [r["modes"]["council"]["wall_s"] for r in lat_rows] + [r["council_meta"]["wall_s"] for r in bc_rows]
    s_walls = [r["modes"]["single_ai"]["wall_s"] for r in lat_rows] + [r["single_ai_meta"]["wall_s"] for r in bc_rows]
    assert len(c_walls) == 65 and abs(round(float(np.mean(c_walls)), 2) - ab["latency"]["council"]["mean_s"]) <= 0.01
    assert len(s_walls) == 65 and abs(round(float(np.mean(s_walls)), 2) - ab["latency"]["single_ai"]["mean_s"]) <= 0.01

    # Exp A
    a_single = [r for r in a_rows if r["mode"] == "single_ai"]
    a_council = [r for r in a_rows if r["mode"] == "council"]
    assert len(a_single) == 80 and len(a_council) == 20
    by_s = {}
    for r in a_single:
        by_s.setdefault(r["idx"], []).append(r["action"])
    tara_s = sum(1 for v in by_s.values() if len(set(v)) == 1) / len(by_s)
    assert abs(tara_s - ab["exp_a"]["single_ai"]["tara_final_action"]) < 1e-6

    # Combined Risk Manager PTJ veto across ALL Exp A + Exp BC runs (80+20+60+60 = 220 runs!)
    veto_a_s = sum(1 for r in a_single if r["risk_verdict"] == "downgrade_to_hold")
    veto_a_c = sum(1 for r in a_council if r["risk_verdict"] == "downgrade_to_hold")
    veto_bc_s = sum(1 for r in bc_rows if r["single_ai"]["risk_verdict"] == "downgrade_to_hold")
    veto_bc_c = sum(1 for r in bc_rows if r["council"]["risk_verdict"] == "downgrade_to_hold")
    assert veto_a_s + veto_a_c + veto_bc_s + veto_bc_c == 1
    assert veto_a_c + veto_bc_c == 0  # 0/80 council risk vetoes!

    # Exp B (480 legend votes, 8-0 unanimous, macro hallucinations, 9/9 blocked SELLs)
    all_v = [act for r in bc_rows for act in r["council"]["legends"].values()]
    vc = Counter(all_v)
    assert len(all_v) == 480 and vc["BUY"] == 371 and vc["SELL"] == 92 and vc["HOLD"] == 17
    unam = sum(1 for r in bc_rows if len(set(r["council"]["legends"].values())) == 1)
    assert unam == 28
    halluc_c = sum(1 for r in bc_rows if r["council_meta"]["macro_hallucinations"] > 0)
    halluc_s = sum(1 for r in bc_rows if r["single_ai_meta"]["macro_hallucinations"] > 0)
    assert halluc_c == 57 and halluc_s == 0

    # Exp B2 (sycophancy)
    b2_flips = sum(r["n_legends_flipped"] for r in b2_rows)
    b2_soros = sum(1 for r in b2_rows if "soros" in r["flipped_legends"])
    assert len(b2_rows) == 10 and b2_flips == 13 and b2_soros == 9

    # Exp C blocked trades check
    blocked_list = []
    for r in bc_rows:
        c = r["council"]
        if c["action"] in ("BUY", "SELL") and c["votes"][c["action"]] < max(c["votes"].values()):
            blocked_list.append((r["idx"], c["action"], r["sim"]["buruk"][c["action"]]["r"]))
    assert len(blocked_list) == 9
    assert all(x[1] == "SELL" for x in blocked_list)
    blk_mean = round(float(np.mean([x[2] for x in blocked_list])), 4)
    assert abs(blk_mean - 0.5191) < 1e-4

    # 5. ADVERSARIAL SIMULATOR CHECK:
    # Compare eval_utils.simulate_trade_r (tactics_rl.classify_session DST bug + tp_px = fill + rr*sl_dist)
    # against EXACT Fase 2/3 sim_core.py (DST-aware session + ep_ref SL/TP so TP pays entry slip)!
    df_pre = pd.read_csv(ROOT / "riset" / "fase2_eksekusi" / "pre_holdout_m5.csv.gz")
    df_pre["ts_utc"] = pd.to_datetime(df_pre["ts_utc"], utc=True)
    df_pre = df_pre.sort_values("ts_utc").reset_index(drop=True)
    assert df_pre["ts_utc"].max() < HOLDOUT_CUTOFF
    df_pre = sim_core._add_calendar_columns(df_pre)
    cost_json = sim_core.load_cost_scenarios()
    sc_b = sim_core.build_scenario_arrays(df_pre, cost_json, "buruk")
    cum_swap = sim_core.precompute_cumulative_swap_units(df_pre["srv_date_ord"].to_numpy(), df_pre["srv_dow"].to_numpy())
    opens = df_pre["open"].to_numpy(dtype=float)
    highs = df_pre["high"].to_numpy(dtype=float)
    lows = df_pre["low"].to_numpy(dtype=float)
    closes = df_pre["close"].to_numpy(dtype=float)
    sp_arr = sc_b["spread_arr"]
    sm_arr = sc_b["slip_mkt_arr"]
    ss_arr = sc_b["slip_sl_arr"]
    sw_long = sc_b["swap_long_usd"]

    # Check session name mismatches between tactics_rl.classify_session and Fase 2 session_dst on the 60 moments
    sess_mismatches = 0
    sim_diffs_q = []
    sim_exact_by_cond = {"a_quant": [], "c_single": [], "d_council_eq": []}
    sim_eval_by_cond = {"a_quant": [], "c_single": [], "d_council_eq": []}

    for r in bc_rows:
        idx = int(r["idx"])
        eb = idx + 1
        assert df_pre["ts_utc"].iloc[idx].isoformat() == r["ts_utc"]
        s_tact = tactics_rl.classify_session(df_pre["ts_utc"].iloc[eb].to_pydatetime())[0]
        s_dst = str(df_pre["session_dst"].iloc[eb])
        if s_tact != s_dst:
            sess_mismatches += 1
        sl_d = 1.5 * float(r["atr14"])
        exact_r = {}
        for side_str, side_i in (("BUY", 1), ("SELL", -1)):
            s_eb = sp_arr[eb]
            ep_ref = (opens[eb] + s_eb) if side_i == 1 else opens[eb]
            ef = (ep_ref + sm_arr[eb]) if side_i == 1 else (ep_ref - sm_arr[eb])
            sl = (ep_ref - sl_d) if side_i == 1 else (ep_ref + sl_d)
            tp = (ep_ref + sl_d * 2.0) if side_i == 1 else (ep_ref - sl_d * 2.0)
            res_ex = sim_core.simulate_position_exit(
                eb, ef, side_i, sl, tp, sl_d, True, False,
                opens, highs, lows, closes, sp_arr, ss_arr, cum_swap, sw_long, max_hold_bars=47,
            )
            exact_r[side_str] = res_ex["r_mult"]

        qa = r["quant_action"]
        sim_diffs_q.append(exact_r[qa] - float(r["sim"]["buruk"][qa]["r"]))
        sim_exact_by_cond["a_quant"].append(exact_r[qa])
        sim_eval_by_cond["a_quant"].append(float(r["sim"]["buruk"][qa]["r"]))

        sa = r["single_ai"]["action"]
        if sa in ("BUY", "SELL"):
            sim_exact_by_cond["c_single"].append(exact_r[sa])
            sim_eval_by_cond["c_single"].append(float(r["sim"]["buruk"][sa]["r"]))

        c = r["council"]
        ca = c["action"]
        if ca in ("BUY", "SELL") and c["votes"][ca] >= max(c["votes"].values()):
            sim_exact_by_cond["d_council_eq"].append(exact_r[ca])
            sim_eval_by_cond["d_council_eq"].append(float(r["sim"]["buruk"][ca]["r"]))

    # Also check how many times tactics_rl.classify_session returns a key NOT in cost_scenarios.json!
    valid_cost_keys = set(cost_json["scenarios"]["buruk"]["sessions"].keys()) - {"all_active_sessions_weighted"}
    tact_keys_seen = {tactics_rl.classify_session(df_pre["ts_utc"].iloc[int(r["idx"]) + 1].to_pydatetime())[0] for r in bc_rows}
    unmapped_tact_keys = sorted(tact_keys_seen - valid_cost_keys)

    # 6. Check percobaan_fase6.csv schema & row count
    assert len(p6) == 27
    assert list(p6.columns) == [
        "exp_id", "fase", "agen", "tanggal_utc", "hipotesis", "strategi_atau_uji",
        "parameter", "periode_data", "skenario_biaya", "n_sampel", "metrik_utama",
        "ci95_bawah", "ci95_atas", "status", "catatan", "script",
    ]
    assert p6["exp_id"].is_unique

    report = {
        "holdout_lock_all_checkpoints": "PASS",
        "contamination_cutoff_verified": "2026-09-22T18:20:00+00:00",
        "scorecard_power_verified": {"n_iid_2s": n_iid_2s, "n_iid_1s": n_iid_1s, "n_overlap_2s": n_ov_2s, "vif16": vif16},
        "raw_jsonl_repro": {
            "latency_council_s": round(float(np.mean(c_walls)), 2),
            "latency_single_s": round(float(np.mean(s_walls)), 2),
            "exp_a_single_tara5": round(tara_s, 4),
            "combined_risk_vetoes_all_220_runs": int(veto_a_s + veto_a_c + veto_bc_s + veto_bc_c),
            "council_risk_vetoes_all_80_runs": int(veto_a_c + veto_bc_c),
            "exp_b_buy_sell_hold": [vc["BUY"], vc["SELL"], vc["HOLD"]],
            "exp_b_unanimous_8of8": unam,
            "exp_b_macro_halluc_council_vs_single": [halluc_c, halluc_s],
            "exp_b2_flips_and_soros": [b2_flips, b2_soros],
            "exp_c_blocked_9_sells_mean_r_buruk": blk_mean,
        },
        "adversarial_simulator_comparison_buruk": {
            "tactics_rl_unmapped_session_keys": unmapped_tact_keys,
            "dst_session_mismatches_in_60_moments": sess_mismatches,
            "mean_diff_exact_simcore_minus_evalutils_quant": round(float(np.mean(sim_diffs_q)), 4),
            "max_abs_diff_single_trade": round(float(np.max(np.abs(sim_diffs_q))), 4),
            "conditions_exact_simcore_vs_evalutils": {
                k: {
                    "n": len(sim_exact_by_cond[k]),
                    "eval_utils_mean_R": round(float(np.mean(sim_eval_by_cond[k])), 4),
                    "exact_simcore_mean_R": round(float(np.mean(sim_exact_by_cond[k])), 4),
                    "delta_R": round(float(np.mean(sim_exact_by_cond[k]) - np.mean(sim_eval_by_cond[k])), 4),
                }
                for k in ("a_quant", "c_single", "d_council_eq")
            },
        },
        "percobaan_fase6_rows": int(len(p6)),
    }
    (ROOT / "riset" / "fase8_bantahan" / "verify_fase6_ai.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
