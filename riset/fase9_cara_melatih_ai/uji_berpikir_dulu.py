"""Same model, same rule, same numbers: does thinking before answering help? The truth is computed by code."""
import json, time, requests, numpy as np, sys; sys.stdout.reconfigure(encoding="utf-8")
rng = np.random.default_rng(5); items = []
while len(items) < 36:
    want = ("BUY","SELL","HOLD")[len(items)%3]; c = round(float(rng.uniform(3600,4400)),2); a,b = (round(c+float(x),2) for x in rng.uniform(-25,25,2))
    t = "BUY" if c>a>b else "SELL" if c<a<b else "HOLD"
    if t==want: items.append((c,a,b,t))
def ask(c,a,b,order):
    p = {"action":{"type":"string","enum":["BUY","SELL","HOLD"]},"reasoning":{"type":"string"}}
    msg = (f"Price {c}, SMA20 {a}, SMA50 {b}. Rule: BUY only if Price > SMA20 and SMA20 > SMA50. SELL only if Price < SMA20 and SMA20 < SMA50. Otherwise HOLD. "
           + ("In reasoning, first compare Price with SMA20, then SMA20 with SMA50, then apply the rule." if order[0]=="reasoning" else "Give the action and a short reasoning."))
    r = requests.post("http://127.0.0.1:11434/api/chat",json={"model":"hfm-trader:3b","stream":False,"options":{"temperature":0,"num_predict":160},
        "format":{"type":"object","properties":{k:p[k] for k in order},"required":list(order)},"messages":[{"role":"system","content":"You read market numbers carefully and answer in JSON."},{"role":"user","content":msg}]},timeout=60).json()["message"]["content"]
    try: return json.loads(r)["action"], r
    except Exception: return None, r
for name, order in (("jawab dulu",("action","reasoning")),("berpikir dulu",("reasoning","action"))):
    t0=time.time(); res=[(t,*ask(c,a,b,order)) for c,a,b,t in items]
    print(name, f"benar {sum(t==x for t,x,_ in res)}/36", {k:f"{sum(t==x for t,x,_ in res if t==k)}/12" for k in ("BUY","SELL","HOLD")}, "jawaban", {k:sum(x==k for _,x,_ in res) for k in ("BUY","SELL","HOLD",None)}, round(time.time()-t0),"dtk")
    for t,x,r in res[1:3]: print("   contoh, benar",t,":",r[:330])
