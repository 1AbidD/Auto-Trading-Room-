"""Scores every office meeting against the candles that followed, so each agent has a track record.

A closed trade teaches a few times a week; a meeting teaches every time, including HOLDs and vetoes.
Results only re-weigh votes or refuse a setup: nothing here can raise a lot or lift a guard.
"""
from __future__ import annotations

HORIZON_BARS = 48  # 4 hours of M5
# Meetings overlap (4-hour outcomes, minutes apart), so 20 scores hold about 6 separate results: mostly luck.
MIN_SCORES = 500  # before a record may change a vote's weight
SETUP_REFUSE_N = 20  # refusing needs less proof: it can only skip a trade
SETUP_REFUSE_R = -0.2

SESSION_LABELS = {
    "asia_session": "sesi Asia", "london_core": "sesi London", "london_ny_overlap": "overlap London-NY",
    "ny_afternoon": "sesi New York", "rollover_dead": "jam rollover",
}
REGIME_LABELS = {
    "trend_aligned": "searah tren", "trend_overextended": "harga sudah jauh", "range_mean_rev": "pasar ranging",
    "squeeze_two_way": "range menyempit", "bad_timing_chop": "waktu buruk",
}


def ctx_label(ctx: str | None) -> str:
    session, regime, *_ = str(ctx or "").split("|") + [""]
    return ", ".join(x for x in (SESSION_LABELS.get(session), REGIME_LABELS.get(regime)) if x) or "situasi umum"


def side_results(bars, entry: float, sl_dist: float, rr: float, spread: float) -> tuple[float, float] | None:
    """(R of a BUY, R of a SELL) opened at bid `entry`; None while either is undecided."""
    bars = bars.iloc[:HORIZON_BARS]
    out = []
    for sign, fill, to_exit in ((1, entry + spread, 0.0), (-1, entry, spread)):  # bars are bid: SELL exits at ask
        r = None
        for high, low in zip(bars["high"] + to_exit, bars["low"] + to_exit):
            best, worst = (high, low) if sign == 1 else (low, high)
            # shortcut: order inside one candle is unknown, so touching both is a loss; use ticks if that matters
            if (worst - fill) * sign <= -sl_dist:
                r = -1.0
                break
            if (best - fill) * sign >= rr * sl_dist:
                r = rr
                break
        if r is None:
            if len(bars) < HORIZON_BARS:
                return None
            r = (bars["close"].iloc[-1] + to_exit - fill) * sign / sl_dist
        out.append(round(float(r), 2))
    return out[0], out[1]


def _result(row: dict, agent: str) -> tuple[float, bool]:
    r = {"BUY": row["r_buy"], "SELL": row["r_sell"]}
    call = row["calls"][agent]
    if call in r:
        return r[call], r[call] > 0
    # HOLD earns nothing, but was right if the trade it refused would have lost.
    refused = row["calls"].get("trader") if agent in ("risk", "bos") else None
    return 0.0, r.get(refused, r[row["proposed"]]) <= 0


def _shrunk(n: int, sum_r: float) -> float:
    return sum_r / (n + 10)


def report_cards(rows: list[dict]) -> dict[str, dict]:
    """Per agent: how often right, average R, vote weight, best session and last calls (rows oldest first)."""
    cards: dict[str, dict] = {}
    for row in rows:
        session = str(row["ctx"]).split("|")[0]
        for agent, call in row["calls"].items():
            r, ok = _result(row, agent)
            c = cards.setdefault(agent, {"n": 0, "correct": 0, "sum_r": 0.0, "sessions": {}, "recent": []})
            c["n"] += 1
            c["correct"] += ok
            c["sum_r"] += r
            c["sessions"].setdefault(session, []).append(r)
            c["recent"] = (c["recent"] + [{"call": call, "ok": ok, "r": r}])[-8:]
    for c in cards.values():
        c["avg_r"] = round(c["sum_r"] / c["n"], 2)
        c["weight"] = 1.0 if c["n"] < MIN_SCORES else round(min(2.0, max(0.25, 1 + _shrunk(c["n"], c["sum_r"]))), 2)
        known = {s: sum(v) / len(v) for s, v in c.pop("sessions").items() if len(v) >= 5}
        best = max(known, key=known.get, default=None)
        c["best_session"] = {"label": SESSION_LABELS.get(best, best), "avg_r": round(known[best], 2)} if best else None
    return cards


def tally(council: list[dict], cards: dict[str, dict]) -> dict[str, float]:
    out = {"BUY": 0.0, "SELL": 0.0, "HOLD": 0.0}
    for v in council:
        out[v["action"]] += cards.get(v["id"], {}).get("weight", 1.0)
    return {k: round(x, 2) for k, x in out.items()}


def setup_record(rows: list[dict], ctx: str, side: str) -> tuple[int, float]:
    """(times seen, average R) of taking `side` in this session, regime and signal direction."""
    rs = [r["r_buy"] if side == "BUY" else r["r_sell"] for r in rows if r["ctx"] == ctx]
    return len(rs), round(sum(rs) / len(rs), 2) if rs else 0.0


def setup_refused(n: int, avg_r: float) -> bool:
    return n >= SETUP_REFUSE_N and _shrunk(n, n * avg_r) <= SETUP_REFUSE_R
