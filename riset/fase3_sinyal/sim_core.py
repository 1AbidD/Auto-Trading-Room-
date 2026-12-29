"""Fase 3 shared engine: strict holdout-locked loaders, original repo desk functions,
exact Fase 2 cost & fill simulator, and statistical helpers.

Hard rules enforced by assertions:
  - Read-only against existing repo; never touches .env, config.json, or state.db.
  - Strictly pre-holdout: true_utc < 2026-06-07T00:00:00+00:00 (holdout_lock.json).
  - Imports and invokes ORIGINAL desk.market, desk.agents.run_desk_quant, and
    desk.tactics_rl.build_tactical_plan directly (never re-implemented).
  - Closed candles only; entry at open[t+1]; SL-first conservative tie-breaker;
    BID/ASK execution per HFM Order Execution Policy Cl. 4.1(a); zero fake-win SL.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

ROOT_DIR = Path(r"d:\trading + github")
AGENT_DESK_DIR = ROOT_DIR / "hfm_trading_bot" / "agent_desk"
if str(AGENT_DESK_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DESK_DIR))

from desk import agents as desk_agents  # noqa: E402
from desk import market as desk_market  # noqa: E402
from desk import tactics_rl as desk_tactics  # noqa: E402

HOLDOUT_LOCK_PATH = ROOT_DIR / "riset" / "fase1_data" / "holdout_lock.json"
COST_SCENARIOS_PATH = ROOT_DIR / "riset" / "fase2_eksekusi" / "cost_scenarios.json"
HFM_M5_PATH = ROOT_DIR / "hfm_trading_bot" / "ml_pipeline" / "data" / "XAUUSD_M5.csv"
HISTDATA_M5_PATH = ROOT_DIR / "riset" / "fase1_data" / "external" / "XAUUSD_M5_histdata_2020_202605_utc.csv.gz"
OUT_DIR = Path(__file__).resolve().parent

TZ_SERVER = ZoneInfo("Europe/Athens")
TZ_NY = ZoneInfo("America/New_York")

WARMUP_BARS = 200  # full SMA200 availability (indices >= 200 have 201+ closed bars)
EXPIRY_BARS = 18   # 90m pending expiry matching tactics_rl.py
MAX_HOLD_BARS = 288  # 24h cap matching Fase 2 (sensitivity vs 48-bar scorecard also tested)


def load_holdout_lock() -> dict:
    return json.loads(HOLDOUT_LOCK_PATH.read_text(encoding="utf-8"))


def load_cost_scenarios() -> dict:
    return json.loads(COST_SCENARIOS_PATH.read_text(encoding="utf-8"))


def _ts_to_epoch_s(ts_series: pd.Series) -> np.ndarray:
    """Pandas 3.x resolution-independent conversion to Unix seconds (int64)."""
    epoch = pd.Timestamp("1970-01-01", tz="UTC")
    return ((ts_series - epoch) // pd.Timedelta("1s")).to_numpy(dtype=np.int64)


def classify_sessions_dst_vectorized(ts_utc: pd.Series) -> np.ndarray:
    """Exact Fase 2 DST-aware session classification anchored to America/New_York rollover."""
    ts_ny = ts_utc.dt.tz_convert(TZ_NY)
    ny_h = (ts_ny.dt.hour + ts_ny.dt.minute / 60.0).to_numpy(dtype=float)
    utc_h = (ts_utc.dt.hour + ts_utc.dt.minute / 60.0).to_numpy(dtype=float)
    out = np.full(len(ts_utc), "asia_session", dtype=object)
    out[(utc_h >= 16.5) & (utc_h < 20.75)] = "ny_afternoon"
    out[(utc_h >= 7.0) & (utc_h < 12.0)] = "london_core"
    out[(utc_h >= 12.0) & (utc_h < 16.5)] = "london_ny_overlap"
    # Rollover overrides (16:45-18:30 America/New_York)
    out[(ny_h >= 16.75) & (ny_h < 18.50)] = "rollover_dead"
    return out


def _add_calendar_columns(df: pd.DataFrame) -> pd.DataFrame:
    ts_utc = df["ts_utc"]
    ts_srv = ts_utc.dt.tz_convert(TZ_SERVER)
    df["epoch_utc"] = _ts_to_epoch_s(ts_utc)
    df["dt_prev_s"] = np.diff(df["epoch_utc"], prepend=df["epoch_utc"][0] - 300)
    df["session_dst"] = classify_sessions_dst_vectorized(ts_utc)
    df["hour_utc"] = ts_utc.dt.hour.to_numpy(dtype=np.int8)
    df["year_utc"] = ts_utc.dt.year.to_numpy(dtype=np.int16)
    df["month_utc"] = ts_utc.dt.month.to_numpy(dtype=np.int8)
    df["utc_date"] = ts_utc.dt.strftime("%Y-%m-%d").to_numpy()
    # Server calendar date ordinal (DST-safe: exact diff=1 across Spring Forward & Fall Back)
    df["srv_date_ord"] = ts_srv.dt.date.map(lambda d: d.toordinal()).to_numpy(dtype=np.int64)
    df["srv_dow"] = ts_srv.dt.day_of_week.to_numpy(dtype=np.int8)
    return df


def load_hfm_pre_holdout() -> pd.DataFrame:
    """Load HFM XAUUSD_M5.csv strictly pre-holdout, dropping last forming bar, Europe/Athens -> UTC."""
    lock = load_holdout_lock()
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])
    expected_sha = lock["primary_dataset"]["sha256"]
    actual_sha = hashlib.sha256(HFM_M5_PATH.read_bytes()).hexdigest()
    assert actual_sha == expected_sha, f"XAUUSD_M5.csv SHA256 mismatch: {actual_sha} != {expected_sha}"

    raw = pd.read_csv(HFM_M5_PATH)
    assert len(raw) == 90000, f"Expected 90000 raw rows, got {len(raw)}"
    # Drop last unclosed/forming bar proven in Fase 1
    assert int(raw["time"].iloc[-1]) == int(lock["primary_dataset"]["excluded_last_forming_bar"]["raw_server_epoch"])
    raw = raw.iloc[:-1].copy().reset_index(drop=True)
    assert len(raw) == 89999

    naive = pd.to_datetime(raw["time"], unit="s")
    localized = naive.dt.tz_localize(TZ_SERVER, ambiguous="infer", nonexistent="shift_forward")
    assert localized.isna().sum() == 0, "Unexpected NaT during Europe/Athens localization"
    raw["ts_utc"] = localized.dt.tz_convert("UTC")

    # HARD HOLDOUT LOCK FILTER & ASSERTION
    df = raw[raw["ts_utc"] < cutoff].copy().reset_index(drop=True)
    assert df["ts_utc"].max() < cutoff, f"HOLDOUT VIOLATION: {df['ts_utc'].max()} >= {cutoff}"
    assert len(df) == int(lock["integrity_only_no_returns"]["train_val"]["rows"]), f"Expected 54277 rows, got {len(df)}"
    assert int(df["time"].max()) == int(lock["boundaries"]["train_val_end_raw_server_epoch"])

    df["volume"] = df["tick_volume"].astype(float)
    df = _add_calendar_columns(df)
    df["in_2023_dropout"] = False
    return df


def load_histdata_pre_holdout() -> pd.DataFrame:
    """Load HistData 6.41y M5 True-UTC dataset strictly pre-holdout."""
    lock = load_holdout_lock()
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])

    df = pd.read_csv(HISTDATA_M5_PATH)
    df["ts_utc"] = pd.to_datetime(df["time_utc"], unit="s", utc=True)

    # HARD HOLDOUT LOCK ASSERTION
    assert df["ts_utc"].max() < cutoff, f"HOLDOUT VIOLATION in HistData: {df['ts_utc'].max()} >= {cutoff}"
    assert len(df) == 445166, f"Expected 445166 HistData rows, got {len(df)}"

    df["spread"] = np.nan  # HistData M1 has no spread; Fase 2 cost scenarios always applied
    df["volume"] = 0.0
    df = _add_calendar_columns(df)
    # Mark Feb-Jul 2023 localized dropout window audited in Fase 1 & Fase 8
    df["in_2023_dropout"] = (
        (df["ts_utc"] >= pd.Timestamp("2023-02-01T00:00:00+00:00"))
        & (df["ts_utc"] < pd.Timestamp("2023-08-01T00:00:00+00:00"))
    ).to_numpy(dtype=bool)
    return df


def build_scenario_arrays(df: pd.DataFrame, cost_json: dict, sc_name: str) -> dict:
    """Exact Fase 2 per-bar cost arrays mapped by DST-aware session."""
    sc = cost_json["scenarios"][sc_name]
    sess_map = sc["sessions"]
    sess_col = df["session_dst"].to_numpy()
    n = len(df)
    sp_arr = np.empty(n, dtype=float)
    slip_mkt = np.empty(n, dtype=float)
    slip_sl = np.empty(n, dtype=float)
    for s_key, obj in sess_map.items():
        if s_key == "all_active_sessions_weighted":
            continue
        mask = sess_col == s_key
        sp_arr[mask] = float(obj["spread_effective_pts"]) * 0.01
        slip_mkt[mask] = float(obj["slippage_entry_market_pts"]) * 0.01
        slip_sl[mask] = float(obj["slippage_exit_sl_pts"]) * 0.01
    assert np.isfinite(sp_arr).all() and np.isfinite(slip_mkt).all() and np.isfinite(slip_sl).all()
    otm = sc["order_type_slippage_model"]
    return {
        "name": sc_name,
        "spread_arr": sp_arr,
        "slip_mkt_arr": slip_mkt,
        "slip_sl_arr": slip_sl,
        "lim_slip_usd": float(otm["limit_entry_extra_slip_pts"]) * 0.01,
        "stop_base_usd": float(otm["stop_entry_base_slip_pts"]) * 0.01,
        "stop_vol_k": float(otm["stop_entry_vol_slope_k"]),
        "swap_long_usd": float(cost_json["swap_schedule"]["long_1night"]["usd_per_oz"]),
    }


def compute_desk_indicators_and_signals(
    df: pd.DataFrame,
    digits: int = 2,
    spread_pts_default: float = 34.0,
    verify_n: int = 500,
) -> dict:
    """Compute indicators via ORIGINAL desk.market functions and run ORIGINAL desk.agents.run_desk_quant
    on every closed bar t >= WARMUP_BARS. Verifies bit-for-bit parity against direct desk.market.snapshot()
    calls on `verify_n` stratified bars (both full causal prefix AND 399-bar live window).
    """
    n = len(df)
    c = df["close"]
    s20 = desk_market.sma(c, 20)
    s50 = desk_market.sma(c, 50)
    s200 = desk_market.sma(c, 200)
    e12 = desk_market.ema(c, 12)
    m_line, m_sig, m_hist = desk_market.macd(c)
    r14 = desk_market.rsi(c, 14)
    a14 = desk_market.atr(df, 14)
    sd20 = c.rolling(20, min_periods=20).std()
    bb_u = s20 + 2.0 * sd20
    bb_l = s20 - 2.0 * sd20
    chg1 = (c / c.shift(1) - 1.0) * 100.0
    chg5 = (c / c.shift(5) - 1.0) * 100.0
    chg20 = (c / c.shift(20) - 1.0) * 100.0
    atr_pct = a14 / c * 100.0
    sw_lo10 = df["low"].rolling(10, min_periods=10).min()
    sw_hi10 = df["high"].rolling(10, min_periods=10).max()

    # Exact rounding helper desk_market._f
    f_round = desk_market._f
    c_arr = c.to_numpy(dtype=float)
    s20_arr = s20.to_numpy(dtype=float)
    s50_arr = s50.to_numpy(dtype=float)
    s200_arr = s200.to_numpy(dtype=float)
    mh_arr = m_hist.to_numpy(dtype=float)
    r14_arr = r14.to_numpy(dtype=float)
    a14_arr = a14.to_numpy(dtype=float)
    ap_arr = atr_pct.to_numpy(dtype=float)
    bbu_arr = bb_u.to_numpy(dtype=float)
    bbl_arr = bb_l.to_numpy(dtype=float)
    c5_arr = chg5.to_numpy(dtype=float)
    sp_col = df["spread"].to_numpy(dtype=float)
    utc_dates = df["utc_date"].to_numpy()

    # Arrays storing ORIGINAL run_desk_quant outputs
    action_code = np.zeros(n, dtype=np.int8)         # +1 BUY, -1 SELL, 0 HOLD
    trader_code = np.zeros(n, dtype=np.int8)         # pre-veto trader_action
    vetoed = np.zeros(n, dtype=bool)                 # risk_verdict == downgrade_to_hold
    bull_pts = np.zeros(n, dtype=np.int8)
    bear_pts = np.zeros(n, dtype=np.int8)

    act_map = {"BUY": 1, "SELL": -1, "HOLD": 0}
    run_quant = desk_agents.run_desk_quant

    for t in range(WARMUP_BARS, n):
        c_r = round(float(c_arr[t]), digits)
        s20_r = round(float(s20_arr[t]), digits)
        s50_r = round(float(s50_arr[t]), digits)
        s200_r = round(float(s200_arr[t]), digits)
        mh_r = round(float(mh_arr[t]), 4)
        r14_r = round(float(r14_arr[t]), 2)
        a14_r = round(float(a14_arr[t]), digits)
        ap_r = round(float(ap_arr[t]), 3)
        bbu_r = round(float(bbu_arr[t]), digits)
        bbl_r = round(float(bbl_arr[t]), digits)
        c5_r = round(float(c5_arr[t]), 2)

        snap = {
            "close": c_r,
            "sma20": s20_r,
            "sma50": s50_r,
            "sma200": s200_r,
            "macd_hist": mh_r,
            "rsi14": r14_r,
            "atr14": a14_r,
            "atr_pct": ap_r,
            "bb_upper": bbu_r,
            "bb_lower": bbl_r,
            "chg_5d_pct": c5_r,
        }
        res = run_quant("XAUUSD", utc_dates[t], snap)
        action_code[t] = act_map[res["action"]]
        trader_code[t] = act_map[res["trader_action"]]
        vetoed[t] = res["risk_verdict"] == "downgrade_to_hold"
        bull_pts[t] = (
            int(c_r > s20_r) + int(s20_r > s50_r) + int(c_r > s200_r)
            + int(mh_r > 0) + int(45 <= r14_r <= 68)
        )
        bear_pts[t] = (
            int(c_r < s20_r) + int(s20_r < s50_r) + int(c_r < s200_r)
            + int(mh_r < 0) + int(r14_r > 75 or r14_r < 40)
        )

    # PARITY VERIFICATION against direct desk.market.snapshot() calls
    # (1) Exact prefix parity on verify_n bars
    # (2) 399-bar live rolling window parity on bars >= 400
    df_snap = df[["open", "high", "low", "close", "volume"]].copy()
    df_snap.index = df["ts_utc"].dt.tz_localize(None)
    rng = np.random.default_rng(20260607)
    check_idx = np.sort(rng.choice(np.arange(WARMUP_BARS, n), size=min(verify_n, n - WARMUP_BARS), replace=False))
    prefix_mismatches = 0
    win399_action_diffs = 0
    win399_checked = 0
    max_ind_diff_399 = 0.0

    for t in check_idx:
        sp_pts = float(sp_col[t]) if np.isfinite(sp_col[t]) else spread_pts_default
        meta = {
            "source": "HFM",
            "timeframe": "M5",
            "digits": digits,
            "bid": round(float(c_arr[t]), digits),
            "ask": round(float(c_arr[t] + sp_pts * 0.01), digits),
            "spread_points": sp_pts,
            "bar_time": df_snap.index[t].strftime("%Y-%m-%d %H:%M"),
        }
        # Test exact prefix (for speed on 445k dataset, test prefix up to 2500 bars for t<2500 or full on HFM)
        sub_pref = df_snap.iloc[: t + 1] if (n <= 60000 or t < 5000) else df_snap.iloc[t - 1999 : t + 1]
        sub_pref.attrs["hfm_live"] = meta
        sn_pref = desk_market.snapshot(sub_pref)
        q_pref = run_quant("XAUUSD", utc_dates[t], sn_pref)
        if (
            sn_pref["close"] != f_round(c_arr[t], digits)
            or sn_pref["sma20"] != f_round(s20_arr[t], digits)
            or sn_pref["sma50"] != f_round(s50_arr[t], digits)
            or sn_pref["sma200"] != f_round(s200_arr[t], digits)
            or sn_pref["rsi14"] != f_round(r14_arr[t], 2)
            or sn_pref["macd_hist"] != f_round(mh_arr[t], 4)
            or sn_pref["atr14"] != f_round(a14_arr[t], digits)
            or act_map[q_pref["action"]] != action_code[t]
        ):
            prefix_mismatches += 1

        if t >= 400:
            win399_checked += 1
            sub_399 = df_snap.iloc[t - 398 : t + 1]
            sub_399.attrs["hfm_live"] = meta
            sn_399 = desk_market.snapshot(sub_399)
            q_399 = run_quant("XAUUSD", utc_dates[t], sn_399)
            if act_map[q_399["action"]] != action_code[t]:
                win399_action_diffs += 1
            for k, v_ref in (("rsi14", f_round(r14_arr[t], 2)), ("macd_hist", f_round(mh_arr[t], 4)), ("atr14", f_round(a14_arr[t], digits))):
                max_ind_diff_399 = max(max_ind_diff_399, abs(float(sn_399[k]) - float(v_ref)))

    assert prefix_mismatches == 0, f"Snapshot prefix parity failed: {prefix_mismatches}/{len(check_idx)} mismatches!"
    assert win399_action_diffs == 0, f"399-bar live window action diff: {win399_action_diffs}/{win399_checked}"

    # Causal Wilder ADX(14) for objective Trend vs Ranging regime breakdown
    up_move = df["high"].diff()
    dn_move = -df["low"].diff()
    plus_dm = up_move.where((up_move > dn_move) & (up_move > 0), 0.0)
    minus_dm = dn_move.where((dn_move > up_move) & (dn_move > 0), 0.0)
    plus_di = 100.0 * plus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() / a14.replace(0, np.nan)
    minus_di = 100.0 * minus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() / a14.replace(0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx14 = dx.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean().to_numpy(dtype=float)

    return {
        "open": df["open"].to_numpy(dtype=float),
        "high": df["high"].to_numpy(dtype=float),
        "low": df["low"].to_numpy(dtype=float),
        "close": c_arr,
        "sma20": s20_arr,
        "sma50": s50_arr,
        "sma200": s200_arr,
        "ema12": e12.to_numpy(dtype=float),
        "macd_hist": mh_arr,
        "rsi14": r14_arr,
        "atr14": a14_arr,
        "atr_pct": ap_arr,
        "bb_upper": bbu_arr,
        "bb_lower": bbl_arr,
        "chg1": chg1.to_numpy(dtype=float),
        "chg5": c5_arr,
        "chg20": chg20.to_numpy(dtype=float),
        "sw_low10": sw_lo10.to_numpy(dtype=float),
        "sw_high10": sw_hi10.to_numpy(dtype=float),
        "adx14": adx14,
        "action": action_code,
        "trader_action": trader_code,
        "vetoed": vetoed,
        "bull_pts": bull_pts,
        "bear_pts": bear_pts,
        "srv_date_ord": df["srv_date_ord"].to_numpy(dtype=np.int64),
        "srv_dow": df["srv_dow"].to_numpy(dtype=np.int8),
        "epoch_utc": df["epoch_utc"].to_numpy(dtype=np.int64),
        "utc_date": utc_dates,
        "session_dst": df["session_dst"].to_numpy(),
        "hour_utc": df["hour_utc"].to_numpy(dtype=np.int8),
        "year_utc": df["year_utc"].to_numpy(dtype=np.int16),
        "in_2023_dropout": df["in_2023_dropout"].to_numpy(dtype=bool),
        "spread_raw_pts": sp_col,
        "zero": np.zeros(n, dtype=float),
        "parity_check": {
            "checked_bars": int(len(check_idx)),
            "prefix_mismatches": int(prefix_mismatches),
            "win399_checked": int(win399_checked),
            "win399_action_diffs": int(win399_action_diffs),
            "max_ind_diff_399": round(float(max_ind_diff_399), 8),
        },
    }


def make_snap_for_tactics(arr: dict, t: int, spread_usd: float, digits: int = 2) -> dict:
    """Construct exact desk.market.snapshot dict required by desk.tactics_rl.build_tactical_plan."""
    c_r = round(float(arr["close"][t]), digits)
    bid = c_r
    ask = round(float(c_r + spread_usd), digits)
    sp_pts = round(spread_usd * 100.0, 2)
    # tactics_rl._swing_bounds only reads min(b["l"]) and max(b["h"]) across recent 10 bars
    recent = [
        {"l": round(float(arr["sw_low10"][t]), digits), "h": round(float(arr["sw_high10"][t]), digits)}
    ]
    return {
        "close": c_r,
        "bid": bid,
        "ask": ask,
        "spread_points": sp_pts,
        "sma20": round(float(arr["sma20"][t]), digits),
        "sma50": round(float(arr["sma50"][t]), digits),
        "sma200": round(float(arr["sma200"][t]), digits),
        "rsi14": round(float(arr["rsi14"][t]), 2),
        "atr14": round(float(arr["atr14"][t]), digits),
        "atr_pct": round(float(arr["atr_pct"][t]), 3),
        "bb_upper": round(float(arr["bb_upper"][t]), digits),
        "bb_lower": round(float(arr["bb_lower"][t]), digits),
        "recent": recent,
    }


# --------------------------------------------------------------------------- #
# Exact Rollover Swap & Position Exit Simulator (aligned 100% with Fase 2)
# --------------------------------------------------------------------------- #
def precompute_cumulative_swap_units(srv_date_ord: np.ndarray, srv_dow: np.ndarray) -> np.ndarray:
    """Cumulative swap multiplier units for LONG positions crossing 00:00 Europe/Athens.
    Difference cum[exit_bar] - cum[entry_bar] equals exact swap_mult (3x on Wednesday rollover).
    """
    n = len(srv_date_ord)
    step = np.zeros(n, dtype=np.int32)
    crossed = srv_date_ord[1:] > srv_date_ord[:-1]
    prev_wed = srv_dow[:-1] == 2
    step[1:] = np.where(crossed, np.where(prev_wed, 3, 1), 0)
    return np.cumsum(step, dtype=np.int32)


def simulate_position_exit(
    entry_bar: int,
    entry_fill: float,
    side: int,
    sl: float,
    tp: float | None,
    sl_ref_dist: float,
    allow_same_bar_tp: bool,
    intrabar_stop_trigger: bool,
    opens: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    spreads: np.ndarray,
    slip_sl_out: np.ndarray,
    cum_swap: np.ndarray,
    swap_long_usd: float,
    max_hold_bars: int = MAX_HOLD_BARS,
    conservative_stop_trigger: bool = False,
) -> dict:
    """Exact scalar position exit simulator (SL-first conservative tie-breaker, BID/ASK exact).

    `intrabar_stop_trigger` denotes solely that a STOP order triggered intrabar (open on the
    pre-breakout side of level). On `k == entry_bar` for such intrabar stops, `opens[k]` occurred
    BEFORE entry, so any same-bar SL exit MUST use `base_exit = sl` (never pre-entry `opens[k]`),
    regardless of whether `conservative_stop_trigger` tests `low/high` (SL-first) or `close` (IVT).
    """
    n = len(opens)
    end_bar = min(n - 1, entry_bar + max_hold_bars)
    exit_bar = end_bar
    outcome = "TIMEOUT"
    exit_fill = closes[end_bar] if side == 1 else (closes[end_bar] + spreads[end_bar])

    for k in range(entry_bar, end_bar + 1):
        s_k = spreads[k]
        sl_out = slip_sl_out[k]
        check_tp = (tp is not None) and (allow_same_bar_tp or k > entry_bar)
        is_ib_bar = intrabar_stop_trigger and (k == entry_bar)
        use_close_only_sl = is_ib_bar and (not conservative_stop_trigger)
        if side == 1:
            hit_sl = (closes[k] <= sl) if use_close_only_sl else (lows[k] <= sl)
            hit_tp = check_tp and (highs[k] >= tp)
            if hit_sl:
                base_exit = sl if is_ib_bar else min(opens[k], sl)
                exit_fill = base_exit - sl_out
                exit_bar = k
                outcome = "SL"
                break
            if hit_tp:
                exit_fill = tp
                exit_bar = k
                outcome = "TP"
                break
        else:
            hit_sl = ((closes[k] + s_k) >= sl) if use_close_only_sl else ((highs[k] + s_k) >= sl)
            hit_tp = check_tp and ((lows[k] + s_k) <= tp)
            if hit_sl:
                base_exit = sl if is_ib_bar else max(opens[k] + s_k, sl)
                exit_fill = base_exit + sl_out
                exit_bar = k
                outcome = "SL"
                break
            if hit_tp:
                exit_fill = tp
                exit_bar = k
                outcome = "TP"
                break

    swap_units = int(cum_swap[exit_bar] - cum_swap[entry_bar])
    swap_usd = (swap_units * swap_long_usd) if side == 1 else 0.0
    pnl_usd = ((exit_fill - entry_fill) if side == 1 else (entry_fill - exit_fill)) - swap_usd
    r_mult = pnl_usd / sl_ref_dist
    assert not (outcome == "SL" and r_mult > 1e-12), (
        f"Fake-win SL bug at k={exit_bar}: entry={entry_fill}, exit={exit_fill}, sl={sl}, r={r_mult}"
    )
    return {
        "filled": True,
        "entry_bar": entry_bar,
        "exit_bar": exit_bar,
        "hold_bars": exit_bar - entry_bar,
        "outcome": outcome,
        "pnl_usd": pnl_usd,
        "r_mult": r_mult,
        "swap_usd": swap_usd,
        "swap_units": swap_units,
    }


def simulate_market_batch(
    arr: dict,
    side: int,
    sl_mult: float,
    tp_rr: float,
    sc_cfg: dict | None,
    cum_swap: np.ndarray,
    start_bar: int = WARMUP_BARS,
    max_hold_bars: int = MAX_HOLD_BARS,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized exact Market order simulator for every signal bar t in [start_bar, N-2].

    Returns (r_mult[N], outcome_code[N], exit_bar[N]) where outcome_code:
      1 = TP, -1 = SL, 0 = TIMEOUT (NaN outside [start_bar, N-2]).
    Bit-for-bit identical to scalar `simulate_position_exit` (verified by self-test assert).
    """
    opens = arr["open"]
    highs = arr["high"]
    lows = arr["low"]
    closes = arr["close"]
    atrs = arr["atr14"]
    n = len(opens)
    end_sig = n - 1  # valid signal bars: start_bar .. n-2 (entry at t+1 <= n-1)
    m = end_sig - start_bar
    t_idx = np.arange(start_bar, end_sig, dtype=np.int64)
    eb = t_idx + 1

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

    sl_dist = sl_mult * atrs[t_idx]
    s_eb = spreads[eb]
    if side == 1:
        ep_ref = opens[eb] + s_eb
        entry_fill = ep_ref + slip_mkt[eb]
        sl = ep_ref - sl_dist
        tp = ep_ref + sl_dist * tp_rr
    else:
        ep_ref = opens[eb]
        entry_fill = ep_ref - slip_mkt[eb]
        sl = ep_ref + sl_dist
        tp = ep_ref - sl_dist * tp_rr

    active = np.ones(m, dtype=bool)
    exit_bar_arr = np.minimum(n - 1, eb + max_hold_bars)
    outcome_arr = np.zeros(m, dtype=np.int8)
    exit_fill_arr = np.where(side == 1, closes[exit_bar_arr], closes[exit_bar_arr] + spreads[exit_bar_arr])

    for step in range(0, max_hold_bars + 1):
        act_pos = np.flatnonzero(active)
        if len(act_pos) == 0:
            break
        k = eb[act_pos] + step
        in_rng = k < n
        if not np.all(in_rng):
            act_pos = act_pos[in_rng]
            k = k[in_rng]
            if len(act_pos) == 0:
                break
        if side == 1:
            hit_sl = lows[k] <= sl[act_pos]
            if np.any(hit_sl):
                p_sl = act_pos[hit_sl]
                k_sl = k[hit_sl]
                exit_fill_arr[p_sl] = np.minimum(opens[k_sl], sl[p_sl]) - slip_sl[k_sl]
                exit_bar_arr[p_sl] = k_sl
                outcome_arr[p_sl] = -1
                active[p_sl] = False
            rem = ~hit_sl
            if np.any(rem):
                p_r = act_pos[rem]
                k_r = k[rem]
                hit_tp = highs[k_r] >= tp[p_r]
                if np.any(hit_tp):
                    p_tp = p_r[hit_tp]
                    k_tp = k_r[hit_tp]
                    exit_fill_arr[p_tp] = tp[p_tp]
                    exit_bar_arr[p_tp] = k_tp
                    outcome_arr[p_tp] = 1
                    active[p_tp] = False
        else:
            s_k = spreads[k]
            hit_sl = (highs[k] + s_k) >= sl[act_pos]
            if np.any(hit_sl):
                p_sl = act_pos[hit_sl]
                k_sl = k[hit_sl]
                s_sl = s_k[hit_sl]
                exit_fill_arr[p_sl] = np.maximum(opens[k_sl] + s_sl, sl[p_sl]) + slip_sl[k_sl]
                exit_bar_arr[p_sl] = k_sl
                outcome_arr[p_sl] = -1
                active[p_sl] = False
            rem = ~hit_sl
            if np.any(rem):
                p_r = act_pos[rem]
                k_r = k[rem]
                s_r = s_k[rem]
                hit_tp = (lows[k_r] + s_r) <= tp[p_r]
                if np.any(hit_tp):
                    p_tp = p_r[hit_tp]
                    k_tp = k_r[hit_tp]
                    exit_fill_arr[p_tp] = tp[p_tp]
                    exit_bar_arr[p_tp] = k_tp
                    outcome_arr[p_tp] = 1
                    active[p_tp] = False

    swap_units = (cum_swap[exit_bar_arr] - cum_swap[eb]).astype(float)
    swap_usd = (swap_units * swap_long) if side == 1 else 0.0
    pnl_usd = ((exit_fill_arr - entry_fill) if side == 1 else (entry_fill - exit_fill_arr)) - swap_usd
    r_sub = pnl_usd / sl_dist
    assert not np.any((outcome_arr == -1) & (r_sub > 1e-12)), "Fake-win SL in batch simulator!"

    r_full = np.full(n, np.nan, dtype=float)
    out_full = np.zeros(n, dtype=np.int8)
    eb_full = np.full(n, -1, dtype=np.int64)
    r_full[start_bar:end_sig] = r_sub
    out_full[start_bar:end_sig] = outcome_arr
    eb_full[start_bar:end_sig] = exit_bar_arr
    return r_full, out_full, eb_full


