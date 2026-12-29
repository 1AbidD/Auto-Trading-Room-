"""Independent math/logic checks for initial code audit (no market data touched).

Verifies:
1. Statistical power & MDE of scorecard.MIN_SCORES = 20 vs detecting delta = 0.1R.
2. False-refusal probability of scorecard.setup_refused on a zero-edge (0R) process.
3. Exploration impossibility in tactics_rl._pick_bandit_tactic prior margins.
4. Structural SELL bias in ml_pipeline/labeling.py (TP=2.0, SL=1.5) under symmetric random walk.
5. Asymmetry & dead-code threshold check on agents.run_desk_quant (XAUUSD M5 scale).
"""
from __future__ import annotations

import math
import random
from statistics import NormalDist

Z = NormalDist()


def check_scorecard_power() -> dict:
    # For a binary {-1R, +RR} trade with zero edge: E[R] = p*RR - (1-p)*1 = 0 => p = 1/(RR+1)
    # Var(R) = p*RR^2 + (1-p)*1 = RR
    results = {}
    z_alpha_2 = Z.inv_cdf(0.975)  # two-sided alpha=0.05
    z_alpha_1 = Z.inv_cdf(0.95)   # one-sided alpha=0.05
    z_beta = Z.inv_cdf(0.80)      # power=80%
    for rr in (1.45, 2.0, 2.8):
        sigma = math.sqrt(rr)  # exact std for zero-edge {-1, +RR}
        n_two_sided = math.ceil(((z_alpha_2 + z_beta) * sigma / 0.1) ** 2)
        n_one_sided = math.ceil(((z_alpha_1 + z_beta) * sigma / 0.1) ** 2)
        se_20 = sigma / math.sqrt(20)
        mde_20_two = (z_alpha_2 + z_beta) * se_20
        # setup_refused: n >= 20 and (n * avg_r) / (n + 10) <= -0.2 => avg_r <= -0.2 * (n+10)/n = -0.30 at n=20
        # Exact binomial probability for n=20 zero-edge binary {-1, +RR}:
        # Let k = wins, avg_r = (k*RR - (20-k))/20 <= -0.30 => k*(RR+1) <= 14 => k <= floor(14/(RR+1))
        p0 = 1.0 / (rr + 1.0)
        k_max = math.floor(14.0 / (rr + 1.0) + 1e-12)
        p_false_refuse_exact = sum(math.comb(20, k) * (p0 ** k) * ((1 - p0) ** (20 - k)) for k in range(k_max + 1))
        p_false_refuse_norm = Z.cdf(-0.30 / se_20)
        results[f"rr_{rr}"] = {
            "sigma_r": round(sigma, 4),
            "n_for_0.1R_80pct_two_sided": n_two_sided,
            "n_for_0.1R_80pct_one_sided": n_one_sided,
            "se_at_n20": round(se_20, 4),
            "ci95_halfwidth_at_n20": round(z_alpha_2 * se_20, 4),
            "mde_at_n20_two_sided": round(mde_20_two, 4),
            "k_max_refused_at_n20": k_max,
            "p_false_refuse_exact_n20": round(p_false_refuse_exact, 4),
            "p_false_refuse_norm_n20": round(p_false_refuse_norm, 4),
        }
    return results


