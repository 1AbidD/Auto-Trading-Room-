"""FASE 7A — UJIAN AKHIR KUANTITATIF (ONE-SHOT ON LOCKED 6-MONTH HOLDOUT).

HARD RULES ENFORCED:
  - Strictly ONE-SHOT execution on the locked 6-month holdout block:
      2026-06-07T22:00:00+00:00 .. 2026-12-07T00:40:00+00:00 (35,722 closed bars).
  - Verifies SHA256 of XAUUSD_M5.csv AND exact holdout_block_csv_sha256 from
    riset/fase1_data/holdout_lock.json before evaluating a single trade.
  - Pre-holdout bars (< 2026-06-07Z) are used ONLY for causal indicator warmup
    (verified bit-for-bit identical against fase5_strategi/engine_f5.py on [:54277]).
    ALL entries and evaluations occur strictly on true_utc >= 2026-06-07T00:00:00Z.
  - Exact frozen specs from riset/fase5_strategi/KANDIDAT_BEKU_FASE7.json +
    current production baselines (run_desk_quant Fixed 1.5xATR/2R & tactics_rl Router).
  - ZERO parameter/rule changes after seeing holdout results.
  - Evaluates all 4 BRIEF.md Phase 7 pass criteria + 10,000-path trade sequence
    & daily-block risk simulations (MaxDD in R & %, longest losing streak,
    and probability of hitting the 3% daily loss limit at 1.5%/trade).
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT_DIR = Path(r"d:\trading + github")
FASE3_DIR = ROOT_DIR / "riset" / "fase3_sinyal"
FASE5_DIR = ROOT_DIR / "riset" / "fase5_strategi"
for _p in (str(FASE3_DIR), str(FASE5_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from engine_f5 import (  # noqa: E402
    block_bootstrap_ci,
    compute_causal_features as compute_causal_features_pre_only,
    generate_strategy_signals,
    simulate_strategy_live,
    summarize_trades_f5,
    trades_to_daily_r,
)
from sim_core import (  # noqa: E402
    HFM_M5_PATH,
    MAX_HOLD_BARS,
    TZ_NY,
    TZ_SERVER,
    _add_calendar_columns,
    build_scenario_arrays,
    compute_desk_indicators_and_signals,
    desk_agents,
    desk_market,
    desk_tactics,
    execute_tactical_plan,
    load_cost_scenarios,
    load_holdout_lock,
    make_snap_for_tactics,
    precompute_cumulative_swap_units,
    simulate_position_exit,
)

OUT_DIR = Path(__file__).resolve().parent
FROZEN_SPECS_PATH = FASE5_DIR / "KANDIDAT_BEKU_FASE7.json"
TZ_LON = ZoneInfo("Europe/London")
SCENARIOS = ("gross", "normal", "buruk", "sangat_buruk")
VALID_PERCOBAAN_STATUSES = {"TERBUKTI", "LEMAH", "KLAIM SAJA", "TERBANTAH", "BELUM DIKETAHUI"}


def load_full_closed_hfm_with_holdout_verification() -> tuple[pd.DataFrame, int, dict]:
    """Load all 89,999 closed HFM M5 bars (pre-holdout warmup + locked 6m holdout)
    and assert cryptographic SHA256 match against fase1_data/holdout_lock.json.
    """
    lock = load_holdout_lock()
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])

    actual_file_sha = hashlib.sha256(HFM_M5_PATH.read_bytes()).hexdigest()
    assert actual_file_sha == lock["hashes"]["XAUUSD_M5_csv_sha256"], "XAUUSD_M5.csv SHA256 mismatch!"

    raw = pd.read_csv(HFM_M5_PATH).sort_values("time").reset_index(drop=True)
    assert len(raw) == 90000
    assert int(raw["time"].iloc[-1]) == int(lock["primary_dataset"]["excluded_last_forming_bar"]["raw_server_epoch"])
    closed = raw.iloc[:-1].copy().reset_index(drop=True)
    assert len(closed) == 89999

    naive = pd.to_datetime(closed["time"].astype("int64"), unit="s")
    closed["ts_utc"] = naive.dt.tz_localize(TZ_SERVER, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")

    pre_mask = closed["ts_utc"] < cutoff
    ho_mask = closed["ts_utc"] >= cutoff
    n_pre = int(pre_mask.sum())
    n_ho = int(ho_mask.sum())
    assert n_pre == int(lock["integrity_only_no_returns"]["train_val"]["rows"]) == 54277
    assert n_ho == int(lock["integrity_only_no_returns"]["holdout"]["rows"]) == 35722

    # Exact canonical CSV SHA256 check on holdout block matching 04_create_holdout_lock.py
    ho_df = closed.loc[ho_mask, ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]]
    ho_sha = hashlib.sha256(ho_df.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest()
    assert ho_sha == lock["hashes"]["holdout_block_csv_sha256"], (
        f"HOLDOUT BLOCK SHA256 MISMATCH: {ho_sha} != {lock['hashes']['holdout_block_csv_sha256']}"
    )
    assert closed["ts_utc"].iloc[n_pre].isoformat() == lock["boundaries"]["holdout_start_utc"]
    assert closed["ts_utc"].iloc[-1].isoformat() == lock["boundaries"]["holdout_end_utc"]

    closed["volume"] = closed["tick_volume"].astype(float)
    closed = _add_calendar_columns(closed)
    closed["in_2023_dropout"] = False

    meta = {
        "XAUUSD_M5_csv_sha256": actual_file_sha,
        "holdout_block_csv_sha256": ho_sha,
        "pre_holdout_warmup_bars": n_pre,
        "holdout_bars": n_ho,
        "holdout_start_utc": closed["ts_utc"].iloc[n_pre].isoformat(),
        "holdout_end_utc": closed["ts_utc"].iloc[-1].isoformat(),
        "holdout_calendar_days": lock["boundaries"]["holdout_calendar_days"],
    }
    return closed, n_pre, meta


def compute_full_causal_features_authorized(df: pd.DataFrame, holdout_start_idx: int) -> dict:
    """Exact identical causal feature formulas as fase5_strategi/engine_f5.py (runs over
    warmup + holdout), with parity assertion on the pre-holdout slice [:holdout_start_idx].
    """
    n = len(df)
    c, o, h, l = df["close"], df["open"], df["high"], df["low"]
    atr14 = desk_market.atr(df, 14)
    sma20 = desk_market.sma(c, 20)
    sma40 = desk_market.sma(c, 40)
    sd20 = c.rolling(20, min_periods=20).std()
    sd40 = c.rolling(40, min_periods=40).std()
    ema20 = desk_market.ema(c, 20)
    ema120 = desk_market.ema(c, 120)
    ema480 = desk_market.ema(c, 480)
    ema960 = desk_market.ema(c, 960)

    log_ret = np.log(c / c.shift(1))
    rv_ratio = (log_ret.rolling(12, min_periods=12).std() / log_ret.rolling(288, min_periods=288).std().replace(0, np.nan)).to_numpy(dtype=float)

    hi_s1, lo_s1 = h.shift(1), l.shift(1)
    donch_hi = {L: hi_s1.rolling(L, min_periods=L).max().to_numpy(dtype=float) for L in (24, 48, 144, 288)}
    donch_lo = {L: lo_s1.rolling(L, min_periods=L).min().to_numpy(dtype=float) for L in (24, 48, 144, 288)}

    ts_utc = df["ts_utc"]
    ts_ny = ts_utc.dt.tz_convert(TZ_NY)
    ts_lon = ts_utc.dt.tz_convert(TZ_LON)
    utc_min = (ts_utc.dt.hour * 60 + ts_utc.dt.minute).to_numpy(dtype=np.int16)
    ny_min = (ts_ny.dt.hour * 60 + ts_ny.dt.minute).to_numpy(dtype=np.int16)
    lon_min = (ts_lon.dt.hour * 60 + ts_lon.dt.minute).to_numpy(dtype=np.int16)
    utc_date = df["utc_date"].to_numpy()
    ny_date = ts_ny.dt.strftime("%Y-%m-%d").to_numpy()
    lon_date = ts_lon.dt.strftime("%Y-%m-%d").to_numpy()
    iso = ts_utc.dt.isocalendar()
    utc_week = (iso["year"].astype(str) + "-W" + iso["week"].astype(str).str.zfill(2)).to_numpy()
    utc_month = ts_utc.dt.strftime("%Y-%m").to_numpy()

    atr_arr = atr14.to_numpy(dtype=float)
    tod_med_atr = (
        pd.DataFrame({"slot": utc_min, "atr": atr_arr})
        .groupby("slot")["atr"]
        .transform(lambda s: s.shift(1).rolling(20, min_periods=10).median())
        .to_numpy(dtype=float)
    )
    rel_vol = np.where(np.isfinite(tod_med_atr) & (tod_med_atr > 0), atr_arr / tod_med_atr, np.nan)

    opens, highs, lows, closes = o.to_numpy(dtype=float), h.to_numpy(dtype=float), l.to_numpy(dtype=float), c.to_numpy(dtype=float)
    asia_hi = np.full(n, np.nan, dtype=float)
    asia_lo = np.full(n, np.nan, dtype=float)
    asia_ret_norm = np.full(n, np.nan, dtype=float)
    open_07utc = np.full(n, np.nan, dtype=float)
    lon_drift_ny = np.full(n, np.nan, dtype=float)
    orb_durs = (25, 30, 35, 50, 60, 70)
    orb_hi = {d_m: np.full(n, np.nan, dtype=float) for d_m in orb_durs}
    orb_lo = {d_m: np.full(n, np.nan, dtype=float) for d_m in orb_durs}

    cur_ud = cur_ld = cur_nd = ""
    a_hi, a_lo, a_cnt = -1e18, 1e18, 0
    a_open = a_close = a_atr = a_done_hi = a_done_lo = a_done_ret = o07 = ld_val = np.nan
    ld_set = False
    o_hi = {d_m: -1e18 for d_m in orb_durs}
    o_lo = {d_m: 1e18 for d_m in orb_durs}
    o_cnt = {d_m: 0 for d_m in orb_durs}

    for i in range(n):
        ud, um = utc_date[i], utc_min[i]
        if ud != cur_ud:
            cur_ud = ud
            a_hi, a_lo, a_cnt = -1e18, 1e18, 0
            a_open = a_close = a_atr = a_done_hi = a_done_lo = a_done_ret = o07 = np.nan
        if um < 420:
            if a_cnt == 0:
                a_open = opens[i]
            if highs[i] > a_hi:
                a_hi = highs[i]
            if lows[i] < a_lo:
                a_lo = lows[i]
            a_close, a_atr = closes[i], atr_arr[i]
            a_cnt += 1
        else:
            if a_cnt >= 24 and np.isnan(a_done_hi):
                a_done_hi, a_done_lo = a_hi, a_lo
                if np.isfinite(a_open) and np.isfinite(a_atr) and a_atr > 0:
                    a_done_ret = (a_close - a_open) / (math.sqrt(84.0) * a_atr)
            if np.isnan(o07):
                o07 = opens[i]
            asia_hi[i], asia_lo[i], asia_ret_norm[i], open_07utc[i] = a_done_hi, a_done_lo, a_done_ret, o07

        ld, lm = lon_date[i], lon_min[i]
        if ld != cur_ld:
            cur_ld = ld
            for d_m in orb_durs:
                o_hi[d_m], o_lo[d_m], o_cnt[d_m] = -1e18, 1e18, 0
        for d_m in orb_durs:
            if 420 <= lm < 420 + d_m:
                if highs[i] > o_hi[d_m]:
                    o_hi[d_m] = highs[i]
                if lows[i] < o_lo[d_m]:
                    o_lo[d_m] = lows[i]
                o_cnt[d_m] += 1
            elif lm >= 420 + d_m and o_cnt[d_m] >= max(3, d_m // 10):
                orb_hi[d_m][i], orb_lo[d_m][i] = o_hi[d_m], o_lo[d_m]

        nd, nm = ny_date[i], ny_min[i]
        if nd != cur_nd:
            cur_nd = nd
            ld_val, ld_set = np.nan, False
        if nm <= 505 and np.isfinite(o07) and np.isfinite(atr_arr[i]) and atr_arr[i] > 0:
            ld_val = (closes[i] - o07) / (math.sqrt(12.0) * atr_arr[i])
            ld_set = True
        if nm >= 510 and ld_set:
            lon_drift_ny[i] = ld_val

    cum_swap = precompute_cumulative_swap_units(df["srv_date_ord"].to_numpy(dtype=np.int64), df["srv_dow"].to_numpy(dtype=np.int8))

    feat = {
        "open": opens, "high": highs, "low": lows, "close": closes, "atr14": atr_arr,
        "sma20": sma20.to_numpy(dtype=float), "sma40": sma40.to_numpy(dtype=float),
        "sd20": sd20.to_numpy(dtype=float), "sd40": sd40.to_numpy(dtype=float),
        "ema20": ema20.to_numpy(dtype=float), "ema120": ema120.to_numpy(dtype=float),
        "ema480": ema480.to_numpy(dtype=float), "ema960": ema960.to_numpy(dtype=float),
        "rv_ratio": rv_ratio, "rel_vol": rel_vol, "donch_hi": donch_hi, "donch_lo": donch_lo,
        "asia_hi": asia_hi, "asia_lo": asia_lo, "asia_ret_norm": asia_ret_norm,
        "open_07utc": open_07utc, "lon_drift_ny": lon_drift_ny, "orb_hi": orb_hi, "orb_lo": orb_lo,
        "epoch_utc": df["epoch_utc"].to_numpy(dtype=np.int64), "dt_prev_s": df["dt_prev_s"].to_numpy(dtype=np.int64),
        "utc_min": utc_min, "ny_min": ny_min, "lon_min": lon_min,
        "utc_date": utc_date, "ny_date": ny_date, "lon_date": lon_date,
        "utc_week": utc_week, "utc_month": utc_month, "hour_utc": df["hour_utc"].to_numpy(dtype=np.int8),
        "year_utc": df["year_utc"].to_numpy(dtype=np.int16), "session_dst": df["session_dst"].to_numpy(),
        "in_2023_dropout": df["in_2023_dropout"].to_numpy(dtype=bool),
        "cum_swap": cum_swap, "zero": np.zeros(n, dtype=float),
        "close_s": c, "high_s": h, "low_s": l,
    }

    # Parity check against fase5_strategi/engine_f5.py on pre-holdout slice
    feat_ref = compute_causal_features_pre_only(df.iloc[:holdout_start_idx].copy().reset_index(drop=True))
    for k_chk in ("atr14", "ema120", "ema480", "ema960", "rv_ratio", "open_07utc", "rel_vol"):
        a = feat[k_chk][:holdout_start_idx]
        b = feat_ref[k_chk]
        both = np.isfinite(a) & np.isfinite(b)
        assert np.allclose(a[both], b[both], atol=1e-12), f"Feature parity mismatch on {k_chk}"
    return feat


def simulate_desk_quant_live_holdout(
    arr_desk: dict,
    feat: dict,
    sc_cfg: dict | None,
    holdout_start_idx: int,
    mode: str = "fixed_market",  # fixed_market | tactical_router_ivt | tactical_router_consSL
) -> list[dict]:
    """Run ORIGINAL desk.agents.run_desk_quant (+ optional desk.tactics_rl.build_tactical_plan)
    strictly on bars >= holdout_start_idx with exact live constraints.
    """
    n = len(arr_desk["close"])
    act = arr_desk["action"]
    epochs = arr_desk["epoch_utc"]
    dates = arr_desk["utc_date"]
    weeks = feat["utc_week"]
    months = feat["utc_month"]
    hours = feat["hour_utc"]
    opens, highs, lows, closes, atrs = arr_desk["open"], arr_desk["high"], arr_desk["low"], arr_desk["close"], arr_desk["atr14"]
    cum_swap = feat["cum_swap"]

    if sc_cfg is None:
        spreads = arr_desk["zero"]
        slip_mkt = arr_desk["zero"]
        slip_sl = arr_desk["zero"]
        swap_long = 0.0
    else:
        spreads = sc_cfg["spread_arr"]
        slip_mkt = sc_cfg["slip_mkt_arr"]
        slip_sl = sc_cfg["slip_sl_arr"]
        swap_long = sc_cfg["swap_long_usd"]

    risk_cfg = {"max_spread_points": 80.0}
    cons_stop = mode == "tactical_router_consSL"
    trades = []
    busy_until_bar = -1
    last_m_ts = -10**12
    loss_cd_ts = -10**12
    cur_day = ""
    day_entries = 0
    day_r_sum = 0.0

    t = holdout_start_idx
    while t < n - 1:
        if act[t] == 0 or t <= busy_until_bar:
            t += 1
            continue
        ts_t, d_t = int(epochs[t]), str(dates[t])
        if d_t != cur_day:
            cur_day, day_entries, day_r_sum = d_t, 0, 0.0
        if day_r_sum <= -2.0 or day_entries >= 5 or ts_t < loss_cd_ts or (ts_t - last_m_ts) < 900 or (spreads[t] * 100.0) > 80.0:
            t += 1
            continue

        last_m_ts = ts_t
        side = int(act[t])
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
            sn = make_snap_for_tactics(arr_desk, t, float(spreads[t]), digits=2)
            plan = desk_tactics.build_tactical_plan(sn, act_str, None, None, risk_cfg, now_utc=dt_utc, explore=False)
            res = execute_tactical_plan(t, plan, arr_desk, sc_cfg, cum_swap, conservative_stop_trigger=cons_stop)

        if not res["filled"]:
            if res["outcome"] != "SKIP_WAIT":
                busy_until_bar = max(busy_until_bar, int(res["exit_bar"]))
            t += 1
            continue

        day_entries += 1
        xb = int(res["exit_bar"])
        busy_until_bar = xb
        rm = float(res["r_mult"])
        if str(dates[xb]) == cur_day:
            day_r_sum += rm
        if rm < 0:
            loss_cd_ts = int(epochs[xb]) + 1800
        trades.append({
            "t": int(t), "entry_bar": int(res["entry_bar"]), "exit_bar": xb,
            "side": side, "outcome": res["outcome"], "r_mult": rm,
            "utc_date": d_t, "utc_date_exit": str(dates[xb]),
            "utc_week": str(weeks[t]), "utc_month": str(months[t]),
            "hour_utc": int(hours[t]), "tactic": res.get("tactic", ""),
            "swap_units": int(res.get("swap_units", 0)),
        })
        t = xb + 1

    return trades


def enrich_trades_with_month_hour(trades: list[dict], feat: dict) -> list[dict]:
    for tr in trades:
        t = tr["t"]
        xb = tr["exit_bar"]
        tr["utc_month"] = str(feat["utc_month"][t])
        tr["hour_utc"] = int(feat["hour_utc"][t])
        tr["utc_date_exit"] = str(feat["utc_date"][xb])
    return trades


def precompute_holdout_router_pool(
    arr_desk: dict,
    feat: dict,
    sc_cfg: dict,
    holdout_start_idx: int,
    conservative_stop_trigger: bool,
) -> tuple[np.ndarray, np.ndarray, dict]:
    """Precompute exact filled BUY and SELL single-trade R outcomes for EVERY holdout bar
    using ORIGINAL desk.tactics_rl.build_tactical_plan + execute_tactical_plan
    so TacticsRouter baselines get an exact geometry-matched random-entry null.
    """
    n = len(arr_desk["close"])
    m = n - 1 - holdout_start_idx
    r_buy = np.full(m, np.nan, dtype=float)
    r_sell = np.full(m, np.nan, dtype=float)
    spreads = sc_cfg["spread_arr"]
    epochs = arr_desk["epoch_utc"]
    cum_swap = feat["cum_swap"]
    risk_cfg = {"max_spread_points": 80.0}
    n_elig = 0
    n_fill_b = n_fill_s = 0

    for rel in range(m):
        t = holdout_start_idx + rel
        if (spreads[t] * 100.0) > 80.0 or not np.isfinite(arr_desk["atr14"][t]) or arr_desk["atr14"][t] <= 0:
            continue
        n_elig += 1
        dt_utc = datetime.fromtimestamp(int(epochs[t]), tz=timezone.utc)
        sn = make_snap_for_tactics(arr_desk, t, float(spreads[t]), digits=2)
        pb = desk_tactics.build_tactical_plan(sn, "BUY", None, None, risk_cfg, now_utc=dt_utc, explore=False)
        rb = execute_tactical_plan(t, pb, arr_desk, sc_cfg, cum_swap, conservative_stop_trigger=conservative_stop_trigger)
        if rb["filled"]:
            r_buy[rel] = float(rb["r_mult"])
            n_fill_b += 1
        ps = desk_tactics.build_tactical_plan(sn, "SELL", None, None, risk_cfg, now_utc=dt_utc, explore=False)
        rs = execute_tactical_plan(t, ps, arr_desk, sc_cfg, cum_swap, conservative_stop_trigger=conservative_stop_trigger)
        if rs["filled"]:
            r_sell[rel] = float(rs["r_mult"])
            n_fill_s += 1

    meta = {
        "eligible_bars": n_elig,
        "fill_rate_buy_pct": round(n_fill_b / max(1, n_elig) * 100.0, 2),
        "fill_rate_sell_pct": round(n_fill_s / max(1, n_elig) * 100.0, 2),
    }
    return r_buy, r_sell, meta


def precompute_holdout_random_pool(
    feat: dict,
    sc_cfg: dict,
    holdout_start_idx: int,
    sl_mult: float,
    rr: float,
    intraday_flat_ny: int | None,
) -> tuple[np.ndarray, np.ndarray]:
    """Precompute exact BUY and SELL single-trade R outcomes for EVERY holdout bar
    matching a strategy's exact SL/TP & intraday-flat geometry (used for exact hour-matched MC!).
    """
    n = len(feat["close"])
    opens, highs, lows, closes, atrs = feat["open"], feat["high"], feat["low"], feat["close"], feat["atr14"]
    spreads, slip_mkt, slip_sl, sw_long = sc_cfg["spread_arr"], sc_cfg["slip_mkt_arr"], sc_cfg["slip_sl_arr"], sc_cfg["swap_long_usd"]
    ny_min, ny_date, cum_swap = feat["ny_min"], feat["ny_date"], feat["cum_swap"]

    m = n - 1 - holdout_start_idx
    r_buy = np.full(m, np.nan, dtype=float)
    r_sell = np.full(m, np.nan, dtype=float)

    for rel in range(m):
        t = holdout_start_idx + rel
        eb = t + 1
        atr_t = float(atrs[t])
        if not np.isfinite(atr_t) or atr_t <= 0:
            continue
        if intraday_flat_ny is not None and (ny_min[eb] >= intraday_flat_ny and ny_min[eb] < 1110):
            continue
        sl_d = sl_mult * atr_t
        max_k = min(n - 1, eb + MAX_HOLD_BARS)
        ent_ny_d = ny_date[eb]
        for side_i in (1, -1):
            s_eb = spreads[eb]
            ep_ref = (opens[eb] + s_eb) if side_i == 1 else opens[eb]
            ef = (ep_ref + slip_mkt[eb]) if side_i == 1 else (ep_ref - slip_mkt[eb])
            sl = (ep_ref - sl_d) if side_i == 1 else (ep_ref + sl_d)
            tp = (ep_ref + sl_d * rr) if side_i == 1 else (ep_ref - sl_d * rr)

            exit_bar = max_k
            exit_fill = (closes[max_k] - slip_mkt[max_k]) if side_i == 1 else (closes[max_k] + spreads[max_k] + slip_mkt[max_k])
            for k in range(eb, max_k + 1):
                s_k = spreads[k]
                if side_i == 1:
                    if lows[k] <= sl:
                        exit_fill = min(opens[k], sl) - slip_sl[k]
                        exit_bar = k
                        break
                    if highs[k] >= tp:
                        exit_fill = tp
                        exit_bar = k
                        break
                else:
                    if (highs[k] + s_k) >= sl:
                        exit_fill = max(opens[k] + s_k, sl) + slip_sl[k]
                        exit_bar = k
                        break
                    if (lows[k] + s_k) <= tp:
                        exit_fill = tp
                        exit_bar = k
                        break
                if intraday_flat_ny is not None:
                    if (ny_date[k] == ent_ny_d and ny_min[k] >= intraday_flat_ny) or (ny_date[k] != ent_ny_d and ny_min[eb] < intraday_flat_ny):
                        exit_fill = (closes[k] - slip_mkt[k]) if side_i == 1 else (closes[k] + s_k + slip_mkt[k])
                        exit_bar = k
                        break
            sw_u = int(cum_swap[exit_bar] - cum_swap[eb])
            sw_usd = (sw_u * sw_long) if side_i == 1 else 0.0
            pnl = ((exit_fill - ef) if side_i == 1 else (ef - exit_fill)) - sw_usd
            if side_i == 1:
                r_buy[rel] = pnl / sl_d
            else:
                r_sell[rel] = pnl / sl_d
    return r_buy, r_sell


def run_holdout_random_mc(
    trades: list[dict],
    feat: dict,
    holdout_start_idx: int,
    r_buy_pool: np.ndarray,
    r_sell_pool: np.ndarray,
    n_iter: int = 2000,
    seed: int = 7777,
) -> dict:
    """Exact UTC hour-of-day stratified Monte Carlo random entry (B=2,000) matching
    exact trade count, UTC hour distribution, and SL/TP geometry on the holdout block.
    """
    n_tot = len(trades)
    if n_tot == 0:
        return {"n_iter": n_iter, "n_matched": 0}
    real_mean = float(np.mean([x["r_mult"] for x in trades]))
    m = len(r_buy_pool)
    ho_hours = feat["hour_utc"][holdout_start_idx : holdout_start_idx + m]
    valid_b = np.isfinite(r_buy_pool)
    valid_s = np.isfinite(r_sell_pool)
    hour_pools_b = [np.flatnonzero(valid_b & (ho_hours == h)) for h in range(24)]
    hour_pools_s = [np.flatnonzero(valid_s & (ho_hours == h)) for h in range(24)]

    h_tot = {h: 0 for h in range(24)}
    h_buy = {h: 0 for h in range(24)}
    for tr in trades:
        hr = int(tr["hour_utc"])
        h_tot[hr] += 1
        if tr["side"] == 1:
            h_buy[hr] += 1

    rng = np.random.default_rng(seed)
    mc_50 = np.zeros(n_iter, dtype=float)
    mc_sm = np.zeros(n_iter, dtype=float)
    for h in range(24):
        k_t = h_tot[h]
        if k_t == 0:
            continue
        pb, ps = hour_pools_b[h], hour_pools_s[h]
        if len(pb) == 0 or len(ps) == 0:
            continue
        k_b = h_buy[h]
        k_s = k_t - k_b
        rb_h, rs_h = r_buy_pool[pb], r_sell_pool[ps]
        # 50/50 random side draw per trade from exact filled pools of hour h
        sd = rng.integers(0, 2, size=(n_iter, k_t), dtype=np.int8)
        idx_b = rng.integers(0, len(pb), size=(n_iter, k_t))
        idx_s = rng.integers(0, len(ps), size=(n_iter, k_t))
        mc_50 += np.where(sd == 1, rb_h[idx_b], rs_h[idx_s]).sum(axis=1)
        # Side-matched draw preserving exact BUY/SELL count in hour h
        if k_b > 0:
            mc_sm += rb_h[rng.integers(0, len(pb), size=(n_iter, k_b))].sum(axis=1)
        if k_s > 0:
            mc_sm += rs_h[rng.integers(0, len(ps), size=(n_iter, k_s))].sum(axis=1)

    mc_50 /= n_tot
    mc_sm /= n_tot
    out = {"n_iter": n_iter, "n_matched": n_tot, "real_mean_R": round(real_mean, 4)}
    for key, arr_m in (("mc_50_50", mc_50), ("mc_side_matched", mc_sm)):
        p_ge = float((np.sum(arr_m >= real_mean) + 1) / (n_iter + 1))
        p_le = float((np.sum(arr_m <= real_mean) + 1) / (n_iter + 1))
        q = np.percentile(arr_m, [5, 50, 95])
        out[key] = {
            "mc_mean_R": round(float(arr_m.mean()), 4),
            "mc_std_R": round(float(arr_m.std(ddof=1)), 4),
            "mc_p5_p50_p95": [round(float(q[0]), 4), round(float(q[1]), 4), round(float(q[2]), 4)],
            "real_percentile": round(float(np.mean(arr_m < real_mean) * 100.0), 2),
            "emp_pval_greater": round(p_ge, 5),
            "emp_pval_two_sided": round(min(1.0, 2.0 * min(p_ge, p_le)), 5),
        }
    return out


def monthly_and_leave_best_month_out(trades: list[dict], ho_dates: np.ndarray) -> dict:
    """Monthly breakdown (Jun..Dec 2026) + leave-best-month-out test."""
    if not trades:
        return {"by_month": {}, "best_month": None, "leave_best_month_out": {"n": 0}}
    df_t = pd.DataFrame(trades)
    by_m = {}
    for mo, grp in df_t.groupby("utc_month", sort=True):
        rv = grp["r_mult"].to_numpy(dtype=float)
        by_m[str(mo)] = {
            "n": int(len(rv)),
            "wr_pct": round(float(np.mean(rv > 0) * 100.0), 2),
            "mean_R": round(float(rv.mean()), 4),
            "total_R": round(float(rv.sum()), 2),
        }
    best_mo = max(by_m.keys(), key=lambda m: by_m[m]["total_R"])
    kept = [x for x in trades if x["utc_month"] != best_mo]
    kept_dates = np.array([d for d in ho_dates if not str(d).startswith(best_mo)])
    lbmo = summarize_trades_f5(kept, kept_dates if len(kept_dates) else ho_dates, n_boot=2000)
    return {
        "by_month": by_m,
        "positive_months": int(sum(1 for v in by_m.values() if v["total_R"] > 0)),
        "total_months_with_trades": int(len(by_m)),
        "best_month": best_mo,
        "best_month_total_R": by_m[best_mo]["total_R"],
        "leave_best_month_out": lbmo,
    }


def simulate_10000_trade_sequences(
    trades: list[dict],
    ho_dates: np.ndarray,
    risk_per_trade_pct: float = 1.5,
    daily_loss_limit_pct: float = 3.0,
    n_sims: int = 10000,
    seed: int = 20261229,
) -> dict:
    """10,000-path Risk & Equity Sequence Simulation (BRIEF.md Fase 7):
      (A) Trade-Order Permutations (N=10,000): MaxDD (R, linear %, compounded %) & Longest Losing Streak.
      (B) Daily-Block Resampling (N=10,000): preserves intraday multi-trade clustering ->
          exact probability of hitting 3% daily loss limit (-2.0R/day at 1.5%/trade)
          both per active trading day and at least once during 6-month holdout, plus MaxDD!
    """
    if len(trades) < 5:
        return {"n_trades": len(trades), "note": "Insufficient trades for 10,000-path simulation"}
    r_arr = np.array([x["r_mult"] for x in trades], dtype=float)
    n_tr = len(r_arr)
    risk_frac = risk_per_trade_pct / 100.0
    halt_r_thresh = -(daily_loss_limit_pct / risk_per_trade_pct)  # -2.0 R

    # Observed historical holdout risk stats
    eq_obs = np.cumsum(r_arr)
    pk_obs = np.maximum.accumulate(np.concatenate(([0.0], eq_obs)))[1:]
    obs_dd_r = float(np.max(pk_obs - eq_obs))
    eq_comp_obs = np.cumprod(np.maximum(1e-6, 1.0 + risk_frac * r_arr))
    pk_comp_obs = np.maximum.accumulate(np.concatenate(([1.0], eq_comp_obs)))[1:]
    obs_dd_comp_pct = float(np.max(1.0 - eq_comp_obs / pk_comp_obs) * 100.0)
    cur = obs_streak = 0
    for rv in r_arr:
        if rv < 0:
            cur += 1
            obs_streak = max(obs_streak, cur)
        else:
            cur = 0

    # Daily PnL vector across all holdout trading days (by entry day AND by realized exit day)
    daily_r = trades_to_daily_r(trades, ho_dates)
    date_to_idx = {str(d): i for i, d in enumerate(ho_dates)}
    daily_r_exit = np.zeros(len(ho_dates), dtype=float)
    for tr in trades:
        ix = date_to_idx.get(tr.get("utc_date_exit", tr["utc_date"]))
        if ix is not None:
            daily_r_exit[ix] += tr["r_mult"]
    active_days = np.unique([x["utc_date"] for x in trades])
    obs_halt_days = int(np.sum(daily_r <= halt_r_thresh + 1e-9))
    obs_halt_days_exit = int(np.sum(daily_r_exit <= halt_r_thresh + 1e-9))

    rng = np.random.default_rng(seed)

    # (A) 10,000 Trade-Order Reshuffles (exact permutations via batched argsort / shuffle)
    dd_r_perm = np.empty(n_sims, dtype=float)
    dd_comp_perm = np.empty(n_sims, dtype=float)
    streak_perm = np.empty(n_sims, dtype=np.int32)

    batch = 500
    for b0 in range(0, n_sims, batch):
        bs = min(batch, n_sims - b0)
        # Generate bs independent random permutations of r_arr
        keys = rng.random((bs, n_tr))
        order = np.argsort(keys, axis=1)
        r_mat = r_arr[order]  # (bs, n_tr)

        # MaxDD in R
        cs = np.cumsum(r_mat, axis=1)
        pk = np.maximum(0.0, np.maximum.accumulate(cs, axis=1))
        dd_r_perm[b0 : b0 + bs] = np.max(pk - cs, axis=1)

        # MaxDD compounded %
        mult = np.maximum(1e-6, 1.0 + risk_frac * r_mat)
        eq_c = np.cumprod(mult, axis=1)
        pk_c = np.maximum(1.0, np.maximum.accumulate(eq_c, axis=1))
        dd_comp_perm[b0 : b0 + bs] = np.max(1.0 - eq_c / pk_c, axis=1) * 100.0

        # Longest losing streak (fast vectorized run-length across rows)
        is_loss = r_mat < 0.0
        cur_s = np.zeros(bs, dtype=np.int32)
        max_s = np.zeros(bs, dtype=np.int32)
        for j in range(n_tr):
            lj = is_loss[:, j]
            cur_s = np.where(lj, cur_s + 1, 0)
            max_s = np.maximum(max_s, cur_s)
        streak_perm[b0 : b0 + bs] = max_s

    # (B) 10,000 Calendar-Day Block Resamples (whole holdout trading days with replacement)
    n_days = len(ho_dates)
    idx_d = rng.integers(0, n_days, size=(n_sims, n_days))
    d_mat = daily_r[idx_d]  # (n_sims, n_days)
    d_mat_exit = daily_r_exit[idx_d]
    halt_days_sim = np.sum(d_mat <= halt_r_thresh + 1e-9, axis=1)
    halt_days_exit_sim = np.sum(d_mat_exit <= halt_r_thresh + 1e-9, axis=1)
    cs_d = np.cumsum(d_mat, axis=1)
    pk_d = np.maximum(0.0, np.maximum.accumulate(cs_d, axis=1))
    dd_r_dayboot = np.max(pk_d - cs_d, axis=1)

    def _quant(a: np.ndarray) -> dict:
        q = np.percentile(a, [50, 90, 95, 99, 100])
        return {
            "median": round(float(q[0]), 2),
            "p90": round(float(q[1]), 2),
            "p95": round(float(q[2]), 2),
            "p99": round(float(q[3]), 2),
            "max": round(float(q[4]), 2),
        }

    return {
        "n_sims": n_sims,
        "n_trades": n_tr,
        "n_holdout_trading_days": int(n_days),
        "n_active_trading_days": int(len(active_days)),
        "mean_trades_per_active_day": round(float(n_tr / max(1, len(active_days))), 2),
        "risk_per_trade_pct": risk_per_trade_pct,
        "daily_loss_limit_pct": daily_loss_limit_pct,
        "observed_holdout": {
            "max_dd_R": round(obs_dd_r, 2),
            "max_dd_linear_pct": round(obs_dd_r * risk_per_trade_pct, 2),
            "max_dd_compounded_pct": round(obs_dd_comp_pct, 2),
            "longest_loss_streak": int(obs_streak),
            "worst_single_day_entry_R": round(float(np.min(daily_r)), 2),
            "worst_single_day_exit_R": round(float(np.min(daily_r_exit)), 2),
            "days_hitting_3pct_halt": obs_halt_days,
            "days_hitting_3pct_halt_by_exit_day": obs_halt_days_exit,
            "prob_halt_per_active_day_pct": round(obs_halt_days / max(1, len(active_days)) * 100.0, 2),
            "prob_halt_per_trading_day_pct": round(obs_halt_days / max(1, n_days) * 100.0, 2),
        },
        "perm_10000_trade_reshuffle": {
            "max_dd_R": _quant(dd_r_perm),
            "max_dd_linear_pct": _quant(dd_r_perm * risk_per_trade_pct),
            "max_dd_compounded_pct": _quant(dd_comp_perm),
            "longest_loss_streak": _quant(streak_perm.astype(float)),
            "prob_dd_comp_ge_20pct": round(float(np.mean(dd_comp_perm >= 20.0) * 100.0), 2),
            "prob_dd_comp_ge_50pct": round(float(np.mean(dd_comp_perm >= 50.0) * 100.0), 2),
        },
        "block_day_10000_resample": {
            "max_dd_R": _quant(dd_r_dayboot),
            "max_dd_linear_pct": _quant(dd_r_dayboot * risk_per_trade_pct),
            "halt_3pct_days_in_6m": _quant(halt_days_sim.astype(float)),
            "prob_hit_3pct_at_least_once_in_6m_pct": round(float(np.mean(halt_days_sim >= 1) * 100.0), 2),
            "prob_hit_3pct_at_least_once_in_6m_exit_day_pct": round(float(np.mean(halt_days_exit_sim >= 1) * 100.0), 2),
        },
    }


def main() -> None:
    t0 = time.perf_counter()
    frozen = json.loads(FROZEN_SPECS_PATH.read_text(encoding="utf-8"))
    cost_json = load_cost_scenarios()

    print("Opening locked 6-month holdout (ONE-SHOT) with SHA256 verification...")
    df_full, ho_start, ho_meta = load_full_closed_hfm_with_holdout_verification()
    print("HOLDOUT SHA256 VERIFIED:", ho_meta)

    # Holdout descriptive price/vol context (transparency only — zero tuning!)
    ho_slice = df_full.iloc[ho_start:]
    feat = compute_full_causal_features_authorized(df_full, ho_start)
    arr_desk = compute_desk_indicators_and_signals(df_full, digits=2, verify_n=0)

    # Full-prefix exact parity verification against desk.market.snapshot() + desk.agents.run_desk_quant()
    # across 100 random holdout bars (using true full prefix [:t+1], avoiding 2000-bar rolling float drift)
    df_snap = df_full[["open", "high", "low", "close", "volume"]].copy()
    df_snap.index = df_full["ts_utc"].dt.tz_localize(None)
    rng_v = np.random.default_rng(20260607)
    act_map = {"BUY": 1, "SELL": -1, "HOLD": 0}
    chk_bars = np.sort(rng_v.choice(np.arange(ho_start, len(df_full)), size=100, replace=False))
    for tb in chk_bars:
        sp_pts = float(df_full["spread"].iloc[tb])
        sub_p = df_snap.iloc[: tb + 1].copy()
        sub_p.attrs["hfm_live"] = {
            "source": "HFM", "timeframe": "M5", "digits": 2,
            "bid": round(float(arr_desk["close"][tb]), 2),
            "ask": round(float(arr_desk["close"][tb] + sp_pts * 0.01), 2),
            "spread_points": sp_pts,
            "bar_time": df_snap.index[tb].strftime("%Y-%m-%d %H:%M"),
        }
        sn_p = desk_market.snapshot(sub_p)
        q_p = desk_agents.run_desk_quant("XAUUSD", str(arr_desk["utc_date"][tb]), sn_p)
        assert act_map[q_p["action"]] == int(arr_desk["action"][tb]), f"Action parity mismatch at bar {tb}"
        assert abs(float(sn_p["atr14"]) - round(float(arr_desk["atr14"][tb]), 2)) <= 0.01 + 1e-9
    print("Full-prefix desk.market.snapshot + run_desk_quant parity PASSED (100/100 holdout bars).")
    ho_dates = np.unique(feat["utc_date"][ho_start:])

    ho_atr = feat["atr14"][ho_start:]
    ho_context = {
        "open_first_bar_usd": round(float(ho_slice["open"].iloc[0]), 2),
        "close_last_bar_usd": round(float(ho_slice["close"].iloc[-1]), 2),
        "buy_and_hold_return_pct": round(float((ho_slice["close"].iloc[-1] / ho_slice["open"].iloc[0] - 1.0) * 100.0), 2),
        "high_usd": round(float(ho_slice["high"].max()), 2),
        "low_usd": round(float(ho_slice["low"].min()), 2),
        "median_atr14_usd": round(float(np.nanmedian(ho_atr)), 4),
        "median_spread_raw_pts": round(float(np.nanmedian(ho_slice["spread"])), 2),
        "p90_spread_raw_pts": round(float(np.nanpercentile(ho_slice["spread"], 90)), 2),
        "n_trading_days": int(len(ho_dates)),
    }
    print("Holdout market context:", ho_context)

    sc_map = {
        "gross": None,
        "normal": build_scenario_arrays(df_full, cost_json, "normal"),
        "buruk": build_scenario_arrays(df_full, cost_json, "buruk"),
        "sangat_buruk": build_scenario_arrays(df_full, cost_json, "sangat_buruk"),
    }

    # Build the 5 frozen systems to evaluate ONE-SHOT
    systems_meta = []
    for ref in frozen["frozen_reference_specs_top3_for_optional_phase7_null_confirmation"]:
        systems_meta.append({
            "id": ref["strategy"],
            "kind": "frozen_phase5_ref",
            "params": ref["frozen_params_from_pre_20250820_histdata"],
            "flat_ny_min": ref["flat_ny_min"],
            "phase5_status": ref["phase5_status"],
        })
    systems_meta.append({"id": "BASELINE_run_desk_quant_Fixed", "kind": "desk_fixed", "params": {"sl_mult": 1.5, "rr": 2.0}, "flat_ny_min": None, "phase5_status": "TERBANTAH"})
    systems_meta.append({"id": "BASELINE_run_desk_quant_TacticsRouter_IVT", "kind": "desk_router_ivt", "params": {"tactics_rl": "default_IVT"}, "flat_ny_min": None, "phase5_status": "TERBANTAH"})
    systems_meta.append({"id": "BASELINE_run_desk_quant_TacticsRouter_ConsSL", "kind": "desk_router_consSL", "params": {"tactics_rl": "default_SL_first"}, "flat_ny_min": None, "phase5_status": "TERBANTAH"})

    # Cache random pools by (sl_mult, rr, flat_ny_min) for exact hour-matched MC under buruk
    pool_cache: dict[tuple, tuple[np.ndarray, np.ndarray]] = {}

    def _get_pool(sl_m: float, rr: float, flat_ny: int | None) -> tuple[np.ndarray, np.ndarray]:
        key = (round(sl_m, 4), round(rr, 4), flat_ny)
        if key not in pool_cache:
            pool_cache[key] = precompute_holdout_random_pool(feat, sc_map["buruk"], ho_start, sl_m, rr, flat_ny)
        return pool_cache[key]

    results = {}
    for sys_i, sm in enumerate(systems_meta):
        sid = sm["id"]
        kind = sm["kind"]
        per_sc = {}
        trades_by_sc = {}

        if kind == "frozen_phase5_ref":
            sig, sl_m, rr, flat_m = generate_strategy_signals(sid, sm["params"], feat)
            assert flat_m == sm["flat_ny_min"]
            for sc in SCENARIOS:
                trs = simulate_strategy_live(feat, sig, sl_m, rr, flat_m, sc_map[sc], start_bar=ho_start)["trades"]
                # Verify ZERO trades entered before holdout_start!
                assert all(x["t"] >= ho_start for x in trs), f"Pre-holdout trade leaked in {sid}!"
                trs = enrich_trades_with_month_hour(trs, feat)
                trades_by_sc[sc] = trs
                per_sc[sc] = summarize_trades_f5(trs, ho_dates, n_boot=2000)
            rb_p, rs_p = _get_pool(sl_m, rr, flat_m)
            mc_pool_note = f"exact_fixed_sl{sl_m}_rr{rr}_flat{flat_m}"
        else:
            d_mode = "fixed_market" if kind == "desk_fixed" else ("tactical_router_ivt" if kind == "desk_router_ivt" else "tactical_router_consSL")
            for sc in SCENARIOS:
                trs = simulate_desk_quant_live_holdout(arr_desk, feat, sc_map[sc], ho_start, mode=d_mode)
                assert all(x["t"] >= ho_start for x in trs), f"Pre-holdout trade leaked in {sid}!"
                trades_by_sc[sc] = trs
                per_sc[sc] = summarize_trades_f5(trs, ho_dates, n_boot=2000)
            if kind == "desk_fixed":
                rb_p, rs_p = _get_pool(1.5, 2.0, None)
                mc_pool_note = "exact_fixed_sl1.5_rr2.0_noflat"
            else:
                rb_p, rs_p, r_meta = precompute_holdout_router_pool(arr_desk, feat, sc_map["buruk"], ho_start, conservative_stop_trigger=(kind == "desk_router_consSL"))
                mc_pool_note = f"exact_tactics_router_{kind}_fillB={r_meta['fill_rate_buy_pct']}%_fillS={r_meta['fill_rate_sell_pct']}%"

        tr_buruk = trades_by_sc["buruk"]
        st_buruk = per_sc["buruk"]
        mc_buruk = run_holdout_random_mc(tr_buruk, feat, ho_start, rb_p, rs_p, n_iter=2000, seed=7000 + sys_i)
        mc_buruk["pool_geometry"] = mc_pool_note
        mo_diag = monthly_and_leave_best_month_out(tr_buruk, ho_dates)
        sim_10k_buruk = simulate_10000_trade_sequences(tr_buruk, ho_dates, 1.5, 3.0, n_sims=10000, seed=9000 + sys_i)
        sim_10k_normal = simulate_10000_trade_sequences(trades_by_sc["normal"], ho_dates, 1.5, 3.0, n_sims=10000, seed=9500 + sys_i)

        # Side & outcome diagnostics on buruk
        side_diag = {}
        for sd_lbl, sd_val in (("BUY", 1), ("SELL", -1)):
            sub_r = [x["r_mult"] for x in tr_buruk if x["side"] == sd_val]
            side_diag[sd_lbl] = {
                "n": len(sub_r),
                "wr_pct": round(float(np.mean(np.array(sub_r) > 0) * 100.0), 2) if sub_r else 0.0,
                "mean_R": round(float(np.mean(sub_r)), 4) if sub_r else None,
                "total_R": round(float(np.sum(sub_r)), 2) if sub_r else 0.0,
            }
        out_counts = {}
        for tr in tr_buruk:
            oc = str(tr["outcome"])
            out_counts[oc] = out_counts.get(oc, 0) + 1

        # Evaluate ALL 4 BRIEF.md Phase 7 Pass Criteria strictly on `buruk`
        c1_ci = (st_buruk["n"] > 0) and (not math.isnan(st_buruk["ci95_daily"][0])) and (st_buruk["ci95_daily"][0] > 0.0) and (not math.isnan(st_buruk["ci95_weekly"][0])) and (st_buruk["ci95_weekly"][0] > 0.0)
        c2_mc = (st_buruk["n"] > 0) and ("mc_50_50" in mc_buruk) and (mc_buruk["mc_50_50"]["emp_pval_greater"] < 0.05) and (mc_buruk["mc_side_matched"]["emp_pval_greater"] < 0.05)
        c3_n200 = st_buruk["n"] >= 200
        lbmo_r = mo_diag["leave_best_month_out"].get("mean_R", float("nan"))
        c4_month = (not math.isnan(lbmo_r)) and (lbmo_r > 0.0)

        if not c3_n200:
            # Explicit BRIEF.md Fase 7 rule: "Kalau trade kurang dari 200, tulis BELUM TERBUKTI."
            f7_verdict = "BELUM TERBUKTI"
            perc_status = "BELUM DIKETAHUI"
        elif c1_ci and c2_mc and c3_n200 and c4_month:
            f7_verdict = "LULUS (TERBUKTI)"
            perc_status = "TERBUKTI"
        else:
            f7_verdict = "GAGAL (TERBANTAH)"
            perc_status = "TERBANTAH"

        results[sid] = {
            "params": sm["params"],
            "phase5_prior_status": sm["phase5_status"],
            "by_scenario": per_sc,
            "side_breakdown_buruk": side_diag,
            "outcome_counts_buruk": out_counts,
            "monte_carlo_buruk_B2000": mc_buruk,
            "monthly_and_lbmo_buruk": mo_diag,
            "risk_10000_buruk": sim_10k_buruk,
            "risk_10000_normal": sim_10k_normal,
            "phase7_gates_buruk": {
                "gate1_ci95_lo_gt_0": bool(c1_ci),
                "gate2_beats_random_p_lt_005": bool(c2_mc),
                "gate3_n_ge_200": bool(c3_n200),
                "gate4_leave_best_month_out_gt_0": bool(c4_month),
                "verdict_fase7": f7_verdict,
                "percobaan_status_label": perc_status,
            },
        }

    # Passive benchmarks on holdout for transparent regime context
    ab_sig = np.where((feat["session_dst"] != "rollover_dead") & (feat["utc_min"] >= 420) & (feat["utc_min"] < 990), 1, 0).astype(np.int8)
    as_sig = (-ab_sig).astype(np.int8)
    passive_ho = {
        "always_BUY_intraday_flat_2atr_2r": {
            sc: summarize_trades_f5(simulate_strategy_live(feat, ab_sig, 2.0, 2.0, 1000, sc_map[sc], start_bar=ho_start)["trades"], ho_dates, n_boot=2000)
            for sc in SCENARIOS
        },
        "always_SELL_intraday_flat_2atr_2r": {
            sc: summarize_trades_f5(simulate_strategy_live(feat, as_sig, 2.0, 2.0, 1000, sc_map[sc], start_bar=ho_start)["trades"], ho_dates, n_boot=2000)
            for sc in SCENARIOS
        },
    }

    final_doc = {
        "schema_version": "1.0",
        "executed_utc": "2026-12-29",
        "one_shot_integrity_statement": "Executed ONCE on locked 6-month holdout using exact frozen specs from KANDIDAT_BEKU_FASE7.json. Zero post-hoc edits.",
        "holdout_meta": ho_meta,
        "holdout_market_context": ho_context,
        "systems": results,
        "passive_holdout_benchmarks": passive_ho,
    }
    (OUT_DIR / "fase7a_holdout_results.json").write_text(json.dumps(final_doc, indent=2), encoding="utf-8")

    # Build percobaan_fase7_kuant.csv matching riset/percobaan.csv exact 16-column schema
    rows = []
    for idx_s, (sid, robj) in enumerate(results.items(), start=1):
        sb = robj["by_scenario"]["buruk"]
        sn_ = robj["by_scenario"]["normal"]
        sg = robj["by_scenario"]["gross"]
        ssb = robj["by_scenario"]["sangat_buruk"]
        mc = robj["monte_carlo_buruk_B2000"]
        mo = robj["monthly_and_lbmo_buruk"]
        rk = robj["risk_10000_buruk"]
        gt = robj["phase7_gates_buruk"]
        assert gt["percobaan_status_label"] in VALID_PERCOBAAN_STATUSES
        p_halt_6m = rk["block_day_10000_resample"]["prob_hit_3pct_at_least_once_in_6m_pct"] if "block_day_10000_resample" in rk else None
        dd_p95 = rk["perm_10000_trade_reshuffle"]["max_dd_R"]["p95"] if "perm_10000_trade_reshuffle" in rk else None
        stk_p95 = rk["perm_10000_trade_reshuffle"]["longest_loss_streak"]["p95"] if "perm_10000_trade_reshuffle" in rk else None
        p_mc50 = f"{mc['mc_50_50']['emp_pval_greater']:.3f}" if "mc_50_50" in mc else "NA"
        lbmo_str = f"{mo['leave_best_month_out'].get('mean_R', float('nan')):+.4f}R" if mo["leave_best_month_out"].get("n", 0) > 0 else "NA"
        rows.append({
            "exp_id": f"F7A-{idx_s:02d}",
            "fase": "fase7",
            "agen": "kuant",
            "tanggal_utc": "2026-12-29",
            "hipotesis": f"Sistem beku {sid} lulus seluruh 4 syarat Ujian Akhir holdout 6 bulan di skenario buruk",
            "strategi_atau_uji": f"holdout_oneshot_{sid}",
            "parameter": json.dumps(robj["params"]),
            "periode_data": "2026-06-07..2026-12-07 (HOLDOUT 6 bln, 35.722 bar)",
            "skenario_biaya": "buruk",
            "n_sampel": int(sb["n"]),
            "metrik_utama": (
                f"buruk={sb['mean_R']:+.4f}R (tot={sb['total_R']:+.1f}R, WR={sb['wr_pct']}%, PF={sb['pf']}); "
                f"gross={sg['mean_R']:+.4f}R, normal={sn_['mean_R']:+.4f}R, sgt_brk={ssb['mean_R']:+.4f}R; "
                f"MC50 p={p_mc50}; LBMO={lbmo_str}"
            ),
            "ci95_bawah": sb["ci95_daily"][0],
            "ci95_atas": sb["ci95_daily"][1],
            "status": gt["percobaan_status_label"],
            "catatan": (
                f"Putusan Fase 7: {gt['verdict_fase7']}. CI95 mingguan={sb['ci95_weekly']}; "
                f"10k sim p95 MaxDD={dd_p95}R, p95 streak={stk_p95}, P(halt 3% >=1x/6bln)={p_halt_6m}%."
            ),
            "script": "run_fase7a_holdout_oneshot.py",
        })

    df_p = pd.DataFrame(rows)
    expected_cols = [
        "exp_id", "fase", "agen", "tanggal_utc", "hipotesis", "strategi_atau_uji",
        "parameter", "periode_data", "skenario_biaya", "n_sampel", "metrik_utama",
        "ci95_bawah", "ci95_atas", "status", "catatan", "script",
    ]
    assert list(df_p.columns) == expected_cols
    df_p.to_csv(OUT_DIR / "percobaan_fase7_kuant.csv", index=False)

    print(f"\n=== FASE 7A ONE-SHOT HOLDOUT RESULTS ({time.perf_counter() - t0:.2f}s) ===")
    for sid, robj in results.items():
        sb = robj["by_scenario"]["buruk"]
        sg = robj["by_scenario"]["gross"]
        sn_ = robj["by_scenario"]["normal"]
        ssb = robj["by_scenario"]["sangat_buruk"]
        mc = robj["monte_carlo_buruk_B2000"]
        mo = robj["monthly_and_lbmo_buruk"]
        rk = robj["risk_10000_buruk"]
        gt = robj["phase7_gates_buruk"]
        print(f"\n[{sid}] -> VERDICT: {gt['verdict_fase7']} (gates={gt})")
        print(f"  buruk : n={sb['n']:3d} WR={sb['wr_pct']:5.2f}% mean_R={sb['mean_R']:+.4f} tot={sb['total_R']:+6.1f}R PF={sb['pf']:.3f} CI_d={sb['ci95_daily']} CI_w={sb['ci95_weekly']}")
        print(f"  G/N/SB: gross={sg['mean_R']:+.4f}R (n={sg['n']}) | normal={sn_['mean_R']:+.4f}R (n={sn_['n']}) | sgt_buruk={ssb['mean_R']:+.4f}R (n={ssb['n']})")
        if "mc_50_50" in mc:
            print(f"  MC2000 ({mc.get('pool_geometry','')}): 50/50 mean={mc['mc_50_50']['mc_mean_R']:+.4f} pct={mc['mc_50_50']['real_percentile']}% p_ge={mc['mc_50_50']['emp_pval_greater']:.4f} | side-matched mean={mc['mc_side_matched']['mc_mean_R']:+.4f} pct={mc['mc_side_matched']['real_percentile']}% p_ge={mc['mc_side_matched']['emp_pval_greater']:.4f}")
        print(f"  Months: {mo['by_month']} | LBMO (ex {mo['best_month']}): mean_R={mo['leave_best_month_out'].get('mean_R', float('nan')):+.4f}R CI_d={mo['leave_best_month_out'].get('ci95_daily')}")
        if "observed_holdout" in rk:
            print(f"  10kSim: obsDD={rk['observed_holdout']['max_dd_R']}R ({rk['observed_holdout']['max_dd_compounded_pct']}% comp) stk={rk['observed_holdout']['longest_loss_streak']} haltDays={rk['observed_holdout']['days_hitting_3pct_halt']}/{rk['n_active_trading_days']} ({rk['observed_holdout']['prob_halt_per_active_day_pct']}%) | perm p50/p95/p99 DD_R={rk['perm_10000_trade_reshuffle']['max_dd_R']['median']}/{rk['perm_10000_trade_reshuffle']['max_dd_R']['p95']}/{rk['perm_10000_trade_reshuffle']['max_dd_R']['p99']} | stk p50/p95/p99={rk['perm_10000_trade_reshuffle']['longest_loss_streak']['median']}/{rk['perm_10000_trade_reshuffle']['longest_loss_streak']['p95']}/{rk['perm_10000_trade_reshuffle']['longest_loss_streak']['p99']} | P(3% halt >=1x/6m)={rk['block_day_10000_resample']['prob_hit_3pct_at_least_once_in_6m_pct']}%")
        else:
            print(f"  10kSim: {rk}")

    print("\nPASSIVE BENCHMARKS ON HOLDOUT (buruk):")
    for pk, pv in passive_ho.items():
        print(f"  {pk}: G={pv['gross']['mean_R']:+.4f}R | B={pv['buruk']['mean_R']:+.4f}R CI_d={pv['buruk']['ci95_daily']} (n={pv['buruk']['n']})")


if __name__ == "__main__":
    main()
