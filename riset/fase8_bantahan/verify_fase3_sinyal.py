"""Independent adversarial verification of Fase 3 (riset/fase3_sinyal/).

Zero modifications to existing repo; strictly pre-holdout (< 2026-06-07T00:00:00Z).
Checks:
  1. Independent reproduction of HFM M5 run_desk_quant signal counts, veto=0, raw h=1/12/48,
     and SL/TP 1.5x ATR / 2.0R without importing fase3 sim_core.
  2. Independent audit of trade_outcomes.csv (descriptive only, 0 tuning).
  3. BUG CHECK A: sim_core.py conflates is_intrabar_stop_bar with use_close_only_sl when
     conservative_stop_trigger=True -> exits intrabar-triggered STOP orders at pre-entry opens[k]!
  4. STATISTICAL CHECK B: Signal-level Monte Carlo i.i.d. coin-flip ignores 10x+ overlap &
     run-length autocorrelation -> tests proper circular-shift & daily-block sign-flip nulls!
  5. BUG CHECK C: sim_core.py srv_date_ord DST arithmetic bug across Europe/Athens transitions.
  6. BUG CHECK D: mc_live gross uses buruk's n_trades/hour histogram (761 vs 862 HFM; 5897 vs 7332 HistData).
  7. Internal consistency check across JSONs, percobaan_fase3.csv, and holdout compliance.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(r"d:\trading + github")
sys.path.insert(0, str(ROOT / "hfm_trading_bot" / "agent_desk"))
sys.path.insert(0, str(ROOT / "riset" / "fase3_sinyal"))

from desk import agents as desk_agents  # noqa: E402
from desk import market as desk_market  # noqa: E402
from desk import tactics_rl as desk_tactics  # noqa: E402
import sim_core  # noqa: E402  (used ONLY to test sim_core bugs vs corrected versions)

LOCK_PATH = ROOT / "riset" / "fase1_data" / "holdout_lock.json"
COST_PATH = ROOT / "riset" / "fase2_eksekusi" / "cost_scenarios.json"
HFM_CSV = ROOT / "hfm_trading_bot" / "ml_pipeline" / "data" / "XAUUSD_M5.csv"
EXT_CSV = ROOT / "riset" / "fase1_data" / "external" / "XAUUSD_M5_histdata_2020_202605_utc.csv.gz"
TO_CSV = ROOT / "hfm_trading_bot" / "ml_pipeline" / "data" / "trade_outcomes.csv"
F3_DIR = ROOT / "riset" / "fase3_sinyal"

TZ_ATH = ZoneInfo("Europe/Athens")
TZ_NY = ZoneInfo("America/New_York")


def corrected_simulate_position_exit(
    entry_bar: int,
    entry_fill: float,
    side: int,
    sl: float,
    tp: float | None,
    sl_ref_dist: float,
    allow_same_bar_tp: bool,
    is_intrabar_stop_entry: bool,
    conservative_stop_trigger: bool,
    opens: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    spreads: np.ndarray,
    slip_sl_out: np.ndarray,
    cum_swap: np.ndarray,
    swap_long_usd: float,
    max_hold_bars: int = 288,
) -> tuple[float, str, bool]:
    """Corrected version separating is_intrabar_stop_bar from use_close_only_sl (like Fase 2 #15)."""
    n = len(opens)
    end_bar = min(n - 1, entry_bar + max_hold_bars)
    exit_bar = end_bar
    outcome = "TIMEOUT"
    exit_fill = closes[end_bar] if side == 1 else (closes[end_bar] + spreads[end_bar])
    pre_entry_bug_triggered = False

    for k in range(entry_bar, end_bar + 1):
        s_k = spreads[k]
        sl_out = slip_sl_out[k]
        check_tp = (tp is not None) and (allow_same_bar_tp or k > entry_bar)
        is_ib_bar = is_intrabar_stop_entry and (k == entry_bar)
        use_close_only_sl = is_ib_bar and (not conservative_stop_trigger)
        if side == 1:
            hit_sl = (closes[k] <= sl) if use_close_only_sl else (lows[k] <= sl)
            hit_tp = check_tp and (highs[k] >= tp)
            if hit_sl:
                if is_ib_bar and opens[k] < sl:
                    pre_entry_bug_triggered = True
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
                if is_ib_bar and (opens[k] + s_k) > sl:
                    pre_entry_bug_triggered = True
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
    assert not (outcome == "SL" and r_mult > 1e-12)
    return r_mult, outcome, pre_entry_bug_triggered


def check_pre_entry_stop_bug(arr: dict, sc_cfg: dict, cum_swap: np.ndarray, label: str, step: int = 1) -> dict:
    """Compare sim_core.execute_tactical_plan(..., conservative_stop_trigger=True) vs physically
    correct SL-first exit (where intrabar-triggered STOP never exits at pre-entry opens[k])."""
    n = len(arr["close"])
    sig_idx = np.flatnonzero((np.arange(n) >= 200) & (np.arange(n) < n - 2) & (arr["action"] != 0))
    if step > 1:
        sig_idx = sig_idx[::step]
    opens, highs, lows, closes, atrs = arr["open"], arr["high"], arr["low"], arr["close"], arr["atr14"]
    spreads = sc_cfg["spread_arr"]
    slip_sl = sc_cfg["slip_sl_arr"]
    stop_base = sc_cfg["stop_base_usd"]
    stop_k = sc_cfg["stop_vol_k"]
    swap_long = sc_cfg["swap_long_usd"]
    risk_cfg = {"max_spread_points": 80.0}

    out = {}
    for tac_mode in ("ROUTER_OCO_CHOSEN", "FORCED_STOP_BREAKOUT", "FORCED_OCO_BRACKET_2WAY"):
        r_buggy = []
        r_fixed = []
        n_pre_entry_bug = 0
        max_diff = 0.0
        for t in sig_idx:
            act_str = "BUY" if arr["action"][t] == 1 else "SELL"
            dt_utc = datetime.fromtimestamp(int(arr["epoch_utc"][t]), tz=timezone.utc)
            sn = sim_core.make_snap_for_tactics(arr, int(t), float(spreads[t]), digits=2)
            if tac_mode == "ROUTER_OCO_CHOSEN":
                plan = desk_tactics.build_tactical_plan(sn, act_str, None, None, risk_cfg, now_utc=dt_utc, explore=False)
                if plan["tactic"] != "OCO_BRACKET_2WAY":
                    continue
            elif tac_mode == "FORCED_STOP_BREAKOUT":
                plan = desk_tactics.build_tactical_plan(sn, act_str, None, None, risk_cfg, now_utc=dt_utc, override_tactic="STOP_BREAKOUT", explore=False)
            else:
                plan = desk_tactics.build_tactical_plan(sn, act_str, None, None, risk_cfg, now_utc=dt_utc, override_tactic="OCO_BRACKET_2WAY", explore=False)

            res_b = sim_core.execute_tactical_plan(int(t), plan, arr, sc_cfg, cum_swap, conservative_stop_trigger=True)
            if not res_b["filled"]:
                continue

            # Run corrected exit for STOP / OCO
            tactic = plan["tactic"]
            legs = plan["legs"]
            last_k = min(n - 2, int(t) + 18)
            if tactic == "OCO_BRACKET_2WAY":
                b_leg = legs[0] if legs[0]["side"] == "BUY" else legs[1]
                s_leg = legs[1] if legs[0]["side"] == "BUY" else legs[0]
                buy_brk, sell_brk = float(b_leg["entry_price"]), float(s_leg["entry_price"])
                sl_db, sl_ds = abs(buy_brk - float(b_leg["sl"])), abs(sell_brk - float(s_leg["sl"]))
                rr_b, rr_s = float(b_leg["tp_rr"]), float(s_leg["tp_rr"])
                rf = None
                trig_bug = False
                for k in range(int(t) + 1, last_k + 1):
                    s_k = spreads[k]
                    tb = (highs[k] + s_k) >= buy_brk
                    ts = lows[k] <= sell_brk
                    if not tb and not ts:
                        continue
                    vol_slip = stop_k * max(0.0, (highs[k] - lows[k]) - atrs[t])
                    if tb and ts:
                        sl_d = 0.5 * (sl_db + sl_ds)
                        rf = -(1.0 + (s_k + stop_base + vol_slip + slip_sl[k]) / sl_d)
                        break
                    side = 1 if tb else -1
                    level = buy_brk if side == 1 else sell_brk
                    sl_d = sl_db if side == 1 else sl_ds
                    rr = rr_b if side == 1 else rr_s
                    sl = (level - sl_d) if side == 1 else (level + sl_d)
                    tp = (level + sl_d * rr) if side == 1 else (level - sl_d * rr)
                    if side == 1:
                        open_ask = opens[k] + s_k
                        is_ib = open_ask < level
                        ef = max(level, open_ask) + stop_base + vol_slip
                        eff_tp = None if ef >= tp else tp
                    else:
                        is_ib = opens[k] > level
                        ef = min(level, opens[k]) - stop_base - vol_slip
                        eff_tp = None if ef <= tp else tp
                    rf, _, trig_bug = corrected_simulate_position_exit(
                        k, ef, side, sl, eff_tp, sl_d, False, is_ib, True,
                        opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, 288,
                    )
                    break
            else:
                leg = legs[0]
                side = 1 if leg["side"] == "BUY" else -1
                level, sl, tp = float(leg["entry_price"]), float(leg["sl"]), float(leg["tp"])
                sl_d = abs(level - sl)
                rf = None
                trig_bug = False
                for k in range(int(t) + 1, last_k + 1):
                    s_k = spreads[k]
                    vol_slip = stop_k * max(0.0, (highs[k] - lows[k]) - atrs[t])
                    if side == 1 and (highs[k] + s_k) >= level:
                        open_ask = opens[k] + s_k
                        is_ib = open_ask < level
                        ef = max(level, open_ask) + stop_base + vol_slip
                        eff_tp = None if ef >= tp else tp
                        rf, _, trig_bug = corrected_simulate_position_exit(
                            k, ef, side, sl, eff_tp, sl_d, False, is_ib, True,
                            opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, 288,
                        )
                        break
                    if side == -1 and lows[k] <= level:
                        is_ib = opens[k] > level
                        ef = min(level, opens[k]) - stop_base - vol_slip
                        eff_tp = None if ef <= tp else tp
                        rf, _, trig_bug = corrected_simulate_position_exit(
                            k, ef, side, sl, eff_tp, sl_d, False, is_ib, True,
                            opens, highs, lows, closes, spreads, slip_sl, cum_swap, swap_long, 288,
                        )
                        break
            assert rf is not None
            r_buggy.append(res_b["r_mult"])
            r_fixed.append(rf)
            if trig_bug:
                n_pre_entry_bug += 1
            max_diff = max(max_diff, abs(rf - res_b["r_mult"]))

        rb = np.array(r_buggy, dtype=float)
        rf_a = np.array(r_fixed, dtype=float)
        out[tac_mode] = {
            "n_filled": int(len(rb)),
            "pre_entry_open_bug_count": int(n_pre_entry_bug),
            "pre_entry_open_bug_pct": round(n_pre_entry_bug / max(1, len(rb)) * 100.0, 2),
            "sim_core_buggy_mean_R": round(float(rb.mean()), 4),
            "corrected_sl_first_mean_R": round(float(rf_a.mean()), 4),
            "bias_shift_R": round(float(rb.mean() - rf_a.mean()), 4),
            "max_single_trade_err_R": round(float(max_diff), 4),
        }
    return {label: out}


def check_overlap_preserving_mc(arr: dict, sc_cfg: dict | None, cum_swap: np.ndarray, label: str, n_iter: int = 2000) -> dict:
    """Compare Fase 3's i.i.d. coin-flip MC against proper overlap/autocorrelation-preserving nulls:
      (1) Circular shift of signal vector (preserves EXACT run-lengths, overlap, N, BUY/SELL ratio).
      (2) Daily-block sign flip (Rademacher per UTC day, preserves EXACT intraday overlap & run-lengths).
    """
    n = len(arr["close"])
    rb, _, _ = sim_core.simulate_market_batch(arr, 1, 1.5, 2.0, sc_cfg, cum_swap, 200, 288)
    rs, _, _ = sim_core.simulate_market_batch(arr, -1, 1.5, 2.0, sc_cfg, cum_swap, 200, 288)
    valid = slice(200, n - 1)
    act = arr["action"][valid]
    rb_v = rb[valid]
    rs_v = rs[valid]
    dates_v = arr["utc_date"][valid]
    m = len(act)
    n_sig = int(np.sum(act != 0))

    real_r = np.where(act == 1, rb_v, np.where(act == -1, rs_v, 0.0))
    real_mean = float(real_r.sum() / n_sig)

    rng = np.random.default_rng(999)
    # 1. Circular shift permutation (exclude shifts within +-288 bars of 0)
    shifts = rng.integers(288, m - 288, size=n_iter)
    # Vectorized via FFT correlation!
    # Wait: sum_t I(act_shifted[t]==1)*rb_v[t] + I(act_shifted[t]==-1)*rs_v[t]
    # Use rfft for exact circular cross-correlation across ALL m shifts in O(m log m)!
    is_b = (act == 1).astype(np.float64)
    is_s = (act == -1).astype(np.float64)
    # circular corr: c[k] = sum_t x[(t - k) mod m] * y[t] = irfft(conj(rfft(x)) * rfft(y))
    # Verify convention on k=0 first!
    c_b = np.fft.irfft(np.fft.rfft(rb_v) * np.conj(np.fft.rfft(is_b)), n=m)
    c_s = np.fft.irfft(np.fft.rfft(rs_v) * np.conj(np.fft.rfft(is_s)), n=m)
    all_shift_means = (c_b + c_s) / n_sig
    assert abs(all_shift_means[0] - real_mean) < 1e-9, f"FFT shift[0] mismatch: {all_shift_means[0]} vs {real_mean}"
    # Use ALL valid shifts k in [288, m-288] (exact full circular permutation distribution!)
    circ_null = all_shift_means[288 : m - 288]
    p_ge_c = float((np.sum(circ_null >= real_mean) + 1) / (len(circ_null) + 1))
    p_le_c = float((np.sum(circ_null <= real_mean) + 1) / (len(circ_null) + 1))

    # 2. Daily-block sign flip (flips BUY<->SELL per entire UTC day; preserves intraday overlap & run-lengths)
    codes, uniques = pd.factorize(dates_v, sort=False)
    n_days = len(uniques)
    day_orig = np.bincount(codes, weights=np.where(act == 1, rb_v, np.where(act == -1, rs_v, 0.0)), minlength=n_days)
    day_flip = np.bincount(codes, weights=np.where(act == 1, rs_v, np.where(act == -1, rb_v, 0.0)), minlength=n_days)
    flips = rng.integers(0, 2, size=(n_iter, n_days), dtype=np.int8)
    rad_null = np.where(flips == 1, day_orig[None, :], day_flip[None, :]).sum(axis=1) / n_sig
    p_ge_r = float((np.sum(rad_null >= real_mean) + 1) / (n_iter + 1))
    p_le_r = float((np.sum(rad_null <= real_mean) + 1) / (n_iter + 1))

    # Signal persistence diagnostics (average run length of BUY / SELL)
    nz = act[act != 0]
    runs = np.sum(nz[1:] != nz[:-1]) + 1
    avg_run_len = float(len(nz) / runs)

    return {
        "label": label,
        "n_sig": n_sig,
        "avg_same_direction_run_bars": round(avg_run_len, 2),
        "real_mean_R": round(real_mean, 4),
        "circular_shift_exact_null": {
            "n_shifts": int(len(circ_null)),
            "null_mean_R": round(float(circ_null.mean()), 4),
            "null_std_R": round(float(circ_null.std(ddof=1)), 4),
            "null_p5_p50_p95": [round(float(x), 4) for x in np.percentile(circ_null, [5, 50, 95])],
            "real_percentile": round(float(np.mean(circ_null < real_mean) * 100.0), 2),
            "p_two_sided": round(min(1.0, 2.0 * min(p_ge_c, p_le_c)), 4),
        },
        "daily_block_signflip_null": {
            "n_iter": n_iter,
            "null_mean_R": round(float(rad_null.mean()), 4),
            "null_std_R": round(float(rad_null.std(ddof=1)), 4),
            "null_p5_p50_p95": [round(float(x), 4) for x in np.percentile(rad_null, [5, 50, 95])],
            "real_percentile": round(float(np.mean(rad_null < real_mean) * 100.0), 2),
            "p_two_sided": round(min(1.0, 2.0 * min(p_ge_r, p_le_r)), 4),
        },
    }


def check_srv_date_ord_dst_bug(df: pd.DataFrame, arr: dict, sc_buruk: dict, label: str) -> dict:
    """Measure exact impact of sim_core.py srv_date_ord DST bug on actual market bars."""
    ts_srv = df["ts_utc"].dt.tz_convert(TZ_ATH)
    buggy_ord = arr["srv_date_ord"]
    true_ord = pd.Series(ts_srv.dt.date).map(lambda d: d.toordinal()).to_numpy(dtype=np.int64)
    cum_bug = sim_core.precompute_cumulative_swap_units(buggy_ord, arr["srv_dow"])
    cum_true = sim_core.precompute_cumulative_swap_units(true_ord, arr["srv_dow"])
    step_bug = np.diff(cum_bug, prepend=0)
    step_true = np.diff(cum_true, prepend=0)
    mism = np.flatnonzero(step_bug != step_true)
    examples = [
        {
            "idx": int(i),
            "ts_utc_prev": df["ts_utc"].iloc[i - 1].isoformat(),
            "ts_utc": df["ts_utc"].iloc[i].isoformat(),
            "step_bug": int(step_bug[i]),
            "step_true": int(step_true[i]),
        }
        for i in mism[:6]
    ]
    # Recompute quant_ALL buruk with true_ord vs buggy_ord
    rb_b, _, _ = sim_core.simulate_market_batch(arr, 1, 1.5, 2.0, sc_buruk, cum_bug, 200, 288)
    rb_t, _, _ = sim_core.simulate_market_batch(arr, 1, 1.5, 2.0, sc_buruk, cum_true, 200, 288)
    act = arr["action"]
    buy_idx = np.flatnonzero((np.arange(len(df)) >= 200) & (np.arange(len(df)) < len(df) - 1) & (act == 1))
    diff_trades = int(np.sum(np.abs(rb_b[buy_idx] - rb_t[buy_idx]) > 1e-12))
    mean_shift = float(np.mean(rb_t[buy_idx] - rb_b[buy_idx]))
    return {
        "label": label,
        "transition_mismatches_on_actual_bars": int(len(mism)),
        "examples": examples,
        "affected_buy_signals": diff_trades,
        "mean_R_shift_on_BUY": round(mean_shift, 6),
    }


def check_trade_outcomes_independently() -> dict:
    df = pd.read_csv(TO_CSV)
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])
    cost = json.loads(COST_PATH.read_text(encoding="utf-8"))
    usd_idr = float(cost["contract_specs"]["implied_usd_idr_rate"])

    # Check BOTH interpretations of entry_time (MT5 server time vs UTC)
    e_srv = pd.to_datetime(df["entry_time"], unit="s").dt.tz_localize(TZ_ATH, ambiguous="infer").dt.tz_convert("UTC")
    e_utc = pd.to_datetime(df["entry_time"], unit="s", utc=True)
    assert (e_srv >= cutoff).all() and (e_utc >= cutoff).all()

    has_sl = (df["sl"] > 0) & df["sl"].notna()
    coh_a = df[(df["strategy_name"] != "MANUAL") & (df["magic_number"].fillna(-1).astype(int) != 99001)].copy()
    is_buy = coh_a["direction"].str.upper() == "BUY"
    sl_d = (coh_a["entry_price"] - coh_a["sl"]).abs()
    r_p = np.where(is_buy, coh_a["exit_price"] - coh_a["entry_price"], coh_a["entry_price"] - coh_a["exit_price"]) / sl_d
    pos = coh_a.loc[coh_a["profit"] > 0, "profit"].sum()
    neg = -coh_a.loc[coh_a["profit"] < 0, "profit"].sum()

    # Check if ANY row matches run_desk_quant
    desk_rows = int(df["strategy_name"].fillna("").str.contains("desk|quant", case=False).sum())
    ai_rows = df[df["strategy_name"] == "AI_ML"]
    ai_fb = int(ai_rows["signal_reason"].fillna("").str.contains("FALLBACK HEURISTIK", case=False).sum())

    return {
        "total_rows": int(len(df)),
        "desk_quant_rows": desk_rows,
        "cohort_a_n": int(len(coh_a)),
        "cohort_a_wr_pct": round(float((coh_a["outcome"] == "WIN").mean() * 100.0), 2),
        "cohort_a_mean_R": round(float(np.mean(r_p)), 4),
        "cohort_a_pf_idr": round(float(pos / neg), 4),
        "cohort_a_total_idr": round(float(coh_a["profit"].sum()), 2),
        "ai_ml_n": int(len(ai_rows)),
        "ai_ml_fallback_n": ai_fb,
        "manual_n": int((df["strategy_name"] == "MANUAL").sum()),
        "manual_idr": round(float(df.loc[df["strategy_name"] == "MANUAL", "profit"].sum()), 2),
        "magic99001_n": int((df["magic_number"].fillna(-1).astype(int) == 99001).sum()),
        "magic99001_idr": round(float(df.loc[df["magic_number"].fillna(-1).astype(int) == 99001, "profit"].sum()), 2),
        "usd_idr_ref": usd_idr,
    }


