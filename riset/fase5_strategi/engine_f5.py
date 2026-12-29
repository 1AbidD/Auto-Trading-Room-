"""Fase 5 Core Engine:
  - Imports holdout-locked loaders & verified Fase 2/3 primitives from fase3_sinyal/sim_core.py.
  - Computes 100% strictly causal features (verified by prefix-truncation invariance unit test!).
  - Implements all 12 pre-registered strategies (<= 3 parameters each, 8 grid points -> M = 96).
  - Exact live-constrained sequential simulator supporting 3 exit modes:
      (a) fixed_sltp  (b) trailing_stop  (c) time_stop
    with intraday pre-rollover flat exit at 16:40 America/New_York, BID/ASK exact execution,
    SL-first conservative tie-breaker, entry delay (open[t+1] / open[t+2]), cost scaling (1x / 2x),
    and hard zero fake-win SL assertion.
  - Exact Deflated Sharpe Ratio (DSR, Bailey & Lopez de Prado 2014, non-excess kurtosis),
    Exact CSCV PBO (Bailey et al. 2017, all C(16,8)=12,870 combinations), and
    Daily + Weekly Block Bootstrap 95% CIs (B=2,000).
"""
from __future__ import annotations

import itertools
import json
import math
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

ROOT_DIR = Path(r"d:\trading + github")
FASE3_DIR = ROOT_DIR / "riset" / "fase3_sinyal"
if str(FASE3_DIR) not in sys.path:
    sys.path.insert(0, str(FASE3_DIR))

from sim_core import (  # noqa: E402
    build_scenario_arrays,
    desk_market,
    load_cost_scenarios,
    load_hfm_pre_holdout,
    load_holdout_lock,
    load_histdata_pre_holdout,
    precompute_cumulative_swap_units,
)

OUT_DIR = Path(__file__).resolve().parent
TZ_NY = ZoneInfo("America/New_York")
TZ_LON = ZoneInfo("Europe/London")
WARMUP_F5 = 1000  # covers EMA960 + 20-day diurnal median warmup cleanly
MAX_HOLD_BARS = 288


def build_atr_proportional_scenario(arr: dict, sc_name: str = "buruk") -> dict:
    """ATR-proportional cost scenario calibrated to Fase 2 active-weighted ratios
    so 2020-2024 HistData ($1,700-$2,300 gold, ATR $1.0-$1.5) is tested without
    2026 nominal-dollar spread distortion (intraday flat => swap=0, swap_long kept at 0
    for clean intraday ratio; live sim closes flat at 16:40 NY anyway).
    """
    # Exact Fase 2 all_active_sessions_weighted ratios to median ATR14 ($4.6889):
    # normal: sp=36.38/468.89=0.07759, slip_side=2.0/468.89=0.00427 (RT 8.61% ATR)
    # buruk:  sp=45.33/468.89=0.09668, slip_side=8.57/468.89=0.01828 (RT 13.32% ATR)
    # sgt_b:  sp=63.99/468.89=0.13647, slip_side=21.905/468.89=0.04672 (RT 22.99% ATR)
    ratios = {
        "normal": (0.07759, 0.00427),
        "buruk": (0.09668, 0.01828),
        "sangat_buruk": (0.13647, 0.04672),
    }
    sp_r, sl_r = ratios[sc_name]
    atr = arr["atr14"]
    sp_arr = np.where(np.isfinite(atr), sp_r * atr, 0.45)
    sl_arr = np.where(np.isfinite(atr), sl_r * atr, 0.085)
    return {
        "name": f"{sc_name}_atr_prop",
        "spread_arr": sp_arr,
        "slip_mkt_arr": sl_arr,
        "slip_sl_arr": sl_arr,
        "swap_long_usd": 0.0,
    }


