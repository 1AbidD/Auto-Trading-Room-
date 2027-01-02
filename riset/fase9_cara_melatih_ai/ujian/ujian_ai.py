"""Head-to-head, same questions, one model at a time, through the bot's own client. Rule fixed before the new model answered anything.
The new model replaces hfm-trader:3b only if ALL hold:
 1. rules exam (72 questions, code knows the truth): at least 10 points better and p < 0.05 (paired)
 2. upside-down chart exam with the bot's real council prompts: flips at least as often
 3. real meetings on past candles: none fails, no call over the bot's 90 s limit, each meeting under 300 s (one M5 candle)
usage, from agent_desk: .venv/Scripts/python "../../riset/fase9_cara_melatih_ai/ujian/ujian_ai.py" <model> <none|low|think> <aturan|aturan_r|cermin|cermin_r|rapat|rapat_r> [n]
_r = reasons written before the answer. frames.pkl is the frozen price data, so later models get the same charts."""
import sys, json, time, os, tempfile; sys.path.insert(0, "."); sys.stdout.reconfigure(encoding="utf-8")
import numpy as np, requests
from collections import Counter
from desk import agents, config, llm as L, practice, store
from cermin import QuickVote, verdict_first
S = os.path.dirname(os.path.abspath(__file__))
model, mode, part = sys.argv[1:4]; n = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9
cfg = {**config.load_config()["llm"], "ollama_model": model, "retries": 0}; lat = []
extra = {} if model.startswith("hfm-trader") else {"reasoning_effort": {"none": "none", "low": "low", "think": "medium"}[mode]}
def post(url, headers=None, json=None, timeout=None):
    t = time.time(); r = requests.post(url, headers=headers, json={**json, **extra}, timeout=timeout); u = r.json().get("usage", {}) if r.ok else {}
    lat.append((time.time() - t, u.get("completion_tokens"), u.get("prompt_tokens"))); return r
alasan = part.endswith("_r"); part_ = part.removesuffix("_r")
if not alasan: verdict_first()
st = store.Store(tempfile.mkdtemp()); fast = mode == "none" and not alasan
client = QuickVote(cfg, st, post=post) if fast and part_ != "rapat" else L.OllamaClient({**cfg, "max_output_tokens": 220 if part == "aturan_r" else 300 if part == "cermin_r" else 2048}, st, post=post)
A = {"type": "string", "enum": ["BUY", "SELL", "HOLD"]}; R = {"type": "string", "description": "compare the numbers step by step"}
def questions(seed=11, per=8):
    g = np.random.default_rng(seed); out = []
    for kind in (1, 2, 3):
        need = {k: per for k in ("BUY", "SELL", "HOLD")}
        while any(need.values()):
            c = round(float(g.uniform(3400, 4400)), 2)
            if kind == 1:
                a, b = (round(c + float(x), 2) for x in g.uniform(-25, 25, 2)); t = "BUY" if c > a > b else "SELL" if c < a < b else "HOLD"
                q = f"Price {c}, SMA20 {a}, SMA50 {b}. Rule: BUY only if Price > SMA20 and SMA20 > SMA50. SELL only if Price < SMA20 and SMA20 < SMA50. Otherwise HOLD."
            elif kind == 2:
                r = round(float(g.uniform(15, 85)), 1); w = float(g.uniform(6, 20)); hi, lo = round(c + w * g.uniform(-.4, 1.6), 2), round(c - w * g.uniform(-.4, 1.6), 2)
                up, dn = r >= 68 or c > hi, r <= 32 or c < lo
                if hi <= lo or (up and dn): continue
                t = "SELL" if up else "BUY" if dn else "HOLD"
                q = f"RSI {r}, Price {c}, upper band {hi}, lower band {lo}. Rule: SELL if RSI >= 68 or Price > upper band. BUY if RSI <= 32 or Price < lower band. Otherwise HOLD."
            else:
                sl, k, s = float(g.uniform(4, 15)), float(g.uniform(.8, 3.5)), int(g.choice([-1, 1]))
                if 1.8 < k < 2.2: continue
                e, x, y = c, round(c - s * sl, 2), round(c + s * sl * k, 2); t = ("BUY" if s > 0 else "SELL") if k >= 2 else "HOLD"
                q = f"Entry {e}, stop {x}, target {y}. Rule: trade only if the distance from entry to target is at least 2 times the distance from entry to stop. If so, BUY when target is above entry, SELL when target is below entry. Otherwise HOLD."
            if need[t]: need[t] -= 1; out.append((kind, q, t))
    g.shuffle(out); return [(int(a), str(b), str(c)) for a, b, c in out]