def check_bandit_cold_start_exploration() -> dict:
    # From tactics_rl.py lines 21-43 & 138-140:
    # When arm has 0 trades and explore=True: score = base + (Beta(2,2) - 0.5) * 0.25
    # Max possible exploration swing is +0.125, min is -0.125 => max gap closeable is 0.25.
    prior_bias = {
        "trend_aligned": {
            "MARKET_SWING_RUNNER": 0.85, "LIMIT_PULLBACK": 0.70, "STOP_BREAKOUT": 0.55,
            "MARKET_RANGE_SCALP": 0.25, "OCO_BRACKET_2WAY": 0.15, "WAIT_BAD_TIMING": -0.50,
        },
        "trend_overextended": {
            "LIMIT_PULLBACK": 0.95, "MARKET_RANGE_SCALP": 0.40, "MARKET_SWING_RUNNER": 0.20,
            "STOP_BREAKOUT": 0.15, "OCO_BRACKET_2WAY": 0.10, "WAIT_BAD_TIMING": 0.10,
        },
        "range_mean_rev": {
            "MARKET_RANGE_SCALP": 0.80, "LIMIT_PULLBACK": 0.85, "OCO_BRACKET_2WAY": 0.45,
            "MARKET_SWING_RUNNER": 0.10, "STOP_BREAKOUT": 0.20, "WAIT_BAD_TIMING": 0.15,
        },
        "squeeze_two_way": {
            "OCO_BRACKET_2WAY": 0.95, "STOP_BREAKOUT": 0.75, "LIMIT_PULLBACK": 0.40,
            "MARKET_RANGE_SCALP": 0.30, "MARKET_SWING_RUNNER": 0.20, "WAIT_BAD_TIMING": 0.20,
        },
        "bad_timing_chop": {
            "WAIT_BAD_TIMING": 1.20, "OCO_BRACKET_2WAY": 0.30, "LIMIT_PULLBACK": 0.25,
            "MARKET_RANGE_SCALP": -0.30, "MARKET_SWING_RUNNER": -0.50, "STOP_BREAKOUT": -0.20,
        },
    }
    unreachable = {}
    for regime, priors in prior_bias.items():
        top_val = max(priors.values())
        top_tac = max(priors, key=priors.get)
        # Strictly unreachable at cold start if base + 0.125 < top_val - 0.125 (gap > 0.25)
        blocked = [t for t, v in priors.items() if (top_val - v) > 0.25]
        # Monte Carlo verify with 50,000 draws
        rng = random.Random(42)
        wins = {t: 0 for t in priors}
        for _ in range(50_000):
            draws = {t: v + (rng.betavariate(2.0, 2.0) - 0.5) * 0.25 for t, v in priors.items()}
            wins[max(draws, key=draws.get)] += 1
        assert all(wins[t] == 0 for t in blocked), f"Unexpected draw in {regime}"
        unreachable[regime] = {
            "top": top_tac,
            "unreachable_cold_start": blocked,
            "mc_pick_rates": {t: round(c / 50_000, 4) for t, c in wins.items() if c > 0},
        }
    return unreachable


def check_triple_barrier_asymmetry() -> dict:
    # Brownian motion / symmetric random walk hitting +a before -b: P(+a) = b/(a+b), P(-b) = a/(a+b)
    a, b = 2.0, 1.5
    analytic_buy = b / (a + b)
    analytic_sell = a / (a + b)
    # Discrete 16-bar simulation matching TripleBarrierConfig(2.0, 1.5, 16) with unit step ~ N(0, 1)
    rng = random.Random(123)
    counts = {"BUY": 0, "SELL": 0, "HOLD": 0}
    n_sim = 50_000
    for _ in range(n_sim):
        pos = 0.0
        lbl = "HOLD"
        for _bar in range(16):
            # approx bar range around close-to-close step (std=0.65 ATR)
            step = rng.gauss(0.0, 0.65)
            hi = max(pos, pos + step) + abs(rng.gauss(0.0, 0.25))
            lo = min(pos, pos + step) - abs(rng.gauss(0.0, 0.25))
            pos += step
            hit_u = hi >= a
            hit_l = lo <= -b
            if hit_u and hit_l:
                lbl = "BUY" if abs(a - (pos - step)) <= abs((pos - step) - (-b)) else "SELL"
                break
            if hit_u:
                lbl = "BUY"
                break
            if hit_l:
                lbl = "SELL"
                break
        counts[lbl] += 1
    assert counts["SELL"] > counts["BUY"], "Expected SELL bias under asymmetric barriers"
    return {
        "continuous_barrier_p_buy": round(analytic_buy, 4),
        "continuous_barrier_p_sell": round(analytic_sell, 4),
        "mc_16bar_rates": {k: round(v / n_sim, 4) for k, v in counts.items()},
    }


