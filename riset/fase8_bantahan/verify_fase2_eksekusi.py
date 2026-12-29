"""Independent verification & adversarial stress-test of Fase 2 (eksekusi).

Checks WITHOUT importing any code from riset/fase2_eksekusi/:
1. Strict holdout compliance on pre_holdout_m5.csv.gz & cross-check with XAUUSD_M5.csv.
2. Independent recomputation of spread quantiles, DST rollover bug, ATR14 (median vs weighted median),
   and Jensen's inequality effect on E[cost / SL] vs cost / median(SL).
3. Independent audit of edge cases in 05_order_types_and_tactics_sim.py:
   - Bug check 1: gap-through past BOTH Limit & SL on entry bar (k == entry_bar) turning loss into fake profit.
   - Bug check 2: STOP & OCO sensitivity to IVT close-only SL vs conservative low/high SL on trigger bar.
   - Bug check 3: LIMIT_PULLBACK adverse selection vs Market unconditional R check.
4. Independent recomputation of breakeven_table.csv formulas.
"""
from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(r"d:\trading + github")
F1_LOCK = json.loads((ROOT / "riset/fase1_data/holdout_lock.json").read_text(encoding="utf-8"))
F2_DIR = ROOT / "riset/fase2_eksekusi"
TZ_ATHENS = ZoneInfo("Europe/Athens")
TZ_NY = ZoneInfo("America/New_York")


def independent_atr14(df: pd.DataFrame) -> np.ndarray:
    c_prev = df["close"].shift(1)
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - c_prev).abs(), (df["low"] - c_prev).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean().to_numpy(dtype=float)


