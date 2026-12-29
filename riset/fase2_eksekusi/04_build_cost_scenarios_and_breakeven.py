"""Fase 2 Tasks 3 & 5: Build explicit cost_scenarios.json and breakeven R / win-rate matrices.

Every number is derived directly from:
- riset/fase2_eksekusi/hfm_symbol_info.json (read-only MT5 symbol_info("XAUUSD"))
- riset/fase2_eksekusi/spread_and_news_summary.json (strictly pre-holdout M5/M15/H1)
- Official HFM PDFs in HFM_LAWS/ & hfm.com specifications.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

OUT_DIR = Path(__file__).resolve().parent


def breakeven_metrics(cost_usd: float, sl_usd: float, rr: float) -> tuple[float, float, float]:
    """Return (cost_in_R, min_gross_R_per_trade, min_win_rate_pct).

    Net trade payoff:
      Win  = +rr - c_R
      Loss = -1  - c_R
    E[R_net] = p*(rr - c_R) - (1-p)*(1 + c_R) = p*(rr + 1) - 1 - c_R.
    Setting E[R_net] = 0 =>
      E[R_gross]_min = p*(rr+1) - 1 = c_R
      p_min = (1 + c_R) / (1 + rr)
    """
    c_r = cost_usd / sl_usd
    p_min = (1.0 + c_r) / (1.0 + rr)
    # Self-check algebraic identity
    e_net = p_min * (rr - c_r) - (1.0 - p_min) * (1.0 + c_r)
    assert abs(e_net) < 1e-12, f"Breakeven identity failed: {e_net}"
    return c_r, c_r, p_min * 100.0


def main() -> None:
    sym = json.loads((OUT_DIR / "hfm_symbol_info.json").read_text(encoding="utf-8"))
    sp = json.loads((OUT_DIR / "spread_and_news_summary.json").read_text(encoding="utf-8"))

    sinfo = sym["symbol_info"]
    point = float(sinfo["point"])                       # 0.01
    contract_size = float(sinfo["trade_contract_size"]) # 100.0 oz/lot
    tick_val_1lot_idr = float(sinfo["trade_tick_value"])  # IDR per 1.00 lot per 1 pt (0.01)
    # 1 pt on 1.00 lot = 100 * 0.01 = $1.00 USD => tick_val_1lot_idr IS implied USD/IDR rate!
    usd_idr = tick_val_1lot_idr
    idr_per_pt_001lot = tick_val_1lot_idr * 0.01        # IDR per 0.01 lot (1 oz) per 1 pt
    usd_per_pt_001lot = contract_size * point * 0.01    # $0.01 per 0.01 lot per 1 pt

    swap_long_pts = abs(float(sinfo["swap_long"]))      # 65.66 pts/night (cost)
    swap_short_pts = abs(float(sinfo["swap_short"]))    # 0.0 pts/night

    assert abs(usd_per_pt_001lot - 0.01) < 1e-12
    assert abs(swap_long_pts - 65.66) < 1e-6

    sess_dst = sp["sessions_dst_aware"]

    # Weighted active-session aggregate (excluding rollover_dead)
    active_keys = ["asia_session", "london_core", "london_ny_overlap", "ny_afternoon"]
    tot_active_n = sum(sess_dst[k]["n"] for k in active_keys)
    active_atr_med = sum(sess_dst[k]["atr14_median_usd"] * sess_dst[k]["n"] for k in active_keys) / tot_active_n
    active_atr_p25 = sum(sess_dst[k]["atr14_p25_usd"] * sess_dst[k]["n"] for k in active_keys) / tot_active_n

    # Load pre-holdout M5 bars for exact bar-by-bar Jensen's inequality check (E[cost/SL] vs cost/median(SL))
    m5_df = pd.read_csv(OUT_DIR / "pre_holdout_m5.csv.gz", usecols=["session_dst", "atr14"])
    m5_act = m5_df[(m5_df["session_dst"] != "rollover_dead") & (m5_df["atr14"].notna()) & (m5_df["atr14"] > 0)].copy()
    pooled_active_median_atr = float(m5_act["atr14"].median())

    # Build session parameters grounded in measured M5 bar-min spread + documented MqlRates min-spread bias + contiguous gap quantiles
    # Contiguous M5 open-gap quantiles (pre-holdout n=59,193): p50=4 pts, p75=8 pts, p90=18 pts, p95=28 pts, p99=61 pts
    # MqlRates min-spread uplift: M15->M5 mean +0.40 pts, p90 max-min 3 pts; H1->M5 p90 max-min 6 pts; sub-M5 tick min->mean ~2-5 pts normal, 8-12 pts volatile, 24-45 pts stress
    session_order = ["asia_session", "london_core", "london_ny_overlap", "ny_afternoon", "rollover_dead"]

    scenario_defs = {
        "normal": {
            "label": "Normal (Median Spread + Konservatif Sub-Bar Uplift + Slippage Minimal)",
            "description": (
                "Skenario dasar realistis untuk akun HFM Premium (0 komisi): "
                "basis spread median M5 (MqlRates minimum-per-bar) ditambah koreksi sub-bar +2..5 pts "
                "dan slippage market konservatif (2 pts/sisi di sesi aktif = median contiguous bar-gap 4 pts RT)."
            ),
            "spread_stat_key": "median_pts",
            "subbar_uplift_pts": {
                "asia_session": 3.0,
                "london_core": 2.0,
                "london_ny_overlap": 2.0,
                "ny_afternoon": 2.0,
                "rollover_dead": 5.0,
            },
            "slippage_entry_market_pts": {
                "asia_session": 2.0,
                "london_core": 2.0,
                "london_ny_overlap": 2.0,
                "ny_afternoon": 2.0,
                "rollover_dead": 5.0,
            },
            "slippage_exit_sl_pts": {
                "asia_session": 2.0,
                "london_core": 2.0,
                "london_ny_overlap": 2.0,
                "ny_afternoon": 2.0,
                "rollover_dead": 5.0,
            },
            "slippage_entry_limit_pts": 0.0,
            "slippage_entry_stop_base_pts": 4.0,
            "slippage_stop_vol_k": 0.015,  # extra pts = 1.5% of excess bar range above ATR
            "news_pm5m": {
                "spread_effective_pts": 50.0,
                "slippage_rt_pts": 30.0,
                "rationale": "Pelebaran spread singkat + gap p90 rilis CPI/NFP (30-32 pts).",
            },
        },
        "buruk": {
            "label": "Buruk / Adverse Retail (Spread p75-p90 + Volatilitas + Slippage Realistis — Gate Fase 7)",
            "description": (
                "Skenario wajib lulus Fase 7 (BRIEF.md): spread p90 M5 ditambah pelebaran volatilitas "
                "intraday (+8..20 pts, masih di bawah batas bot max_spread=80 pts) dan slippage market "
                "8-10 pts/sisi (setara p75-p90 contiguous bar gap 8-18 pts)."
            ),
            "spread_stat_key": "p90_pts",
            "subbar_uplift_pts": {
                "asia_session": 10.0,
                "london_core": 8.0,
                "london_ny_overlap": 8.0,
                "ny_afternoon": 9.0,
                "rollover_dead": 20.0,
            },
            "slippage_entry_market_pts": {
                "asia_session": 9.0,
                "london_core": 8.0,
                "london_ny_overlap": 8.0,
                "ny_afternoon": 9.0,
                "rollover_dead": 15.0,
            },
            "slippage_exit_sl_pts": {
                "asia_session": 9.0,
                "london_core": 8.0,
                "london_ny_overlap": 8.0,
                "ny_afternoon": 9.0,
                "rollover_dead": 15.0,
            },
            "slippage_entry_limit_pts": 2.0,  # HFM Doc 3 Clause 2.3: triggered limit becomes At Best market order
            "slippage_entry_stop_base_pts": 12.0,
            "slippage_stop_vol_k": 0.035,
            "news_pm5m": {
                "spread_effective_pts": 80.0,
                "slippage_rt_pts": 70.0,
                "rationale": "Spread menyentuh plafon bot 80 pts + slippage gap/wick NFP/FOMC p90-p95.",
            },
        },
        "sangat_buruk": {
            "label": "Sangat Buruk / Stres (Spread p95 + Pelebaran Stres/Fast-Market + Slippage Ekstrem)",
            "description": (
                "Skenario stres likuiditas tipis / fast market / pasca-berita: spread p95 M5 + pelebaran "
                "stres (+24..45 pts -> 60-90 pts efektif) dan slippage 20-35 pts/sisi (setara p95-p99 "
                "contiguous bar gap 28-61 pts)."
            ),
            "spread_stat_key": "p95_pts",
            "subbar_uplift_pts": {
                "asia_session": 28.0,
                "london_core": 24.0,
                "london_ny_overlap": 24.0,
                "ny_afternoon": 26.0,
                "rollover_dead": 45.0,
            },
            "slippage_entry_market_pts": {
                "asia_session": 24.0,
                "london_core": 20.0,
                "london_ny_overlap": 20.0,
                "ny_afternoon": 22.0,
                "rollover_dead": 35.0,
            },
            "slippage_exit_sl_pts": {
                "asia_session": 24.0,
                "london_core": 20.0,
                "london_ny_overlap": 20.0,
                "ny_afternoon": 22.0,
                "rollover_dead": 35.0,
            },
            "slippage_entry_limit_pts": 6.0,
            "slippage_entry_stop_base_pts": 28.0,
            "slippage_stop_vol_k": 0.065,
            "news_pm5m": {
                "spread_effective_pts": 120.0,
                "slippage_rt_pts": 150.0,
                "rationale": "Stres rilis NFP/FOMC (bar-to-bar gap 94-793 pts, range 44-65 USD).",
            },
        },
    }

    def pack_cost_units(pts: float, atr_med_usd: float, atr_p25_usd: float) -> dict:
        usd_oz = round(pts * point, 4)
        return {
            "pts": round(pts, 2),
            "usd_per_oz": usd_oz,
            "usd_per_001_lot": round(pts * usd_per_pt_001lot, 4),
            "idr_per_001_lot": round(pts * idr_per_pt_001lot, 2),
            "pct_of_atr14_m5_median": round((usd_oz / atr_med_usd) * 100.0, 2) if atr_med_usd > 0 else None,
            "pct_of_atr14_m5_p25_lowvol": round((usd_oz / atr_p25_usd) * 100.0, 2) if atr_p25_usd > 0 else None,
        }

    scenarios_out = {}
    for sc_name, sc in scenario_defs.items():
        sess_block = {}
        w_rt_pts = 0.0
        w_sp_eff = 0.0
        w_slip_rt = 0.0
        for s_key in session_order:
            s_data = sess_dst[s_key]
            bar_min_sp = float(s_data[sc["spread_stat_key"]])
            uplift = float(sc["subbar_uplift_pts"][s_key])
            sp_eff = bar_min_sp + uplift
            slip_in = float(sc["slippage_entry_market_pts"][s_key])
            slip_out = float(sc["slippage_exit_sl_pts"][s_key])
            comm = 0.0  # HFM Premium/Pro/Cent = $0 commission
            rt_intraday = sp_eff + slip_in + slip_out + comm
            rt_long_1n = rt_intraday + swap_long_pts
            rt_long_wed3x = rt_intraday + 3.0 * swap_long_pts
            rt_short_1n = rt_intraday + swap_short_pts
            atr_med = float(s_data["atr14_median_usd"])
            atr_p25 = float(s_data["atr14_p25_usd"])

            if s_key in active_keys:
                w = s_data["n"] / tot_active_n
                w_rt_pts += w * rt_intraday
                w_sp_eff += w * sp_eff
                w_slip_rt += w * (slip_in + slip_out)

            sess_block[s_key] = {
                "n_bars_pre_holdout": int(s_data["n"]),
                "atr14_m5_median_usd": round(atr_med, 4),
                "atr14_m5_p25_usd": round(atr_p25, 4),
                "spread_bar_min_pts": round(bar_min_sp, 2),
                "subbar_and_vol_uplift_pts": round(uplift, 2),
                "spread_effective_pts": round(sp_eff, 2),
                "slippage_entry_market_pts": round(slip_in, 2),
                "slippage_exit_sl_pts": round(slip_out, 2),
                "commission_rt_pts": comm,
                "intraday_rt_market": pack_cost_units(rt_intraday, atr_med, atr_p25),
                "overnight_1d_long_market": pack_cost_units(rt_long_1n, atr_med, atr_p25),
                "overnight_wed3x_long_market": pack_cost_units(rt_long_wed3x, atr_med, atr_p25),
                "overnight_1d_short_market": pack_cost_units(rt_short_1n, atr_med, atr_p25),
            }

        # Active sessions weighted average
        sess_block["all_active_sessions_weighted"] = {
            "n_bars_pre_holdout": int(tot_active_n),
            "atr14_m5_median_usd": round(active_atr_med, 4),
            "atr14_m5_p25_usd": round(active_atr_p25, 4),
            "spread_effective_pts": round(w_sp_eff, 2),
            "slippage_rt_market_pts": round(w_slip_rt, 2),
            "commission_rt_pts": 0.0,
            "intraday_rt_market": pack_cost_units(w_rt_pts, active_atr_med, active_atr_p25),
            "overnight_1d_long_market": pack_cost_units(w_rt_pts + swap_long_pts, active_atr_med, active_atr_p25),
            "overnight_wed3x_long_market": pack_cost_units(w_rt_pts + 3.0 * swap_long_pts, active_atr_med, active_atr_p25),
            "overnight_1d_short_market": pack_cost_units(w_rt_pts + swap_short_pts, active_atr_med, active_atr_p25),
        }

        news_tot = sc["news_pm5m"]["spread_effective_pts"] + sc["news_pm5m"]["slippage_rt_pts"]
        # Use London-NY overlap median ATR as pre-event benchmark
        ov_atr_med = float(sess_dst["london_ny_overlap"]["atr14_median_usd"])
        ov_atr_p25 = float(sess_dst["london_ny_overlap"]["atr14_p25_usd"])

        scenarios_out[sc_name] = {
            "label": sc["label"],
            "description": sc["description"],
            "order_type_slippage_model": {
                "limit_entry_extra_slip_pts": sc["slippage_entry_limit_pts"],
                "stop_entry_base_slip_pts": sc["slippage_entry_stop_base_pts"],
                "stop_entry_vol_slope_k": sc["slippage_stop_vol_k"],
            },
            "sessions": sess_block,
            "news_window_pm5m": {
                "spread_effective_pts": sc["news_pm5m"]["spread_effective_pts"],
                "slippage_rt_pts": sc["news_pm5m"]["slippage_rt_pts"],
                "rationale": sc["news_pm5m"]["rationale"],
                "intraday_rt_market": pack_cost_units(news_tot, ov_atr_med, ov_atr_p25),
            },
        }

    # Account-type comparison (Premium vs Pro vs Zero vs Cent) on typical active-session execution
    # Verified from hfm.com specs: Premium from 32 pts ($0 comm), Pro from 16 pts ($0 comm), Zero from 6 pts + $10/lot RT (=10 pts), Cent same as Premium (1 oz/lot)
    account_comp = {
        "Premium_current_bot": {
            "contract_size_oz": 100.0,
            "min_lot": 0.01,
            "commission_rt_usd_per_lot": 0.0,
            "commission_rt_pts": 0.0,
            "published_spread_from_pts": 32.0,
            "observed_m5_median_pts": 34.0,
            "normal_rt_active_pts": round(scenarios_out["normal"]["sessions"]["all_active_sessions_weighted"]["intraday_rt_market"]["pts"], 2),
            "buruk_rt_active_pts": round(scenarios_out["buruk"]["sessions"]["all_active_sessions_weighted"]["intraday_rt_market"]["pts"], 2),
        },
        "Pro": {
            "contract_size_oz": 100.0,
            "min_lot": 0.01,
            "commission_rt_usd_per_lot": 0.0,
            "commission_rt_pts": 0.0,
            "published_spread_from_pts": 16.0,
            "est_normal_spread_eff_pts": 20.0,
            "est_normal_rt_active_pts": 24.0,
            "est_buruk_rt_active_pts": 44.0,
            "note": "Estimasi berbasis rasio published min spread HFM Pro (16 pts) vs Premium (32 pts); perlu verifikasi feed MT5 Pro nyata.",
        },
        "Zero": {
            "contract_size_oz": 100.0,
            "min_lot": 0.01,
            "commission_rt_usd_per_lot": 10.0,
            "commission_rt_pts": 10.0,
            "published_spread_from_pts": 6.0,
            "est_normal_spread_eff_pts": 10.0,
            "est_normal_rt_active_pts": 24.0,
            "est_buruk_rt_active_pts": 42.0,
            "note": "Raw spread HFM Zero (dari 6 pts) + komisi resmi $5/lot/sisi ($10 RT = 10 pts); perlu verifikasi feed MT5 Zero nyata.",
        },
        "Cent": {
            "contract_size_oz": 1.0,
            "min_lot": 0.01,
            "commission_rt_usd_per_lot": 0.0,
            "commission_rt_pts": 0.0,
            "published_spread_from_pts": 32.0,
            "est_normal_rt_active_pts": round(scenarios_out["normal"]["sessions"]["all_active_sessions_weighted"]["intraday_rt_market"]["pts"], 2),
            "note": "Biaya dalam points identik Premium; hanya ukuran kontrak 1 oz/lot (1/100 standar).",
        },
    }

    # Jensen's inequality check across active pre-holdout bars: E[cost / (sl_m * ATR)] vs cost / (sl_m * median_ATR)
    jensen_check: dict[str, dict] = {
        "n_active_bars_with_atr": int(len(m5_act)),
        "pooled_active_median_atr14_usd": round(pooled_active_median_atr, 4),
        "weighted_session_median_atr14_usd": round(active_atr_med, 4),
        "by_scenario": {},
    }
    sess_series = m5_act["session_dst"]
    atr_arr = m5_act["atr14"].to_numpy(dtype=float)
    for sc_name in ["normal", "buruk", "sangat_buruk"]:
        c_map = {k: float(scenarios_out[sc_name]["sessions"][k]["intraday_rt_market"]["usd_per_oz"]) for k in active_keys}
        bar_cost_usd = sess_series.map(c_map).to_numpy(dtype=float)
        sc_j = {}
        for sl_m in (1.0, 1.5, 2.0):
            ratio = bar_cost_usd / (sl_m * atr_arr)
            w_med_hurdle = float(scenarios_out[sc_name]["sessions"]["all_active_sessions_weighted"]["intraday_rt_market"]["usd_per_oz"]) / (sl_m * active_atr_med)
            sc_j[f"sl_{sl_m:.1f}atr"] = {
                "weighted_median_atr_R_min": round(w_med_hurdle, 4),
                "pooled_bar_median_R_min": round(float(pd.Series(ratio).median()), 4),
                "pooled_bar_mean_R_min_jensen": round(float(ratio.mean()), 4),
                "jensen_uplift_vs_weighted_med_pct": round((float(ratio.mean()) / w_med_hurdle - 1.0) * 100.0, 2),
            }
        jensen_check["by_scenario"][sc_name] = sc_j

    cost_json = {
        "schema_version": "1.0",
        "generated_by": "riset/fase2_eksekusi/04_build_cost_scenarios_and_breakeven.py",
        "instrument": "XAUUSD",
        "broker": "HF Markets (SV) Ltd (HFM MT5)",
        "calibration_period_utc": sp["m5_period_utc"],
        "pre_holdout_cutoff_utc": sp["pre_holdout_end_utc"],
        "holdout_lock_sha256": "31ada2aeadd2590c6036f27a38989ae28628a004ff2b3ec42532e2cc022ce036",
        "holdout_touched": False,
        "contract_specs": {
            "point": point,
            "digits": int(sinfo["digits"]),
            "contract_size_oz": contract_size,
            "lot_reference": 0.01,
            "oz_per_001_lot": contract_size * 0.01,
            "usd_per_point_1lot": contract_size * point,
            "usd_per_point_001lot": usd_per_pt_001lot,
            "mt5_trade_tick_value_1lot_idr": tick_val_1lot_idr,
            "implied_usd_idr_rate": round(usd_idr, 2),
            "idr_per_point_001lot": round(idr_per_pt_001lot, 4),
            "trade_stops_level_pts": int(sinfo["trade_stops_level"]),
            "trade_freeze_level_pts": int(sinfo["trade_freeze_level"]),
            "trade_exemode": sym["decoded_enums"]["trade_exemode"][0],
            "swap_mode": sym["decoded_enums"]["swap_mode"][0],
            "swap_long_pts_per_night": -swap_long_pts,
            "swap_short_pts_per_night": -swap_short_pts,
            "swap_triple_day": sym["decoded_enums"]["swap_rollover3days_name"],
            "server_timezone_iana": "Europe/Athens",
            "rollover_server_time": "00:00",
        },
        "swap_schedule": {
            "long_1night": {
                "pts": swap_long_pts,
                "usd_per_oz": round(swap_long_pts * point, 4),
                "usd_per_001_lot": round(swap_long_pts * usd_per_pt_001lot, 4),
                "idr_per_001_lot": round(swap_long_pts * idr_per_pt_001lot, 2),
            },
            "long_wednesday_3x": {
                "pts": round(3.0 * swap_long_pts, 2),
                "usd_per_oz": round(3.0 * swap_long_pts * point, 4),
                "usd_per_001_lot": round(3.0 * swap_long_pts * usd_per_pt_001lot, 4),
                "idr_per_001_lot": round(3.0 * swap_long_pts * idr_per_pt_001lot, 2),
            },
            "short_1night": {
                "pts": swap_short_pts,
                "usd_per_oz": 0.0,
                "usd_per_001_lot": 0.0,
                "idr_per_001_lot": 0.0,
            },
            "rule_for_backtests": (
                "Charge swap_long_pts whenever a LONG position stays open across 00:00 Europe/Athens server time "
                "(21:00 UTC in EEST / 22:00 UTC in EET); multiply by 3x on Wednesday rollover."
            ),
        },
        "caveats": [
            "MT5 historical MqlRates.spread records the MINIMUM spread per 5-minute bar (proven 100.0% across M15/H1). Raw bar spread therefore understates true executable spread, especially during spikes/news.",
            "USD/IDR rate (18,461.32) is derived directly from MT5 live trade_tick_value on 2026-12-29; HFM Account Opening Agreement Clause 12.3 also permits a currency conversion mark-up on non-USD base currency accounts.",
            "MT5 ticks only begin 2026-07-03 (inside the 6-month locked holdout) and were intentionally excluded to prevent any holdout contamination.",
        ],
        "scenarios": scenarios_out,
        "jensen_inequality_check": jensen_check,
        "account_type_comparison": account_comp,
    }

    (OUT_DIR / "cost_scenarios.json").write_text(json.dumps(cost_json, indent=2), encoding="utf-8")

    # Task 5: Breakeven R_min & Win Rate_min table
    rows = []
    sl_mults = [0.85, 1.0, 1.5, 2.0]
    rr_list = [1.0, 1.5, 2.0, 2.5, 3.0]
    target_sessions = [
        ("asia_session", "Asia (Median ATR)", False),
        ("london_core", "London Core (Median ATR)", False),
        ("london_ny_overlap", "London-NY Overlap (Median ATR)", False),
        ("ny_afternoon", "NY Afternoon (Median ATR)", False),
        ("rollover_dead", "Rollover Window (Median ATR)", False),
        ("all_active_sessions_weighted", "All Active Weighted (Median ATR)", False),
        ("all_active_sessions_weighted", "All Active Low-Vol (p25 ATR)", True),
    ]

    for sc_name in ["normal", "buruk", "sangat_buruk"]:
        sc_sess = scenarios_out[sc_name]["sessions"]
        for s_key, s_label, use_p25 in target_sessions:
            s_obj = sc_sess[s_key]
            atr_usd = float(s_obj["atr14_m5_p25_usd"] if use_p25 else s_obj["atr14_m5_median_usd"])
            for hold_type, cost_key in [
                ("intraday", "intraday_rt_market"),
                ("overnight_1d_long", "overnight_1d_long_market"),
                ("overnight_wed3x_long", "overnight_wed3x_long_market"),
            ]:
                # Keep full matrix for intraday; for overnight focus on all_active_sessions_weighted & london_ny_overlap
                if hold_type != "intraday" and (s_key != "all_active_sessions_weighted" or use_p25):
                    continue
                cost_usd = float(s_obj[cost_key]["usd_per_oz"])
                for sl_m in sl_mults:
                    sl_usd = atr_usd * sl_m
                    rec = {
                        "scenario": sc_name,
                        "session_key": s_key,
                        "session_label": s_label,
                        "hold_type": hold_type,
                        "atr14_usd": round(atr_usd, 3),
                        "sl_atr_mult": sl_m,
                        "sl_usd": round(sl_usd, 3),
                        "cost_rt_usd": round(cost_usd, 4),
                        "cost_rt_pts": round(cost_usd * 100, 2),
                    }
                    c_r_ref, r_min_ref, _ = breakeven_metrics(cost_usd, sl_usd, 2.0)
                    rec["cost_in_R"] = round(c_r_ref, 4)
                    rec["R_min_gross_per_trade"] = round(r_min_ref, 4)
                    for rr in rr_list:
                        _, _, wr_min = breakeven_metrics(cost_usd, sl_usd, rr)
                        wr_zero = 100.0 / (1.0 + rr)
                        rec[f"wr_min_RR{rr:.1f}_pct"] = round(wr_min, 2)
                        rec[f"wr_add_RR{rr:.1f}_pp"] = round(wr_min - wr_zero, 2)
                    rows.append(rec)

    be_df = pd.DataFrame(rows)
    be_df.to_csv(OUT_DIR / "breakeven_table.csv", index=False)

    # Print concise summary for inspection
    print("=== COST SCENARIOS SUMMARY (All Active Weighted & Per Session, Intraday RT Market) ===")
    for sc_name in ["normal", "buruk", "sangat_buruk"]:
        print(f"\n--- {sc_name.upper()} ---")
        for k in ["asia_session", "london_core", "london_ny_overlap", "ny_afternoon", "rollover_dead", "all_active_sessions_weighted"]:
            x = scenarios_out[sc_name]["sessions"][k]
            rt = x["intraday_rt_market"]
            print(
                f"  {k:28s}: sp_eff={x['spread_effective_pts']:5.1f} pts | "
                f"RT={rt['pts']:6.1f} pts (${rt['usd_per_001_lot']:.2f} / Rp{rt['idr_per_001_lot']:,.0f} @0.01) | "
                f"{rt['pct_of_atr14_m5_median']:5.2f}% med ATR ({rt['pct_of_atr14_m5_p25_lowvol']:5.2f}% p25 ATR)"
            )
        nw = scenarios_out[sc_name]["news_window_pm5m"]["intraday_rt_market"]
        print(f"  {'news_window_pm5m':28s}: RT={nw['pts']:6.1f} pts (${nw['usd_per_001_lot']:.2f} / Rp{nw['idr_per_001_lot']:,.0f} @0.01) | {nw['pct_of_atr14_m5_median']:5.2f}% ov ATR")

    print("\n=== BREAKEVEN R_MIN & WIN RATE (All Active Weighted, Intraday & Overnight Long) ===")
    sub = be_df[(be_df["session_key"] == "all_active_sessions_weighted") & (be_df["sl_atr_mult"].isin([1.0, 1.5, 2.0]))]
    cols = ["scenario", "session_label", "hold_type", "sl_atr_mult", "sl_usd", "cost_rt_pts", "R_min_gross_per_trade", "wr_min_RR1.0_pct", "wr_min_RR1.5_pct", "wr_min_RR2.0_pct", "wr_min_RR2.5_pct", "wr_min_RR3.0_pct"]
    print(sub[cols].to_string(index=False))


    print("\n=== JENSEN'S INEQUALITY CHECK (BAR-BY-BAR MEAN vs MEDIAN R_MIN) ===")
    print(json.dumps(jensen_check, indent=2))


if __name__ == "__main__":
    main()
