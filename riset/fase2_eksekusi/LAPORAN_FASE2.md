# LAPORAN FASE 2 — BIAYA, MIKROSTRUKTUR & EKSEKUSI HFM (XAUUSD M5)

**Agen:** `eksekusi` | **Tanggal Audit:** 2026-12-29 UTC  
**Periode Data Empiris (Pra-Holdout):** `2025-07-27 22:45 UTC` s.d. `2026-06-05 20:55 UTC` (`n = 60.770` bar M5; cross-check multi-tahun M15 `2022-09-28` s.d. `2026-06-05`, `n = 86.681` bar)  
**Kepatuhan Holdout Lock:** **100% Patuh** — seluruh skrip mengimpor dan menegaskan `true_utc < 2026-06-07T00:00:00+00:00` (`raw_server_epoch <= 1780703700`) dari [holdout_lock.json](file:///d:/trading%20+%20github/riset/fase1_data/holdout_lock.json) (`SHA256 31ada2ae...`). Tidak ada satu pun bar holdout (termasuk tick MT5 `>= 2026-07-03` dan M1 `>= 2026-09-16`) yang disentuh.

---

## Ringkasan Eksekutif & Status Temuan

Biaya eksekusi riil akun HFM Premium pada XAUUSD M5 **bukan gesekan kecil** — ia adalah pajak struktural sebesar **8,6%–23,0% dari ATR(14) M5** di sesi aktif (meningkat menjadi **12,8%–34,3% ATR** pada rezim volatilitas rendah p25, dan **50,6%–65,0% ATR** jika posisi Long terbawa melewati triple-swap Rabu). Tanpa sinyal ber-alpha tinggi yang tahan di skenario **Buruk** (`60–65 pts` round-trip aktif), setiap strategi M5 ber-SL ketat (`0,85x–1,3x ATR`) hampir pasti tergerus habis oleh spread, slippage, dan swap.

| ID | Temuan Utama | Status | Sampel (`n`) | Bukti Kunci & Implikasi |
| :--- | :--- | :--- | :--- | :--- |
| **T2-1** | `MqlRates.spread` MT5 adalah **spread minimum per bar**, bukan median/rata-rata, sehingga **menyembunyikan pelebaran spread berita & tick**. | **`TERBUKTI`** | `20.253` bar M15; `5.059` bar H1; `25` event makro | `100,0%` bar M15 tepat sama dengan `min(3 bar M5)` & `100,0%` H1 = `min(12 bar M5)`. Saat NFP range meledak `$64,90`, bar-min spread M5 tetap tercatat `34 pts`. Backtest memakai raw bar spread **terlalu optimistis**. |
| **T2-2** | Waktu server MT5 HFM mengikuti **EU DST (`Europe/Athens`: EET +2 / EEST +3)** dan filter rollover `tactics_rl.py` (`21:45–23:09 UTC`) **bocor akibat bug DST**. | **`TERBUKTI`** | `60.770` bar M5; `8` hari transisi DST; `336+440` bar rollover | Break CME menjadi 120 menit pada minggu mismatch DST US-EU (`2025-10-29`, Mar 2026). Filter bot melewatkan pre-close Summer `20:45–20:55 UTC` (med `40`/p90 `45 pts`) & post-reopen Winter `23:10–23:30 UTC` (p90 `43`/max `65 pts`). |
| **T2-3** | Spread nominal XAUUSD HFM mengalami **inflasi struktural +78,9%** sejak 2022 (`19 -> 34 pts`), dengan akun saat ini berprofil **Premium (IDR)**. | **`TERBUKTI`** | `86.681` bar M15 (2022–2026) + `symbol_info` live | Median spread naik `19` (2022) → `25` (2023) → `27` (2024) → `31` (2025) → `34 pts` (2026). Akun Premium (`~34–36 pts`, `$0` komisi) ~**1,5x–1,7x lebih mahal** daripada estimasi HFM Pro/Zero (`~24 pts` all-in). |
| **T2-4** | Rilis **NFP, CPI, FOMC** memicu lonjakan range 5m sebesar **3,8x–23,5x ATR** dan bar-to-bar gap hingga **`793 pts` (`$7,93`)**. | **`TERBUKTI`** | `25` rilis open (`9` NFP, `9` CPI, `7` FOMC) | Median range `t=0`: NFP `$28,21` (`5,7x ATR`), CPI `$17,38` (`4,2x`), FOMC `$19,47` (`3,8x`). FOMC 17 Sep 2025: wick `$41,55` & gap `793 pts`. Selain itu HFM memotong leverage `1:2000 -> 1:500` saat berita (`-15m/+5m`). |
| **T2-5** | **Limit Order** mengalami **adverse selection masif** (`Gap 1,89 R` pada benchmark; `1,53 R` pada `LIMIT_PULLBACK`) dan bias backtest naif tanpa spread (`+0,041 R`). | **`TERBUKTI`** | `9.700` setup Exp 5A; `2.120` setup Exp 5B | Pada `LIMIT_PULLBACK` (`buruk`), hanya **`46,5%`** sinyal terisi (`E[R\|fill] = -0,055 R`, masih lebih kecil ruginya dari Market tanpa syarat `-0,125 R`, namun keduanya negatif); `53,5%` sinyal yang gagal terisi punya Market WR **`50,0%` (`+0,589 R`)**. |
| **T2-6** | **Stop Order** menderita negative slippage asimetris (`19,7–42,3 pts`) dan menjadi jenis order **terburuk pada skenario stres**. | **`TERBUKTI`** | `9.700` setup Exp 5A; `1.189` `STOP_BREAKOUT` | Di skenario `sangat_buruk`, `STOP_0.35ATR` (`-0,2019 R`) kalah dari `MARKET` (`-0,1981 R`) & `LIMIT` (`-0,1681 R`). Pada `STOP_BREAKOUT` (SL `1,0x ATR`), rentang konservatif–optimistik `buruk` adalah **`[-0,511 R, -0,127 R]`** (`36,7%` bar pemicu ambigu intrabar). |
| **T2-7** | **`MARKET_RANGE_SCALP`**, **`STOP_BREAKOUT`**, dan **`OCO_BRACKET_2WAY`** gagal uji kelayakan biaya pada skenario `buruk` (plus risiko **Clause 26.1** untuk OCO). | **`TERBANTAH`** | `965` / `1.189` / `374` setup Exp 5B | Di skenario `buruk`: `MARKET_RANGE_SCALP = -0,170 R [-0,250, -0,090]`, `STOP_BREAKOUT = [-0,511 R, -0,127 R]`, dan **`OCO_BRACKET_2WAY = [-0,417 R, -0,031 R]`** (negatif di kedua ujung batas SL-first vs IVT-close, `36,4%` trigger bar ambigu + risiko sita profit Clause 26.1). |
| **T2-8** | Hold posisi **Long M5 melewati rollover malam** (`swap_long = -65,66 pts`, **Rabu 3x = `-196,98 pts`**) menghancurkan ekspektasi. | **`TERBUKTI`** | `symbol_info` + `4.850` setup Exp 5B | `13,9%` trade `MARKET_SWING_RUNNER` melewati rollover. Menahan 1 malam Rabu (SL `1,5x ATR`, `buruk`) menaikkan `R_min` dari `0,089 R` menjadi **`0,369 R`** (`WR_min` pada RR 2:1 melonjak dari `36,3%` ke **`45,6%`**!). |
| **T2-9** | Besaran pasti spread tick-level (sub-menit) saat rilis berita & perbandingan spread riil akun HFM Pro/Zero. | **`BELUM DIKETAHUI`** | `0` tick pra-holdout (tick MT5 mulai `2026-07-03`) | Sengaja tidak diukur dari tick holdout demi menjaga integritas Fase 7. Nilai skenario `buruk`/`sangat_buruk` mengompensasi ini secara konservatif; akun Pro/Zero hanya berbasis spesifikasi publik `hfm.com`. |

---

## 1. Pengukuran Empiris Spread XAUUSD HFM (Pra-Holdout)

### 1.1 Integritas Data, Konversi Zona Waktu & Bias `MqlRates.spread`
Seluruh pengukuran berasal dari `mt5.copy_rates_range("XAUUSD", ...)` read-only yang dipotong tegas di `true_utc < 2026-06-07T00:00:00+00:00` (`raw_server_epoch <= 1780703700`) melalui [03_measure_spreads_and_news.py](file:///d:/trading%20+%20github/riset/fase2_eksekusi/03_measure_spreads_and_news.py):
- **Validasi silang CSV lokal:** Pada `54.277` bar tumpang tindih dengan `XAUUSD_M5.csv`, perbedaan harga `close` maksimum = **`0.0 USD`** dan kecocokan kolom `spread` = **`100,00%`**.
- **Pembuktian zona waktu server (`Europe/Athens`):**
  - Probe live `2026-12-29 10:58:41 UTC` mencatat `tick.time = 2026-12-29 12:58:41` (`server - UTC = +2,0 jam`, EET Winter).
  - Pada minggu normal (US & EU sama-sama DST atau sama-sama Winter), jeda harian emas selalu `23:55 -> 01:00` server (`65 menit` antar timestamp = break 1 jam). Namun pada **minggu mismatch DST US-EU** (`2025-10-29`, `2026-03-11`, `2026-03-18`, `2026-03-25`, saat US sudah/masih EDT namun Eropa EET +2), jeda melebar menjadi **`22:55 -> 01:00` server (`125 menit` = 2 jam, yaitu `21:00–23:00 UTC`)**, dan 3 dari 3 rilis CPI/FOMC di minggu mismatch tersebut mencatat puncak volatilitas tepat di **`t = 0 menit`** setelah konversi `Europe/Athens -> UTC`.
- **Peringatan Kritis — Bias Lower-Bound `MqlRates.spread`:**
  - Dokumentasi resmi MQL5 (`mql5.com`) mendefinisikan `MqlRates.spread` sebagai **spread minimum per bar**.
  - Uji empiris kami pada periode pra-holdout membuktikan: pada **`20.253` dari `20.253` bar M15 (`100,0%`)**, `M15.spread == min(3 bar M5)` dengan p90 selisih `(max - min)` antar-M5 sebesar `3,0 pts`; dan pada **`5.059` dari `5.059` bar H1 (`100,0%`)**, `H1.spread == min(12 bar M5)` dengan p90 `(max - min)` sebesar `6,0 pts`.
  - Karena tick historis MT5 baru tersedia mulai `2026-07-03` dan M1 mulai `2026-09-16` (keduanya **berada di dalam blok holdout 6 bulan terkunci**), kami secara sadar **menolak** mengaksesnya. Implikasinya: seluruh angka `M5 spread` di bawah ini harus dibaca sebagai **batas bawah (floor)** dari spread eksekusi riil.

### 1.2 Inflasi Spread Struktural (2022–2026 Pra-Holdout)
Data M15 pra-holdout (`n = 86.681`) menunjukkan HFM menaikkan lantai spread nominal XAUUSD sejalan dengan lonjakan harga emas (`~$1.700 -> $5.000+`), sehingga pengujian backtest memakai asumsi spread historis 2022–2024 (`19–27 pts`) akan **sangat menyesatkan**:

| Tahun (Pra-Holdout M15) | Jumlah Bar (`n`) | Mean (pts) | Median (pts / USD) | p75 (pts) | p90 (pts) | p95 (pts) | Max (pts) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **2022** (Sep–Des) | 6.067 | 19,64 | 19,0 ($0,19) | 19,0 | 21,0 | 24,0 | 54,0 |
| **2023** | 23.407 | 23,81 | 25,0 ($0,25) | 25,0 | 27,0 | 30,0 | 74,0 |
| **2024** | 23.620 | 28,38 | 27,0 ($0,27) | 29,0 | 32,0 | 33,0 | 42,0 |
| **2025** | 23.550 | 30,93 | 31,0 ($0,31) | 33,0 | 35,0 | 36,0 | 63,0 |
| **2026** (Jan–5 Jun) | 10.037 | 35,01 | **34,0 ($0,34)** | 36,0 | 37,0 | 40,0 | 65,0 |

Pada data M5 pra-holdout (`2025-07-27 .. 2026-06-05`, `n = 60.770`), spread keseluruhan: **mean `33,37 pts`**, **median `34,0 pts` (`$0,34`)**, **p75 `35,0 pts`**, **p90 `36,0 pts`**, **p95 `40,0 pts`**, **p99 `45,0 pts`**, **maks `65,0 pts` (`$0,65`)**. Di awal periode (Agu–Sep 2025, harga `$3.361–$3.653`, ATR `$1,86–$2,56`), spread median masih `27 pts`, lalu naik permanen ke `34–36 pts` sejak Nov 2025 hingga Jun 2026 (dan live MT5 `2026-12-29` pada harga `$3.594` tetap bertahan di `32–33 pts`!).

### 1.3 Distribusi Spread Per Jam (UTC & WIB) dan Per Hari
Sumber lengkap: [spread_by_hour_utc_wib.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/spread_by_hour_utc_wib.csv) dan [spread_by_dow_utc.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/spread_by_dow_utc.csv).

| Jam UTC | Jam WIB | `n` | Med (pts / $) | p75 | p90 | p95 | p99 | Max | ATR14 Med ($) | Spread/ATR (%) |
| :---: | :---: | ---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 00 | 07 | 2.664 | 34 ($0,34) | 36 | 36 | 39 | 45 | 65 | $4,36 | 7,79% |
| 01 | 08 | 2.664 | 34 ($0,34) | 36 | 36 | 39 | 45 | 65 | $5,18 | 6,56% |
| 02 | 09 | 2.664 | 34 ($0,34) | 36 | 36 | 39 | 45 | 65 | $5,13 | 6,62% |
| 03 | 10 | 2.664 | 34 ($0,34) | 36 | 36 | 38 | 45 | 65 | $4,62 | 7,36% |
| 04 | 11 | 2.664 | 34 ($0,34) | 36 | 36 | 38 | 45 | 55 | **$3,79** | **8,98%** |
| 05 | 12 | 2.664 | 34 ($0,34) | 36 | 36 | 39 | 42 | 55 | **$3,88** | **8,77%** |
| 06 | 13 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 42 | 54 | $4,38 | 7,77% |
| 07 | 14 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 39 | 50 | $4,37 | 7,78% |
| 08 | 15 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 40 | 63 | $4,36 | 7,79% |
| 09 | 16 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 42 | 63 | $4,28 | 7,94% |
| 10 | 17 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 39 | 48 | $4,24 | 8,02% |
| 11 | 18 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 40,4 | 63 | $4,00 | 8,49% |
| 12 | 19 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 40 | 63 | $4,34 | 7,83% |
| 13 | 20 | 2.666 | 34 ($0,34) | 35 | 36 | 36 | 40 | 63 | $5,42 | 6,27% |
| 14 | 21 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 40 | 42 | $6,51 | 5,22% |
| 15 | 22 | 2.666 | 34 ($0,34) | 34 | 36 | 36 | 40 | 63 | **$6,97** | **4,87%** |
| 16 | 23 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 40 | 42 | $6,35 | 5,36% |
| 17 | 00 | 2.664 | 34 ($0,34) | 34 | 36 | 36 | 40 | 42 | $5,52 | 6,16% |
| 18 | 01 | 2.641 | 34 ($0,34) | 34 | 36 | 36 | 40 | 42 | $4,74 | 7,17% |
| 19 | 02 | 2.598 | 34 ($0,34) | 34 | 36 | 36 | 42 | 42 | $4,32 | 7,88% |
| **20** | **03** | 2.568 | **35 ($0,35)** | **41** | **44** | **45** | 45 | 45 | $3,89 | **9,00%** |
| **21** | **04** | 984 | **40 ($0,40)** | **43** | **45** | **45** | 45 | 45 | $4,20 | **9,53%** |
| **22** | **05** | 1.359 | **35 ($0,35)** | **38** | **45** | **45** | 45 | 45 | **$3,00** | **11,67%** |
| **23** | **06** | 2.664 | 34 ($0,34) | 36 | **40** | **43** | 45 | **65** | $3,89 | **8,74%** |

**Distribusi Per Hari (UTC):**

| Hari (UTC) | `n` | Mean (pts) | Med (pts / $) | p75 | p90 | p95 | p99 | Max | ATR14 Med ($) |
| :--- | ---: | ---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Minggu** (open 22–23 UTC) | 807 | **35,71** | **35 ($0,35)** | **38** | **42** | **45** | **65** | **65** | $5,01 |
| **Senin** | 12.256 | 33,51 | 34 ($0,34) | 35 | 38 | 40 | 45 | 65 | $4,42 |
| **Selasa** | 12.372 | 33,28 | 34 ($0,34) | 35 | 36 | 39 | 45 | 45 | $4,58 |
| **Rabu** *(Triple Swap)* | 12.263 | 33,17 | 34 ($0,34) | 35 | 36 | 38 | 44 | 60 | $4,49 |
| **Kamis** | 11.795 | 33,27 | 34 ($0,34) | 35 | 36 | 40 | 45 | 63 | $4,75 |
| **Jumat** *(30m akhir: med 42)* | 11.277 | 33,48 | 34 ($0,34) | 35 | 36 | 40 | 44 | 63 | $4,67 |

### 1.4 Rollover Harian (`21:00–23:00 UTC` / `04:00–06:00 WIB`) & Bug DST di `tactics_rl.py`
Agregat jendela `21:00–23:00 UTC` (`n = 2.343` bar aktif di luar jam tutup CME): **mean `37,54 pts`**, **median `39,0 pts` (`$0,39`)**, **p75 `41,0 pts`**, **p90–p99 `45,0 pts`**. Rincian 5-menitan per rezim DST tersedia di [spread_rollover_5m_by_dst.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/spread_rollover_5m_by_dst.csv):

- **Summer DST (`both_dst`):** Pasar tutup `21:00–21:55 UTC`. Spread melonjak tajam pada **pre-close `20:40–20:55 UTC`** (`03:40–03:55 WIB`, mean `42,09 pts`, med `40`, p75–p95 **`45 pts`**) dan **reopen `22:00–22:10 UTC`** (`05:00–05:10 WIB`, med `40`, p75–p95 **`45 pts`**).
- **Winter (`both_winter`):** Pasar tutup `22:00–22:55 UTC`. Spread mulai melebar sejak `21:05 UTC` (`med 40`) hingga puncak **`21:40–21:55 UTC`** (`med 43`, p90 **`45 pts`**) dan **reopen `23:00–23:10 UTC`** (`med 43`, p90 `45`, **maks `65 pts`**), lalu masih terangkat di `23:15–23:30 UTC` (`p95 39–40`, **maks `65 pts`**).
- **Pembuktian Bug `tactics_rl.py` (line 50):** Kode bot memblokir rollover hanya pada `21.75 <= h <= 23.15` (`21:45–23:09 UTC`). Akibatnya:
  1. Selama ~7 bulan Summer DST, **seluruh jendela pre-close `20:45–20:55 UTC` (`n = 336`, med `40`, p90 `45 pts`) LOLOS filter** dan diklasifikasikan sebagai `asia_session`!
  2. Selama ~4 bulan Winter, **post-reopen `23:10–23:30 UTC` (`n = 440`, p90 `43`, p95 `45`, maks `65 pts`) LOLOS filter**!
  3. **30 menit terakhir Jumat (`n = 258`)** juga mencatat spread med **`42 pts`**, p90 **`45 pts`**, plus gap akhir pekan/break harian (non-contiguous `n = 220` di pra-holdout): median **`180 pts` (`$1,80`)**, p90 **`1.604 pts` (`$16,04`)**, maks **`10.935 pts` (`$109,35`)**!

### 1.5 Reaksi Berita Makro Besar: NFP, CPI, dan FOMC
Kami memverifikasi **26 rilis resmi** dari `bls.gov` (termasuk seluruh penjadwalan ulang akibat *US federal appropriations lapse* Okt–Nov 2025 & Feb 2026) dan `federalreserve.gov` dalam periode pra-holdout. Satu rilis (**NFP Mar 2026 pada Jumat Agung `2026-04-03`**) terdeteksi tutup di pasar emas HFM, menyisakan **25 rilis pasar terbuka** (`9` NFP, `9` CPI, `7` FOMC). Detail setiap tanggal ada di [news_events_detail.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/news_events_detail.csv).

| Event (`n` open) | Jendela | `n` Bar | Bar-Min Spread Med / p90 / Max (pts) | Range 5m Med / p90 / Max (USD) | Range / Pre-ATR Med / p90 | Wick Med / p90 (USD) | Open Gap p90 / Max (pts) | Baseline Jam Sama (Range Med / Gap p90) |
| :--- | :--- | ---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **NFP** (`9`) | **`t = 0m`** | 9 | 34 / 36 / 36* | **$28,21** / $47,65 / **$64,90** | **5,67x** / **14,22x** | $6,97 / $18,82 | 54,0 / **94,0** | $5,26 / 22,0 pts |
| *(7/9 peak di t=0)* | `±5m` | 27 | 34 / 36 / 36* | $11,54 / $29,41 / $64,90 | 3,12x / 7,32x | $5,33 / $12,12 | 29,6 / 94,0 | $5,26 / 22,0 pts |
| | `±30m` | 117 | 34 / 36 / 36* | $7,65 / $20,71 / $64,90 | 1,80x / 4,68x | $3,98 / $8,95 | 27,8 / 144,0 | $5,26 / 22,0 pts |
| **CPI** (`9`) | **`t = 0m`** | 9 | 34 / 36 / 36* | **$17,38** / $32,16 / **$32,62** | **4,23x** / **8,42x** | $6,14 / $8,94 | 29,0 / **41,0** | $5,26 / 22,0 pts |
| *(7/9 peak di t=0)* | `±5m` | 27 | 34 / 35,4 / 36* | $7,36 / $23,31 / $32,62 | 2,04x / 5,04x | $3,76 / $7,35 | 30,0 / 44,0 | $5,26 / 22,0 pts |
| | `±30m` | 117 | 34 / 36 / 36* | $6,28 / $13,12 / $32,62 | 1,62x / 3,37x | $3,07 / $6,31 | 32,6 / 151,0 | $5,26 / 22,0 pts |
| **FOMC** (`7`) | **`t = 0m`** | 7 | 34 / 37,6 / 40* | **$19,47** / $35,10 / **$44,39** | **3,82x** / **13,80x** | **$15,10** / $33,62 | **527,8** / **793,0** | $3,51 / 17,0 pts |
| *(4/7 peak di t=0; 1 di +30m press conf)* | `±5m` | 21 | 34 / 36 / 40* | $11,95 / $23,57 / $44,39 | 2,41x / 6,03x | $6,11 / $21,05 | 48,0 / **793,0** | $3,51 / 17,0 pts |
| | `±30m` | 91 | 34 / 36 / 40* | $6,94 / $18,37 / $44,39 | 1,73x / 4,00x | $3,58 / $12,18 | 36,0 / **793,0** | $3,51 / 17,0 pts |

*\*Catatan kritis:* Nilai spread pada kolom di atas adalah `MqlRates.spread` (minimum per 5 menit), sehingga **tidak** mencerminkan lonjakan spread detik-detik pertama rilis (yang menurut `HFApp-document-3.pdf` Cl. 7.1 melebar substansial selama beberapa detik hingga menit). Bukti bahaya eksekusi riil terlihat pada proxy slippage: **FOMC 17 Sep 2025** mencatat bar-to-bar gap **`793 pts` (`$7,93`)**, range **`$44,39` (`23,54x` pre-ATR)**, dengan body hanya `$2,84` dan **wick dua arah `$41,55`**; **FOMC 28 Jan 2026** gap **`351 pts`** & wick `$21,05`; **NFP 11 Feb 2026** range **`$64,90`** & gap **`94 pts`**.

---

## 2. Spesifikasi Kontrak & Aturan Eksekusi Resmi HFM (XAUUSD)

### 2.1 Spesifikasi Teknis Live MT5 (`symbol_info("XAUUSD")`)
Hasil ekstraksi read-only di [hfm_symbol_info.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/hfm_symbol_info.json) (`2026-12-29 10:58 UTC`):

| Parameter MT5 | Nilai Aktual HFM | Interpretasi & Dampak Trading |
| :--- | :--- | :--- |
| `name` / `path` | `XAUUSD` (`Metals & Energies\Spot\Gold & Silver\XAUUSD`) | Spot Gold CFD OTC (`trade_calc_mode = SYMBOL_CALC_MODE_CFD`) |
| `digits` / `point` / `trade_tick_size` | `2` / `0.01` / `0.01` | `1 point = $0,01/oz`; `100 points = $1,00/oz` |
| `trade_contract_size` | `100.0` oz / 1,00 lot | Pada **`0,01 lot` = `1,00 troy oz`** (`1 point = $0,01 USD`) |
| `trade_tick_value` | **`18.461,32261`** *(per 1,00 lot per pt)* | **Akun berdenominasi IDR** (`USD/IDR tersirat = Rp 18.461,32`). Untuk **`0,01 lot`**: `1 pt = $0,01 = Rp 184,61`; spread `34 pts = $0,34 = Rp 6.277`. |
| `spread` / `spread_float` | `32–33 pts` (live) / `True` | Floating spread; profil cocok **HFM Premium** (`from 32 pts`, `$0` komisi) |
| `volume_min` / `step` / `max` | `0.01` / `0.01` / `100.0` lot | Sesuai batas live bot `0,01 lot` |
| `trade_stops_level` | `0` pts *(MT5)* — **Cek kebijakan!** | MT5 mengizinkan `0`, namun `HFApp-document-6.pdf` Cl. 4.1(d) menyatakan batas minimum SL/TP/Pending dapat ditetapkan **1–5x spread** sesuai kondisi kontrak. |
| `trade_freeze_level` | **`8` pts (`$0,08`)** | Order pending / SL / TP dalam jarak `<= 8 pts` dari harga pasar **dibekukan** (tidak bisa diubah/dibatalkan!). |
| `trade_exemode` | **`SYMBOL_TRADE_EXECUTION_MARKET`** (`2`) | **Market Execution** murni — tidak ada jaminan harga saat order terpicu. |
| `swap_mode` | **`SYMBOL_SWAP_MODE_POINTS`** (`1`) | Swap dihitung dalam points × `lot × 100 × 0,01`. |
| `swap_long` / `swap_short` | **`-65,66 pts`** / **`0,0 pts`** | Long overnight: **`-$0,6566` (`-Rp 12.122`) per 0,01 lot/malam** (`-$65,66/lot`). Short saat ini `0` (dapat diubah sepihak oleh HFM). |
| `swap_rollover3days` | **`Wednesday` (`3`)** | **Triple swap Rabu** di `00:00` server (`Europe/Athens`): Long = **`-196,98 pts` (`-$1,9698` / `-Rp 36.365` per 0,01 lot)**! |

### 2.2 Perbandingan 4 Tipe Akun HFM (Sumber Resmi `hfm.com`)
| Parameter XAUUSD | **Premium** *(profil bot saat ini)* | **Pro** | **Zero** | **Cent** |
| :--- | :---: | :---: | :---: | :---: |
| Contract Size (1 Lot) | 100 oz | 100 oz | 100 oz | 1 oz (`0,01` std) |
| Published Spread "as low as" | 32 pts (`$0,32`) | 16 pts (`$0,16`) | 6 pts (`$0,06`) | 32 pts (`$0,32`) |
| Komisi Resmi XAUUSD | `$0` | `$0` | **`$5/lot/sisi` (`$10` RT = `10 pts`)** | `$0` |
| Est. All-In Aktif Normal (Spread+Kom+Slip 4p) | **`40,4 pts`** *(terukur)* | ~`24 pts` *(est.)* | ~`24 pts` *(est.)* | `40,4 pts` *(1/100 nilai)* |
| Swap-Free | Tersedia terbatas (syarat/grace period instrumen tertentu) | Sama | Sama | Sama |

*Temuan Praktis:* Profil Premium saat ini membebani strategi M5 sebesar `~16 pts` (`$0,16/oz`) lebih mahal per round-trip dibanding estimasi Pro atau Zero (`~40%` lebih boros!).

### 2.3 Aturan Eksekusi & Risiko Hukum Resmi (`HFM_LAWS/` Read-Only)
Seluruh kutipan berikut diverifikasi langsung dari dokumen resmi **HF Markets (SV) Ltd** (Reg. 22747 IBC 2015) di folder `HFM_LAWS/`:

1. **Market Execution & Slippage pada Limit/Stop** ([HFApp-document-3.pdf](file:///d:/trading%20+%20github/HFM_LAWS/HFApp-document-3.pdf) v2024/01 Cl. 2.1–2.3, 14.1; [HFApp-document-6.pdf](file:///d:/trading%20+%20github/HFM_LAWS/HFApp-document-6.pdf) v2026/01 Cl. 4.1(d)–(e)):
   - *"Once a limit or stop order is triggered, it becomes an At Best market order, and there is no guarantee it will be filled at any particular given price. Therefore, limit or stop orders may also experience slippage depending on the market conditions."* (Doc 3 Cl. 2.3).
   - **Penghapusan TP Otomatis saat Gap (Doc 6 Cl. 4.1(e)):** *"the take profit of any pending order will be automatically removed in the case the pending order is executed at a price beyond the pending order's take profit level"* — berbahaya bagi `STOP_BREAKOUT` / `OCO_BRACKET_2WAY` saat berita/gap!
   - **Aturan Harga Trigger BID/ASK (Doc 6 Cl. 4.1(a)):** `Buy Limit`, `Buy Stop`, dan `SL/TP` posisi **Short** dieksekusi di **ASK**; `Sell Limit`, `Sell Stop`, dan `SL/TP` posisi **Long** dieksekusi di **BID**.
   - **Rejected Orders / Offquotes / Grayed-Out Pricing / Non-Guaranteed SL:** Doc 3 Cl. 3–6 & [HFApp-document-16.pdf](file:///d:/trading%20+%20github/HFM_LAWS/HFApp-document-16.pdf) Cl. 5.1 menegaskan Stop Loss tidak dijamin terisi pada level deklarasi saat volatilitas/gap; margin call diskresioner mulai **50%** dan **Stop-Out otomatis `< 20%`** (Doc 16 Cl. 4.8).
2. **Pemotongan Leverage Otomatis Saat Berita, Rollover & Akhir Pekan** ([HFApp-document-16.pdf](file:///d:/trading%20+%20github/HFM_LAWS/HFApp-document-16.pdf) Cl. 4.2(a)–(c), 4.3):
   - Normal XAUUSD max `1:2000` (berjenjang ekuitas: `<$5k` → `1:2000`, `$5k–$40k` → `1:1000`, `$40k–$100k` → `1:500`, `>=$100k` → `1:200`).
   - **Berita (`-15m` s.d. `+5m`)** dan **±1 jam sekitar market open/close Gold**: leverage dipotong `1:2000 -> 1:500`.
   - **Akhir pekan / hari libur:** Senin `0–10m` open **`1:100`**, `10m–1j` **`1:500`**; Jumat `1j–30m` sebelum tutup **`1:200`**, `30m` terakhir **`1:100`**.
3. **Prohibited Trading — Clause 26.1** ([HFApp-document-15.pdf](file:///d:/trading%20+%20github/HFM_LAWS/HFApp-document-15.pdf) & [HFApp-document-17.pdf](file:///d:/trading%20+%20github/HFM_LAWS/HFApp-document-17.pdf) v2026/03, p. 39–40):
   - Melarang *"arbitrage trading", "picking/sniping"*, sebagian EA, serta *"any trading activity which is aiming towards potential riskless profit by opening opposite orders, during periods of volatile market conditions, during news announcements, on opening gaps"*.
   - Sanksi sepihak tanpa pemberitahuan sebelumnya: **penutupan akun, denda, dan penyitaan seluruh profit** (termasuk dari akun terkait). Ini menempatkan taktik **`OCO_BRACKET_2WAY`** (yang memasang `BUY_STOP` + `SELL_STOP` berlawanan) di **zona risiko hukum tinggi** jika sampai aktif menjelang berita atau gap pembukaan.
4. **Konversi Mata Uang & Akun Demo** (Doc 15 Cl. 12.1–12.3, 34.5–34.6):
   - HFM berhak mengubah spread/swap kapan saja dan menambahkan **mark-up nilai tukar** saat mengonversi PnL USD ke mata uang dasar akun non-USD (IDR!).
   - Akun **Demo Premium** hanya berlaku **60 hari** dan akun demo inaktif dihapus dalam **29 hari**.

---

## 3. Tiga Skenario Biaya Eksplisit (`cost_scenarios.json`)

File siap pakai untuk Fase 3, 5, dan 7 disimpan di [cost_scenarios.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/cost_scenarios.json) (dihasilkan oleh [04_build_cost_scenarios_and_breakeven.py](file:///d:/trading%20+%20github/riset/fase2_eksekusi/04_build_cost_scenarios_and_breakeven.py)). Setiap angka dikalibrasi secara transparan dari kuantifikasi pra-holdout (`spread` M5 + koreksi lower-bound `MqlRates` + kuantil contiguous bar-gap `p50=4 / p75=8 / p90=18 / p95=28 / p99=61 pts`, nilai tukar MT5 `Rp 18.461,32/USD`):

| Skenario | Sesi (DST-Aware) | Bar-Min Sp (pts) | Uplift Sub-Bar/Vol | Sp Efektif (pts) | Slip RT Mkt (pts) | **Total RT Intraday (pts / $/oz / $@0.01)** | **Biaya IDR @0,01 lot** | **% Med ATR14** | **% Low-Vol p25 ATR** |
| :--- | :--- | ---: | ---: | ---: | ---: | :---: | ---: | ---: | ---: |
| **`normal`** | Asia | 34,0 | +3,0 | 37,0 | 4,0 | **41,0 pts (`$0,41`)** | Rp 7.569 | 9,58% | 14,24% |
| *(Med + konservatif)* | London Core | 34,0 | +2,0 | 36,0 | 4,0 | **40,0 pts (`$0,40`)** | Rp 7.385 | 9,41% | 13,41% |
| | London-NY Overlap | 34,0 | +2,0 | 36,0 | 4,0 | **40,0 pts (`$0,40`)** | Rp 7.385 | 6,84% | 10,21% |
| | NY Afternoon | 34,0 | +2,0 | 36,0 | 4,0 | **40,0 pts (`$0,40`)** | Rp 7.385 | 8,35% | 12,74% |
| | **Aktif Tertimbang** | — | — | **36,4** | **4,0** | **40,4 pts (`$0,404`)** | **Rp 7.455** | **8,61%** | **12,76%** |
| | Rollover Dead | 40,0 | +5,0 | 45,0 | 10,0 | 55,0 pts (`$0,55`) | Rp 10.154 | 15,84% | 22,82% |
| | News `±5m` | — | — | 50,0 | 30,0 | 80,0 pts (`$0,80`) | Rp 14.769 | 13,68% | 20,41% |
| **`buruk`** | Asia | 37,0 | +10,0 | 47,0 | 18,0 | **65,0 pts (`$0,65`)** | Rp 12.000 | 15,19% | 22,58% |
| **(GATE FASE 7)** | London Core | 36,0 | +8,0 | 44,0 | 16,0 | **60,0 pts (`$0,60`)** | Rp 11.077 | 14,11% | 20,12% |
| *(p90 + vol + realistis)* | London-NY Overlap | 36,0 | +8,0 | 44,0 | 16,0 | **60,0 pts (`$0,60`)** | Rp 11.077 | 10,26% | 15,31% |
| | NY Afternoon | 36,0 | +9,0 | 45,0 | 18,0 | **63,0 pts (`$0,63`)** | Rp 11.631 | 13,14% | 20,06% |
| | **Aktif Tertimbang** | — | — | **45,3** | **17,1** | **62,5 pts (`$0,625`)** | **Rp 11.533** | **13,32%** | **19,75%** |
| | Rollover Dead | 45,0 | +20,0 | 65,0 | 30,0 | 95,0 pts (`$0,95`) | Rp 17.538 | 27,37% | 39,41% |
| | News `±5m` | — | — | 80,0 | 70,0 | 150,0 pts (`$1,50`) | Rp 27.692 | 25,66% | 38,28% |
| **`sangat_buruk`** | Asia | 39,0 | +28,0 | 67,0 | 48,0 | **115,0 pts (`$1,15`)** | Rp 21.231 | 26,88% | 39,95% |
| *(Stres / p95 + fast mkt)* | London Core | 36,0 | +24,0 | 60,0 | 40,0 | **100,0 pts (`$1,00`)** | Rp 18.461 | 23,52% | 33,53% |
| | London-NY Overlap | 36,0 | +24,0 | 60,0 | 40,0 | **100,0 pts (`$1,00`)** | Rp 18.461 | 17,11% | 25,52% |
| | NY Afternoon | 41,0 | +26,0 | 67,0 | 44,0 | **111,0 pts (`$1,11`)** | Rp 20.492 | 23,16% | 35,34% |
| | **Aktif Tertimbang** | — | — | **63,8** | **44,0** | **107,8 pts (`$1,078`)** | **Rp 19.901** | **22,99%** | **34,08%** |
| | Rollover Dead | 45,0 | +45,0 | 90,0 | 70,0 | 160,0 pts (`$1,60`) | Rp 29.538 | 46,09% | 66,36% |
| | News `±5m` | — | — | 120,0 | 150,0 | 270,0 pts (`$2,70`) | Rp 49.846 | 46,18% | 68,89% |

**Tambahan Swap Overnight (wajib dibebankan di Fase 3/5/7 bila posisi Long melintasi `00:00 Europe/Athens`):**
- **Long 1 malam biasa:** `+65,66 pts` (`+$0,6566/oz` / `+Rp 12.122` per 0,01 lot) → total aktif `buruk` menjadi **`128,1 pts` (`$1,28` = `27,3%` med ATR / `40,5%` p25 ATR)**.
- **Long Rabu Triple Swap (3x):** `+196,98 pts` (`+$1,9698/oz` / `+Rp 36.365` per 0,01 lot) → total aktif `buruk` menjadi **`259,5 pts` (`$2,59` = `55,3%` med ATR / `82,0%` p25 ATR)**.
- **Short overnight:** `0,0 pts` (terukur live 2026-12-29; tetap tandai sensitif perubahan suku bunga).

---

## 4. Perbandingan Kuantitatif: Market vs Limit vs Stop & Evaluasi 5 Taktik `tactics_rl.py`

Simulasi dijalankan ketat pada data pra-holdout (`n = 60.770` bar M5, `2025-07-27 .. 2026-06-05`) di [05_order_types_and_tactics_sim.py](file:///d:/trading%20+%20github/riset/fase2_eksekusi/05_order_types_and_tactics_sim.py) dengan hasil lengkap di [order_types_and_tactics_sim.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/order_types_and_tactics_sim.json). Aturan mesin simulasi: hanya candle tutup `<= t`, entry/monitor mulai `t+1`, tie-breaker konservatif (SL menang bila SL & TP tersentuh di bar sama), evaluasi BID/ASK sesuai HFM Doc 6 Cl. 4.1(a), aturan IVT pada trigger bar Stop (terverifikasi self-test `assert`), swap otomatis saat melintasi `00:00 Europe/Athens`, dan **block bootstrap 95% CI harian** (`B = 1.000`).

### 4.1 Eksperimen 5A: Benchmark Mikrostruktur Netral (`n = 9.700` setup seimbang BUY/SELL, `SL = 1,5x ATR`, `TP = 2,0R`, `exp = 90m`)
Validasi no-free-lunch: pada biaya nol (`gross`), seluruh jenis order berada di sekitar `0,00 R` (CI95 semua mencakup 0: Market `-0,0189`, Limit `-0,0149`, Stop `-0,0100`), dengan self-check `assert` memastikan **`0` trade `outcome="SL"` ber-profit palsu** (termasuk saat bar pembukaan melompati sekaligus level Limit & SL).

| Jenis Order | Fill Rate (`buruk`) | Gross `E[R\|fill]` | **`normal` `E[R\|fill]`** | **`buruk` `E[R\|fill]` [CI95]** | **`sangat_buruk` `E[R\|fill]`** | Avg Entry Slip (`buruk` / `sgt_brk`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`MARKET`** | 100,0% | -0,0189 | -0,0916 | **-0,1248** `[-0,148, -0,099]` | -0,1981 | +8,6p / +21,9p |
| **`LIMIT_0.35ATR` (spread-aware)** | 85,3% | -0,0149 | -0,0847 | **-0,1145** `[-0,139, -0,088]` | -0,1681 | -1,1p / +2,7p |
| *`LIMIT_0.35ATR` (naif tanpa spread)* | *87,1%* | *—* | *-0,0548* | ***-0,0731** (bias +0,0414R!)* | *-0,1107 (+0,0574R!)* | *-1,0p / +3,0p* |
| **`LIMIT_0.50ATR` (spread-aware)** | 80,8% | -0,0086 | -0,0743 | **-0,1006** `[-0,124, -0,076]` | -0,1462 | -2,1p / +1,9p |
| **`STOP_0.35ATR`** | 88,8% | -0,0100 | -0,0842 | **-0,1231** `[-0,151, -0,094]` | **-0,2019** | **+19,7p / +40,0p** |
| **`STOP_0.50ATR`** | 83,9% | -0,0018 | -0,0826 | **-0,1247** `[-0,157, -0,093]` | **-0,2072** | **+21,3p / +42,3p** |

**Dekomposisi Adverse Selection Limit Order vs Selection Stop Order (Skenario `buruk`, `n = 9.700`):**
- **Limit `0,35x ATR` (`85,3%` terisi, `14,7%` gagal terisi):**
  - Jika setup yang **TERISI** dieksekusi dengan Market Order: WR = **`21,28%`**, `E[R_mkt]` = **`-0,4034 R`**.
  - Jika setup yang **GAGAL TERISI (missed)** dieksekusi dengan Market Order: WR = **`84,18%`**, `E[R_mkt]` = **`+1,4882 R`**!
  - **Adverse Selection Gap = `1,8916 R`!** Artinya: Limit order secara sistematis **membuang 14,7% setup terbaik yang langsung terbang ke TP** dan justru mengisi setup yang bergerak berlawanan. Pada sinyal tanpa alpha, penghematan harga masuk (`+0,289 R`) sedikit melebihi penalti seleksi sehingga Limit sedikit kurang rugi dari Market (`-0,1145 R` vs `-0,1248 R`), tetapi **untuk sinyal tren/momentum sejati, Limit order mengikis alpha utama karena gagal terisi pada impuls terbaik**.
- **Bias Backtest Limit Naif:** Mengabaikan syarat HFM bahwa `BUY_LIMIT` terpicu pada **ASK** (`low + spread <= limit`) memicu inflasi backtest semu **`+0,0414 R/trade`** di `buruk` dan **`+0,0574 R/trade`** di `sangat_buruk`!
- **Stop Order `0,35x ATR` (`88,8%` terisi):** Kebalikan dari Limit — setup yang gagal terisi adalah setup gagal (`Market WR = 0,37%`, `-1,027 R`), tetapi keuntungan seleksi tersebut **habis dimakan oleh harga masuk yang lebih buruk (+0,35 ATR) + negative slippage breakout rata-rata `19,7 pts` (`buruk`) hingga `40,0 pts` (`sangat_buruk`)**, sehingga di rezim stres Stop Order menjadi jenis eksekusi paling merugikan (`-0,202 R` hingga `-0,207 R`).

### 4.2 Eksperimen 5B: Evaluasi Langsung 5 Taktik Aktif di `tactics_rl.py`
Menggunakan rumus level entry, SL, TP, dan expiry (`90m`) persis dari `build_tactical_plan()` pada subset rezim masing-masing (`close >= sma20` sebagai proksi arah default di baris 274). Karena `36,69%` (`328/894`) bar pemicu `STOP_BREAKOUT` dan `36,41%` (`134/368`) bar pemicu `OCO_BRACKET_2WAY` di `buruk` memiliki ambiguitas urutan intrabar (bar menyentuh level breakout sekaligus menyentuh SL sebelum menutup di atas SL), untuk kedua taktik Stop tersebut ditampilkan **kedua batas** secara eksplisit: batas **konservatif SL-first (`BRIEF.md`)** dan batas **optimistik IVT-close**:

| Taktik `tactics_rl.py` (`n` rezim) | Med SL (ATR) | TP (R:R) | Fill (`buruk`) | Gross `E[R\|fill]` | **`normal` `E[R\|fill]`** | **`buruk` `E[R\|fill]` [CI95]** | **`sangat_buruk` `E[R\|fill]`** | Overnight (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`MARKET_SWING_RUNNER`** (`2.730`) | 1,97x | 2,4–2,8 | 100,0% | +0,0181 | -0,0519 | **-0,0860** `[-0,151, -0,017]` | -0,1539 | **13,9%** |
| **`MARKET_RANGE_SCALP`** (`965`) | 1,30x | 1,45 | 100,0% | -0,0566 | -0,1342 | **-0,1697** `[-0,250, -0,090]` | -0,2531 | 4,6% |
| **`LIMIT_PULLBACK`** (`2.120`) | 1,26x | 2,25 | **46,5%** | +0,0319 | -0,0241 | **-0,0549** `[-0,144, +0,031]` *(Market: **-0,1245**)* | -0,1152 | 4,9% |
| **`STOP_BREAKOUT`** (`1.189`, IVT-close) | **1,00x** | 2,40 | 75,2% | +0,0513 | -0,0535 | **-0,1271** `[-0,220, -0,034]` | -0,2406 | 3,2% |
| *`STOP_BREAKOUT` (SL-first konservatif)* | *1,00x* | *2,40* | *75,2%* | *-0,2388* | *-0,4388* | ***-0,5106** `[-0,587, -0,423]`* | *-0,6514* | *3,2%* |
| **`OCO_BRACKET_2WAY`** (`374`, IVT-close) | **1,00x** | 2,30 | 98,4% | +0,1290* | +0,0319 | **-0,0313** `[-0,184, +0,132]` | -0,2134 | 3,8% |
| *`OCO_BRACKET_2WAY` (SL-first konservatif)* | *1,00x* | *2,30* | *98,4%* | *-0,1489* | *-0,3172* | ***-0,4174** `[-0,550, -0,285]`* | *-0,5954* | *3,8%* |

*\*Rentang batas konservatif–optimistik `OCO_BRACKET_2WAY` di skenario `buruk` adalah **`[-0,4174 R, -0,0313 R]`** (dan `[-0,5954 R, -0,2134 R]` di `sangat_buruk`), seluruhnya negatif di kedua ujung batas, dengan `0,54%` same-bar double-trigger whipsaw pada bar normal (jauh lebih parah saat berita).*

**Implikasi Tajam untuk `tactics_rl.py`:**
1. **`MARKET_RANGE_SCALP` tidak layak secara matematis di akun HFM Premium (`TERBANTAH`):** SL pendek (`0,85–1,30x ATR`) + TP dangkal (`1,45R`) menghasilkan cost drag `-0,113 R` di `buruk` dan `-0,197 R` di `sangat_buruk` — strategi harus menang **>46%–51%** pada R:R `1,45` hanya untuk impas!
2. **`STOP_BREAKOUT` tercekik oleh SL `1,00x ATR` (`TERBANTAH`):** Rentang `buruk` adalah **`[-0,511 R, -0,127 R]`** (cost drag `-0,178 R` bahkan di batas optimistik IVT-close, `-0,292 R` di `sangat_buruk`). Kombinasi SL sempit (`~$4,60`) + breakout slippage `19–42 pts` memusnahkan seluruh potensi gross breakout.
3. **`LIMIT_PULLBACK` mengurangi rugi vs kejar harga Market di kondisi *overextended*, namun tetap negatif & kehilangan >53% sinyal:** Pada `2.120` sinyal *trend_overextended* (`buruk`), eksekusi **Market tanpa syarat** mencatat **`-0,1245 R` (`CI95 [-0,2047, -0,0494]`)**, sedangkan `LIMIT_PULLBACK` mencatat **`-0,0549 R` (`CI95 [-0,1439, +0,0310]`)** per trade terisi (`E[R|signal] = -0,0255 R`, fill rate **`46,51%`**). Catatan objektivitas penting: angka `Market WR on filled = 2,84%` (`-0,9445 R`) vs `missed = 50,00%` (`+0,5885 R`, gap `1,533 R`) sebagian terjadi secara **mekanis** karena level limit ditaruh dalam (`>= 0,45x ATR`), berdekatan dengan swing SL milik entri Market. Artinya: meski menunda entri dengan limit lebih hemat daripada mengejar pucuk dengan Market saat harga sudah *overextended*, **keduanya tetap ber-ekspektasi negatif di skenario `buruk`**, dan `53,5%` sinyal tidak pernah terisi.
4. **`OCO_BRACKET_2WAY` berstatus `TERBANTAH` (kelayakan biaya + hukum):** Rentang `buruk` **`[-0,417 R, -0,031 R]`** negatif di kedua batas (`36,41%` trigger bar ambigu intrabar), anjlok ke `[-0,595 R, -0,213 R]` di `sangat_buruk`, terancam penghapusan TP otomatis saat gap (Doc 6 Cl. 4.1(e)), **dan berisiko penyitaan profit berdasarkan Clause 26.1 (Prohibited Trading)**.
5. **`MARKET_SWING_RUNNER` adalah struktur paling tahan biaya intraday** (`SL ~2,0x ATR`, cost drag intraday terkecil), **namun wajib diberi batas waktu tutup sebelum rollover malam** karena `13,9%` posisinya terbawa melewati `00:00 Europe/Athens` (memicu swap Long `-65,66` / Rabu `-196,98 pts`)!

---

## 5. R Minimum per Trade (`R_min`) & Win Rate Minimum Breakeven

Dengan biaya round-trip $C$ (USD/oz) dan jarak SL $S$ (USD/oz), biaya dalam satuan R adalah $c_R = C / S$. Ekspektasi bersih per trade pada win rate $p$ dan rasio imbalan $RR$:
$$E[R_{\text{net}}] = p(RR - c_R) - (1-p)(1 + c_R) = p(RR + 1) - 1 - c_R$$
Agar $E[R_{\text{net}}] \ge 0$, syarat matematis eksak (terverifikasi `assert < 1e-12` di [breakeven_table.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/breakeven_table.csv)):
- **Gross Expectancy Minimum per Trade:** $R_{\min} = c_R = C / S$
- **Win Rate Minimum Breakeven:** $p_{\min} = \frac{1 + c_R}{1 + RR}$ (tambahan dari zero-cost $\frac{1}{1+RR}$ sebesar $+\frac{c_R}{1+RR}$).

### 5.1 Tabel Breakeven Intraday per Sesi & Jarak SL (Skenario `normal`, `buruk`, `sangat_buruk`)

> **Klarifikasi Matematika (*Jensen's Inequality* — Bar Median vs Mean Lintas Bar):**
> Nilai pada tabel di bawah dihitung pada **bar ber-ATR median** (mis. `R_min = 0,0888 R` di `buruk`, SL `1,5x ATR`, menggunakan rata-rata tertimbang median sesi `$4,689`; pada *pooled active median* ATR `$4,627`, nilainya **`0,0903 R`**). Karena fungsi $1/\text{ATR}$ konveks dan distribusi ATR miring kanan (*Jensen's inequality*: $E[1/\text{ATR}] > 1/\text{median}(\text{ATR})$), **rata-rata (`mean`) beban biaya `cost/SL` intraday aktual lintas seluruh `58.909` bar aktif lebih tinggi `+21,6%` hingga `+22,1%`** (`cost_scenarios.json -> jensen_inequality_check`):
> - **`normal` (SL `1,0x / 1,5x / 2,0x ATR`):** hurdle bar median `0,086 / 0,057 / 0,043 R` → **mean lintas bar = `0,1047 / 0,0698 / 0,0523 R`** (`+21,6%`).
> - **`buruk` (SL `1,0x / 1,5x / 2,0x ATR`):** hurdle bar median `0,133 / 0,089 / 0,067 R` (pooled median `0,0903 R`) → **mean lintas bar = `0,1623 / 0,1082 / 0,0811 R`** (`+21,8%`), konsisten erat dengan drag simulasi Market Exp 5A (`-0,1059 R` pada SL `1,5x ATR`).
> - **`sangat_buruk` (SL `1,0x / 1,5x / 2,0x ATR`):** hurdle bar median `0,230 / 0,153 / 0,115 R` → **mean lintas bar = `0,2807 / 0,1871 / 0,1403 R`** (`+22,1%`).
>
> Artinya, angka `R_min` bar-median di tabel berikut adalah **batas bawah**; rata-rata trade nyata di banyak hari/rezim membutuhkan **~22% ekstra** (`~0,108 R` pada `buruk`, SL `1,5x ATR`).

| Skenario | Sesi / Rezim (ATR14) | SL (ATR / $) | Biaya RT (pts) | **`R_min` (R)** | `WR_min` RR 1,0 *(+pp)* | `WR_min` RR 1,5 | `WR_min` RR 2,0 | `WR_min` RR 2,5 | `WR_min` RR 3,0 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| *Zero-Cost* | *Pembanding teoritis* | — | *0,0* | *0,0000* | *50,00%* | *40,00%* | *33,33%* | *28,57%* | *25,00%* |
| **`normal`** | Asia (`$4,28`) | 1,0x (`$4,28`) | 41,0 | **0,0958** | 54,79% (+4,8) | 43,83% | 36,53% | 31,31% | 27,40% |
| | Asia (`$4,28`) | 1,5x (`$6,42`) | 41,0 | **0,0639** | 53,19% (+3,2) | 42,56% | 35,46% | 30,40% | 26,60% |
| | London (`$4,25`) | 1,5x (`$6,38`) | 40,0 | **0,0627** | 53,14% (+3,1) | 42,51% | 35,42% | 30,36% | 26,57% |
| | Overlap (`$5,85`) | 1,5x (`$8,77`) | 40,0 | **0,0456** | 52,28% (+2,3) | 41,82% | 34,85% | 29,87% | 26,14% |
| | NY Aft (`$4,79`) | 1,5x (`$7,19`) | 40,0 | **0,0556** | 52,78% (+2,8) | 42,23% | 35,19% | 30,16% | 26,39% |
| | **Aktif Tertimbang (`$4,69`)** | **1,0x / 1,5x / 2,0x** | **40,4** | **0,086 / 0,057 / 0,043** | 54,3 / 52,9 / 52,2% | 43,4 / 42,3 / 41,7% | 36,2 / 35,3 / 34,8% | 31,0 / 30,2 / 29,8% | 27,2 / 26,4 / 26,1% |
| **`buruk`** | Asia (`$4,28`) | 1,0x (`$4,28`) | 65,0 | **0,1519** | 57,60% (+7,6) | 46,08% | 38,40% | 32,91% | 28,80% |
| **(GATE F7)** | Asia (`$4,28`) | 1,5x (`$6,42`) | 65,0 | **0,1013** | 55,06% (+5,1) | 44,05% | 36,71% | 31,47% | 27,53% |
| | London (`$4,25`) | 1,5x (`$6,38`) | 60,0 | **0,0941** | 54,70% (+4,7) | 43,76% | 36,47% | 31,26% | 27,35% |
| | Overlap (`$5,85`) | 1,5x (`$8,77`) | 60,0 | **0,0684** | 53,42% (+3,4) | 42,74% | 35,61% | 30,53% | 26,71% |
| | NY Aft (`$4,79`) | 1,5x (`$7,19`) | 63,0 | **0,0876** | 54,38% (+4,4) | 43,51% | 36,25% | 31,08% | 27,19% |
| | Rollover (`$3,47`) | 1,5x (`$5,21`) | 95,0 | **0,1824** | 59,12% (+9,1) | 47,30% | 39,41% | 33,78% | 29,56% |
| | **Aktif Tertimbang (`$4,69`)** | **1,0x (`$4,69`)** | **62,5** | **0,1332** | **56,66%** (+6,7) | **45,33%** | **37,77%** | **32,38%** | **28,33%** |
| | **Aktif Tertimbang (`$4,69`)** | **1,5x (`$7,03`)** | **62,5** | **0,0888** | **54,44%** (+4,4) | **43,55%** | **36,29%** | **31,11%** | **27,22%** |
| | **Aktif Tertimbang (`$4,69`)** | **2,0x (`$9,38`)** | **62,5** | **0,0666** | **53,33%** (+3,3) | **42,66%** | **35,55%** | **30,47%** | **26,67%** |
| | *Low-Vol p25 (`$3,16`)* | *1,0x / 1,5x* | *62,5* | ***0,1975 / 0,1316*** | *59,9 / 56,6%* | *47,9 / 45,3%* | *39,9 / 37,7%* | *34,2 / 32,3%* | *29,9 / 28,3%* |
| **`sangat_buruk`** | **Aktif Tertimbang (`$4,69`)** | **1,0x (`$4,69`)** | **107,8** | **0,2299** | **61,50%** (+11,5) | **49,20%** | **41,00%** | **35,14%** | **30,75%** |
| | **Aktif Tertimbang (`$4,69`)** | **1,5x (`$7,03`)** | **107,8** | **0,1533** | **57,66%** (+7,7) | **46,13%** | **38,44%** | **32,95%** | **28,83%** |
| | **Aktif Tertimbang (`$4,69`)** | **2,0x (`$9,38`)** | **107,8** | **0,1150** | **55,75%** (+5,8) | **44,60%** | **37,17%** | **31,86%** | **27,87%** |
| | *Low-Vol p25 (`$3,16`)* | *1,5x (`$4,75`)* | *107,8* | ***0,2272*** | *61,36%* | *49,09%* | *40,91%* | *35,06%* | *30,68%* |

### 5.2 Dampak Mematikan Overnight Swap Long (`Aktif Tertimbang`, Med ATR `$4,69`)
| Skenario | Jenis Hold | SL (ATR) | Biaya Total (pts / $) | **`R_min` (R)** | `WR_min` RR 1,0 | `WR_min` RR 1,5 | `WR_min` RR 2,0 | `WR_min` RR 3,0 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`normal`** | Overnight 1 malam Long | 1,0x / 1,5x / 2,0x | 106,0 (`$1,06`) | **0,226 / 0,151 / 0,113** | 61,3 / 57,5 / 55,7% | 49,1 / 46,0 / 44,5% | 40,9 / 38,4 / 37,1% | 30,7 / 28,8 / 27,8% |
| **`buruk`** | Overnight 1 malam Long | 1,0x / 1,5x / 2,0x | 128,1 (`$1,28`) | **0,273 / 0,182 / 0,137** | 63,7 / 59,1 / 56,8% | 50,9 / 47,3 / 45,5% | 42,4 / 39,4 / 37,9% | 31,8 / 29,6 / 28,4% |
| **`buruk`** | **Rabu Triple Swap Long (3x)** | **1,0x / 1,5x / 2,0x** | **259,5 (`$2,59`)** | **0,553 / 0,369 / 0,277** | **77,7 / 68,4 / 63,8%** | **62,1 / 54,8 / 51,1%** | **51,8 / 45,6 / 42,6%** | **38,8 / 34,2 / 31,9%** |
| **`sangat_buruk`** | **Rabu Triple Swap Long (3x)** | **1,0x / 1,5x / 2,0x** | **304,8 (`$3,05`)** | **0,650 / 0,433 / 0,325** | **82,5 / 71,7 / 66,3%** | **66,0 / 57,3 / 53,0%** | **55,0 / 47,8 / 44,2%** | **41,3 / 35,8 / 33,1%** |

**Kesimpulan Praktis untuk Fase 3 & Fase 5:**
1. Strategi M5 di akun HFM Premium **wajib** memiliki gross expectancy minimal **`+0,09 R` (bar median) / `+0,108 R` (mean lintas bar akibat *Jensen's inequality*)** pada SL `1,5x ATR` (atau **`+0,133 R` / `+0,162 R`** pada SL `1,0x ATR`) agar sekadar **impas** pada gate Fase 7 (`buruk`), dan **`+0,132 R` hingga `+0,198 R`** saat volatilitas turun ke kuartil bawah (`p25`).
2. Fokuskan pengujian Fase 5 pada **sesi London-NY Overlap** (`R_min = 0,068 R` pada SL `1,5x ATR`, termurah relatif terhadap ATR) dengan **SL `>= 1,5x ATR`** dan **penutupan paksa sebelum rollover `20:40 UTC` (Summer) / `21:40 UTC` (Winter)** agar tidak pernah menanggung swap Long `-65,66` / `-196,98 pts`.
3. Perpindahan dari akun **Premium** ke **Pro** atau **Zero** secara struktural menurunkan `R_min` intraday sekitar **30%–40%** (perlu verifikasi feed MT5 akun Pro/Zero riil sebelum dipakai live).

---

## 6. Keterbatasan, Risiko & Reproduksibilitas

### Keterbatasan yang Tidak Ditutup-tutupi
1. **Tidak ada data tick pra-holdout:** MT5 HFM hanya menyimpan tick sejak `2026-07-03` dan M1 sejak `2026-09-16` (keduanya di dalam holdout 6 bulan). Koreksi sub-bar `MqlRates.spread` dan model slippage breakout pada skenario `buruk`/`sangat_buruk` dikalibrasi konservatif dari bukti kompresi M5/M15/H1 + kuantil contiguous bar-gap, bukan observasi tick berita langsung.
2. **Rezim volatilitas tinggi 2025–2026:** Median ATR(14) M5 pada periode pra-holdout adalah `$4,60` (terangkat oleh lonjakan harga emas ke `$4.500–$5.000`). Jika volatilitas kembali turun ke `$1,80–$2,50` (seperti Agu 2025) sementara spread HFM tetap lengket di `32–36 pts`, seluruh nilai `R_min` akan **naik ~2x lipat** (diantisipasi lewat kolom `p25 Low-Vol`).
3. **Biaya konversi FX IDR (`Clause 12.3`)** dan potensi **swap berubah sewaktu-waktu (`Clause 12.1`)** tidak dimodelkan sebagai komponen terpisah — dapat menambah drag tambahan pada akun real IDR.

### Cara Mengulang Seluruh Hasil dari Nol
Semua file berada di `riset/fase2_eksekusi/` (zero perubahan pada kode repo yang ada). Jalankan dengan `riset/.venv/Scripts/python.exe` (MT5 HFM terbuka, strictly read-only):
```powershell
$py = "d:\trading + github\riset\.venv\Scripts\python.exe"
& $py "d:\trading + github\riset\fase2_eksekusi\01_mt5_specs_and_probe.py"
& $py "d:\trading + github\riset\fase2_eksekusi\02_probe_mt5_m1_m5_dst.py"
& $py "d:\trading + github\riset\fase2_eksekusi\03_measure_spreads_and_news.py"
& $py "d:\trading + github\riset\fase2_eksekusi\04_build_cost_scenarios_and_breakeven.py"
& $py "d:\trading + github\riset\fase2_eksekusi\05_order_types_and_tactics_sim.py"
```
Daftar output terverifikasi:
- [hfm_symbol_info.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/hfm_symbol_info.json), [mt5_depth_and_dst.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/mt5_depth_and_dst.json)
- [spread_and_news_summary.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/spread_and_news_summary.json), [spread_by_hour_utc_wib.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/spread_by_hour_utc_wib.csv), [spread_by_dow_utc.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/spread_by_dow_utc.csv), [spread_rollover_5m_by_dst.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/spread_rollover_5m_by_dst.csv), [news_events_detail.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/news_events_detail.csv)
- [cost_scenarios.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/cost_scenarios.json), [breakeven_table.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/breakeven_table.csv)
- [order_types_and_tactics_sim.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/order_types_and_tactics_sim.json), [percobaan_fase2.csv](file:///d:/trading%20+%20github/riset/fase2_eksekusi/percobaan_fase2.csv)