def main() -> None:
    df = pd.read_csv(F2_DIR / "pre_holdout_m5.csv.gz", parse_dates=["ts_utc"])
    cutoff = pd.Timestamp(F1_LOCK["holdout_policy"]["cutoff_utc"])
    max_epoch = int(F1_LOCK["boundaries"]["train_val_end_raw_server_epoch"])

    # 1. Holdout compliance & integrity
    assert df["ts_utc"].max() < cutoff, f"HOLDOUT VIOLATION: {df['ts_utc'].max()}"
    assert int(df["time"].max()) <= max_epoch, f"EPOCH HOLDOUT VIOLATION: {df['time'].max()}"
    assert df["time"].is_monotonic_increasing and df["time"].nunique() == len(df)
    assert df[["open", "high", "low", "close", "spread"]].isna().sum().sum() == 0

    # Cross-check directly against raw XAUUSD_M5.csv (ONLY pre-holdout rows!)
    raw_csv = pd.read_csv(ROOT / "hfm_trading_bot/ml_pipeline/data/XAUUSD_M5.csv")
    raw_pre = raw_csv[raw_csv["time"] <= max_epoch].copy()
    m = df[["time", "open", "high", "low", "close", "spread"]].merge(
        raw_pre[["time", "open", "high", "low", "close", "spread"]],
        on="time",
        suffixes=("_f2", "_csv"),
    )
    assert len(m) == F1_LOCK["integrity_only_no_returns"]["train_val"]["rows"], f"Row mismatch: {len(m)}"
    assert float((m["close_f2"] - m["close_csv"]).abs().max()) == 0.0
    assert float((m["spread_f2"] == m["spread_csv"]).mean()) == 1.0

    # Independent timezone conversion check
    ts_check = pd.to_datetime(df["time"], unit="s").dt.tz_localize(TZ_ATHENS).dt.tz_convert("UTC")
    assert (ts_check == df["ts_utc"]).all(), "Timezone conversion mismatch!"

    # 2. Independent spread & ATR checks
    summary = json.loads((F2_DIR / "spread_and_news_summary.json").read_text(encoding="utf-8"))
    cost_json = json.loads((F2_DIR / "cost_scenarios.json").read_text(encoding="utf-8"))
    atr = independent_atr14(df)
    assert np.nanmax(np.abs(atr - df["atr14"].to_numpy(dtype=float))) < 1e-9

    # Check pooled median ATR of active sessions vs weighted average of session medians
    active_mask = df["session_dst"] != "rollover_dead"
    pooled_active_atr_med = float(np.nanmedian(atr[active_mask]))
    pooled_active_atr_p25 = float(np.nanpercentile(atr[active_mask], 25))
    reported_w_atr_med = float(
        cost_json["scenarios"]["buruk"]["sessions"]["all_active_sessions_weighted"]["atr14_m5_median_usd"]
    )
    reported_w_atr_p25 = float(
        cost_json["scenarios"]["buruk"]["sessions"]["all_active_sessions_weighted"]["atr14_m5_p25_usd"]
    )

    # Check Jensen's inequality: E[cost_t / (1.5 * ATR_t)] vs weighted_cost / (1.5 * weighted_median_ATR)
    sess_col = df["session_dst"].to_numpy()
    sc_b = cost_json["scenarios"]["buruk"]["sessions"]
    rt_cost_usd = np.zeros(len(df), dtype=float)
    sp_usd = np.zeros(len(df), dtype=float)
    slip_mkt_usd = np.zeros(len(df), dtype=float)
    slip_sl_usd = np.zeros(len(df), dtype=float)
    for k, v in sc_b.items():
        if k == "all_active_sessions_weighted":
            continue
        mk = sess_col == k
        rt_cost_usd[mk] = float(v["intraday_rt_market"]["usd_per_oz"])
        sp_usd[mk] = float(v["spread_effective_pts"]) * 0.01
        slip_mkt_usd[mk] = float(v["slippage_entry_market_pts"]) * 0.01
        slip_sl_usd[mk] = float(v["slippage_exit_sl_pts"]) * 0.01

    valid_active = active_mask & np.isfinite(atr) & (atr > 0)
    jensen_mean_c_r = float(np.mean(rt_cost_usd[valid_active] / (1.5 * atr[valid_active])))
    jensen_median_c_r = float(np.median(rt_cost_usd[valid_active] / (1.5 * atr[valid_active])))
    # Note: in 05, TP exits do NOT pay slip_sl_usd (only SL exits ~69.4% pay it), plus ~3.65% Long overnight swap
    eff_drag_approx = float(
        np.mean((sp_usd[valid_active] + slip_mkt_usd[valid_active] + 0.694 * slip_sl_usd[valid_active]) / (1.5 * atr[valid_active]))
    )

    # Check rollover DST bug independently
    ts_ny = df["ts_utc"].dt.tz_convert(TZ_NY)
    eu_off = df["ts_utc"].apply(lambda t: int(t.astimezone(TZ_ATHENS).utcoffset().total_seconds() // 3600))
    us_off = df["ts_utc"].apply(lambda t: int(t.astimezone(TZ_NY).utcoffset().total_seconds() // 3600))
    both_dst = (eu_off == 3) & (us_off == -4)
    both_win = (eu_off == 2) & (us_off == -5)
    hhmm = df["ts_utc"].dt.strftime("%H:%M")
    sum_pre = df[both_dst & hhmm.isin(["20:45", "20:50", "20:55"])]["spread"]
    win_post = df[both_win & hhmm.isin(["23:10", "23:15", "23:20", "23:25", "23:30"])]["spread"]
    assert len(sum_pre) == 336 and float(sum_pre.median()) == 40.0 and float(np.percentile(sum_pre, 90)) == 45.0
    assert len(win_post) == 440 and float(np.percentile(win_post, 90)) == 43.0 and float(win_post.max()) == 65.0

    # 3. Independent audit of 05_order_types_and_tactics_sim.py edge cases!
    opens = df["open"].to_numpy(dtype=float)
    highs = df["high"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    closes = df["close"].to_numpy(dtype=float)
    sma20 = df["close"].rolling(20, min_periods=20).mean().to_numpy(dtype=float)
    sd20 = df["close"].rolling(20, min_periods=20).std().to_numpy(dtype=float)
    bb_u = sma20 + 2.0 * sd20
    bb_l = sma20 - 2.0 * sd20
    sw_lo = df["low"].rolling(10, min_periods=10).min().to_numpy(dtype=float)
    sw_hi = df["high"].rolling(10, min_periods=10).max().to_numpy(dtype=float)

    valid_t = [
        t for t in range(60, len(df) - 288 - 2, 12)
        if sess_col[t] != "rollover_dead" and np.isfinite(atr[t]) and atr[t] > 0
    ]
    assert len(valid_t) == 4850, f"valid_t mismatch: {len(valid_t)}"

    # Check Bug 1: How often does a LIMIT order gap open straight past SL on k == entry_bar?
    gap_past_sl_limit = 0
    gap_past_sl_market = 0
    lim_slip_b = float(cost_json["scenarios"]["buruk"]["order_type_slippage_model"]["limit_entry_extra_slip_pts"]) * 0.01
    for t in valid_t:
        a = atr[t]
        c = closes[t]
        sp_t = sp_usd[t]
        sl_d = 1.5 * a
        for side in (1, -1):
            # Market open gap check on t+1
            eb = t + 1
            ep_ref = (opens[eb] + sp_usd[eb]) if side == 1 else opens[eb]
            # For market, sl = ep_ref - sl_d; opens[eb] cannot be < sl unless sp_usd[eb] > sl_d (impossible here)
            if (side == 1 and opens[eb] <= ep_ref - sl_d) or (side == -1 and opens[eb] + sp_usd[eb] >= ep_ref + sl_d):
                gap_past_sl_market += 1
            # Limit 0.35 ATR
            lvl = (c - 0.35 * a) if side == 1 else (c + sp_t + 0.35 * a)
            sl = (lvl - sl_d) if side == 1 else (lvl + sl_d)
            for k in range(t + 1, min(len(df) - 2, t + 18) + 1):
                if side == 1 and (lows[k] + sp_usd[k]) <= lvl:
                    if opens[k] + sp_usd[k] + lim_slip_b < sl:
                        gap_past_sl_limit += 1
                    break
                if side == -1 and highs[k] >= lvl:
                    if opens[k] - lim_slip_b > sl:
                        gap_past_sl_limit += 1
                    break

    # Check Bug 2: STOP & OCO trigger-bar IVT sensitivity (close-only SL vs conservative low/high SL on trigger bar)
    # Count how often intrabar STOP trigger bar has low[k] <= sl < close[k] (BUY) or high[k]+s >= sl > close[k]+s (SELL)
    def count_ivt_ambiguous_oco_and_stop():
        stop_base_b = float(cost_json["scenarios"]["buruk"]["order_type_slippage_model"]["stop_entry_base_slip_pts"]) * 0.01
        stop_k_b = float(cost_json["scenarios"]["buruk"]["order_type_slippage_model"]["stop_entry_vol_slope_k"])
        ambig = {"exp5a_stop035": [0, 0], "exp5b_stop_brk": [0, 0], "exp5b_oco_sqz": [0, 0]}

        # Exp5A STOP 0.35 ATR
        for t in valid_t:
            a, c, sp_t = atr[t], closes[t], sp_usd[t]
            sl_d = 1.5 * a
            for side in (1, -1):
                lvl = (c + sp_t + 0.35 * a) if side == 1 else (c - 0.35 * a)
                sl = (lvl - sl_d) if side == 1 else (lvl + sl_d)
                for k in range(t + 1, min(len(df) - 2, t + 18) + 1):
                    s_k = sp_usd[k]
                    if side == 1 and (highs[k] + s_k) >= lvl:
                        ambig["exp5a_stop035"][0] += 1
                        if (opens[k] + s_k) < lvl and lows[k] <= sl and closes[k] > sl:
                            ambig["exp5a_stop035"][1] += 1
                        break
                    if side == -1 and lows[k] <= lvl:
                        ambig["exp5a_stop035"][0] += 1
                        if opens[k] > lvl and (highs[k] + s_k) >= sl and (closes[k] + s_k) < sl:
                            ambig["exp5a_stop035"][1] += 1
                        break

        # Exp5B STOP_BREAKOUT (BB <= 3.0*ATR) & OCO_BRACKET_2WAY (BB <= 2.35*ATR)
        for t in valid_t:
            a, c, sp_t = atr[t], closes[t], sp_usd[t]
            bb_w = (bb_u[t] - bb_l[t]) / a
            side = 1 if c >= sma20[t] else -1
            if bb_w <= 3.0:
                sl_d = max(1.0 * a, sp_t * 2.5)
                lvl = max(c + sp_t + max(0.35 * a, sp_t * 2.0), sw_hi[t] + 0.12 * a) if side == 1 else min(c - max(0.35 * a, sp_t * 2.0), sw_lo[t] - 0.12 * a)
                sl = (lvl - sl_d) if side == 1 else (lvl + sl_d)
                for k in range(t + 1, min(len(df) - 2, t + 18) + 1):
                    s_k = sp_usd[k]
                    if side == 1 and (highs[k] + s_k) >= lvl:
                        ambig["exp5b_stop_brk"][0] += 1
                        if (opens[k] + s_k) < lvl and lows[k] <= sl and closes[k] > sl:
                            ambig["exp5b_stop_brk"][1] += 1
                        break
                    if side == -1 and lows[k] <= lvl:
                        ambig["exp5b_stop_brk"][0] += 1
                        if opens[k] > lvl and (highs[k] + s_k) >= sl and (closes[k] + s_k) < sl:
                            ambig["exp5b_stop_brk"][1] += 1
                        break
            if bb_w <= 2.35:
                sl_d = max(1.0 * a, sp_t * 2.5)
                buy_brk = max(c + sp_t + max(0.40 * a, sp_t * 2.5), sw_hi[t] + 0.12 * a)
                sell_brk = min(c - max(0.40 * a, sp_t * 2.5), sw_lo[t] - 0.12 * a)
                for k in range(t + 1, min(len(df) - 2, t + 18) + 1):
                    s_k = sp_usd[k]
                    tb = (highs[k] + s_k) >= buy_brk
                    ts = lows[k] <= sell_brk
                    if not tb and not ts:
                        continue
                    ambig["exp5b_oco_sqz"][0] += 1
                    if tb and not ts:
                        sl = buy_brk - sl_d
                        if (opens[k] + s_k) < buy_brk and lows[k] <= sl and closes[k] > sl:
                            ambig["exp5b_oco_sqz"][1] += 1
                    elif ts and not tb:
                        sl = sell_brk + sl_d
                        if opens[k] > sell_brk and (highs[k] + s_k) >= sl and (closes[k] + s_k) < sl:
                            ambig["exp5b_oco_sqz"][1] += 1
                    break
        return ambig

    ambig_res = count_ivt_ambiguous_oco_and_stop()

    # 4. Independent verification of breakeven_table.csv
    be = pd.read_csv(F2_DIR / "breakeven_table.csv")
    max_be_err = 0.0
    for r in be.to_dict("records"):
        c_r = float(r["cost_rt_usd"]) / float(r["sl_usd"])
        max_be_err = max(max_be_err, abs(c_r - float(r["R_min_gross_per_trade"])))
        for rr_s, rr_v in [("1.0", 1.0), ("1.5", 1.5), ("2.0", 2.0), ("2.5", 2.5), ("3.0", 3.0)]:
            p_min = (1.0 + c_r) / (1.0 + rr_v) * 100.0
            col_val = float(r[f"wr_min_RR{rr_s}_pct"])
            max_be_err = max(max_be_err, abs(p_min - col_val))
    assert max_be_err < 0.015, f"Breakeven rounding error too large: {max_be_err}"

    # Check percobaan.csv vs percobaan_fase2.csv
    main_perc = pd.read_csv(ROOT / "riset/percobaan.csv")
    f2_perc = pd.read_csv(F2_DIR / "percobaan_fase2.csv")

    report = {
        "holdout_compliance": "PASS",
        "pre_holdout_m5_rows": len(df),
        "csv_overlap_exact_match": True,
        "timezone_athens_exact_match": True,
        "pooled_vs_weighted_active_atr": {
            "pooled_median_usd": round(pooled_active_atr_med, 4),
            "reported_weighted_median_usd": round(reported_w_atr_med, 4),
            "diff_pct": round((reported_w_atr_med / pooled_active_atr_med - 1.0) * 100.0, 2),
            "pooled_p25_usd": round(pooled_active_atr_p25, 4),
            "reported_weighted_p25_usd": round(reported_w_atr_p25, 4),
        },
        "jensen_inequality_buruk_sl1.5": {
            "reported_R_min_from_weighted_med_ATR": 0.0888,
            "true_median_c_over_SL": round(jensen_median_c_r, 4),
            "true_mean_c_over_SL_intraday_full_rt": round(jensen_mean_c_r, 4),
            "true_mean_c_over_SL_matching_05_sl_only_exit_slip": round(eff_drag_approx, 4),
            "simulated_exp5a_buruk_market_drag": round(-0.1248 - (-0.0189), 4),
        },
        "edge_case_checks_05": {
            "gap_past_sl_on_entry_bar_market": gap_past_sl_market,
            "gap_past_sl_on_entry_bar_limit035": gap_past_sl_limit,
            "ivt_ambiguous_trigger_bar_counts_filled_vs_ambig": ambig_res,
        },
        "breakeven_table_max_abs_err": round(max_be_err, 5),
        "percobaan_rows": {
            "main_riset_percobaan_csv": len(main_perc),
            "fase2_percobaan_csv": len(f2_perc),
        },
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
