"""Fase 5 — Deliverables 2 & 3:
  - Evaluates ALL 12 pre-registered strategies x 8 parameter grids (M = 96 total trials)
    under live constraints (1 active pos, <=5 entries/day, 15m/30m cooldowns, spread<=80,
    halt -2R/day, open[t+1], SL-first, intraday flat 16:40 NY).
  - Purged Walk-Forward with >= 3-7 day embargo (>> 48 bars) on BOTH:
      (1) HistData 6.41y pre-holdout (6 OOS folds 2021..2026-05 + ex Feb-Jul 2023 + ex-2023,
          under BOTH absolute HFM 2026 costs AND ATR-proportional 13.32% costs!)
      (2) HFM M5 pre-holdout (3 OOS folds 2025-12..2026-06-05)
      (3) Cross-dataset zero-retuning transfer OOS (Train HistData <= 2025-08-20 -> Test full HFM).
  - Exact Deflated Sharpe Ratio (DSR, M=96, non-excess kurtosis) & Exact CSCV PBO
    (all C(16,8) = 12,870 combinations) + Daily & Weekly Block Bootstrap 95% CIs (B=2,000).
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from engine_f5 import (
    OUT_DIR,
    STRATEGY_GRIDS,
    WARMUP_F5,
    build_atr_proportional_scenario,
    build_scenario_arrays,
    compute_causal_features,
    compute_cscv_pbo,
    compute_deflated_sharpe_ratio,
    generate_strategy_signals,
    load_cost_scenarios,
    load_hfm_pre_holdout,
    load_histdata_pre_holdout,
    simulate_strategy_live,
    summarize_trades_f5,
    trades_to_daily_r,
)

SCENARIOS = ("gross", "normal", "buruk", "sangat_buruk")


def date_to_bar_range(utc_dates: np.ndarray, start_d: str, end_d_incl: str) -> tuple[int, int]:
    """Return [start_bar, end_bar_excl) matching UTC date range [start_d, end_d_incl]."""
    m = (utc_dates >= start_d) & (utc_dates <= end_d_incl)
    idx = np.flatnonzero(m)
    if len(idx) == 0:
        return (0, 0)
    return (int(idx[0]), int(idx[-1]) + 1)


def select_best_param_on_train(
    strat_name: str,
    sig_cache: list[tuple[dict, np.ndarray, float, float, int]],
    feat: dict,
    sc_train: dict,
    tr_start: int,
    tr_end: int,
    all_dates_train: np.ndarray,
    exclude_mask: np.ndarray | None = None,
) -> tuple[int, dict, float]:
    """Pick grid index maximizing daily Sharpe on Train window (tie-break: mean_R)."""
    best_i = 0
    best_score = (-1e9, -1e9)
    for idx_g, (params, sig, sl_m, rr, flat_m) in enumerate(sig_cache):
        sim = simulate_strategy_live(
            feat, sig, sl_m, rr, flat_m, sc_train,
            start_bar=max(WARMUP_F5, tr_start), end_bar_excl=tr_end,
            exclude_mask=exclude_mask,
        )
        trades = sim["trades"]
        if len(trades) < 10:
            score = (-1e6 + len(trades), -1e6)
        else:
            dr = trades_to_daily_r(trades, all_dates_train)
            sd = float(np.std(dr, ddof=1))
            sr = float(np.mean(dr) / sd) if sd > 1e-12 else -1e5
            mr = float(np.mean([x["r_mult"] for x in trades]))
            score = (sr, mr)
        if score > best_score:
            best_score = score
            best_i = idx_g
    return best_i, sig_cache[best_i][0], float(best_score[0])


def main() -> None:
    t0 = time.perf_counter()
    cost_json = load_cost_scenarios()

    print("Loading datasets & computing strictly causal features...")
    df_hfm = load_hfm_pre_holdout()
    df_ext = load_histdata_pre_holdout()
    feat_hfm = compute_causal_features(df_hfm)
    feat_ext = compute_causal_features(df_ext)

    # Cost scenarios
    sc_hfm = {
        "gross": None,
        "normal": build_scenario_arrays(df_hfm, cost_json, "normal"),
        "buruk": build_scenario_arrays(df_hfm, cost_json, "buruk"),
        "sangat_buruk": build_scenario_arrays(df_hfm, cost_json, "sangat_buruk"),
    }
    sc_ext_abs = {
        "gross": None,
        "normal": build_scenario_arrays(df_ext, cost_json, "normal"),
        "buruk": build_scenario_arrays(df_ext, cost_json, "buruk"),
        "sangat_buruk": build_scenario_arrays(df_ext, cost_json, "sangat_buruk"),
    }
    sc_ext_prop = {
        "gross": None,
        "normal": build_atr_proportional_scenario(feat_ext, "normal"),
        "buruk": build_atr_proportional_scenario(feat_ext, "buruk"),
        "sangat_buruk": build_atr_proportional_scenario(feat_ext, "sangat_buruk"),
    }

    # Pre-generate all 96 signal arrays on both datasets
    sig_hfm_all: dict[str, list] = {}
    sig_ext_all: dict[str, list] = {}
    for sn, grid in STRATEGY_GRIDS.items():
        sig_hfm_all[sn] = [(p, *generate_strategy_signals(sn, p, feat_hfm)) for p in grid]
        sig_ext_all[sn] = [(p, *generate_strategy_signals(sn, p, feat_ext)) for p in grid]
    print(f"Generated 96 signal arrays on both datasets in {time.perf_counter() - t0:.2f}s")

    # Unique sorted trading dates post-warmup
    dates_hfm_all = np.unique(feat_hfm["utc_date"][WARMUP_F5:])
    dates_ext_all = np.unique(feat_ext["utc_date"][WARMUP_F5:])
    dates_ext_ex23drop = np.unique(feat_ext["utc_date"][(np.arange(len(df_ext)) >= WARMUP_F5) & (~feat_ext["in_2023_dropout"])])

    # =========================================================================
    # PART 1: Full M=96 Grid Matrix -> Exact CSCV PBO & Cross-Sectional Trial Variance for DSR
    # =========================================================================
    mat_hfm_buruk = np.zeros((len(dates_hfm_all), 96), dtype=float)
    mat_ext_abs_buruk = np.zeros((len(dates_ext_all), 96), dtype=float)
    mat_ext_prop_buruk = np.zeros((len(dates_ext_all), 96), dtype=float)
    mat_ext_prop_ex23 = np.zeros((len(dates_ext_ex23drop), 96), dtype=float)

    grid_rows = []
    col_i = 0
    strat_col_slices: dict[str, tuple[int, int]] = {}

    for sn, grid in STRATEGY_GRIDS.items():
        c_start = col_i
        for g_idx, params in enumerate(grid):
            _, s_h, sl_h, rr_h, fm_h = sig_hfm_all[sn][g_idx]
            _, s_e, sl_e, rr_e, fm_e = sig_ext_all[sn][g_idx]

            sim_h_g = simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, fm_h, None)
            sim_h_b = simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, fm_h, sc_hfm["buruk"])
            sim_e_g = simulate_strategy_live(feat_ext, s_e, sl_e, rr_e, fm_e, None)
            sim_e_ab = simulate_strategy_live(feat_ext, s_e, sl_e, rr_e, fm_e, sc_ext_abs["buruk"])
            sim_e_pb = simulate_strategy_live(feat_ext, s_e, sl_e, rr_e, fm_e, sc_ext_prop["buruk"])
            sim_e_ex = simulate_strategy_live(feat_ext, s_e, sl_e, rr_e, fm_e, sc_ext_prop["buruk"], exclude_mask=feat_ext["in_2023_dropout"])

            dr_hb = trades_to_daily_r(sim_h_b["trades"], dates_hfm_all)
            dr_eab = trades_to_daily_r(sim_e_ab["trades"], dates_ext_all)
            dr_epb = trades_to_daily_r(sim_e_pb["trades"], dates_ext_all)
            dr_eex = trades_to_daily_r(sim_e_ex["trades"], dates_ext_ex23drop)

            mat_hfm_buruk[:, col_i] = dr_hb
            mat_ext_abs_buruk[:, col_i] = dr_eab
            mat_ext_prop_buruk[:, col_i] = dr_epb
            mat_ext_prop_ex23[:, col_i] = dr_eex

            st_hg = summarize_trades_f5(sim_h_g["trades"], dates_hfm_all, n_boot=500)
            st_hb = summarize_trades_f5(sim_h_b["trades"], dates_hfm_all, n_boot=500)
            st_eg = summarize_trades_f5(sim_e_g["trades"], dates_ext_all, n_boot=500)
            st_eab = summarize_trades_f5(sim_e_ab["trades"], dates_ext_all, n_boot=500)
            st_epb = summarize_trades_f5(sim_e_pb["trades"], dates_ext_all, n_boot=500)

            grid_rows.append({
                "trial_idx": col_i, "strategy": sn, "grid_idx": g_idx, "params": json.dumps(params),
                "hfm_n": st_hb["n"], "hfm_gross_R": st_hg["mean_R"], "hfm_buruk_R": st_hb["mean_R"],
                "hfm_buruk_sr_daily": st_hb["sharpe_daily"], "hfm_buruk_sr_ann": st_hb["sharpe_ann"],
                "ext_n": st_epb["n"], "ext_gross_R": st_eg["mean_R"],
                "ext_abs_buruk_R": st_eab["mean_R"], "ext_prop_buruk_R": st_epb["mean_R"],
                "ext_prop_buruk_sr_daily": st_epb["sharpe_daily"], "ext_prop_buruk_sr_ann": st_epb["sharpe_ann"],
            })
            col_i += 1
        strat_col_slices[sn] = (c_start, col_i)

    df_grid = pd.DataFrame(grid_rows)
    df_grid.to_csv(OUT_DIR / "all_96_grid_results.csv", index=False)

    # Exact CSCV PBO (Global M=96 across C(16,8) = 12,870 combinations + per-strategy M=8)
    pbo_global = {
        "hfm_buruk_M96": compute_cscv_pbo(mat_hfm_buruk, n_blocks=16),
        "histdata_abs_buruk_M96": compute_cscv_pbo(mat_ext_abs_buruk, n_blocks=16),
        "histdata_prop_buruk_M96": compute_cscv_pbo(mat_ext_prop_buruk, n_blocks=16),
        "histdata_ex_feb_jul_2023_prop_buruk_M96": compute_cscv_pbo(mat_ext_prop_ex23, n_blocks=16),
    }
    pbo_per_strategy = {}
    for sn, (c0, c1) in strat_col_slices.items():
        pbo_per_strategy[sn] = {
            "hfm_buruk_M8": compute_cscv_pbo(mat_hfm_buruk[:, c0:c1], n_blocks=16),
            "histdata_prop_buruk_M8": compute_cscv_pbo(mat_ext_prop_buruk[:, c0:c1], n_blocks=16),
        }

    # Cross-sectional trial daily Sharpe arrays for DSR (M = 96!)
    all_sr_hfm = df_grid["hfm_buruk_sr_daily"].to_numpy(dtype=float)
    all_sr_ext_prop = df_grid["ext_prop_buruk_sr_daily"].to_numpy(dtype=float)

    print(f"Computed M=96 grid & CSCV PBO in {time.perf_counter() - t0:.2f}s")
    print("GLOBAL PBO:", json.dumps(pbo_global, indent=2))

    # =========================================================================
    # PART 2: Purged Walk-Forward with Embargo on HistData 6.41y (6 OOS Folds)
    # =========================================================================
    ext_folds = [
        ("F1_2021", "2020-01-01", "2020-12-24", "2021-01-01", "2021-12-31"),
        ("F2_2022", "2020-01-01", "2021-12-24", "2022-01-01", "2022-12-31"),
        ("F3_2023", "2021-01-01", "2022-12-24", "2023-01-01", "2023-12-31"),
        ("F4_2024", "2022-01-01", "2023-12-24", "2024-01-01", "2024-12-31"),
        ("F5_2025", "2023-01-01", "2024-12-24", "2025-01-01", "2025-12-31"),
        ("F6_2026", "2024-01-01", "2025-12-24", "2026-01-01", "2026-06-01"),
    ]
    # Verify embargo >= 48 bars / >= 1 day on every fold!
    ext_fold_bars = []
    for fname, tr0, tr1, te0, te1 in ext_folds:
        a0, a1 = date_to_bar_range(feat_ext["utc_date"], tr0, tr1)
        b0, b1 = date_to_bar_range(feat_ext["utc_date"], te0, te1)
        embargo_bars = b0 - a1
        assert embargo_bars >= 48, f"Embargo too small on {fname}: {embargo_bars} bars"
        ext_fold_bars.append((fname, a0, a1, b0, b1, embargo_bars))

    oos_dates_ext = np.unique(feat_ext["utc_date"][ext_fold_bars[0][3] : ext_fold_bars[-1][4]])
    oos_dates_ext_ex_drop = np.unique(
        feat_ext["utc_date"][(np.arange(len(df_ext)) >= ext_fold_bars[0][3]) & (~feat_ext["in_2023_dropout"])]
    )
    oos_dates_ext_ex23 = np.unique(
        feat_ext["utc_date"][(np.arange(len(df_ext)) >= ext_fold_bars[0][3]) & (feat_ext["year_utc"] != 2023)]
    )

    wf_ext_results = {}
    for sn in STRATEGY_GRIDS:
        oos_trades_abs = {sc: [] for sc in SCENARIOS}
        oos_trades_prop = {sc: [] for sc in SCENARIOS}
        fold_choices = []
        for fname, a0, a1, b0, b1, emb_b in ext_fold_bars:
            tr_dates = np.unique(feat_ext["utc_date"][max(WARMUP_F5, a0) : a1])
            # Exclude corrupted Feb-Jul 2023 dropout bars during train selection!
            best_i, best_p, tr_sr = select_best_param_on_train(
                sn, sig_ext_all[sn], feat_ext, sc_ext_prop["buruk"],
                a0, a1, tr_dates, exclude_mask=feat_ext["in_2023_dropout"],
            )
            _, s_e, sl_e, rr_e, fm_e = sig_ext_all[sn][best_i]
            fold_choices.append({"fold": fname, "embargo_bars": int(emb_b), "grid_idx": int(best_i), "params": best_p, "train_sr_daily": round(tr_sr, 5)})
            for sc in SCENARIOS:
                sim_a = simulate_strategy_live(feat_ext, s_e, sl_e, rr_e, fm_e, sc_ext_abs[sc], start_bar=b0, end_bar_excl=b1)
                sim_p = simulate_strategy_live(feat_ext, s_e, sl_e, rr_e, fm_e, sc_ext_prop[sc], start_bar=b0, end_bar_excl=b1)
                oos_trades_abs[sc].extend(sim_a["trades"])
                oos_trades_prop[sc].extend(sim_p["trades"])

        # Summarize OOS (Full 2021-2026, ex Feb-Jul 2023, ex all 2023)
        oos_ex_drop_prop_b = [x for x in oos_trades_prop["buruk"] if not ("2023-02-01" <= x["utc_date"] < "2023-08-01")]
        oos_ex_2023_prop_b = [x for x in oos_trades_prop["buruk"] if x["year_utc"] != 2023]
        oos_ex_drop_abs_b = [x for x in oos_trades_abs["buruk"] if not ("2023-02-01" <= x["utc_date"] < "2023-08-01")]

        dr_oos_prop_b = trades_to_daily_r(oos_trades_prop["buruk"], oos_dates_ext)
        dsr_oos_prop = compute_deflated_sharpe_ratio(dr_oos_prop_b, all_sr_ext_prop, n_trials=96)

        wf_ext_results[sn] = {
            "fold_choices": fold_choices,
            "oos_abs": {sc: summarize_trades_f5(oos_trades_abs[sc], oos_dates_ext, n_boot=2000) for sc in SCENARIOS},
            "oos_prop": {sc: summarize_trades_f5(oos_trades_prop[sc], oos_dates_ext, n_boot=2000) for sc in SCENARIOS},
            "oos_ex_feb_jul_2023_prop_buruk": summarize_trades_f5(oos_ex_drop_prop_b, oos_dates_ext_ex_drop, n_boot=2000),
            "oos_ex_all_2023_prop_buruk": summarize_trades_f5(oos_ex_2023_prop_b, oos_dates_ext_ex23, n_boot=2000),
            "oos_ex_feb_jul_2023_abs_buruk": summarize_trades_f5(oos_ex_drop_abs_b, oos_dates_ext_ex_drop, n_boot=2000),
            "dsr_oos_prop_buruk_M96": dsr_oos_prop,
        }

    # =========================================================================
    # PART 3: Purged Walk-Forward on HFM M5 (3 OOS Folds) + Cross-Dataset Transfer OOS
    # =========================================================================
    hfm_folds = [
        ("H1_DecJan", "2025-08-28", "2025-11-26", "2025-12-01", "2026-01-31"),
        ("H2_FebMar", "2025-08-28", "2026-01-27", "2026-02-01", "2026-03-31"),
        ("H3_AprJun", "2025-10-01", "2026-03-27", "2026-04-01", "2026-06-05"),
    ]
    hfm_fold_bars = []
    for fname, tr0, tr1, te0, te1 in hfm_folds:
        a0, a1 = date_to_bar_range(feat_hfm["utc_date"], tr0, tr1)
        b0, b1 = date_to_bar_range(feat_hfm["utc_date"], te0, te1)
        emb = b0 - a1
        assert emb >= 48, f"HFM embargo too small on {fname}: {emb}"
        hfm_fold_bars.append((fname, a0, a1, b0, b1, emb))

    oos_dates_hfm = np.unique(feat_hfm["utc_date"][hfm_fold_bars[0][3] : hfm_fold_bars[-1][4]])
    # Transfer training window strictly BEFORE HFM starts (HistData 2024-01-01..2025-08-20, 7-day embargo before 2025-08-28!)
    tr_xfer_a0, tr_xfer_a1 = date_to_bar_range(feat_ext["utc_date"], "2024-01-01", "2025-08-20")
    tr_xfer_dates = np.unique(feat_ext["utc_date"][tr_xfer_a0:tr_xfer_a1])

    wf_hfm_results = {}
    transfer_hfm_results = {}
    for sn in STRATEGY_GRIDS:
        # 3-fold HFM WF
        oos_h = {sc: [] for sc in SCENARIOS}
        h_choices = []
        for fname, a0, a1, b0, b1, emb_b in hfm_fold_bars:
            tr_d = np.unique(feat_hfm["utc_date"][max(WARMUP_F5, a0) : a1])
            best_i, best_p, tr_sr = select_best_param_on_train(sn, sig_hfm_all[sn], feat_hfm, sc_hfm["buruk"], a0, a1, tr_d)
            _, s_h, sl_h, rr_h, fm_h = sig_hfm_all[sn][best_i]
            h_choices.append({"fold": fname, "embargo_bars": int(emb_b), "grid_idx": int(best_i), "params": best_p, "train_sr_daily": round(tr_sr, 5)})
            for sc in SCENARIOS:
                sim = simulate_strategy_live(feat_hfm, s_h, sl_h, rr_h, fm_h, sc_hfm[sc], start_bar=b0, end_bar_excl=b1)
                oos_h[sc].extend(sim["trades"])
        dr_hfm_oos = trades_to_daily_r(oos_h["buruk"], oos_dates_hfm)
        wf_hfm_results[sn] = {
            "fold_choices": h_choices,
            "oos": {sc: summarize_trades_f5(oos_h[sc], oos_dates_hfm, n_boot=2000) for sc in SCENARIOS},
            "dsr_oos_buruk_M96": compute_deflated_sharpe_ratio(dr_hfm_oos, all_sr_hfm, n_trials=96),
        }

        # Zero-retuning cross-dataset transfer (Train HistData 2024..2025-08-20 -> Test FULL HFM 2025-08-28..2026-06-05)
        x_i, x_p, x_sr = select_best_param_on_train(sn, sig_ext_all[sn], feat_ext, sc_ext_prop["buruk"], tr_xfer_a0, tr_xfer_a1, tr_xfer_dates)
        _, s_hx, sl_hx, rr_hx, fm_hx = sig_hfm_all[sn][x_i]
        xfer_sc = {}
        dr_xfer_b = None
        for sc in SCENARIOS:
            sim_x = simulate_strategy_live(feat_hfm, s_hx, sl_hx, rr_hx, fm_hx, sc_hfm[sc])
            xfer_sc[sc] = summarize_trades_f5(sim_x["trades"], dates_hfm_all, n_boot=2000)
            if sc == "buruk":
                dr_xfer_b = trades_to_daily_r(sim_x["trades"], dates_hfm_all)
        transfer_hfm_results[sn] = {
            "selected_on_histdata_pre_20250820": {"grid_idx": int(x_i), "params": x_p, "train_sr_daily": round(x_sr, 5)},
            "hfm_full_oos": xfer_sc,
            "dsr_transfer_buruk_M96": compute_deflated_sharpe_ratio(dr_xfer_b, all_sr_hfm, n_trials=96),
        }

    # Passive benchmark on exact same live simulator (Always BUY intraday flat 16:40 NY, SL=2.0xATR, TP=2.0R)
    always_buy_sig = np.where((feat_hfm["session_dst"] != "rollover_dead") & (feat_hfm["utc_min"] >= 420) & (feat_hfm["utc_min"] < 990), 1, 0).astype(np.int8)
    ab_hfm = {sc: summarize_trades_f5(simulate_strategy_live(feat_hfm, always_buy_sig, 2.0, 2.0, 1000, sc_hfm[sc])["trades"], dates_hfm_all, n_boot=2000) for sc in SCENARIOS}

    out = {
        "meta": {
            "M_total_trials": 96,
            "n_strategies": 12,
            "hfm_bars": len(df_hfm),
            "histdata_bars": len(df_ext),
            "histdata_folds": [{"fold": f, "embargo_bars": int(e)} for f, _, _, _, _, e in ext_fold_bars],
            "hfm_folds": [{"fold": f, "embargo_bars": int(e)} for f, _, _, _, _, e in hfm_fold_bars],
        },
        "pbo_global_cscv": pbo_global,
        "pbo_per_strategy": pbo_per_strategy,
        "walkforward_histdata_6y": wf_ext_results,
        "walkforward_hfm_3fold": wf_hfm_results,
        "transfer_histdata_to_hfm_oos": transfer_hfm_results,
        "benchmark_intraday_always_buy_hfm": ab_hfm,
    }
    (OUT_DIR / "01_walkforward_pbo_dsr.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nALL DONE in {time.perf_counter() - t0:.2f}s! Summary Table (OOS buruk):")
    print(f"{'Strategy':30s} | {'Ext6y Prop OOS':22s} | {'Ext Abs':9s} | {'Ex23Drop':9s} | {'DSR_Ext':7s} | {'HFM 3F OOS':22s} | {'HFM Xfer OOS':22s} | {'DSR_HFM':7s}")
    for sn in STRATEGY_GRIDS:
        ep = wf_ext_results[sn]["oos_prop"]["buruk"]
        ea = wf_ext_results[sn]["oos_abs"]["buruk"]
        ex = wf_ext_results[sn]["oos_ex_feb_jul_2023_prop_buruk"]
        de = wf_ext_results[sn]["dsr_oos_prop_buruk_M96"]["dsr"]
        hf = wf_hfm_results[sn]["oos"]["buruk"]
        hx = transfer_hfm_results[sn]["hfm_full_oos"]["buruk"]
        dh = transfer_hfm_results[sn]["dsr_transfer_buruk_M96"]["dsr"]
        print(
            f"{sn:30s} | n={ep['n']:4d} {ep['mean_R']:+7.4f}R {str(ep['ci95_daily']):16s} | {ea['mean_R']:+7.4f}R | {ex['mean_R']:+7.4f}R | {de:7.4f} | n={hf['n']:3d} {hf['mean_R']:+7.4f}R | n={hx['n']:3d} {hx['mean_R']:+7.4f}R {str(hx['ci95_daily']):16s} | {dh:7.4f}"
        )


if __name__ == "__main__":
    main()
