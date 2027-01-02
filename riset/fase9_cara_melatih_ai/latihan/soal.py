"""Practice questions whose answers are computed by code, asked with the bot's own prompts.

Nothing here knows whether a trade made money: the model is taught to read numbers and follow a method, not to guess gold.
Every chart also appears upside down with the opposite answer, so BUY and SELL are taught equally.
The three rule types of the final exam (ujian_ai.py) are left out on purpose.
Self-check: python soal.py   (needs the `desk` package on sys.path)
"""
import json
import random
import re

import numpy as np
import pandas as pd

from desk import agents, market

OPP = {"BUY": "SELL", "SELL": "BUY", "HOLD": "HOLD"}
SIDE, STANCE = {1: "BUY", -1: "SELL", 0: "HOLD"}, {1: "bullish", -1: "bearish", 0: "neutral"}
NUM = {"bullish": 1, "bearish": -1, "neutral": 0}
VERDICT = ("action", "stance", "verdict")


def _reasons_first(schema, order):
    return {"type": "object", "required": order, "properties": {k: schema["properties"][k] for k in order}}


REPORT = _reasons_first(agents.REPORT, ["key_points", "stance", "risks"])
TRADE = _reasons_first(agents.TRADE, ["rationale", "action", "key_risks"])
RISK = _reasons_first(agents.RISK, ["notes", "verdict", "risk_flags"])
SWAP = {id(agents.REPORT): REPORT, id(agents.TRADE): TRADE, id(agents.RISK): RISK}


def messages(system, prompt, schema):
    """Byte for byte what desk.llm sends to Ollama."""
    return [{"role": "system", "content": f"{system}\n\nIMPORTANT: Respond ONLY with a single raw valid JSON object (no extra text before or after) "
             f"containing keys {schema['required']} matching this schema:\n{json.dumps(schema)}"}, {"role": "user", "content": prompt}]


def sign(x):
    return (x > 0) - (x < 0)


def cmp(na, a, nb, b):
    return f"{na} {a} {'>' if a > b else '<' if a < b else '='} {nb} {b}"


# ---------------------------------------------------------------- charts (made up, so no market history is memorised)
def chart(rng, bars=13500):
    """M5 candles with changing trend and volatility, plus the higher timeframes built from them."""
    seg, drift, vol = [], [], []
    while len(seg) < bars:
        n = int(rng.integers(40, 900)); seg += [0] * n
        drift += [float(rng.normal(0, 0.10))] * n; vol += [float(np.exp(rng.normal(0, 0.45)))] * n
    base = float(rng.uniform(0.00035, 0.0009))
    r = base * np.array(vol[:bars]) * (rng.standard_t(4, bars) / 1.41 + np.array(drift[:bars]))
    close = float(rng.uniform(1700, 5200)) * np.exp(np.cumsum(r))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, base * 0.05, bars))
    wick = np.abs(rng.normal(0, base * 0.6, (2, bars))) * np.array(vol[:bars])
    idx = pd.date_range("2025-01-06", periods=bars, freq="5min")
    m5 = pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * (1 + wick[0]), "low": np.minimum(open_, close) * (1 - wick[1]),
                       "close": close, "volume": rng.integers(80, 900, bars)}, index=idx).round(2)
    return with_higher(m5)


def with_higher(m5):
    how = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return {"M5": m5, **{tf: m5.resample(rule).agg(how).dropna() for tf, rule in (("M15", "15min"), ("M30", "30min"), ("H1", "1h"), ("H4", "4h"))}}


def mirror(frames, c):
    out = {}
    for tf, d in frames.items():
        m = d.copy(); m["open"], m["close"], m["high"], m["low"] = 2*c-d["open"], 2*c-d["close"], 2*c-d["low"], 2*c-d["high"]; out[tf] = m
    return out