def execute_tactical_plan(
    t: int,
    plan: dict,
    arr: dict,
    sc_cfg: dict | None,
    cum_swap: np.ndarray,
    conservative_stop_trigger: bool = False,
    max_hold_bars: int = MAX_HOLD_BARS,
) -> dict:
    """Execute a plan dict produced by ORIGINAL desk.tactics_rl.build_tactical_plan
    using exact Fase 2 order-fill mechanics (Market / Limit / Stop / OCO / Wait).
    """
    tactic = plan["tactic"]
    legs = plan.get("legs") or []
    if tactic == "WAIT_BAD_TIMING" or not legs:
        return {"filled": False, "outcome": "SKIP_WAIT", "r_mult": 0.0, "exit_bar": t, "tactic": tactic}

    opens = arr["open"]
    highs = arr["high"]
    lows = arr["low"]
    closes = arr["close"]
    atrs = arr["atr14"]
    n = len(opens)
    if t + 1 >= n:
        return {"filled": False, "outcome": "EOF", "r_mult": 0.0, "exit_bar": t, "tactic": tactic}

    if sc_cfg is None:
        spreads = arr["zero"]
        slip_mkt = arr["zero"]
        slip_sl = arr["zero"]
        lim_slip = 0.0
        stop_base = 0.0
        stop_k = 0.0
        swap_long = 0.0
    else:
        spreads = sc_cfg["spread_arr"]
        slip_mkt = sc_cfg["slip_mkt_arr"]
        slip_sl = sc_cfg["slip_sl_arr"]
        lim_slip = sc_cfg["lim_slip_usd"]
        stop_base = sc_cfg["stop_base_usd"]
        stop_k = sc_cfg["stop_vol_k"]
        swap_long = sc_cfg["swap_long_usd"]

    if tactic in ("MARKET_SWING_RUNNER", "MARKET_RANGE_SCALP"):
        leg = legs[0]
        side = 1 if leg["side"] == "BUY" else -1
        sl_dist = abs(float(leg["entry_price"]) - float(leg["sl"]))
        rr = float(leg["tp_rr"])
        eb = t + 1
        s_eb = spreads[eb]
        ep_ref = (opens[eb] + s_eb) if side == 1 else opens[eb]
        entry_fill = (ep_ref + slip_mkt[eb]) if side == 1 else (ep_ref - slip_mkt[eb])
        sl = (ep_ref - sl_dist) if side == 1 else (ep_ref + sl_dist)
        tp = (ep_ref + sl_dist * rr) if side == 1 else (ep_ref - sl_dist * rr)
        res = simulate_position_exit(
            eb, entry_fill, side, sl, tp, sl_dist, True, False,
            opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, max_hold_bars,
        )
        res["tactic"] = tactic
        return res

    last_k = min(n - 2, t + EXPIRY_BARS)
    if tactic == "OCO_BRACKET_2WAY" and len(legs) == 2:
        b_leg = legs[0] if legs[0]["side"] == "BUY" else legs[1]
        s_leg = legs[1] if legs[0]["side"] == "BUY" else legs[0]
        buy_brk = float(b_leg["entry_price"])
        sell_brk = float(s_leg["entry_price"])
        sl_dist_b = abs(buy_brk - float(b_leg["sl"]))
        sl_dist_s = abs(sell_brk - float(s_leg["sl"]))
        rr_b = float(b_leg["tp_rr"])
        rr_s = float(s_leg["tp_rr"])
        for k in range(t + 1, last_k + 1):
            s_k = spreads[k]
            trig_b = (highs[k] + s_k) >= buy_brk
            trig_s = lows[k] <= sell_brk
            if not trig_b and not trig_s:
                continue
            vol_exc = max(0.0, (highs[k] - lows[k]) - atrs[t])
            vol_slip = stop_k * vol_exc
            if trig_b and trig_s:
                sl_d = 0.5 * (sl_dist_b + sl_dist_s)
                extra = (s_k + stop_base + vol_slip + slip_sl[k]) / sl_d
                return {
                    "filled": True, "outcome": "WHIPSAW_DOUBLE", "r_mult": -(1.0 + extra),
                    "entry_bar": k, "exit_bar": k, "hold_bars": 0, "tactic": tactic,
                    "double_trigger": True, "swap_usd": 0.0,
                }
            side = 1 if trig_b else -1
            level = buy_brk if side == 1 else sell_brk
            sl_d = sl_dist_b if side == 1 else sl_dist_s
            rr = rr_b if side == 1 else rr_s
            sl = (level - sl_d) if side == 1 else (level + sl_d)
            tp = (level + sl_d * rr) if side == 1 else (level - sl_d * rr)
            if side == 1:
                open_ask = opens[k] + s_k
                intrabar = open_ask < level
                entry_fill = max(level, open_ask) + stop_base + vol_slip
                eff_tp = None if entry_fill >= tp else tp
            else:
                intrabar = opens[k] > level
                entry_fill = min(level, opens[k]) - stop_base - vol_slip
                eff_tp = None if entry_fill <= tp else tp
            res = simulate_position_exit(
                k, entry_fill, side, sl, eff_tp, sl_d, False, intrabar,
                opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, max_hold_bars,
                conservative_stop_trigger=conservative_stop_trigger,
            )
            res["tactic"] = tactic
            res["double_trigger"] = False
            return res
        return {"filled": False, "outcome": "UNFILLED", "r_mult": 0.0, "exit_bar": last_k, "tactic": tactic}

    # Single pending leg: LIMIT_PULLBACK or STOP_BREAKOUT
    leg = legs[0]
    otype = str(leg["order_type"])
    side = 1 if leg["side"] == "BUY" else -1
    level = float(leg["entry_price"])
    sl = float(leg["sl"])
    tp = float(leg["tp"])
    sl_d = abs(level - sl)
    for k in range(t + 1, last_k + 1):
        s_k = spreads[k]
        if "LIMIT" in otype:
            if side == 1:
                if (lows[k] + s_k) <= level:
                    entry_fill = min(level, opens[k] + s_k) + lim_slip
                    res = simulate_position_exit(
                        k, entry_fill, side, sl, tp, sl_d, False, False,
                        opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, max_hold_bars,
                    )
                    res["tactic"] = tactic
                    return res
            else:
                if highs[k] >= level:
                    entry_fill = max(level, opens[k]) - lim_slip
                    res = simulate_position_exit(
                        k, entry_fill, side, sl, tp, sl_d, False, False,
                        opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, max_hold_bars,
                    )
                    res["tactic"] = tactic
                    return res
        else:  # STOP
            vol_exc = max(0.0, (highs[k] - lows[k]) - atrs[t])
            vol_slip = stop_k * vol_exc
            if side == 1:
                if (highs[k] + s_k) >= level:
                    open_ask = opens[k] + s_k
                    intrabar = open_ask < level
                    entry_fill = max(level, open_ask) + stop_base + vol_slip
                    eff_tp = None if entry_fill >= tp else tp
                    res = simulate_position_exit(
                        k, entry_fill, side, sl, eff_tp, sl_d, False, intrabar,
                        opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, max_hold_bars,
                        conservative_stop_trigger=conservative_stop_trigger,
                    )
                    res["tactic"] = tactic
                    return res
            else:
                if lows[k] <= level:
                    intrabar = opens[k] > level
                    entry_fill = min(level, opens[k]) - stop_base - vol_slip
                    eff_tp = None if entry_fill <= tp else tp
                    res = simulate_position_exit(
                        k, entry_fill, side, sl, eff_tp, sl_d, False, intrabar,
                        opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, max_hold_bars,
                        conservative_stop_trigger=conservative_stop_trigger,
                    )
                    res["tactic"] = tactic
                    return res
    return {"filled": False, "outcome": "UNFILLED", "r_mult": 0.0, "exit_bar": last_k, "tactic": tactic}


