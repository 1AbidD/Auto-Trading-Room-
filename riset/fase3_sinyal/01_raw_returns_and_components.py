"""Fase 3 — Tasks 1, 2, 3:
  - Signal distribution, BUY/SELL asymmetry, and veto dead-code audit of ORIGINAL
    desk.agents.run_desk_quant + desk.market.snapshot on HFM M5 (54,277 closed bars)
    and HistData 6.41y (445,166 bars + sensitivity ex-Feb-Jul 2023 & ex-2023).
  - Task 2: Component decomposition (SMA20, SMA50, SMA200, MACD_hist, RSI14,
    BUY>=4/5 vs SELL>=3/5 | RSI>76 asymmetry, veto) individually & combined.
  - Task 3: Raw forward price returns (NO SL/TP) at h = 1, 3, 6, 12, 24, 48 candles
    in gross and net of normal / buruk / sangat_buruk costs with Newey-West HAC
    t-stats, p-values, and daily block-bootstrap 95% CIs.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from sim_core import (
    MAX_HOLD_BARS,
    OUT_DIR,
    WARMUP_BARS,
    build_scenario_arrays,
    compute_desk_indicators_and_signals,
    daily_block_bootstrap_ci,
    load_cost_scenarios,
    load_hfm_pre_holdout,
    load_histdata_pre_holdout,
    newey_west_tstat,
    precompute_cumulative_swap_units,
    simulate_market_batch,
)

HORIZONS = (1, 3, 6, 12, 24, 48)


def eval_raw_forward_returns(
    arr: dict,
    sig_code: np.ndarray,  # +1 BUY, -1 SELL, 0 ignore
    mask_valid: np.ndarray,
    sc_map: dict[str, dict | None],
    cum_swap: np.ndarray,
    horizons: tuple[int, ...] = HORIZONS,
) -> dict:
    """Measure raw directional forward returns from open[t+1] to close[t+h] (NO SL/TP)."""
    opens = arr["open"]
    closes = arr["close"]
    dates = arr["utc_date"]
    n = len(opens)
    out: dict[str, dict] = {}

    for h in horizons:
        # Need t+h < n and t >= WARMUP_BARS
        eligible = mask_valid.copy()
        eligible[:WARMUP_BARS] = False
        eligible[n - h :] = False
        idx = np.flatnonzero(eligible & (sig_code != 0))
        if len(idx) == 0:
            out[str(h)] = {"n": 0}
            continue
        sides = sig_code[idx].astype(float)  # +1 or -1
        eb = idx + 1
        xb = idx + h
        entry_open = opens[eb]
        exit_close = closes[xb]
        gross_usd = sides * (exit_close - entry_open)
        gross_bps = (gross_usd / entry_open) * 1e4
        d_sub = dates[idx]

        h_res: dict[str, dict] = {}
        for sc_name, sc_cfg in sc_map.items():
            if sc_cfg is None:
                net_usd = gross_usd
            else:
                sp = sc_cfg["spread_arr"]
                sm = sc_cfg["slip_mkt_arr"]
                sw_long = sc_cfg["swap_long_usd"]
                sw_units = (cum_swap[xb] - cum_swap[eb]).astype(float)
                # BUY: enter at open[eb]+sp[eb]+sm[eb], exit at close[xb]-sm[xb] - swap
                # SELL: enter at open[eb]-sm[eb], exit at close[xb]+sp[xb]+sm[xb]
                buy_cost = sp[eb] + sm[eb] + sm[xb] + sw_units * sw_long
                sell_cost = sp[xb] + sm[eb] + sm[xb]
                cost_usd = np.where(sides > 0, buy_cost, sell_cost)
                net_usd = gross_usd - cost_usd

            net_bps = (net_usd / entry_open) * 1e4
            mu_u, t_hac_u, p_hac_u = newey_west_tstat(net_usd, max_lag=max(h, 12))
            mu_b, t_hac_b, p_hac_b = newey_west_tstat(net_bps, max_lag=max(h, 12))
            sd_u = float(np.std(net_usd, ddof=1)) if len(net_usd) > 1 else float("nan")
            naive_t = (mu_u / (sd_u / np.sqrt(len(net_usd)))) if sd_u > 0 else 0.0
            ci_u = daily_block_bootstrap_ci(net_usd, d_sub, n_boot=1000, seed=100 + h)
            ci_b = daily_block_bootstrap_ci(net_bps, d_sub, n_boot=1000, seed=200 + h)
            hit_pct = float(np.mean(net_usd > 0) * 100.0)
            h_res[sc_name] = {
                "n": int(len(idx)),
                "hit_rate_pct": round(hit_pct, 2),
                "mean_usd": round(mu_u, 4),
                "median_usd": round(float(np.median(net_usd)), 4),
                "mean_pips": round(mu_u * 10.0, 2),   # 1 pip = $0.10 = 10 HFM points
                "mean_pts": round(mu_u * 100.0, 2),
                "mean_bps": round(mu_b, 3),
                "median_bps": round(float(np.median(net_bps)), 3),
                "hac_tstat_usd": round(t_hac_u, 3),
                "hac_pval_usd": round(p_hac_u, 6),
                "hac_tstat_bps": round(t_hac_b, 3),
                "hac_pval_bps": round(p_hac_b, 6),
                "naive_tstat_usd": round(float(naive_t), 3),
                "ci95_usd": [round(ci_u[0], 4), round(ci_u[1], 4)],
                "ci95_bps": [round(ci_b[0], 3), round(ci_b[1], 3)],
            }
        out[str(h)] = h_res
    return out


def summarize_sltp_subset(
    sig_code: np.ndarray,
    mask_valid: np.ndarray,
    r_buy_map: dict[str, np.ndarray],
    r_sell_map: dict[str, np.ndarray],
    out_buy_map: dict[str, np.ndarray],
    out_sell_map: dict[str, np.ndarray],
    dates: np.ndarray,
) -> dict:
    """Fast exact SL/TP (1.5x ATR / 2.0R) summary using precomputed batch outcomes."""
    n = len(sig_code)
    elig = mask_valid.copy()
    elig[:WARMUP_BARS] = False
    elig[n - 1 :] = False
    idx = np.flatnonzero(elig & (sig_code != 0))
    if len(idx) == 0:
        return {"n": 0}
    sides = sig_code[idx]
    d_sub = dates[idx]
    n_buy = int(np.sum(sides == 1))
    n_sell = int(np.sum(sides == -1))

    res = {"n": int(len(idx)), "n_buy": n_buy, "n_sell": n_sell, "buy_pct": round(n_buy / len(idx) * 100.0, 2)}
    for sc_name in r_buy_map:
        r_vals = np.where(sides == 1, r_buy_map[sc_name][idx], r_sell_map[sc_name][idx])
        o_vals = np.where(sides == 1, out_buy_map[sc_name][idx], out_sell_map[sc_name][idx])
        wr = float(np.mean(o_vals == 1) * 100.0)
        mean_r = float(np.mean(r_vals))
        med_r = float(np.median(r_vals))
        _, t_hac, p_hac = newey_west_tstat(r_vals, max_lag=24)
        ci = daily_block_bootstrap_ci(r_vals, d_sub, n_boot=1000, seed=42)
        pos_sum = float(np.sum(r_vals[r_vals > 0]))
        neg_sum = float(-np.sum(r_vals[r_vals < 0]))
        pf = (pos_sum / neg_sum) if neg_sum > 0 else float("inf")
        res[sc_name] = {
            "wr_pct": round(wr, 2),
            "mean_R": round(mean_r, 4),
            "median_R": round(med_r, 4),
            "pf": round(pf, 4),
            "hac_tstat": round(t_hac, 3),
            "hac_pval": round(p_hac, 6),
            "ci95_R": [round(ci[0], 4), round(ci[1], 4)],
        }
    return res


def run_dataset_analysis(
    label: str,
    df: pd.DataFrame,
    cost_json: dict,
    digits: int = 2,
    verify_n: int = 500,
    also_ex_2023_dropout: bool = False,
) -> dict:
    t0 = time.perf_counter()
    arr = compute_desk_indicators_and_signals(df, digits=digits, verify_n=verify_n)
    cum_swap = precompute_cumulative_swap_units(arr["srv_date_ord"], arr["srv_dow"])
    sc_map: dict[str, dict | None] = {
        "gross": None,
        "normal": build_scenario_arrays(df, cost_json, "normal"),
        "buruk": build_scenario_arrays(df, cost_json, "buruk"),
        "sangat_buruk": build_scenario_arrays(df, cost_json, "sangat_buruk"),
    }

    n = len(df)
    valid_all = np.ones(n, dtype=bool)
    valid_all[:WARMUP_BARS] = False
    valid_all[n - 1 :] = False
    n_elig = int(valid_all.sum())

    # Signal diagnostics & veto dead-code audit
    act = arr["action"]
    trd = arr["trader_action"]
    veto = arr["vetoed"]
    bp = arr["bull_pts"]
    brp = arr["bear_pts"]
    r14 = np.round(arr["rsi14"], 2)
    ap = np.round(arr["atr_pct"], 3)

    act_v = act[valid_all]
    trd_v = trd[valid_all]
    veto_v = veto[valid_all]
    bp_v = bp[valid_all]
    brp_v = brp[valid_all]
    r14_v = r14[valid_all]
    ap_v = ap[valid_all]

    sell_mask = trd_v == -1
    sell_bear3_only = int(np.sum(sell_mask & (brp_v >= 3) & (r14_v <= 76)))
    sell_rsi76_only = int(np.sum(sell_mask & (brp_v < 3) & (r14_v > 76)))
    sell_both = int(np.sum(sell_mask & (brp_v >= 3) & (r14_v > 76)))
    sell_rsi76_in_uptrend = int(np.sum(sell_mask & (bp_v >= 4) & (r14_v > 76)))
    # Note: in agents.py:453, `if bull_pts >= 4 and rsi14 < 72: BUY elif bear_pts >= 3 or rsi14 > 76: SELL`
    # So whenever bull_pts >= 4 AND rsi14 > 76, BUY is false (because rsi14 >= 72) and elif triggers SELL!

    diagnostics = {
        "dataset": label,
        "total_bars": int(n),
        "eligible_bars_post_warmup": n_elig,
        "start_utc": df["ts_utc"].iloc[0].isoformat(),
        "end_utc": df["ts_utc"].iloc[-1].isoformat(),
        "parity_check": arr["parity_check"],
        "action_counts": {
            "BUY": int(np.sum(act_v == 1)),
            "SELL": int(np.sum(act_v == -1)),
            "HOLD": int(np.sum(act_v == 0)),
            "BUY_pct": round(float(np.mean(act_v == 1) * 100.0), 2),
            "SELL_pct": round(float(np.mean(act_v == -1) * 100.0), 2),
            "HOLD_pct": round(float(np.mean(act_v == 0) * 100.0), 2),
            "active_signal_pct": round(float(np.mean(act_v != 0) * 100.0), 2),
            "sell_to_buy_ratio": round(float(np.sum(act_v == -1) / max(1, np.sum(act_v == 1))), 3),
        },
        "sell_trigger_breakdown": {
            "total_SELL": int(np.sum(sell_mask)),
            "bear_pts_ge3_only": sell_bear3_only,
            "rsi_gt76_only": sell_rsi76_only,
            "both_bear3_and_rsi76": sell_both,
            "rsi_gt76_when_bull_pts_ge4_uptrend_trap": sell_rsi76_in_uptrend,
            "rsi_gt76_share_of_all_SELL_pct": round((sell_rsi76_only + sell_both) / max(1, int(np.sum(sell_mask))) * 100.0, 2),
        },
        "veto_audit": {
            "vetoed_BUY_count": int(np.sum(veto_v)),
            "bars_atr_pct_gt_3_5": int(np.sum(ap_v > 3.5)),
            "bars_rsi14_gt_73": int(np.sum(r14_v > 73.0)),
            "bars_trader_BUY_and_rsi14_gt_73": int(np.sum((trd_v == 1) & (r14_v > 73.0))),
            "bars_trader_BUY_and_atr_pct_gt_3_5": int(np.sum((trd_v == 1) & (ap_v > 3.5))),
            "max_atr_pct_observed": round(float(np.nanmax(ap_v)), 4),
            "p99_atr_pct_observed": round(float(np.nanpercentile(ap_v, 99)), 4),
            "median_atr_pct_observed": round(float(np.nanmedian(ap_v)), 4),
            "median_atr14_usd": round(float(np.nanmedian(arr["atr14"][valid_all])), 4),
        },
    }

    # Precompute Market SL/TP (1.5x ATR / 2.0R) for every bar across all 4 scenarios
    r_buy_map, r_sell_map, out_buy_map, out_sell_map = {}, {}, {}, {}
    for sc_name, sc_cfg in sc_map.items():
        rb, ob, _ = simulate_market_batch(arr, 1, 1.5, 2.0, sc_cfg, cum_swap, WARMUP_BARS, MAX_HOLD_BARS)
        rs, os_, _ = simulate_market_batch(arr, -1, 1.5, 2.0, sc_cfg, cum_swap, WARMUP_BARS, MAX_HOLD_BARS)
        r_buy_map[sc_name] = rb
        r_sell_map[sc_name] = rs
        out_buy_map[sc_name] = ob
        out_sell_map[sc_name] = os_

    # Task 3: Raw forward returns (NO SL/TP)
    raw_sets = {
        "quant_ALL": act,
        "quant_BUY": np.where(act == 1, 1, 0).astype(np.int8),
        "quant_SELL": np.where(act == -1, -1, 0).astype(np.int8),
        "inverted_ALL": (-act).astype(np.int8),
        "always_BUY": np.ones(n, dtype=np.int8),
        "always_SELL": -np.ones(n, dtype=np.int8),
    }
    raw_forward = {
        name: eval_raw_forward_returns(arr, code, valid_all, sc_map, cum_swap)
        for name, code in raw_sets.items()
    }

    # Task 2: Component decomposition & rule ablations
    c_r = np.round(arr["close"], digits)
    s20_r = np.round(arr["sma20"], digits)
    s50_r = np.round(arr["sma50"], digits)
    s200_r = np.round(arr["sma200"], digits)
    mh_r = np.round(arr["macd_hist"], 4)

    comp_signals: dict[str, np.ndarray] = {
        "C1_Close_vs_SMA20": np.where(c_r > s20_r, 1, np.where(c_r < s20_r, -1, 0)).astype(np.int8),
        "C2_SMA20_vs_SMA50": np.where(s20_r > s50_r, 1, np.where(s20_r < s50_r, -1, 0)).astype(np.int8),
        "C3_Close_vs_SMA200": np.where(c_r > s200_r, 1, np.where(c_r < s200_r, -1, 0)).astype(np.int8),
        "C4_MACD_Hist": np.where(mh_r > 0, 1, np.where(mh_r < 0, -1, 0)).astype(np.int8),
        "C5_RSI14_QuantRule": np.where(
            (r14 >= 45) & (r14 <= 68), 1, np.where((r14 > 75) | (r14 < 40), -1, 0)
        ).astype(np.int8),
        "C5a_RSI_45_68_BUY_only": np.where((r14 >= 45) & (r14 <= 68), 1, 0).astype(np.int8),
        "C5b_RSI_LT40_SELL_only": np.where(r14 < 40, -1, 0).astype(np.int8),
        "C5c_RSI_GT75_SELL_only": np.where(r14 > 75, -1, 0).astype(np.int8),
        "C5d_RSI_GT76_Override_SELL": np.where(r14 > 76, -1, 0).astype(np.int8),
        "C5e_RSI_GT76_UptrendTrap_SELL": np.where((r14 > 76) & (bp >= 4), -1, 0).astype(np.int8),
        "Combo_Original_run_desk_quant": act,
        "Combo_No_RSI76_Override": np.where(
            (bp >= 4) & (r14 < 72), 1, np.where(brp >= 3, -1, 0)
        ).astype(np.int8),
        "Combo_Symmetric_4of5": np.where(
            (bp >= 4) & (r14 < 72), 1, np.where((brp >= 4) & (r14 > 28), -1, 0)
        ).astype(np.int8),
        "Combo_Inverted_run_desk_quant": (-act).astype(np.int8),
    }

    components_out: dict[str, dict] = {}
    for cname, csig in comp_signals.items():
        sltp_s = summarize_sltp_subset(csig, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, arr["utc_date"])
        raw_s = eval_raw_forward_returns(arr, csig, valid_all, {"gross": None, "buruk": sc_map["buruk"]}, cum_swap, horizons=(1, 6, 12, 24, 48))
        components_out[cname] = {"sltp_1p5atr_2r": sltp_s, "raw_forward": raw_s}

    # Score bucket monotonicity (bull_pts = 0..5 evaluated as BUY; bear_pts = 0..5 evaluated as SELL)
    score_buckets = {"bull_pts_as_BUY": {}, "bear_pts_as_SELL": {}}
    for k in range(6):
        b_sig = np.where(bp == k, 1, 0).astype(np.int8)
        s_sig = np.where(brp == k, -1, 0).astype(np.int8)
        score_buckets["bull_pts_as_BUY"][str(k)] = {
            "sltp": summarize_sltp_subset(b_sig, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, arr["utc_date"]),
            "raw_h12_gross_buruk": eval_raw_forward_returns(arr, b_sig, valid_all, {"gross": None, "buruk": sc_map["buruk"]}, cum_swap, horizons=(12, 48)),
        }
        score_buckets["bear_pts_as_SELL"][str(k)] = {
            "sltp": summarize_sltp_subset(s_sig, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, arr["utc_date"]),
            "raw_h12_gross_buruk": eval_raw_forward_returns(arr, s_sig, valid_all, {"gross": None, "buruk": sc_map["buruk"]}, cum_swap, horizons=(12, 48)),
        }

    result = {
        "diagnostics": diagnostics,
        "raw_forward_returns": raw_forward,
        "component_decomposition": components_out,
        "score_buckets": score_buckets,
    }

    if also_ex_2023_dropout:
        valid_ex_drop = valid_all & (~arr["in_2023_dropout"])
        valid_ex_2023 = valid_all & (arr["year_utc"] != 2023)
        result["sensitivity_ex_feb_jul_2023"] = {
            "n_eligible_bars": int(valid_ex_drop.sum()),
            "quant_ALL_raw": eval_raw_forward_returns(arr, act, valid_ex_drop, sc_map, cum_swap),
            "quant_ALL_sltp": summarize_sltp_subset(act, valid_ex_drop, r_buy_map, r_sell_map, out_buy_map, out_sell_map, arr["utc_date"]),
            "inverted_ALL_sltp": summarize_sltp_subset((-act).astype(np.int8), valid_ex_drop, r_buy_map, r_sell_map, out_buy_map, out_sell_map, arr["utc_date"]),
        }
        result["sensitivity_ex_all_2023"] = {
            "n_eligible_bars": int(valid_ex_2023.sum()),
            "quant_ALL_raw": eval_raw_forward_returns(arr, act, valid_ex_2023, sc_map, cum_swap),
            "quant_ALL_sltp": summarize_sltp_subset(act, valid_ex_2023, r_buy_map, r_sell_map, out_buy_map, out_sell_map, arr["utc_date"]),
        }

    print(f"[{label}] completed in {time.perf_counter() - t0:.2f}s | active={diagnostics['action_counts']['active_signal_pct']}% | vetoed={diagnostics['veto_audit']['vetoed_BUY_count']}")
    return result


def main() -> None:
    cost_json = load_cost_scenarios()
    df_hfm = load_hfm_pre_holdout()
    df_ext = load_histdata_pre_holdout()

    out = {
        "hfm_pre_holdout": run_dataset_analysis("HFM_M5_pre_holdout", df_hfm, cost_json, digits=2, verify_n=500, also_ex_2023_dropout=False),
        "histdata_6y_pre_holdout": run_dataset_analysis("HistData_6y_pre_holdout", df_ext, cost_json, digits=2, verify_n=500, also_ex_2023_dropout=True),
    }

    (OUT_DIR / "01_raw_and_components.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    # Export flat CSVs for easy audit & tables
    raw_rows = []
    for ds_key, ds_obj in out.items():
        for sig_name, h_map in ds_obj["raw_forward_returns"].items():
            for h_str, sc_obj in h_map.items():
                if not isinstance(sc_obj, dict) or "gross" not in sc_obj:
                    continue
                for sc_name, m in sc_obj.items():
                    raw_rows.append({
                        "dataset": ds_key, "signal": sig_name, "horizon_bars": int(h_str),
                        "scenario": sc_name, **m,
                        "ci95_usd_lo": m["ci95_usd"][0], "ci95_usd_hi": m["ci95_usd"][1],
                        "ci95_bps_lo": m["ci95_bps"][0], "ci95_bps_hi": m["ci95_bps"][1],
                    })
    pd.DataFrame(raw_rows).drop(columns=["ci95_usd", "ci95_bps"]).to_csv(OUT_DIR / "raw_forward_returns.csv", index=False)

    comp_rows = []
    for ds_key, ds_obj in out.items():
        for cname, cobj in ds_obj["component_decomposition"].items():
            sl = cobj["sltp_1p5atr_2r"]
            if sl.get("n", 0) == 0:
                continue
            r12_g = cobj["raw_forward"]["12"]["gross"]
            r12_b = cobj["raw_forward"]["12"]["buruk"]
            r48_g = cobj["raw_forward"]["48"]["gross"]
            comp_rows.append({
                "dataset": ds_key, "component": cname,
                "n": sl["n"], "buy_pct": sl["buy_pct"],
                "raw12_hit_pct": r12_g["hit_rate_pct"], "raw12_gross_bps": r12_g["mean_bps"],
                "raw12_buruk_bps": r12_b["mean_bps"], "raw48_gross_bps": r48_g["mean_bps"],
                "sltp_gross_WR": sl["gross"]["wr_pct"], "sltp_gross_R": sl["gross"]["mean_R"],
                "sltp_normal_R": sl["normal"]["mean_R"],
                "sltp_buruk_R": sl["buruk"]["mean_R"],
                "sltp_buruk_ci_lo": sl["buruk"]["ci95_R"][0], "sltp_buruk_ci_hi": sl["buruk"]["ci95_R"][1],
                "sltp_sgt_buruk_R": sl["sangat_buruk"]["mean_R"],
            })
    pd.DataFrame(comp_rows).to_csv(OUT_DIR / "component_decomposition.csv", index=False)
    print("Saved 01_raw_and_components.json, raw_forward_returns.csv, component_decomposition.csv")


if __name__ == "__main__":
    main()