def snapshot(frames, i, spread=0.33):
    """Same as desk.practice._snapshot."""
    bars = frames["M5"].iloc[max(0, i - 399):i + 1].copy()
    bid, now = round(float(bars["close"].iloc[-1]), 2), bars.index[-1] + pd.Timedelta(minutes=5)
    bars.attrs["hfm_live"] = {"source": "HFM MT5", "timeframe": "M5", "bid": bid, "ask": round(bid + spread, 2), "digits": 2,
                              "spread_points": round(spread * 100), "bar_time": now.strftime("%Y-%m-%d %H:%M")}
    snap = market.snapshot(bars)
    snap["mtf_context"] = market.build_mtf_context("XAUUSD", "M5", fetcher=lambda _, timeframe, count: frames[timeframe].loc[:now].iloc[-count:])
    return snap


# ---------------------------------------------------------------- the desk's method, one symmetric rule per seat
def _tf(snap, names=("M15", "M30", "H1", "H4")):
    h = snap["mtf_context"]["higher_timeframes"]
    return [(k, NUM[h[k]["bias"]]) for k in names if k in h]


def _tfs(pairs):
    return ", ".join(f"{k} {STANCE[b]}" for k, b in pairs)


def technical(s):
    c, h, r = s["close"], s["macd_hist"], s["rsi14"]
    signs = [sign(c - s["sma20"]), sign(s["sma20"] - s["sma50"]), sign(c - s["sma200"]), sign(h), sign(r - 50)]
    tf = _tf(s); votes = signs + [b for _, b in tf]; up, dn = votes.count(1), votes.count(-1)
    d = 1 if up - dn >= 3 else -1 if dn - up >= 3 else 0
    pts = [f"{cmp('Close', c, 'SMA20', s['sma20'])} ({STANCE[signs[0]]}) and {cmp('SMA20', s['sma20'], 'SMA50', s['sma50'])} ({STANCE[signs[1]]})",
           f"{cmp('Close', c, 'SMA200', s['sma200'])} ({STANCE[signs[2]]})",
           f"{cmp('MACD histogram', h, 'zero', 0)} ({STANCE[signs[3]]}) and {cmp('M5 RSI', r, 'midline', 50)} ({STANCE[signs[4]]})",
           f"Higher timeframes: {_tfs(tf)}",
           f"Count: {up} bullish and {dn} bearish signs. A lead of 3 is needed, so the stance is {STANCE[d]}"]
    risk = f"A close back {'below' if d > 0 else 'above'} SMA50 {s['sma50']} would break this view" if d else "A breakout would end the balance between both sides"
    return d, {"key_points": pts, "stance": STANCE[d], "risks": [risk]}


