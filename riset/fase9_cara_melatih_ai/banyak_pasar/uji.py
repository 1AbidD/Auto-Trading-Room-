"""Adakah keunggulan arah di banyak pasar? Aturannya di ATURAN.md, harganya dari ambil.py.
python uji.py cek   (uji diri dengan data buatan)
python uji.py D1    |   python uji.py H4"""
import sys, json, time, numpy as np, pandas as pd
from pathlib import Path
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
SINI = Path(__file__).resolve().parent / "harga"
# h = candle antar pengaturan ulang, per_hari = candle per hari, tren = jarak lihat ke belakang, k = jarak untuk bahan mesin
SET = {"D1": dict(h=5, per_hari=1, tren=(21, 63, 252), k=(1, 2, 5, 10, 21, 63, 126, 252)),
       "H4": dict(h=6, per_hari=6, tren=(30, 120, 360), k=(1, 3, 6, 12, 30, 60, 120, 360))}
UJI, TENGAH, SELANG = pd.Timestamp("2015-01-01"), pd.Timestamp("2021-01-01"), (0.625, 99.375)


def biaya(i, harga, sebar):
    """Bagian dari harga: spread sekali jalan (sudah 1,5x), inap BUY per malam, inap SELL per malam."""
    m = i["swap_mode"]
    if m == 1: f = i["point"] / harga
    elif m == 3:  # uang per lot. Nilai tick HFM keliru di beberapa pasar; ukuran kontrak cocok dengan kalkulator MT5 (dicek 1 Januari 2027)
        assert i["currency_margin"] == i["currency_profit"], i; f = 1 / (harga * i["trade_contract_size"] * (.01 if i["sen"] else 1))
    elif m == 5: f = 1 / 100 / 360
    else: raise ValueError(f"cara inap {m} belum dikenal")
    return sebar * i["point"] / harga * 1.5 / 2, max(0.0, -i["swap_long"] * f), max(0.0, -i["swap_short"] * f)


def sambung(d, gejolak):
    """Loncatan di harga buka (lebih dari 4 gejolak harian) pada pasar berkontrak adalah pergantian kontrak: harga lama digeser supaya menyambung."""
    g = np.log(d.open / d.close.shift()); ganti = g.abs() > 4 * gejolak.reindex(d.index.normalize(), method="ffill").to_numpy()
    f = np.exp(g.where(ganti, 0))[::-1].cumprod()[::-1].shift(-1, fill_value=1.0); return d.mul(f, axis=0), int(ganti.sum())


def muat(tf):
    z = {f.stem: np.load(f) for f in sorted(SINI.glob("*.npz"))}; info = {s: json.loads(str(a["info"])) for s, a in z.items()}; out = {}
    for s, a in z.items():
        d = pd.DataFrame(a[tf])[:-1]; d.index = pd.to_datetime(d.time, unit="s"); d = d[d.index.dayofweek < 5]  # candle terakhir belum tutup
        lubang = np.flatnonzero(d.index.to_series().diff().dt.days > 60); d = d[lubang[-1] if len(lubang) else 0:]  # hanya sesudah lubang panjang terakhir
        info[s]["sen"] = s in ("Coffee", "Sugar")  # harganya dalam sen
        sebar = np.median(pd.DataFrame(a["H4"]).spread.tail(1500)) or info[s]["spread"]; b = biaya(info[s], float(d.close.iloc[-1]), float(sebar)); d = d[["open", "high", "low", "close"]].astype(float)
        if info[s]["jenis"] in ("komoditas", "obligasi"):
            h = pd.DataFrame(a["D1"]); v = np.log(h.close).diff().ewm(span=60, min_periods=20).std().shift(); v.index = pd.to_datetime(h.time, unit="s").dt.normalize()
            d, n = sambung(d, v); print(f"  {s}: {n} pergantian kontrak disambung")
        out[s] = (d, b, info[s]["jenis"])
    return out


def olah(d, p):
    """Sinyal dan bahan memakai candle t ke belakang. Hasilnya dihitung dari harga buka t+1."""
    c, o = d.close, d.open; r = np.log(c).diff(); v = r.ewm(span=60 * p["per_hari"], min_periods=60 * p["per_hari"]).std()
    X = pd.DataFrame(index=d.index)
    for k in p["k"]: X[f"r{k}"] = (np.log(c).diff(k) / v / np.sqrt(k)).clip(-6, 6)
    for k in (20, 50, 200): X[f"m{k}"] = ((c / c.rolling(k).mean() - 1) / v / np.sqrt(k)).clip(-6, 6)
    u = c.diff(); up, dn = u.clip(lower=0).ewm(alpha=1 / 14).mean(), (-u.clip(upper=0)).ewm(alpha=1 / 14).mean(); X["rsi"] = up / (up + dn) - 0.5
    lo, hi = d.low.rolling(252).min(), d.high.rolling(252).max(); X["pos"] = (c - lo) / (hi - lo); X["gejolak"] = np.log(v / v.rolling(250).mean()).clip(-2, 2)
    X["jam"] = d.index.hour
    hari = d.index.normalize().to_series(index=d.index)
    return pd.DataFrame({"v": v * np.sqrt(252 * p["per_hari"]), "beli": 1.0, "tren": sum(np.sign(c - c.shift(k)) for k in p["tren"]) / len(p["tren"]),
                         "hasil": o.shift(-2) / o.shift(-1) - 1, "malam": (hari.shift(-2) - hari.shift(-1)).dt.days,
                         "y": ((np.log(o.shift(-1 - p["h"])) - np.log(o.shift(-1))) / v / np.sqrt(p["h"])).clip(-5, 5)}), X


