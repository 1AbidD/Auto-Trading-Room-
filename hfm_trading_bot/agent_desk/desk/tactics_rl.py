"""Contextual Bandit Reinforcement Learning for Dynamic SL/TP, Entry Timing & OCO Tactics.

Combines real candle structure (Swing High/Low, Bollinger, SMA20/50, ATR, Spread, Session Killzone,
and Higher-TF M15/M30/H1 alignment) with an online Thompson-Sampling Contextual Bandit persisted in
SQLite (`state.db`). Every closed MT5 deal updates the posterior `(alpha, beta, ewma_r)` for its
`(session|regime, tactic)` pair so SL/TP width and entry timing adapt continuously.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

TACTICS = (
    "MARKET_SWING_RUNNER",   # Trend aligned: SL behind swing (1.1-2.1x ATR), TP wide (2.5-3.2R)
    "MARKET_RANGE_SCALP",    # Ranging/mean-rev: tight SL (0.85-1.25x ATR), quick TP (1.35-1.60R)
    "LIMIT_PULLBACK",        # Extended price: wait for pullback (BUY_LIMIT / SELL_LIMIT)
    "STOP_BREAKOUT",         # Pre-breakout: wait for level break (BUY_STOP / SELL_STOP)
    "OCO_BRACKET_2WAY",      # Coiled compression / 2-way setup: BUY_STOP above + SELL_STOP below (OCO)
    "WAIT_BAD_TIMING",       # Rollover spread spike / dead chop / imminent high-impact news blackout
)

# Domain-informed priors per regime before live deals accumulate
PRIOR_BIAS: dict[str, dict[str, float]] = {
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


def classify_session(now_utc: datetime | None = None) -> tuple[str, int, str]:
    """Return (session_bucket, base_timing_score 0-100, human_label)."""
    dt = now_utc or datetime.now(timezone.utc)
    h = dt.hour + dt.minute / 60.0
    if 21.75 <= h <= 23.15:
        return "rollover_dead", 22, "Rollover Spread Lebar (22:00 UTC)"
    if 12.0 <= h < 16.5:
        return "london_ny_overlap", 92, "London-NY Killzone (Likuiditas Puncak)"
    if 7.0 <= h < 12.0:
        return "london_core", 84, "Sesi London Utama"
    if 16.5 <= h < 20.5:
        return "ny_afternoon", 72, "Sesi New York Siang"
    return "asia_session", 56, "Sesi Asia (Range / Likuiditas Sedang)"


def classify_regime(snap: dict, action: str, reports: dict | None = None,
                    session_bucket: str = "london_core", max_spread_pts: float = 80.0) -> tuple[str, int, str]:
    """Inspect M5 structure + M15/M30/H1 alignment + spread + news to classify tactical regime."""
    c = float(snap.get("close") or 0.0)
    atr = float(snap.get("atr14") or 1.0)
    s20 = float(snap.get("sma20") or c)
    s50 = float(snap.get("sma50") or c)
    r14 = float(snap.get("rsi14") or 50.0)
    bb_u = float(snap.get("bb_upper") or (c + 2 * atr))
    bb_l = float(snap.get("bb_lower") or (c - 2 * atr))
    spread_pts = float(snap.get("spread_points") or 0.0)
    mtf = snap.get("mtf_context") or {}
    align = str(mtf.get("alignment") or "")
    news_pts = " ".join(((reports or {}).get("news") or {}).get("key_points") or [])

    # 1. Check bad timing: rollover window, excessive spread, or imminent +/-15m high-impact release
    imminent_news = any(f"CALENDAR {m:+d}m" in news_pts for m in range(-10, 16))
    if session_bucket == "rollover_dead" or (max_spread_pts > 0 and spread_pts > max_spread_pts * 0.92) or imminent_news:
        why = "Dekat rilis berita high-impact" if imminent_news else ("Jam rollover spread lebar" if session_bucket == "rollover_dead" else f"Spread tinggi ({spread_pts:.0f} pts)")
        return "bad_timing_chop", -35, why

    bb_width_atr = (bb_u - bb_l) / atr if atr > 0 else 4.0
    dist_s20_atr = abs(c - s20) / atr if atr > 0 else 0.0

    # 2. Coiled squeeze or neutral/HOLD decision where 2-way breakout trap shines
    if action == "HOLD" or bb_width_atr <= 2.35 or (align == "mixed_conflict" and 44.0 <= r14 <= 56.0):
        if bb_width_atr <= 2.6 or align == "mixed_conflict":
            return "squeeze_two_way", 6, f"Range menyempit / konflik MTF (BB {bb_width_atr:.1f}x ATR) -> cocok jebakan 2 arah / tunggu breakout"
        return "bad_timing_chop", -20, "Struktur dead-chop tanpa momentum bersih"

    # 3. Directional check: is M5 aligned with M15/M30/H1, and is price already stretched?
    mtf_agrees = (action == "BUY" and "bullish" in align) or (action == "SELL" and "bearish" in align)
    stretched = (action == "BUY" and (r14 >= 66.5 or dist_s20_atr >= 1.15)) or \
                (action == "SELL" and (r14 <= 33.5 or dist_s20_atr >= 1.15))

    if mtf_agrees and not stretched:
        return "trend_aligned", 10, f"M5 searah tren {align} & harga belum jenuh (RSI {r14:.1f})"
    if stretched:
        return "trend_overextended", -4, f"Harga sudah lari {dist_s20_atr:.2f}x ATR dari SMA20 (RSI {r14:.1f}) -> rawan pucuk, tunggu pullback"
    if (action == "BUY" and c < s50) or (action == "SELL" and c > s50) or "mixed" in align:
        return "range_mean_rev", 0, "Mode counter-swing / ranging -> wajib TP realistis & SL ketat"
    return "trend_aligned", 5, "Momentum searah struktur intraday"


def _swing_bounds(snap: dict, entry: float, atr: float) -> tuple[float, float]:
    """Recent 10-bar Swing Low and Swing High from real M5 candles."""
    recent = snap.get("recent") or []
    lows = [float(b["l"]) for b in recent if b.get("l") is not None]
    highs = [float(b["h"]) for b in recent if b.get("h") is not None]
    sw_low = min(lows) if lows else (entry - 1.2 * atr)
    sw_high = max(highs) if highs else (entry + 1.2 * atr)
    return sw_low, sw_high


def _pick_bandit_tactic(ctx: str, regime: str, action: str, store,
                        explore: bool = False, rng: random.Random | None = None) -> tuple[str, dict]:
    """Rank tactics using zero-centered Bayesian evidence update on top of prior bias."""
    priors = PRIOR_BIAS.get(regime, PRIOR_BIAS["trend_aligned"])
    arms = {r["tactic"]: r for r in (store.rl_arms(ctx) if store else [])}
    sampler = (rng or random.Random()) if explore else None
    scores: dict[str, float] = {}
    for tac in TACTICS:
        if action == "HOLD" and tac not in ("OCO_BRACKET_2WAY", "WAIT_BAD_TIMING"):
            continue
        base = priors.get(tac, 0.0)
        arm = arms.get(tac)
        if arm and arm["trades"] >= 1:
            alpha = float(arm["alpha"])
            beta = float(arm["beta"])
            mean_p = alpha / (alpha + beta)
            ewma_r = float(arm["ewma_r"])
            trades = float(arm["trades"])
            conf = min(1.0, trades / (trades + 2.0))
            delta = (mean_p - 0.50) * 1.4 + ewma_r * 0.35
            if explore and sampler is not None:
                p_draw = sampler.betavariate(alpha, beta)
                delta += (p_draw - mean_p) * 0.50
            scores[tac] = round(base + conf * delta, 4)
        else:
            if explore and sampler is not None:
                p_draw = sampler.betavariate(2.0, 2.0)
                scores[tac] = round(base + (p_draw - 0.50) * 0.25, 4)
            else:
                scores[tac] = round(base, 4)
    best = max(scores, key=scores.get)
    return best, {"ctx": ctx, "scores": scores, "learned_arms": len(arms), "explore": explore}


def sync_closed_deals(mt5_mod, cfg: dict, store) -> int:
    """Absorb newly closed MT5 desk deals into the Contextual Thompson-Sampling Bandit."""
    now_dt = datetime.now(timezone.utc)
    deals = mt5_mod.history_deals_get(now_dt - timedelta(days=14), now_dt + timedelta(days=1))
    if not deals:
        return 0
    acc = mt5_mod.account_info()
    eq = float(getattr(acc, "equity", 10000.0) or 10000.0)
    default_risk = max(1.0, eq * (float(cfg["risk"].get("max_risk_per_trade_pct", 0.25)) / 100.0))
    desk_magic = int(cfg["risk"].get("magic") or 0)
    offset_s = float((cfg.get("broker") or {}).get("server_utc_offset_hours") or 0.0) * 3600  # deal times are broker time
    since = float(store.get_kv("learning:since") or 0.0)

    opens: dict[int, dict] = {}
    for d in deals:
        if int(getattr(d, "entry", -1)) == 0 and getattr(d, "position_id", 0):
            opens[int(d.position_id)] = {
                "order": int(getattr(d, "order", 0) or 0),
                "comment": str(getattr(d, "comment", "") or ""),
                "magic": int(getattr(d, "magic", 0) or 0),
                "time": int(getattr(d, "time", 0) or 0),
            }

    learned = 0
    for d in deals:
        entry = int(getattr(d, "entry", -1))
        dtype = int(getattr(d, "type", -1))
        if entry not in (1, 2, 3) or dtype not in (0, 1):
            continue
        deal_tkt = int(getattr(d, "ticket", 0) or 0)
        closed_ts = float(getattr(d, "time", 0) or 0) - offset_s
        if not deal_tkt or closed_ts < since:
            continue
        pos_id = int(getattr(d, "position_id", 0) or 0)
        op = opens.get(pos_id) or {}
        magic = int(getattr(d, "magic", 0) or op.get("magic", 0) or 0)
        comment = " ".join(x for x in (op.get("comment", ""), str(getattr(d, "comment", "") or "")) if x)
        oco_rec = store.lookup_oco_by_comment_or_ticket(op.get("order") or pos_id, comment)
        is_desk = oco_rec is not None or (desk_magic and magic == desk_magic) or any(
            k in comment.lower() for k in ("dsk", "desk", "oco")
        )
        if not is_desk:
            continue
        net = (float(getattr(d, "profit", 0.0) or 0.0)
               + float(getattr(d, "swap", 0.0) or 0.0)
               + float(getattr(d, "commission", 0.0) or 0.0)
               + float(getattr(d, "fee", 0.0) or 0.0))
        if oco_rec:
            ctx = str(oco_rec["ctx"])
            tactic = str(oco_rec["tactic"])
            risk_amt = max(0.01, float(oco_rec["risk_amt"] or default_risk))
        else:
            open_ts = op["time"] - offset_s if op.get("time") else closed_ts
            sess_id, _, _ = classify_session(datetime.fromtimestamp(open_ts, timezone.utc))
            ctx = f"{sess_id}|trend_aligned"
            tactic = "MARKET_SWING_RUNNER"
            risk_amt = default_risk
        r_mult = net / risk_amt
        if store.record_rl_outcome(deal_tkt, ctx, tactic, r_mult, net, closed_ts):
            learned += 1
    return learned


def build_tactical_plan(snap: dict, action: str, reports: dict | None = None,
                        store=None, risk_cfg: dict | None = None,
                        now_utc: datetime | None = None,
                        override_tactic: str | None = None,
                        explore: bool = False,
                        rng: random.Random | None = None) -> dict:
    """Compute AI + Bandit RL dynamic SL/TP levels, entry timing score, and Market/Pending/OCO legs."""
    r_cfg = risk_cfg or {}
    c = float(snap.get("close") or 0.0)
    bid = float(snap.get("bid") or c)
    ask = float(snap.get("ask") or c)
    atr = float(snap.get("atr14") or max(0.0001, c * 0.002))
    s20 = float(snap.get("sma20") or c)
    nd = 2 if c >= 50 else 5
    spread = max(0.0, ask - bid)
    buf = max(spread * 1.5, 0.18 * atr)

    sess_id, base_score, sess_label = classify_session(now_utc)
    max_sp = float(r_cfg.get("max_spread_points") or 80.0)
    regime, reg_delta, reg_why = classify_regime(snap, action, reports, sess_id, max_sp)
    timing_score = max(5, min(99, base_score + reg_delta))
    ctx = f"{sess_id}|{regime}"

    best_tac, rl_diag = _pick_bandit_tactic(ctx, regime, action, store, explore=explore, rng=rng)
    if override_tactic and override_tactic in TACTICS:
        tactic = override_tactic
    else:
        tactic = best_tac

    sw_low, sw_high = _swing_bounds(snap, c, atr)
    expiry_min = 90
    legs: list[dict] = []

    def _mk_leg(order_kind: str, side: str, entry_p: float, sl_mult_lo: float, sl_mult_hi: float,
                rr_target: float, use_swing: bool = True) -> dict:
        is_b = (side == "BUY")
        if use_swing:
            raw_dist = (entry_p - (sw_low - buf)) if is_b else ((sw_high + buf) - entry_p)
        else:
            raw_dist = sl_mult_lo * atr
        sl_dist = max(sl_mult_lo * atr, min(sl_mult_hi * atr, raw_dist))
        sl_dist = max(sl_dist, spread * 2.5)
        tp_dist = sl_dist * rr_target
        sl_p = round(entry_p - sl_dist if is_b else entry_p + sl_dist, nd)
        tp_p = round(entry_p + tp_dist if is_b else max(0.0001, entry_p - tp_dist), nd)
        return {
            "order_type": order_kind,  # MARKET | BUY_LIMIT | SELL_LIMIT | BUY_STOP | SELL_STOP
            "side": side,
            "entry_price": round(entry_p, nd),
            "sl": sl_p,
            "tp": tp_p,
            "sl_atr_mult": round(sl_dist / atr, 2) if atr > 0 else 1.5,
            "tp_rr": round(rr_target, 2),
            "expiry_minutes": 0 if order_kind == "MARKET" else expiry_min,
        }

    dir_side = action if action in ("BUY", "SELL") else ("BUY" if c >= s20 else "SELL")

    if tactic == "WAIT_BAD_TIMING":
        verdict = "SKIP_BAD_TIMING"
        headline = f"Tunda Entry ({sess_label}): {reg_why}."
    elif tactic == "MARKET_SWING_RUNNER":
        verdict = "OPTIMAL_NOW"
        ep = ask if dir_side == "BUY" else bid
        rr = 2.8 if timing_score >= 80 else 2.4
        legs.append(_mk_leg("MARKET", dir_side, ep, 1.05, 2.10, rr, use_swing=True))
        headline = f"Market Trend Runner ({dir_side}): SL struktur Swing ({legs[0]['sl_atr_mult']}x ATR), TP lebar {rr}R."
    elif tactic == "MARKET_RANGE_SCALP":
        verdict = "OPTIMAL_NOW"
        ep = ask if dir_side == "BUY" else bid
        legs.append(_mk_leg("MARKET", dir_side, ep, 0.85, 1.30, 1.45, use_swing=True))
        headline = f"Market Range Target ({dir_side}): SL ketat ({legs[0]['sl_atr_mult']}x ATR), TP realistis 1.45R anti-balik arah."
    elif tactic == "LIMIT_PULLBACK":
        verdict = "WAIT_LEVEL"
        if dir_side == "BUY":
            pull_p = min(bid - max(0.45 * atr, spread * 2.0), max(sw_low + 0.15 * atr, min(s20, bid - 0.35 * atr)))
            legs.append(_mk_leg("BUY_LIMIT", "BUY", pull_p, 0.95, 1.65, 2.25, use_swing=True))
        else:
            pull_p = max(ask + max(0.45 * atr, spread * 2.0), min(sw_high - 0.15 * atr, max(s20, ask + 0.35 * atr)))
            legs.append(_mk_leg("SELL_LIMIT", "SELL", pull_p, 0.95, 1.65, 2.25, use_swing=True))
        headline = f"Tunggu Jemputan ({legs[0]['order_type']} @ {legs[0]['entry_price']}): jangan kejar harga pucuk, exp {expiry_min}m."
    elif tactic == "STOP_BREAKOUT":
        verdict = "WAIT_LEVEL"
        if dir_side == "BUY":
            brk_p = max(ask + max(0.35 * atr, spread * 2.0), sw_high + 0.12 * atr)
            legs.append(_mk_leg("BUY_STOP", "BUY", brk_p, 1.00, 1.75, 2.40, use_swing=False))
        else:
            brk_p = min(bid - max(0.35 * atr, spread * 2.0), sw_low - 0.12 * atr)
            legs.append(_mk_leg("SELL_STOP", "SELL", brk_p, 1.00, 1.75, 2.40, use_swing=False))
        headline = f"Konfirmasi Breakout ({legs[0]['order_type']} @ {legs[0]['entry_price']}): aktif hanya jika level tembus, exp {expiry_min}m."
    else:  # OCO_BRACKET_2WAY
        verdict = "BRACKET_2WAY"
        buy_brk = max(ask + max(0.40 * atr, spread * 2.5), sw_high + 0.12 * atr)
        sell_brk = min(bid - max(0.40 * atr, spread * 2.5), sw_low - 0.12 * atr)
        legs.append(_mk_leg("BUY_STOP", "BUY", buy_brk, 1.00, 1.60, 2.30, use_swing=False))
        legs.append(_mk_leg("SELL_STOP", "SELL", sell_brk, 1.00, 1.60, 2.30, use_swing=False))
        headline = (f"Jebakan 2 Arah OCO: BUY STOP @ {legs[0]['entry_price']} ATAU SELL STOP @ {legs[1]['entry_price']} "
                    f"(salah satu aktif -> arah lawan otomatis batal, exp {expiry_min}m).")

    primary = legs[0] if legs else None
    return {
        "tactic": tactic,
        "recommended_tactic": best_tac,
        "timing_verdict": verdict,
        "timing_score": timing_score,
        "session": sess_id,
        "session_label": sess_label,
        "regime": regime,
        "regime_reason": reg_why,
        "context_key": ctx,
        "headline": headline,
        "sl_atr_eff": primary["sl_atr_mult"] if primary else None,
        "tp_rr_eff": primary["tp_rr"] if primary else None,
        "expiry_minutes": expiry_min if verdict in ("WAIT_LEVEL", "BRACKET_2WAY") else 0,
        "legs": legs,
        "rl": rl_diag,
    }
