"""Quantify exact R impact of the two edge cases caught in Fase 2 05_order_types_and_tactics_sim.py:
1. LIMIT gap-open past SL on entry bar (7 trades in Exp 5A buruk): fake positive R vs real loss!
2. OCO_BRACKET_2WAY & STOP_BREAKOUT trigger-bar IVT sensitivity:
   - Optimistic bound (close-only SL on trigger bar, as in 05)
   - Conservative bound (low/high SL-first on trigger bar, strict BRIEF.md tie-breaker)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(r"d:\trading + github")
sys.path.insert(0, str(ROOT / "riset/fase2_eksekusi"))
import importlib

sim05 = importlib.import_module("05_order_types_and_tactics_sim")


def main() -> None:
    f2 = ROOT / "riset/fase2_eksekusi"
    cost_json = json.loads((f2 / "cost_scenarios.json").read_text(encoding="utf-8"))
    df = pd.read_csv(f2 / "pre_holdout_m5.csv.gz", parse_dates=["ts_utc"])
    df = sim05.compute_indicators(df)
    arrays = {
        "open": df["open"].to_numpy(dtype=float),
        "high": df["high"].to_numpy(dtype=float),
        "low": df["low"].to_numpy(dtype=float),
        "close": df["close"].to_numpy(dtype=float),
        "atr14": df["atr14"].to_numpy(dtype=float),
        "sma20": df["sma20"].to_numpy(dtype=float),
        "bb_u": df["bb_upper"].to_numpy(dtype=float),
        "bb_l": df["bb_lower"].to_numpy(dtype=float),
        "sw_low": df["sw_low10"].to_numpy(dtype=float),
        "sw_high": df["sw_high10"].to_numpy(dtype=float),
        "srv_date_ord": df["srv_date_ord"].to_numpy(dtype=np.int64),
        "srv_dow": df["srv_dow"].to_numpy(dtype=np.int8),
        "utc_date": df["utc_date_str"].to_numpy(),
        "zero": np.zeros(len(df), dtype=float),
    }
    sc_b = sim05.build_scenario_arrays(df, cost_json, "buruk")
    sess_col = df["session_dst"].to_numpy()
    valid_t = [
        t for t in range(60, len(df) - 288 - 2, 12)
        if sess_col[t] != "rollover_dead" and np.isfinite(arrays["atr14"][t]) and arrays["atr14"][t] > 0
    ]

    # 1. Inspect the exact 7 gap-past-SL Limit 0.35ATR trades in buruk!
    fake_win_trades = []
    fixed_r_delta_sum = 0.0
    n_filled_lim = 0
    for t in valid_t:
        a, c, sp_t = arrays["atr14"][t], arrays["close"][t], sc_b["spread_arr"][t]
        sl_d = 1.5 * a
        for side in (1, -1):
            lvl = (c - 0.35 * a) if side == 1 else (c + sp_t + 0.35 * a)
            sl = (lvl - sl_d) if side == 1 else (lvl + sl_d)
            res = sim05.run_single_order(t, "LIMIT", side, lvl, sl_d, 2.0, True, arrays, sc_b)
            if not res["filled"]:
                continue
            n_filled_lim += 1
            eb = res["entry_bar"]
            s_k = sc_b["spread_arr"][eb]
            # Check if open gapped past SL
            gapped = (
                (side == 1 and arrays["open"][eb] + s_k + sc_b["lim_slip_usd"] < sl)
                or (side == -1 and arrays["open"][eb] - sc_b["lim_slip_usd"] > sl)
            )
            if gapped:
                # True PnL if stopped immediately at market open (entry_fill = open + spread + lim_slip, exit = open - sl_out):
                # loss is at least spread + lim_slip + sl_out (never positive!)
                true_exit = (arrays["open"][eb] - sc_b["slip_sl_arr"][eb]) if side == 1 else (arrays["open"][eb] + s_k + sc_b["slip_sl_arr"][eb])
                entry_fill = (arrays["open"][eb] + s_k + sc_b["lim_slip_usd"]) if side == 1 else (arrays["open"][eb] - sc_b["lim_slip_usd"])
                true_r = ((true_exit - entry_fill) if side == 1 else (entry_fill - true_exit)) / sl_d
                fake_win_trades.append({
                    "t": t, "side": side, "eb": eb, "outcome_05": res["outcome"],
                    "r_05_buggy": round(float(res["r_mult"]), 4),
                    "r_corrected_same_bar_exit": round(float(true_r), 4),
                })
                fixed_r_delta_sum += (true_r - float(res["r_mult"]))

    # 2. Check OCO_BRACKET_2WAY & STOP_BREAKOUT conservative bound (force SL if low<=sl on trigger bar)
    def eval_oco_conservative(sc_cfg):
        ts_oco = [t for t in valid_t if (arrays["bb_u"][t] - arrays["bb_l"][t]) / arrays["atr14"][t] <= 2.35]
        r_opt, r_cons = [], []
        for t in ts_oco:
            c, a = arrays["close"][t], arrays["atr14"][t]
            sp = 0.0 if sc_cfg is None else sc_cfg["spread_arr"][t]
            bid, ask = c, c + sp
            buy_brk = max(ask + max(0.40 * a, sp * 2.5), arrays["sw_high"][t] + 0.12 * a)
            sell_brk = min(bid - max(0.40 * a, sp * 2.5), arrays["sw_low"][t] - 0.12 * a)
            sl_d = max(1.0 * a, sp * 2.5)
            res = sim05.run_oco_bracket(t, buy_brk, sell_brk, sl_d, 2.30, arrays, sc_cfg)
            if not res["filled"]:
                continue
            r_opt.append(res["r_mult"])
            if res.get("double_trigger"):
                r_cons.append(res["r_mult"])
                continue
            eb = res["entry_bar"]
            s_k = 0.0 if sc_cfg is None else sc_cfg["spread_arr"][eb]
            sl_out = 0.0 if sc_cfg is None else sc_cfg["slip_sl_arr"][eb]
            # Infer triggered side
            tb = (arrays["high"][eb] + s_k) >= buy_brk
            side = 1 if tb else -1
            lvl = buy_brk if side == 1 else sell_brk
            sl = (lvl - sl_d) if side == 1 else (lvl + sl_d)
            ambig = (
                (side == 1 and (arrays["open"][eb] + s_k) < lvl and arrays["low"][eb] <= sl and arrays["close"][eb] > sl)
                or (side == -1 and arrays["open"][eb] > lvl and (arrays["high"][eb] + s_k) >= sl and (arrays["close"][eb] + s_k) < sl)
            )
            if ambig:
                r_cons.append(-(1.0 + (res["entry_slip_usd"] + sl_out) / sl_d))
            else:
                r_cons.append(res["r_mult"])
        return {
            "n_filled": len(r_opt),
            "mean_R_ivt_optimistic_05": round(float(np.mean(r_opt)), 4),
            "mean_R_sl_first_conservative": round(float(np.mean(r_cons)), 4),
            "shift_R": round(float(np.mean(r_cons) - np.mean(r_opt)), 4),
        }

    out = {
        "limit035_buruk_gap_past_sl_bug": {
            "count": len(fake_win_trades),
            "n_filled": n_filled_lim,
            "mean_R_impact_on_all_filled": round(fixed_r_delta_sum / n_filled_lim, 5),
            "examples": fake_win_trades,
        },
        "oco_bracket_trigger_bar_sensitivity": {
            "gross": eval_oco_conservative(None),
            "buruk": eval_oco_conservative(sc_b),
        },
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