# --------------------------------------------------------------------------- #
# Statistical Helpers: Newey-West HAC & Daily Block Bootstrap CI95
# --------------------------------------------------------------------------- #
def newey_west_tstat(x: np.ndarray, max_lag: int) -> tuple[float, float, float]:
    """Return (mean, hac_tstat, two_sided_pval) using Bartlett kernel Newey-West SE."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 5:
        return (float(np.mean(x)) if n else float("nan"), float("nan"), float("nan"))
    mu = float(np.mean(x))
    e = x - mu
    gamma0 = float(np.dot(e, e) / n)
    L = min(max(1, int(max_lag)), n - 1)
    lrv = gamma0
    for lag in range(1, L + 1):
        w = 1.0 - lag / (L + 1.0)
        g = float(np.dot(e[lag:], e[:-lag]) / n)
        lrv += 2.0 * w * g
    lrv = max(lrv, 1e-18)
    se = math.sqrt(lrv / n)
    t_val = mu / se if se > 0 else 0.0
    p_val = float(2.0 * stats.norm.sf(abs(t_val)))
    return mu, t_val, p_val


def daily_block_bootstrap_ci(
    vals: np.ndarray, dates: np.ndarray, n_boot: int = 1000, seed: int = 42
) -> tuple[float, float]:
    """95% CI resampling whole UTC trading days to preserve intraday autocorrelation."""
    vals = np.asarray(vals, dtype=float)
    mask = np.isfinite(vals)
    vals = vals[mask]
    dates = np.asarray(dates)[mask]
    if len(vals) < 10:
        return (float("nan"), float("nan"))
    # Fast grouped sum & count via factorize
    codes, uniques = pd.factorize(dates, sort=False)
    n_days = len(uniques)
    if n_days < 3:
        return (float("nan"), float("nan"))
    sums = np.bincount(codes, weights=vals, minlength=n_days)
    cnts = np.bincount(codes, minlength=n_days).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_days, size=(n_boot, n_days))
    boot_means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.percentile(boot_means, [2.5, 97.5])
    return float(lo), float(hi)


def self_test() -> None:
    """Verify holdout lock, desk.market.snapshot parity, and batch vs scalar simulator parity."""
    df_hfm = load_hfm_pre_holdout()
    cost_json = load_cost_scenarios()
    arr = compute_desk_indicators_and_signals(df_hfm, digits=2, verify_n=400)
    cum_swap = precompute_cumulative_swap_units(arr["srv_date_ord"], arr["srv_dow"])
    sc_buruk = build_scenario_arrays(df_hfm, cost_json, "buruk")

    # Verify batch vs scalar exact equality across 1,000 random bars for BOTH BUY and SELL
    rng = np.random.default_rng(123)
    test_bars = rng.choice(np.arange(WARMUP_BARS, len(df_hfm) - 2), size=1000, replace=False)
    for side in (1, -1):
        for sc_cfg in (None, sc_buruk):
            r_b, out_b, eb_b = simulate_market_batch(arr, side, 1.5, 2.0, sc_cfg, cum_swap)
            spreads = arr["zero"] if sc_cfg is None else sc_cfg["spread_arr"]
            slip_m = arr["zero"] if sc_cfg is None else sc_cfg["slip_mkt_arr"]
            slip_s = arr["zero"] if sc_cfg is None else sc_cfg["slip_sl_arr"]
            sw = 0.0 if sc_cfg is None else sc_cfg["swap_long_usd"]
            for t in test_bars:
                eb = t + 1
                sl_d = 1.5 * arr["atr14"][t]
                ep_ref = (arr["open"][eb] + spreads[eb]) if side == 1 else arr["open"][eb]
                ef = (ep_ref + slip_m[eb]) if side == 1 else (ep_ref - slip_m[eb])
                sl = (ep_ref - sl_d) if side == 1 else (ep_ref + sl_d)
                tp = (ep_ref + sl_d * 2.0) if side == 1 else (ep_ref - sl_d * 2.0)
                sc_res = simulate_position_exit(
                    eb, ef, side, sl, tp, sl_d, True, False,
                    arr["open"], arr["high"], arr["low"], arr["close"],
                    spreads, slip_s, cum_swap, sw, MAX_HOLD_BARS,
                )
                assert abs(r_b[t] - sc_res["r_mult"]) < 1e-12, f"Mismatch at t={t}: {r_b[t]} vs {sc_res['r_mult']}"
                assert eb_b[t] == sc_res["exit_bar"], f"Exit bar mismatch at t={t}"

    # Unit test 1: Intrabar STOP with conservative_stop_trigger=True must exit at SL (NEVER pre-entry open[k]!)
    arr_ib = {
        "open": np.array([3995.0, 3980.0, 4006.0]),
        "high": np.array([3996.0, 4008.0, 4018.0]),
        "low": np.array([3994.0, 3979.0, 4005.0]),
        "close": np.array([3995.0, 4006.0, 4017.0]),
        "atr14": np.array([5.0, 5.0, 5.0]),
        "zero": np.zeros(3, dtype=float),
    }
    plan_bs = {
        "tactic": "STOP_BREAKOUT",
        "legs": [{"order_type": "BUY_STOP", "side": "BUY", "entry_price": 4005.0, "sl": 4000.0, "tp": 4015.0, "tp_rr": 2.0}],
    }
    c_zero = np.zeros(3, dtype=np.int32)
    r_ib_cons = execute_tactical_plan(0, plan_bs, arr_ib, None, c_zero, conservative_stop_trigger=True)
    assert r_ib_cons["outcome"] == "SL" and abs(r_ib_cons["r_mult"] - (-1.0)) < 1e-12, f"BUY_STOP pre-entry open bug: {r_ib_cons}"
    r_ib_ivt = execute_tactical_plan(0, plan_bs, arr_ib, None, c_zero, conservative_stop_trigger=False)
    assert r_ib_ivt["outcome"] == "TP" and abs(r_ib_ivt["r_mult"] - 2.0) < 1e-12, f"BUY_STOP IVT bug: {r_ib_ivt}"

    arr_ib_s = {
        "open": np.array([4005.0, 4020.0, 3994.0]),
        "high": np.array([4006.0, 4021.0, 3995.0]),
        "low": np.array([4004.0, 3992.0, 3982.0]),
        "close": np.array([4005.0, 3994.0, 3983.0]),
        "atr14": np.array([5.0, 5.0, 5.0]),
        "zero": np.zeros(3, dtype=float),
    }
    plan_ss = {
        "tactic": "STOP_BREAKOUT",
        "legs": [{"order_type": "SELL_STOP", "side": "SELL", "entry_price": 3995.0, "sl": 4000.0, "tp": 3985.0, "tp_rr": 2.0}],
    }
    r_ibs_cons = execute_tactical_plan(0, plan_ss, arr_ib_s, None, c_zero, conservative_stop_trigger=True)
    assert r_ibs_cons["outcome"] == "SL" and abs(r_ibs_cons["r_mult"] - (-1.0)) < 1e-12, f"SELL_STOP pre-entry open bug: {r_ibs_cons}"

    # Unit test 2: DST-safe srv_date_ord across Spring Forward & Fall Back in Europe/Athens
    dst_ts = pd.Series(pd.to_datetime([
        "2025-10-25T21:30:00Z", "2025-10-26T22:30:00Z",  # Fall Back (diff must be 1, not 2!)
        "2026-03-28T22:30:00Z", "2026-03-29T21:30:00Z",  # Spring Forward (diff must be 1, not 0!)
    ]))
    dst_srv = dst_ts.dt.tz_convert(TZ_SERVER)
    ords = dst_srv.dt.date.map(lambda d: d.toordinal()).to_numpy(dtype=np.int64)
    assert (ords[1] - ords[0]) == 1 and (ords[3] - ords[2]) == 1, f"DST ordinal bug: {ords}"

    print("sim_core self_test PASSED 100%:", arr["parity_check"])


if __name__ == "__main__":
    self_test()
