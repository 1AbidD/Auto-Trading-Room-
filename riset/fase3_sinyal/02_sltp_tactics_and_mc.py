"""Fase 3 — Tasks 4 & 5:
  - Task 4: Breakdown of SL/TP (1.5x ATR / 2.0R) & expectancy R across 3 cost
    scenarios (normal / buruk / sangat_buruk + gross) by:
      * Session (DST-aware True UTC: Asia, London, Overlap, NY, Rollover)
      * Year (2020..2026 HistData + 2025..2026 HFM, plus ex-Feb-Jul 2023 & ex-2023)
      * Trend vs Ranging regime (ADX14 >= 25, SMA alignment, and tactics_rl.classify_regime)
      * Volatility quartiles (ATR% Q1..Q4 on both datasets + ATR14 USD Q1..Q4 on HFM)
      * Direction (BUY vs SELL + SELL sub-triggers)
      * Tactics from ORIGINAL desk.tactics_rl.build_tactical_plan (default router +
        all 5 forced tactics, exact Fase 2 fill model, both IVT and strict SL-first bounds)
      * Full live-constrained sequential simulation (1 active pos, max 5 entries/day,
        15m meeting cooldown, 30m post-loss cooldown, max spread 80 pts, +/- 3% daily halt)
  - Task 5: Mandatory Benchmarks:
      * Monte Carlo Random Entry (B=2,000 iterations) with EXACT trade count, UTC
        hour-of-day distribution, and SL/TP rules (both 50/50 direction AND side-matched!)
      * Live-Constrained Monte Carlo Random Entry (B=1,000 iterations)
      * Always BUY, Always SELL, and Inverted Signal (BUY <-> SELL).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from sim_core import (
    MAX_HOLD_BARS,
    OUT_DIR,
    WARMUP_BARS,
    build_scenario_arrays,
    compute_desk_indicators_and_signals,
    daily_block_bootstrap_ci,
    desk_market,
    desk_tactics,
    execute_tactical_plan,
    load_cost_scenarios,
    load_hfm_pre_holdout,
    load_histdata_pre_holdout,
    make_snap_for_tactics,
    newey_west_tstat,
    precompute_cumulative_swap_units,
    simulate_market_batch,
    simulate_position_exit,
)

SCENARIOS = ("gross", "normal", "buruk", "sangat_buruk")
ALL_TACTICS = (
    "MARKET_SWING_RUNNER",
    "MARKET_RANGE_SCALP",
    "LIMIT_PULLBACK",
    "STOP_BREAKOUT",
    "OCO_BRACKET_2WAY",
    "WAIT_BAD_TIMING",
)


def summarize_r_series(
    r_vals: np.ndarray,
    outcomes: np.ndarray,  # 1=TP, -1=SL, 0=other
    dates: np.ndarray,
    seed: int = 42,
) -> dict:
    n = len(r_vals)
    if n == 0:
        return {"n": 0}
    wr = float(np.mean(outcomes == 1) * 100.0)
    sl_r = float(np.mean(outcomes == -1) * 100.0)
    mean_r = float(np.mean(r_vals))
    med_r = float(np.median(r_vals))
    tot_r = float(np.sum(r_vals))
    pos = float(np.sum(r_vals[r_vals > 0]))
    neg = float(-np.sum(r_vals[r_vals < 0]))
    pf = (pos / neg) if neg > 0 else (99.99 if pos > 0 else 0.0)
    _, t_hac, p_hac = newey_west_tstat(r_vals, max_lag=24)
    ci = daily_block_bootstrap_ci(r_vals, dates, n_boot=1000, seed=seed)
    return {
        "n": int(n),
        "wr_pct": round(wr, 2),
        "sl_pct": round(sl_r, 2),
        "mean_R": round(mean_r, 4),
        "median_R": round(med_r, 4),
        "total_R": round(tot_r, 2),
        "pf": round(pf, 4),
        "hac_tstat": round(t_hac, 3),
        "hac_pval": round(p_hac, 6),
        "ci95_R": [round(ci[0], 4), round(ci[1], 4)],
    }


def breakdown_by_group(
    sig_code: np.ndarray,
    group_labels: np.ndarray,
    mask_valid: np.ndarray,
    r_buy_map: dict[str, np.ndarray],
    r_sell_map: dict[str, np.ndarray],
    out_buy_map: dict[str, np.ndarray],
    out_sell_map: dict[str, np.ndarray],
    dates: np.ndarray,
    ordered_keys: list | None = None,
) -> dict:
    n = len(sig_code)
    elig = mask_valid.copy()
    elig[:WARMUP_BARS] = False
    elig[n - 1 :] = False
    base_idx = np.flatnonzero(elig & (sig_code != 0))
    keys = ordered_keys if ordered_keys is not None else sorted(pd.unique(group_labels[base_idx]).tolist())
    out = {}
    for k in keys:
        idx = base_idx[group_labels[base_idx] == k]
        if len(idx) == 0:
            continue
        sides = sig_code[idx]
        d_sub = dates[idx]
        entry = {
            "n": int(len(idx)),
            "n_buy": int(np.sum(sides == 1)),
            "n_sell": int(np.sum(sides == -1)),
        }
        for sc in SCENARIOS:
            rv = np.where(sides == 1, r_buy_map[sc][idx], r_sell_map[sc][idx])
            ov = np.where(sides == 1, out_buy_map[sc][idx], out_sell_map[sc][idx])
            entry[sc] = summarize_r_series(rv, ov, d_sub)
        out[str(k)] = entry
    return out


def verify_tactics_parity(df: pd.DataFrame, arr: dict, sc_buruk: dict, digits: int = 2, n_check: int = 200) -> dict:
    """Assert 100% exact parity between make_snap_for_tactics() and direct desk.market.snapshot()
    when passed into ORIGINAL desk.tactics_rl.build_tactical_plan().
    """
    df_snap = df[["open", "high", "low", "close", "volume"]].copy()
    df_snap.index = df["ts_utc"].dt.tz_localize(None)
    sig_idx = np.flatnonzero(arr["action"] != 0)
    sig_idx = sig_idx[sig_idx >= WARMUP_BARS]
    rng = np.random.default_rng(777)
    sample = np.sort(rng.choice(sig_idx, size=min(n_check, len(sig_idx)), replace=False))
    mismatches = 0
    risk_cfg = {"max_spread_points": 80.0}
    for t in sample:
        sp_usd = float(sc_buruk["spread_arr"][t])
        sp_pts = round(sp_usd * 100.0, 2)
        c_r = round(float(arr["close"][t]), digits)
        meta = {
            "source": "HFM",
            "timeframe": "M5",
            "digits": digits,
            "bid": c_r,
            "ask": round(c_r + sp_usd, digits),
            "spread_points": sp_pts,
            "bar_time": df_snap.index[t].strftime("%Y-%m-%d %H:%M"),
        }
        sub = df_snap.iloc[: t + 1] if (len(df) <= 60000 or t < 4000) else df_snap.iloc[t - 1999 : t + 1]
        sub.attrs["hfm_live"] = meta
        sn_real = desk_market.snapshot(sub)
        sn_fast = make_snap_for_tactics(arr, t, sp_usd, digits=digits)
        act_str = "BUY" if arr["action"][t] == 1 else "SELL"
        dt_utc = datetime.fromtimestamp(int(arr["epoch_utc"][t]), tz=timezone.utc)
        p_real = desk_tactics.build_tactical_plan(sn_real, act_str, None, None, risk_cfg, now_utc=dt_utc, explore=False)
        p_fast = desk_tactics.build_tactical_plan(sn_fast, act_str, None, None, risk_cfg, now_utc=dt_utc, explore=False)
        if p_real["tactic"] != p_fast["tactic"] or p_real["regime"] != p_fast["regime"] or p_real["legs"] != p_fast["legs"]:
            mismatches += 1
    assert mismatches == 0, f"Tactics parity failed: {mismatches}/{len(sample)}"
    return {"checked": int(len(sample)), "mismatches": int(mismatches)}


def eval_original_tactics(
    arr: dict,
    mask_valid: np.ndarray,
    sc_map: dict[str, dict | None],
    cum_swap: np.ndarray,
    digits: int = 2,
    sample_step: int = 1,
) -> dict:
    """Invoke ORIGINAL desk.tactics_rl.build_tactical_plan on run_desk_quant signals and
    simulate exact Fase 2 fill mechanics across all 4 scenarios (plus conservative SL-first bound).
    """
    n = len(arr["close"])
    elig = mask_valid.copy()
    elig[:WARMUP_BARS] = False
    elig[n - 2 :] = False
    sig_idx = np.flatnonzero(elig & (arr["action"] != 0))
    if sample_step > 1:
        sig_idx = sig_idx[::sample_step]
    risk_cfg = {"max_spread_points": 80.0}

    # Build plans using reference spread per scenario (since spread enters ask/bid & buf inside build_tactical_plan)
    default_router_res: dict[str, dict] = {}
    forced_tactics_res: dict[str, dict] = {tac: {} for tac in ALL_TACTICS if tac != "WAIT_BAD_TIMING"}
    conservative_bounds: dict[str, dict] = {}

    for sc_name, sc_cfg in sc_map.items():
        sp_arr = arr["zero"] if sc_cfg is None else sc_cfg["spread_arr"]
        # 1. Default build_tactical_plan router
        recs_all = []
        by_tac: dict[str, list[tuple[dict, str]]] = {t_name: [] for t_name in ALL_TACTICS}
        dates_all = []
        for t in sig_idx:
            act_str = "BUY" if arr["action"][t] == 1 else "SELL"
            dt_utc = datetime.fromtimestamp(int(arr["epoch_utc"][t]), tz=timezone.utc)
            sn = make_snap_for_tactics(arr, t, float(sp_arr[t]), digits=digits)
            plan = desk_tactics.build_tactical_plan(sn, act_str, None, None, risk_cfg, now_utc=dt_utc, explore=False)
            res = execute_tactical_plan(int(t), plan, arr, sc_cfg, cum_swap, conservative_stop_trigger=False)
            d_s = arr["utc_date"][t]
            recs_all.append((res, d_s))
            by_tac[plan["tactic"]].append((res, d_s))
            dates_all.append(d_s)

        def _agg(pairs: list[tuple[dict, str]]) -> dict:
            n_s = len(pairs)
            if n_s == 0:
                return {"n_signals": 0, "n_filled": 0, "fill_rate_pct": 0.0}
            f_pairs = [(r, d) for r, d in pairs if r["filled"]]
            n_f = len(f_pairs)
            out_d = {
                "n_signals": n_s,
                "n_filled": n_f,
                "fill_rate_pct": round(n_f / n_s * 100.0, 2),
            }
            if n_f > 0:
                rf = np.array([r["r_mult"] for r, _ in f_pairs], dtype=float)
                of = np.array([1 if r["outcome"] == "TP" else (-1 if r["outcome"] in ("SL", "WHIPSAW_DOUBLE") else 0) for r, _ in f_pairs], dtype=np.int8)
                df_ = np.array([d for _, d in f_pairs])
                ra = np.array([r["r_mult"] for r, _ in pairs], dtype=float)
                da = np.array([d for _, d in pairs])
                st_f = summarize_r_series(rf, of, df_)
                ci_sig = daily_block_bootstrap_ci(ra, da, n_boot=1000, seed=55)
                out_d.update({
                    "wr_filled_pct": st_f["wr_pct"],
                    "mean_R_filled": st_f["mean_R"],
                    "ci95_filled": st_f["ci95_R"],
                    "pf_filled": st_f["pf"],
                    "mean_R_per_signal": round(float(ra.mean()), 4),
                    "ci95_signal": [round(ci_sig[0], 4), round(ci_sig[1], 4)],
                    "overnight_pct": round(float(np.mean([r.get("swap_units", 0) > 0 for r, _ in f_pairs]) * 100.0), 2),
                })
            return out_d

        default_router_res[sc_name] = {
            "overall_router": _agg(recs_all),
            "by_chosen_tactic": {tk: _agg(vp) for tk, vp in by_tac.items()},
        }

        # 2. Forced tactics (buruk & gross + normal + sangat_buruk) & conservative SL-first check for Stop/OCO
        for tac in forced_tactics_res:
            f_recs = []
            c_recs = []
            for t in sig_idx:
                act_str = "BUY" if arr["action"][t] == 1 else "SELL"
                dt_utc = datetime.fromtimestamp(int(arr["epoch_utc"][t]), tz=timezone.utc)
                sn = make_snap_for_tactics(arr, t, float(sp_arr[t]), digits=digits)
                plan = desk_tactics.build_tactical_plan(
                    sn, act_str, None, None, risk_cfg, now_utc=dt_utc, override_tactic=tac, explore=False
                )
                d_s = arr["utc_date"][t]
                f_recs.append((execute_tactical_plan(int(t), plan, arr, sc_cfg, cum_swap, conservative_stop_trigger=False), d_s))
                if tac in ("STOP_BREAKOUT", "OCO_BRACKET_2WAY"):
                    c_recs.append((execute_tactical_plan(int(t), plan, arr, sc_cfg, cum_swap, conservative_stop_trigger=True), d_s))
            forced_tactics_res[tac][sc_name] = _agg(f_recs)
            if tac in ("STOP_BREAKOUT", "OCO_BRACKET_2WAY"):
                conservative_bounds.setdefault(tac, {})[sc_name] = _agg(c_recs)

    return {
        "n_signal_bars_evaluated": int(len(sig_idx)),
        "sample_step": int(sample_step),
        "default_router": default_router_res,
        "forced_tactics_ivt": forced_tactics_res,
        "forced_tactics_conservative_sl_first": conservative_bounds,
    }


def simulate_live_constrained(
    arr: dict,
    sig_code: np.ndarray,
    mask_valid: np.ndarray,
    sc_cfg: dict | None,
    cum_swap: np.ndarray,
    mode: str = "fixed_market",  # fixed_market | tactical_router | tactical_router_cons_sl
    digits: int = 2,
    max_entries_per_day: int = 5,
    meeting_cooldown_s: int = 900,   # 15m
    loss_cooldown_s: int = 1800,     # 30m
    max_spread_pts: float = 80.0,
    daily_loss_halt_r: float | None = 2.0,  # 3% daily loss / 1.5% risk per trade = 2.0R
) -> dict:
    """Strictly causal sequential simulator enforcing ALL live operational limits:
      - 1 active position (and no new signal while pending order waits)
      - max 5 entries per UTC day
      - 15m meeting cooldown after each non-HOLD evaluation
      - 30m post-loss cooldown after any losing trade closes
      - max spread <= 80 pts
      - optional 3% daily loss halt (2.0R at 1.5%/trade).
    """
    n = len(arr["close"])
    epochs = arr["epoch_utc"]
    dates = arr["utc_date"]
    opens = arr["open"]
    highs = arr["high"]
    lows = arr["low"]
    closes = arr["close"]
    atrs = arr["atr14"]

    if sc_cfg is None:
        spreads = arr["zero"]
        slip_mkt = arr["zero"]
        slip_sl = arr["zero"]
        swap_long = 0.0
    else:
        spreads = sc_cfg["spread_arr"]
        slip_mkt = sc_cfg["slip_mkt_arr"]
        slip_sl = sc_cfg["slip_sl_arr"]
        swap_long = sc_cfg["swap_long_usd"]

    risk_cfg = {"max_spread_points": max_spread_pts}
    trades = []
    skipped_counts = {"spread": 0, "daily_cap": 0, "daily_loss_halt": 0, "meeting_cd": 0, "loss_cd": 0, "wait_tactic": 0, "unfilled": 0}

    busy_until_bar = -1
    last_meeting_ts = -10**12
    loss_cd_until_ts = -10**12
    cur_day = ""
    day_entries = 0
    day_r_sum = 0.0
    cons_stop = mode == "tactical_router_cons_sl"

    t = WARMUP_BARS
    while t < n - 1:
        if not mask_valid[t] or sig_code[t] == 0:
            t += 1
            continue
        if t <= busy_until_bar:
            t += 1
            continue
        ts_t = int(epochs[t])
        d_t = str(dates[t])
        if d_t != cur_day:
            cur_day = d_t
            day_entries = 0
            day_r_sum = 0.0
        if daily_loss_halt_r is not None and day_r_sum <= -daily_loss_halt_r:
            skipped_counts["daily_loss_halt"] += 1
            t += 1
            continue
        if day_entries >= max_entries_per_day:
            skipped_counts["daily_cap"] += 1
            t += 1
            continue
        if ts_t < loss_cd_until_ts:
            skipped_counts["loss_cd"] += 1
            t += 1
            continue
        if (ts_t - last_meeting_ts) < meeting_cooldown_s:
            skipped_counts["meeting_cd"] += 1
            t += 1
            continue
        if (spreads[t] * 100.0) > max_spread_pts:
            skipped_counts["spread"] += 1
            t += 1
            continue

        # Meeting claimed on closed bar t
        last_meeting_ts = ts_t
        side = int(sig_code[t])

        if mode == "fixed_market":
            eb = t + 1
            sl_d = 1.5 * atrs[t]
            s_eb = spreads[eb]
            ep_ref = (opens[eb] + s_eb) if side == 1 else opens[eb]
            ef = (ep_ref + slip_mkt[eb]) if side == 1 else (ep_ref - slip_mkt[eb])
            sl = (ep_ref - sl_d) if side == 1 else (ep_ref + sl_d)
            tp = (ep_ref + sl_d * 2.0) if side == 1 else (ep_ref - sl_d * 2.0)
            res = simulate_position_exit(
                eb, ef, side, sl, tp, sl_d, True, False,
                opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, MAX_HOLD_BARS,
            )
            res["tactic"] = "FIXED_1p5ATR_2R"
        else:
            act_str = "BUY" if side == 1 else "SELL"
            dt_utc = datetime.fromtimestamp(ts_t, tz=timezone.utc)
            sn = make_snap_for_tactics(arr, t, float(spreads[t]), digits=digits)
            plan = desk_tactics.build_tactical_plan(sn, act_str, None, None, risk_cfg, now_utc=dt_utc, explore=False)
            res = execute_tactical_plan(t, plan, arr, sc_cfg, cum_swap, conservative_stop_trigger=cons_stop)

        if not res["filled"]:
            if res["outcome"] == "SKIP_WAIT":
                skipped_counts["wait_tactic"] += 1
            else:
                skipped_counts["unfilled"] += 1
                busy_until_bar = max(busy_until_bar, int(res["exit_bar"]))
            t += 1
            continue

        day_entries += 1
        exit_b = int(res["exit_bar"])
        busy_until_bar = exit_b
        r_m = float(res["r_mult"])
        # Attribute realized daily PnL on exit day if same day
        if str(dates[exit_b]) == cur_day:
            day_r_sum += r_m
        if r_m < 0:
            loss_cd_until_ts = int(epochs[exit_b]) + loss_cooldown_s
        trades.append({
            "t": int(t),
            "entry_bar": int(res["entry_bar"]),
            "exit_bar": exit_b,
            "hour_utc": int(arr["hour_utc"][t]),
            "utc_date": d_t,
            "side": side,
            "outcome": res["outcome"],
            "r_mult": r_m,
            "tactic": res.get("tactic", ""),
            "swap_units": int(res.get("swap_units", 0)),
        })
        t = exit_b + 1

    if not trades:
        return {"n_trades": 0, "skipped": skipped_counts}

    r_arr = np.array([x["r_mult"] for x in trades], dtype=float)
    o_arr = np.array([1 if x["outcome"] == "TP" else (-1 if x["outcome"] in ("SL", "WHIPSAW_DOUBLE") else 0) for x in trades], dtype=np.int8)
    d_arr = np.array([x["utc_date"] for x in trades])
    h_arr = np.array([x["hour_utc"] for x in trades], dtype=np.int8)
    s_arr = np.array([x["side"] for x in trades], dtype=np.int8)

    # Max drawdown in R & longest losing streak
    eq_r = np.cumsum(r_arr)
    peak_r = np.maximum.accumulate(np.concatenate(([0.0], eq_r)))[1:]
    max_dd_r = float(np.max(peak_r - eq_r))
    cur_streak = max_streak = 0
    for rv in r_arr:
        if rv < 0:
            cur_streak += 1
            max_streak = max(max_streak, cur_streak)
        else:
            cur_streak = 0

    st = summarize_r_series(r_arr, o_arr, d_arr, seed=99)
    tac_counts = pd.Series([x["tactic"] for x in trades]).value_counts().to_dict()
    return {
        **st,
        "n_buy": int(np.sum(s_arr == 1)),
        "n_sell": int(np.sum(s_arr == -1)),
        "max_dd_R": round(max_dd_r, 2),
        "max_loss_streak": int(max_streak),
        "overnight_pct": round(float(np.mean([x["swap_units"] > 0 for x in trades]) * 100.0), 2),
        "tactic_counts": {str(k): int(v) for k, v in tac_counts.items()},
        "skipped": skipped_counts,
        "_hour_counts": {int(h): int(np.sum(h_arr == h)) for h in range(24)},
        "_hour_buy_counts": {int(h): int(np.sum((h_arr == h) & (s_arr == 1))) for h in range(24)},
        "_hour_sell_counts": {int(h): int(np.sum((h_arr == h) & (s_arr == -1))) for h in range(24)},
    }


def run_monte_carlo_benchmarks(
    arr: dict,
    mask_valid: np.ndarray,
    r_buy_map: dict[str, np.ndarray],
    r_sell_map: dict[str, np.ndarray],
    real_sig_code: np.ndarray,
    n_iter: int = 2000,
    seed: int = 2026,
) -> dict:
    """Task 5: Exact Hour-of-Day Stratified Monte Carlo Random Entry (B >= 1,000):
      - MC_50_50: exact same total N and exact same UTC hour-of-day counts, 50/50 random BUY/SELL.
      - MC_side_matched: exact same n_buy(hour) and n_sell(hour) per UTC hour (isolates timing vs SELL bias!).
    """
    n = len(arr["close"])
    elig = mask_valid.copy()
    elig[:WARMUP_BARS] = False
    elig[n - 1 :] = False
    hours = arr["hour_utc"]

    real_idx = np.flatnonzero(elig & (real_sig_code != 0))
    real_sides = real_sig_code[real_idx]
    real_hours = hours[real_idx]
    n_total = len(real_idx)

    # Pool of all eligible bars per UTC hour
    hour_pools = [np.flatnonzero(elig & (hours == h)) for h in range(24)]
    h_n_tot = [int(np.sum(real_hours == h)) for h in range(24)]
    h_n_buy = [int(np.sum((real_hours == h) & (real_sides == 1))) for h in range(24)]
    h_n_sell = [int(np.sum((real_hours == h) & (real_sides == -1))) for h in range(24)]

    rng = np.random.default_rng(seed)
    # Pre-sample indices for all B iterations per hour so all 4 cost scenarios share identical draws
    mc50_means = {sc: np.zeros(n_iter, dtype=float) for sc in SCENARIOS}
    mcsm_means = {sc: np.zeros(n_iter, dtype=float) for sc in SCENARIOS}

    for h in range(24):
        pool = hour_pools[h]
        k_tot = h_n_tot[h]
        k_b = h_n_buy[h]
        k_s = h_n_sell[h]
        if k_tot == 0 or len(pool) == 0:
            continue
        # Sample without replacement inside each hour if k_tot <= len(pool), else with replacement
        # Vectorized chunked sampling across n_iter
        # Draw random indices with replacement (exact bootstrap null on hour pool; or shuffle if pool small)
        # Note: since k_tot is ~50-65% of pool, sampling WITHOUT replacement preserves exact finite-population variance!
        # Let's do fast exact sampling WITHOUT replacement per iteration via random permutation or choice!
        # Even faster: for each iteration i, draw k_tot distinct bars from pool (takes ~0.5s total for 2000 iters!)
        pool_len = len(pool)
        # Pre-extract arrays for this hour
        rb_h = {sc: r_buy_map[sc][pool] for sc in SCENARIOS}
        rs_h = {sc: r_sell_map[sc][pool] for sc in SCENARIOS}
        # Generate random indices of shape (n_iter, k_tot) with replacement (clean i.i.d. uniform null matching hour histogram)
        # Wait: let's check replace=False vs replace=True:
        # On HFM pool_len ~2200, k_tot ~1300; on HistData pool_len ~18500, k_tot ~10500.
        # Sampling with replacement is fast (one call rng.integers) and avoids artificial variance collapse when k_tot/pool > 0.5!
        # Wait: actually when k_tot = 60% of pool, sampling WITHOUT replacement shrinks null std by sqrt(1-0.6)=0.63x, making p-values artificially extreme;
        # wait - what about evaluating whether signal beats random subset of same size from same dataset?
        # Let's think: for a permutation / random-subset test of a strategy on a fixed dataset, sampling WITHOUT replacement
        # tests "is this subset of N bars better than a random subset of N bars from the same hours?".
        # Let's check speed: for 24 hours x 2000 iters, argsort of (2000, pool_len) on pool_len=18500 would be slow,
        # whereas for HFM (pool_len=2200) or using chunked choice it's fine, OR with-replacement is instant AND more conservative (wider null CI)!
        # Let's use replacement=True for signal-level (exact uniform hour-matched random entry, conservative) AND check exact without-replacement on live-constrained MC where k_tot << pool_len!
        idx_draw = rng.integers(0, pool_len, size=(n_iter, k_tot))
        side_draw = rng.integers(0, 2, size=(n_iter, k_tot), dtype=np.int8)  # 1=BUY, 0=SELL
        for sc in SCENARIOS:
            r50 = np.where(side_draw == 1, rb_h[sc][idx_draw], rs_h[sc][idx_draw])
            mc50_means[sc] += r50.sum(axis=1)
            # Side-matched: first k_b are BUY, remaining k_s are SELL
            s_sum = rb_h[sc][idx_draw[:, :k_b]].sum(axis=1) + rs_h[sc][idx_draw[:, k_b:]].sum(axis=1)
            mcsm_means[sc] += s_sum

    out = {
        "n_iter": int(n_iter),
        "n_trades_matched": int(n_total),
        "mc_circular_shift": {},
        "mc_daily_sign_flip": {},
        "mc_50_50_iid_diagnostic": {},
        "mc_side_matched_iid_diagnostic": {},
    }

    # Overlap- & autocorrelation-preserving nulls (primary valid inference for clustered M5 signals):
    # (1) Circular Shift: roll signal sequence across eligible bars by random shift k in [288, M-288]
    #     -> preserves exact run-length (~13.4 bars), overlap structure, and BUY/SELL counts!
    # (2) Daily-Block Sign-Flip: flip sign of all signals on each UTC trading day together (+/-1 w.p. 0.5)
    #     -> preserves exact timestamps, exact UTC hour-of-day, exact run-length, and exact intraday overlap!
    elig_all_idx = np.flatnonzero(elig)
    m_elig = len(elig_all_idx)
    sig_elig = real_sig_code[elig_all_idx]
    rng_ac = np.random.default_rng(seed + 999)
    shifts = rng_ac.integers(288, max(289, m_elig - 288), size=n_iter)

    # Pre-group real signal outcomes by UTC day for ultra-fast Daily-Block Sign-Flip
    day_codes, uniq_days = pd.factorize(arr["utc_date"][real_idx], sort=False)
    n_days = len(uniq_days)
    flip_mat = rng_ac.choice(np.array([-1, 1], dtype=np.int8), size=(n_iter, n_days))

    for sc in SCENARIOS:
        rb_e = r_buy_map[sc][elig_all_idx]
        rs_e = r_sell_map[sc][elig_all_idx]
        real_r = np.where(real_sides == 1, r_buy_map[sc][real_idx], r_sell_map[sc][real_idx])
        inv_r = np.where(real_sides == 1, r_sell_map[sc][real_idx], r_buy_map[sc][real_idx])
        real_mean = float(np.mean(real_r))

        # (1) Circular shift null via FFT/direct roll (fast: only m_elig ops? Wait: vectorize via pre-indexed or loop)
        # Direct dot products on bool masks: for 318k bars x 2000 iters, FFT circular cross-correlation is O(M log M) = 0.05s!!
        # Let's verify exactness: sum_t [ I(sig[(t-s)%M]==1)*rb[t] + I(sig[(t-s)%M]==-1)*rs[t] ]
        # Wait: circular correlation of f and g at shift s is ifft(conj(fft(f)) * fft(g))!
        # That computes ALL M shifts EXACTLY in 0.05 seconds! Let's compute exact full circular shift distribution
        # across shifts s in [288, m_elig - 288] (or sampled `shifts`) and assert parity on 5 shifts!
        buy_ind = (sig_elig == 1).astype(float)
        sell_ind = (sig_elig == -1).astype(float)
        corr_b = np.fft.irfft(np.conj(np.fft.rfft(buy_ind)) * np.fft.rfft(rb_e), n=m_elig)
        corr_s = np.fft.irfft(np.conj(np.fft.rfft(sell_ind)) * np.fft.rfft(rs_e), n=m_elig)
        all_shift_means = (corr_b + corr_s) / n_total
        # Verify FFT exact parity against direct np.roll on 3 random shifts
        for s_chk in shifts[:3]:
            sig_r = np.roll(sig_elig, int(s_chk))
            direct_m = float((rb_e[sig_r == 1].sum() + rs_e[sig_r == -1].sum()) / n_total)
            assert abs(all_shift_means[int(s_chk)] - direct_m) < 1e-9, f"FFT shift mismatch at {s_chk}"
        circ_m = all_shift_means[shifts]

        # (2) Daily-Block Sign-Flip null: on day d, if flip==+1 use real_r sum, else use inv_r sum!
        day_real_sum = np.bincount(day_codes, weights=real_r, minlength=n_days)
        day_inv_sum = np.bincount(day_codes, weights=inv_r, minlength=n_days)
        # sum = 0.5*(day_real + day_inv) + 0.5*flip*(day_real - day_inv)
        base_sum = float(0.5 * (day_real_sum.sum() + day_inv_sum.sum()))
        diff_vec = 0.5 * (day_real_sum - day_inv_sum)
        flip_m = (base_sum + flip_mat @ diff_vec) / n_total

        for key, arr_m in (
            ("mc_circular_shift", circ_m),
            ("mc_daily_sign_flip", flip_m),
            ("mc_50_50_iid_diagnostic", mc50_means[sc] / n_total),
            ("mc_side_matched_iid_diagnostic", mcsm_means[sc] / n_total),
        ):
            p_ge = float((np.sum(arr_m >= real_mean) + 1) / (n_iter + 1))
            p_le = float((np.sum(arr_m <= real_mean) + 1) / (n_iter + 1))
            pct = float(np.mean(arr_m < real_mean) * 100.0)
            q = np.percentile(arr_m, [5, 25, 50, 75, 95])
            out[key][sc] = {
                "real_mean_R": round(real_mean, 4),
                "mc_mean_R": round(float(arr_m.mean()), 4),
                "mc_std_R": round(float(arr_m.std(ddof=1)), 4),
                "mc_p5_p50_p95": [round(float(q[0]), 4), round(float(q[2]), 4), round(float(q[4]), 4)],
                "real_percentile": round(pct, 2),
                "emp_pval_greater": round(p_ge, 5),
                "emp_pval_two_sided": round(min(1.0, 2.0 * min(p_ge, p_le)), 5),
            }
    return out


def run_live_mc_benchmark(
    arr: dict,
    mask_valid: np.ndarray,
    r_buy_buruk: np.ndarray,
    r_sell_buruk: np.ndarray,
    r_buy_gross: np.ndarray,
    r_sell_gross: np.ndarray,
    live_gross: dict,
    live_buruk: dict,
    n_iter: int = 1000,
    seed: int = 3030,
) -> dict:
    """Monte Carlo random entry matching EACH scenario's exact live-constrained trade count &
    UTC hour distribution separately (gross matched to live_gross; buruk matched to live_buruk).
    """
    n = len(arr["close"])
    elig = mask_valid.copy()
    elig[:WARMUP_BARS] = False
    elig[n - 1 :] = False
    hours = arr["hour_utc"]
    hour_pools = [np.flatnonzero(elig & (hours == h)) for h in range(24)]

    rng = np.random.default_rng(seed)
    res_out = {
        "n_iter": n_iter,
        "n_trades_matched_gross": int(live_gross["n"]),
        "n_trades_matched_buruk": int(live_buruk["n"]),
        "mc_live_50_50": {},
        "mc_live_side_matched": {},
    }

    for sc_lbl, ref_live, rb_arr, rs_arr in (
        ("gross", live_gross, r_buy_gross, r_sell_gross),
        ("buruk", live_buruk, r_buy_buruk, r_sell_buruk),
    ):
        hc = ref_live["_hour_counts"]
        hbc = ref_live["_hour_buy_counts"]
        n_tot = int(ref_live["n"])
        real_val = float(ref_live["mean_R"])
        for mode_lbl in ("mc_live_50_50", "mc_live_side_matched"):
            arr_m = np.zeros(n_iter, dtype=float)
            for h in range(24):
                pool = hour_pools[h]
                k_tot = hc.get(h, 0)
                k_b = hbc.get(h, 0)
                if k_tot == 0 or len(pool) == 0:
                    continue
                rb_p, rs_p = rb_arr[pool], rs_arr[pool]
                for it in range(n_iter):
                    idx = rng.choice(len(pool), size=min(k_tot, len(pool)), replace=(k_tot > len(pool)))
                    if mode_lbl == "mc_live_50_50":
                        sd = rng.integers(0, 2, size=len(idx))
                        arr_m[it] += np.where(sd == 1, rb_p[idx], rs_p[idx]).sum()
                    else:
                        arr_m[it] += rb_p[idx[:k_b]].sum() + rs_p[idx[k_b:]].sum()
            arr_m /= n_tot
            p_ge = float((np.sum(arr_m >= real_val) + 1) / (n_iter + 1))
            p_le = float((np.sum(arr_m <= real_val) + 1) / (n_iter + 1))
            q = np.percentile(arr_m, [5, 50, 95])
            res_out[mode_lbl][sc_lbl] = {
                "n_matched": n_tot,
                "real_mean_R": round(real_val, 4),
                "mc_mean_R": round(float(arr_m.mean()), 4),
                "mc_std_R": round(float(arr_m.std(ddof=1)), 4),
                "mc_p5_p50_p95": [round(float(q[0]), 4), round(float(q[1]), 4), round(float(q[2]), 4)],
                "real_percentile": round(float(np.mean(arr_m < real_val) * 100.0), 2),
                "emp_pval_greater": round(p_ge, 5),
                "emp_pval_two_sided": round(min(1.0, 2.0 * min(p_ge, p_le)), 5),
            }
    return res_out


def run_dataset_full(
    label: str,
    df: pd.DataFrame,
    cost_json: dict,
    digits: int = 2,
    tactics_step: int = 1,
    is_histdata: bool = False,
) -> dict:
    t0 = time.perf_counter()
    arr = compute_desk_indicators_and_signals(df, digits=digits, verify_n=300)
    cum_swap = precompute_cumulative_swap_units(arr["srv_date_ord"], arr["srv_dow"])
    sc_map: dict[str, dict | None] = {
        "gross": None,
        "normal": build_scenario_arrays(df, cost_json, "normal"),
        "buruk": build_scenario_arrays(df, cost_json, "buruk"),
        "sangat_buruk": build_scenario_arrays(df, cost_json, "sangat_buruk"),
    }

    tactics_parity = verify_tactics_parity(df, arr, sc_map["buruk"], digits=digits, n_check=200)
    print(f"[{label}] tactics parity PASSED: {tactics_parity}")

    n = len(df)
    valid_all = np.ones(n, dtype=bool)
    valid_all[:WARMUP_BARS] = False
    valid_all[n - 1 :] = False

    # Precompute Market SL/TP 1.5x ATR / 2.0R (288-bar cap)
    r_buy_map, r_sell_map, out_buy_map, out_sell_map, eb_buy_map, eb_sell_map = {}, {}, {}, {}, {}, {}
    for sc_name, sc_cfg in sc_map.items():
        rb, ob, ebb = simulate_market_batch(arr, 1, 1.5, 2.0, sc_cfg, cum_swap, WARMUP_BARS, MAX_HOLD_BARS)
        rs, os_, ebs = simulate_market_batch(arr, -1, 1.5, 2.0, sc_cfg, cum_swap, WARMUP_BARS, MAX_HOLD_BARS)
        r_buy_map[sc_name], r_sell_map[sc_name] = rb, rs
        out_buy_map[sc_name], out_sell_map[sc_name] = ob, os_
        eb_buy_map[sc_name], eb_sell_map[sc_name] = ebb, ebs

    # Also 48-bar scorecard horizon sensitivity (buruk & gross)
    rb48_g, ob48_g, _ = simulate_market_batch(arr, 1, 1.5, 2.0, None, cum_swap, WARMUP_BARS, 48)
    rs48_g, os48_g, _ = simulate_market_batch(arr, -1, 1.5, 2.0, None, cum_swap, WARMUP_BARS, 48)
    rb48_b, ob48_b, _ = simulate_market_batch(arr, 1, 1.5, 2.0, sc_map["buruk"], cum_swap, WARMUP_BARS, 48)
    rs48_b, os48_b, _ = simulate_market_batch(arr, -1, 1.5, 2.0, sc_map["buruk"], cum_swap, WARMUP_BARS, 48)

    act = arr["action"]
    dates = arr["utc_date"]
    sig_idx = np.flatnonzero(valid_all & (act != 0))
    sig_sides = act[sig_idx]

    # Horizon 48-bar sensitivity check
    r48_g = np.where(sig_sides == 1, rb48_g[sig_idx], rs48_g[sig_idx])
    o48_g = np.where(sig_sides == 1, ob48_g[sig_idx], os48_g[sig_idx])
    r48_b = np.where(sig_sides == 1, rb48_b[sig_idx], rs48_b[sig_idx])
    o48_b = np.where(sig_sides == 1, ob48_b[sig_idx], os48_b[sig_idx])
    horizon48_check = {
        "gross": summarize_r_series(r48_g, o48_g, dates[sig_idx]),
        "buruk": summarize_r_series(r48_b, o48_b, dates[sig_idx]),
    }

    # Overall & Benchmarks (Always BUY, Always SELL, Inverted Signal)
    overall_bench = {}
    for b_name, b_code in (
        ("quant_ALL", act),
        ("quant_BUY", np.where(act == 1, 1, 0).astype(np.int8)),
        ("quant_SELL", np.where(act == -1, -1, 0).astype(np.int8)),
        ("quant_SELL_bear3_only", np.where((act == -1) & (arr["bear_pts"] >= 3) & (np.round(arr["rsi14"], 2) <= 76), -1, 0).astype(np.int8)),
        ("quant_SELL_rsi76_override", np.where((act == -1) & (np.round(arr["rsi14"], 2) > 76), -1, 0).astype(np.int8)),
        ("inverted_ALL", (-act).astype(np.int8)),
        ("always_BUY_all_bars", np.ones(n, dtype=np.int8)),
        ("always_SELL_all_bars", -np.ones(n, dtype=np.int8)),
        ("always_BUY_on_signal_bars", np.where(act != 0, 1, 0).astype(np.int8)),
        ("always_SELL_on_signal_bars", np.where(act != 0, -1, 0).astype(np.int8)),
    ):
        idx = np.flatnonzero(valid_all & (b_code != 0))
        sd = b_code[idx]
        d_s = dates[idx]
        overall_bench[b_name] = {
            sc: summarize_r_series(
                np.where(sd == 1, r_buy_map[sc][idx], r_sell_map[sc][idx]),
                np.where(sd == 1, out_buy_map[sc][idx], out_sell_map[sc][idx]),
                d_s,
            )
            for sc in SCENARIOS
        }

    # Breakdowns
    sess_order = ["asia_session", "london_core", "london_ny_overlap", "ny_afternoon", "rollover_dead"]
    by_session = breakdown_by_group(act, arr["session_dst"], valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, dates, sess_order)
    by_year = breakdown_by_group(act, arr["year_utc"], valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, dates)

    # Trend vs Ranging: (1) ADX14 >= 25 vs < 25; (2) Strict SMA stack alignment vs Chop
    adx_grp = np.where(arr["adx14"] >= 25.0, "trending_ADX_ge25", "ranging_ADX_lt25")
    by_adx_regime = breakdown_by_group(act, adx_grp, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, dates, ["trending_ADX_ge25", "ranging_ADX_lt25"])

    c_r, s20_r, s50_r, s200_r = arr["close"], arr["sma20"], arr["sma50"], arr["sma200"]
    bull_stack = (c_r > s20_r) & (s20_r > s50_r) & (s50_r > s200_r)
    bear_stack = (c_r < s20_r) & (s20_r < s50_r) & (s50_r < s200_r)
    sma_grp = np.where(bull_stack | bear_stack, "trend_SMA_stacked", "ranging_SMA_mixed")
    by_sma_regime = breakdown_by_group(act, sma_grp, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, dates, ["trend_SMA_stacked", "ranging_SMA_mixed"])

    # Volatility quartiles: ATR% (price-level invariant across 2020-2026)
    ap_elig = arr["atr_pct"][valid_all]
    q_ap = np.nanpercentile(ap_elig, [25, 50, 75])
    ap_lbl = np.where(arr["atr_pct"] <= q_ap[0], "Q1_low_vol", np.where(arr["atr_pct"] <= q_ap[1], "Q2_med_low", np.where(arr["atr_pct"] <= q_ap[2], "Q3_med_high", "Q4_high_vol")))
    by_vol_atr_pct = breakdown_by_group(act, ap_lbl, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, dates, ["Q1_low_vol", "Q2_med_low", "Q3_med_high", "Q4_high_vol"])

    by_vol_atr_usd = None
    q_au = None
    if not is_histdata:
        au_elig = arr["atr14"][valid_all]
        q_au = np.nanpercentile(au_elig, [25, 50, 75])
        au_lbl = np.where(arr["atr14"] <= q_au[0], "Q1_low_atr_usd", np.where(arr["atr14"] <= q_au[1], "Q2_med_low", np.where(arr["atr14"] <= q_au[2], "Q3_med_high", "Q4_high_atr_usd")))
        by_vol_atr_usd = breakdown_by_group(act, au_lbl, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, dates, ["Q1_low_atr_usd", "Q2_med_low", "Q3_med_high", "Q4_high_atr_usd"])

    # Direction x Session
    dir_sess = np.array([f"{'BUY' if a == 1 else 'SELL'}|{s}" for a, s in zip(act, arr["session_dst"])], dtype=object)
    by_dir_session = breakdown_by_group(act, dir_sess, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, dates)

    # Direction x Year
    dir_year = np.array([f"{'BUY' if a == 1 else 'SELL'}|{y}" for a, y in zip(act, arr["year_utc"])], dtype=object)
    by_dir_year = breakdown_by_group(act, dir_year, valid_all, r_buy_map, r_sell_map, out_buy_map, out_sell_map, dates)

    # Original tactics_rl.build_tactical_plan evaluation
    tactics_eval = eval_original_tactics(arr, valid_all, sc_map, cum_swap, digits=digits, sample_step=tactics_step)

    # Live-constrained sequential simulations
    live_sims = {}
    for sim_key, s_code, m_name, halt_r in (
        ("quant_fixed_1p5atr_2r_halt3pct", act, "fixed_market", 2.0),
        ("quant_fixed_1p5atr_2r_nohalt", act, "fixed_market", None),
        ("quant_tactics_router_ivt_halt3pct", act, "tactical_router", 2.0),
        ("quant_tactics_router_consSL_halt3pct", act, "tactical_router_cons_sl", 2.0),
        ("inverted_fixed_1p5atr_2r_halt3pct", (-act).astype(np.int8), "fixed_market", 2.0),
        ("always_BUY_live_halt3pct", np.ones(n, dtype=np.int8), "fixed_market", 2.0),
        ("always_SELL_live_halt3pct", -np.ones(n, dtype=np.int8), "fixed_market", 2.0),
    ):
        live_sims[sim_key] = {}
        for sc_name in SCENARIOS:
            res_l = simulate_live_constrained(arr, s_code, valid_all, sc_map[sc_name], cum_swap, mode=m_name, digits=digits, daily_loss_halt_r=halt_r)
            live_sims[sim_key][sc_name] = res_l

    # Monte Carlo benchmarks (B=2,000 signal-level + B=1,000 live-constrained)
    mc_signal = run_monte_carlo_benchmarks(arr, valid_all, r_buy_map, r_sell_map, act, n_iter=2000, seed=2026)

    # Live-constrained MC matching EACH scenario's exact live trade count & UTC hour distribution
    mc_live = run_live_mc_benchmark(
        arr, valid_all,
        r_buy_map["buruk"], r_sell_map["buruk"],
        r_buy_map["gross"], r_sell_map["gross"],
        live_sims["quant_fixed_1p5atr_2r_halt3pct"]["gross"],
        live_sims["quant_fixed_1p5atr_2r_halt3pct"]["buruk"],
        n_iter=1000, seed=3030,
    )

    # Strip internal helper keys from live_sims before JSON dump
    for sim_key in live_sims:
        for sc_name in SCENARIOS:
            for k_drop in ("_hour_counts", "_hour_buy_counts", "_hour_sell_counts"):
                live_sims[sim_key][sc_name].pop(k_drop, None)

    out = {
        "dataset": label,
        "tactics_parity_check": tactics_parity,
        "horizon48_sensitivity": horizon48_check,
        "overall_and_benchmarks": overall_bench,
        "by_session": by_session,
        "by_year": by_year,
        "by_adx_regime": by_adx_regime,
        "by_sma_regime": by_sma_regime,
        "by_vol_atr_pct": {"cutoffs_pct": [round(float(x), 4) for x in q_ap], "groups": by_vol_atr_pct},
        "by_vol_atr_usd": ({"cutoffs_usd": [round(float(x), 4) for x in q_au], "groups": by_vol_atr_usd} if by_vol_atr_usd else None),
        "by_dir_session": by_dir_session,
        "by_dir_year": by_dir_year,
        "tactics_rl_original": tactics_eval,
        "live_constrained_sims": live_sims,
        "monte_carlo_signal_level": mc_signal,
        "monte_carlo_live_constrained": mc_live,
    }

    if is_histdata:
        valid_ex_drop = valid_all & (~arr["in_2023_dropout"])
        valid_ex_2023 = valid_all & (arr["year_utc"] != 2023)
        # Check live-constrained & signal-level sensitivity excluding Feb-Jul 2023 & all 2023
        live_ex_drop = {}
        for sc_name in SCENARIOS:
            r_ed = simulate_live_constrained(arr, act, valid_ex_drop, sc_map[sc_name], cum_swap, mode="fixed_market", digits=digits, daily_loss_halt_r=2.0)
            for k_drop in ("_hour_counts", "_hour_buy_counts", "_hour_sell_counts"):
                r_ed.pop(k_drop, None)
            live_ex_drop[sc_name] = r_ed
        # Also test ATR-proportional cost scaling sensitivity for HistData 2020-2026:
        # In 2020-2024 gold was $1,550-$2,600 (ATR ~$1.5-$2.5) and HFM spread was 19-27 pts (Fase 2 Table 1.2).
        # Compute per-year median ATR14 so reader sees exact cost-to-ATR ratio in each year!
        yr_atr_med = {}
        for y in sorted(pd.unique(arr["year_utc"][valid_all]).tolist()):
            m_y = valid_all & (arr["year_utc"] == y)
            yr_atr_med[str(y)] = {
                "n_bars": int(m_y.sum()),
                "median_close_usd": round(float(np.median(arr["close"][m_y])), 2),
                "median_atr14_usd": round(float(np.median(arr["atr14"][m_y])), 3),
                "median_atr_pct": round(float(np.median(arr["atr_pct"][m_y])), 4),
            }
        mc_ex_drop = run_monte_carlo_benchmarks(arr, valid_ex_drop, r_buy_map, r_sell_map, act, n_iter=2000, seed=2027)
        out["histdata_2023_sensitivity"] = {
            "year_price_atr_context": yr_atr_med,
            "live_quant_ex_feb_jul_2023": live_ex_drop,
            "mc_signal_ex_feb_jul_2023": mc_ex_drop,
            "signal_quant_ex_all_2023": {
                sc: summarize_r_series(
                    np.where(act[valid_ex_2023 & (act != 0)] == 1, r_buy_map[sc][valid_ex_2023 & (act != 0)], r_sell_map[sc][valid_ex_2023 & (act != 0)]),
                    np.where(act[valid_ex_2023 & (act != 0)] == 1, out_buy_map[sc][valid_ex_2023 & (act != 0)], out_sell_map[sc][valid_ex_2023 & (act != 0)]),
                    dates[valid_ex_2023 & (act != 0)],
                )
                for sc in SCENARIOS
            },
        }

    print(f"[{label}] full SL/TP + tactics + live + MC finished in {time.perf_counter() - t0:.2f}s")
    return out


def main() -> None:
    cost_json = load_cost_scenarios()
    df_hfm = load_hfm_pre_holdout()
    df_ext = load_histdata_pre_holdout()

    # On HFM (54,277 bars), evaluate build_tactical_plan on EVERY single signal bar (step=1).
    # On HistData (445,166 bars, ~280k signal bars), evaluate build_tactical_plan on every 4th signal bar (~70,000 signal bars!)
    # for forced tactics while live-constrained sequential sim evaluates EVERY bar causally (step=1)!
    out = {
        "hfm_pre_holdout": run_dataset_full("HFM_M5_pre_holdout", df_hfm, cost_json, digits=2, tactics_step=1, is_histdata=False),
        "histdata_6y_pre_holdout": run_dataset_full("HistData_6y_pre_holdout", df_ext, cost_json, digits=2, tactics_step=4, is_histdata=True),
    }

    (OUT_DIR / "02_sltp_tactics_mc.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    # Export clean flat CSV of breakdowns for audit
    rows = []
    for ds_key, ds_obj in out.items():
        for dim_name in ("by_session", "by_year", "by_adx_regime", "by_sma_regime", "by_dir_session"):
            for grp, gobj in ds_obj[dim_name].items():
                for sc in SCENARIOS:
                    m = gobj[sc]
                    rows.append({
                        "dataset": ds_key, "dimension": dim_name, "group": grp, "scenario": sc,
                        "n": m["n"], "wr_pct": m["wr_pct"], "mean_R": m["mean_R"], "pf": m["pf"],
                        "ci95_lo": m["ci95_R"][0], "ci95_hi": m["ci95_R"][1], "hac_tstat": m["hac_tstat"],
                    })
    pd.DataFrame(rows).to_csv(OUT_DIR / "sltp_breakdowns.csv", index=False)
    print("Saved 02_sltp_tactics_mc.json and sltp_breakdowns.csv")


if __name__ == "__main__":
    main()