def legend(pid, s, news, chart_st):
    """Returns (direction, reasons, main risk)."""
    c, s20, s50, s200, r = s["close"], s["sma20"], s["sma50"], s["sma200"], s["rsi14"]
    angle = agents._legend_angle(pid, s, {"technical": {"stance": STANCE[chart_st]}, **({"news": {"stance": STANCE[news]}} if news is not None else {})})
    nw = news or 0
    told = re.search(r"signal is (bullish|bearish|neutral)", angle)
    if told:
        d = NUM[told[1]]; atr = s["atr14"]; h = s["macd_hist"]; beat = 1 if h > 0 and r >= 50 else -1 if h < 0 and r < 50 else 0
        why = {"kovner": lambda: f"{cmp('Close', c, 'SMA20', s20)}, a gap of {abs(c - s20) / atr:.1f} ATR. Price confirms a side only from 0.5 ATR.",
               "lipschutz": lambda: f"Room to the range high {(s['high_252'] - c) / atr:.1f} ATR, to the range low {(c - s['low_252']) / atr:.1f} ATR. The wider side needs at least 3 ATR.",
               "krieger": lambda: f"{cmp('Close', c, 'upper band', s['bb_upper'])}, {cmp('Close', c, 'lower band', s['bb_lower'])}, M5 RSI {r} against the extremes 68 and 32. An overstretched side snaps back.",
               "marcus": lambda: f"M5 momentum is {STANCE[beat]}: MACD histogram {s['macd_hist']} and RSI {r}. Higher timeframes {s['mtf_context']['alignment']}, news {STANCE[nw]}. A trade needs momentum and higher timeframes on one side and no news against it."}[pid]()
        return d, f"{why} The signal is {told[1]}.", "The signal fades if price returns to its average"
    if pid == "soros":
        d, c20 = sign(c - s50), s["chg_20bar_pct"]
        why = f"{cmp('Close', c, 'SMA50', s50)} and the 20-bar change is {c20}%. Chart {STANCE[chart_st]}, news {STANCE[nw]}, M5 RSI {r}."
        if d and sign(c20) == d and (r >= 70 if d > 0 else r <= 30):
            return -d, f"{why} The move is exhausted beyond RSI {70 if d > 0 else 30}, so it is ready to snap back.", "A strong trend can stay exhausted for long"
        if d and sign(c20) == d and chart_st == d and nw != -d:
            return d, f"{why} Trend, change and chart feed the same {STANCE[d]} loop and RSI is not exhausted.", "The loop breaks if price crosses SMA50"
        return 0, f"{why} They do not form one loop, so there is no edge.", "A new loop can start without warning"
    names, d = {"druckenmiller": (("M15", "M30", "H1"), sign(c - s50)), "ptj": (("M30", "H1"), sign(c - s200)),
                "lien": (("M15", "M30"), sign(c - s20) if sign(c - s20) == sign(c - s50) else 0)}[pid]
    tf = _tf(s, names); same, against = sum(b == d for _, b in tf), sum(b == -d for _, b in tf)
    need = 2 if pid == "druckenmiller" else 1
    why = {"druckenmiller": cmp("Close", c, "SMA50", s50), "ptj": cmp("Close", c, "SMA200", s200),
           "lien": f"{cmp('Close', c, 'SMA20', s20)}, {cmp('Close', c, 'SMA50', s50)}, M5 RSI {r}"}[pid] + f". Higher timeframes: {_tfs(tf)}. News {STANCE[nw]}."
    ok = d and same >= need and not against and (pid == "ptj" or nw != -d) and (pid != "lien" or 30 < r < 70)
    if ok:
        return d, f"{why} Nothing opposes the {STANCE[d]} side.", f"A higher timeframe turning {STANCE[-d]} removes the edge"
    block = "The picture is not aligned" if not d or against or same < need else "News is against the trade" if nw == -d else f"RSI {r} is outside 30 to 70"
    return 0, f"{why} {block}, so there is no edge.", "Waiting can miss the start of a move"


def _align(s):
    a = s["mtf_context"]["alignment"]
    return 1 if "bullish" in a else -1 if "bearish" in a else 0


def trader(s, votes, chart_st, quant):
    lead = votes["BUY"] - votes["SELL"]; d = sign(lead) if abs(lead) >= 2 else 0; al = _align(s)
    why = (f"Votes: BUY {votes['BUY']}, SELL {votes['SELL']}, HOLD {votes['HOLD']}, a lead of {abs(lead)}. Technical report {STANCE[chart_st]}, "
           f"higher timeframes {s['mtf_context']['alignment']}" + (f", quant signal {quant}." if quant else "."))
    if not d:
        return "HOLD", f"{why} A lead of 2 votes is needed, so wait."
    bad = [n for n, x in (("the technical report", chart_st), ("the higher timeframes", al), ("the quant signal", NUM.get({"BUY": "bullish", "SELL": "bearish"}.get(quant), 0))) if x == -d]
    return ("HOLD", f"{why} The vote says {SIDE[d]} but {' and '.join(bad)} point the other way, so wait.") if bad else (SIDE[d], f"{why} The vote says {SIDE[d]} and nothing points the other way.")


