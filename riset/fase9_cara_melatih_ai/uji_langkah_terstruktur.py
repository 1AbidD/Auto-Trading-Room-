import sys; sys.stdout.reconfigure(encoding="utf-8")
import json, time, requests, numpy as np
rng = np.random.default_rng(5); items = []
while len(items) < 36:
    want = ("BUY","SELL","HOLD")[len(items)%3]; c = round(float(rng.uniform(3600,4400)),2); a,b = (round(c+float(x),2) for x in rng.uniform(-25,25,2))
    t = "BUY" if c>a>b else "SELL" if c<a<b else "HOLD"
    if t==want: items.append((c,a,b,t))
E1 = {"type":"string","enum":["ABOVE","BELOW"]}; AC = {"type":"string","enum":["BUY","SELL","HOLD"]}
props = {"price_vs_sma20":E1,"sma20_vs_sma50":E1,"action":AC}; t0=time.time(); res=[]
for c,a,b,t in items:
    m = f"Price {c}, SMA20 {a}, SMA50 {b}. Fill price_vs_sma20 and sma20_vs_sma50 with ABOVE or BELOW. Then action: both ABOVE = BUY, both BELOW = SELL, mixed = HOLD."
    r = json.loads(requests.post("http://127.0.0.1:11434/api/chat",json={"model":"hfm-trader:3b","stream":False,"options":{"temperature":0,"num_predict":60},"format":{"type":"object","properties":props,"required":list(props)},
        "messages":[{"role":"system","content":"You read market numbers carefully and answer in JSON."},{"role":"user","content":m}]},timeout=60).json()["message"]["content"])
    s1, s2 = ("ABOVE" if c>a else "BELOW"), ("ABOVE" if a>b else "BELOW"); own = "BUY" if (r["price_vs_sma20"],r["sma20_vs_sma50"])==("ABOVE","ABOVE") else "SELL" if (r["price_vs_sma20"],r["sma20_vs_sma50"])==("BELOW","BELOW") else "HOLD"
    res.append((t,r["action"],r["price_vs_sma20"]==s1,r["sma20_vs_sma50"]==s2,own))
print("langkah terstruktur: benar", sum(t==x for t,x,*_ in res),"/36", {k:sum(t==x for t,x,*_ in res if t==k) for k in ("BUY","SELL","HOLD")})
print("perbandingan 1 benar",sum(r[2] for r in res),"perbandingan 2 benar",sum(r[3] for r in res),"| kalau program yang menyimpulkan dari langkahnya:",sum(t==o for t,_,_,_,o in res),"/36",round(time.time()-t0),"dtk")
