"""AI membaca berita harian. Aturannya di ATURAN.md.
python uji_berita.py cek | ambil | tanya [HH:MM berhenti] | hitung"""
import sys, json, time, random, urllib.error, numpy as np, pandas as pd, requests
from pathlib import Path
S = Path(__file__).resolve().parent; AKAR = S.parents[2]; DATA = S / "data"
sys.path[:0] = [str(AKAR / "hfm_trading_bot/agent_desk"), str(S.parent / "banyak_pasar")]; sys.stdout.reconfigure(encoding="utf-8")
from desk import news
from uji import biaya
PASAR = {"XAUUSD": ("gold", "gold+price+-22K+-24K+-jewellery+-%22gold+rate%22"), "USOIL.S": ("crude oil", "crude+oil+price"),
         "USA500": ("the S&P 500 stock index", "stock+market+S%26P+500"), "#BTCUSD": ("Bitcoin", "bitcoin+price"),
         "EURUSD": ("the euro against the US dollar (EURUSD)", "EUR%2FUSD"), "USDJPY": ("the US dollar against the Japanese yen (USDJPY)", "USD%2FJPY")}
AWAL, AKHIR = pd.Timestamp("2026-03-02"), pd.Timestamp("2026-12-30")
URL = "https://news.google.com/rss/search?q={}+after:{}+before:{}&hl=en-US&gl=US&ceid=US:en"
SKEMA = {"type": "object", "required": ["reason", "score"], "properties": {"reason": {"type": "string", "maxLength": 160}, "score": {"type": "integer", "enum": [-2, -1, 0, 1, 2]}}}


def tanggal(detik):
    """Tanggal Pasifik. Berita lama ditulis jam 07:00 UTC (musim panas) atau 08:00 UTC (musim dingin), yaitu tengah malam Pasifik."""
    return str(pd.Timestamp(detik - 7 * 3600, unit="s").date())


def ambil():
    for p, (_, q) in PASAR.items():
        f = DATA / f"{p}.json"; ada = json.loads(f.read_text("utf-8")) if f.exists() else {}
        for m in pd.date_range(AWAL - pd.Timedelta(days=3), AKHIR, freq="7D"):
            if (k := str(m.date())) in ada: continue
            try: r = news.read_rss(p, URL.format(q, k, (m + pd.Timedelta(days=7)).date()))
            except urllib.error.HTTPError as e: sys.exit(f"Google menolak ({e.code}) di {p} {k}; berhenti supaya pencatat tiap jam tidak ikut diblokir")
            ada[k] = [(tanggal(x["published"]), x["title"]) for x in r]; f.write_text(json.dumps(ada), "utf-8"); time.sleep(8)  # lebih cepat dari ini ditolak Google (429) sesudah 70 permintaan
        print(p, len(ada), "minggu,", sum(map(len, ada.values())), "judul", flush=True)


def harga(p):
    """Satu baris per hari kerja: maju = hasil 24 jam sesudah keputusan, lalu = hasil 24 jam sebelumnya, dalam gejolak harian."""
    a = np.load(S.parent / "banyak_pasar/harga" / f"{p}.npz"); d = pd.DataFrame(a["H4"]); d.index = pd.to_datetime(d.time, unit="s")
    o = d.open[(d.index.hour == 12) & (d.index.dayofweek < 5)]; o.index = o.index.normalize(); r = np.log(o).diff(); v = r.rolling(60).std().shift()
    i = json.loads(str(a["info"])); i["sen"] = False; s, b, j = biaya(i, float(o.iloc[-1]), float(np.median(d.spread.tail(1500)) or i["spread"])); malam = o.index.to_series().diff().dt.days.shift(-1)
    return pd.DataFrame({"maju": r.shift(-1) / v, "lalu": r / v, "spread": 2 * s / v, "inap_beli": malam * b / v, "inap_jual": malam * j / v, "sebelum": o.index.to_series().shift()}).loc[AWAL:AKHIR].dropna()


def soal():
    out = []
    for p in PASAR:
        judul = {}
        f = DATA / f"{p}.json"; isi = json.loads(f.read_text("utf-8")) if f.exists() else {}
        if len(isi) < 44: print(f"{p} dilewati, beritanya baru {len(isi)} dari 44 minggu"); continue
        for minggu in isi.values():
            for tgl, t in minggu: judul.setdefault(tgl, []).append(t)
        for T, x in harga(p).iterrows():
            hari = [str(h.date()) for h in pd.date_range(x.sebelum, T - pd.Timedelta(days=1))][::-1]; assert all(h < str(T.date()) for h in hari)
            j = list(dict.fromkeys(t for h in hari for t in judul.get(h, [])))[:12]
            if len(j) >= 3: out.append((p, str(T.date()), j))
    random.Random(7).shuffle(out); return out


