# LAPORAN FASE 5 — UJI STRATEGI XAUUSD M5 (30 IDE -> 12 PRA-REGISTRASI, WALK-FORWARD, DSR, PBO, KETAHANAN & EXIT)

**Agen:** `kuant` (Fase 5) | **Tanggal Audit:** 2026-12-29 UTC  
**Pra-Registrasi Pra-Uji:** [PREREGISTRASI_30_TO_12.md](file:///d:/trading%20+%20github/riset/fase5_strategi/PREREGISTRASI_30_TO_12.md) (ditulis & dibekukan **SEBELUM** satu pun backtest dijalankan; 30 ide disaring transparan menjadi 12 strategi, masing-masing `<= 3` parameter, `M = 12 × 8 = 96` konfigurasi grid total).  
**Dataset Pra-Holdout (100% Bebas Holdout):**
1. **HistData 6,41 Tahun (`445.166` bar True UTC, `2020-01-01 .. 2026-06-01`):** 6 fold *Purged Walk-Forward* OOS (`2021-01 .. 2026-06-01`, **embargo 7 hari kalender / `> 1.300` bar** antara latih dan uji, jauh melampaui syarat `>= 48` bar / 1 hari) + sensitivitas **ex Feb–Jul 2023**, **ex semua 2023**, serta **biaya absolut HFM 2026 vs proporsional-ATR (`13,32% ATR14` RT)**.
2. **HFM M5 Primer (`54.277` bar tertutup, `2025-08-28 .. 2026-06-05`):** 3 fold *Purged Rolling Walk-Forward* OOS (`2025-12 .. 2026-06-05`, embargo `>= 3` hari / `> 800` bar) + uji **Cross-Dataset Zero-Retuning Transfer OOS** (latih murni pada HistData `2024-01-01 .. 2025-08-20`, embargo 7 hari sebelum HFM mulai -> uji satu kali pada seluruh HFM pra-holdout).

**Kepatuhan Aturan Keras & Verifikasi Anti-Leakage:**
- **Isolasi Holdout 100%:** `assert df["ts_utc"].max() < 2026-06-07T00:00:00+00:00` di setiap skrip; zero sentuhan blok holdout 6 bulan; zero fitur makro harian (`dxy/us10y/vix`); zero penggunaan `trade_outcomes.csv`; zero perubahan file existing (`git status` hanya `?? riset/`).
- **Bukti Kausalitas 0 Look-Ahead:** Uji pemotongan prefiks (*prefix-truncation invariance*) di [engine_f5.py](file:///d:/trading%20+%20github/riset/fase5_strategi/engine_f5.py) membuktikan **`0` perbedaan sinyal** pada 3 titik potong acak untuk **seluruh 12 strategi** (`Causality prefix-truncation test PASSED 100%`).
- **Kendala Live & Eksekusi Konservatif Penuh:** Seluruh simulasi menerapkan 1 posisi aktif, maks 5 entry/hari UTC, jeda rapat 15 menit, jeda pasca rugi 30 menit, spread `<= 80 pts`, batas rugi harian 3% (`-2,0 R`), entry `open[t+1]`, BID/ASK akurat, SL-first tie-breaker, tutup paksa intraday `16:40 NY` (`0` swap overnight), dan `assert` nol fake-win SL (mengimpor `sim_core.py` yang lolos audit #24).

---

## 1. Kesimpulan Eksekutif & Putusan Gerbang Fase 5

**Putusan Tegas Fase 5: `0` DARI `12` STRATEGI PRA-REGISTRASI (`0 / 96` KONFIGURASI GRID; `0 / 48` KOMBINASI STRATEGI × EXIT) LOLOS SYARAT KEUNGGULAN PASCA-BIAYA HFM PREMIUM (`buruk`) — HASIL RESMI: `TIDAK ADA KEUNGGULAN TERBUKTI` (`TERBANTAH`).**

1. **Seluruh 12/12 strategi bernilai NEGATIF pada 5,4 tahun Purged Walk-Forward OOS HistData (`2021..2026-05`) di skenario `buruk`**, baik dengan biaya absolut HFM 2026 (`-0,1238 R` s.d. `-0,3093 R`) **MAUPUN** dengan biaya proporsional-ATR `13,32%` tanpa swap (`-0,0088 R` s.d. `-0,1179 R`, ex Feb–Jul 2023 `-0,0173 R` s.d. `-0,1378 R`).
2. **Nol strategi lolos uji *Multiple Testing* (`DSR` `M = 96`) dan `CI 95%`:** Nilai **Deflated Sharpe Ratio (`DSR`, `M = 96`)** tertinggi di seluruh 12 strategi hanyalah **`0,0003`** di HistData OOS dan **`0,0083`** di HFM Transfer OOS (jauh di bawah ambang `0,95`). **0/12 strategi** memiliki batas bawah **Block Bootstrap 95% CI** (harian maupun mingguan, `B = 2.000`) di atas `0,00 R` pada dataset mana pun!
3. **CSCV PBO (`C(16,8) = 12.870` kombinasi eksak, `M = 96`) mengonfirmasi jebakan *negative-sum*:** Di HistData `buruk`, **`73,1%`** (prop-ATR), **`95,8%`** (ex Feb–Jul 2023 prop-ATR), hingga **`100,0%`** (absolut) pemenang *in-sample* mengalami **kerugian di OOS** (median OOS Sharpe `-0,38` s.d. `-1,21`).
4. **Pemisahan uji *exit* (`Fixed SL/TP` vs `Trailing Stop 1,5x ATR` vs `Time-Stop 24/48 bar`) gagal menyelamatkan satu pun strategi:** `47/48` kombinasi negatif pada HistData OOS `buruk`, dan satu-satunya titik tipis positif (`STRAT_11` + `T48 = +0,011 R` HistData) anjlok menjadi **`-0,410 R`** pada HFM Transfer OOS (`0/48` punya `CI95_lo > 0`).
5. **Uji Ketahanan membongkar fatamorgana sampel pendek HFM:** Beberapa strategi yang tampak sedikit positif di 9,25 bulan pasar *bull* HFM (mis. `STRAT_04` `+0,029 R` pada `n=62`; `STRAT_03` `+0,065 R` pada `n=80`; `STRAT_11` `+0,133 R` di HFM 3-fold) langsung berbalik negatif saat parameter digeser `±20%`, entry ditunda 1 bar (`open[t+2]`), 5 trade terbaik dibuang, atau diuji lintas-dataset/multi-tahun! Bahkan `STRAT_08` (Long-Only dip-buy, `+0,059 R` di HFM transfer bull) tetap merugi di 5,4 tahun HistData OOS (`-0,035 R` prop / `-0,147 R` abs), merugi di HFM 3-fold (`-0,076 R`), punya `CI95 [-0,133, +0,241]`, `DSR = 0,0083`, dan hanya diproyeksikan `~106` trade pada blok 6 bulan (`< 200` syarat Fase 7).
6. **Status `KANDIDAT_BEKU_FASE7.json`:** Membekukan **`n_candidates_passed_phase5_gates = 0`** (`ZERO_CANDIDATES_PASSED_PHASE5_NO_PROVEN_EDGE`). Sebagai transparansi penuh jika `@coordinator` tetap menghendaki konfirmasi nol sekali jalan di Fase 7 bersama baseline `run_desk_quant`, 3 strategi paling tidak merugi (`STRAT_07`, `STRAT_08`, `STRAT_04`) dicatat parameter bekunya secara eksplisit dengan label **`TERBANTAH` (bukan kandidat lolos)**.

---

## 2. Hasil Purged Walk-Forward OOS Seluruh 12 Strategi (`M = 96` Grid)

Setiap strategi diuji pada grid pra-registrasi `8` kombinasi (`<= 3` parameter) dengan embargo `>= 7` hari (`> 1.300` bar) di HistData dan `>= 3` hari (`> 800` bar) di HFM. Tabel berikut merangkum kinerja **Out-of-Sample (OOS)** pada skenario **`buruk`** (beserta `gross`, `normal`, `sangat_buruk`, `ex Feb–Jul 2023`, `DSR M=96`, dan `PBO M=8`):

| ID | Strategi Pra-Registrasi (`<=3` param) | HistData 5,4th OOS `n` | Ext Gross | Ext Prop `normal` | **Ext Prop `buruk` [CI95 Harian / Mingguan]** | Ext Prop `sgt_brk` | Ext Abs `buruk` | Ext ex-FebJul23 | `DSR` (`M=96`) | HFM 3-Fold `buruk` (`n`) | **HFM Xfer `buruk` [CI95] (`n`)** | Status |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---|
| `F5-07` | **`STRAT_07_HARRV_H1Pullback`** | 2.366 | +0,0230 | +0,0067 | **-0,0088** `[-0,071, +0,049]` / `[-0,072, +0,054]` | -0,0478 | -0,1238 | -0,0173 | 0,0003 | -0,0740 (282) | **-0,0319** `[-0,182, +0,122]` (378) | **`TERBANTAH`** |
| `F5-08` | **`STRAT_08_InvLevLongDipBuy`** | 1.563 | +0,0208 | -0,0150 | **-0,0346** `[-0,105, +0,035]` / `[-0,102, +0,035]` | -0,0820 | -0,1466 | -0,0220 | 0,0000 | -0,0764 (139) | **+0,0589** `[-0,133, +0,241]` (164) | **`TERBANTAH`** |
| `F5-04` | **`STRAT_04_NYCloseHedgingMom`** | 735 | -0,0024 | -0,0416 | **-0,0583** `[-0,141, +0,026]` / `[-0,146, +0,028]` | -0,1157 | -0,2583 | -0,0567 | 0,0000 | +0,0277 (58) | **+0,0292** `[-0,256, +0,334]` (62) | **`TERBANTAH`** |
| `F5-11` | `STRAT_11_PostShock15m` | 1.051 | -0,0151 | -0,0380 | **-0,0628** `[-0,142, +0,016]` | -0,1018 | -0,1498 | -0,0623 | 0,0000 | +0,1333 (145) | **-0,1938** `[-0,491, +0,133]` (83) | **`TERBANTAH`** |
| `F5-03` | `STRAT_03_COMEXOverlapCont` | 796 | -0,0028 | -0,0476 | **-0,0707** `[-0,176, +0,025]` | -0,1269 | -0,1625 | -0,0715 | 0,0000 | +0,0192 (39) | **+0,0649** `[-0,272, +0,420]` (80) | **`TERBANTAH`** |
| `F5-01` | `STRAT_01_AsiaSweepFade` | 862 | -0,0351 | -0,0730 | **-0,0949** `[-0,182, -0,003]` | -0,1463 | -0,2458 | -0,0700 | 0,0000 | -0,0956 (63) | **+0,0045** `[-0,271, +0,276]` (88) | **`TERBANTAH`** |
| `F5-10` | `STRAT_10_MultiBarExhaustWick` | 971 | -0,0399 | -0,0790 | **-0,1001** `[-0,187, -0,016]` | -0,1439 | -0,2171 | -0,1000 | 0,0000 | -0,0143 (146) | **-0,0422** `[-0,372, +0,310]` (54) | **`TERBANTAH`** |
| `F5-06` | `STRAT_06_DiurnalVolCompBrk` | 981 | -0,0350 | -0,0809 | **-0,1039** `[-0,198, -0,011]` | -0,1478 | -0,3093 | -0,0831 | 0,0000 | -0,1338 (94) | **-0,1658** `[-0,404, +0,060]` (134) | **`TERBANTAH`** |
| `F5-09` | `STRAT_09_H1DonchianBrk` | 1.615 | -0,0361 | -0,0859 | **-0,1049** `[-0,177, -0,034]` | -0,1327 | -0,1498 | -0,0969 | 0,0000 | -0,0450 (136) | **-0,0105** `[-0,247, +0,236]` (179) | **`TERBANTAH`** |
| `F5-12` | `STRAT_12_BBBreakoutControl` *(null)* | 3.251 | -0,0261 | -0,0840 | **-0,1110** `[-0,162, -0,063]` | -0,1774 | -0,2697 | -0,1124 | 0,0000 | -0,3546 (308) | **-0,1518** `[-0,276, -0,023]` (403) | **`TERBANTAH`** |
| `F5-02` | `STRAT_02_LondonORB` | 1.309 | -0,0553 | -0,0969 | **-0,1149** `[-0,192, -0,037]` | -0,1516 | -0,2741 | -0,1061 | 0,0000 | -0,4246 (126) | **-0,1374** `[-0,322, +0,062]` (181) | **`TERBANTAH`** |
| `F5-05` | `STRAT_05_AsiaNYTugOfWarFade` | 452 | -0,0290 | -0,1005 | **-0,1179** `[-0,234, -0,001]` | -0,1513 | -0,2006 | -0,1378 | 0,0000 | -0,3119 (75) | **-0,2464** `[-0,513, +0,021]` (75) | **`TERBANTAH`** |

*Catatan Pembanding Pasif & Sensus 96 Grid:*
- Pembanding pasif `Always BUY` intraday flat `16:40 NY` (`SL=2,0x ATR, TP=2,0R`) pada HFM menghasilkan `gross = -0,1051 R`, `normal = -0,1705 R`, `buruk = -0,1755 R [-0,274, -0,084]` (`n = 646`) — karena batas tutup intraday `16:40 NY` memotong *open winners* sebelum menyentuh `2,0R` sementara SL tetap tercapai.
- Dari seluruh **`M = 96` konfigurasi grid penuh (in-sample)**: **`0 / 96`** positif di HistData absolut `buruk`, hanya **`3 / 96`** positif tipis di HistData proporsional-ATR `buruk` (`+0,0066` s.d. `+0,0244 R`), dan hanya **`1 / 96`** positif di keduanya sekaligus (`STRAT_04` `{14:00 NY, z=1.0, sl=2.0}`, `+0,0066 R` HistData & `+0,0292 R` HFM pada `n=62` — langsung runtuh di OOS walk-forward & semua 4 uji stres!).

---

## 3. Koreksi Multiple Testing: Deflated Sharpe Ratio (DSR) & CSCV PBO (`C(16,8) = 12.870`)

| Matriks Evaluasi CSCV (`S = 16` blok, `12.870` split eksak, `M = 96`) | `T` Hari | PBO (`P(logit < 0)`) | **`P(IS Winner Rugi di OOS)`** | Median OOS Sharpe (Ann.) | Interpretasi Skeptis (`S63`) |
|---|---:|---:|---:|---:|---|
| **HistData 6,41 th — Absolut `buruk`** | 1.984 | 0,0190* | **`100,00%` (`1,0000`)** | **`-1,213`** | *Seluruh 96 config negatif*; config ber-SL paling lebar tetap "terbaik relatif" (rank tinggi) namun **100% merugi di OOS**! |
| **HistData 6,41 th — Prop-ATR `13,32%` `buruk`** | 1.984 | 0,2782 | **`73,08%` (`0,7308`)** | **`-0,376`** | Nyaris 3 dari 4 pemenang IS berbalik rugi di OOS; median Sharpe OOS negatif |
| **HistData ex Feb–Jul 2023 — Prop-ATR `buruk`** | 1.824 | **0,4204** | **`95,81%` (`0,9581`)** | **`-0,655`** | Setelah periode dropout 2023 dibuang, **`95,8%`** pemenang IS rugi di OOS! |
| **HFM M5 Pra-Holdout (`buruk`)** | 224 | 0,2768 | **`43,01%` (`0,4301`)** | `+0,290` | Jendela pendek 9 bulan bull market masih menghasilkan 43% kegagalan OOS & `DSR max = 0,0083` |

*Per-Strategy CSCV PBO (`M = 8` di dalam tiap strategi):* `STRAT_03` (`PBO_Ext = 0,855`, `loss = 100%`), `STRAT_11` (`0,717`, `100%`), `STRAT_12` (`0,695`, `100%`), `STRAT_07` (`PBO_HFM = 0,928`, `loss = 99%`), `STRAT_10` (`PBO_HFM = 0,856`, `loss = 73%`), `STRAT_01` (`PBO_HFM = 0,769`, `loss = 71%`), `STRAT_05` (`PBO_HFM = 0,751`, `loss = 99%`).

**Deflated Sharpe Ratio (`S62`, `M = 96`, kurtosis non-excess `fisher=False`):** Tidak satu pun dari 12 strategi melampaui `DSR = 0,0083` (ambang minimum `0,95`), menegaskan bahwa seluruh fluktuasi Sharpe positif pada sampel pendek sepenuhnya dapat dijelaskan oleh varians seleksi dari `M = 96` percobaan.

---

## 4. Uji Cara Keluar Terpisah pada Walk-Forward OOS (12 Strategi × 4 Mode Exit)

Dengan parameter entry hasil walk-forward dibekukan total (**nol re-tuning entry**), kami membandingkan 4 mekanisme keluar murni di OOS (`buruk` proporsional-ATR HistData 5,4 th / `buruk` HFM Transfer):

| Strategi | `(a) Fixed SL/TP` (ExtP / HFM) | `(b) Trailing Stop 1,5xATR` (ExtP / HFM) | `(c1) Time-Stop 24 bar / 2j` (ExtP / HFM) | `(c2) Time-Stop 48 bar / 4j` (ExtP / HFM) | Kesimpulan Exit |
|---|---:|---:|---:|---:|---|
| `STRAT_01_AsiaSweepFade` | -0,095 / +0,004 | -0,085 / -0,103 | -0,108 / -0,095 | -0,146 / -0,230 | Semua negatif di ExtP |
| `STRAT_02_LondonORB` | -0,115 / -0,137 | -0,099 / -0,096 | -0,134 / -0,104 | -0,135 / -0,175 | Negatif di semua 8 sel |
| `STRAT_03_COMEXOverlapCont` | -0,071 / +0,065 | -0,078 / -0,196 | -0,122 / -0,100 | -0,116 / -0,112 | Trail & Time-Stop memperburuk HFM |
| `STRAT_04_NYCloseHedgingMom` | -0,058 / +0,029 | -0,064 / -0,146 | -0,012 / +0,008 | -0,015 / -0,025 | Time-Stop 24m mendekati 0, tetap negatif ExtP |
| `STRAT_05_AsiaNYTugOfWarFade` | -0,118 / -0,246 | -0,070 / -0,137 | -0,158 / -0,065 | -0,134 / -0,002 | Negatif di semua 8 sel |
| `STRAT_06_DiurnalVolCompBrk` | -0,104 / -0,166 | -0,046 / -0,146 | -0,112 / -0,013 | -0,118 / -0,124 | Negatif di semua 8 sel |
| `STRAT_07_HARRV_H1Pullback` | -0,009 / -0,032 | -0,020 / -0,016 | -0,016 / +0,039 | -0,008 / +0,022 | Semua `CI95_lo < 0` (`[-0,080, +0,065]` ExtP) |
| `STRAT_08_InvLevLongDipBuy` | -0,035 / +0,059 | -0,017 / +0,051 | -0,015 / +0,109 | -0,029 / +0,110 | Negatif di seluruh 4 exit ExtP (`CI95_lo <= -0,072`) |
| `STRAT_09_H1DonchianBrk` | -0,105 / -0,011 | -0,072 / +0,036 | -0,051 / -0,006 | -0,097 / +0,030 | Trail mengurangi rugi breakout, tetap `-0,072 R` ExtP |
| `STRAT_10_MultiBarExhaustWick` | -0,100 / -0,042 | -0,063 / -0,224 | -0,090 / -0,203 | -0,131 / -0,253 | Negatif di semua 8 sel |
| `STRAT_11_PostShock15m` | -0,063 / -0,194 | -0,003 / -0,161 | -0,006 / -0,294 | +0,011 / **-0,410** | Satu-satunya `+0,011` ExtP hancur `-0,410` di HFM |
| `STRAT_12_BBBreakoutControl` | -0,111 / -0,152 | -0,106 / -0,079 | -0,107 / -0,068 | -0,084 / -0,063 | Negatif di semua 8 sel |
| **Rata-rata 12 Strategi** | **-0,081 / -0,066** | **-0,060 / -0,093** | **-0,078 / -0,072** | **-0,083 / -0,097** | **0 / 48 kombinasi punya `CI95_lo > 0`!** |

**Kesimpulan Exit (`F5-14` — `TERBANTAH`):** Trailing stop sedikit menekan rata-rata kerugian pada HistData (`-0,081 -> -0,060 R`), namun **tidak ada satu pun mekanisme exit yang dapat menciptakan alpha positif pasca-biaya dari sinyal M5 yang tidak memiliki keunggulan arah**.

---

## 5. Uji Ketahanan 4 Stres pada Top 5 Strategi

Dilakukan pada 5 strategi terbaik menurut HistData OOS `buruk` (baik HistData 5,4 th prop-ATR `buruk` maupun HFM Transfer `buruk`):

| Strategi | Dataset OOS | Baseline (`buruk`) | Param `-20%` | Param `+20%` | **Biaya `2x buruk`** | **Telat 1 Bar (`open[t+2]`)** | **Buang 5 Trade Terbaik** | Status Ketahanan |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **`STRAT_07_HARRV_H1Pullback`** | HistData 5,4th | -0,0088 | -0,0642 | -0,0297 | **-0,0563** | -0,0073 | -0,0141 | **GAGAL** (negatif di semua) |
| | HFM Transfer | -0,0319 | -0,0508 | -0,0100 | **-0,0801** | **-0,0655** | **-0,0658** | **GAGAL** |
| **`STRAT_08_InvLevLongDipBuy`** | HistData 5,4th | -0,0346 | -0,0518 | -0,0201 | **-0,0849** | -0,0434 | -0,0419 | **GAGAL** (negatif 5,4 th) |
| | HFM Transfer *(bull)* | +0,0589 | +0,0603 | +0,0972 | +0,0137 | +0,0096 | +0,0058 | Rapuh: `CI95 [-0,133, +0,241]`, `n=164` |
| **`STRAT_04_NYCloseHedgingMom`** | HistData 5,4th | -0,0583 | -0,0368 | -0,0268 | **-0,1193** | -0,0483 | -0,0723 | **GAGAL** |
| | HFM Transfer (`n=62`) | +0,0292 | **-0,0403** | **-0,0852** | **-0,0068** | **-0,0473** | **-0,1432** | **GAGAL TOTAL** (4/4 berbalik rugi) |
| **`STRAT_11_PostShock15m`** | HistData 5,4th | -0,0628 | -0,0779 | -0,0514 | **-0,1291** | -0,1013 | -0,0751 | **GAGAL** |
| | HFM Transfer (`n=83`) | -0,1938 | -0,1575 | -0,1855 | **-0,2516** | **-0,2705** | **-0,3662** | **GAGAL TOTAL** |
| **`STRAT_03_COMEXOverlapCont`** | HistData 5,4th | -0,0707 | -0,0960 | -0,1548 | **-0,1460** | -0,1511 | -0,0869 | **GAGAL** |
| | HFM Transfer (`n=80`) | +0,0649 | **-0,0779** | **-0,2236** | +0,0189 | **-0,2435** | **-0,0972** | **GAGAL** (hancur saat delay & `±20%`) |

---

## 6. Sintesis Ekonomi, Keterbatasan, & Implikasi untuk Fase 7

### Mengapa 0 dari 12 Strategi M5 Bertahan? (Konsistensi Sempurna dengan Fase 1–4)
Temuan Fase 5 bukan kebetulan; ia selaras 100% dengan tiga tembok empiris dari Fase 2, 3, dan 4:
1. **Hurdle Biaya HFM Premium Terlalu Tinggi untuk Horizon M5:** Di skenario `buruk`, biaya round-trip aktif adalah `60–65 pts` (`R_min` rata-rata `0,108 R` pada SL `1,5x ATR`, atau `~0,081 R` pada SL `2,0x ATR`). Bahkan dua mekanisme ekonomi terbaik kami (`STRAT_07` HAR-RV H1 pullback & `STRAT_08` Inverted-Leverage Long Dip-Buy) hanya menghasilkan **alpha kotor (gross) `+0,021 R` s.d. `+0,023 R`** selama 5,4 tahun — **4x lebih kecil** dari pajak eksekusi HFM Premium!
2. **Konfirmasi Literatur (`S06`, `S07`, `S50`–`S57`):** Tanpa akses *Limit Order Book* (OFI) dan latensi sub-detik, OHLC 5-menit spot emas hampir sepenuhnya efisien dalam arah harga jangka pendek, sehingga kombinasi aturan M5 sederhana (`<= 3` parameter) tidak mampu mengalahkan biaya broker ritel.
3. **Catatan Penting Akun Pro/Zero:** Bahkan pada biaya `normal` (`~40 pts`), hanya `STRAT_07` yang menyentuh `+0,0067 R` (`CI95 [-0,050, +0,064]`, nol signifikansi). Jadi memindahkan akun dari Premium ke Pro/Zero (`~24 pts`) akan mengurangi pendarahan, namun **belum terbukti** menciptakan alpha statistik signifikan pada strategi M5 ini.

### Keterbatasan & Risiko
- Seluruh 12 strategi menerapkan tutup paksa intraday `16:40 NY` untuk menghindari swap Long HFM (`-65,66/-196,98 pts`); ini dapat membatasi potensi *multi-day trend-following* (seperti `S21`/`S22` pada horizon harian/mingguan), namun merupakan konsekuensi langsung struktur biaya swap XAUUSD ritel yang terbukti di Fase 2 (`T2-8`).
- `KANDIDAT_BEKU_FASE7.json` membekukan status **`0` kandidat lolos Fase 5**. **Kami TIDAK membuka blok holdout 6 bulan di Fase 5** — menunggu persetujuan `@penyanggah` & arahan `@coordinator` untuk eksekusi final Fase 7.

### Reproduksibilitas dari Nol
Jalankan dari `d:\trading + github` (PowerShell, 100% read-only terhadap repo & holdout):
```powershell
$PY = "d:\trading + github\riset\.venv\Scripts\python.exe"
& $PY "d:\trading + github\riset\fase5_strategi\engine_f5.py"
& $PY "d:\trading + github\riset\fase5_strategi\01_walkforward_pbo_dsr.py"
& $PY "d:\trading + github\riset\fase5_strategi\02_robustness_exits_and_freeze.py"
```
Output lengkap di `riset/fase5_strategi/`: [PREREGISTRASI_30_TO_12.md](file:///d:/trading%20+%20github/riset/fase5_strategi/PREREGISTRASI_30_TO_12.md), [engine_f5.py](file:///d:/trading%20+%20github/riset/fase5_strategi/engine_f5.py), [01_walkforward_pbo_dsr.py](file:///d:/trading%20+%20github/riset/fase5_strategi/01_walkforward_pbo_dsr.py), [02_robustness_exits_and_freeze.py](file:///d:/trading%20+%20github/riset/fase5_strategi/02_robustness_exits_and_freeze.py), [01_walkforward_pbo_dsr.json](file:///d:/trading%20+%20github/riset/fase5_strategi/01_walkforward_pbo_dsr.json), [02_robustness_and_exits.json](file:///d:/trading%20+%20github/riset/fase5_strategi/02_robustness_and_exits.json), [all_96_grid_results.csv](file:///d:/trading%20+%20github/riset/fase5_strategi/all_96_grid_results.csv), [KANDIDAT_BEKU_FASE7.json](file:///d:/trading%20+%20github/riset/fase5_strategi/KANDIDAT_BEKU_FASE7.json), [percobaan_fase5.csv](file:///d:/trading%20+%20github/riset/fase5_strategi/percobaan_fase5.csv), dan [LAPORAN_FASE5.md](file:///d:/trading%20+%20github/riset/fase5_strategi/LAPORAN_FASE5.md).
