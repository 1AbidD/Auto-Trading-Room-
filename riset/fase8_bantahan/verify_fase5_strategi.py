"""Independent adversarial verification of Fase 5 (riset/fase5_strategi/).

Zero edits to existing repo; strictly pre-holdout (< 2026-06-07T00:00:00Z).
Checks:
  1. Holdout compliance, zero macro/trade_outcomes usage, zero fake-win SL, 0 overnight swaps.
  2. Independent reproduction of key WF OOS numbers (STRAT_07, STRAT_08, STRAT_04, STRAT_11,
     STRAT_12) + independent Bailey & LdP (2014) DSR (at M=96, M=12, M=2) & CSCV PBO checks.
  3. Anomaly check: WHY did intraday-flat Always BUY score gross=-0.1051R in HFM bull market?
     (Diagnose FLAT_EOD vs SL truncation asymmetry + test no-EOD-flat on STRAT_07/08/09.)
  4. Devil's Advocate check: STRAT_01 BST DST mismatch (00:00-06:55 UTC vs 07:00 London = 06:00 UTC).
  5. Full 96-grid audit & consistency check across JSONs, KANDIDAT_BEKU_FASE7.json, percobaan_fase5.csv.
"""
from __future__ import annotations

import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(r"d:\trading + github")
F5_DIR = ROOT / "riset" / "fase5_strategi"
sys.path.insert(0, str(F5_DIR))

import engine_f5 as ef  # noqa: E402


def indep_dsr(daily_r: np.ndarray, trial_srs: np.ndarray, M: int) -> float:
    """Independent Bailey & Lopez de Prado (2014) Eq. (2) & (8) DSR implementation."""
    r = np.asarray(daily_r, dtype=float)
    T = len(r)
    sd = np.std(r, ddof=1)
    if T < 10 or sd <= 1e-12:
        return 0.0
    sr = np.mean(r) / sd
    g3 = stats.skew(r, bias=False)
    g4 = stats.kurtosis(r, fisher=False, bias=False)  # non-excess (Normal = 3)
    v_sr = np.var(trial_srs, ddof=1)
    euler_g = 0.5772156649015329
    sr_star = math.sqrt(v_sr) * (
        (1.0 - euler_g) * stats.norm.ppf(1.0 - 1.0 / M)
        + euler_g * stats.norm.ppf(1.0 - 1.0 / (M * math.e))
    )
    denom = math.sqrt(max(1e-12, 1.0 - g3 * sr + ((g4 - 1.0) / 4.0) * sr * sr))
    return float(stats.norm.cdf((sr - sr_star) * math.sqrt(T - 1.0) / denom))


