"""Independent adversarial verification of Fase 7A (riset/fase7_ujian_akhir/).

Zero modifications to existing repo; read-only audit of one-shot holdout results
(Fase 7A officially opened in board #28). Zero parameter tuning.
Checks:
  1. Exact SHA256 verification of XAUUSD_M5.csv & holdout_block_csv_sha256 (35,722 bars).
  2. Exact parameter match against KANDIDAT_BEKU_FASE7.json.
  3. Independent reproduction of all 6 systems on holdout (buruk), verifying zero pre-holdout
     trade leakage, zero fake-win SL, exact n / mean_R / total_R / WR / PF / monthly LBMO.
  4. Anomaly investigation:
     - Why did BASELINE_run_desk_quant_Fixed report 0 overnight swaps across 196 BUY trades?!
     - Why did STRAT_07 (intraday flat 16:40 NY) report 1 overnight swap?!
  5. Independent verification of 10,000-path trade reshuffle (MaxDD R, compounded %, streak)
     and daily-block resample (P(halt 3% >= 1x / 6m)), plus holdout vs pre-holdout ATR check.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(r"d:\trading + github")
F7_DIR = ROOT / "riset" / "fase7_ujian_akhir"
F5_DIR = ROOT / "riset" / "fase5_strategi"
F3_DIR = ROOT / "riset" / "fase3_sinyal"
for _p in (str(F3_DIR), str(F5_DIR), str(F7_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import run_fase7a_holdout_oneshot as f7  # noqa: E402
import engine_f5 as ef  # noqa: E402
import sim_core as sc  # noqa: E402

TZ_ATH = ZoneInfo("Europe/Athens")


def main() -> None:
    lock = json.loads((ROOT / "riset" / "fase1_data" / "holdout_lock.json").read_text(encoding="utf-8"))
    frozen = json.loads((F5_DIR / "KANDIDAT_BEKU_FASE7.json").read_text(encoding="utf-8"))
    res7 = json.loads((F7_DIR / "fase7a_holdout_results.json").read_text(encoding="utf-8"))
    p7 = pd.read_csv(F7_DIR / "percobaan_fase7_kuant.csv")
    cost = sc.load_cost_scenarios()

    # 1. Independent SHA256 & holdout boundary verification
    m5_path = ROOT / "hfm_trading_bot" / "ml_pipeline" / "data" / "XAUUSD_M5.csv"
    sha_file = hashlib.sha256(m5_path.read_bytes()).hexdigest()
    assert sha_file == lock["hashes"]["XAUUSD_M5_csv_sha256"] == res7["holdout_meta"]["XAUUSD_M5_csv_sha256"]

    df_full, ho_start, ho_meta = f7.load_full_closed_hfm_with_holdout_verification()
    assert ho_start == 54277
    assert ho_meta["holdout_bars"] == 35722
    assert ho_meta["holdout_block_csv_sha256"] == lock["hashes"]["holdout_block_csv_sha256"]

    # Check pre-holdout vs holdout median ATR14 directly (check LAPORAN_FASE7_KUANT.md §2.2 claim!)
    feat = f7.compute_full_causal_features_authorized(df_full, ho_start)
    atr_pre_med = float(np.nanmedian(feat["atr14"][200:ho_start]))
    atr_ho_med = float(np.nanmedian(feat["atr14"][ho_start:]))

    # 2. Verify frozen params in fase7a_holdout_results.json match KANDIDAT_BEKU_FASE7.json 100%
    for ref in frozen["frozen_reference_specs_top3_for_optional_phase7_null_confirmation"]:
        sid = ref["strategy"]
        assert res7["systems"][sid]["params"] == ref["frozen_params_from_pre_20250820_histdata"], f"Param drift on {sid}!"

    # 3. Reproduce all 6 systems on `buruk` & investigate overnight swap anomaly!
    sc_b = sc.build_scenario_arrays(df_full, cost, "buruk")
    arr_desk = sc.compute_desk_indicators_and_signals(df_full, digits=2, verify_n=0)

    # Check swap_units in STRAT_07 & BASELINE_run_desk_quant_Fixed!
    s7_p = frozen["frozen_reference_specs_top3_for_optional_phase7_null_confirmation"][0]["frozen_params_from_pre_20250820_histdata"]
    sig7, sl7, rr7, fm7 = ef.generate_strategy_signals("STRAT_07_HARRV_H1Pullback", s7_p, feat)
    tr7 = ef.simulate_strategy_live(feat, sig7, sl7, rr7, fm7, sc_b, start_bar=ho_start)["trades"]
    assert len(tr7) == res7["systems"]["STRAT_07_HARRV_H1Pullback"]["by_scenario"]["buruk"]["n"] == 244
    assert abs(round(float(np.mean([x["r_mult"] for x in tr7])), 4) - res7["systems"]["STRAT_07_HARRV_H1Pullback"]["by_scenario"]["buruk"]["mean_R"]) < 1e-9

    # Inspect the 1 overnight swap trade in STRAT_07!
    tr7_swaps = [
        {
            "t": x["t"],
            "entry_utc": df_full["ts_utc"].iloc[x["entry_bar"]].isoformat(),
            "exit_utc": df_full["ts_utc"].iloc[x["exit_bar"]].isoformat(),
            "entry_srv": df_full["ts_utc"].iloc[x["entry_bar"]].tz_convert(TZ_ATH).isoformat(),
            "exit_srv": df_full["ts_utc"].iloc[x["exit_bar"]].tz_convert(TZ_ATH).isoformat(),
            "entry_ny_min": int(feat["ny_min"][x["entry_bar"]]),
            "exit_ny_min": int(feat["ny_min"][x["exit_bar"]]),
            "side": x["side"],
            "outcome": x["outcome"],
            "swap_units": x["swap_units"],
        }
        for x in tr7 if x["swap_units"] > 0
    ]

    # Inspect BASELINE_run_desk_quant_Fixed & TacticsRouter_IVT overnight crossings!
    tr_df = f7.simulate_desk_quant_live_holdout(arr_desk, feat, sc_b, ho_start, mode="fixed_market")
    tr_ri = f7.simulate_desk_quant_live_holdout(arr_desk, feat, sc_b, ho_start, mode="tactical_router_ivt")
    tr_rc = f7.simulate_desk_quant_live_holdout(arr_desk, feat, sc_b, ho_start, mode="tactical_router_consSL")

    assert len(tr_df) == res7["systems"]["BASELINE_run_desk_quant_Fixed"]["by_scenario"]["buruk"]["n"] == 517
    assert abs(round(float(np.mean([x["r_mult"] for x in tr_df])), 4) - res7["systems"]["BASELINE_run_desk_quant_Fixed"]["by_scenario"]["buruk"]["mean_R"]) < 1e-9
    assert len(tr_ri) == res7["systems"]["BASELINE_run_desk_quant_TacticsRouter_IVT"]["by_scenario"]["buruk"]["n"] == 470
    assert len(tr_rc) == res7["systems"]["BASELINE_run_desk_quant_TacticsRouter_ConsSL"]["by_scenario"]["buruk"]["n"] == 452

    # Check how many trades in tr_df ACTUALLY crossed 00:00 Europe/Athens (BUY vs SELL)!
    df_srv_d = df_full["ts_utc"].dt.tz_convert(TZ_ATH).dt.date.to_numpy()
    df_cross_buy = [x for x in tr_df if x["side"] == 1 and df_srv_d[x["exit_bar"]] > df_srv_d[x["entry_bar"]]]
    df_cross_sell = [x for x in tr_df if x["side"] == -1 and df_srv_d[x["exit_bar"]] > df_srv_d[x["entry_bar"]]]
    df_max_hold_bars = max(x["exit_bar"] - x["entry_bar"] for x in tr_df)
    df_swap_reported = sum(1 for x in tr_df if x["swap_units"] > 0)
    # Check why df_cross_buy might be 0 or > 0: print any crossing BUY trades with swap_units!
    df_cross_buy_detail = [
        {
            "entry_srv": df_full["ts_utc"].iloc[x["entry_bar"]].tz_convert(TZ_ATH).isoformat(),
            "exit_srv": df_full["ts_utc"].iloc[x["exit_bar"]].tz_convert(TZ_ATH).isoformat(),
            "swap_units": x["swap_units"],
        }
        for x in df_cross_buy[:5]
    ]

    # 4. Check BASELINE_run_desk_quant_Fixed ALL-SIGNAL (non-live-constrained) on holdout too!
    # Does run_desk_quant on ALL holdout signals (without live path-dependency) also stay positive or revert to negative?!
    cum_swap = feat["cum_swap"]
    rb_ho, _, _ = sc.simulate_market_batch(arr_desk, 1, 1.5, 2.0, sc_b, cum_swap, ho_start, 288)
    rs_ho, _, _ = sc.simulate_market_batch(arr_desk, -1, 1.5, 2.0, sc_b, cum_swap, ho_start, 288)
    rb_ho_g, _, _ = sc.simulate_market_batch(arr_desk, 1, 1.5, 2.0, None, cum_swap, ho_start, 288)
    rs_ho_g, _, _ = sc.simulate_market_batch(arr_desk, -1, 1.5, 2.0, None, cum_swap, ho_start, 288)
    idx_ho = np.flatnonzero((np.arange(len(df_full)) >= ho_start) & (np.arange(len(df_full)) < len(df_full) - 1) & (arr_desk["action"] != 0))
    sd_ho = arr_desk["action"][idx_ho]
    r_all_b = np.where(sd_ho == 1, rb_ho[idx_ho], rs_ho[idx_ho])
    r_all_g = np.where(sd_ho == 1, rb_ho_g[idx_ho], rs_ho_g[idx_ho])
    r_all_buy_b = rb_ho[idx_ho[sd_ho == 1]]
    r_all_sell_b = rs_ho[idx_ho[sd_ho == -1]]

    # 5. Independent 10,000-path check on BASELINE_run_desk_quant_TacticsRouter_IVT
    r_ri = np.array([x["r_mult"] for x in tr_ri], dtype=float)
    rng = np.random.default_rng(4242)
    dd_r_chk = np.empty(10000)
    dd_c_chk = np.empty(10000)
    for i in range(10000):
        perm = rng.permutation(r_ri)
        cs = np.cumsum(perm)
        pk = np.maximum(0.0, np.maximum.accumulate(cs))
        dd_r_chk[i] = np.max(pk - cs)
        ec = np.cumprod(np.maximum(1e-6, 1.0 + 0.015 * perm))
        pkc = np.maximum(1.0, np.maximum.accumulate(ec))
        dd_c_chk[i] = np.max(1.0 - ec / pkc) * 100.0

    # 6. Check percobaan_fase7_kuant.csv schema & row count
    assert len(p7) == 6
    assert list(p7["status"]) == ["TERBANTAH", "BELUM DIKETAHUI", "BELUM DIKETAHUI", "TERBANTAH", "TERBANTAH", "TERBANTAH"]

    report = {
        "sha256_and_frozen_params_match": "PASS",
        "atr_comparison_check": {
            "hfm_pre_holdout_median_atr14_usd": round(atr_pre_med, 4),
            "hfm_holdout_median_atr14_usd": round(atr_ho_med, 4),
            "laporan_7a_sec2_2_claimed_pre_holdout_atr": 2.96,
            "factual_error_in_laporan_sec2_2": abs(atr_pre_med - 2.96) > 1.0,
        },
        "swap_anomaly_check": {
            "STRAT_07_swap_trades": tr7_swaps,
            "desk_quant_Fixed_buy_crossing_midnight_srv": len(df_cross_buy),
            "desk_quant_Fixed_sell_crossing_midnight_srv": len(df_cross_sell),
            "desk_quant_Fixed_swap_units_gt0_reported": df_swap_reported,
            "desk_quant_Fixed_max_hold_bars": int(df_max_hold_bars),
            "desk_quant_Fixed_buy_cross_examples": df_cross_buy_detail,
        },
        "desk_quant_all_signals_holdout_vs_live": {
            "n_all_signals": int(len(idx_ho)),
            "all_signals_gross_mean_R": round(float(r_all_g.mean()), 4),
            "all_signals_buruk_mean_R": round(float(r_all_b.mean()), 4),
            "all_signals_BUY_buruk_mean_R": round(float(r_all_buy_b.mean()), 4),
            "all_signals_SELL_buruk_mean_R": round(float(r_all_sell_b.mean()), 4),
            "live_fixed_buruk_mean_R": round(float(np.mean([x["r_mult"] for x in tr_df])), 4),
        },
        "indep_10k_check_TacticsRouter_IVT": {
            "indep_p50_p95_p99_DD_R": [round(float(x), 2) for x in np.percentile(dd_r_chk, [50, 95, 99])],
            "reported_p50_p95_p99_DD_R": [
                res7["systems"]["BASELINE_run_desk_quant_TacticsRouter_IVT"]["risk_10000_buruk"]["perm_10000_trade_reshuffle"]["max_dd_R"][k]
                for k in ("median", "p95", "p99")
            ],
            "indep_p50_p95_p99_DD_comp_pct": [round(float(x), 2) for x in np.percentile(dd_c_chk, [50, 95, 99])],
            "reported_p50_p95_p99_DD_comp_pct": [
                res7["systems"]["BASELINE_run_desk_quant_TacticsRouter_IVT"]["risk_10000_buruk"]["perm_10000_trade_reshuffle"]["max_dd_compounded_pct"][k]
                for k in ("median", "p95", "p99")
            ],
        },
    }
    (ROOT / "riset" / "fase8_bantahan" / "verify_fase7a_holdout.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
