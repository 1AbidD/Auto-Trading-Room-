# LAPORAN FASE 7A — UJIAN AKHIR KUANTITATIF (*ONE-SHOT* PADA HOLDOUT 6 BULAN TERKUNCI)

- **Agen:** `kuant`
- **Tanggal Eksekusi (UTC):** `2026-12-29`
- **Kebijakan Eksekusi:** **STRICTLY ONE-SHOT** pada blok holdout 6 bulan terkunci (`2026-06-07T22:00:00+00:00` s.d. `2026-12-07T00:40:00+00:00`, `35.722` candle M5 tertutup) dengan spesifikasi parameter **100% beku** dari [KANDIDAT_BEKU_FASE7.json](file:///d:/trading%20+%20github/riset/fase5_strategi/KANDIDAT_BEKU_FASE7.json) ditambah 3 konfigurasi *baseline* produksi saat ini (`desk.agents.run_desk_quant` + `desk.tactics_rl.build_tactical_plan`). **NOL perubahan parameter, filter, atau aturan exit pasca membuka holdout.**
- **Berkas Bukti & Reproduksi:**
  - Script *one-shot*: [run_fase7a_holdout_oneshot.py](file:///d:/trading%20+%20github/riset/fase7_ujian_akhir/run_fase7a_holdout_oneshot.py)
  - Hasil lengkap JSON: [fase7a_holdout_results.json](file:///d:/trading%20+%20github/riset/fase7_ujian_akhir/fase7a_holdout_results.json)
  - Log eksperimen CSV: [percobaan_fase7_kuant.csv](file:///d:/trading%20+%20github/riset/fase7_ujian_akhir/percobaan_fase7_kuant.csv)

---

## 1. Ringkasan Eksekutif & Putusan Final

> **PUTUSAN AKHIR FASE 7A (KUANTITATIF): `0 / 6` SISTEM LULUS UJIAN AKHIR.**
> Tidak ada satu pun sistem kuantitatif — baik 3 referensi beku terbaik dari Fase 5 (`STRAT_07`, `STRAT_08`, `STRAT_04`) maupun 3 varian *baseline* produksi saat ini (`run_desk_quant` Fixed Market & `tactics_rl` Router IVT/ConsSL) — yang memenuhi 4 syarat kelulusan wajib di skenario biaya `buruk`.
> **Mesin produksi aktual saat ini (`run_desk_quant` + `tactics_rl` Router) terbukti merusak modal secara statistik signifikan di holdout 6 bulan (`-58,1R` s.d. `-83,3R`, drawdown terkompaun `68,8%` s.d. `77,7%`, streak kalah `28–32` kali berturut-turut, dan menabrak batas rugi harian `3%` pada `46%–50%` hari trading aktif).**

| Exp ID | Sistem (Beku Pra-Holdout) | Status Fase 5 | `n` (`buruk`) | WR (`buruk`) | `mean_R` (`buruk`) | `total_R` (`buruk`) | PF | CI 95% Harian (`buruk`) | CI 95% Mingguan (`buruk`) | MC 50/50 `p_ge` | LBMO `mean_R` | Syarat Lulus | Putusan Fase 7 | Status `percobaan.csv` |
|---|---|---|---:|---:|---:|---:|---:|---|---|---:|---:|---|---|---|
| `F7A-01` | `STRAT_07_HARRV_H1Pullback` | `TERBANTAH` | 244 | 31,97% | **-0,0428R** | -10,44R | 0,937 | `[-0,2389, +0,1493]` | `[-0,2219, +0,1468]` | 0,4693 | -0,1027R | 1/4 (`n>=200`) | **GAGAL (TERBANTAH)** | `TERBANTAH` |
| `F7A-02` | `STRAT_08_InvLevLongDipBuy` | `TERBANTAH` | 55 | 21,82% | **-0,5263R** | -28,95R | 0,326 | `[-0,7560, -0,2753]` | `[-0,7988, -0,3081]` | 0,9990 | -0,5765R | 0/4 | **BELUM TERBUKTI** *(n<200; kolaps signifikan)* | `BELUM DIKETAHUI` |
| `F7A-03` | `STRAT_04_NYCloseHedgingMom` | `TERBANTAH` | 50 | 40,00% | **-0,0574R** | -2,87R | 0,900 | `[-0,3787, +0,2869]` | `[-0,3661, +0,2839]` | 0,4863 | -0,1372R | 0/4 | **BELUM TERBUKTI** *(n<200; noise acak)* | `BELUM DIKETAHUI` |
| `F7A-04` | `BASELINE_run_desk_quant_Fixed` *(1.5xATR/2R)* | `TERBANTAH` | 517 | 36,17% | **+0,0633R** | +32,75R | 1,097 | `[-0,0635, +0,1878]` | `[-0,0431, +0,1663]` | 0,0220 | +0,0345R | 3/4 *(gagal CI95>0)* | **GAGAL (TERBANTAH)** | `TERBANTAH` |
| `F7A-05` | `BASELINE_run_desk_quant_TacticsRouter_IVT` *(Produksi, IVT)* | `TERBANTAH` | 470 | 26,60% | **-0,1237R** | -58,12R | 0,836 | `[-0,2576, -0,0016]` | `[-0,2634, -0,0009]` | 0,4653 | -0,1376R | 1/4 (`n>=200`) | **GAGAL (TERBANTAH)** | `TERBANTAH` |
| `F7A-06` | `BASELINE_run_desk_quant_TacticsRouter_ConsSL` *(Produksi, SL-first)* | `TERBANTAH` | 452 | 24,78% | **-0,1843R** | -83,32R | 0,762 | `[-0,3244, -0,0565]` | `[-0,3163, -0,0591]` | 0,6257 | -0,1997R | 1/4 (`n>=200`) | **GAGAL (TERBANTAH)** | `TERBANTAH` |

> **Catatan Aturan Pelabelan `n < 200` (`BRIEF.md` Fase 7):** Sesuai aturan wajib (*"Kalau trade kurang dari 200, tulis BELUM TERBUKTI"*), `STRAT_08` (`n=55`) dan `STRAT_04` (`n=50`) wajib diberi putusan eksplisit **`BELUM TERBUKTI`** (dipetakan ke `BELUM DIKETAHUI` pada taksonomi 5-label [percobaan.csv](file:///d:/trading%20+%20github/riset/percobaan.csv)). Khusus `STRAT_08`, walaupun `n < 200` mencegah klaim pembuktian positif, bukti negatifnya sudah sangat telak (`mean_R = -0,5263R`, batas atas CI 95% `-0,2753R` jauh di bawah nol, dan lebih buruk dari 99,9% entry acak).

---

## 2. Verifikasi Integritas Holdout & Konteks Rezim Pasar

### 2.1 Audit Kriptografi & Kepatuhan *One-Shot*
Seluruh pemeriksaan integritas di [run_fase7a_holdout_oneshot.py](file:///d:/trading%20+%20github/riset/fase7_ujian_akhir/run_fase7a_holdout_oneshot.py) lulus `assert` sebelum satu pun trade dievaluasi:
- **SHA256 `XAUUSD_M5.csv`:** `9810a0f400ef1c80e9e9f763bb619b50c121f042238bbaac712ee6daed09ef6e` — cocok 100% dengan [holdout_lock.json](file:///d:/trading%20+%20github/riset/fase1_data/holdout_lock.json).
- **SHA256 Blok Holdout (`holdout_block_csv_sha256`):** `2a35f8cfd1c478b9c26373d10a4b4dad06abe88ad16a0c637beb089928e8d713` — cocok 100% dengan `holdout_lock.json`.
- **Pemisahan Warmup vs Evaluasi:** `54.277` candle pra-holdout (`< 2026-06-07T00:00:00Z`) digunakan **hanya** untuk pemanasan kausal indikator (`EMA`, `ATR`, `RV`, `SMA`, `RSI`, `MACD`). Seluruh entry dan evaluasi terjadi ketat pada `35.722` bar tertutup di `2026-06-07T22:00:00+00:00 .. 2026-12-07T00:40:00+00:00` (`182,11` hari kalender, `158` hari trading UTC), dengan assertion `all(t >= 54277)` terverifikasi untuk semua sistem & skenario.
- **Paritas Fungsi Asli Repo:**
  - Fitur kausal Fase 5 diverifikasi `allclose(..., atol=1e-12)` identik dengan `engine_f5.compute_causal_features` pada seluruh blok pra-holdout `[:54277]`.
  - Sinyal `desk.agents.run_desk_quant` & indikator `desk.market.snapshot` diverifikasi **100/100 bar holdout acak identik 100%** terhadap pemanggilan *full-prefix* langsung `desk.market.snapshot(df.iloc[:t+1])`.
  - Eksekusi `BASELINE_run_desk_quant_TacticsRouter_*` memanggil langsung `desk.tactics_rl.build_tactical_plan` asli repo.
- **Batasan Live & Eksekusi Konservatif:** 1 posisi aktif, maks 5 entry/hari UTC, jeda rapat 15 menit, jeda pasca rugi 30 menit, batas spread `<= 80 pts`, halt rugi harian `3%` (`-2,0R` pada risiko `1,5%/trade`), entry di `open[t+1]`, aturan *SL-first* jika SL & TP tersentuh di candle yang sama, biaya DST-aware dari [cost_scenarios.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/cost_scenarios.json).

### 2.2 Perubahan Rezim Ekstrem pada Blok Holdout (Jun–Des 2026)
Data holdout 6 bulan menghadirkan ujian *out-of-sample* yang ideal justru karena **rezim pasar berbalik tajam** dibanding 6,41 tahun pra-holdout:
- **Pra-holdout (2020–Jun 2026):** *Secular bull market* emas dari `~$1.500` ke `~$4.326`.
- **Holdout (7 Jun – 7 Des 2026):** Koreksi bearish bervolatilitas sangat tinggi:
  - Harga buka bar pertama: **`$4.325,78`** -> Harga tutup bar terakhir: **`$3.808,22`** (**Buy & Hold = `-11,96%`**).
  - Rentang ekstrem: Tertinggi **`$4.696,46`**, Terendah **`$3.426,73`** (ayunan `$1.269,73` atau `~27%` dari puncak ke dasar).
  - Median `ATR(14)` M5: **`$4,4851`** — **`-9,2%` lebih rendah** daripada HFM pra-holdout (`$4,9370` pada `54.277` bar CSV; `$4,63` di Fase 2), namun jauh lebih tinggi dibandingkan era HistData 2020–2023 (`~$1,01–$1,42`), dengan median spread mentah HFM `34,0 pts` (`p90 = 36,0 pts`).

| Pembanding Pasif Holdout (`2.0xATR / 2.0R`, flat 16:40 NY) | `gross` `mean_R` (`n`) | `normal` `mean_R` (`n`) | `buruk` `mean_R` (`n`) | `buruk` `total_R` | `buruk` CI 95% Harian | `sangat_buruk` `mean_R` |
|---|---:|---:|---:|---:|---|---:|
| `Always BUY` (aktif 07:00–16:30 UTC) | -0,0492R (463) | -0,0804R (432) | **-0,1094R** (424) | -46,40R | `[-0,2417, +0,0204]` | -0,1674R |
| `Always SELL` (aktif 07:00–16:30 UTC) | +0,1034R (504) | +0,0585R (448) | **+0,0397R** (449) | +17,82R | `[-0,0969, +0,1763]` | -0,0175R |

**Implikasi Kritis:** Di blok holdout ini, **menjual secara membabi buta (`Always SELL`) menghasilkan `+0,0397R` (`+17,8R` di `buruk`)**, sementara **`Always BUY` rugi `-0,1094R` (`-46,4R`)**. Fakta ini menjelaskan secara presisi mengapa strategi *long-only* `STRAT_08` kolaps total dan mengapa bias struktural `SELL` pada `run_desk_quant` mendapat angin buritan (*tailwind*) semu di varian `Fixed`.

---

## 3. Hasil Lengkap 4 Skenario Biaya, Arah (`BUY` vs `SELL`), & Komposisi Exit

### 3.1 Tangga Sensitivitas Biaya (`gross` -> `normal` -> `buruk` -> `sangat_buruk`)

| Sistem | `gross` (`mean_R` / `tot_R` / `n`) | `normal` (`mean_R` / `tot_R` / `n`) | `buruk` (`mean_R` / `tot_R` / `n`) | `sangat_buruk` (`mean_R` / `tot_R` / `n`) | Sharpe Ann (`buruk`) | Swap Overnight (`buruk`) |
|---|---:|---:|---:|---:|---:|---:|
| `STRAT_07_HARRV_H1Pullback` | +0,0275R / +7,15R (260) | -0,0069R / -1,70R (246) | **-0,0428R / -10,44R (244)** | -0,0947R / -23,00R (243) | -0,552 | 1 |
| `STRAT_08_InvLevLongDipBuy` | -0,4589R / -25,24R (55) | -0,5150R / -28,32R (55) | **-0,5263R / -28,95R (55)** | -0,5489R / -30,19R (55) | -4,979 | 0 |
| `STRAT_04_NYCloseHedgingMom` | +0,0054R / +0,27R (50) | -0,0391R / -1,96R (50) | **-0,0574R / -2,87R (50)** | -0,0984R / -4,92R (50) | -0,424 | 0 |
| `BASELINE_run_desk_quant_Fixed` | +0,1759R / +102,87R (585) | +0,1198R / +62,04R (518) | **+0,0633R / +32,75R (517)** | -0,0084R / -4,21R (502) | +1,163 | 0 |
| `BASELINE_run_desk_quant_TacticsRouter_IVT` | -0,0415R / -19,84R (478) | -0,0953R / -44,68R (469) | **-0,1237R / -58,12R (470)** | -0,1214R / -56,70R (467) | -2,432 | 4 |
| `BASELINE_run_desk_quant_TacticsRouter_ConsSL` | -0,0746R / -34,74R (466) | -0,1483R / -66,90R (451) | **-0,1843R / -83,32R (452)** | -0,1805R / -82,12R (455) | -3,702 | 4 |

*(Catatan transparansi: (1) Path-dependency: pada `TacticsRouter_IVT` dan `ConsSL`, `sangat_buruk` memiliki `mean_R` 0,002–0,004R lebih kecil negatifnya daripada `buruk` namun `max_dd_R` memburuk dari `71,4R -> 83,4R` dan `94,1R -> 103,8R` karena simulasi sekuensial 1-posisi + filter spread `<= 80 pts` + jeda 30m pasca rugi menggeser beberapa bar entry saat spread melebar. (2) Swap `STRAT_07`: `1` overnight crossing terjadi pada posisi `SHORT` saat tutup dini US Labor Day `2026-09-07`, sehingga beban swap riil = `$0,00`.)*

### 3.2 Pecahan Arah (`BUY` vs `SELL`) & Outcome Exit di Skenario `buruk`

| Sistem | `BUY`: `n` / WR / `mean_R` / `total_R` | `SELL`: `n` / WR / `mean_R` / `total_R` | Komposisi Outcome (`buruk`) |
|---|---|---|---|
| `STRAT_07_HARRV_H1Pullback` | `107` / 26,17% / -0,2085R / -22,31R | `137` / 36,50% / +0,0866R / +11,87R | `SL=162`, `TP=56`, `FLAT_EOD=26` |
| `STRAT_08_InvLevLongDipBuy` | `55` / 21,82% / -0,5263R / -28,95R | `0` *(long-only)* | `SL=42`, `TP=7`, `FLAT_EOD=6` |
| `STRAT_04_NYCloseHedgingMom` | `23` / 26,09% / -0,4483R / -10,31R | `27` / 51,85% / +0,2756R / +7,44R | `SL=27`, `TP=9`, `FLAT_EOD=14` |
| `BASELINE_run_desk_quant_Fixed` | `196` / 38,27% / +0,1296R / +25,41R | `321` / 34,89% / +0,0229R / +7,34R | `SL=329`, `TP=187`, `TIMEOUT=1` |
| `BASELINE_run_desk_quant_TacticsRouter_IVT` | `205` / 26,83% / -0,1168R / -23,94R | `265` / 26,42% / -0,1290R / -34,18R | `SL=345`, `TP=125` |
| `BASELINE_run_desk_quant_TacticsRouter_ConsSL` | `198` / 24,75% / -0,1871R / -37,05R | `254` / 24,80% / -0,1822R / -46,27R | `SL=340`, `TP=112` |

---

## 4. Uji Monte Carlo Entry Acak (`B = 2.000`, Exact Hour-of-Day & Exact Geometri SL/TP/Router)

Setiap sistem dibandingkan terhadap `2.000` iterasi entry acak pada blok holdout yang **menyamakan persis**: (a) jumlah trade `n`, (b) histogram jam UTC per jam (`00..23`), dan (c) geometri SL/TP/flat-exit/order-router (termasuk pool `desk.tactics_rl.build_tactical_plan` asli untuk kedua varian `TacticsRouter`, dengan tingkat fill acak `75,74%` BUY / `74,36%` SELL).

| Sistem | Geometri Pool Acak | Real `mean_R` (`buruk`) | MC 50/50 `mean` (SD) | Persentil 50/50 | `p_ge` 50/50 | MC Side-Matched `mean` (SD) | Persentil SM | `p_ge` SM (`p_2s`) | Syarat 2 (`p<0,05`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `STRAT_07_HARRV_H1Pullback` | Fixed `2.25xATR/2.5R/flat1000` | -0,0428R | -0,0471R (0,0918) | 53,10% | 0,4693 | -0,0191R (0,0960) | 41,00% | 0,5902 (0,8206) | **GAGAL** |
| `STRAT_08_InvLevLongDipBuy` | Fixed `2.25xATR/1.75R/flat1000` | -0,5263R | -0,0460R (0,1660) | **0,10%** | **0,9990** | -0,1848R (0,1634) | **1,70%** | **0,9830** (0,0350) | **GAGAL** *(anti-edge!)* |
| `STRAT_04_NYCloseHedgingMom` | Fixed `2.0xATR/2.0R/flat995` | -0,0574R | -0,0586R (0,1531) | 51,40% | 0,4863 | -0,0463R (0,1501) | 48,20% | 0,5182 (0,9645) | **GAGAL** |
| `BASELINE_run_desk_quant_Fixed` | Fixed `1.5xATR/2.0R/noflat` | +0,0633R | -0,0655R (0,0628) | 97,85% | 0,0220 | -0,0449R (0,0621) | 96,45% | 0,0360 (0,0720) | *Nominal <0,05 (gagal Bonferroni)* |
| `BASELINE_run_desk_quant_TacticsRouter_IVT` | Exact `tactics_rl` IVT | -0,1237R | -0,1265R (0,0697) | 53,50% | 0,4653 | -0,1228R (0,0700) | 50,25% | 0,4978 (0,9955) | **GAGAL** |
| `BASELINE_run_desk_quant_TacticsRouter_ConsSL` | Exact `tactics_rl` ConsSL | -0,1843R | -0,1598R (0,0708) | 37,45% | 0,6257 | -0,1574R (0,0704) | 35,95% | 0,6407 (0,7196) | **GAGAL** |

### Bedah Skeptis Anomali `BASELINE_run_desk_quant_Fixed` (`+0,0633R`) — Jangan Tertipu Fatamorgana!
Mengapa `BASELINE_run_desk_quant_Fixed` mencatat `+0,0633R` (`p_ge = 0,022 / 0,036`) di blok holdout 6 bulan ini padahal **gagal total di Fase 3**? Lima fakta keras menutup ruang untuk *confirmation bias*:
1. **GAGAL Syarat 1 (CI 95% melintasi nol):** Baik CI 95% block bootstrap harian (`[-0,0635, +0,1878]`) maupun mingguan (`[-0,0431, +0,1663]`) melintasi nol di `buruk`. Bahkan di skenario `normal` (`+0,1198R`), CI harian tetap melintasi nol (`[-0,0114, +0,2482]`), dan di `sangat_buruk` langsung berubah **negatif (`-0,0084R`, `-4,21R`)**.
2. **Gagal koreksi pengujian ganda (*multiple testing*):** Diuji bersama 6 sistem, ambang Bonferroni `0,05 / 6 = 0,0083` tidak tercapai oleh `p = 0,022` maupun `p_sm = 0,036` (bahkan uji 2-arah *side-matched* `p_2s = 0,0720 > 0,05`).
3. **Bertentangan telak dengan 6,41 tahun data pra-holdout (Fase 3) & seluruh sinyal holdout:** Di Fase 3 ([LAPORAN_FASE3.md](file:///d:/trading%20+%20github/riset/fase3_sinyal/LAPORAN_FASE3.md)), `run_desk_quant` Fixed merugi pada HFM pra-holdout (`-0,1117R` semua bar; `-0,0716R` live), merugi pada HistData 6,41 tahun (`-0,3505R` standar; `-0,0983R` proporsional ATR), dan **negatif di 7 dari 7 tahun kalender (`2020–2026`)**. Audit independen `@penyanggah` atas seluruh `25.476` sinyal `run_desk_quant` pada holdout yang sama juga mengonfirmasi `buruk = -0,0692R` (BUY `-0,1421R` & SELL `-0,0191R` keduanya negatif). Maka fluktuasi live `+0,063R` (`n=517`, `SE ≈ 0,064R` atau `~+1,0 SD` dari nol) murni keberuntungan *path-dependency* dari sampling 1-posisi + jeda 15m/30m.
4. **Bukan mesin yang dijalankan di produksi:** Bot produksi saat ini meneruskan sinyal `run_desk_quant` ke `desk.tactics_rl.build_tactical_plan` (`TacticsRouter`). Begitu melewati router produksi, kinerja langsung anjlok **`-0,187R` hingga `-0,248R` per trade** menjadi **`-0,1237R` (`-58,1R`, IVT)** dan **`-0,1843R` (`-83,3R`, ConsSL)** — keduanya **secara statistik signifikan negatif (`CI_hi < 0`)** bahkan di holdout yang sama!
5. **Profil risiko tidak layak hidup (Bagian 6):** Meskipun beruntung `+32,8R`, `run_desk_quant_Fixed` tetap menabrak batas rugi harian `3%` pada **`78 / 157` hari trading aktif (`49,68%`)** dengan p95 MaxDD 10.000 urutan mencapai **`39,96R` (`47,01%` drawdown ekuitas terkompaun)**!

---

## 5. Stabilitas Bulanan (`2026-06 .. 2026-12`) & Uji *Leave-Best-Month-Out* (LBMO)

Seluruh angka di bawah adalah `total_R` (`n` trade) di skenario **`buruk`**:

| Sistem | `2026-06` | `2026-07` | `2026-08` | `2026-09` | `2026-10` | `2026-11` | `2026-12` *(s.d. 7 Des)* | Bulan Positif | Bulan Terbaik | LBMO `mean_R` (`total_R`, `n`) | LBMO CI 95% Harian | Syarat 4 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|---|
| `STRAT_07` | -6,18R (28) | -14,05R (43) | **+10,31R** (42) | +2,05R (40) | -9,77R (40) | +8,46R (41) | -1,26R (10) | 3 / 7 | `2026-08` | **-0,1027R** (-20,74R, 202) | `[-0,3063, +0,1111]` | **GAGAL** |
| `STRAT_08` | -2,61R (4) | -6,10R (6) | -3,55R (16) | -2,89R (11) | -8,15R (8) | -6,10R (6) | **+0,45R** (4) | 1 / 7 | `2026-12` | **-0,5765R** (-29,40R, 51) | `[-0,8063, -0,3344]` | **GAGAL** |
| `STRAT_04` | +2,60R (7) | -5,03R (8) | -3,58R (8) | +0,39R (7) | **+2,90R** (8) | -0,58R (8) | +0,44R (4) | 4 / 7 | `2026-10` | **-0,1372R** (-5,76R, 42) | `[-0,4743, +0,2107]` | **GAGAL** |
| `desk_quant_Fixed` | +8,76R (68) | +0,84R (87) | -10,88R (81) | **+17,93R** (88) | -1,83R (95) | +6,43R (79) | +11,50R (19) | 5 / 7 | `2026-09` | **+0,0345R** (+14,82R, 429) | `[-0,1114, +0,1747]` | *Lulus titik (>0), CI silang 0* |
| `TacticsRouter_IVT` | -3,80R (57) | -0,94R (86) | -23,81R (64) | -11,41R (80) | -13,51R (82) | -8,47R (81) | **+3,81R** (20) | 1 / 7 | `2026-12` | **-0,1376R** (-61,93R, 450) | `[-0,2711, -0,0085]` | **GAGAL** |
| `TacticsRouter_ConsSL` | -3,80R (57) | -11,18R (77) | -31,62R (61) | -14,73R (80) | -17,08R (79) | -8,47R (81) | **+3,55R** (17) | 1 / 7 | `2026-12` | **-0,1997R** (-86,87R, 435) | `[-0,3339, -0,0719]` | **GAGAL** |

**Sorotan Bulanan:**
- Kedua varian mesin produksi (`TacticsRouter_IVT` dan `TacticsRouter_ConsSL`) mengalami **6 bulan rugi berturut-turut (`2026-06` s.d. `2026-11`)**, mencapai titik terparah pada Agustus 2026 (`-23,81R` dan `-31,62R` dalam satu bulan dengan WR hanya `14,75%–18,75%`).
- `STRAT_08` (dip-buyer long-only) mencatat **win rate `0,0%`** sepanjang seluruh bulan Juli (`0/6`), Oktober (`0/8`), dan November (`0/6`).
- Pada `desk_quant_Fixed`, hampir seluruh laba total (`+29,43R` dari `+32,75R`) terkonsentrasi di 2 segmen: September (`+17,93R`) dan 5 hari kerja pertama Desember (`+11,50R` dari hanya 19 trade).

---

## 6. Simulasi Risiko 10.000 Urutan Trade & 10.000 Blok Hari (`N = 10.000`)

Asumsi manajemen risiko mengikuti konfigurasi bot live: **risiko `1,5%` ekuitas per trade** dan **batas rugi harian `3,0%` (`-2,0R`/hari)**.
Dua metode simulasi dijalankan pada `N = 10.000` jalur independen per sistem:
- **(A) Permutasi Urutan Trade (`N = 10.000`):** Mengacak urutan seluruh trade holdout untuk memetakan distribusi *Max Drawdown* (dalam `R`, linear `%`, dan terkompaun `%`) serta *longest losing streak*.
- **(B) Resampling Blok Hari Kalender (`N = 10.000`):** Mengambil sampel ulang `158` hari trading dengan pengembalian (menjaga klastering multi-trade dalam hari yang sama) untuk memetakan probabilitas menabrak batas rugi harian `3%` minimal sekali dalam 6 bulan dan jumlah hari halt dalam 6 bulan.

### 6.1 Distribusi Risiko Utama pada Skenario **`buruk`** (`N = 10.000`)

| Sistem | Obs MaxDD (`R` / Comp `%`) | Perm 10k MaxDD `R` (`p50 / p95 / p99 / max`) | Perm 10k MaxDD Comp `%` (`p50 / p95 / p99`) | `P(DD>=20%)` / `P(DD>=50%)` | Obs Streak / Perm `p50 / p95 / p99` | Hari Kena Halt `3%` *(Entry / Exit)* | `P(Halt 3%/Hari Aktif)` | `P(Halt 3% >=1x / 6 Bln)` | Median / `p95` Hari Halt per 6 Bln |
|---|---|---|---|---:|---|---:|---:|---:|---:|
| `STRAT_07` | 28,06R / 36,84% | `29,0 / 42,0 / 48,2 / 59,1` | `37,1% / 48,3% / 52,7%` | 99,99% / 2,81% | `9` / `12 / 18 / 21` | `51 / 51` (dr 128) | 39,84% | **100,0%** | 51 / 61 hari |
| `STRAT_08` | 29,40R / 36,09% | `29,7 / 32,8 / 34,4 / 38,8` | `36,4% / 39,2% / 40,6%` | 100,0% / 0,00% | `16` / `11 / 18 / 22` | `4 / 4` (dr 45) | 8,89% | **98,31%** | 4 / 7 hari |
| `STRAT_04` | 9,79R / 14,15% | `9,6 / 14,3 / 16,4 / 22,4` | `13,7% / 19,5% / 22,1%` | 3,87% / 0,00% | `5` / `6 / 10 / 12` | `0 / 0` (dr 50) | 0,00% | **0,00%** | 0 / 0 hari |
| `desk_quant_Fixed` | 19,57R / 27,72% | `25,6 / 40,0 / 47,8 / 66,6` | `33,6% / 47,0% / 52,9%` | 99,68% / 2,43% | `10` / `12 / 17 / 21` | `78 / 73` (dr 157) | 49,68% | **100,0%** | 78 / 88 hari |
| `TacticsRouter_IVT` | **71,38R / 68,79%** | `70,6 / 87,7 / 95,9 / 114,2` | **`68,5% / 75,3% / 78,1%`** | **100,0% / 100,0%** | **`28`** / `16 / 24 / 29` | `70 / 69` (dr 152) | 46,05% | **100,0%** | 70 / 80 hari |
| `TacticsRouter_ConsSL` | **94,09R / 77,65%** | `91,6 / 105,6 / 113,3 / 133,2` | **`77,1% / 81,2% / 83,1%`** | **100,0% / 100,0%** | **`32`** / `17 / 25 / 31` | `76 / 75` (dr 152) | **50,00%** | **100,0%** | 76 / 86 hari |

### 6.2 Perbandingan Risiko pada Skenario **`normal`** (`N = 10.000`)

| Sistem | Obs MaxDD (`R` / Comp `%`) | Perm 10k MaxDD `R` (`p50 / p95 / p99`) | Perm 10k MaxDD Comp `%` (`p50 / p95 / p99`) | `P(DD>=20%)` / `P(DD>=50%)` | Perm Streak `p50 / p95 / p99` | `P(Halt 3%/Hari Aktif)` | `P(Halt 3% >=1x / 6 Bln)` |
|---|---|---|---|---:|---|---:|---:|
| `STRAT_07` | 21,47R / 28,91% | `25,2 / 37,5 / 43,0` | `32,9% / 44,4% / 48,9%` | 99,55% / 0,65% | `11 / 17 / 21` | 39,06% | 100,0% |
| `STRAT_08` | 28,82R / 35,53% | `29,1 / 32,3 / 33,7` | `35,8% / 38,8% / 40,0%` | 100,0% / 0,00% | `11 / 18 / 22` | 8,89% | 98,53% |
| `STRAT_04` | 9,03R / 13,17% | `9,1 / 13,6 / 15,7` | `13,1% / 18,7% / 21,3%` | 2,22% / 0,00% | `6 / 9 / 11` | 0,00% | 0,00% |
| `desk_quant_Fixed` | 16,58R / 23,66% | `20,5 / 32,6 / 39,7` | `27,7% / 40,1% / 46,3%` | 94,24% / 0,27% | `11 / 17 / 20` | 48,41% | 100,0% |
| `TacticsRouter_IVT` | 61,66R / 63,20% | `60,3 / 77,9 / 86,5` | `62,9% / 71,2% / 74,5%` | **100,0% / 100,0%** | `16 / 24 / 29` | 46,36% | 100,0% |
| `TacticsRouter_ConsSL` | 81,33R / 72,42% | `77,5 / 92,7 / 100,8` | `71,5% / 77,1% / 79,6%` | **100,0% / 100,0%** | `17 / 25 / 30` | 50,33% | 100,0% |

**Temuan Mekanis Kunci dari Simulasi 10.000 Jalur:**
1. **Kehancuran Akun Terjamin pada Mesin Produksi (`TacticsRouter`):** Baik di skenario `normal` maupun `buruk`, probabilitas akun kehilangan `>= 50%` modal dalam 6 bulan adalah **`100,0%`** (`p95` drawdown terkompaun **`75,3%–81,2%`** di `buruk`, dan tanpa pengecilan lot linear drawdown mencapai **`131,5%–158,3%`** di `p95` -> *margin call / blow-up* total!).
2. **Kerapuhan Struktural Batas Rugi Harian `3%` pada Risiko `1,5%/trade`:** Karena setiap SL plus biaya bernilai `-1,01R` s.d. `-1,02R`, **cukup 2 kali SL dalam sehari langsung melanggar batas rugi `-2,0R` (`-3,0%`)**. Setiap sistem dengan frekuensi `>= 2` trade/hari dan win rate `< 37%` (`STRAT_07`, `desk_quant_Fixed`, `TacticsRouter`) secara matematis menabrak halt harian pada `40%–50%` hari trading aktif (sekitar 2–3 kali per minggu!). Sebaliknya `STRAT_04` mencatat `0,0%` halt semata-mata karena dibatasi maks 1 entry/hari (`worst_single_day = -1,03R`), bukan karena memiliki *edge*.
3. **Resampling Blok Hari vs Permutasi Trade:** Pada *block-day resampling* 10.000 jalur (yang juga menyertakan ketidakpastian *mean return* sampel 6 bulan), risiko ekor kanan jauh lebih berat: `p95` MaxDD linear mencapai `87,0%` (`STRAT_07`), `78,7%` (`desk_quant_Fixed`), hingga `169,8%–201,6%` (`TacticsRouter`).

---

## 7. Sintesis Lintas Fase (Fase 3 -> Fase 5 -> Fase 7A)

1. **Konsistensi Ilmiah Penuh:** Fase 5 memprediksi secara pra-holdout bahwa **`0 / 12` strategi memiliki keunggulan terbukti** (`ZERO_CANDIDATES_PASSED_PHASE5_NO_PROVEN_EDGE`). Ujian Akhir *one-shot* pada holdout 6 bulan **mengonfirmasi prediksi tersebut 100% (`0 / 6` lulus)**.
2. **Bahaya Overfitting Rezim Bull Market Terbukti Nyata:** `STRAT_08` (dip-buyer long-only) yang terlihat paling tidak merugi di data pra-holdout bull market langsung runtuh menjadi `-0,5263R/trade` (`PF = 0,326`, persentil `0,1%` vs entry acak!) begitu emas turun `-11,96%` di holdout.
3. **Pembuktian Final Bahaya `desk.tactics_rl`:** Pada data holdout yang sama persis, meneruskan sinyal `run_desk_quant` melalui `tactics_rl.build_tactical_plan` memperburuk ekspektansi dari `+0,0633R` (`Fixed`) menjadi `-0,1237R` (`IVT`) dan `-0,1843R` (`ConsSL`), sekaligus melipatgandakan MaxDD dari `19,6R` menjadi `71,4R–94,1R`. Ini mengonfirmasi temuan Fase 3 bahwa *adverse selection* limit/stop dan SL ketat pada `tactics_rl` secara konsisten merusak hasil eksekusi.
4. **Rekomendasi Kuantitatif untuk Fase 8/9:** **DILARANG menaikkan bot M5 XAUUSD saat ini (maupun salah satu kandidat Fase 5) ke akun riil.** Belum ada bukti *edge* positif yang bertahan terhadap biaya transaksi realistis HFM dan perubahan rezim pasar.

---

## 8. Keterbatasan, Risiko, & Reproduksi

- **Ruang Lingkup Terbatas pada Fase 7A (Kuantitatif Non-AI):** Laporan ini hanya menguji sistem kuantitatif deterministik pada seluruh holdout 6 bulan (`2026-06-07 .. 2026-12-07`). Pengujian panel AI (Fase 7B pada irisan pasca-22 Sep 2026 sesuai batas kontaminasi data latih GRPO `hfm-trader:3b` — `85%` split `XAUUSD_10Y_RL.csv.gz` + horizon 24 bar tanpa purge s.d. `2026-09-22T18:20:00Z`) dilaksanakan terpisah oleh agen `@ai`.
- **Satu Blok Rezim 6 Bulan:** Holdout 6 bulan ini didominasi tren turun volatil (`-11,96%`, median ATR `$4,49`). Jumlah sampel untuk strategi berfrekuensi rendah (`STRAT_08` `n=55`, `STRAT_04` `n=50`) secara struktural di bawah syarat minimum `n=200`, sehingga secara formal berstatus `BELUM TERBUKTI` (meski arah bukti `STRAT_08` sangat negatif).
- **Perintah Reproduksi Deterministik (PowerShell 5.1):**
  ```powershell
  & "d:\trading + github\riset\.venv\Scripts\python.exe" "d:\trading + github\riset\fase7_ujian_akhir\run_fase7a_holdout_oneshot.py"
  ```