def risk(s, votes, chart_st, proposed):
    if proposed == "HOLD":
        return "approve", "The proposal is HOLD, which opens no position, so there is nothing to downgrade.", []
    d, al, lead = (1 if proposed == "BUY" else -1), _align(s), votes["BUY"] - votes["SELL"]
    why = f"Proposed {proposed} needs {STANCE[d]} evidence. Higher timeframes {s['mtf_context']['alignment']}, technical report {STANCE[chart_st]}, votes BUY {votes['BUY']} and SELL {votes['SELL']}."
    bad = (["higher timeframes against the trade"] if al == -d else []) + (["technical report against the trade"] if chart_st == -d else []) + (["no vote majority for the trade"] if lead * d < 1 else [])
    return ("downgrade_to_hold", f"{why} Conflict: {', '.join(bad)}.", bad) if bad else ("approve", f"{why} No conflict with the trade.", [])


def meeting(snap, news_side, flip, seed):
    """One full meeting through the bot's own run_desk; returns (kind, messages, answer) for every seat except news.

    `flip` says the chart is the upside-down twin, so the random mistakes of colleagues are turned over with it."""
    out, state = [], {"votes": {"BUY": 0, "SELL": 0, "HOLD": 0}}
    rnd = random.Random(seed); quant = rnd.choice(["BUY", "SELL", None])
    if flip and quant:
        quant = OPP[quant]
    by_name = {v["name"]: k for k, v in agents.FOREX_LEGENDS.items()}

    def turned(action):
        return OPP[action] if flip else action

    def ask(system, prompt, schema, tier="quick"):
        sch = SWAP[id(schema)]; role = system[:120]
        if "news and sentiment" in role:
            return {"stance": STANCE[news_side], "key_points": [f"The headlines lean {STANCE[news_side]} for gold"], "risks": ["Headlines can reverse"]}
        if "technical analyst" in role:
            d, ans = technical(s); state["chart"] = d; kind, reply = "analis", dict(ans)
        elif "legendary" in role:
            pid = by_name[re.search(r"trader (.+?) \(", role)[1]]
            d, why, rk = legend(pid, s, news_side, state["chart"])
            kind, ans = pid, {"rationale": why, "action": SIDE[d], "key_risks": [rk]}; reply = dict(ans)
            if rnd.random() < 0.35:
                reply["action"] = turned(rnd.choice(["BUY", "SELL", "HOLD"]))
            state["votes"][reply["action"]] += 1
        elif "risk manager" in role:
            v, why, flags = risk(s, state["votes"], state["chart"], state["proposed"])
            kind, ans = "risiko", {"notes": why, "verdict": v, "risk_flags": flags}; reply = ans
        else:
            a, why = trader(s, state["votes"], state["chart"], quant)
            kind, ans = "trader", {"rationale": why, "action": a, "key_risks": ["A sudden news spike can skip the stop"]}; reply = dict(ans)
            if rnd.random() < 0.5:
                reply["action"] = turned(rnd.choice(["BUY", "SELL", "HOLD"]))
            state["proposed"] = reply["action"]
        out.append((kind, messages(system, prompt, sch), ans))
        return dict(reply)

    s = {k.replace("d_pct", "bar_pct"): v for k, v in snap.items()}  # run_desk renames them the same way
    agents.run_desk(ask, "XAUUSD", snap["last_bar"], snap, None if news_side is None else ["headline"], 1, debate_mode="council",
                    lessons=[f"FAKTA RAPAT INI: sinyal quant sekarang {quant}."] if quant else None)
    return out


def desk_questions(seed, charts=4, per_chart=12):
    rng = np.random.default_rng(seed); out = []
    for _ in range(charts):
        fr = chart(rng)
        for i in rng.choice(np.arange(11300, len(fr["M5"]) - 1), per_chart, replace=False):
            c = float(fr["M5"]["close"].iloc[i]); news, sv = int(rng.integers(-1, 2)) if rng.random() < 0.5 else None, int(rng.integers(1 << 30))
            for flip, f in ((False, fr), (True, mirror(fr, c))):
                out += meeting(snapshot(f, int(i)), None if news is None else -news if flip else news, flip, sv)
    return out