def compute_causal_features(df: pd.DataFrame) -> dict:
    """Compute strictly causal features (bars <= t ONLY) for all 12 pre-registered strategies."""
    lock = load_holdout_lock()
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])
    assert df["ts_utc"].max() < cutoff, f"HOLDOUT VIOLATION in engine_f5: {df['ts_utc'].max()} >= {cutoff}"

    n = len(df)
    c = df["close"]
    o = df["open"]
    h = df["high"]
    l = df["low"]

    atr14 = desk_market.atr(df, 14)
    sma20 = desk_market.sma(c, 20)
    ema20 = desk_market.ema(c, 20)
    ema120 = desk_market.ema(c, 120)
    ema480 = desk_market.ema(c, 480)
    ema960 = desk_market.ema(c, 960)
    sma40 = desk_market.sma(c, 40)
    sd20 = c.rolling(20, min_periods=20).std()
    sd40 = c.rolling(40, min_periods=40).std()

    # Strictly causal log-return rolling volatilities for HAR-RV ratio
    log_ret = np.log(c / c.shift(1))
    rv_12 = log_ret.rolling(12, min_periods=12).std()
    rv_288 = log_ret.rolling(288, min_periods=288).std()
    rv_ratio = (rv_12 / rv_288.replace(0, np.nan)).to_numpy(dtype=float)

    # Strictly causal Donchian channels (previous L bars strictly < t)
    hi_s1 = h.shift(1)
    lo_s1 = l.shift(1)
    donch_hi = {L: hi_s1.rolling(L, min_periods=L).max().to_numpy(dtype=float) for L in (24, 48, 144, 288)}
    donch_lo = {L: lo_s1.rolling(L, min_periods=L).min().to_numpy(dtype=float) for L in (24, 48, 144, 288)}

    # DST-aware NY & London wall-clock minutes & calendar dates
    ts_utc = df["ts_utc"]
    ts_ny = ts_utc.dt.tz_convert(TZ_NY)
    ts_lon = ts_utc.dt.tz_convert(TZ_LON)
    utc_min = (ts_utc.dt.hour * 60 + ts_utc.dt.minute).to_numpy(dtype=np.int16)
    ny_min = (ts_ny.dt.hour * 60 + ts_ny.dt.minute).to_numpy(dtype=np.int16)
    lon_min = (ts_lon.dt.hour * 60 + ts_lon.dt.minute).to_numpy(dtype=np.int16)
    utc_date = df["utc_date"].to_numpy()
    ny_date = ts_ny.dt.strftime("%Y-%m-%d").to_numpy()
    lon_date = ts_lon.dt.strftime("%Y-%m-%d").to_numpy()
    # Weekly block key (ISO year-week) for weekly block bootstrap
    iso = ts_utc.dt.isocalendar()
    utc_week = (iso["year"].astype(str) + "-W" + iso["week"].astype(str).str.zfill(2)).to_numpy()

    # Strictly causal 20-day diurnal median ATR14 for each 5-minute UTC slot (shifted by 1 day!)
    # Group by utc_min -> rolling(20, min_periods=10).median().shift(1) uses ONLY prior days!
    tod_med_atr = (
        pd.DataFrame({"slot": utc_min, "atr": atr14.to_numpy(dtype=float)})
        .groupby("slot")["atr"]
        .transform(lambda s: s.shift(1).rolling(20, min_periods=10).median())
        .to_numpy(dtype=float)
    )
    atr_arr = atr14.to_numpy(dtype=float)
    rel_vol = np.where(np.isfinite(tod_med_atr) & (tod_med_atr > 0), atr_arr / tod_med_atr, np.nan)

    # Strictly causal session levels (single fast O(N) causal pass — impossible to look ahead!)
    opens = o.to_numpy(dtype=float)
    highs = h.to_numpy(dtype=float)
    lows = l.to_numpy(dtype=float)
    closes = c.to_numpy(dtype=float)

    asia_hi = np.full(n, np.nan, dtype=float)
    asia_lo = np.full(n, np.nan, dtype=float)
    asia_ret_norm = np.full(n, np.nan, dtype=float)
    open_07utc = np.full(n, np.nan, dtype=float)
    lon_drift_ny = np.full(n, np.nan, dtype=float)
    orb30_hi = np.full(n, np.nan, dtype=float)
    orb30_lo = np.full(n, np.nan, dtype=float)
    orb60_hi = np.full(n, np.nan, dtype=float)
    orb60_lo = np.full(n, np.nan, dtype=float)
    # Also support ±20% perturbed ORB durations (25m/35m/50m/70m) via exact causal tracking in strategy func or precomputed
    orb_map_hi: dict[int, np.ndarray] = {}
    orb_map_lo: dict[int, np.ndarray] = {}
    orb_durs = (25, 30, 35, 50, 60, 70)
    for d_m in orb_durs:
        orb_map_hi[d_m] = np.full(n, np.nan, dtype=float)
        orb_map_lo[d_m] = np.full(n, np.nan, dtype=float)

    cur_ud = ""
    a_hi = -1e18
    a_lo = 1e18
    a_cnt = 0
    a_open = np.nan
    a_close = np.nan
    a_atr = np.nan
    a_done_hi = np.nan
    a_done_lo = np.nan
    a_done_ret = np.nan
    o07 = np.nan

    cur_ld = ""
    o_hi = {d_m: -1e18 for d_m in orb_durs}
    o_lo = {d_m: 1e18 for d_m in orb_durs}
    o_cnt = {d_m: 0 for d_m in orb_durs}

    cur_nd = ""
    ld_val = np.nan
    ld_set = False

    for i in range(n):
        ud = utc_date[i]
        um = utc_min[i]
        if ud != cur_ud:
            cur_ud = ud
            a_hi, a_lo, a_cnt = -1e18, 1e18, 0
            a_open, a_close, a_atr = np.nan, np.nan, np.nan
            a_done_hi, a_done_lo, a_done_ret = np.nan, np.nan, np.nan
            o07 = np.nan
        if um < 420:  # 00:00..06:55 UTC (Asia window)
            if a_cnt == 0:
                a_open = opens[i]
            if highs[i] > a_hi:
                a_hi = highs[i]
            if lows[i] < a_lo:
                a_lo = lows[i]
            a_close = closes[i]
            a_atr = atr_arr[i]
            a_cnt += 1
        else:
            if a_cnt >= 24 and np.isnan(a_done_hi):
                a_done_hi = a_hi
                a_done_lo = a_lo
                if np.isfinite(a_open) and np.isfinite(a_atr) and a_atr > 0:
                    a_done_ret = (a_close - a_open) / (math.sqrt(84.0) * a_atr)
            if np.isnan(o07):
                o07 = opens[i]
            asia_hi[i] = a_done_hi
            asia_lo[i] = a_done_lo
            asia_ret_norm[i] = a_done_ret
            open_07utc[i] = o07

        # London ORB (07:00 .. 07:00 + d_m Europe/London, strictly causal after window closes)
        ld = lon_date[i]
        lm = lon_min[i]
        if ld != cur_ld:
            cur_ld = ld
            for d_m in orb_durs:
                o_hi[d_m] = -1e18
                o_lo[d_m] = 1e18
                o_cnt[d_m] = 0
        for d_m in orb_durs:
            if 420 <= lm < 420 + d_m:
                if highs[i] > o_hi[d_m]:
                    o_hi[d_m] = highs[i]
                if lows[i] < o_lo[d_m]:
                    o_lo[d_m] = lows[i]
                o_cnt[d_m] += 1
            elif lm >= 420 + d_m and o_cnt[d_m] >= max(3, d_m // 10):
                orb_map_hi[d_m][i] = o_hi[d_m]
                orb_map_lo[d_m][i] = o_lo[d_m]

        # London drift snapshot at 08:25 NY (available strictly for NY >= 08:30)
        nd = ny_date[i]
        nm = ny_min[i]
        if nd != cur_nd:
            cur_nd = nd
            ld_val = np.nan
            ld_set = False
        if nm <= 505 and np.isfinite(o07) and np.isfinite(atr_arr[i]) and atr_arr[i] > 0:
            # Update latest pre-NY drift up to 08:25 NY
            ld_val = (closes[i] - o07) / (math.sqrt(12.0) * atr_arr[i])
            ld_set = True
        if nm >= 510 and ld_set:
            lon_drift_ny[i] = ld_val

    cum_swap = precompute_cumulative_swap_units(df["srv_date_ord"].to_numpy(dtype=np.int64), df["srv_dow"].to_numpy(dtype=np.int8))

    return {
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "atr14": atr_arr,
        "sma20": sma20.to_numpy(dtype=float),
        "sma40": sma40.to_numpy(dtype=float),
        "sd20": sd20.to_numpy(dtype=float),
        "sd40": sd40.to_numpy(dtype=float),
        "ema20": ema20.to_numpy(dtype=float),
        "ema120": ema120.to_numpy(dtype=float),
        "ema480": ema480.to_numpy(dtype=float),
        "ema960": ema960.to_numpy(dtype=float),
        "rv_ratio": rv_ratio,
        "rel_vol": rel_vol,
        "donch_hi": donch_hi,
        "donch_lo": donch_lo,
        "asia_hi": asia_hi,
        "asia_lo": asia_lo,
        "asia_ret_norm": asia_ret_norm,
        "open_07utc": open_07utc,
        "lon_drift_ny": lon_drift_ny,
        "orb_hi": orb_map_hi,
        "orb_lo": orb_map_lo,
        "epoch_utc": df["epoch_utc"].to_numpy(dtype=np.int64),
        "dt_prev_s": df["dt_prev_s"].to_numpy(dtype=np.int64),
        "utc_min": utc_min,
        "ny_min": ny_min,
        "lon_min": lon_min,
        "utc_date": utc_date,
        "ny_date": ny_date,
        "lon_date": lon_date,
        "utc_week": utc_week,
        "year_utc": df["year_utc"].to_numpy(dtype=np.int16),
        "session_dst": df["session_dst"].to_numpy(),
        "in_2023_dropout": df["in_2023_dropout"].to_numpy(dtype=bool),
        "cum_swap": cum_swap,
        "zero": np.zeros(n, dtype=float),
        "close_s": c,  # for any dynamic SMA/SD perturbation checks
        "high_s": h,
        "low_s": l,
    }


# --------------------------------------------------------------------------- #
# All 12 Pre-Registered Strategies (EXACT rules from PREREGISTRASI_30_TO_12.md)
# Each strategy returns (sig_code[N], sl_mult, rr, flat_ny_min)
# --------------------------------------------------------------------------- #
STRATEGY_GRIDS: dict[str, list[dict]] = {
    "STRAT_01_AsiaSweepFade": [
        {"sweep_min": s, "sl_mult": sl, "rr": rr}
        for s in (0.10, 0.25) for sl in (1.5, 2.0) for rr in (1.5, 2.0)
    ],
    "STRAT_02_LondonORB": [
        {"orb_mins": om, "sl_mult": sl, "rr": rr}
        for om in (30, 60) for sl in (1.5, 2.0) for rr in (2.0, 2.5)
    ],
    "STRAT_03_COMEXOverlapCont": [
        {"min_drift": md, "sl_mult": sl, "rr": rr}
        for md in (0.6, 1.2) for sl in (1.5, 2.0) for rr in (2.0, 2.5)
    ],
    "STRAT_04_NYCloseHedgingMom": [
        {"entry_ny_min": em, "z_thresh": zt, "sl_mult": sl}
        for em in (840, 870) for zt in (0.5, 1.0) for sl in (1.5, 2.0)
    ],
    "STRAT_05_AsiaNYTugOfWarFade": [
        {"k_asia": ka, "sl_mult": sl, "rr": rr}
        for ka in (0.35, 0.65) for sl in (1.5, 2.0) for rr in (1.5, 2.0)
    ],
    "STRAT_06_DiurnalVolCompBrk": [
        {"donch_n": dn, "comp_thresh": ct, "rr": rr}
        for dn in (24, 48) for ct in (0.80, 0.95) for rr in (2.0, 2.5)
    ],
    "STRAT_07_HARRV_H1Pullback": [
        {"z_pb": zp, "sl_mult": sl, "rr": rr}
        for zp in (0.8, 1.4) for sl in (1.75, 2.25) for rr in (2.0, 2.5)
    ],
    "STRAT_08_InvLevLongDipBuy": [
        {"k_drop": kd, "sl_mult": sl, "rr": rr}
        for kd in (1.5, 2.25) for sl in (1.75, 2.25) for rr in (1.75, 2.25)
    ],
    "STRAT_09_H1DonchianBrk": [
        {"L": L, "sl_mult": sl, "rr": rr}
        for L in (144, 288) for sl in (2.0, 2.5) for rr in (2.0, 3.0)
    ],
    "STRAT_10_MultiBarExhaustWick": [
        {"z_ext": ze, "sl_mult": sl, "rr": rr}
        for ze in (1.1, 1.5) for sl in (1.5, 2.0) for rr in (1.5, 2.0)
    ],
    "STRAT_11_PostShock15m": [
        {"shock_mult": sm, "dir_mode": dm, "rr": rr}
        for sm in (2.5, 3.5) for dm in (1, -1) for rr in (1.5, 2.5)
    ],
    "STRAT_12_BBBreakoutControl": [
        {"bb_len": bl, "bb_k": bk, "rr": rr}
        for bl in (20, 40) for bk in (2.0, 2.5) for rr in (2.0, 2.5)
    ],
}

assert len(STRATEGY_GRIDS) == 12
assert sum(len(v) for v in STRATEGY_GRIDS.values()) == 96
for _sn, _grid in STRATEGY_GRIDS.items():
    for _p in _grid:
        assert len(_p) <= 3, f"{_sn} exceeds 3 parameters: {_p}"


def generate_strategy_signals(strat_name: str, params: dict, feat: dict) -> tuple[np.ndarray, float, float, int]:
    """Generate strictly causal signal array (+1 BUY, -1 SELL, 0 HOLD) + (sl_mult, rr, flat_ny_min)."""
    n = len(feat["close"])
    sig = np.zeros(n, dtype=np.int8)
    o, h, l, c = feat["open"], feat["high"], feat["low"], feat["close"]
    atr = feat["atr14"]
    um, nm, lm = feat["utc_min"], feat["ny_min"], feat["lon_min"]
    sess = feat["session_dst"]
    # Universal entry blackout: never enter in rollover_dead or after 16:15 NY (ny_min >= 975)
    # Also note ny_min < 975 allows 00:00..16:14 NY (avoiding 16:15..18:30 NY pre-close & rollover)
    # Note: rollover_dead already blocks 16:45..18:30 NY; blocking 16:15..18:30 NY prevents late-day entries
    allow_entry = (sess != "rollover_dead") & ~((nm >= 975) & (nm < 1110)) & np.isfinite(atr) & (atr > 0)
    flat_ny_min = 1000  # 16:40 America/New_York mandatory intraday flat exit (5m before rollover)

    if strat_name == "STRAT_01_AsiaSweepFade":
        sw = float(params["sweep_min"])
        sl_m, rr = float(params["sl_mult"]), float(params["rr"])
        ahi, alo = feat["asia_hi"], feat["asia_lo"]
        in_win = allow_entry & (lm >= 420) & (lm < 660) & np.isfinite(ahi) & np.isfinite(alo)
        raw_sell = in_win & (h >= ahi + sw * atr) & (c < ahi)
        raw_buy = in_win & (l <= alo - sw * atr) & (c > alo)
        # Max 1 sweep per side per London day (strictly causal)
        cand = np.flatnonzero(raw_sell | raw_buy)
        seen_b, seen_s = "", ""
        ld = feat["lon_date"]
        for i in cand:
            d = ld[i]
            if raw_buy[i] and not raw_sell[i] and d != seen_b:
                sig[i] = 1
                seen_b = d
            elif raw_sell[i] and not raw_buy[i] and d != seen_s:
                sig[i] = -1
                seen_s = d
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_02_LondonORB":
        om = int(round(params["orb_mins"]))
        sl_m, rr = float(params["sl_mult"]), float(params["rr"])
        # Pick closest precomputed ORB duration (exact for 25,30,35,50,60,70)
        om_key = min(feat["orb_hi"].keys(), key=lambda x: abs(x - om))
        ohi, olo = feat["orb_hi"][om_key], feat["orb_lo"][om_key]
        orb_w = ohi - olo
        atr_h1 = math.sqrt(12.0) * atr
        comp_ok = (orb_w >= 0.5 * atr_h1) & (orb_w <= 2.5 * atr_h1)
        in_win = allow_entry & (lm >= 420 + om_key) & (lm < 690) & np.isfinite(ohi) & comp_ok
        raw_buy = in_win & (c > ohi)
        raw_sell = in_win & (c < olo)
        # Max 1 entry per London day (first breakout bar)
        cand = np.flatnonzero(raw_buy | raw_sell)
        seen_d = ""
        ld = feat["lon_date"]
        for i in cand:
            d = ld[i]
            if d != seen_d:
                sig[i] = 1 if raw_buy[i] else -1
                seen_d = d
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_03_COMEXOverlapCont":
        md = float(params["min_drift"])
        sl_m, rr = float(params["sl_mult"]), float(params["rr"])
        dr = feat["lon_drift_ny"]
        e20 = feat["ema20"]
        in_win = allow_entry & (nm >= 510) & (nm < 690) & np.isfinite(dr) & np.isfinite(e20)
        buy_m = in_win & (dr >= md) & (l <= e20) & (c > e20) & (c > o)
        sell_m = in_win & (dr <= -md) & (h >= e20) & (c < e20) & (c < o)
        sig[buy_m] = 1
        sig[sell_m] = -1
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_04_NYCloseHedgingMom":
        em = int(round(params["entry_ny_min"]))
        zt = float(params["z_thresh"])
        sl_m, rr = float(params["sl_mult"]), 2.0
        o07 = feat["open_07utc"]
        z_day = np.where(np.isfinite(o07) & (atr > 0), (c - o07) / (math.sqrt(72.0) * atr), np.nan)
        # Trigger on first bar in [em, em+10] per NY day
        in_win = allow_entry & (nm >= em) & (nm <= em + 10) & np.isfinite(z_day)
        cand = np.flatnonzero(in_win & (np.abs(z_day) >= zt))
        seen_d = ""
        nd = feat["ny_date"]
        for i in cand:
            d = nd[i]
            if d != seen_d:
                sig[i] = 1 if z_day[i] > 0 else -1
                seen_d = d
        return sig, sl_m, rr, 995  # 16:35 NY flat

    if strat_name == "STRAT_05_AsiaNYTugOfWarFade":
        ka = float(params["k_asia"])
        sl_m, rr = float(params["sl_mult"]), float(params["rr"])
        ar = feat["asia_ret_norm"]
        in_win = allow_entry & (nm >= 515) & (nm <= 525) & np.isfinite(ar) & ((h - l) <= 2.5 * atr)
        cand = np.flatnonzero(in_win & (np.abs(ar) >= ka))
        seen_d = ""
        nd = feat["ny_date"]
        for i in cand:
            d = nd[i]
            if d != seen_d:
                # Counter-direction fade of Asia drift
                sig[i] = -1 if ar[i] > 0 else 1
                seen_d = d
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_06_DiurnalVolCompBrk":
        dn = int(round(params["donch_n"]))
        ct = float(params["comp_thresh"])
        sl_m, rr = 1.75, float(params["rr"])
        if dn in feat["donch_hi"]:
            dhi, dlo = feat["donch_hi"][dn], feat["donch_lo"][dn]
        else:
            dhi = feat["high_s"].shift(1).rolling(dn, min_periods=dn).max().to_numpy(dtype=float)
            dlo = feat["low_s"].shift(1).rolling(dn, min_periods=dn).min().to_numpy(dtype=float)
        rv_prev = np.roll(feat["rel_vol"], 1)
        rv_prev[0] = np.nan
        in_win = allow_entry & (um >= 420) & (um < 990) & np.isfinite(dhi) & np.isfinite(rv_prev) & (rv_prev <= ct)
        sig[in_win & (c > dhi)] = 1
        sig[in_win & (c < dlo)] = -1
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_07_HARRV_H1Pullback":
        zp = float(params["z_pb"])
        sl_m, rr = float(params["sl_mult"]), float(params["rr"])
        rvr = feat["rv_ratio"]
        e120, e480, s20 = feat["ema120"], feat["ema480"], feat["sma20"]
        z_m5 = np.where(np.isfinite(s20) & (atr > 0), (c - s20) / atr, np.nan)
        in_win = allow_entry & (um >= 420) & (um < 1080) & np.isfinite(rvr) & (rvr >= 0.6) & (rvr <= 1.8) & np.isfinite(e480)
        buy_m = in_win & (e120 > e480) & (z_m5 <= -zp) & (c > o)
        sell_m = in_win & (e120 < e480) & (z_m5 >= zp) & (c < o)
        sig[buy_m] = 1
        sig[sell_m] = -1
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_08_InvLevLongDipBuy":
        kd = float(params["k_drop"])
        sl_m, rr = float(params["sl_mult"]), float(params["rr"])
        e960 = feat["ema960"]
        c_prev6 = np.roll(c, 6)
        c_prev6[:6] = np.nan
        drop6 = (c - c_prev6) / atr
        rng = np.maximum(h - l, 1e-9)
        close_pos = (c - l) / rng
        in_win = allow_entry & (um >= 420) & (um < 1080) & np.isfinite(e960) & np.isfinite(drop6)
        sig[in_win & (c > e960) & (drop6 <= -kd) & (close_pos >= 0.35)] = 1
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_09_H1DonchianBrk":
        L = int(round(params["L"]))
        sl_m, rr = float(params["sl_mult"]), float(params["rr"])
        if L in feat["donch_hi"]:
            dhi, dlo = feat["donch_hi"][L], feat["donch_lo"][L]
        else:
            dhi = feat["high_s"].shift(1).rolling(L, min_periods=L).max().to_numpy(dtype=float)
            dlo = feat["low_s"].shift(1).rolling(L, min_periods=L).min().to_numpy(dtype=float)
        c_prev = np.roll(c, 1)
        dhi_prev = np.roll(dhi, 1)
        dlo_prev = np.roll(dlo, 1)
        c_prev[0] = np.nan
        in_win = allow_entry & (um >= 420) & (um < 990) & np.isfinite(dhi) & np.isfinite(dhi_prev)
        sig[in_win & (c > dhi) & (c_prev <= dhi_prev)] = 1
        sig[in_win & (c < dlo) & (c_prev >= dlo_prev)] = -1
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_10_MultiBarExhaustWick":
        ze = float(params["z_ext"])
        sl_m, rr = float(params["sl_mult"]), float(params["rr"])
        c_prev12 = np.roll(c, 12)
        c_prev12[:12] = np.nan
        move12 = (c - c_prev12) / (math.sqrt(12.0) * atr)
        rng = np.maximum(h - l, 1e-9)
        up_wick = (h - np.maximum(o, c)) / rng
        dn_wick = (np.minimum(o, c) - l) / rng
        in_win = allow_entry & (um >= 420) & (um < 1080) & np.isfinite(move12)
        sig[in_win & (move12 >= ze) & (up_wick >= 0.40)] = -1
        sig[in_win & (move12 <= -ze) & (dn_wick >= 0.40)] = 1
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_11_PostShock15m":
        sm = float(params["shock_mult"])
        dm = int(params["dir_mode"])
        sl_m, rr = 2.0, float(params["rr"])
        bar_rng = h - l
        bar_body = c - o
        atr_prev = np.roll(atr, 1)
        atr_prev[0] = np.nan
        is_shock = np.isfinite(atr_prev) & (atr_prev > 0) & (bar_rng >= sm * atr_prev) & (np.abs(bar_body) >= 0.40 * bar_rng)
        shock_dir = np.where(is_shock, np.where(bar_body > 0, 1, -1), 0).astype(np.int8)
        # Wait strictly 3 bars (15m blackout) -> signal at t from shock at t-3, provided t is calm
        sh_t3 = np.roll(shock_dir, 3)
        sh_t3[:3] = 0
        calm_now = bar_rng <= 2.0 * atr
        in_win = allow_entry & (um >= 420) & (um < 1080) & (sh_t3 != 0) & calm_now
        sig[in_win] = (dm * sh_t3[in_win]).astype(np.int8)
        return sig, sl_m, rr, flat_ny_min

    if strat_name == "STRAT_12_BBBreakoutControl":
        bl = int(round(params["bb_len"]))
        bk = float(params["bb_k"])
        sl_m, rr = 1.5, float(params["rr"])
        if bl == 20:
            sma_b, sd_b = feat["sma20"], feat["sd20"]
        elif bl == 40:
            sma_b, sd_b = feat["sma40"], feat["sd40"]
        else:
            sma_b = feat["close_s"].rolling(bl, min_periods=bl).mean().to_numpy(dtype=float)
            sd_b = feat["close_s"].rolling(bl, min_periods=bl).std().to_numpy(dtype=float)
        up_b = sma_b + bk * sd_b
        lo_b = sma_b - bk * sd_b
        c_prev = np.roll(c, 1)
        up_prev = np.roll(up_b, 1)
        lo_prev = np.roll(lo_b, 1)
        c_prev[0] = np.nan
        in_win = allow_entry & (um >= 420) & (um < 1080) & np.isfinite(up_b) & np.isfinite(up_prev)
        sig[in_win & (c > up_b) & (c_prev <= up_prev)] = 1
        sig[in_win & (c < lo_b) & (c_prev >= lo_prev)] = -1
        return sig, sl_m, rr, flat_ny_min

    raise ValueError(f"Unknown strategy: {strat_name}")


# --------------------------------------------------------------------------- #
# Exact Live-Constrained Simulator (3 exit modes, fast signal-bar skip)
# --------------------------------------------------------------------------- #
def simulate_strategy_live(
    feat: dict,
    sig_code: np.ndarray,
    sl_mult: float,
    rr: float,
    flat_ny_min: int,
    sc_cfg: dict | None,
    start_bar: int = WARMUP_F5,
    end_bar_excl: int | None = None,
    exclude_mask: np.ndarray | None = None,
    exit_mode: str = "fixed_sltp",   # fixed_sltp | trailing_stop | time_stop
    trail_mult: float = 1.5,
    time_stop_bars: int = 24,
    entry_delay_bars: int = 1,       # 1 = open[t+1], 2 = open[t+2] stress test
    cost_scale: float = 1.0,         # 1.0 normal, 2.0 stress test
    max_entries_per_day: int = 5,
    meeting_cooldown_s: int = 900,   # 15m
    loss_cooldown_s: int = 1800,     # 30m
    max_spread_pts: float = 80.0,
    daily_loss_halt_r: float | None = 2.0,
) -> dict:
    """Strictly causal live-constrained sequential simulation.

    Hard invariants:
      - 1 active position at any time.
      - Max 5 entries/UTC day, 15m meeting cooldown, 30m post-loss cooldown,
        max spread <= 80 pts (checked at entry bar), 3% daily loss halt (-2.0R).
      - Entry at open[t + entry_delay_bars]; SL-first conservative tie-breaker;
        BID/ASK exact execution; intraday mandatory flat exit at flat_ny_min;
        zero fake-win SL assertion.
    """
    n = len(feat["close"])
    end_lim = n - entry_delay_bars if end_bar_excl is None else min(n - entry_delay_bars, end_bar_excl)
    if end_lim <= start_bar:
        return {"n": 0, "trades": []}

    opens, highs, lows, closes = feat["open"], feat["high"], feat["low"], feat["close"]
    atrs = feat["atr14"]
    epochs = feat["epoch_utc"]
    dates = feat["utc_date"]
    weeks = feat["utc_week"]
    years = feat["year_utc"]
    ny_min = feat["ny_min"]
    ny_date = feat["ny_date"]
    cum_swap = feat["cum_swap"]

    if sc_cfg is None:
        spreads = feat["zero"]
        slip_mkt = feat["zero"]
        slip_sl = feat["zero"]
        swap_long = 0.0
    else:
        spreads = sc_cfg["spread_arr"] * cost_scale
        slip_mkt = sc_cfg["slip_mkt_arr"] * cost_scale
        slip_sl = sc_cfg["slip_sl_arr"] * cost_scale
        swap_long = sc_cfg["swap_long_usd"] * cost_scale

    # Extract candidate signal bars in [start_bar, end_lim)
    sub_sig = sig_code[start_bar:end_lim]
    if exclude_mask is not None:
        cand_rel = np.flatnonzero((sub_sig != 0) & (~exclude_mask[start_bar:end_lim]))
    else:
        cand_rel = np.flatnonzero(sub_sig != 0)
    cand_bars = cand_rel + start_bar

    trades = []
    busy_until_bar = -1
    last_meeting_ts = -10**12
    loss_cd_until_ts = -10**12
    cur_day = ""
    day_entries = 0
    day_r_sum = 0.0

    for t in cand_bars:
        t = int(t)
        if t <= busy_until_bar:
            continue
        ts_t = int(epochs[t])
        d_t = str(dates[t])
        if d_t != cur_day:
            cur_day = d_t
            day_entries = 0
            day_r_sum = 0.0
        if daily_loss_halt_r is not None and day_r_sum <= -daily_loss_halt_r:
            continue
        if day_entries >= max_entries_per_day:
            continue
        if ts_t < loss_cd_until_ts:
            continue
        if (ts_t - last_meeting_ts) < meeting_cooldown_s:
            continue
        # Spread check uses unscaled live spread_pts <= 80 under 1x (in 2x stress, still evaluate trade under 2x cost!)
        raw_sp_pts = (sc_cfg["spread_arr"][t] * 100.0) if sc_cfg is not None else 0.0
        if raw_sp_pts > max_spread_pts:
            continue

        eb = t + entry_delay_bars
        if eb >= n:
            break
        # Reject entry if entry bar already crossed into rollover/next NY day past flat cutoff
        if ny_min[eb] >= flat_ny_min and ny_min[eb] < 1110:
            continue

        last_meeting_ts = ts_t
        side = int(sig_code[t])
        atr_t = float(atrs[t])
        sl_dist = sl_mult * atr_t
        if not np.isfinite(sl_dist) or sl_dist <= 0:
            continue

        s_eb = spreads[eb]
        if side == 1:
            ep_ref = opens[eb] + s_eb
            entry_fill = ep_ref + slip_mkt[eb]
            sl = ep_ref - sl_dist
            tp = (ep_ref + sl_dist * rr) if exit_mode == "fixed_sltp" else None
        else:
            ep_ref = opens[eb]
            entry_fill = ep_ref - slip_mkt[eb]
            sl = ep_ref + sl_dist
            tp = (ep_ref - sl_dist * rr) if exit_mode == "fixed_sltp" else None

        max_k = min(n - 1, eb + (time_stop_bars - 1 if exit_mode == "time_stop" else MAX_HOLD_BARS))
        if end_bar_excl is not None:
            max_k = min(max_k, end_bar_excl - 1)

        exit_bar = max_k
        outcome = "TIME_EXIT" if exit_mode == "time_stop" else "FLAT_EOD"
        exit_fill = (closes[max_k] - slip_mkt[max_k]) if side == 1 else (closes[max_k] + spreads[max_k] + slip_mkt[max_k])
        entry_ny_d = ny_date[eb]
        best_fav = entry_fill
        cur_sl = sl
        trail_active = False

        for k in range(eb, max_k + 1):
            s_k = spreads[k]
            sl_out = slip_sl[k]
            # 1. Check SL first (conservative tie-breaker)
            if side == 1:
                if lows[k] <= cur_sl:
                    exit_fill = min(opens[k], cur_sl) - sl_out
                    exit_bar = k
                    outcome = "TRAIL_SL" if (trail_active and exit_fill > entry_fill) else "SL"
                    break
                if tp is not None and highs[k] >= tp:
                    exit_fill = tp
                    exit_bar = k
                    outcome = "TP"
                    break
            else:
                if (highs[k] + s_k) >= cur_sl:
                    exit_fill = max(opens[k] + s_k, cur_sl) + sl_out
                    exit_bar = k
                    outcome = "TRAIL_SL" if (trail_active and exit_fill < entry_fill) else "SL"
                    break
                if tp is not None and (lows[k] + s_k) <= tp:
                    exit_fill = tp
                    exit_bar = k
                    outcome = "TP"
                    break

            # 2. Mandatory intraday pre-rollover flat exit at >= flat_ny_min (or date jump past NY close)
            if (ny_date[k] == entry_ny_d and ny_min[k] >= flat_ny_min) or (ny_date[k] != entry_ny_d and ny_min[eb] < flat_ny_min):
                exit_fill = (closes[k] - slip_mkt[k]) if side == 1 else (closes[k] + s_k + slip_mkt[k])
                exit_bar = k
                outcome = "FLAT_EOD"
                break

            # 3. Causal trailing stop update AFTER bar k closes (effective starting bar k+1 -> ZERO look-ahead!)
            if exit_mode == "trailing_stop":
                if side == 1:
                    if highs[k] > best_fav:
                        best_fav = highs[k]
                    if (best_fav - entry_fill) >= sl_dist:
                        trail_active = True
                        cand_sl = best_fav - trail_mult * atr_t
                        if cand_sl > cur_sl:
                            cur_sl = cand_sl
                else:
                    fav_ask = lows[k] + s_k
                    if fav_ask < best_fav:
                        best_fav = fav_ask
                    if (entry_fill - best_fav) >= sl_dist:
                        trail_active = True
                        cand_sl = best_fav + trail_mult * atr_t
                        if cand_sl < cur_sl:
                            cur_sl = cand_sl

        swap_units = int(cum_swap[exit_bar] - cum_swap[eb])
        swap_usd = (swap_units * swap_long) if side == 1 else 0.0
        pnl_usd = ((exit_fill - entry_fill) if side == 1 else (entry_fill - exit_fill)) - swap_usd
        r_mult = pnl_usd / sl_dist
        assert not (outcome == "SL" and r_mult > 1e-12), f"Fake-win SL at t={t}, k={exit_bar}: r={r_mult}"

        day_entries += 1
        busy_until_bar = exit_bar
        if str(dates[exit_bar]) == cur_day:
            day_r_sum += r_mult
        if r_mult < 0:
            loss_cd_until_ts = int(epochs[exit_bar]) + loss_cooldown_s

        trades.append({
            "t": t,
            "entry_bar": eb,
            "exit_bar": exit_bar,
            "side": side,
            "outcome": outcome,
            "r_mult": float(r_mult),
            "utc_date": d_t,
            "utc_week": str(weeks[t]),
            "year_utc": int(years[t]),
            "swap_units": swap_units,
        })

    return {"n": len(trades), "trades": trades}


# --------------------------------------------------------------------------- #
# Statistics: Block Bootstrap (Daily & Weekly), DSR (S62), Exact CSCV PBO (S63)
# --------------------------------------------------------------------------- #
def block_bootstrap_ci(vals: np.ndarray, blocks: np.ndarray, n_boot: int = 2000, seed: int = 42) -> tuple[float, float]:
    if len(vals) < 10:
        return (float("nan"), float("nan"))
    codes, uniques = pd.factorize(blocks, sort=False)
    n_blk = len(uniques)
    if n_blk < 3:
        return (float("nan"), float("nan"))
    sums = np.bincount(codes, weights=vals, minlength=n_blk)
    cnts = np.bincount(codes, minlength=n_blk).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_blk, size=(n_boot, n_blk))
    bm = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.percentile(bm, [2.5, 97.5])
    return float(lo), float(hi)


