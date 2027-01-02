"""Pemeriksaan tambahan sesudah hasil utama: biaya nol, kripto, dan lot terkecil. Jalankan di folder ini: python tambahan.py D1"""
import sys; sys.path.insert(0,"."); import numpy as np, pandas as pd, json, uji
tf=sys.argv[1]; p=uji.SET[tf]
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): pasar=uji.muat(tf)
out,pos=uji.jalan(pasar,p); sk=lambda x: x*.10/(x.std()*np.sqrt(252))
print("==",tf)
for c in ("beli","tren","mesin"): print(" tanpa biaya sama sekali", c, uji.rentang(sk(uji.gabung(out,c,("kotor",)))).round(1))
k=[s for s,v in pasar.items() if v[2]=="kripto"]; a={c:sk(uji.gabung(out,c,hanya=k)) for c in ("beli","tren","mesin")}
for c in a: print(" kripto",c,uji.rentang(a[c]).round(1),"2015-20",round(a[c][:uji.TENGAH].mean()*25200,1),"2021-26",round(a[c][uji.TENGAH:].mean()*25200,1))
print(" kripto tren-beli",uji.rentang((a["tren"]-a["beli"]).dropna()).round(1))
if tf=="D1":
    idr={"USD":18489,"EUR":19483,"GBP":23418,"AUD":11969,"JPY":113.48,"CHF":21138,"HKD":2357}; r=[]
    for s in pasar:
        i=json.loads(str(np.load(f"harga/{s}.npz")["info"])); d=pasar[s][0].close; h=float(d.iloc[-1]); v=np.log(d).diff().tail(60).std()
        n=(18489*i["trade_contract_size"]*(1 if s.startswith("USD") and pasar[s][2]=="valas" else h)) if pasar[s][2] in ("valas","emas_perak","kripto") else idr[i["currency_profit"]]*h*i["trade_contract_size"]*(.01 if s in("Coffee","Sugar") else 1)
        r.append((s,n*i["volume_min"]*v/15e6*100))
    r.sort(key=lambda x:x[1]); print(" gerak harian biasa lot terkecil, % saldo 15 juta:", ", ".join(f"{s} {x:.2f}" for s,x in r)); print(" muat <=0,5%:",sum(x<=.5 for _,x in r),"dari",len(r))
