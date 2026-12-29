"""Fase 2 Task 4: Quantitative Market vs Limit vs Stop Order Simulation & Tactics RL Audit.

Strictly pre-holdout M5 data (true_utc < 2026-06-07T00:00:00+00:00, aligned with
riset/fase1_data/holdout_lock.json). Zero holdout bars touched.

Experiments:
  5A. Controlled unbiased microstructure comparison (Market vs Limit vs Stop):
      - Balanced BUY & SELL setups every 12 M5 bars (1 hr spacing) across active sessions
      - Fixed SL = 1.5x ATR, TP = 2.0R (3.0x ATR), expiry = 18 bars (90m)
      - Measures fill rate (spread-aware vs naive), Limit adverse selection gap,
        Stop negative slippage & gap-through rate, gross vs net E[R] across 3 cost scenarios.
  5B. Direct audit of all 5 active tactics in hfm_trading_bot/agent_desk/desk/tactics_rl.py:
      - Exact entry/SL/TP/expiry geometry from build_tactical_plan
      - Evaluates MARKET_SWING_RUNNER, MARKET_RANGE_SCALP, LIMIT_PULLBACK,
        STOP_BREAKOUT, OCO_BRACKET_2WAY (including same-bar double-trigger whipsaw rate,
        overnight swap hit rate, cost drag in R, and daily block-bootstrap 95% CIs).
"""
from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