HEADLINES = ("Dollar steadies as traders wait for inflation data", "Fed officials signal patience on interest rates", "Gold demand from central banks stays firm",
             "Treasury yields climb after strong jobs report", "Stocks rally as growth fears ease", "Geopolitical tension lifts demand for safe havens",
             "US consumer prices rise less than expected", "US consumer prices rise more than expected", "Dollar falls to a three-month low", "Dollar climbs to a three-month high",
             "Jobless claims come in close to forecasts", "Oil slips on higher supply", "Investors trim gold holdings as risk appetite returns", "Gold funds report new inflows",
             "Fed minutes show split over the next move", "Retail sales miss forecasts", "Manufacturing activity beats forecasts", "Markets quiet ahead of holiday")


def news_questions(seed, n):
    """News prompts without an answer: the untrained model answers them itself, so training does not wipe out that skill."""
    rnd = random.Random(seed); out = []
    for _ in range(n):
        items = rnd.sample(HEADLINES, rnd.randint(1, 5))
        out.append(("berita", messages(agents.system_prompt("news and sentiment analyst", "2026-06-01", "M5"),
                                       f"Assess the sentiment and impact of these items for XAUUSD.\n{agents._fence(items)}", REPORT), {k: None for k in REPORT["required"]}))
    return out


# ---------------------------------------------------------------- written rules, 12 kinds (none of the exam's three)
def rule_question(rng):
    k = int(rng.integers(12)); u = lambda a, b: float(rng.uniform(a, b)); tight = 10 ** u(-1.3, 0.3)  # many close calls
    p = round(u(1700, 5200), 2); atr = round(p * u(0.0006, 0.004), 2); near = lambda x, w=1.0: round(x + float(rng.normal(0, atr * tight * w)), 2)
    d, f = 0, None
    if k == 0:
        m, g, r = round(u(-4, 4), 4), 0, round(u(25, 75), 1); g = round(m + float(rng.normal(0, tight)), 4)
        d = 1 if m > g and r < 65 else -1 if m < g and r > 35 else 0
        q = f"MACD {m}, MACD signal {g}, RSI {r}."; R = ("MACD is above its signal and RSI is below 65", "MACD is below its signal and RSI is above 35")
        w = f"{cmp('MACD', m, 'signal', g)}. RSI {r} is {'below' if r < 65 else 'not below'} 65 and {'above' if r > 35 else 'not above'} 35."
    elif k == 1:
        h, l, b = near(p, 1), None, round(atr * u(0.05, 0.4), 2); l = round(h - atr * u(1, 6), 2); p = round(rng.choice([h + b, l - b, (h + l) / 2]) + float(rng.normal(0, atr * tight * 0.5)), 2)
        hi, lo = round(h + b, 2), round(l - b, 2); d = 1 if p > hi else -1 if p < lo else 0
        q = f"Price {p}, 20-bar high {h}, 20-bar low {l}, buffer {b}."; R = ("price is above the 20-bar high plus the buffer", "price is below the 20-bar low minus the buffer")
        w = f"High plus buffer = {hi}, low minus buffer = {lo}. {cmp('Price', p, 'upper trigger', hi)}; {cmp('Price', p, 'lower trigger', lo)}."
    elif k == 2:
        e, n = near(p, 3), round(u(0.5, 2), 1); x = round((p - e) / atr, 2)
        d = 1 if x >= n else -1 if x <= -n else 0
        if abs(abs(x) - n) < 0.02: return rule_question(rng)
        q = f"Price {p}, EMA12 {e}, ATR {atr}."; R = (f"price is at least {n} ATR above EMA12", f"price is at least {n} ATR below EMA12")
        w = f"Price minus EMA12 = {round(p - e, 2)}, which is {x} ATR. The limit is {n} ATR."
    elif k == 3:
        t = [int(x) for x in rng.choice([1, 1, 0, -1, -1], 4)]; n = int(rng.integers(2, 4)); up, dn = t.count(1), t.count(-1)
        d = 1 if up >= n and not dn else -1 if dn >= n and not up else 0; names = ("M15", "M30", "H1", "H4")
        q = "Trends: " + ", ".join(f"{a} {STANCE[b]}" for a, b in zip(names, t)) + "."
        R = (f"at least {n} timeframes are bullish and none is bearish", f"at least {n} timeframes are bearish and none is bullish")
        w = f"Bullish: {up}. Bearish: {dn}. Needed: {n} on one side and 0 on the other."
    elif k == 4:
        o, sp, n = near(p, 1), round(atr * u(0.05, 0.5), 2), int(rng.choice([15, 20, 25, 30])); lim = round(atr * n / 100, 3)
        if abs(sp - lim) < 0.01: return rule_question(rng)
        d = sign(p - o) if sp <= lim else 0
        q = f"Last candle open {o}, close {p}. Spread {sp}, ATR {atr}."; R = (f"the candle closed above its open and the spread is at most {n}% of ATR", f"the candle closed below its open and the spread is at most {n}% of ATR")
        w = f"{n}% of ATR = {lim}. {cmp('Spread', sp, 'limit', lim)}. {cmp('Close', p, 'open', o)}."
    elif k == 5:
        cl = [p]
        side = int(rng.choice([1, -1, 0]))
        for _ in range(3): cl.append(round(cl[-1] + (abs(float(rng.normal(0, atr * tight))) + 0.01) * (side or int(rng.choice([1, -1]))), 2))
        st = [sign(b - a) for a, b in zip(cl, cl[1:])]; d = 1 if min(st) == 1 else -1 if max(st) == -1 else 0
        q = f"Last four closes, oldest first: {cl[0]}, {cl[1]}, {cl[2]}, {cl[3]}."; R = ("each close is higher than the one before it", "each close is lower than the one before it")
        w = "; ".join(f"{b} {'>' if b > a else '<' if b < a else '='} {a}" for a, b in zip(cl, cl[1:])) + "."
    elif k == 6:
        a, b, n = round(u(-1, 1), 2), round(u(-1, 1), 2), round(u(0.1, 0.5), 2)
        d = 1 if a >= n and b > 0 else -1 if a <= -n and b < 0 else 0
        q = f"Change over 20 bars {a}%, change over 5 bars {b}%."; R = (f"the 20-bar change is at least +{n}% and the 5-bar change is positive", f"the 20-bar change is -{n}% or lower and the 5-bar change is negative")
        w = f"20-bar change {a}% against the limits +{n}% and -{n}%. 5-bar change {b}% is {'positive' if b > 0 else 'negative' if b < 0 else 'zero'}."
    elif k == 7:
        s, lot, mx = round(atr * u(0.5, 3), 2), float(rng.choice([0.01, 0.02, 0.03, 0.05, 0.1])), None; loss = round(s * lot * 100, 2); mx = round(loss * u(0.5, 1.8), 2); t = int(rng.choice([1, -1]))
        if abs(loss - mx) < 0.02: return rule_question(rng)
        d = t if loss <= mx else 0
        q = f"Trend {STANCE[t]}. Stop distance {s}, lot {lot}, 100 ounces per lot, maximum loss {mx}."; R = ("the trend is bullish and the loss at the stop is at most the maximum loss", "the trend is bearish and the loss at the stop is at most the maximum loss")
        w = f"Loss at the stop = {s} x {lot} x 100 = {loss}. {cmp('Loss', loss, 'maximum', mx)}. Trend {STANCE[t]}."
    elif k == 8:
        lo = round(p, 2); hi = round(lo + atr * u(3, 12), 2); pos = float(rng.choice([u(0, .35), u(.65, 1), u(.2, .8)])); x = round(lo + (hi - lo) * pos, 2); n = int(rng.choice([15, 20, 25])); pc = round((x - lo) / (hi - lo) * 100, 1)
        if min(abs(pc - n), abs(pc - 100 + n)) < 0.5: return rule_question(rng)
        d = 1 if pc <= n else -1 if pc >= 100 - n else 0
        q = f"Range high {hi}, range low {lo}, price {x}."; R = (f"price sits in the lowest {n}% of the range", f"price sits in the highest {n}% of the range")
        w = f"Price is {round(x - lo, 2)} above the low in a range of {round(hi - lo, 2)}, which is {pc}%. The zones are up to {n}% and from {100 - n}%."
    elif k == 9:
        mins, n, a, b = int(rng.integers(3, 120)), int(rng.choice([15, 30, 45, 60])), near(p, 1), None
        d = sign(p - a) if mins >= n else 0
        q = f"Price {p}, SMA100 {a}. Next high-impact news in {mins} minutes."; R = (f"price is above SMA100 and the news is at least {n} minutes away", f"price is below SMA100 and the news is at least {n} minutes away")
        w = f"News in {mins} minutes is {'at least' if mins >= n else 'less than'} {n}. {cmp('Price', p, 'SMA100', a)}."
    elif k == 10:
        a, b, e = near(p, 4), near(p, 4), near(p, 1.5); n = round(u(0.3, 1), 1); x = round(abs(p - e) / atr, 2); t = sign(a - b)
        if abs(x - n) < 0.02: return rule_question(rng)
        d = t if x <= n else 0
        q = f"Price {p}, SMA20 {e}, SMA50 {a}, SMA200 {b}, ATR {atr}."; R = (f"SMA50 is above SMA200 and price is within {n} ATR of SMA20", f"SMA50 is below SMA200 and price is within {n} ATR of SMA20")
        w = f"{cmp('SMA50', a, 'SMA200', b)}. Distance to SMA20 = {round(abs(p - e), 2)}, which is {x} ATR against a limit of {n}."
    else:
        t, m, r, v = (int(x) for x in rng.choice([1, -1, 0], 4)); n = int(rng.integers(2, 4)); z = t + m + r + v
        d = 1 if z >= n else -1 if z <= -n else 0
        q = f"Trend {STANCE[t]}, momentum {STANCE[m]}, structure {STANCE[r]}, volume {STANCE[v]}. Score each bullish +1, bearish -1, neutral 0."; R = (f"the total score is +{n} or higher", f"the total score is -{n} or lower")
        w = f"Scores: {t}, {m}, {r}, {v}. Total {z} against +{n} and -{n}."
    buy, sell = f"BUY only if {R[0]}.", f"SELL only if {R[1]}."
    rules = f"{buy} {sell}" if rng.random() < 0.5 else f"{sell} {buy}"
    lead = rng.choice(["Rule:", "Desk rule:", "Apply this rule:"]); tail = rng.choice(["Otherwise HOLD.", "In every other case HOLD."])
    parts = [q, f"{lead} {rules} {tail}"]
    system = rng.choice(["You are the trader on a research desk. Apply the written rule to the numbers.", "You are a rule checker on a trading desk. Use only the rule you are given.", "You are the execution desk. Do exactly what the rule says."])
    end = f"That meets the {SIDE[d]} rule." if d else "Neither rule is met, so HOLD."
    return f"aturan_{k}", messages(str(system), " ".join(parts if rng.random() < 0.75 else parts[::-1]), _reasons_first(RULE, ["rationale", "action"])), {"rationale": f"{w} {end}", "action": SIDE[d]}


