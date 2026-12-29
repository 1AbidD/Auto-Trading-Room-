"""Fase 6 — Task 2: Statistical Power Analysis & Overlap Audit of desk/scorecard.py.

Evaluates MIN_SCORES=20, HORIZON_BARS=48, SETUP_REFUSE_R=-0.20, and vote re-weighting
using ACTUAL pre-holdout XAUUSD M5 R distributions (2025-08-28 .. 2026-06-05, strictly < 2026-06-07Z).
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(r"d:\trading + github")
OUT_DIR = REPO / "riset" / "fase6_ai"
OUT_DIR.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(REPO / "hfm_trading_bot" / "agent_desk"))

from desk import agents, market, scorecard, tactics_rl

HOLDOUT_CUTOFF_UTC = pd.Timestamp("2026-06-07T00:00:00+00:00")
TRAIN_VAL_START_UTC = pd.Timestamp("2025-08-28T10:50:00+00:00")
POINT = 0.01


def load_pre_holdout() -> pd.DataFrame:
    p = REPO / "riset" / "fase2_eksekusi" / "pre_holdout_m5.csv.gz"
    df = pd.read_csv(p)
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df = df.sort_values("ts_utc").reset_index(drop=True)
    # STRICT HOLDOUT LOCK GUARD
    assert df["ts_utc"].max() < HOLDOUT_CUTOFF_UTC, f"Holdout breach: {df['ts_utc'].max()}"
    assert len(df[df["ts_utc"] >= TRAIN_VAL_START_UTC]) == 54277
    return df


def compute_indicators_vectorized(df: pd.DataFrame) -> pd.DataFrame:
    """Compute exact desk.market indicators once across pre-holdout and assert match vs market.snapshot."""
    c = df["close"]
    out = pd.DataFrame(index=df.index)
    out["sma20"] = market.sma(c, 20)
    out["sma50"] = market.sma(c, 50)
    out["sma200"] = market.sma(c, 200)
    out["ema12"] = market.ema(c, 12)
    out["rsi14"] = market.rsi(c, 14)
    out["atr14"] = market.atr(df, 14)
    m, ms, mh = market.macd(c)
    out["macd"] = m
    out["macd_signal"] = ms
    out["macd_hist"] = mh
    sd20 = c.rolling(20, min_periods=20).std()
    out["bb_upper"] = out["sma20"] + 2.0 * sd20
    out["bb_lower"] = out["sma20"] - 2.0 * sd20
    out["chg_5d_pct"] = (c / c.shift(5) - 1.0) * 100.0
    out["atr_pct"] = out["atr14"] / c * 100.0

    # Self-check 50 stratified bars against exact desk.market.snapshot & agents.run_desk_quant
    rng = np.random.default_rng(42)
    start_pos = int(df.index[df["ts_utc"] >= TRAIN_VAL_START_UTC][0])
    check_idxs = rng.choice(np.arange(start_pos, len(df) - 60), size=50, replace=False)
    base_ohlc = df[["open", "high", "low", "close"]].copy()
    base_ohlc.index = df["ts_utc"].dt.tz_convert(None)
    for idx in check_idxs:
        win = base_ohlc.iloc[: idx + 1]
        snap = market.snapshot(win)
        assert abs(snap["sma200"] - round(float(out["sma200"].iloc[idx]), 4)) <= 1e-4
        assert abs(snap["rsi14"] - round(float(out["rsi14"].iloc[idx]), 2)) <= 0.011
        assert abs(snap["macd_hist"] - round(float(out["macd_hist"].iloc[idx]), 4)) <= 1e-4
        assert abs(snap["atr14"] - round(float(out["atr14"].iloc[idx]), 4)) <= 1e-4
    return out


def simulate_meetings_and_r(df: pd.DataFrame, ind: pd.DataFrame, cost_cfg: dict) -> dict:
    """Replicate exact live meeting cadence (run_desk_quant != HOLD, 15m cooldown, spread<=80)
    and score every meeting with exact desk.scorecard.side_results + realistic open[t+1] execution."""
    start_pos = int(df.index[df["ts_utc"] >= TRAIN_VAL_START_UTC][0])
    n_total = len(df)
    closes = df["close"].to_numpy(dtype=float)
    opens = df["open"].to_numpy(dtype=float)
    highs = df["high"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    spreads_pts = df["spread"].to_numpy(dtype=float)
    ts_list = df["ts_utc"].tolist()
    ts_sec = np.array([t.timestamp() for t in ts_list], dtype=float)

    s20 = ind["sma20"].to_numpy(dtype=float)
    s50 = ind["sma50"].to_numpy(dtype=float)
    s200 = ind["sma200"].to_numpy(dtype=float)
    r14 = ind["rsi14"].to_numpy(dtype=float)
    mh = ind["macd_hist"].to_numpy(dtype=float)
    atr14 = ind["atr14"].to_numpy(dtype=float)
    atr_pct = ind["atr_pct"].to_numpy(dtype=float)
    bb_u = ind["bb_upper"].to_numpy(dtype=float)
    bb_l = ind["bb_lower"].to_numpy(dtype=float)
    chg5 = ind["chg_5d_pct"].to_numpy(dtype=float)

    # Exact run_desk_quant logic vectorized (cross-checked on 100 random signals below)
    bull_pts = (
        (closes > s20).astype(int)
        + (s20 > s50).astype(int)
        + (closes > s200).astype(int)
        + (mh > 0).astype(int)
        + ((r14 >= 45.0) & (r14 <= 68.0)).astype(int)
    )
    bear_pts = (
        (closes < s20).astype(int)
        + (s20 < s50).astype(int)
        + (closes < s200).astype(int)
        + (mh < 0).astype(int)
        + ((r14 > 75.0) | (r14 < 40.0)).astype(int)
    )
    q_act = np.full(n_total, "HOLD", dtype=object)
    buy_mask = (bull_pts >= 4) & (r14 < 72.0) & ~((atr_pct > 3.5) | (r14 > 73.0))
    sell_mask = (~((bull_pts >= 4) & (r14 < 72.0))) & ((bear_pts >= 3) | (r14 > 76.0))
    q_act[buy_mask] = "BUY"
    q_act[sell_mask] = "SELL"

    # Cross-check 100 bars against real desk.agents.run_desk_quant
    rng = np.random.default_rng(7)
    for idx in rng.choice(np.arange(start_pos, n_total - 50), size=100, replace=False):
        snap_mock = {
            "close": round(float(closes[idx]), 2), "sma20": round(float(s20[idx]), 2),
            "sma50": round(float(s50[idx]), 2), "sma200": round(float(s200[idx]), 2),
            "rsi14": round(float(r14[idx]), 2), "macd_hist": round(float(mh[idx]), 4),
            "atr14": round(float(atr14[idx]), 2), "atr_pct": round(float(atr_pct[idx]), 3),
            "chg_5d_pct": round(float(chg5[idx]), 2),
            "bb_upper": round(float(bb_u[idx]), 2), "bb_lower": round(float(bb_l[idx]), 2),
        }
        # Only assert when away from 4th-decimal rounding boundaries
        if abs(r14[idx] - 72.0) > 0.05 and abs(r14[idx] - 76.0) > 0.05 and abs(r14[idx] - 45.0) > 0.05 and abs(r14[idx] - 68.0) > 0.05 and abs(r14[idx] - 40.0) > 0.05 and abs(r14[idx] - 75.0) > 0.05:
            real_a = agents.run_desk_quant("XAUUSD", "2026-01-01", snap_mock)["action"]
            assert real_a == q_act[idx], f"Mismatch at {idx}: {real_a} vs {q_act[idx]}"

    # Simulate exact live cadence: 15-min cooldown (900s) + spread <= 80 pts
    meetings = []
    last_ts_s = -1e18
    for i in range(start_pos, n_total - scorecard.HORIZON_BARS - 1):
        act = q_act[i]
        if act == "HOLD":
            continue
        if spreads_pts[i] > 80.0:
            continue
        cur_s = ts_sec[i]
        if cur_s - last_ts_s < 900.0:  # MEETING_COOLDOWN_S = 15 * 60
            continue
        last_ts_s = cur_s
        dt_utc = ts_list[i].to_pydatetime()
        sess = tactics_rl.classify_session(dt_utc)[0]
        snap_min = {
            "close": closes[i], "atr14": atr14[i], "sma20": s20[i], "sma50": s50[i],
            "rsi14": r14[i], "bb_upper": bb_u[i], "bb_lower": bb_l[i],
            "spread_points": spreads_pts[i], "mtf_context": {},
        }
        reg = tactics_rl.classify_regime(snap_min, act, None, sess, 80.0)[0]
        ctx = f"{sess}|{reg}|{act}"

        # Score exact desk.scorecard.side_results for RR in (1.45, 2.0, 2.8)
        fut = df.iloc[i + 1 : i + 1 + scorecard.HORIZON_BARS]
        sl_dist = 1.5 * atr14[i]
        sp_usd = spreads_pts[i] * POINT
        r_by_rr = {}
        for rr in (1.45, 2.0, 2.8):
            rb, rs = scorecard.side_results(fut, closes[i], sl_dist, rr, sp_usd)
            r_by_rr[rr] = rb if act == "BUY" else rs

        # Also score realistic open[t+1] SL-first under 'buruk' scenario (RR=2.0)
        sc_sess = cost_cfg["scenarios"]["buruk"]["sessions"].get(
            sess, cost_cfg["scenarios"]["buruk"]["sessions"]["all_active_sessions_weighted"]
        )
        sp_eff = sc_sess["spread_effective_pts"] * POINT
        slip_e = sc_sess["slippage_entry_market_pts"] * POINT
        slip_sl = sc_sess["slippage_exit_sl_pts"] * POINT
        sign = 1 if act == "BUY" else -1
        # Entry on open[i+1] bid (BUY pays ask + entry slip; SELL sells bid - entry slip)
        fill = opens[i + 1] + sp_eff + slip_e if sign == 1 else opens[i + 1] - slip_e
        r_buruk = None
        for k in range(i + 1, i + 1 + scorecard.HORIZON_BARS):
            if sign == 1:
                if lows[k] <= fill - sl_dist:
                    r_buruk = -1.0 - slip_sl / sl_dist
                    break
                if highs[k] >= fill + 2.0 * sl_dist:
                    r_buruk = 2.0
                    break
            else:
                if highs[k] + sp_eff >= fill + sl_dist:
                    r_buruk = -1.0 - slip_sl / sl_dist
                    break
                if lows[k] + sp_eff <= fill - 2.0 * sl_dist:
                    r_buruk = 2.0
                    break
        if r_buruk is None:
            exit_p = closes[i + scorecard.HORIZON_BARS] if sign == 1 else closes[i + scorecard.HORIZON_BARS] + sp_eff
            r_buruk = (exit_p - fill) * sign / sl_dist

        meetings.append({
            "idx": int(i),
            "ts_utc": ts_list[i].isoformat(),
            "day_utc": ts_list[i].strftime("%Y-%m-%d"),
            "action": act,
            "session": sess,
            "regime": reg,
            "ctx": ctx,
            "r_145": float(r_by_rr[1.45]),
            "r_200": float(r_by_rr[2.0]),
            "r_280": float(r_by_rr[2.8]),
            "r_200_buruk": round(float(r_buruk), 4),
        })

    mdf = pd.DataFrame(meetings)
    # Non-overlapping subsample (spaced >= 48 bars apart)
    non_ov_rows = []
    last_idx = -999
    for _, row in mdf.iterrows():
        if row["idx"] - last_idx >= scorecard.HORIZON_BARS:
            non_ov_rows.append(row)
            last_idx = int(row["idx"])
    non_ov = pd.DataFrame(non_ov_rows)
    return {"all_meetings": mdf, "non_overlapping": non_ov}


def acf_and_vif(x: np.ndarray, max_lag: int = 32) -> dict:
    x = np.asarray(x, dtype=float)
    n = len(x)
    xc = x - x.mean()
    var = np.dot(xc, xc) / n
    acf = {}
    for k in range(1, max_lag + 1):
        acf[k] = float(np.dot(xc[:-k], xc[k:]) / (n * var)) if var > 0 else 0.0

    def nw_vif(L: int) -> float:
        L_eff = min(L, max_lag)
        return float(1.0 + 2.0 * sum((1.0 - k / (L_eff + 1.0)) * acf[k] for k in range(1, L_eff + 1)))

    return {
        "acf_lags_1_to_16": {str(k): round(acf[k], 4) for k in range(1, 17)},
        "vif_nw_L16": round(nw_vif(16), 4),
        "vif_nw_L24": round(nw_vif(24), 4),
        "vif_nw_L32": round(nw_vif(32), 4),
    }


def empirical_power_and_n20_audit(mdf: pd.DataFrame, non_ov: pd.DataFrame) -> dict:
    z_a2 = stats.norm.ppf(0.975)  # 1.95996
    z_a1 = stats.norm.ppf(0.95)   # 1.64485
    z_b = stats.norm.ppf(0.80)    # 0.84162
    rng = np.random.default_rng(2026)

    cal_days = (
        pd.Timestamp(mdf["ts_utc"].iloc[-1]) - pd.Timestamp(mdf["ts_utc"].iloc[0])
    ).total_seconds() / 86400.0
    trading_days = int(mdf["day_utc"].nunique())
    meetings_per_cal_day = len(mdf) / cal_days
    meetings_per_trade_day = len(mdf) / trading_days

    # Overlap counts: how many other meetings fall inside each meeting's 48-bar horizon
    idxs = mdf["idx"].to_numpy()
    ov_counts = np.array([int(((idxs > i) & (idxs <= i + scorecard.HORIZON_BARS)).sum()) for i in idxs])

    # Context bucket fragmentation vs store.meeting_scores(limit=500)
    ctx_counts_all = mdf["ctx"].value_counts()
    ctx_counts_last500 = mdf.tail(500)["ctx"].value_counts()

    per_rr = {}
    for rr, col in ((1.45, "r_145"), (2.0, "r_200"), (2.8, "r_280")):
        arr_all = mdf[col].to_numpy(dtype=float)
        arr_nonov = non_ov[col].to_numpy(dtype=float)

        # Empirical distribution shape
        pct_sl = float((arr_all <= -0.99).mean() * 100.0)
        pct_tp = float((arr_all >= rr - 0.01).mean() * 100.0)
        pct_timeout = float(100.0 - pct_sl - pct_tp)

        sig_bin = math.sqrt(rr)  # Theoretical zero-edge binary {-1, +RR}
        sig_emp_all = float(arr_all.std(ddof=1))
        sig_emp_nonov = float(arr_nonov.std(ddof=1))

        # Serial correlation & Newey-West VIF on actual overlapping meetings
        ac_all = acf_and_vif(arr_all, max_lag=32)
        ac_nonov = acf_and_vif(arr_nonov, max_lag=16)
        vif_16 = ac_all["vif_nw_L16"]
        vif_32 = ac_all["vif_nw_L32"]

        # Analytic N for delta=0.1R at 80% power
        n_bin_2s = math.ceil(((z_a2 + z_b) * sig_bin / 0.1) ** 2)
        n_bin_1s = math.ceil(((z_a1 + z_b) * sig_bin / 0.1) ** 2)
        n_emp_iid_2s = math.ceil(((z_a2 + z_b) * sig_emp_all / 0.1) ** 2)
        n_emp_iid_1s = math.ceil(((z_a1 + z_b) * sig_emp_all / 0.1) ** 2)
        n_overlap_nw16_2s = math.ceil(n_emp_iid_2s * vif_16)
        n_overlap_nw16_1s = math.ceil(n_emp_iid_1s * vif_16)
        n_overlap_nw32_2s = math.ceil(n_emp_iid_2s * vif_32)

        # Moving-block bootstrap (exact contiguous blocks of 20 meetings from centered series!)
        # Center arr_all to true edge = 0.0R (null hypothesis)
        centered = arr_all - arr_all.mean()
        n_mc = 20000

        # 1) i.i.d. draws of size n=20 from empirical centered distribution
        iid_idx = rng.integers(0, len(centered), size=(n_mc, 20))
        means_iid_20 = centered[iid_idx].mean(axis=1)

        # 2) Contiguous chronological 20-meeting block draws (captures EXACT live 48-bar overlap & clustering!)
        max_start = len(centered) - 20
        starts = rng.integers(0, max_start + 1, size=n_mc)
        means_block_20 = np.array([centered[s : s + 20].mean() for s in starts])

        # Exact MDE at n=20 (both i.i.d. and block-overlap)
        se_iid_20 = float(means_iid_20.std(ddof=1))
        se_block_20 = float(means_block_20.std(ddof=1))
        emp_vif_20 = float((se_block_20 / se_iid_20) ** 2)
        neff_at_20 = round(20.0 / emp_vif_20, 2)

        # Scorecard weight at n=20: weight = clip(1 + 20*avg_r / 30, 0.25, 2.0)
        w_iid = np.clip(1.0 + (20.0 * means_iid_20) / 30.0, 0.25, 2.0)
        w_blk = np.clip(1.0 + (20.0 * means_block_20) / 30.0, 0.25, 2.0)

        # setup_refused: shrunk <= -0.20 <=> avg_r <= -0.30 at n=20
        p_refuse_iid = float((means_iid_20 <= -0.30).mean())
        p_refuse_blk = float((means_block_20 <= -0.30).mean())

        # Monte Carlo verification of N for 80% power (two-sided t-test, alpha=0.05) on empirical bimodal+timeout dist
        # Shift empirical centered distribution by +0.1R (additive shift test)
        n_test_mc = n_emp_iid_2s
        mc_idx_pow = rng.integers(0, len(centered), size=(5000, n_test_mc))
        samp = centered[mc_idx_pow] + 0.1
        t_stat = samp.mean(axis=1) / (samp.std(axis=1, ddof=1) / math.sqrt(n_test_mc))
        mc_power_2s_at_n_emp = float((np.abs(t_stat) > stats.t.ppf(0.975, df=n_test_mc - 1)).mean())

        # Also block-bootstrap power at n_overlap_nw16_2s (block_len = 16 consecutive meetings)
        blk_len = 16
        n_blks = math.ceil(n_overlap_nw16_2s / blk_len)
        max_b = len(centered) - blk_len
        b_means = np.empty(3000)
        for j in range(3000):
            bs = rng.integers(0, max_b + 1, size=n_blks)
            seq = np.concatenate([centered[s : s + blk_len] for s in bs])[:n_overlap_nw16_2s]
            b_means[j] = seq.mean()
        se_blk_n = float(b_means.std(ddof=1))
        # Power using true overlap SE (and false positive rate if naive i.i.d. SE is used!)
        naive_se_at_n = sig_emp_all / math.sqrt(n_overlap_nw16_2s)
        blk_power_true_se = float((np.abs(b_means + 0.1) > z_a2 * se_blk_n).mean())
        naive_fpr_under_overlap = float((np.abs(b_means) > z_a2 * naive_se_at_n).mean())

        per_rr[f"rr_{rr}"] = {
            "empirical_distribution_all_meetings": {
                "n_meetings": int(len(arr_all)),
                "mean_r": round(float(arr_all.mean()), 4),
                "std_r": round(sig_emp_all, 4),
                "skewness": round(float(stats.skew(arr_all)), 4),
                "excess_kurtosis": round(float(stats.kurtosis(arr_all)), 4),
                "pct_sl_hit": round(pct_sl, 2),
                "pct_tp_hit": round(pct_tp, 2),
                "pct_48bar_timeout": round(pct_timeout, 2),
                "non_overlapping_n": int(len(arr_nonov)),
                "non_overlapping_std_r": round(sig_emp_nonov, 4),
            },
            "serial_correlation_overlap": {
                **ac_all,
                "non_overlapping_vif_nw_L16": ac_nonov["vif_nw_L16"],
                "empirical_vif_at_n20_contiguous_block": round(emp_vif_20, 4),
                "effective_n_at_n20": neff_at_20,
            },
            "sample_size_for_0_1R_80pct_power": {
                "binary_theoretical_sigma": round(sig_bin, 4),
                "n_binary_2sided": n_bin_2s,
                "n_binary_1sided": n_bin_1s,
                "n_empirical_iid_2sided": n_emp_iid_2s,
                "n_empirical_iid_1sided": n_emp_iid_1s,
                "mc_verified_iid_power_2sided": round(mc_power_2s_at_n_emp, 4),
                "n_overlap_adjusted_nw16_2sided": n_overlap_nw16_2s,
                "n_overlap_adjusted_nw16_1sided": n_overlap_nw16_1s,
                "n_overlap_adjusted_nw32_2sided": n_overlap_nw32_2s,
                "block_bootstrap_verified_power_at_nw16_2sided": round(blk_power_true_se, 4),
                "naive_iid_alpha_inflation_under_overlap": round(naive_fpr_under_overlap, 4),
            },
            "min_scores_20_audit_true_edge_0R": {
                "se_iid_n20": round(se_iid_20, 4),
                "se_contiguous_overlap_n20": round(se_block_20, 4),
                "ci95_halfwidth_iid_n20": round(z_a2 * se_iid_20, 4),
                "ci95_halfwidth_overlap_n20": round(z_a2 * se_block_20, 4),
                "mde_2sided_80pct_iid_n20": round((z_a2 + z_b) * se_iid_20, 4),
                "mde_1sided_80pct_iid_n20": round((z_a1 + z_b) * se_iid_20, 4),
                "mde_2sided_80pct_overlap_n20": round((z_a2 + z_b) * se_block_20, 4),
                "mde_1sided_80pct_overlap_n20": round((z_a1 + z_b) * se_block_20, 4),
                "p_false_setup_refusal_iid": round(p_refuse_iid, 4),
                "p_false_setup_refusal_overlap": round(p_refuse_blk, 4),
                "p_false_demotion_w_le_085_iid": round(float((w_iid <= 0.85).mean()), 4),
                "p_false_demotion_w_le_085_overlap": round(float((w_blk <= 0.85).mean()), 4),
                "p_false_demotion_w_le_075_iid": round(float((w_iid <= 0.75).mean()), 4),
                "p_false_demotion_w_le_075_overlap": round(float((w_blk <= 0.75).mean()), 4),
                "p_false_promotion_w_ge_115_iid": round(float((w_iid >= 1.15).mean()), 4),
                "p_false_promotion_w_ge_115_overlap": round(float((w_blk >= 1.15).mean()), 4),
                "p_false_promotion_w_ge_125_iid": round(float((w_iid >= 1.25).mean()), 4),
                "p_false_promotion_w_ge_125_overlap": round(float((w_blk >= 1.25).mean()), 4),
            },
            "calendar_time_required": {
                "days_for_n20_desk_wide": round(20.0 / meetings_per_cal_day, 2),
                "days_for_n_iid_2s_desk_wide": round(n_emp_iid_2s / meetings_per_cal_day, 1),
                "days_for_n_overlap_nw16_2s_desk_wide": round(n_overlap_nw16_2s / meetings_per_cal_day, 1),
                "years_for_n_overlap_nw16_2s_desk_wide": round(n_overlap_nw16_2s / meetings_per_cal_day / 365.25, 2),
                "years_for_n_overlap_nw16_2s_median_ctx_bucket": round(
                    n_overlap_nw16_2s / (float(ctx_counts_all.median()) / cal_days) / 365.25, 2
                ),
                "years_at_max_5_live_trades_per_day_252d": round(n_emp_iid_2s / (5.0 * 252.0), 2),
                "years_at_2_live_trades_per_day_252d": round(n_emp_iid_2s / (2.0 * 252.0), 2),
            },
        }

    # Council vote flip test: 8 zero-edge agents after n=20 overlapping meetings each (different calls, 5 vs 3 split)
    # Using RR=2.0 block weight distribution (independent across agents vs correlated!)
    c200 = mdf["r_200"].to_numpy(dtype=float)
    c200_cent = c200 - c200.mean()
    max_s = len(c200_cent) - 20
    w_pool = np.array([
        np.clip(1.0 + 20.0 * c200_cent[s : s + 20].mean() / 30.0, 0.25, 2.0)
        for s in rng.integers(0, max_s + 1, size=20000)
    ])
    # Draw 8 independent agent weights from w_pool; check how often 3 minority agents outweigh 5 majority agents!
    w8 = rng.choice(w_pool, size=(20000, 8), replace=True)
    p_flip_5v3 = float((w8[:, :3].sum(axis=1) > w8[:, 3:].sum(axis=1)).mean())
    p_flip_4v3 = float((w8[:, :3].sum(axis=1) > w8[:, 3:7].sum(axis=1)).mean())

    # Pro-HOLD bias check: 1 always-HOLD agent vs active agent on actual pre-holdout buruk R
    r_buruk = mdf["r_200_buruk"].to_numpy(dtype=float)
    active_w_at_20 = np.clip(1.0 + (20.0 * np.array([r_buruk[s : s + 20].mean() for s in rng.integers(0, len(r_buruk) - 20, size=10000)])) / 30.0, 0.25, 2.0)
    active_w_at_100 = np.clip(1.0 + (100.0 * np.array([r_buruk[s : s + 100].mean() for s in rng.integers(0, len(r_buruk) - 100, size=10000)])) / 110.0, 0.25, 2.0)

    return {
        "cadence_pre_holdout": {
            "range_utc": [mdf["ts_utc"].iloc[0], mdf["ts_utc"].iloc[-1]],
            "calendar_days": round(cal_days, 2),
            "trading_days_with_signals": trading_days,
            "total_meetings_15m_cooldown": int(len(mdf)),
            "buy_meetings": int((mdf["action"] == "BUY").sum()),
            "sell_meetings": int((mdf["action"] == "SELL").sum()),
            "meetings_per_calendar_day": round(meetings_per_cal_day, 2),
            "meetings_per_trading_day": round(meetings_per_trade_day, 2),
            "avg_overlapping_future_meetings_within_48bars": round(float(ov_counts.mean()), 2),
            "p95_overlapping_future_meetings_within_48bars": round(float(np.percentile(ov_counts, 95)), 2),
            "max_overlapping_future_meetings_within_48bars": int(ov_counts.max()),
            "unique_ctx_buckets_observed": int(len(ctx_counts_all)),
            "ctx_buckets_reaching_min20_in_full_9mo": int((ctx_counts_all >= 20).sum()),
            "ctx_buckets_reaching_min20_in_last_500_window": int((ctx_counts_last500 >= 20).sum()),
            "top_10_ctx_counts_last_500": {str(k): int(v) for k, v in ctx_counts_last500.head(10).items()},
            "median_ctx_meetings_full_9mo": float(ctx_counts_all.median()),
        },
        "by_rr": per_rr,
        "council_noise_distortion_rr20_n20": {
            "p_3_minority_overturns_5_majority_by_pure_noise": round(p_flip_5v3, 4),
            "p_3_minority_overturns_4_majority_by_pure_noise": round(p_flip_4v3, 4),
        },
        "pro_hold_structural_bias_buruk_rr20": {
            "pre_holdout_quant_mean_r_buruk": round(float(r_buruk.mean()), 4),
            "always_hold_agent_weight": 1.0,
            "active_agent_mean_weight_n20": round(float(active_w_at_20.mean()), 4),
            "active_agent_pct_below_hold_n20": round(float((active_w_at_20 < 1.0).mean() * 100.0), 2),
            "active_agent_mean_weight_n100": round(float(active_w_at_100.mean()), 4),
            "active_agent_pct_below_hold_n100": round(float((active_w_at_100 < 1.0).mean() * 100.0), 2),
        },
    }


def main() -> None:
    df = load_pre_holdout()
    cost_cfg = json.loads((REPO / "riset" / "fase2_eksekusi" / "cost_scenarios.json").read_text(encoding="utf-8"))
    ind = compute_indicators_vectorized(df)
    sim = simulate_meetings_and_r(df, ind, cost_cfg)
    analysis = empirical_power_and_n20_audit(sim["all_meetings"], sim["non_overlapping"])

    out = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "holdout_lock_verified_max_utc": df["ts_utc"].max().isoformat(),
        "strict_pre_holdout_assert_passed": True,
        "scorecard_constants": {
            "HORIZON_BARS": scorecard.HORIZON_BARS,
            "MIN_SCORES": scorecard.MIN_SCORES,
            "SETUP_REFUSE_R": scorecard.SETUP_REFUSE_R,
        },
        **analysis,
    }
    out_path = OUT_DIR / "scorecard_power_analysis.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Saved {out_path}")
    print(json.dumps({
        "cadence": analysis["cadence_pre_holdout"],
        "rr_2.0": analysis["by_rr"]["rr_2.0"],
        "council_noise": analysis["council_noise_distortion_rr20_n20"],
        "pro_hold_bias": analysis["pro_hold_structural_bias_buruk_rr20"],
    }, indent=2))


if __name__ == "__main__":
    main()