def tanya(henti):
    f = DATA / "jawaban.jsonl"; sudah = {tuple(json.loads(b)[:2]) for b in f.open(encoding="utf-8")} if f.exists() else set(); semua = soal(); t0 = time.time(); n = 0
    with f.open("a", encoding="utf-8") as w:
        for p, T, j in semua:
            if (p, T) in sudah: continue
            if time.strftime("%H:%M") >= henti: break
            tanyaan = f"Market: {PASAR[p][0]}.\nHeadlines:\n- " + "\n- ".join(j) + "\n\nThese headlines are already public and today's move is already in the price. Which way will this news push this market over the NEXT 24 hours? First a reason in at most 20 words, then a score: 2 strong rise, 1 rise, 0 unclear, -1 fall, -2 strong fall."
            r = requests.post("http://127.0.0.1:11434/api/chat", timeout=90, json={"model": "qwen35-uji:4b", "stream": False, "think": False, "format": SKEMA, "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 120},
                "messages": [{"role": "system", "content": "You are a careful market news analyst. Use only the headlines. Reply with JSON."}, {"role": "user", "content": tanyaan}]}); r.raise_for_status()
            try: x = json.loads(r.json()["message"]["content"]); w.write(json.dumps([p, T, int(x["score"]), x["reason"]]) + "\n")
            except (ValueError, KeyError): w.write(json.dumps([p, T, None, "jawaban rusak"]) + "\n")
            w.flush(); n += 1
            if n in (5, 50) or n % 200 == 0: print(f"{n} baru, {len(sudah) + n}/{len(semua)}, {(time.time() - t0) / n:.1f} dtk per jawaban", flush=True)
    print(f"selesai: {len(sudah) + n} dari {len(semua)} terjawab")


def nilai(d, n=10000):
    """d: pos, maju, lalu, spread, inap_beli, inap_jual, minggu. Hasil bersih per cara, rentang 95% dengan mengacak minggu."""
    bersih = lambda s: s * d.maju - s.abs() * d.spread - s.clip(lower=0) * d.inap_beli + s.clip(upper=0) * d.inap_jual
    satu = pd.Series(1.0, d.index); k = pd.DataFrame({"AI bersih": bersih(d.pos), "AI sebelum biaya": d.pos * d.maju, "selalu BUY": bersih(satu), "ikut 24 jam": bersih(np.sign(d.lalu))})
    g = k.groupby(d.minggu).sum().to_numpy(); m = d.groupby("minggu").size().to_numpy(); i = np.random.default_rng(1).integers(0, len(g), (n, len(g)))
    u = g[i].sum(1) / m[i].sum(1)[:, None]; h = pd.DataFrame({"rata": k.mean(), "bawah": np.percentile(u, 2.5, 0), "atas": np.percentile(u, 97.5, 0)})
    return h, h.bawah["AI bersih"] > 0 and h.rata["AI bersih"] > max(h.rata["selalu BUY"], h.rata["ikut 24 jam"])


def hitung():
    j = pd.DataFrame([json.loads(b) for b in (DATA / "jawaban.jsonl").open(encoding="utf-8")], columns=["pasar", "T", "skor", "alasan"]); print("terjawab", len(j), "rusak", j.skor.isna().sum()); j = j.dropna(subset="skor")
    h = pd.concat({p: harga(p) for p in PASAR}, names=["pasar", "T"]).reset_index(); h["T"] = h["T"].dt.date.astype(str); d = j.merge(h, on=["pasar", "T"]); d["pos"] = d.skor / 2; d["minggu"] = pd.to_datetime(d["T"]).dt.to_period("W").astype(str)
    print("nilai yang diberikan", d.skor.astype(int).value_counts().sort_index().to_dict()); print(f"pemeriksaan alat, hubungan nilai dengan hari beritanya: {d.pos.corr(d.lalu):+.3f}; dengan 24 jam berikutnya: {d.pos.corr(d.maju):+.3f} (kebetulan: sekitar +-{1.96 / len(d) ** .5:.3f})")
    y = d[(d.pos != 0) & (d.maju != 0)]; print(f"arah benar {(np.sign(y.pos) == np.sign(y.maju)).mean():.1%} dari {len(y)} tebakan berarah; pasar naik {(y.maju > 0).mean():.1%}")
    t, lolos = nilai(d); print(t.round(3).to_string()); print("PUTUSAN:", "LOLOS" if lolos else "belum terbukti")
    print("per pasar, hanya untuk dilihat:", {p: (len(x), round(float((x.pos * x.maju).mean()), 3)) for p, x in d.groupby("pasar")})


def cek():
    g = np.random.default_rng(0); n = 1200; maju = pd.Series(g.normal(size=n)); dasar = dict(maju=maju, lalu=g.normal(size=n), spread=.02, inap_beli=.01, inap_jual=.01, minggu=np.repeat(np.arange(40), 30))
    acak = [nilai(pd.DataFrame({**dasar, "pos": g.choice([-1, -.5, 0, .5, 1], n)}), 1000)[1] for _ in range(40)]; assert sum(acak) <= 4, sum(acak)
    assert nilai(pd.DataFrame({**dasar, "pos": np.sign(maju * .25 + g.normal(size=n))}), 1000)[1]  # keunggulan yang ditanam harus ketemu
    assert not nilai(pd.DataFrame({**dasar, "pos": -np.sign(maju)}), 1000)[1]
    for u in ("2026-04-14 07:00", "2026-12-14 08:00"): assert tanggal(pd.Timestamp(u).timestamp()) == u[:10]  # mundur sehari = mengintip masa depan
    h = harga("XAUUSD"); assert abs(h.maju.iloc[10] * 1 - h.lalu.iloc[11] * (h.spread.iloc[10] / h.spread.iloc[11])) < 1e-9 and len(h) > 200; print("lolos:", sum(acak), "dari 40 acak;", len(h), "hari emas;", h[["spread", "inap_beli", "inap_jual"]].mean().round(4).to_dict())


{"cek": cek, "ambil": ambil, "tanya": lambda: tanya(sys.argv[2] if len(sys.argv) > 2 else "14:50"), "hitung": hitung}[sys.argv[1]]()