RULE = {"properties": {"action": agents.TRADE["properties"]["action"], "rationale": {"type": "string", "description": "compare the numbers step by step"}}}


def build(seed, n, share_rules=0.35, skip=()):
    """n questions, with the possible answers of every kind kept in balance."""
    rng = np.random.default_rng(seed); pool = {}; want = int(n * (1 - share_rules)); out = []
    kinds = ["analis", *agents.FOREX_LEGENDS, "trader", "risiko"]; weight = {"analis": 1.5, "trader": 2.5, "risiko": 1.5}; total = sum(weight.get(k, 1) for k in kinds)
    sets = 0
    while True:
        for kind, msg, ans in desk_questions([seed, sets]):
            pool.setdefault((kind, next(ans[v] for v in VERDICT if v in ans)), []).append((kind, msg, ans))
        sets += 1
        quota = {key: int(want * weight.get(key[0], 1) / total / len([1 for q in pool if q[0] == key[0]])) + 1 for key in pool}
        if all(len(pool[k]) >= quota[k] for k in pool) or sets >= max(6, n // 120): break
    for key, rows in pool.items():
        rng.shuffle(rows); out += rows[:quota[key]]
    need = {a: (n - len(out)) // 3 + 1 for a in ("BUY", "SELL", "HOLD")}
    while sum(need.values()) > 0:
        q = rule_question(rng); a = q[2]["action"]
        if need[a] > 0: need[a] -= 1; out.append(q)
    order = rng.permutation(len(out)); return [out[i] for i in order if out[i][0] not in skip]


# ---------------------------------------------------------------- marking
_CMP = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?)%?\s*(>=|<=|>|<)\s*(?:[A-Za-z][\w()-]*\s+){0,3}(-?\d+(?:\.\d+)?)")
_DEC = re.compile(r"\d+\.\d+")


def verdict(text, answer):
    """The model's verdict, or None when the JSON is broken or a key is missing."""
    try: obj = json.loads(text)
    except (ValueError, TypeError): return None
    if not isinstance(obj, dict) or not set(answer) <= set(obj): return None
    return obj[next(v for v in VERDICT if v in answer)]


def false_claims(text):
    ops = {">": lambda a, b: a > b, "<": lambda a, b: a < b, ">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b}
    return sum(not ops[o](float(a), float(b)) for a, o, b in _CMP.findall(text))


def reward(text, answer, prompt):
    """+1 right, 0 wrong, -0.5 the opposite side, -1 unreadable; false or made-up numbers cost extra. HOLD is never punished for being HOLD."""
    got, gold = verdict(text, answer), answer[next(v for v in VERDICT if v in answer)]
    if not isinstance(got, str): return -1.0
    score = 1.0 if got == gold else -0.5 if {got, gold} in ({"BUY", "SELL"}, {"bullish", "bearish"}) else 0.0
    known = set(_DEC.findall(prompt)) | set(_DEC.findall(json.dumps(answer)))
    return score - min(0.6, 0.2 * false_claims(text)) - min(0.2, 0.05 * sum(x not in known for x in _DEC.findall(text)))


def _self_check():
    from collections import Counter
    rows = build(1, 900); by = {}
    for kind, msg, ans in rows:
        text = json.dumps(ans); v = ans[next(k for k in VERDICT if k in ans)]
        by.setdefault("aturan" if kind.startswith("aturan") else kind, Counter())[v] += 1
        assert false_claims(text) == 0, (kind, text)
        assert reward(text, ans, msg[1]["content"]) == 1.0, (kind, text)
        assert list(ans)[0] in ("rationale", "key_points", "notes")
    assert false_claims("Close 10.5 > SMA20 11.2") == 1 and reward("{", rows[0][2], "") == -1.0
    d = desk_questions(3, 2, 6); half = [d[i:i + len(d) // 24] for i in range(0, len(d), len(d) // 24)]
    opp = {**OPP, "bullish": "bearish", "bearish": "bullish", "neutral": "neutral", "approve": "approve", "downgrade_to_hold": "downgrade_to_hold"}
    pair = [(a[0], next(a[2][v] for v in VERDICT if v in a[2]), next(b[2][v] for v in VERDICT if v in b[2])) for x, y in zip(half[::2], half[1::2]) for a, b in zip(x, y)]
    bad = [p for p in pair if opp[p[1]] != p[2]]; assert len(bad) <= len(pair) * 0.02, bad
    for k, c in by.items(): print(f"{k:14s}", dict(c))
    print(f"{len(rows)} soal sehat; {len(pair) - len(bad)}/{len(pair)} jawaban terbalik dengan benar di grafik terbalik")
    return rows


if __name__ == "__main__":
    _self_check()