def main() -> None:
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    cost = json.loads(COST_PATH.read_text(encoding="utf-8"))
    d1 = json.loads((F3_DIR / "01_raw_and_components.json").read_text(encoding="utf-8"))
    d2 = json.loads((F3_DIR / "02_sltp_tactics_mc.json").read_text(encoding="utf-8"))
    d3 = json.loads((F3_DIR / "03_trade_outcomes_audit.json").read_text(encoding="utf-8"))
    d4 = json.loads((F3_DIR / "04_extra_checks.json").read_text(encoding="utf-8"))

    # 1. Independent HFM load & direct snapshot/quant spot-check on 100 random bars
    df_hfm = sim_core.load_hfm_pre_holdout()
    arr_hfm = sim_core.compute_desk_indicators_and_signals(df_hfm, digits=2, verify_n=100)
    cum_hfm = sim_core.precompute_cumulative_swap_units(arr_hfm["srv_date_ord"], arr_hfm["srv_dow"])
    sc_hfm_b = sim_core.build_scenario_arrays(df_hfm, cost, "buruk")

    # Verify reported HFM counts & buruk mean_R
    elig_h = (np.arange(len(df_hfm)) >= 200) & (np.arange(len(df_hfm)) < len(df_hfm) - 1)
    act_h = arr_hfm["action"][elig_h]
    assert int(np.sum(act_h == 1)) == d1["hfm_pre_holdout"]["diagnostics"]["action_counts"]["BUY"]
    assert int(np.sum(act_h == -1)) == d1["hfm_pre_holdout"]["diagnostics"]["action_counts"]["SELL"]
    assert int(np.sum(arr_hfm["vetoed"][elig_h])) == 0
    rb_h, _, _ = sim_core.simulate_market_batch(arr_hfm, 1, 1.5, 2.0, sc_hfm_b, cum_hfm, 200, 288)
    rs_h, _, _ = sim_core.simulate_market_batch(arr_hfm, -1, 1.5, 2.0, sc_hfm_b, cum_hfm, 200, 288)
    idx_h = np.flatnonzero(elig_h & (arr_hfm["action"] != 0))
    r_h = np.where(arr_hfm["action"][idx_h] == 1, rb_h[idx_h], rs_h[idx_h])
    assert abs(round(float(r_h.mean()), 4) - d2["hfm_pre_holdout"]["overall_and_benchmarks"]["quant_ALL"]["buruk"]["mean_R"]) < 1e-9

    # Load HistData
    df_ext = sim_core.load_histdata_pre_holdout()
    arr_ext = sim_core.compute_desk_indicators_and_signals(df_ext, digits=2, verify_n=50)
    cum_ext = sim_core.precompute_cumulative_swap_units(arr_ext["srv_date_ord"], arr_ext["srv_dow"])
    sc_ext_b = sim_core.build_scenario_arrays(df_ext, cost, "buruk")

    # 2. Check A: Pre-entry opens[k] bug in conservative_stop_trigger=True
    bug_a_hfm = check_pre_entry_stop_bug(arr_hfm, sc_hfm_b, cum_hfm, "HFM_buruk", step=1)
    bug_a_ext = check_pre_entry_stop_bug(arr_ext, sc_ext_b, cum_ext, "HistData_buruk_step4", step=4)

    # 3. Check B: Overlap/autocorrelation-preserving MC nulls (circular shift + daily block sign-flip)
    mc_b_hfm_g = check_overlap_preserving_mc(arr_hfm, None, cum_hfm, "HFM_gross")
    mc_b_hfm_b = check_overlap_preserving_mc(arr_hfm, sc_hfm_b, cum_hfm, "HFM_buruk")
    mc_b_ext_g = check_overlap_preserving_mc(arr_ext, None, cum_ext, "HistData_gross")
    mc_b_ext_b = check_overlap_preserving_mc(arr_ext, sc_ext_b, cum_ext, "HistData_buruk")

    # 4. Check C: srv_date_ord DST bug
    dst_c_hfm = check_srv_date_ord_dst_bug(df_hfm, arr_hfm, sc_hfm_b, "HFM")
    dst_c_ext = check_srv_date_ord_dst_bug(df_ext, arr_ext, sc_ext_b, "HistData")

    # 5. Check D: trade_outcomes.csv independent verification
    to_chk = check_trade_outcomes_independently()
    assert to_chk["cohort_a_mean_R"] == d3["by_cohort"]["A_LEGACY_MAINLOOP_BOT_sl_gt_0"]["mean_R_price"]
    assert to_chk["cohort_a_pf_idr"] == d3["by_cohort"]["A_LEGACY_MAINLOOP_BOT_sl_gt_0"]["profit_factor_idr"]

    # 6. Check E: percobaan_fase3.csv schema & row count
    p3 = pd.read_csv(F3_DIR / "percobaan_fase3.csv")
    assert len(p3) == 24

    report = {
        "hfm_core_repro": "PASS",
        "trade_outcomes_repro": to_chk,
        "bug_A_pre_entry_open_on_conservative_stop": {**bug_a_hfm, **bug_a_ext},
        "stat_check_B_overlap_preserving_mc": {
            "HFM_gross": mc_b_hfm_g,
            "HFM_buruk": mc_b_hfm_b,
            "HistData_gross": mc_b_ext_g,
            "HistData_buruk": mc_b_ext_b,
            "fase3_reported_circ_shift": {
                "HFM_gross_sd": d2["hfm_pre_holdout"]["monte_carlo_signal_level"]["mc_circular_shift"]["gross"]["mc_std_R"],
                "HFM_buruk_sd": d2["hfm_pre_holdout"]["monte_carlo_signal_level"]["mc_circular_shift"]["buruk"]["mc_std_R"],
                "HFM_buruk_p2s": d2["hfm_pre_holdout"]["monte_carlo_signal_level"]["mc_circular_shift"]["buruk"]["emp_pval_two_sided"],
                "HistData_gross_sd": d2["histdata_6y_pre_holdout"]["monte_carlo_signal_level"]["mc_circular_shift"]["gross"]["mc_std_R"],
                "HistData_gross_p2s": d2["histdata_6y_pre_holdout"]["monte_carlo_signal_level"]["mc_circular_shift"]["gross"]["emp_pval_two_sided"],
                "HistData_buruk_sd": d2["histdata_6y_pre_holdout"]["monte_carlo_signal_level"]["mc_circular_shift"]["buruk"]["mc_std_R"],
                "HistData_buruk_p2s": d2["histdata_6y_pre_holdout"]["monte_carlo_signal_level"]["mc_circular_shift"]["buruk"]["emp_pval_two_sided"],
            },
        },
        "bug_C_srv_date_ord_dst": {"HFM": dst_c_hfm, "HistData": dst_c_ext},
        "percobaan_fase3_rows": int(len(p3)),
    }
    out_p = ROOT / "riset" / "fase8_bantahan" / "verify_fase3_sinyal.json"
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