OUT_DIR = Path(__file__).resolve().parent
HOLDOUT_LOCK_PATH = Path(r"d:\trading + github\riset\fase1_data\holdout_lock.json")
TZ_SERVER = ZoneInfo("Europe/Athens")
EXPIRY_BARS = 18  # 90 minutes on M5 (exact tactics_rl.py expiry_min=90)
MAX_HOLD_BARS = 288  # 24h cap if neither SL nor TP hit (tracks overnight swaps accurately)


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Exact market.py indicator formulas computed strictly from closed bars <= t."""
    c = df["close"]
    df["sma20"] = c.rolling(20, min_periods=20).mean()
    df["sma50"] = c.rolling(50, min_periods=50).mean()
    sd20 = c.rolling(20, min_periods=20).std()
    df["bb_upper"] = df["sma20"] + 2.0 * sd20
    df["bb_lower"] = df["sma20"] - 2.0 * sd20
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rs = up / dn.replace(0, np.nan)
    df["rsi14"] = (100.0 - 100.0 / (1.0 + rs)).where(dn != 0, 100.0).where(up.notna())
    # 10-bar swing low/high matching market.py recent = df.tail(10)
    df["sw_low10"] = df["low"].rolling(10, min_periods=10).min()
    df["sw_high10"] = df["high"].rolling(10, min_periods=10).max()
    # Precompute server calendar date & weekday for exact 00:00 Europe/Athens rollover swap
    ts_srv = df["ts_utc"].dt.tz_convert(TZ_SERVER)
    df["srv_date_ord"] = ts_srv.dt.date.map(lambda x: x.toordinal()).to_numpy(dtype=np.int64)
    df["srv_dow"] = ts_srv.dt.day_of_week.to_numpy(dtype=np.int8)  # 2 = Wednesday
    df["utc_date_str"] = df["ts_utc"].dt.strftime("%Y-%m-%d")
    return df


def count_rollover_swap_usd(
    entry_bar: int,
    exit_bar: int,
    side: int,
    srv_date_ord: np.ndarray,
    srv_dow: np.ndarray,
    swap_long_usd: float,
) -> tuple[float, int]:
    """Count exact overnight rollovers (00:00 Europe/Athens crossings) & USD swap cost."""
    if exit_bar <= entry_bar:
        return 0.0, 0
    nights = 0
    swap_mult = 0
    prev_d = srv_date_ord[entry_bar]
    prev_dow = srv_dow[entry_bar]
    for m in range(entry_bar + 1, exit_bar + 1):
        cur_d = srv_date_ord[m]
        if cur_d > prev_d:
            nights += 1
            # Wednesday rollover -> triple swap (3x)
            swap_mult += 3 if prev_dow == 2 else 1
        prev_d = cur_d
        prev_dow = srv_dow[m]
    cost = (swap_mult * swap_long_usd) if side == 1 else 0.0
    return cost, nights


def simulate_position_exit(
    entry_bar: int,
    entry_fill: float,
    side: int,  # +1 BUY, -1 SELL
    sl: float,
    tp: float | None,
    sl_ref_dist: float,
    allow_same_bar_tp: bool,
    intrabar_stop_trigger: bool,
    conservative_stop_trigger: bool,
    opens: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    spreads: np.ndarray,
    slip_sl_out: np.ndarray,
    srv_date_ord: np.ndarray,
    srv_dow: np.ndarray,
    swap_long_usd: float,
) -> dict:
    """Walk forward from entry_bar until SL, TP, or MAX_HOLD_BARS.

    Conservative tie-breaker (BRIEF.md): if SL and TP both touch on same bar, SL hits first.
    Short exits evaluate at ASK = BID + spread (HFM Order Execution Policy Clause 4.1(a)).
    On trigger bar `k == entry_bar`:
      - For MARKET, LIMIT, or gap-open STOP (`intrabar_stop_trigger=False`): `opens[k]` is at/after
        entry, so gap-through-SL exits at `min(opens[k], sl)` (BUY) / `max(opens[k]+s_k, sl)` (SELL).
      - For intrabar-triggered STOP (`intrabar_stop_trigger=True`, e.g. BUY_STOP with open < level):
        `opens[k]` occurred BEFORE breakout entry, so any same-bar SL exits at `sl` (never pre-entry
        `opens[k]`). If `conservative_stop_trigger=False` (IVT-close bound), only `close[k] <= sl`
        triggers same-bar SL; if `True` (strict SL-first bound), `low[k] <= sl` triggers same-bar SL.
    """
    n = len(opens)
    end_bar = min(n - 1, entry_bar + MAX_HOLD_BARS)
    exit_bar = end_bar
    outcome = "TIMEOUT"
    exit_fill = closes[end_bar] if side == 1 else (closes[end_bar] + spreads[end_bar])
    sl_slip_extra = 0.0

    for k in range(entry_bar, end_bar + 1):
        s_k = spreads[k]
        sl_out = slip_sl_out[k]
        check_tp = (tp is not None) and (allow_same_bar_tp or k > entry_bar)
        is_intrabar_stop_bar = intrabar_stop_trigger and (k == entry_bar)
        use_close_only_sl = is_intrabar_stop_bar and (not conservative_stop_trigger)
        if side == 1:
            hit_sl = (closes[k] <= sl) if use_close_only_sl else (lows[k] <= sl)
            hit_tp = check_tp and (highs[k] >= tp)
            if hit_sl:
                base_exit = sl if is_intrabar_stop_bar else min(opens[k], sl)
                exit_fill = base_exit - sl_out
                sl_slip_extra = sl - exit_fill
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
                base_exit = sl if is_intrabar_stop_bar else max(opens[k] + s_k, sl)
                exit_fill = base_exit + sl_out
                sl_slip_extra = exit_fill - sl
                exit_bar = k
                outcome = "SL"
                break
            if hit_tp:
                exit_fill = tp
                exit_bar = k
                outcome = "TP"
                break

    swap_usd, nights = count_rollover_swap_usd(
        entry_bar, exit_bar, side, srv_date_ord, srv_dow, swap_long_usd
    )
    pnl_usd = ((exit_fill - entry_fill) if side == 1 else (entry_fill - exit_fill)) - swap_usd
    r_mult = pnl_usd / sl_ref_dist
    assert not (outcome == "SL" and r_mult > 1e-12), (
        f"Fake-win SL detected at k={exit_bar} (entry_bar={entry_bar}, side={side}): "
        f"entry_fill={entry_fill}, exit_fill={exit_fill}, sl={sl}, r_mult={r_mult}"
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
        "nights": nights,
        "sl_slip_extra_usd": sl_slip_extra,
    }


def daily_block_bootstrap_ci(
    r_vals: np.ndarray, dates: np.ndarray, n_boot: int = 1000, seed: int = 42
) -> tuple[float, float]:
    """Block bootstrap 95% CI resampling whole UTC trading days."""
    if len(r_vals) < 10:
        return (float("nan"), float("nan"))
    df_tmp = pd.DataFrame({"r": r_vals, "d": dates})
    day_sums = df_tmp.groupby("d")["r"].agg(["sum", "count"])
    sums = day_sums["sum"].to_numpy(dtype=float)
    cnts = day_sums["count"].to_numpy(dtype=float)
    n_days = len(sums)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_days, size=(n_boot, n_days))
    boot_means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.percentile(boot_means, [2.5, 97.5])
    return round(float(lo), 4), round(float(hi), 4)


def run_single_order(
    t: int,
    order_kind: str,  # MARKET | LIMIT | STOP
    side: int,        # +1 BUY, -1 SELL
    level: float,     # target entry level (ignored for MARKET)
    sl_dist: float,
    rr: float,
    spread_aware_limit: bool,
    arrays: dict,
    sc_cfg: dict | None,  # None => GROSS zero-cost benchmark
    conservative_stop_trigger: bool = False,
) -> dict:
    opens = arrays["open"]
    highs = arrays["high"]
    lows = arrays["low"]
    closes = arrays["close"]
    atrs = arrays["atr14"]
    n = len(opens)

    if sc_cfg is None:
        spreads = arrays["zero"]
        slip_mkt = arrays["zero"]
        slip_sl = arrays["zero"]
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

    if order_kind == "MARKET":
        eb = t + 1
        s_eb = spreads[eb]
        ep_ref = (opens[eb] + s_eb) if side == 1 else opens[eb]
        entry_fill = (ep_ref + slip_mkt[eb]) if side == 1 else (ep_ref - slip_mkt[eb])
        sl = (ep_ref - sl_dist) if side == 1 else (ep_ref + sl_dist)
        tp = (ep_ref + sl_dist * rr) if side == 1 else (ep_ref - sl_dist * rr)
        res = simulate_position_exit(
            eb, entry_fill, side, sl, tp, sl_dist, True, False, False,
            opens, highs, lows, closes, spreads, slip_sl,
            arrays["srv_date_ord"], arrays["srv_dow"], swap_long,
        )
        res["entry_slip_usd"] = abs(entry_fill - ep_ref)
        res["tp_removed_gap"] = False
        return res

    # Pending LIMIT or STOP: monitor t+1 .. t+EXPIRY_BARS
    last_k = min(n - 2, t + EXPIRY_BARS)
    sl = (level - sl_dist) if side == 1 else (level + sl_dist)
    tp = (level + sl_dist * rr) if side == 1 else (level - sl_dist * rr)

    for k in range(t + 1, last_k + 1):
        s_k = spreads[k]
        if order_kind == "LIMIT":
            if side == 1:
                eff_s = s_k if spread_aware_limit else 0.0
                if (lows[k] + eff_s) <= level:
                    open_ask = opens[k] + eff_s
                    base_fill = min(level, open_ask)
                    entry_fill = base_fill + lim_slip
                    res = simulate_position_exit(
                        k, entry_fill, side, sl, tp, sl_dist, False, False, False,
                        opens, highs, lows, closes, spreads, slip_sl,
                        arrays["srv_date_ord"], arrays["srv_dow"], swap_long,
                    )
                    res["entry_slip_usd"] = entry_fill - level
                    res["tp_removed_gap"] = False
                    return res
            else:
                if highs[k] >= level:
                    base_fill = max(level, opens[k])
                    entry_fill = base_fill - lim_slip
                    res = simulate_position_exit(
                        k, entry_fill, side, sl, tp, sl_dist, False, False, False,
                        opens, highs, lows, closes, spreads, slip_sl,
                        arrays["srv_date_ord"], arrays["srv_dow"], swap_long,
                    )
                    res["entry_slip_usd"] = level - entry_fill
                    res["tp_removed_gap"] = False
                    return res
        elif order_kind == "STOP":
            vol_exc = max(0.0, (highs[k] - lows[k]) - atrs[t])
            vol_slip = stop_k * vol_exc
            if side == 1:
                if (highs[k] + s_k) >= level:
                    open_ask = opens[k] + s_k
                    intrabar = open_ask < level
                    ambig = intrabar and (lows[k] <= sl) and (closes[k] > sl)
                    base_fill = max(level, open_ask)
                    entry_fill = base_fill + stop_base + vol_slip
                    # HFM Order Execution Policy Clause 4.1(e): TP removed if filled beyond TP
                    tp_removed = entry_fill >= tp
                    eff_tp = None if tp_removed else tp
                    res = simulate_position_exit(
                        k, entry_fill, side, sl, eff_tp, sl_dist, False, intrabar, conservative_stop_trigger,
                        opens, highs, lows, closes, spreads, slip_sl,
                        arrays["srv_date_ord"], arrays["srv_dow"], swap_long,
                    )
                    res["entry_slip_usd"] = entry_fill - level
                    res["tp_removed_gap"] = tp_removed
                    res["ambiguous_trigger_bar"] = ambig
                    return res
            else:
                if lows[k] <= level:
                    intrabar = opens[k] > level
                    ambig = intrabar and ((highs[k] + s_k) >= sl) and ((closes[k] + s_k) < sl)
                    base_fill = min(level, opens[k])
                    entry_fill = base_fill - stop_base - vol_slip
                    tp_removed = entry_fill <= tp
                    eff_tp = None if tp_removed else tp
                    res = simulate_position_exit(
                        k, entry_fill, side, sl, eff_tp, sl_dist, False, intrabar, conservative_stop_trigger,
                        opens, highs, lows, closes, spreads, slip_sl,
                        arrays["srv_date_ord"], arrays["srv_dow"], swap_long,
                    )
                    res["entry_slip_usd"] = level - entry_fill
                    res["tp_removed_gap"] = tp_removed
                    res["ambiguous_trigger_bar"] = ambig
                    return res

    return {"filled": False, "r_mult": 0.0, "outcome": "UNFILLED", "entry_slip_usd": 0.0, "nights": 0, "swap_usd": 0.0, "tp_removed_gap": False}


def run_oco_bracket(
    t: int,
    buy_brk: float,
    sell_brk: float,
    sl_dist: float,
    rr: float,
    arrays: dict,
    sc_cfg: dict | None,
    conservative_stop_trigger: bool = False,
) -> dict:
    """Exact tactics_rl.py OCO_BRACKET_2WAY simulation with same-bar double-trigger tracking."""
    opens = arrays["open"]
    highs = arrays["high"]
    lows = arrays["low"]
    closes = arrays["close"]
    atrs = arrays["atr14"]
    n = len(opens)

    if sc_cfg is None:
        spreads = arrays["zero"]
        slip_sl = arrays["zero"]
        stop_base = 0.0
        stop_k = 0.0
        swap_long = 0.0
    else:
        spreads = sc_cfg["spread_arr"]
        slip_sl = sc_cfg["slip_sl_arr"]
        stop_base = sc_cfg["stop_base_usd"]
        stop_k = sc_cfg["stop_vol_k"]
        swap_long = sc_cfg["swap_long_usd"]

    last_k = min(n - 2, t + EXPIRY_BARS)
    for k in range(t + 1, last_k + 1):
        s_k = spreads[k]
        trig_buy = (highs[k] + s_k) >= buy_brk
        trig_sell = lows[k] <= sell_brk
        if not trig_buy and not trig_sell:
            continue

        vol_exc = max(0.0, (highs[k] - lows[k]) - atrs[t])
        vol_slip = stop_k * vol_exc

        if trig_buy and trig_sell:
            # Both breakout levels pierced in the same 5m candle -> whipsaw!
            # Conservatively evaluate as stopped out (-1R - spread - stop_slip - sl_slip)
            extra_cost = (s_k + stop_base + vol_slip + slip_sl[k]) / sl_dist
            return {
                "filled": True,
                "double_trigger": True,
                "outcome": "WHIPSAW_DOUBLE",
                "r_mult": -(1.0 + extra_cost),
                "entry_slip_usd": stop_base + vol_slip,
                "nights": 0,
                "swap_usd": 0.0,
            }

        side = 1 if trig_buy else -1
        level = buy_brk if side == 1 else sell_brk
        sl = (level - sl_dist) if side == 1 else (level + sl_dist)
        tp = (level + sl_dist * rr) if side == 1 else (level - sl_dist * rr)
        if side == 1:
            open_ask = opens[k] + s_k
            intrabar = open_ask < level
            ambig = intrabar and (lows[k] <= sl) and (closes[k] > sl)
            entry_fill = max(level, open_ask) + stop_base + vol_slip
            eff_tp = None if entry_fill >= tp else tp
        else:
            intrabar = opens[k] > level
            ambig = intrabar and ((highs[k] + s_k) >= sl) and ((closes[k] + s_k) < sl)
            entry_fill = min(level, opens[k]) - stop_base - vol_slip
            eff_tp = None if entry_fill <= tp else tp

        res = simulate_position_exit(
            k, entry_fill, side, sl, eff_tp, sl_dist, False, intrabar, conservative_stop_trigger,
            opens, highs, lows, closes, spreads, slip_sl,
            arrays["srv_date_ord"], arrays["srv_dow"], swap_long,
        )
        res["double_trigger"] = False
        res["entry_slip_usd"] = abs(entry_fill - level)
        res["ambiguous_trigger_bar"] = ambig
        return res

    return {"filled": False, "double_trigger": False, "outcome": "UNFILLED", "r_mult": 0.0, "entry_slip_usd": 0.0, "nights": 0, "swap_usd": 0.0}


def build_scenario_arrays(df: pd.DataFrame, cost_json: dict, sc_name: str) -> dict:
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
    otm = sc["order_type_slippage_model"]
    return {
        "spread_arr": sp_arr,
        "slip_mkt_arr": slip_mkt,
        "slip_sl_arr": slip_sl,
        "lim_slip_usd": float(otm["limit_entry_extra_slip_pts"]) * 0.01,
        "stop_base_usd": float(otm["stop_entry_base_slip_pts"]) * 0.01,
        "stop_vol_k": float(otm["stop_entry_vol_slope_k"]),
        "swap_long_usd": float(cost_json["swap_schedule"]["long_1night"]["usd_per_oz"]),
    }


def summarize_trades(records: list[dict], dates: list[str]) -> dict:
    n_sig = len(records)
    filled_idx = [i for i, r in enumerate(records) if r["filled"]]
    n_fill = len(filled_idx)
    fill_rate = (n_fill / n_sig * 100.0) if n_sig else 0.0
    if n_fill == 0:
        return {"n_signals": n_sig, "n_filled": 0, "fill_rate_pct": 0.0}
    r_fill = np.array([records[i]["r_mult"] for i in filled_idx], dtype=float)
    d_fill = np.array([dates[i] for i in filled_idx])
    r_all = np.array([r["r_mult"] for r in records], dtype=float)
    d_all = np.array(dates)
    wins = sum(1 for i in filled_idx if records[i]["outcome"] == "TP")
    sl_hits = sum(1 for i in filled_idx if records[i]["outcome"] in ("SL", "WHIPSAW_DOUBLE"))
    overnights = sum(1 for i in filled_idx if records[i].get("nights", 0) > 0)
    dbl = sum(1 for i in filled_idx if records[i].get("double_trigger", False))
    tp_rem = sum(1 for i in filled_idx if records[i].get("tp_removed_gap", False))
    ambig_n = sum(1 for i in filled_idx if records[i].get("ambiguous_trigger_bar", False))
    sl_pos = sum(1 for i in filled_idx if records[i]["outcome"] == "SL" and records[i]["r_mult"] > 1e-12)
    assert sl_pos == 0, f"Found {sl_pos} fake-win SL trades!"
    avg_slip_pts = float(np.mean([records[i].get("entry_slip_usd", 0.0) for i in filled_idx]) * 100.0)
    ci_fill = daily_block_bootstrap_ci(r_fill, d_fill)
    ci_sig = daily_block_bootstrap_ci(r_all, d_all)
    return {
        "n_signals": n_sig,
        "n_filled": n_fill,
        "fill_rate_pct": round(fill_rate, 2),
        "win_rate_filled_pct": round(wins / n_fill * 100.0, 2),
        "sl_rate_filled_pct": round(sl_hits / n_fill * 100.0, 2),
        "mean_R_per_filled": round(float(r_fill.mean()), 4),
        "ci95_filled": list(ci_fill),
        "mean_R_per_signal": round(float(r_all.mean()), 4),
        "ci95_signal": list(ci_sig),
        "avg_entry_slip_pts": round(avg_slip_pts, 2),
        "overnight_pct_of_filled": round(overnights / n_fill * 100.0, 2),
        "double_trigger_whipsaw_pct": round(dbl / n_fill * 100.0, 2),
        "ambiguous_trigger_bars_n": int(ambig_n),
        "ambiguous_trigger_bars_pct": round(ambig_n / n_fill * 100.0, 2),
        "tp_removed_by_gap_count": int(tp_rem),
        "sl_fake_win_count": int(sl_pos),
    }


def self_test_ivt_trigger_bar() -> None:
    """Assert intrabar BUY_STOP breakout candle does NOT falsely stop out on pre-breakout low."""
    # Bar 0: signal bar; Bar 1: opens at 4000 (at SL), dips to 3999, breaks up to 4006 triggering BUY_STOP=4004, closes 4005;
    # Bar 2: continues to TP=4012.
    arr = {
        "open": np.array([4001.0, 4000.0, 4005.0, 4012.0]),
        "high": np.array([4002.0, 4006.0, 4013.0, 4013.0]),
        "low": np.array([4000.0, 3999.0, 4004.5, 4011.0]),
        "close": np.array([4000.5, 4005.0, 4012.5, 4012.5]),
        "atr14": np.array([4.0, 4.0, 4.0, 4.0]),
        "srv_date_ord": np.array([100, 100, 100, 100], dtype=np.int64),
        "srv_dow": np.array([1, 1, 1, 1], dtype=np.int8),
        "zero": np.zeros(4, dtype=float),
    }
    res = run_single_order(0, "STOP", 1, 4004.0, 4.0, 2.0, True, arr, None)
    assert res["filled"] and res["outcome"] == "TP", f"IVT BUY_STOP failed: {res}"
    # Now test true same-bar reversal where close drops below SL after triggering BUY_STOP
    arr2 = dict(arr, close=np.array([4000.5, 3999.5, 4012.5, 4012.5]))
    res2 = run_single_order(0, "STOP", 1, 4004.0, 4.0, 2.0, True, arr2, None)
    assert res2["filled"] and res2["outcome"] == "SL" and res2["r_mult"] <= 0.0, f"IVT same-bar reversal SL failed: {res2}"

    # Assert gap-open BUY_LIMIT & SELL_LIMIT past SL NEVER produce a fake-win SL!
    arr_gap_buy = {
        "open": np.array([4010.0, 3980.0, 3982.0, 3985.0]),
        "high": np.array([4012.0, 3985.0, 3986.0, 3987.0]),
        "low": np.array([4008.0, 3978.0, 3980.0, 3983.0]),
        "close": np.array([4010.0, 3981.0, 3984.0, 3985.0]),
        "atr14": np.array([4.0, 4.0, 4.0, 4.0]),
        "srv_date_ord": np.array([100, 100, 100, 100], dtype=np.int64),
        "srv_dow": np.array([1, 1, 1, 1], dtype=np.int8),
        "zero": np.zeros(4, dtype=float),
    }
    sc_test = {
        "spread_arr": np.full(4, 0.45),
        "slip_mkt_arr": np.full(4, 0.08),
        "slip_sl_arr": np.full(4, 0.08),
        "lim_slip_usd": 0.02,
        "stop_base_usd": 0.12,
        "stop_vol_k": 0.035,
        "swap_long_usd": 0.6566,
    }
    r_gb = run_single_order(0, "LIMIT", 1, 4000.0, 5.0, 2.0, True, arr_gap_buy, sc_test)
    assert r_gb["filled"] and r_gb["outcome"] == "SL" and r_gb["r_mult"] < 0.0, f"Gap BUY_LIMIT SL bug: {r_gb}"
    arr_gap_sell = {
        "open": np.array([3990.0, 4020.0, 4018.0, 4015.0]),
        "high": np.array([3992.0, 4022.0, 4020.0, 4017.0]),
        "low": np.array([3988.0, 4015.0, 4014.0, 4013.0]),
        "close": np.array([3990.0, 4019.0, 4016.0, 4015.0]),
        "atr14": np.array([4.0, 4.0, 4.0, 4.0]),
        "srv_date_ord": np.array([100, 100, 100, 100], dtype=np.int64),
        "srv_dow": np.array([1, 1, 1, 1], dtype=np.int8),
        "zero": np.zeros(4, dtype=float),
    }
    r_gs = run_single_order(0, "LIMIT", -1, 4000.0, 5.0, 2.0, True, arr_gap_sell, sc_test)
    assert r_gs["filled"] and r_gs["outcome"] == "SL" and r_gs["r_mult"] < 0.0, f"Gap SELL_LIMIT SL bug: {r_gs}"


def main() -> None:
    self_test_ivt_trigger_bar()
    lock = json.loads(HOLDOUT_LOCK_PATH.read_text(encoding="utf-8"))
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])
    cost_json = json.loads((OUT_DIR / "cost_scenarios.json").read_text(encoding="utf-8"))

    df = pd.read_csv(OUT_DIR / "pre_holdout_m5.csv.gz", parse_dates=["ts_utc"])
    # HARD HOLDOUT ASSERTION
    assert df["ts_utc"].max() < cutoff, f"Holdout violation! max={df['ts_utc'].max()} >= {cutoff}"
    assert int(df["time"].max()) <= int(lock["boundaries"]["train_val_end_raw_server_epoch"])

    df = compute_indicators(df)
    arrays = {
        "open": df["open"].to_numpy(dtype=float),
        "high": df["high"].to_numpy(dtype=float),
        "low": df["low"].to_numpy(dtype=float),
        "close": df["close"].to_numpy(dtype=float),
        "atr14": df["atr14"].to_numpy(dtype=float),
        "sma20": df["sma20"].to_numpy(dtype=float),
        "sma50": df["sma50"].to_numpy(dtype=float),
        "rsi14": df["rsi14"].to_numpy(dtype=float),
        "bb_u": df["bb_upper"].to_numpy(dtype=float),
        "bb_l": df["bb_lower"].to_numpy(dtype=float),
        "sw_low": df["sw_low10"].to_numpy(dtype=float),
        "sw_high": df["sw_high10"].to_numpy(dtype=float),
        "srv_date_ord": df["srv_date_ord"].to_numpy(dtype=np.int64),
        "srv_dow": df["srv_dow"].to_numpy(dtype=np.int8),
        "utc_date": df["utc_date_str"].to_numpy(),
        "zero": np.zeros(len(df), dtype=float),
    }

    sc_arrays = {name: build_scenario_arrays(df, cost_json, name) for name in ("normal", "buruk", "sangat_buruk")}

    # =========================================================================
    # EXPERIMENT 5A: Controlled Microstructure Benchmark (Market vs Limit vs Stop)
    # =========================================================================
    # Sample every 12th closed bar (1-hour spacing) in active sessions with valid indicators
    valid_t = [
        t for t in range(60, len(df) - MAX_HOLD_BARS - 2, 12)
        if df["session_dst"].iloc[t] != "rollover_dead" and np.isfinite(arrays["atr14"][t]) and arrays["atr14"][t] > 0
    ]
    # Build balanced (t, +1) and (t, -1) setups
    setups_5a = [(t, s) for t in valid_t for s in (1, -1)]
    dates_5a = [arrays["utc_date"][t] for t, _ in setups_5a]
    sl_m_5a, rr_5a = 1.5, 2.0

    exp5a = {"n_timestamps": len(valid_t), "n_balanced_setups": len(setups_5a), "sl_atr": sl_m_5a, "tp_rr": rr_5a, "expiry_bars": EXPIRY_BARS, "results": {}, "adverse_selection": {}}

    order_variants = [
        ("MARKET", "MARKET", 0.0, True),
        ("LIMIT_0.35ATR_spread_aware", "LIMIT", 0.35, True),
        ("LIMIT_0.35ATR_naive_no_spread", "LIMIT", 0.35, False),
        ("LIMIT_0.50ATR_spread_aware", "LIMIT", 0.50, True),
        ("STOP_0.35ATR", "STOP", 0.35, True),
        ("STOP_0.50ATR", "STOP", 0.50, True),
    ]

    # Store per-setup outcomes under gross & buruk for adverse-selection decomposition
    mkt_records_by_sc: dict[str, list[dict]] = {}
    lim35_records_by_sc: dict[str, list[dict]] = {}
    stop35_records_by_sc: dict[str, list[dict]] = {}

    for sc_label, sc_cfg in [("gross", None), ("normal", sc_arrays["normal"]), ("buruk", sc_arrays["buruk"]), ("sangat_buruk", sc_arrays["sangat_buruk"])]:
        exp5a["results"][sc_label] = {}
        for v_name, kind, offset_atr, sp_aware in order_variants:
            if sc_label == "gross" and v_name == "LIMIT_0.35ATR_naive_no_spread":
                continue
            recs = []
            for t, side in setups_5a:
                atr = arrays["atr14"][t]
                c = arrays["close"][t]
                sp_t = 0.0 if sc_cfg is None else sc_cfg["spread_arr"][t]
                bid_t, ask_t = c, c + sp_t
                sl_dist = sl_m_5a * atr
                if kind == "MARKET":
                    lvl = ask_t if side == 1 else bid_t
                elif kind == "LIMIT":
                    lvl = (bid_t - offset_atr * atr) if side == 1 else (ask_t + offset_atr * atr)
                else:  # STOP
                    lvl = (ask_t + offset_atr * atr) if side == 1 else (bid_t - offset_atr * atr)
                recs.append(run_single_order(t, kind, side, lvl, sl_dist, rr_5a, sp_aware, arrays, sc_cfg))
            exp5a["results"][sc_label][v_name] = summarize_trades(recs, dates_5a)
            if v_name == "MARKET":
                mkt_records_by_sc[sc_label] = recs
            elif v_name == "LIMIT_0.35ATR_spread_aware":
                lim35_records_by_sc[sc_label] = recs
            elif v_name == "STOP_0.35ATR":
                stop35_records_by_sc[sc_label] = recs

    # Adverse Selection Decomposition (Limit & Stop vs Market on IDENTICAL setups!)
    for sc_label in ("gross", "normal", "buruk"):
        mkt_r = np.array([r["r_mult"] for r in mkt_records_by_sc[sc_label]], dtype=float)
        mkt_w = np.array([1.0 if r["outcome"] == "TP" else 0.0 for r in mkt_records_by_sc[sc_label]], dtype=float)

        lim_filled = np.array([r["filled"] for r in lim35_records_by_sc[sc_label]], dtype=bool)
        lim_r = np.array([r["r_mult"] for r in lim35_records_by_sc[sc_label]], dtype=float)

        stp_filled = np.array([r["filled"] for r in stop35_records_by_sc[sc_label]], dtype=bool)
        stp_r = np.array([r["r_mult"] for r in stop35_records_by_sc[sc_label]], dtype=float)

        exp5a["adverse_selection"][sc_label] = {
            "limit_0.35ATR": {
                "filled_pct": round(float(lim_filled.mean() * 100.0), 2),
                "market_WR_on_limit_FILLED_setups_pct": round(float(mkt_w[lim_filled].mean() * 100.0), 2),
                "market_WR_on_limit_MISSED_setups_pct": round(float(mkt_w[~lim_filled].mean() * 100.0), 2),
                "market_mean_R_on_limit_FILLED": round(float(mkt_r[lim_filled].mean()), 4),
                "market_mean_R_on_limit_MISSED": round(float(mkt_r[~lim_filled].mean()), 4),
                "adverse_selection_gap_R": round(float(mkt_r[~lim_filled].mean() - mkt_r[lim_filled].mean()), 4),
                "limit_actual_mean_R_on_FILLED": round(float(lim_r[lim_filled].mean()), 4),
                "entry_price_benefit_vs_market_on_FILLED_R": round(float(lim_r[lim_filled].mean() - mkt_r[lim_filled].mean()), 4),
            },
            "stop_0.35ATR": {
                "filled_pct": round(float(stp_filled.mean() * 100.0), 2),
                "market_WR_on_stop_FILLED_setups_pct": round(float(mkt_w[stp_filled].mean() * 100.0), 2),
                "market_WR_on_stop_MISSED_setups_pct": round(float(mkt_w[~stp_filled].mean() * 100.0), 2),
                "market_mean_R_on_stop_FILLED": round(float(mkt_r[stp_filled].mean()), 4),
                "market_mean_R_on_stop_MISSED": round(float(mkt_r[~stp_filled].mean()), 4),
                "selection_gap_R": round(float(mkt_r[stp_filled].mean() - mkt_r[~stp_filled].mean()), 4),
                "stop_actual_mean_R_on_FILLED": round(float(stp_r[stp_filled].mean()), 4),
                "late_entry_plus_slip_penalty_vs_market_on_FILLED_R": round(float(stp_r[stp_filled].mean() - mkt_r[stp_filled].mean()), 4),
            },
        }

    # Self-check: on random balanced setups with gross zero cost, Market mean R should be near 0 (within ±0.05R)
    gross_mkt_r = exp5a["results"]["gross"]["MARKET"]["mean_R_per_filled"]
    assert abs(gross_mkt_r) < 0.06, f"Balanced zero-cost Market benchmark unexpectedly skewed: {gross_mkt_r}"

    # =========================================================================
    # EXPERIMENT 5B: Direct Audit of the 5 Active Tactics in tactics_rl.py
    # =========================================================================
    # Use the EXACT entry/SL/TP formulas from tactics_rl.build_tactical_plan on valid_t timestamps!
    # Direction proxy: trend-following (BUY if close >= sma20 else SELL, identical to tactics_rl.py line 274!)
    # PLUS regime filtering matching classify_regime where appropriate (e.g., squeeze_two_way for OCO, overextended for LIMIT_PULLBACK)
    exp5b = {"n_timestamps": len(valid_t), "tactics": {}}

    tactic_names = [
        "MARKET_SWING_RUNNER",
        "MARKET_RANGE_SCALP",
        "LIMIT_PULLBACK",
        "STOP_BREAKOUT",
        "OCO_BRACKET_2WAY",
    ]
    # Collect average SL/ATR & regime stats on first pass
    for tac in tactic_names:
        exp5b["tactics"][tac] = {"all_active_setups": {}, "regime_filtered_setups": {}}

    def eval_tactic_set(tac: str, ts_list: list[int], sc_label: str, sc_cfg: dict | None, conservative_stop: bool = False) -> dict:
        recs = []
        sl_atrs = []
        sl_usds = []
        dates = []
        for t in ts_list:
            c = arrays["close"][t]
            atr = arrays["atr14"][t]
            s20 = arrays["sma20"][t]
            sw_lo = arrays["sw_low"][t]
            sw_hi = arrays["sw_high"][t]
            sp = 0.0 if sc_cfg is None else sc_cfg["spread_arr"][t]
            bid, ask = c, c + sp
            buf = max(sp * 1.5, 0.18 * atr)
            side = 1 if c >= s20 else -1
            dates.append(arrays["utc_date"][t])

            def calc_sl(entry_p: float, lo_m: float, hi_m: float, use_sw: bool, s_dir: int) -> float:
                raw = (entry_p - (sw_lo - buf)) if (use_sw and s_dir == 1) else (((sw_hi + buf) - entry_p) if use_sw else lo_m * atr)
                d = max(lo_m * atr, min(hi_m * atr, raw))
                return max(d, sp * 2.5)

            if tac == "MARKET_SWING_RUNNER":
                ep = ask if side == 1 else bid
                sl_d = calc_sl(ep, 1.05, 2.10, True, side)
                # timing_score >= 80 in london_core/overlap -> rr=2.8 else 2.4
                rr = 2.8 if df["session_dst"].iloc[t] in ("london_core", "london_ny_overlap") else 2.4
                r = run_single_order(t, "MARKET", side, ep, sl_d, rr, True, arrays, sc_cfg)
            elif tac == "MARKET_RANGE_SCALP":
                ep = ask if side == 1 else bid
                sl_d = calc_sl(ep, 0.85, 1.30, True, side)
                r = run_single_order(t, "MARKET", side, ep, sl_d, 1.45, True, arrays, sc_cfg)
            elif tac == "LIMIT_PULLBACK":
                if side == 1:
                    lvl = min(bid - max(0.45 * atr, sp * 2.0), max(sw_lo + 0.15 * atr, min(s20, bid - 0.35 * atr)))
                else:
                    lvl = max(ask + max(0.45 * atr, sp * 2.0), min(sw_hi - 0.15 * atr, max(s20, ask + 0.35 * atr)))
                sl_d = calc_sl(lvl, 0.95, 1.65, True, side)
                r = run_single_order(t, "LIMIT", side, lvl, sl_d, 2.25, True, arrays, sc_cfg)
            elif tac == "STOP_BREAKOUT":
                if side == 1:
                    lvl = max(ask + max(0.35 * atr, sp * 2.0), sw_hi + 0.12 * atr)
                else:
                    lvl = min(bid - max(0.35 * atr, sp * 2.0), sw_lo - 0.12 * atr)
                sl_d = calc_sl(lvl, 1.00, 1.75, False, side)
                r = run_single_order(t, "STOP", side, lvl, sl_d, 2.40, True, arrays, sc_cfg, conservative_stop_trigger=conservative_stop)
            else:  # OCO_BRACKET_2WAY
                buy_brk = max(ask + max(0.40 * atr, sp * 2.5), sw_hi + 0.12 * atr)
                sell_brk = min(bid - max(0.40 * atr, sp * 2.5), sw_lo - 0.12 * atr)
                sl_d = max(1.00 * atr, sp * 2.5)
                r = run_oco_bracket(t, buy_brk, sell_brk, sl_d, 2.30, arrays, sc_cfg, conservative_stop_trigger=conservative_stop)
            sl_atrs.append(sl_d / atr)
            sl_usds.append(sl_d)
            recs.append(r)

        out = summarize_trades(recs, dates)
        out["median_sl_atr"] = round(float(np.median(sl_atrs)), 3) if sl_atrs else None
        out["median_sl_usd"] = round(float(np.median(sl_usds)), 3) if sl_usds else None
        return out

    # Regime-specific subsets matching tactics_rl.classify_regime
    regime_sets = {
        "MARKET_SWING_RUNNER": [t for t in valid_t if abs(arrays["close"][t] - arrays["sma20"][t]) / arrays["atr14"][t] < 1.15 and 33.5 < arrays["rsi14"][t] < 66.5],
        "MARKET_RANGE_SCALP": [t for t in valid_t if (arrays["close"][t] >= arrays["sma20"][t] and arrays["close"][t] < arrays["sma50"][t]) or (arrays["close"][t] < arrays["sma20"][t] and arrays["close"][t] > arrays["sma50"][t])],
        "LIMIT_PULLBACK": [t for t in valid_t if (arrays["close"][t] >= arrays["sma20"][t] and (arrays["rsi14"][t] >= 66.5 or abs(arrays["close"][t] - arrays["sma20"][t]) / arrays["atr14"][t] >= 1.15)) or (arrays["close"][t] < arrays["sma20"][t] and (arrays["rsi14"][t] <= 33.5 or abs(arrays["close"][t] - arrays["sma20"][t]) / arrays["atr14"][t] >= 1.15))],
        "STOP_BREAKOUT": [t for t in valid_t if (arrays["bb_u"][t] - arrays["bb_l"][t]) / arrays["atr14"][t] <= 3.0],
        "OCO_BRACKET_2WAY": [t for t in valid_t if (arrays["bb_u"][t] - arrays["bb_l"][t]) / arrays["atr14"][t] <= 2.35],
    }

    for tac in tactic_names:
        for sc_label, sc_cfg in [("gross", None), ("normal", sc_arrays["normal"]), ("buruk", sc_arrays["buruk"]), ("sangat_buruk", sc_arrays["sangat_buruk"])]:
            exp5b["tactics"][tac]["all_active_setups"][sc_label] = eval_tactic_set(tac, valid_t, sc_label, sc_cfg)
            exp5b["tactics"][tac]["regime_filtered_setups"][sc_label] = eval_tactic_set(tac, regime_sets[tac], sc_label, sc_cfg)
        if tac in ("STOP_BREAKOUT", "OCO_BRACKET_2WAY"):
            exp5b["tactics"][tac]["regime_filtered_conservative_sl_first"] = {
                sc_label: eval_tactic_set(tac, regime_sets[tac], sc_label, sc_cfg, conservative_stop=True)
                for sc_label, sc_cfg in [("gross", None), ("normal", sc_arrays["normal"]), ("buruk", sc_arrays["buruk"]), ("sangat_buruk", sc_arrays["sangat_buruk"])]
            }

    # Adverse selection check specifically for tactics_rl.py LIMIT_PULLBACK in trend_overextended (buruk)
    lp_ts = regime_sets["LIMIT_PULLBACK"]
    sc_b = sc_arrays["buruk"]
    lp_recs, mkt_lp_recs = [], []
    for t in lp_ts:
        c, atr, s20 = arrays["close"][t], arrays["atr14"][t], arrays["sma20"][t]
        sw_lo, sw_hi = arrays["sw_low"][t], arrays["sw_high"][t]
        sp = sc_b["spread_arr"][t]
        bid, ask = c, c + sp
        buf = max(sp * 1.5, 0.18 * atr)
        side = 1 if c >= s20 else -1
        if side == 1:
            lvl = min(bid - max(0.45 * atr, sp * 2.0), max(sw_lo + 0.15 * atr, min(s20, bid - 0.35 * atr)))
            raw_sl = lvl - (sw_lo - buf)
            raw_mkt_sl = ask - (sw_lo - buf)
        else:
            lvl = max(ask + max(0.45 * atr, sp * 2.0), min(sw_hi - 0.15 * atr, max(s20, ask + 0.35 * atr)))
            raw_sl = (sw_hi + buf) - lvl
            raw_mkt_sl = (sw_hi + buf) - bid
        sl_lim = max(max(0.95 * atr, min(1.65 * atr, raw_sl)), sp * 2.5)
        sl_mkt = max(max(0.95 * atr, min(1.65 * atr, raw_mkt_sl)), sp * 2.5)
        lp_recs.append(run_single_order(t, "LIMIT", side, lvl, sl_lim, 2.25, True, arrays, sc_b))
        mkt_lp_recs.append(run_single_order(t, "MARKET", side, ask if side == 1 else bid, sl_mkt, 2.25, True, arrays, sc_b))
    lp_f = np.array([r["filled"] for r in lp_recs], dtype=bool)
    lp_r = np.array([r["r_mult"] for r in lp_recs], dtype=float)
    m_r = np.array([r["r_mult"] for r in mkt_lp_recs], dtype=float)
    m_w = np.array([1.0 if r["outcome"] == "TP" else 0.0 for r in mkt_lp_recs], dtype=float)
    lp_dates = np.array([arrays["utc_date"][t] for t in lp_ts])
    exp5b["limit_pullback_adverse_selection_buruk"] = {
        "n_overextended_signals": len(lp_ts),
        "limit_fill_rate_pct": round(float(lp_f.mean() * 100.0), 2),
        "market_WR_on_filled_pct": round(float(m_w[lp_f].mean() * 100.0), 2),
        "market_WR_on_missed_pct": round(float(m_w[~lp_f].mean() * 100.0), 2),
        "market_mean_R_on_filled": round(float(m_r[lp_f].mean()), 4),
        "market_mean_R_on_missed": round(float(m_r[~lp_f].mean()), 4),
        "adverse_selection_gap_R": round(float(m_r[~lp_f].mean() - m_r[lp_f].mean()), 4),
        "limit_actual_mean_R_on_filled": round(float(lp_r[lp_f].mean()), 4),
        "limit_actual_ci95_filled": list(daily_block_bootstrap_ci(lp_r[lp_f], lp_dates[lp_f])),
        "market_unconditional_mean_R": round(float(m_r.mean()), 4),
        "market_unconditional_ci95": list(daily_block_bootstrap_ci(m_r, lp_dates)),
    }

    out_all = {
        "pre_holdout_period_utc": [df["ts_utc"].min().isoformat(), df["ts_utc"].max().isoformat()],
        "holdout_cutoff_utc": cutoff.isoformat(),
        "holdout_touched": False,
        "exp5a_controlled_order_types": exp5a,
        "exp5b_tactics_rl_audit": exp5b,
    }
    (OUT_DIR / "order_types_and_tactics_sim.json").write_text(json.dumps(out_all, indent=2), encoding="utf-8")

    # Compact console output
    print("=== EXP 5A: CONTROLLED ORDER TYPE COMPARISON (SL=1.5x ATR, TP=2.0R, N=balanced setups) ===")
    for sc in ("gross", "normal", "buruk", "sangat_buruk"):
        print(f"\n--- {sc.upper()} ---")
        for k, v in exp5a["results"][sc].items():
            print(f"  {k:32s}: fill={v['fill_rate_pct']:5.1f}% | WR={v['win_rate_filled_pct']:5.1f}% | E[R|fill]={v['mean_R_per_filled']:+.4f} {v['ci95_filled']} | E[R|sig]={v['mean_R_per_signal']:+.4f} | slip={v['avg_entry_slip_pts']:5.1f}p | ovn={v['overnight_pct_of_filled']:4.1f}%")
    print("\n=== ADVERSE SELECTION DECOMPOSITION (EXP 5A) ===")
    print(json.dumps(exp5a["adverse_selection"], indent=2))

    print("\n=== EXP 5B: 5 ACTIVE TACTICS IN tactics_rl.py (REGIME-FILTERED) ===")
    for tac in tactic_names:
        print(f"\n[{tac}] (n_regime={len(regime_sets[tac])})")
        for sc in ("gross", "normal", "buruk", "sangat_buruk"):
            v = exp5b["tactics"][tac]["regime_filtered_setups"][sc]
            extra = ""
            if tac in ("STOP_BREAKOUT", "OCO_BRACKET_2WAY"):
                vc = exp5b["tactics"][tac]["regime_filtered_conservative_sl_first"][sc]
                extra = f" | SL-first={vc['mean_R_per_filled']:+.4f} {vc['ci95_filled']} (ambig={v['ambiguous_trigger_bars_n']}/{v['n_filled']}={v['ambiguous_trigger_bars_pct']}%)"
            print(f"  {sc:12s}: sl={v['median_sl_atr']}ATR | fill={v['fill_rate_pct']:5.1f}% | WR={v['win_rate_filled_pct']:5.1f}% | E[R|fill]={v['mean_R_per_filled']:+.4f} {v['ci95_filled']} | E[R|sig]={v['mean_R_per_signal']:+.4f} | dbl_whip={v['double_trigger_whipsaw_pct']:4.1f}% | ovn={v['overnight_pct_of_filled']:4.1f}%{extra}")
    print("\n=== LIMIT_PULLBACK vs MARKET (OVEREXTENDED, BURUK) ===")
    print(json.dumps(exp5b["limit_pullback_adverse_selection_buruk"], indent=2))


if __name__ == "__main__":
    main()