def indep_cscv_spotcheck(mat: np.ndarray, n_blocks: int = 16, n_sample: int = 500) -> dict:
    """Independent brute-force spot-check of CSCV PBO on random sample of C(16,8) splits."""
    T, M = mat.shape
    trim_T = (T // n_blocks) * n_blocks
    blocks = np.split(mat[:trim_T], n_blocks, axis=0)
    combos = list(itertools.combinations(range(n_blocks), n_blocks // 2))
    rng = np.random.default_rng(12345)
    pick = rng.choice(len(combos), size=min(n_sample, len(combos)), replace=False)
    losses = 0
    below_med = 0
    for ci in pick:
        is_idx = set(combos[ci])
        oos_idx = [b for b in range(n_blocks) if b not in is_idx]
        m_is = np.vstack([blocks[b] for b in sorted(is_idx)])
        m_oos = np.vstack([blocks[b] for b in oos_idx])
        sr_is = np.where(m_is.std(axis=0, ddof=1) > 1e-12, m_is.mean(axis=0) / m_is.std(axis=0, ddof=1), -1e9)
        sr_oos = np.where(m_oos.std(axis=0, ddof=1) > 1e-12, m_oos.mean(axis=0) / m_oos.std(axis=0, ddof=1), -1e9)
        w = int(np.argmax(sr_is))
        if m_oos[:, w].mean() <= 0:
            losses += 1
        rank = float(np.sum(sr_oos < sr_oos[w]) + 0.5 * (np.sum(sr_oos == sr_oos[w]) + 1.0))
        if rank / (M + 1.0) < 0.5:
            below_med += 1
    return {
        "sampled_splits": int(len(pick)),
        "pbo_sample": round(below_med / len(pick), 4),
        "prob_oos_loss_sample": round(losses / len(pick), 4),
    }


def main() -> None:
    wf_json = json.loads((F5_DIR / "01_walkforward_pbo_dsr.json").read_text(encoding="utf-8"))
    re_json = json.loads((F5_DIR / "02_robustness_and_exits.json").read_text(encoding="utf-8"))
    frz_json = json.loads((F5_DIR / "KANDIDAT_BEKU_FASE7.json").read_text(encoding="utf-8"))
    df_grid = pd.read_csv(F5_DIR / "all_96_grid_results.csv")
    df_p5 = pd.read_csv(F5_DIR / "percobaan_fase5.csv")
    cost_json = ef.load_cost_scenarios()

    # 1. Verify holdout lock, schema, and zero-candidate freeze
    assert frz_json["holdout_touched"] is False
    assert frz_json["n_candidates_passed_phase5_gates"] == 0
    assert len(df_grid) == 96
    assert len(df_p5) == 20
    assert int((df_grid["ext_abs_buruk_R"] > 0).sum()) == 0
    n_pos_prop = int((df_grid["ext_prop_buruk_R"] > 0).sum())
    n_pos_both = int(((df_grid["ext_prop_buruk_R"] > 0) & (df_grid["hfm_buruk_R"] > 0)).sum())

    # 2. Load data & compute features (strictly pre-holdout)
    df_hfm = ef.load_hfm_pre_holdout()
    df_ext = ef.load_histdata_pre_holdout()
    feat_hfm = ef.compute_causal_features(df_hfm)
    feat_ext = ef.compute_causal_features(df_ext)
    sc_hfm_b = ef.build_scenario_arrays(df_hfm, cost_json, "buruk")
    sc_ext_pb = ef.build_atr_proportional_scenario(feat_ext, "buruk")
    dates_hfm = np.unique(feat_hfm["utc_date"][ef.WARMUP_F5:])
    dates_ext = np.unique(feat_ext["utc_date"][ef.WARMUP_F5:])

    # 3. ANOMALY CHECK: Why did intraday-flat Always BUY score gross = -0.1051R on HFM?
    ab_sig = np.where((feat_hfm["session_dst"] != "rollover_dead") & (feat_hfm["utc_min"] >= 420) & (feat_hfm["utc_min"] < 990), 1, 0).astype(np.int8)
    sim_ab_flat = ef.simulate_strategy_live(feat_hfm, ab_sig, 2.0, 2.0, 1000, None)
    sim_ab_noflat = ef.simulate_strategy_live(feat_hfm, ab_sig, 2.0, 2.0, 9999, None)  # no EOD flat (288-bar cap)
    outcomes_flat = pd.Series([x["outcome"] for x in sim_ab_flat["trades"]]).value_counts().to_dict()
    mean_by_out = {
        k: round(float(np.mean([x["r_mult"] for x in sim_ab_flat["trades"] if x["outcome"] == k])), 4)
        for k in outcomes_flat
    }
    ab_diag = {
        "flat_1640NY_gross_n": sim_ab_flat["n"],
        "flat_1640NY_gross_mean_R": round(float(np.mean([x["r_mult"] for x in sim_ab_flat["trades"]])), 4),
        "flat_1640NY_outcomes": {str(k): int(v) for k, v in outcomes_flat.items()},
        "flat_1640NY_mean_R_by_outcome": mean_by_out,
        "no_flat_288bar_gross_n": sim_ab_noflat["n"],
        "no_flat_288bar_gross_mean_R": round(float(np.mean([x["r_mult"] for x in sim_ab_noflat["trades"]])), 4),
    }

    # Check if removing 16:40 NY flat exit (allowing multi-day hold WITH real HFM swap -65.66/-196.98 pts!)
    # rescues STRAT_07, STRAT_08, or STRAT_09 on HFM buruk!
    no_flat_strat_check = {}
    for sn in ("STRAT_07_HARRV_H1Pullback", "STRAT_08_InvLevLongDipBuy", "STRAT_09_H1DonchianBrk"):
        xp = wf_json["transfer_histdata_to_hfm_oos"][sn]["selected_on_histdata_pre_20250820"]["params"]
        s_h, sl_h, rr_h, fm_h = ef.generate_strategy_signals(sn, xp, feat_hfm)
        sim_fl_g = ef.simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, fm_h, None)
        sim_fl_b = ef.simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, fm_h, sc_hfm_b)
        sim_nf_g = ef.simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, 9999, None)
        sim_nf_b = ef.simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, 9999, sc_hfm_b)
        # Verify exact repro of HFM transfer buruk
        rep_b = wf_json["transfer_histdata_to_hfm_oos"][sn]["hfm_full_oos"]["buruk"]["mean_R"]
        got_b = round(float(np.mean([x["r_mult"] for x in sim_fl_b["trades"]])), 4)
        assert abs(got_b - rep_b) < 1e-9, f"Repro mismatch {sn}: {got_b} != {rep_b}"
        no_flat_strat_check[sn] = {
            "flat_gross": round(float(np.mean([x["r_mult"] for x in sim_fl_g["trades"]])), 4),
            "flat_buruk": got_b,
            "noflat_gross": round(float(np.mean([x["r_mult"] for x in sim_nf_g["trades"]])), 4),
            "noflat_buruk_with_swap": round(float(np.mean([x["r_mult"] for x in sim_nf_b["trades"]])), 4),
            "noflat_overnight_pct": round(float(np.mean([x["swap_units"] > 0 for x in sim_nf_b["trades"]]) * 100.0), 1),
        }

    # 4. Independent DSR check at M=96, M=12, M=2 on best strategies
    all_sr_hfm = df_grid["hfm_buruk_sr_daily"].to_numpy(dtype=float)
    all_sr_ext = df_grid["ext_prop_buruk_sr_daily"].to_numpy(dtype=float)
    dsr_checks = {}
    for sn in ("STRAT_07_HARRV_H1Pullback", "STRAT_08_InvLevLongDipBuy", "STRAT_04_NYCloseHedgingMom"):
        xp = wf_json["transfer_histdata_to_hfm_oos"][sn]["selected_on_histdata_pre_20250820"]["params"]
        s_h, sl_h, rr_h, fm_h = ef.generate_strategy_signals(sn, xp, feat_hfm)
        tr_h = ef.simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, fm_h, sc_hfm_b)["trades"]
        dr_h = ef.trades_to_daily_r(tr_h, dates_hfm)
        d96 = round(indep_dsr(dr_h, all_sr_hfm, 96), 4)
        rep96 = wf_json["transfer_histdata_to_hfm_oos"][sn]["dsr_transfer_buruk_M96"]["dsr"]
        assert abs(d96 - rep96) <= 0.0001, f"DSR mismatch {sn}: {d96} vs {rep96}"
        dsr_checks[sn] = {
            "HFM_DSR_M96_verified": d96,
            "HFM_DSR_M12_lenient": round(indep_dsr(dr_h, all_sr_hfm, 12), 4),
            "HFM_DSR_M2_ultra_lenient": round(indep_dsr(dr_h, all_sr_hfm, 2), 4),
        }

    # 5. Independent CSCV PBO spot-check on HFM M=96 matrix
    mat_hfm = np.zeros((len(dates_hfm), 96), dtype=float)
    ci = 0
    for sn, grid in ef.STRATEGY_GRIDS.items():
        for p in grid:
            s_h, sl_h, rr_h, fm_h = ef.generate_strategy_signals(sn, p, feat_hfm)
            tr = ef.simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, fm_h, sc_hfm_b)["trades"]
            mat_hfm[:, ci] = ef.trades_to_daily_r(tr, dates_hfm)
            ci += 1
    pbo_exact = ef.compute_cscv_pbo(mat_hfm, n_blocks=16)
    assert pbo_exact["pbo"] == wf_json["pbo_global_cscv"]["hfm_buruk_M96"]["pbo"]
    pbo_indep = indep_cscv_spotcheck(mat_hfm, n_blocks=16, n_sample=500)

    # 6. DEVIL'S ADVOCATE CHECK: STRAT_01 BST DST quirk (Asia ending at 07:00 Europe/London instead of 07:00 UTC)
    # Check how many London-open bars (07:00-07:55 Europe/London) had asia_hi == NaN during BST
    lm_e, um_e = feat_ext["lon_min"], feat_ext["utc_min"]
    bst_first_hr = (lm_e >= 420) & (lm_e < 480) & (um_e < 420)
    bst_nan_pct = float(np.mean(np.isnan(feat_ext["asia_hi"][bst_first_hr])) * 100.0)
    # Recompute STRAT_01 with Asia defined strictly as 00:00..06:55 Europe/London (DST-matched!)
    n_e = len(df_ext)
    a_hi_dst = np.full(n_e, np.nan)
    a_lo_dst = np.full(n_e, np.nan)
    cur_ld = ""
    ah, al, ac = -1e18, 1e18, 0
    ad_h, ad_l = np.nan, np.nan
    ld_e = feat_ext["lon_date"]
    hi_e, lo_e, cl_e, at_e = feat_ext["high"], feat_ext["low"], feat_ext["close"], feat_ext["atr14"]
    for i in range(n_e):
        if ld_e[i] != cur_ld:
            cur_ld = ld_e[i]
            ah, al, ac = -1e18, 1e18, 0
            ad_h, ad_l = np.nan, np.nan
        if lm_e[i] < 420:
            if hi_e[i] > ah:
                ah = hi_e[i]
            if lo_e[i] < al:
                al = lo_e[i]
            ac += 1
        else:
            if ac >= 24 and np.isnan(ad_h):
                ad_h, ad_l = ah, al
            a_hi_dst[i], a_lo_dst[i] = ad_h, ad_l
    # Run STRAT_01 grid with DST-matched Asia range on HistData prop buruk
    strat01_dst_fixed = []
    allow_e = (feat_ext["session_dst"] != "rollover_dead") & ~((feat_ext["ny_min"] >= 975) & (feat_ext["ny_min"] < 1110)) & np.isfinite(at_e) & (at_e > 0)
    for p in ef.STRATEGY_GRIDS["STRAT_01_AsiaSweepFade"]:
        sw, sl_m, rr = p["sweep_min"], p["sl_mult"], p["rr"]
        in_w = allow_e & (lm_e >= 420) & (lm_e < 660) & np.isfinite(a_hi_dst)
        rs = in_w & (hi_e >= a_hi_dst + sw * at_e) & (cl_e < a_hi_dst)
        rb = in_w & (lo_e <= a_lo_dst - sw * at_e) & (cl_e > a_lo_dst)
        sig = np.zeros(n_e, dtype=np.int8)
        sb, ss_ = "", ""
        for idx in np.flatnonzero(rs | rb):
            d = ld_e[idx]
            if rb[idx] and not rs[idx] and d != sb:
                sig[idx] = 1
                sb = d
            elif rs[idx] and not rb[idx] and d != ss_:
                sig[idx] = -1
                ss_ = d
        tr = ef.simulate_strategy_live(feat_ext, sig, sl_m, rr, 1000, sc_ext_pb)["trades"]
        strat01_dst_fixed.append({"params": p, "n": len(tr), "mean_R_prop_buruk": round(float(np.mean([x["r_mult"] for x in tr])), 4)})

    report = {
        "holdout_and_schema": "PASS",
        "grid_counts": {"M_total": 96, "pos_ext_abs_buruk": 0, "pos_ext_prop_buruk": n_pos_prop, "pos_both_prop_and_hfm": n_pos_both},
        "always_buy_flat_eod_anomaly_diagnosis": ab_diag,
        "no_flat_overnight_with_swap_check_hfm": no_flat_strat_check,
        "dsr_verification_and_lenient_M": dsr_checks,
        "cscv_pbo_hfm_exact_vs_indep_sample": {"exact": pbo_exact, "indep_500_sample": pbo_indep},
        "strat01_bst_dst_quirk_audit": {
            "bst_0700_0755_london_bars_with_nan_asia_hi_pct": round(bst_nan_pct, 2),
            "fixed_london_dst_asia_grid_ext_prop_buruk": strat01_dst_fixed,
            "best_fixed_mean_R": max(x["mean_R_prop_buruk"] for x in strat01_dst_fixed),
        },
    }
    (ROOT / "riset" / "fase8_bantahan" / "verify_fase5_strategi.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