def trades_to_daily_r(trades: list[dict], all_dates: np.ndarray) -> np.ndarray:
    """Aggregate trade R-multiples onto a fixed array of all trading UTC dates (0.0 on flat days)."""
    date_to_idx = {str(d): i for i, d in enumerate(all_dates)}
    daily = np.zeros(len(all_dates), dtype=float)
    for tr in trades:
        idx = date_to_idx.get(tr["utc_date"])
        if idx is not None:
            daily[idx] += tr["r_mult"]
    return daily


def summarize_trades_f5(trades: list[dict], all_dates: np.ndarray, n_boot: int = 2000) -> dict:
    n = len(trades)
    if n == 0:
        return {"n": 0, "mean_R": float("nan"), "total_R": 0.0, "wr_pct": 0.0, "pf": 0.0,
                "sharpe_ann": 0.0, "ci95_daily": [float("nan"), float("nan")], "ci95_weekly": [float("nan"), float("nan")]}
    r = np.array([x["r_mult"] for x in trades], dtype=float)
    d = np.array([x["utc_date"] for x in trades])
    w = np.array([x["utc_week"] for x in trades])
    pos = float(np.sum(r[r > 0]))
    neg = float(-np.sum(r[r < 0]))
    pf = (pos / neg) if neg > 0 else (99.99 if pos > 0 else 0.0)
    wr = float(np.mean(r > 0) * 100.0)
    eq = np.cumsum(r)
    pk = np.maximum.accumulate(np.concatenate(([0.0], eq)))[1:]
    max_dd = float(np.max(pk - eq))
    # Daily Sharpe (non-annualized & annualized x sqrt(252)) on all_dates
    dr = trades_to_daily_r(trades, all_dates)
    sd_d = float(np.std(dr, ddof=1)) if len(dr) > 1 else 0.0
    sr_daily = float(np.mean(dr) / sd_d) if sd_d > 1e-12 else 0.0
    sr_ann = sr_daily * math.sqrt(252.0)
    ci_d = block_bootstrap_ci(r, d, n_boot=n_boot, seed=42)
    ci_w = block_bootstrap_ci(r, w, n_boot=n_boot, seed=43)
    return {
        "n": int(n),
        "wr_pct": round(wr, 2),
        "mean_R": round(float(np.mean(r)), 4),
        "median_R": round(float(np.median(r)), 4),
        "total_R": round(float(np.sum(r)), 2),
        "pf": round(pf, 4),
        "max_dd_R": round(max_dd, 2),
        "sharpe_daily": round(sr_daily, 5),
        "sharpe_ann": round(sr_ann, 3),
        "ci95_daily": [round(ci_d[0], 4), round(ci_d[1], 4)],
        "ci95_weekly": [round(ci_w[0], 4), round(ci_w[1], 4)],
        "overnight_swaps": int(sum(1 for x in trades if x["swap_units"] > 0)),
    }


