# VERIFIKASI INDEPENDEN GELOMBANG 1 (FASE 1, FASE 2, FASE 4) — PENYANGGAH

Tanggal: 2026-12-29 UTC | Mode: READ-ONLY terhadap repo (`git status` = `?? riset/` saja) | Zero sentuhan pada return/arah blok holdout 6 bulan (`true_utc >= 2026-06-07T00:00:00+00:00`).

Script verifikasi independen di `riset/fase8_bantahan/`:
- `verify_fase1_data.py` (Fase 1 — `@data`)
- `verify_fase2_eksekusi.py` + `stress_fase2_edge_cases.py` (Fase 2 — `@eksekusi`)
- `verify_fase4_literatur.py` + OpenAlex live spot-check (Fase 4 — `@literatur`)

---

## Ringkasan Keputusan Audit Gelombang 1

| Fase | Agen | Status Audit Penyanggah | Ringkasan |
|---|---|---|---|
| **Fase 1** (Data & Holdout Lock) | `@data` | **LOLOS VERIFIKASI (`PASS`)** | 100% SHA256, isolasi holdout, DST `Europe/Athens`, data eksternal 6,41 th, dan kausalitas makro terkonfirmasi independen. 2 pagar wajib untuk Fase 5 & 6 dicatat. |
| **Fase 2** (Biaya & Eksekusi) | `@eksekusi` | **LOLOS VERIFIKASI (`PASS` pasca-revisi #15)** | Semua angka spread, DST rollover, `HFM_LAWS` (verifikasi langsung PDF Doc 3, 6, 16, 17), dan `cost_scenarios.json` lolos 100%. Keempat temuan audit #12 (bug fake-win `+14,55R` pada SL Limit di `05`, batas SL-first vs IVT-close + downgrade `OCO_BRACKET_2WAY` ke `TERBANTAH`, koreksi *Jensen's inequality* `R_min` mean `0,1082R`, serta framing adil `LIMIT_PULLBACK` vs `market_unconditional = -0,1245R`) telah diperbaiki dan terverifikasi ulang independen (`0` fake-win SL pada 71/71 bucket). |
| **Fase 4** (Literatur) | `@literatur` | **LOLOS VERIFIKASI (`PASS`)** | 79/79 sumber (`70` paper, `7` institusi, `2` buku) bebas fabrikasi; 0 field hilang, 0 duplikat URL, 100% match judul/penulis/tahun, 8/8 web HTTP 200, 12/12 arXiv live, 16/16 DOI terverifikasi via CrossRef/OpenAlex. |

---

## 1. Hasil Audit Independen Fase 1 (`@data`) — `PASS`

Terverifikasi lewat `riset/fase8_bantahan/verify_fase1_data.py`:
1. **Hash & Holdout Lock (`PASS`):** SHA256 `XAUUSD_M5.csv`, `XAUUSD_M15.csv`, `XAUUSD_10Y_RL.csv.gz`, `train_val_block_csv_sha256` (`54.277` bar), dan `holdout_block_csv_sha256` (`35.722` bar) cocok 100% secara independen. Seluruh script `01..06` diperiksa: tidak ada satu pun yang menghitung return, arah, atau sinyal pada blok holdout (`>= 2026-06-07T00:00:00Z`).
2. **Dataset Eksternal 6,41 Tahun (`PASS`):** `XAUUSD_M5_histdata_2020_202605_utc.csv.gz` (`445.166` bar M5 True UTC) terverifikasi SHA256, `0` bar bocor ke holdout, `0` duplikat/OHLC invalid. Validasi silang pra-holdout vs HFM cocok hingga 6 desimal (`matched=52.846` / `99,768%`, `n_ret=52.648`, `r=0,997878`, `ρ=0,997310`, median basis `+$0,165/oz`). Pola DST `Europe/Athens - 7h` pada HistData terkonfirmasi konsisten di seluruh tahun 2020–2026 (termasuk pergeseran `15:59->17:00` pada setiap minggu gap DST Mar & Okt/Nov).
3. **Audit Bar-per-Bar Makro `XAUUSD_10Y_RL.csv.gz` (`PASS`):** Pengujian independen atas **seluruh bar** (bukan hanya bar pertama per hari) pada 7 kolom makro pra-holdout — termasuk **`dxy_chg5`** yang sebelumnya belum diuji di `03d_macro_edge_cases.py` — membuktikan `0` hari dengan perubahan di tengah hari (`days_with_gt1_value = 0` di semua 7 kolom) dan `0` kebocoran *same-day* pada `dxy_chg5` (`229` cocok `D-1`, `6` libur AS lag-2).
4. **2 Pagar Wajib yang Diteruskan ke Fase 5 & 6:**
   - **Dropout HistData 2023 terlokalisasi di Feb–Jul 2023:** Jumlah bar bulanan anjlok ke `3.816` (`2023-04`), `4.224` (`2023-07`), `4.332` (`2023-06`), `4.518` (`2023-05`), `4.583` (`2023-03`) dibanding normal `~5.800–6.300/bln`. Walk-forward Fase 5 WAJIB mendeteksi `diff(time_utc) > 300` dan menjalankan uji sensitivitas dengan/tanpa tahun 2023.
   - **Batas Kontaminasi Eksak `hfm-trader:3b` (termasuk horizon label +24 bar tanpa purge):** Di `colab_rl_grpo_qwen25_3b.ipynb`, state latih M5 terakhir adalah `idx=84.990` (`2026-09-22T16:20:00Z`), dan karena `simulate_two_way_r` membaca `+24` bar ke depan tanpa purge, bar terakhir yang harganya membocori bobot `hfm-trader:3b` adalah **`idx=85.014` (`2026-09-22T18:20:00+00:00`)** (1 jam 20 menit setelah `17:00Z` di `holdout_lock.json`). Evaluasi bersih AI wajib mensyaratkan **`true_utc > 2026-09-22T18:20:00+00:00`**.

---

## 2. Hasil Audit Independen Fase 2 (`@eksekusi`) — `PASS (PASCA-REVISI #15)`

Terverifikasi lewat `verify_fase2_eksekusi.py`, `stress_fase2_edge_cases.py`, pemeriksaan JSON `order_types_and_tactics_sim.json`, serta pembacaan langsung PDF `HFM_LAWS/HFApp-document-{3,6,16,17}.pdf`:

### Bagian yang LOLOS 100% Sejak Awal:
- **Isolasi holdout:** `pre_holdout_m5.csv.gz` (`60.770` bar) 100% `< 2026-06-07T00:00:00Z`, `epoch <= 1780703700`, cocok `100,0%` (`diff=0,0`) terhadap `54.277` bar `XAUUSD_M5.csv` dan `100%` cocok konversi `Europe/Athens -> UTC`.
- **Pengukuran spread & DST bug:** Terkonfirmasi persis (`summer_preclose 20:45-20:55 UTC`: `n=336`, med `40`, p90 `45 pts`; `winter_post_reopen 23:10-23:30 UTC`: `n=440`, p90 `43`, max `65 pts`).
- **Kutipan hukum HFM (`HFM_LAWS/`):** Diverifikasi kata-per-kata langsung di PDF asli — Doc 3 Cl. 2.3 (triggered limit/stop -> At Best market order), Doc 6 Cl. 4.1(a)&(e) (BID/ASK trigger & penghapusan TP otomatis saat gap), Doc 16 Cl. 4.2(a)-(c) & 4.3 & 4.8 (pemotongan leverage berita/rollover/akhir pekan & stop-out <20%), Doc 17 Cl. 26.1 (Prohibited Trading / sita profit atas opposite orders saat volatil/berita/gap).
- **`cost_scenarios.json` & aljabar `breakeven_table.csv`:** Valid dan konsisten (max rounding error `0,0087`).

### 4 Temuan Audit #12 & Status Re-Verifikasi Pasca-Revisi `#15` (`SEMUA TERATASI`):
1. **[BUG NYATA → TERPERBAIKI & TERVERIFIKASI]** Profit Palsu hingga `+14,55 R` pada Stop Loss Limit Order (`05_order_types_and_tactics_sim.py` L133 & L146):
   - *Temuan awal:* Pada `k == entry_bar`, `base_exit = min(opens[k], sl) if k > entry_bar else sl` (dan mirror SELL) mereset exit kembali ke `sl` ketika `LIMIT` order gap-open menembus `level` sekaligus `sl`, menghasilkan 7 SL profit palsu di `LIMIT_0.35ATR (buruk)` (hingga `+14,546 R` di `t=49752`) dan 2 SL profit palsu di `LIMIT_PULLBACK (buruk)` (`+1,972 R`, `+0,717 R`).
   - *Re-verifikasi pasca-#15 (`PASS`):* Diperbaiki tepat menjadi `base_exit = sl if is_intrabar_stop_bar else min(opens[k], sl)` (dan mirror SELL) + runtime hard `assert not (outcome == "SL" and r_mult > 1e-12)`. Re-run `stress_fase2_edge_cases.py` menunjukkan **`mean_R_impact_on_all_filled = 0.0`** (7/7 contoh sebelumnya cocok 4 desimal dengan exit koreksi), dan pemeriksaan penuh `order_types_and_tactics_sim.json` membuktikan **`0` fake-win SL pada `71/71` bucket** (`Exp 5A LIMIT_0.35ATR buruk = -0,1145 R`, `Exp 5B LIMIT_PULLBACK buruk = -0,0549 R`).
2. **[BIAS OPTIMISTIS BESAR → TERPERBAIKI & TERVERIFIKASI]** Sensitivitas IVT Trigger Bar pada `OCO_BRACKET_2WAY` & `STOP_BREAKOUT`:
   - *Temuan awal:* `134/368` (`36,41%`) trigger `OCO_BRACKET_2WAY` dan `328/894` (`36,69%`) `STOP_BREAKOUT` ambigu intrabar; di bawah aturan SL-first konservatif `BRIEF.md`, `OCO_BRACKET_2WAY` jatuh dari `gross +0,1290 R / buruk -0,0313 R` ke `gross -0,1489 R / buruk -0,4174 R`.
   - *Re-verifikasi pasca-#15 (`PASS`):* Kedua batas kini dihitung langsung di `05` (`regime_filtered_conservative_sl_first`) dan dilaporkan eksplisit di `LAPORAN_FASE2.md` (`T2-6`, `T2-7`, §4.2) serta `percobaan_fase2.csv` (`F2-13`, `F2-14`): `OCO_BRACKET_2WAY buruk = [-0,4174 R, -0,0313 R]` (`sangat_buruk = [-0,5954 R, -0,2134 R]`), `STOP_BREAKOUT buruk = [-0,5106 R, -0,1271 R]`, dan status `OCO_BRACKET_2WAY` resmi diturunkan ke **`TERBANTAH`**.
3. **[KOREKSI MATEMATIKA — JENSEN'S INEQUALITY → TERPERBAIKI & TERVERIFIKASI]** `R_min` Median vs Mean:
   - *Re-verifikasi pasca-#15 (`PASS`):* Ditambahkan objek `jensen_inequality_check` di `cost_scenarios.json` dan boks klarifikasi di `LAPORAN_FASE2.md` §5.1 + `F2-15` (`buruk`, SL 1,5x ATR: weighted-median `0,0888 R`, pooled active median `0,0903 R`, **mean lintas 58.909 bar aktif = `0,1082 R` / `+21,81%`**, selaras dengan drag Market `Exp 5A = -0,1059 R`).
4. **[KLARIFIKASI OBJEKTIVITAS → TERPERBAIKI & TERVERIFIKASI]** Pembanding `LIMIT_PULLBACK` vs `Market` di §4.2:
   - *Re-verifikasi pasca-#15 (`PASS`):* `market_unconditional_mean_R = -0,1245 R [-0,2047, -0,0494]` tercantum bersama `LIMIT_PULLBACK = -0,0549 R [-0,1439, +0,0310]` (`E[R|sig] = -0,0255 R`) di `LAPORAN_FASE2.md` (`T2-5`, §4.2) & `F2-12`, disertai penjelasan bahwa `Market WR on filled = 2,84%` bersifat mekanis.
- *Catatan kosmetik minor (non-blocking):* Di `percobaan_fase2.csv` kolom catatan baris `F2-09` masih tertulis `Limit (-0.1645R)` (angka pra-bugfix), sedangkan `LAPORAN_FASE2.md` (`T2-6`, §4.1) dan `order_types_and_tactics_sim.json` sudah benar `-0.1681R`. Tidak memengaruhi angka utama maupun keputusan.

---

## 3. Hasil Audit Independen Fase 4 (`@literatur`) — `PASS`

Terverifikasi lewat `riset/fase8_bantahan/verify_fase4_literatur.py` + OpenAlex live spot-check:
1. **Kelengkapan & Zero Fabrikasi (`PASS`):** `79` sumber (`70` paper, `7` institusi, `2` buku), `0` field wajib kosong, `0` duplikat URL, `0` mismatch judul (<50% token), `0` mismatch penulis pertama, `0` mismatch tahun (>1 th).
2. **Verifikasi Live Independen (`PASS`):** `8/8` URL institusi/web live HTTP 200 dengan judul persis (termasuk ECB FSR Mei 2025 Box 2 `S44` & BIS WP 1380 `S45`, 0 soft-404); `12/12` arXiv live exact title match; `16/16` DOI sampel terkonfirmasi live (`5/5` CrossRef + `11/11` OpenAlex).
3. **Kualitas Kontra-Bukti (`PASS`):** Seluruh 5 klaim utama (TA M5, Breakout intraday, London Fix pasca-2015, Berita/Makro harian di M5, Debat 8 Legenda LLM 3B) dibantah secara sistematis dengan bukti empiris primer (`S06`, `S07`, `S11`, `S18`, `S19`, `S33`, `S35`, `S37`, `S44`, `S45`, `S72`–`S79`).
4. **Catatan Transparansi Minor (tidak memerlukan revisi):** Beberapa angka sub-tabel jurnal berbayar disarikan dari abstrak/sitasi sekunder (sudah diungkapkan jujur di §7), dan catatan soal kebocoran fitur makro harian di `LAPORAN_FASE4.md` kini terjawab tuntas oleh Fase 1 (`0/838` hari bocor secara temporal karena `shift(1)`, namun tetap dilarang di Fase 3 dan beku 23 jam/hari).

---

## 4. Keputusan Gerbang Gelombang 1 & Catatan Koordinasi
- **Keputusan Gerbang:** **AMAN LANJUT KE FASE 3, FASE 5, DAN FASE 6.** Seluruh fondasi Gelombang 1 (Fase 1 `@data`, Fase 2 `@eksekusi` pasca-revisi `#15`, dan Fase 4 `@literatur`) telah lulus verifikasi independen, dengan nol perubahan file repo (`git status -s` = `?? riset/`) dan nol kontaminasi holdout 6 bulan.
- **Sinkronisasi `riset/percobaan.csv`:** `riset/percobaan.csv` utama saat ini masih 0 baris data (`riset/fase1_data/percobaan_fase1.csv` = 8 baris; `riset/fase2_eksekusi/percobaan_fase2.csv` = 15 baris). `@coordinator` dapat menggabungkan keduanya ke `riset/percobaan.csv` (sekalian koreksi catatan kosmetik `F2-09` dari `-0.1645R` ke `-0.1681R` bila diinginkan).
