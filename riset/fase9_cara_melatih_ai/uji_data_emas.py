"""Bisakah mesin belajar arah emas? python uji_data_emas.py H1 1h 12   (timeframe, ukuran candle, lama tahan dalam candle)
Maju per 6 bulan, biaya 0,011% bolak-balik + inap beli 0,0168%/malam, satuan ATR. Perlu scikit-learn."""
import sys, time, numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline; from sklearn.preprocessing import StandardScaler
from pathlib import Path
R = Path(__file__).resolve().parents[1] / "fase1_data/external/XAUUSD_M5_histdata_2020_202605_utc.csv.gz"
tf, rule, h, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), 0
d = pd.read_csv(R); d.index = pd.to_datetime(d.time_utc, unit="s") + pd.Timedelta(hours=2)  # day starts near the New York close
d = d.resample(rule).agg({"open":"first","high":"max","low":"min","close":"last"}).dropna()
c, hi, lo = d.close, d.high, d.low; pc = c.shift()
atr = pd.concat([hi-lo,(hi-pc).abs(),(lo-pc).abs()],axis=1).max(axis=1).ewm(alpha=1/14,adjust=False).mean()
X = pd.DataFrame(index=d.index)
for k in (1,2,3,5,10,20,50,100): X[f"r{k}"] = (c-c.shift(k))/atr/np.sqrt(k)
for k in (20,50,200): X[f"d{k}"] = (c-c.rolling(k).mean())/atr
u = c.diff(); up, dn = u.clip(lower=0).ewm(alpha=1/14).mean(), (-u.clip(upper=0)).ewm(alpha=1/14).mean(); X["rsi"] = 100-100/(1+up/dn)
m = c.ewm(span=12).mean()-c.ewm(span=26).mean(); X["macd"] = (m-m.ewm(span=9).mean())/atr
X["bb"] = (c-c.rolling(20).mean())/c.rolling(20).std(); X["vol"] = atr/atr.rolling(100).median(); X["atrp"] = atr/c
X["pos"] = (c-lo.rolling(252).min())/(hi.rolling(252).max()-lo.rolling(252).min()); X["body"]=(c-d.open)/atr; X["wick"]=(hi+lo-2*c)/atr
X["hs"],X["hc"],X["dow"] = np.sin(2*np.pi*d.index.hour/24),np.cos(2*np.pi*d.index.hour/24),d.index.dayofweek
entry = d.open.shift(-1); ex = c.shift(-h); y = (ex-entry)/atr
nights = pd.Series(d.index.normalize(), d.index); nights = (nights.shift(-h)-nights).dt.days
ok = X.notna().all(axis=1)&y.notna()&(atr>0); X,y,entry,atr,nights = X[ok],y[ok],entry[ok],atr[ok],nights[ok]
cost, swap = 0.00011*entry/atr, 0.000168*entry*nights/atr
rng = np.random.default_rng(seed); out=[]; t0=time.time()
for a in pd.date_range("2022-01-01","2026-01-01",freq="6MS"):
    b = a+pd.DateOffset(months=6); tr = (X.index<a-pd.Timedelta(days=7)) if tf!="D1" else (X.index<a-pd.Timedelta(days=15)); te = (X.index>=a)&(X.index<b)
    i = np.flatnonzero(tr); i = i[:: max(1,len(i)//60000)]; Xt,yt = X.iloc[i],y.iloc[i].clip(-8,8)
    g = HistGradientBoostingRegressor(max_iter=150,learning_rate=.03,max_leaf_nodes=15,min_samples_leaf=max(40,len(i)//200),l2_regularization=10,random_state=0).fit(Xt,yt)
    l = make_pipeline(StandardScaler(),RidgeCV(np.logspace(1,5,9))).fit(Xt,yt)
    out.append(pd.DataFrame({"gbm":g.predict(X[te]),"lin":l.predict(X[te]),"mu":yt.mean(),"y":y[te],"c":cost[te],"s":swap[te],"mom":np.sign(X[te].r50)},index=X.index[te]))
o = pd.concat(out); wk = lambda ix: ix.year*100+ix.isocalendar().week.to_numpy()
def ci(v,w):
    g = pd.Series(v).groupby(w).agg(["sum","size"]).to_numpy(); k = rng.integers(0,len(g),(2000,len(g))); q = g[k].sum(1); q=q[:,0]/q[:,1]; return np.percentile(q,[2.5,97.5])
n = o.iloc[::h]; w = wk(n.index)
print(f"{tf} tahan {h} bar | latih s.d. {len(X):,} baris | {len(n):,} trade terpisah 2022-2026 | biaya {n.c.mean():.3f} ATR")
for m in ("gbm","lin","mom","beli"):
    p = np.ones(len(n)) if m=="beli" else np.sign(n[m]); gr = p*n.y; net = gr-n.c-np.where(p>0,n.s,0); ic = np.nan if m=="beli" else np.corrcoef(o[m],o.y)[0,1]
    a = ci(gr.to_numpy(),w); b = ci(net.to_numpy(),w); print(f"  {m:5s} IC {ic:+.3f}  tepat arah {np.mean(gr>0):.1%}  kotor {gr.mean():+.3f} [{a[0]:+.3f},{a[1]:+.3f}]  bersih {net.mean():+.3f} [{b[0]:+.3f},{b[1]:+.3f}] ATR")
for m in ("gbm","lin"):
    s = (n[m]-n.mu).abs(); q = s>=s.quantile(.8); z = n[q]; p = np.sign(z[m]); net = p*z.y-z.c-np.where(p>0,z.s,0); b = ci(net.to_numpy(),w[q.to_numpy()]); print(f"  {m} 20% paling yakin: bersih {net.mean():+.3f} [{b[0]:+.3f},{b[1]:+.3f}]  n={len(z)}")
print("  ",round(time.time()-t0),"dtk")