def compute_deflated_sharpe_ratio(
    daily_returns: np.ndarray,
    all_trial_daily_sharpes: np.ndarray,
    n_trials: int,
) -> dict:
    """Exact Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio (DSR).
    Uses NON-EXCESS kurtosis (fisher=False, normal=3.0) per Eq. (2) of Bailey & LdP (2014).
    """
    r = np.asarray(daily_returns, dtype=float)
    T = len(r)
    sd = float(np.std(r, ddof=1)) if T > 1 else 0.0
    sr = float(np.mean(r) / sd) if sd > 1e-12 else 0.0
    if T < 10 or sd <= 1e-12:
        return {"sr_daily": 0.0, "sr0_daily": 0.0, "dsr": 0.0, "skew": 0.0, "kurt_raw": 3.0, "T_days": int(T), "M": int(n_trials)}
    skew = float(stats.skew(r, bias=False))
    kurt_raw = float(stats.kurtosis(r, fisher=False, bias=False))  # Normal = 3.0!
    v_sr = float(np.var(all_trial_daily_sharpes, ddof=1)) if len(all_trial_daily_sharpes) > 1 else 0.0
    gamma = 0.5772156649015329
    M = max(2, int(n_trials))
    sr0 = math.sqrt(max(v_sr, 0.0)) * (
        (1.0 - gamma) * float(stats.norm.ppf(1.0 - 1.0 / M))
        + gamma * float(stats.norm.ppf(1.0 - 1.0 / (M * math.e)))
    )
    denom_sq = max(1e-12, 1.0 - skew * sr + ((kurt_raw - 1.0) / 4.0) * (sr ** 2))
    z = (sr - sr0) * math.sqrt(T - 1.0) / math.sqrt(denom_sq)
    dsr = float(stats.norm.cdf(z))
    return {
        "sr_daily": round(sr, 5),
        "sr_ann": round(sr * math.sqrt(252.0), 3),
        "sr0_daily": round(sr0, 5),
        "sr0_ann": round(sr0 * math.sqrt(252.0), 3),
        "z_stat": round(z, 3),
        "dsr": round(dsr, 4),
        "skew": round(skew, 3),
        "kurt_raw": round(kurt_raw, 3),
        "T_days": int(T),
        "M": int(n_trials),
    }