def mesin(olahan, p, tahun):
    """Dilatih ulang tiap awal tahun dari semua pasar, hanya dari hasil yang sudah selesai sebelum tahun itu."""
    X = pd.concat([x.assign(s=s) for s, (_, x) in olahan.items()]); y = pd.concat([a.y for a, _ in olahan.values()]); kol = [k for k in X if k != "s"]
    siap = X[kol].notna().all(axis=1).to_numpy(); hasil = pd.Series(np.nan, pd.MultiIndex.from_arrays([X.s, X.index])); t = X.index
    for th in tahun:
        a, b = pd.Timestamp(f"{th}-01-01"), pd.Timestamp(f"{th + 1}-01-01")
        i = np.flatnonzero(siap & y.notna().to_numpy() & (t < a - pd.Timedelta(days=15)))[::max(1, p["h"] // 2)]; j = np.flatnonzero(siap & (t >= a) & (t < b))
        if len(i) < 5000 or not len(j): continue
        A, B, z = X[kol].iloc[i], X[kol].iloc[j], 0
        for m in (make_pipeline(StandardScaler(), RidgeCV(np.logspace(1, 5, 9))),
                  HistGradientBoostingRegressor(max_iter=150, learning_rate=.03, max_leaf_nodes=15, min_samples_leaf=max(100, len(i) // 200), l2_regularization=10, random_state=0)):
            m.fit(A, y.iloc[i]); z = z + m.predict(B) / m.predict(A).std() / 2
        hasil.iloc[j] = np.clip(z, -1, 1)
    return hasil


def jalan(pasar, p, mulai=UJI):
    """Hasil harian tiap cara dan tiap pasar: kotor, spread, inap. Tiap pasar diukur ke gejolak 10% setahun."""
    olahan = {s: olah(d, p) for s, (d, _, _) in pasar.items()}; akhir = max(a.index[-1] for a, _ in olahan.values())
    ml = mesin(olahan, p, range(mulai.year, akhir.year + 1)); out, posisi = {}, {}
    for s, (a, _) in olahan.items():
        sebar, inap_b, inap_s = pasar[s][1]; a = a.assign(mesin=ml[s].to_numpy()); ok = (a.index >= mulai) & a.tren.notna() & a.v.gt(0)
        for cara in ("beli", "tren", "mesin"):
            w = (a[cara] * (0.10 / a.v).clip(upper=4)).rolling(p["h"]).mean().where(ok).fillna(0)  # h bagian yang bergantian diatur ulang
            q = pd.DataFrame({"kotor": w * a.hasil, "spread": -w.diff().abs().fillna(w.abs()) * sebar, "inap": -(w.clip(lower=0) * inap_b + (-w).clip(lower=0) * inap_s) * a.malam})[ok].dropna()
            out[cara, s] = q.groupby(q.index.normalize()).sum(); posisi[cara, s] = w
    return out, posisi


def gabung(out, cara, kolom=("kotor", "spread", "inap"), hanya=None):
    m = pd.DataFrame({s: q[list(kolom)].sum(axis=1) for (c, s), q in out.items() if c == cara and (hanya is None or s in hanya)}).sort_index()
    ada = m.ffill(limit=5).notna().sum(axis=1); return (m.fillna(0).sum(axis=1) / ada)[ada > 0]


def rentang(x, n=10000):
    """Rata-rata setahun (%) dan rentangnya, dengan mengacak ulang blok 3 bulan."""
    b = x.groupby(pd.PeriodIndex(x.index, freq="Q")).agg(["sum", "size"]).to_numpy(); g = np.random.default_rng(0).integers(0, len(b), (n, len(b)))
    q = b[g].sum(1); return 252 * 100 * np.r_[x.mean(), np.percentile(q[:, 0] / q[:, 1], SELANG)]


def cek():
    """Data buatan: pasar acak tidak boleh lulus, pasar bertren harus ketahuan, dan masa depan tidak boleh mengubah posisi lama."""
    g = np.random.default_rng(1); p = SET["D1"]; t = pd.bdate_range("2008-01-01", "2026-12-31")
    def buat(kuat):
        e = g.normal(0, .01, len(t)); arah = np.repeat(g.choice([-1, 1], len(t) // 120 + 1), 120)[:len(t)] * kuat; c = 100 * np.exp(np.cumsum(e + arah)); o = np.r_[100, c[:-1]]
        return pd.DataFrame({"open": o, "high": np.maximum(o, c) * 1.002, "low": np.minimum(o, c) * .998, "close": c}, t)
    b = (0.0001, 0.0, 0.0); acak = {f"a{i}": (buat(0), b, "x") for i in range(12)}; tren = {f"t{i}": (buat(.0012), b, "x") for i in range(12)}
    oa, _ = jalan(acak, p); ot, pos = jalan(tren, p)
    for cara in ("tren", "mesin"):
        a, u = rentang(gabung(oa, cara)), rentang(gabung(ot, cara)); print(cara, "acak", a.round(2), "bertren", u.round(2)); assert a[1] < 0 and u[1] > 0
    potong = pd.Timestamp("2022-06-30"); _, pp = jalan({s: (d[:potong], b, "x") for s, (d, _, _) in tren.items()}, p)
    for k, w in pp.items(): assert np.allclose(w, pos[k][:potong]), ("posisi berubah karena masa depan", k)
    i = dict(swap_mode=3, point=.01, currency_margin="USD", currency_profit="USD", trade_contract_size=37500, swap_long=-1.54, swap_short=0, sen=True)
    assert abs(biaya(i, 350.0, 20)[1] - 1.54 / (350 * 375)) < 1e-9  # 1 lot kopi = 350 x 375 dolar
    d = pd.DataFrame({"open": [10, 10, 7, 7.07], "close": [10, 10, 7.07, 7.07]}, pd.bdate_range("2024-01-01", periods=4)); e, n = sambung(d, pd.Series(.01, d.index))
    assert n == 1 and np.allclose(e.close, [7, 7, 7.07, 7.07]); print("uji diri lolos")


if __name__ == "__main__":
    if sys.argv[1] == "cek": cek(); sys.exit()
    tf = sys.argv[1]; p = SET[tf]; t0 = time.time(); pasar = muat(tf); print(f"{tf}: {len(pasar)} pasar, {sum(len(d) for d, _, _ in pasar.values()):,} candle")
    print("biaya per pasar, % harga: bolak-balik | inap BUY setahun | inap SELL setahun | mulai | gerak terbesar dalam gejolak harian")
    for s, (d, (a, b, c), j) in pasar.items():
        r = np.log(d.close).diff(); print(f"  {s:10s} {200 * a:.3f} {36500 * b:5.1f} {36500 * c:5.1f} {d.index[0]:%Y-%m} {(r.abs() / r.ewm(span=60).std().shift()).iloc[100:].max():.0f}")
    out, pos = jalan(pasar, p); seri = {}
    for cara in ("beli", "tren", "mesin"):
        x = gabung(out, cara); f = .10 / (x.std() * np.sqrt(252)); seri[cara] = x * f; a = rentang(seri[cara]); k = {n: 25200 * f * gabung(out, cara, (n,)).mean() for n in ("kotor", "spread", "inap")}
        p1, p2 = seri[cara][:TENGAH].mean() * 25200, seri[cara][TENGAH:].mean() * 25200; n = (1 + seri[cara]).cumprod()
        print(f"{cara:6s} bersih {a[0]:+.1f}%/th [{a[1]:+.1f}, {a[2]:+.1f}] | kotor {k['kotor']:+.1f} spread {k['spread']:+.1f} inap {k['inap']:+.1f} | 2015-20 {p1:+.1f} | 2021-26 {p2:+.1f} | turun terdalam {100 * (n / n.cummax() - 1).min():.0f}% | pengali {f:.1f}")
    for a, b in (("tren", "beli"), ("mesin", "beli"), ("mesin", "tren")): d = rentang((seri[a] - seri[b]).dropna()); print(f"  {a} dikurangi {b}: {d[0]:+.1f} [{d[1]:+.1f}, {d[2]:+.1f}]")
    print("bersih per jenis pasar (%/th, gejolak 10%):")
    for j in dict.fromkeys(v[2] for v in pasar.values()):
        h = [s for s, v in pasar.items() if v[2] == j]; print(f"  {j:10s} n={len(h):2d} " + " ".join(f"{c} {(lambda x: x.mean() / x.std() * np.sqrt(252) * 10)(gabung(out, c, hanya=h)):+.1f}" for c in ("beli", "tren", "mesin")))
    h = [x for x, v in pasar.items() if v[2] not in ("komoditas", "obligasi")]; print(f"  tanpa komoditas dan obligasi n={len(h)} " + " | ".join(f"{c} " + "{:+.1f} [{:+.1f}, {:+.1f}]".format(*rentang((lambda x: x * .10 / (x.std() * np.sqrt(252)))(gabung(out, c, hanya=h)))) for c in ("beli", "tren", "mesin")))
    print(round(time.time() - t0), "dtk")
