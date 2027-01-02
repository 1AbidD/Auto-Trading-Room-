"""Mirror test: flip the chart upside down; a voter that reads the market must flip its vote."""
import sys, time, pickle, os, re, tempfile; sys.path.insert(0, "."); sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd
from collections import Counter, defaultdict
from desk import agents, config, market, store, practice
from desk.llm import LLMError, OllamaClient
S = os.path.dirname(os.path.abspath(__file__))
P = S + "/frames.pkl"
if not os.path.exists(P):
    pickle.dump({tf: market.fetch_mt5_bars("XAUUSD", tf, 22000) for tf in ("M5", *market.HIGHER_TF_MAP["M5"])}, open(P, "wb"))
frames = pickle.load(open(P, "rb"))
def verdict_first():  # how hfm-trader:3b was trained and examined; the desk itself now asks for the reasons first
    for name, key in (("TRADE", "action"), ("REPORT", "stance"), ("RISK", "verdict")):
        x = getattr(agents, name); ks = [key] + [k for k in x["required"] if k != key]
        setattr(agents, name, {"type": "object", "required": ks, "properties": {k: x["properties"][k] for k in ks}})
class QuickVote(OllamaClient):
    """Reads only the first field: the model writes BUY or SELL before its reasons, so the rest can be cut."""

    def __init__(self, llm_cfg: dict, st, **kw):
        super().__init__({**llm_cfg, "max_output_tokens": 16}, st, **kw)

    def _parse_openai(self, data: dict, schema: dict | None = None) -> dict:
        text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        m = re.match(r'\s*\{\s*"(action|stance)"\s*:\s*"(\w+)"', text)
        if not m:
            raise LLMError("answer does not start with its verdict")
        return {m[1]: m[2], "rationale": "-", "key_risks": [], "key_points": [], "risks": []}
def mirror(fr, c):
    out = {}
    for tf, d in fr.items():
        m = d.copy(); m["open"], m["close"], m["high"], m["low"] = 2*c-d["open"], 2*c-d["close"], 2*c-d["low"], 2*c-d["high"]; out[tf] = m
    return out
def moments(rows, n):  # evenly spread, half BUY half SELL signals
    out = []
    for s in ("BUY", "SELL"):
        x = [r for r in rows if r["proposed"] == s]; out += x[::max(1, len(x)//(n//2))][:n//2]
    return out
def index(r): return frames["M5"].index.get_loc(pd.Timestamp((r["meeting_id"] + 10_000_000) * 300, unit="s"))
def vote(llm, snap, pid, lens=None, angle=None):
    leg = agents.FOREX_LEGENDS[pid]; rep = {"technical": {"stance": agents.run_desk_quant("XAUUSD", "2026-10-01", snap)["reports"]["technical"]["stance"]}}
    a = (angle or agents._legend_angle)(pid, snap, rep)
    own = agents._fence({"news": None, **{k: snap[k] for k in leg["facts"] if k in snap}})
    sysm = agents.system_prompt(f"legendary FX trader {leg['name']} ({leg['style']})", "2026-10-01", "M5")
    p = (f"{(lens or {}).get(pid, leg['lens'])}\nLive Lens Facts: {a}\nVote BUY (open long), SELL (open short), or HOLD (wait) on XAUUSD. "
         f"Judge only through your own lens; vote HOLD when your facts show no edge.\n{own}")
    return llm(sysm, p, agents.TRADE, "quick")["action"], a
if __name__ == "__main__":
    verdict_first(); cfg = config.load_config(); st = store.Store(tempfile.mkdtemp()); llm = QuickVote(cfg["llm"], st)
    rows = store.Store("runtime/practice").meeting_scores(); t0 = time.time()
    res = defaultdict(list)
    for r in moments(rows[:282], 16):
        i = index(r); c = float(frames["M5"]["close"].iloc[i]); a, b = practice._snapshot(frames, i), practice._snapshot(mirror(frames, c), i)
        for pid in agents.FOREX_LEGENDS: res[pid].append((r["proposed"], vote(llm, a, pid)[0], vote(llm, b, pid)[0]))
    opp = {"BUY": "SELL", "SELL": "BUY", "HOLD": "HOLD"}
    for pid, x in res.items():
        print(f"{pid:14s} suara membalik {sum(opp[a]==b for _,a,b in x)}/{len(x)}  asli {dict(Counter(a for _,a,_ in x))}  cermin {dict(Counter(b for *_,b in x))}")
    print("contoh", {p: vote(llm, a, p)[1] for p in ("lipschutz","kovner","krieger","marcus")}); print(round(time.time()-t0), "dtk")
