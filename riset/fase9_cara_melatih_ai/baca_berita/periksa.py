"""Pemeriksaan sesudah putusan, hanya untuk mencari kebocoran dan rapuhnya hasil. Tidak mengubah putusan."""
import sys, re; sys.argv = ["uji_berita.py", "cek"]; exec(open("uji_berita.py", encoding="utf-8").read().replace("Path(__file__)", "Path('uji_berita.py')"))
j = pd.DataFrame([json.loads(b) for b in (DATA / "jawaban.jsonl").open(encoding="utf-8")], columns=["pasar", "T", "skor", "alasan"]); BLN = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
def jalur(p):  # hasil per 4 jam sesudah keputusan, dalam gejolak harian
    d = pd.DataFrame(np.load(S.parent / "banyak_pasar/harga" / f"{p}.npz")["H4"]); d.index = pd.to_datetime(d.time, unit="s"); d = d[d.index.dayofweek < 5]; o = np.log(d.open); h = o[o.index.hour == 12]; v = h.diff().rolling(60).std().shift()
    t = pd.DataFrame({f"{4 * k}-{4 * k + 4}j": o.shift(-k - 1) - o.shift(-k) for k in range(12)}); t = t.loc[h.index].div(v, axis=0); t.index = t.index.normalize().date.astype(str); return t
h = pd.concat({p: harga(p).assign(T=lambda x: x.index.date.astype(str)).set_index("T").join(jalur(p)) for p in j.pasar.unique()}, names=["pasar", "T"]).reset_index(); d = j.merge(h, on=["pasar", "T"]); d["pos"] = d.skor / 2; d["minggu"] = pd.to_datetime(d["T"]).dt.to_period("W").astype(str)
J = [c for c in d if c.endswith("j") and "-" in c]; print("1. hasil rata-rata per 4 jam sesudah keputusan:", {c: round(float((d.pos * d[c]).mean()), 3) for c in J})
for n, k in (("masuk 4 jam lebih lambat", J[1:7]), ("masuk 24 jam lebih lambat", J[6:12])): x = (d.pos * d[k].sum(axis=1)); print("2.", n, round(float(x.mean()), 3), "hubungan", round(float(d.pos.corr(d[k].sum(axis=1))), 3))
x = d.pos * d.maju; w = x.groupby(d.minggu).sum().sort_values(); print("3. tanpa biaya, rata-rata", round(x.mean(), 3), "| tanpa 3 minggu terbaik", round((w.sum() - w[-3:].sum()) / len(d), 3), "| Mar-Jul", round(x[d["T"] < "2026-08"].mean(), 3), "| Agu-Des", round(x[d["T"] >= "2026-08"].mean(), 3))
for p, g in d.groupby("pasar"): print("4.", p, {n: [round(float(v), 3) for v in nilai(g, 4000)[0].loc[n]] for n in ("AI bersih", "selalu BUY", "ikut 24 jam")}, "hubungan", round(g.pos.corr(g.maju), 3))
b = n = lambat = awal = 0; contoh = []
for p in j.pasar.unique():
    for m in json.loads((DATA / f"{p}.json").read_text("utf-8")).values():
        for t, judul in m:
            r = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})\b(?!\d)", judul.lower()); n += 1
            if not r or not 1 <= int(r[2]) <= 28: continue
            s = (pd.Timestamp(2026, BLN[r[1]], int(r[2])) - pd.Timestamp(t)).days
            if abs(s) <= 3: b += 1; lambat += s > 0; awal += s < 0; contoh += [(s, t, judul[:95])] if s > 0 else []
print(f"5. judul yang menyebut tanggal dekat: {b} dari {n}; menyebut tanggal SESUDAH label: {lambat}; sebelum: {awal}"); random.Random(1).shuffle(contoh); print(*contoh[:7], sep="\n   ")