def check_quant_asymmetry() -> dict:
    # Exhaustive check of agents.run_desk_quant over synthetic indicator grid (no market data)
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hfm_trading_bot" / "agent_desk"))
    from desk.agents import run_desk_quant

    # Case 1: Strong uptrend (all SMAs bullish, MACD > 0) + RSI = 76.5 => fires SELL!
    snap_uptrend_rsi = {
        "close": 2650.0, "sma20": 2645.0, "sma50": 2640.0, "sma200": 2620.0,
        "rsi14": 76.5, "macd_hist": 1.2, "atr14": 2.5, "atr_pct": 0.094,
        "chg_5d_pct": 0.4, "bb_lower": 2635.0, "bb_upper": 2655.0,
    }
    res1 = run_desk_quant("XAUUSD", "2025-01-01", snap_uptrend_rsi)
    assert res1["action"] == "SELL" and res1["risk_verdict"] == "approve"

    # Case 2: Extreme volatility (ATR% = 4.0%, RSI = 20) in downtrend => SELL is NOT vetoed!
    snap_extreme_sell = {
        "close": 2600.0, "sma20": 2610.0, "sma50": 2620.0, "sma200": 2630.0,
        "rsi14": 20.0, "macd_hist": -3.0, "atr14": 104.0, "atr_pct": 4.0,
        "chg_5d_pct": -2.0, "bb_lower": 2580.0, "bb_upper": 2640.0,
    }
    res2 = run_desk_quant("XAUUSD", "2025-01-01", snap_extreme_sell)
    assert res2["trader_action"] == "SELL" and res2["risk_verdict"] == "approve" and res2["action"] == "SELL"

    # Case 3: Mirror extreme volatility (ATR% = 4.0%, RSI = 65) in uptrend => BUY IS vetoed!
    snap_extreme_buy = {
        "close": 2650.0, "sma20": 2640.0, "sma50": 2630.0, "sma200": 2620.0,
        "rsi14": 65.0, "macd_hist": 3.0, "atr14": 106.0, "atr_pct": 4.0,
        "chg_5d_pct": 2.0, "bb_lower": 2600.0, "bb_upper": 2680.0,
    }
    res3 = run_desk_quant("XAUUSD", "2025-01-01", snap_extreme_buy)
    assert res3["trader_action"] == "BUY" and res3["risk_verdict"] == "downgrade_to_hold" and res3["action"] == "HOLD"

    # Case 4: Exact 3/5 bearish vs 3/5 bullish (c vs sma20, sma20 vs sma50, macd)
    snap_3bull = {
        "close": 2650.0, "sma20": 2645.0, "sma50": 2640.0, "sma200": 2660.0,
        "rsi14": 70.0, "macd_hist": 0.5, "atr14": 2.0, "atr_pct": 0.075,
        "chg_5d_pct": 0.1, "bb_lower": 2635.0, "bb_upper": 2655.0,
    }
    snap_3bear = {
        "close": 2650.0, "sma20": 2655.0, "sma50": 2660.0, "sma200": 2640.0,
        "rsi14": 45.0, "macd_hist": -0.5, "atr14": 2.0, "atr_pct": 0.075,
        "chg_5d_pct": -0.1, "bb_lower": 2645.0, "bb_upper": 2665.0,
    }
    r3b = run_desk_quant("XAUUSD", "2025-01-01", snap_3bull)
    r3s = run_desk_quant("XAUUSD", "2025-01-01", snap_3bear)
    assert r3b["action"] == "HOLD" and r3s["action"] == "SELL"

    return {
        "uptrend_rsi76.5_action": res1["action"],
        "extreme_vol_sell_verdict": res2["risk_verdict"],
        "extreme_vol_buy_verdict": res3["risk_verdict"],
        "3of5_bull_action": r3b["action"],
        "3of5_bear_action": r3s["action"],
    }


if __name__ == "__main__":
    import json

    out = {
        "scorecard_power": check_scorecard_power(),
        "bandit_cold_start": check_bandit_cold_start_exploration(),
        "triple_barrier_asymmetry": check_triple_barrier_asymmetry(),
        "quant_asymmetry": check_quant_asymmetry(),
    }
    print(json.dumps(out, indent=2))