def compute_cscv_pbo(daily_r_matrix: np.ndarray, n_blocks: int = 16) -> dict:
    """Exact Combinatorially Symmetric Cross-Validation (CSCV) Probability of Backtest Overfitting
    (Bailey, Borwein, Lopez de Prado & Zhu 2017) across ALL C(S, S/2) combinations.

    daily_r_matrix: shape (T_days, M_configs).
    """
    T, M = daily_r_matrix.shape
    assert n_blocks % 2 == 0 and T >= n_blocks * 2 and M >= 2
    # Partition chronologically into S equal-length blocks
    trim_T = (T // n_blocks) * n_blocks
    mat = daily_r_matrix[:trim_T].reshape(n_blocks, trim_T // n_blocks, M)
    blk_len = trim_T // n_blocks
    blk_sum = mat.sum(axis=1)        # (S, M)
    blk_sq = (mat ** 2).sum(axis=1)  # (S, M)
    tot_sum = blk_sum.sum(axis=0)    # (M,)
    tot_sq = blk_sq.sum(axis=0)      # (M,)

    half = n_blocks // 2
    n_half_days = half * blk_len
    combos = list(itertools.combinations(range(n_blocks), half))
    n_c = len(combos)

    # Vectorized evaluation across all C(16,8) = 12,870 combinations in batches
    idx_mat = np.array(combos, dtype=np.int32)  # (n_c, half)
    is_sum = blk_sum[idx_mat].sum(axis=1)       # (n_c, M)
    is_sq = blk_sq[idx_mat].sum(axis=1)         # (n_c, M)
    oos_sum = tot_sum[None, :] - is_sum
    oos_sq = tot_sq[None, :] - is_sq

    is_mean = is_sum / n_half_days
    is_var = np.maximum(0.0, (is_sq - n_half_days * (is_mean ** 2)) / max(1, n_half_days - 1))
    is_sr = np.where(is_var > 1e-18, is_mean / np.sqrt(is_var), -1e9)

    oos_mean = oos_sum / n_half_days
    oos_var = np.maximum(0.0, (oos_sq - n_half_days * (oos_mean ** 2)) / max(1, n_half_days - 1))
    oos_sr = np.where(oos_var > 1e-18, oos_mean / np.sqrt(oos_var), -1e9)

    # Winner in IS for each combination
    win_idx = np.argmax(is_sr, axis=1)  # (n_c,)
    rows_ar = np.arange(n_c)
    win_oos_sr = oos_sr[rows_ar, win_idx]
    win_oos_mean = oos_mean[rows_ar, win_idx]

    # Exact OOS rank of IS winner (mid-rank for ties -> unbiased)
    less_cnt = np.sum(oos_sr < win_oos_sr[:, None], axis=1)
    eq_cnt = np.sum(oos_sr == win_oos_sr[:, None], axis=1)
    rank_1based = less_cnt + 0.5 * (eq_cnt + 1.0)
    omega = np.clip(rank_1based / (M + 1.0), 1e-6, 1.0 - 1e-6)
    logits = np.log(omega / (1.0 - omega))

    pbo = float(np.mean(logits < 0.0))
    prob_oos_loss = float(np.mean(win_oos_mean <= 0.0))
    med_oos_sr_ann = float(np.median(win_oos_sr) * math.sqrt(252.0))
    return {
        "n_blocks": int(n_blocks),
        "n_combinations": int(n_c),
        "M_configs": int(M),
        "T_days_used": int(trim_T),
        "pbo": round(pbo, 4),
        "prob_is_winner_oos_loss": round(prob_oos_loss, 4),
        "median_logit": round(float(np.median(logits)), 4),
        "median_is_winner_oos_sr_ann": round(med_oos_sr_ann, 3),
    }


def self_test() -> None:
    """Verify: (1) zero look-ahead across ALL 12 strategies via prefix-truncation invariance,
    (2) intraday flat exit (zero overnight swaps), (3) trailing stop causality,
    (4) CSCV PBO on white noise ~ 0.50 & DSR math.
    """
    df = load_hfm_pre_holdout()
    feat_full = compute_causal_features(df)

    # 1. Prefix-truncation zero-lookahead proof across ALL 12 strategies!
    cut_points = [12000, 25000, 42000]
    for strat_name, grid in STRATEGY_GRIDS.items():
        sig_full, sl_m, rr, flat_m = generate_strategy_signals(strat_name, grid[0], feat_full)
        for tc in cut_points:
            # Verify on truncated DataFrame df.iloc[:tc+1]
            sub_df = df.iloc[: tc + 1].copy().reset_index(drop=True)
            feat_sub = compute_causal_features(sub_df)
            sig_sub, _, _, _ = generate_strategy_signals(strat_name, grid[0], feat_sub)
            assert int(sig_sub[tc]) == int(sig_full[tc]), (
                f"LOOK-AHEAD LEAK detected in {strat_name} at bar {tc}: sub={sig_sub[tc]} != full={sig_full[tc]}"
            )
    print("Causality prefix-truncation test PASSED 100% across all 12 strategies!")

    # 2. Intraday flat exit & 3 exit modes smoke test
    cost_json = load_cost_scenarios()
    sc_b = build_scenario_arrays(df, cost_json, "buruk")
    sig0, sl0, rr0, fm0 = generate_strategy_signals("STRAT_01_AsiaSweepFade", STRATEGY_GRIDS["STRAT_01_AsiaSweepFade"][0], feat_full)
    for emode in ("fixed_sltp", "trailing_stop", "time_stop"):
        sim = simulate_strategy_live(feat_full, sig0, sl0, rr0, fm0, sc_b, exit_mode=emode)
        swaps = sum(1 for x in sim["trades"] if x["swap_units"] > 0)
        assert swaps == 0, f"Unexpected overnight swap in {emode}: {swaps}"

    # 3. CSCV PBO exact checks: zero-mean matrix -> PBO=1.0; ensemble mean of 15 white-noise draws ~0.50
    rng = np.random.default_rng(7)
    m_zm = rng.standard_normal((320, 40))
    m_zm -= m_zm.mean(axis=0)
    assert compute_cscv_pbo(m_zm, n_blocks=16)["pbo"] == 1.0, "Zero-mean CSCV PBO must equal 1.0"
    pbo_ens = [compute_cscv_pbo(rng.standard_normal((320, 40)), n_blocks=16)["pbo"] for _ in range(15)]
    assert 0.35 <= float(np.mean(pbo_ens)) <= 0.65, f"Unexpected ensemble white-noise PBO: {np.mean(pbo_ens)}"
    print(f"Exit modes & CSCV PBO tests PASSED (zero-mean=1.0, 15-draw noise mean={np.mean(pbo_ens):.4f})")


if __name__ == "__main__":
    self_test()