t0 = time.time(); res = []
if part.startswith("aturan"):
    ks = ["rationale", "action"] if part == "aturan_r" else ["action", "rationale"]; sch = {"type": "object", "required": ks, "properties": {k: A if k == "action" else R for k in ks}}
    for kind, q, t in questions()[:n]:
        try: x = client("You are the trader on a research desk. Follow the rule exactly.", q, sch).get("action")
        except Exception as e: x = type(e).__name__
        res.append((kind, t, x))
    print(f"{model} {mode} {part}: benar {sum(t==x for _,t,x in res)}/{len(res)}", "per jenis", {k: f"{sum(t==x for a,t,x in res if a==k)}/{sum(a==k for a,*_ in res)}" for k in (1,2,3)}, "per jawaban", {k: f"{sum(t==x for _,t,x in res if t==k)}/{sum(t==k for _,t,_ in res)}" for k in ("BUY","SELL","HOLD")}, "dijawab", dict(Counter(x for *_,x in res)))
elif part_ == "cermin":
    from cermin import moments, index, mirror, vote, frames
    rows = store.Store("runtime/practice").meeting_scores()[282:]; opp = {"BUY": "SELL", "SELL": "BUY", "HOLD": "HOLD"}; W = {"bullish": "BUY", "bearish": "SELL", "neutral": "HOLD"}; per = {}
    for r in moments(rows, min(n, 8)):
        i = index(r); c = float(frames["M5"]["close"].iloc[i]); two = [practice._snapshot(f, i) for f in (frames, mirror(frames, c))]
        for pid in agents.FOREX_LEGENDS:
            try: a, b = (vote(client, s, pid)[0] for s in two)
            except Exception as e: a, b = type(e).__name__, None
            per.setdefault(pid, []).append((a, b)); res.append((pid, a, b))
    print(f"{model} {mode} {part}: membalik {sum(opp.get(a)==b for _,a,b in res)}/{len(res)}", {p: f"{sum(opp.get(a)==b for a,b in x)}/{len(x)}" for p, x in per.items()}, "suara", dict(Counter(v for _,a,b in res for v in (a,b))))
else:
    from cermin import moments, index, frames
    for r in moments(store.Store("runtime/practice").meeting_scores()[282:], min(n, 4)):
        k = len(lat); t = time.time(); snap = practice._snapshot(frames, index(r))
        try: x = agents.run_desk(client, "XAUUSD", "2026-12-01", snap, ["Gold steady ahead of US data"], 1, debate_mode="council", lessons=[f"FAKTA RAPAT INI: sinyal quant sekarang {r['proposed']}."]); ok = f"{x['action']} (trader {x['trader_action']}, risiko {x['risk_verdict']}) suara {x['persona_debate']['votes']}"
        except Exception as e: ok = f"GAGAL {type(e).__name__}: {str(e)[:120]}"
        res.append((r["proposed"], ok)); print(f"  sinyal {r['proposed']} -> {ok} | {time.time()-t:.0f} dtk, panggilan {len(lat)-k}, terlama {max(x[0] for x in lat[k:]):.0f} dtk, prompt terpanjang {max(x[2] or 0 for x in lat[k:])} token", flush=True)
d = np.array([x[0] for x in lat]); print(f"   {len(d)} panggilan, median {np.median(d):.1f} dtk, terlama {d.max():.1f} dtk, kata keluar median {np.median([x[1] or 0 for x in lat]):.0f}; total {time.time()-t0:.0f} dtk")
json.dump({"res": res, "lat": lat}, open(f"{S}/hasil/{model.replace(':','_')}_{mode}_{part}.json", "w"))
