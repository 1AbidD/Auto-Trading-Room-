# LAPORAN FASE 1 — AUDIT DATA, ZONA WAKTU/DST, KEBOCORAN MAKRO, DATA EKSTERNAL 6.4 TAHUN & KUNCI HOLDOUT

**Agen:** `data` (Fase 1)  
**Tanggal Audit (UTC):** 2026-12-29  
**Lingkungan Python:** `riset/.venv/` (Python 3.14.4, `pandas 3.1.2`, `numpy 2.6.0`, `scipy 1.18.1`, `requests 2.34.2`, `MetaTrader5 5.0.6231`)  
**Kepatuhan Aturan Keras:** 100% read-only terhadap repo dan MT5; tidak membaca `.env`, `config.json`, `state.db`; tidak menjalankan runner/bot/`order_send`; **nol** analisis return/arah/sinyal pada blok holdout 6 bulan terakhir.

---

## 1. Ringkasan Eksekutif & Status Temuan

| ID | Klaim / Hipotesis yang Diuji | n Sampel | Temuan Utama (Terukur) | Status | Script Reproduksi |
|---|---|---:|---|---|---|
| `F1-01` | `XAUUSD_M5.csv` bebas korupsi OHLC, duplikat, & gap intraday tak terjelaskan | 90.000 bar | 0 error OHLC, 0 duplikat, 0 gap intraday tak terjelaskan; **namun bar terakhir (`2026-12-07 02:45` server) adalah candle forming/unclosed** vs MT5 (vol 1.179 vs 2.201, selisih close $0.60) dan wajib dibuang | **TERBUKTI** (dengan 1 bar forming wajib drop) | `01_audit_local_data.py`, `01b_audit_anomalies_and_10yrl.py`, `02b_probe_mt5_m5_depth.py` |
| `F1-02` | `XAUUSD_10Y_RL.csv.gz` adalah campuran multi-timeframe, campuran instrumen (Futures vs Spot), dan campuran zona waktu | 254.508 bar | `D1` (604 bar, 2016–2018) = Yahoo `GC=F` Futures (489/604 artefak float32, UTC midnight); `H1` (53.906), `M15` (99.999), `M5` (99.999) = HFM MT5 Spot (`Europe/Athens` UTC+2/+3). Overlap D1–H1 159 hari punya basis median `-$0.76` (rentang `-$13.79` s/d `+$14.37`) | **TERBUKTI** | `01_audit_local_data.py`, `01b_audit_anomalies_and_10yrl.py` |
| `F1-03` | Timestamp mentah MT5/CSV HFM adalah UTC murni (asumsi `core/feature_engine.py:104` & `ml_pipeline/feature_engineering.py`) | 90.000 bar + live tick + 5 rezim DST | Live tick `2026-12-29` = `+2.000 jam` vs UTC; lag vs Yahoo `GC=F` 1H & NFP = **`+3h` (musim panas EEST)** & **`+2h` (musim dingin EET + minggu gap DST Mar & Okt)**. HFM memakai **`Europe/Athens` (DST Eropa)**, bukan UTC & bukan DST AS | **TERBANTAH** | `02_audit_mt5_readonly.py`, `02b_probe_mt5_m5_depth.py`, `05d_atomic_clock_proof.py` |
| `F1-04` | Server MT5 HFM (`HFMarketsGlobal-Demo4`) menyediakan histori resmi M5 >= 5 tahun | ~100.718 bar M5 | Server membatasi histori pada ~100.000 bar per timeframe: M5 hanya ~17 bulan (`2025-07-28 .. 2026-12-29`; `pos=100,000` -> 0 bar), M15 ~4.25 th, H1 ~8.5 th, D1 ~9.2 th | **TERBANTAH** | `02_audit_mt5_readonly.py`, `02b_probe_mt5_m5_depth.py` |
| `F1-05` | Kolom makro `dxy`, `us10y`, `vix` di data M5 membocorkan masa depan (look-ahead bias sebelum close pasar AS) | 838 hari (234 pra-holdout M5/M15/H1 + 604 D1) | `XAUUSD_M5.csv` **tidak memiliki** kolom makro. Di `XAUUSD_10Y_RL.csv.gz`, **0/838 hari bocor**: 100% sudah `shift(1)` (bahkan baris 0 `2016-01-04` = close `2015-12-31`), berubah pukul `22:00`/`23:00 UTC` (`05:00`/`06:00 WIB`), **+1.0 s/d +2.0 jam SETELAH close resmi ICE/CBOE**. Namun **tetap dilarang di Fase 3** & tidak bernilai intraday M5 (beku 23 jam/hari) | **TERBANTAH** (bukan look-ahead, namun tidak layak untuk Fase 3 / sinyal intraday M5) | `03c_macro_ground_truth.py`, `03d_macro_edge_cases.py` |
| `F1-06` | Klaim FAQ HistData.com bahwa XAUUSD M1 memakai zona waktu "EST konstan tanpa DST (UTC-5)" | 2.225.189 bar M1 (2020–2026) | Terbukti **SALAH** di 19 rilis NFP 2020–2025 & 5 rezim DST 2025–2026 vs Yahoo `GC=F` 1H: musim panas Eropa = `-4.0h`, musim dingin & gap DST = `-5.0h`. Formula aktual: `Europe/Athens - 7 jam` | **TERBANTAH** | `05d_atomic_clock_proof.py`, `05e_check_histdata_dst_years.py` |
| `F1-07` | Data eksternal HistData.com M1->M5 (6.41 tahun, `2020-01 .. 2026-05`, legal/bebas untuk backtest) akurat terhadap harga HFM | 52.648 pasangan return M5 + 9.26M tick Okt 2025 | Setelah koreksi zona waktu terbukti: match `99.77%`, `r = 0.997878` (`R² = 0.9958`), `ρ = 0.997310`, kesesuaian arah `98.46%`, lag = `0.0h` di semua 5 rezim DST, basis Bid `+$0.165/oz` dijelaskan tepat oleh selisih half-spread. **Keterbatasan:** HistData 2023 hilang ~9.000 bar M5 & M1 tanpa kolom spread | **TERBUKTI** (dengan catatan keterbatasan 2023 & tanpa spread) | `05_download_and_validate_histdata.py` |
| `F1-08` | Blok holdout 6 bulan terakhir (`2026-06-07 .. 2026-12-07`) bersih secara struktural & terkunci SHA256 | 35.722 bar holdout | 0 error OHLC, 0 duplikat, 0 gap intraday, SHA256 terkunci. **Peringatan kontaminasi:** 100% `trade_outcomes.csv`, 85.36% `trade_outcomes_backtest.csv`, & split latih 85% `hfm-trader:3b` (`M5` s/d `2026-09-22 17:00 UTC`) masuk ke zona holdout | **TERBUKTI** | `04_create_holdout_lock.py`, `01c_audit_trade_timestamps.py`, `06_build_percobaan_and_verify.py` |

---

## 2. Lingkungan Riset (`riset/.venv/`) & Peringatan Teknis Pandas 3

Lingkungan terisolasi dibuat di `riset/.venv/` dengan `python -m venv riset\.venv` (Python 3.14.4) berisi:
- `pandas==3.1.2`, `numpy==2.6.0`, `scipy==1.18.1`, `requests==2.34.2`, `MetaTrader5==5.0.6231`.

> **PERINGATAN WAJIB UNTUK FASE 2–8 (Breaking Change Pandas 3.x):**  
> Di `pandas 3.1.2`, `pd.to_datetime(epoch, unit="s")` menghasilkan dtype **`datetime64[s]`** (resolusi detik) dan parsing string menghasilkan **`datetime64[us]`** (mikrodetik), **BUKAN `datetime64[ns]`** seperti Pandas 2.x! Jangan pernah menulis `.astype("int64") // 10**9` untuk mengambil Unix epoch; selalu gunakan rumus independen-resolusi:  
> `((dt_utc - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")`.

---

## 3. Audit Menyeluruh Dataset Lokal (`hfm_trading_bot/ml_pipeline/data/`)

### 3.1 Inventaris File OHLC

| File | Baris | Rentang Raw Server / UTC | Durasi | Kolom | Duplikat | Error OHLC (`H<L`, `H<max`, `L>min`, `<=0`, `NaN`) | Gap Intraday Tak Terjelaskan | Catatan Kritis |
|---|---:|---|---:|---|---:|---:|---:|---|
| `XAUUSD_M5.csv` | 90.000 | `2025-08-28 13:50` -> `2026-12-07 02:45` (server EET/EEST) | 465.54 hari (~15.3 bln) | `time,open,high,low,close,tick_volume,spread,real_volume` | 0 | 0 | 0 | Bar terakhir (`2026-12-07 02:45`) **unclosed/forming** (`89.999` bar tertutup); **tanpa kolom makro** |
| `XAUUSD_M15.csv` | 60.000 | `2024-05-22 01:30` -> `2026-12-07 02:45` (server EET/EEST) | 929.05 hari (~30.5 bln) | `time,open,high,low,close,tick_volume,spread,real_volume` | 0 | 0 | 0 | Bar terakhir (`2026-12-07 02:45`) **unclosed/forming** (selisih $15.22 vs `10Y_RL[M15]`) |
| `XAUUSD_10Y_RL.csv.gz` | 254.508 | `2016-01-04` -> `2026-12-08` (**campuran TZ!**) | ~10.9 th | `time,open,high,low,close,volume,timeframe,dxy_close,dxy_chg1,dxy_chg5,us10y,us10y_chg_bps,vix,vix_chg1` | 0 per TF (`10.000+` antar TF) | 0 | 0 | **Campuran 4 TF, 2 instrumen (Futures & Spot), 2 zona waktu, tanpa kolom `spread`** |

### 3.2 Bukti Komposisi Campuran `XAUUSD_10Y_RL.csv.gz`

| Slice `timeframe` | Baris | Porsi | Rentang Timestamp Mentah | Median `dt` | Bar Non-2-Desimal (`float32` Yahoo) | Sumber & Zona Waktu Aktual |
|---|---:|---:|---|---:|---:|---|
| `D1` | 604 | 0.24% | `2016-01-04 00:00` -> `2018-05-31 00:00` | 86.400s | **489 / 604** | Yahoo Finance `GC=F` (COMEX Gold Futures), **UTC midnight** |
| `H1` | 53.906 | 21.18% | `2017-10-11 08:00` -> `2026-12-08 09:00` | 3.600s | 0 | HFM MT5 Spot `XAUUSD`, **`Europe/Athens` (UTC+2/+3)** |
| `M15` | 99.999 | 39.29% | `2022-09-08 08:15` -> `2026-12-08 09:30` | 900s | 0 | HFM MT5 Spot `XAUUSD`, **`Europe/Athens` (UTC+2/+3)** |
| `M5` | 99.999 | 39.29% | `2025-07-10 15:30` -> `2026-12-08 09:40` | 300s | 0 | HFM MT5 Spot `XAUUSD`, **`Europe/Athens` (UTC+2/+3)** |

Temuan forensik tambahan pada `XAUUSD_10Y_RL.csv.gz`:
1. **Tumpang tindih instrumen Futures vs Spot (159 hari, `2017-10-11 .. 2018-05-31`):** `D1` (`GC=F` Futures) dan `H1` (Spot HFM) tumpang tindih selama 7.6 bulan dengan selisih close (`D1 - H1`) median `-$0.76/oz`, p95 absolut `$5.74/oz`, ekstrem `-$13.79` s/d `+$14.37/oz`.
2. **Campuran zona waktu dalam 1 kolom `time`:** Baris `D1` berkode UTC, sedangkan `H1`/`M15`/`M5` berkode server `Europe/Athens` (UTC+2/+3) tanpa penanda zona waktu.
3. **Overlap penuh `XAUUSD_M5.csv` di dalam `10Y_RL[M5]`:** Seluruh 90.000 timestamp `XAUUSD_M5.csv` ada di `10Y_RL[M5]` (plus 9.999 bar ekstra di awal `2025-07-10..2025-08-28` dan di akhir `2026-12-07..2026-12-08`). Satu-satunya bar yang OHLC-nya berbeda di antara 90.000 bar tumpang tindih adalah bar terakhir `2026-12-07 02:45` (`close 3808.05` vs `3807.45`, `tick_volume 1.179` vs `2.201` di MT5) — membuktikan bar terakhir `XAUUSD_M5.csv` dan `XAUUSD_M15.csv` diambil saat candle belum tutup!

### 3.3 Audit Gap, Spike Ekstrem, dan Anomali pada `XAUUSD_M5.csv`

- **Gap (`total = 331`):** 66 weekend gap + 237 rollover harian standar (`23:55 -> 01:00` sebanyak 233x; `22:55 -> 00:00` sebanyak 4x saat gap DST Okt 2026) + 28 gap penutupan libur / gap DST 2 jam (`2025-09-01` Labor Day, `2025-10-27..30` gap DST Okt 2025, `2025-11-27` Thanksgiving, `2025-12-31..2026-01-02` Tahun Baru, `2026-01-19` MLK, `2026-02-16` Presidents' Day, `2026-03-09..26` gap DST Mar 2026, `2026-05-25` Memorial Day, `2026-09-07` Labor Day, `2026-11-26` Thanksgiving). **0 gap intraday pasar yang tidak terjelaskan.**
- **Anomali Tahun Baru (`2026-01-01`):** Terdapat 4 bar *ghost* single-tick (`tick_volume = 1`, `range = $0.00`, spread 34–63 pts) pada pukul `15:25`, `15:30`, `17:25`, `17:30` server (`13:25`, `13:30`, `15:25`, `15:30` UTC). Seluruh 8 bar `zero_range` di `XAUUSD_M5.csv` adalah single-tick (`tick_volume = 1`) di hari libur AS (Thanksgiving, Malam Natal, Tahun Baru, Memorial Day, Juneteenth).
- **Bar Range Ekstrem `> 2.0%` (`9` bar di M5: 8 pra-holdout, 1 holdout; maks `3.4692%`):** Seluruhnya valid secara struktur OHLC (`ohlc_valid = True`), dengan `tick_volume` sangat tinggi (`806` s/d `2.888` tick per 5 menit) dan spread `36–45` pts — mencerminkan gejolak volatilitas pasar nyata (mis. `2026-01-29 15:25–15:35 UTC`, `2026-02-01 23:00 UTC` pembukaan pekan, `2026-03-23 11:05 UTC`, `2026-09-04 12:30 UTC` rilis NFP). **Tidak ditemukan corrupt price glitch (`continuous_open_gap > 2%` = 0 bar).**

### 3.4 Inventaris File Trade, Backtest & JSON Lainnya (`ml_pipeline/data/`)

| File | Baris | Simbol | Rentang Waktu Mentah (MT5 Server) | Duplikat Ticket | Overlap ke Zona Holdout (`>= 2026-06-07`) | Catatan Audit |
|---|---:|---|---|---:|---:|---|
| `trade_outcomes.csv` | 456 | XAUUSD | `2026-08-19 03:00` -> `2026-12-23 16:52` | 0 | **100.0% (456/456)** | Timestamp terbukti **MT5 server time** (`median err $2.34` vs `$18.22` jika UTC); 10 trade setelah `2026-12-07`; 0 `holding_seconds < 0`. **SELURUHNYA DI DALAM/SETELAH HOLDOUT — JANGAN DIPAKAI TUNING!** |
| `trade_outcomes_backtest.csv` | 43.734 | XAUUSD (M5) | `2026-05-22 09:35` -> `2026-09-02 03:05` | 0 | **85.36% (37.331)** | Harga masuk cocok `$0.00` terhadap close `XAUUSD_M5.csv` pada MT5 server time; sebagian besar di zona holdout |
| `trade_outcomes_backtest_XAUUSD_M15.csv` | 52.750 | XAUUSD (M15) | `2025-10-27 09:15` -> `2026-09-02 03:30` | 0 | **26.80% (14.138)** | MT5 server time |
| `trade_outcomes_backtest_XAUUSD_H1.csv` | 49.465 | XAUUSD (H1) | `2023-04-14 16:00` -> `2026-09-02 02:00` | 0 | **8.07% (3.993)** | MT5 server time |
| `trade_outcomes_backtest_BTCUSD_{M5,M15,H1}.csv` | 165.122 | BTCUSD | `2023-04` -> `2026-09-02` | 0 per file | Ya | Di luar instrumen XAUUSD |
| `master_strategy_outcomes.csv` | 311.071 | BTCUSD + XAUUSD | `2023-04-14` -> `2026-09-02` | **255.689** | Ya | Gabungan mentah 6 file backtest oleh `consolidator.py` tanpa kolom timeframe & menabrakkan nomor ticket (`100001..`) |
| `strategy_signals.csv` | 14 | XAUUSD | `2026-08-21T03:00Z` -> `12:30Z` | N/A | **100%** | Hanya 14 baris sampel 1 hari (`SNR`, `FVG`), format ISO UTC |
| `strategy_{presets,regime_matrix,trust_scores}.json`, `llm_survival_stats.json` | 4 file | — | Terakhir diubah `Sep–Des 2026` | — | Ya (turunan `master_strategy_outcomes`) | Metadata/preset legacy; **jangan dipakai sebagai prior di Fase 3/5** karena mengandung data holdout |

---

## 4. Audit Read-Only MT5 HFM & Bukti Zona Waktu / DST

### 4.1 Kedalaman Histori & Spesifikasi MT5 HFM (`HFMarketsGlobal-Demo4`)

Diperiksa read-only via `02_audit_mt5_readonly.py` dan `02b_probe_mt5_m5_depth.py` pada `2026-12-29T10:59:39Z`:
- **Server & Simbol:** `HFMarketsGlobal-Demo4` (`HF Markets (SV) Ltd.`, akun DEMO `trade_mode=0`, mata uang `IDR`), simbol aktif `XAUUSD` (`digits=2`, `point=0.01`, `contract_size=100 oz`, `stops_level=0`, `freeze_level=8`, `swap_long=-65.66`, `swap_short=0.0`, `triple_swap=Rabu (3)`).
- **Kedalaman Histori Resmi HFM (chunked `copy_rates_range` & `copy_rates_from_pos`):**
  - `M1`: ~50.000+ bar dalam 1 tarikan (`2026-11-05 .. 2026-12-29`).
  - `M5`: **batas keras server ~100.000 bar** (`100.718` bar dalam tarikan setengah-tahunan: `2025-07-28 01:45 .. 2026-12-29 13:00` server = **~17 bulan**; `copy_rates_from_pos(pos=100000)` mengembalikan `0` bar!).
  - `M15`: **batas keras server ~100.000 bar** (`100.001` bar: `2022-09-28 .. 2026-12-29`, ~4.25 tahun).
  - `H1`: 50.000+ bar (`2018-07-02 .. 2026-12-29`, 8.49 tahun).
  - `D1`: 2.379 bar (`2017-10-11 .. 2026-12-29`, 9.22 tahun).
- **Kesimpulan:** MT5 HFM sendiri **tidak dapat menyediakan histori M5 >= 5 tahun** (`TERBANTAH`).

### 4.2 Bukti 3-Lapis Zona Waktu Server HFM = `Europe/Athens` (DST Eropa, BUKAN UTC)

1. **Jam Live MT5 (`2026-12-29`, musim dingin):** `local_utc = 10:59:39.9Z`, `mt5_tick.time = 12:59:38` -> selisih persis **`+2.000 jam` (EET UTC+2)**.
2. **Pergeseran Jam Rollover pada Tepat Minggu Selisih DST Eropa vs AS:**
   - Sepanjang musim normal (baik musim dingin EET+EST maupun musim panas EEST+EDT), penutupan harian NY 17:00 ET jatuh tepat di `00:00` server -> rollover tercatat **`23:55 -> 01:00`**.
   - Pada **3 jendela tepat saat Eropa dan AS berbeda status DST**:
     - `2025-10-27 .. 2025-10-30` (EU mundur ke UTC+2 pada 26 Okt; AS baru mundur 2 Nov): rollover bergeser ke **`22:55 -> 01:00`** (`delta = 125 menit`).
     - `2026-03-09 .. 2026-03-26` (AS maju ke EDT pada 8 Mar; EU baru maju 29 Mar): rollover bergeser ke **`22:55 -> 01:00`** selama tepat 3 pekan (`delta = 125 menit`).
     - `2026-10-26 .. 2026-10-29` (EU mundur ke UTC+2 pada 25 Okt; AS baru mundur 1 Nov): rollover bergeser ke **`22:55 -> 00:00`** (`delta = 65 menit`).
3. **Verifikasi Jam Atomik US NFP (08:30 ET) & Korelasi Lag vs Yahoo `GC=F` 1H True UTC (`05d_atomic_clock_proof.py`):**

| Periode Uji (UTC) | Status DST | Offset HFM Mentah vs Yahoo UTC | Pearson `r` (H1) | Offset HistData Mentah vs Yahoo UTC | Pearson `r` (H1) |
|---|---|---:|---:|---:|---:|
| `2025-09-01 .. 2025-10-24` | Musim Panas (EU+AS DST) | **`+3h`** | 0.9234 | **`-4h`** | 0.9202 |
| `2025-10-26 .. 2025-11-01` | Gap Okt (EU Std, AS DST) | **`+2h`** | 0.9744 | **`-5h`** | 0.9922 |
| `2025-11-05 .. 2026-03-06` | Musim Dingin (EU+AS Std) | **`+2h`** | 0.9769 | **`-5h`** | 0.9755 |
| `2026-03-09 .. 2026-03-27` | Gap Mar (EU Std, AS DST) | **`+2h`** | 0.9843 | **`-5h`** | 0.9910 |
| `2026-03-30 .. 2026-05-31` | Musim Panas (EU+AS DST) | **`+3h`** | 0.9891 | **`-4h`** | 0.9882 |

> **Dampak Bug Kode Produksi:** `core/feature_engine.py:104` (`pd.to_datetime(df["time"], unit="s", utc=True)`) dan `ml_pipeline/feature_engineering.py:55-82` (`extra_session_tokyo/london/ny`) mengasumsikan epoch MT5 adalah UTC, sehingga **seluruh label sesi bergeser 2 jam (musim dingin) hingga 3 jam (musim panas)**! Seluruh fase riset WAJIB mengonversi timestamp MT5/CSV HFM dengan:  
> `pd.to_datetime(df["time"], unit="s").dt.tz_localize("Europe/Athens", ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")`.

---

## 5. Audit Kebocoran Masa Depan (Look-Ahead Leakage) Kolom Makro `dxy`, `us10y`, `vix`

### 5.1 Lokasi & Pembuktian Waktu Perubahan

1. **`XAUUSD_M5.csv` TIDAK memiliki kolom `dxy`, `us10y`, atau `vix`** (hanya OHLCV + spread). Kolom makro (`dxy_close`, `dxy_chg1`, `dxy_chg5`, `us10y`, `us10y_chg_bps`, `vix`, `vix_chg1`) hanya ada di `XAUUSD_10Y_RL.csv.gz`.
2. **Jam perubahan nilai makro per hari pada slice M5 (`n = 357` hari perubahan):**
   - Server time mentah HFM: **`01:00`** (351 hari), **`00:00`** (5 hari saat gap DST Okt 2026), `15:30` (1 hari, pembukaan Tahun Baru 1 Jan 2026).
   - **True UTC:** **`22:00 UTC`** (225 hari, musim panas EDT) dan **`23:00 UTC`** (131 hari, musim dingin EST), plus `12:30 UTC` (1 Jan).
   - **WIB (UTC+7):** **`05:00 WIB`** (musim panas) dan **`06:00 WIB`** (musim dingin).
3. **Jadwal penutupan resmi pasar AS (sumber Yahoo Finance `DX-Y.NYB`, `^TNX`, `^VIX`):**
   - `^TNX` (US 10Y Yield): `16:00 ET` (`20:00 UTC` EDT / `21:00 UTC` EST).
   - `^VIX` (CBOE VIX): `16:15 ET` (`20:15 UTC` EDT / `21:15 UTC` EST).
   - `DX-Y.NYB` (ICE US Dollar Index): `17:00 ET` (`21:00 UTC` EDT / `22:00 UTC` EST; Yahoo memetakan close harian `16:00–17:00 ET`).

### 5.2 Hasil Uji Langsung Hari-per-Hari vs Ground-Truth Yahoo Finance (`03c` & `03d`)

| Slice & Periode | Kolom | Total Hari | Cocok Close `D-1` (atau flat) | Cocok `D-2` (Libur AS) | Cocok Close Hari `D` (BOCOR) | Cocok Masa Depan `D+1` (BOCOR) | Melanggar Jam Close AS (True UTC) | Margin Min Setelah Close AS |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `M5/M15/H1` pra-holdout (`2025-07-11 .. 2026-06-05`) | `dxy_close` | 234 | 228 | 6 | **0** | **0** | **0** | **`+1.00 jam`** |
| `M5/M15/H1` pra-holdout | `us10y` | 234 | 228 | 6 | **0** | **0** | **0** | **`+2.00 jam`** |
| `M5/M15/H1` pra-holdout | `vix` | 234 | 227 | 7 | **0** | **0** | **0** | **`+1.75 jam`** |
| `M5` pra-holdout (kolom perubahan) | `dxy_chg1`, `us10y_chg_bps`, `vix_chg1` | 233 | 226–228 | 5–7 | **0** | **0** | **0** | `>= +1.00 jam` |
| `D1` (`2016-01-04 .. 2018-05-31`) | `dxy_close`, `us10y`, `vix` | 604 | 601–604 | 0–2 | **0** | **0** | **0** | `>= +2.00 jam` |

- Bahkan pada **baris pertama `D1` (`2016-01-04`)**, nilai yang tercatat (`dxy=98.63`, `us10y=2.269`, `vix=18.21`) adalah **tepat close `2015-12-31`** (bukan `bfill` dari `2016-01-04` yang bernilai `98.87 / 2.245 / 20.70`!).
- Ke-6 hari ber-lag 2 hari perdagangan (`2025-09-01`, `2025-11-27`, `2026-01-01`, `2026-01-19`, `2026-02-16`, `2026-05-25`) seluruhnya adalah **hari libur federal AS** (lebih konservatif, bukan bocor).
- Pada 5 hari anomali jam `00:00` server (`2026-10-26..30`), `00:00 EET = 22:00 UTC`, yang tetap **+1.0 jam SETELAH** penutupan ICE `21:00 UTC` (EDT).

### 5.3 Putusan Tegas untuk Fase 3 & Fase 5

- **Status hipotesis look-ahead leakage:** **`TERBANTAH`** (0/838 hari bocor; secara temporal kausal karena sudah `shift(1)` dan baru aktif 1–2 jam sesudah close resmi bursa AS).
- **Putusan pemakaian di Fase 3:** **DILARANG.** `XAUUSD_M5.csv` tidak memuat kolom makro dan sistem live (`agent_desk/desk/agents.py:241`, `market.py`) tidak pernah menyuplai DXY/US10Y/VIX ke sinyal quant maupun LLM.
- **Putusan pemakaian di Fase 5:** **TIDAK DIREKOMENDASIKAN sebagai fitur intraday M5.** Meski tidak bocor masa depan, nilai harian membeku selama 23 jam/hari (~276 bar M5 berurutan) sehingga nol daya tangkap terhadap kejutan intraday London/NY, tertinggal 1 hari ekstra saat libur AS, dan menambah ketergantungan feed eksternal Yahoo Finance di luar MT5 HFM. Bila Fase 5 ingin menguji *regime filter* harian berbasis close `D-1`, secara kausal **aman** asalkan hanya diperbarui setelah `22:00/23:00 UTC`, tetapi harus dicatat biaya/kompleksitas infrastruktur tambahan.

---

## 6. Sumber Data Eksternal >= 5 Tahun & Validasi Silang terhadap HFM

### 6.1 Audit Lisensi & Akses Nyata Sumber Kandidat (Diverifikasi 2026-12-29)

| Sumber | Rentang Tersedia | Status Akses & Lisensi/Terms Nyata | Keputusan |
|---|---|---|---|
| **HistData.com** (`histdata.com`) | **2009–2026** (18 tahun M1 & Tick) | `200 OK`, tanpa CAPTCHA/login. Diverifikasi langsung di `f-a-q/`, `about-us/`, `data-files-detailed-specification/`, `robots.txt` (hanya disallow `/wp-admin/`): dibagikan gratis bagi trader/developer untuk backtest (*"shared for free to help you out testing your own/bought strategies"*, *no warranty / use at your own risk*). | **DIPILIH & DIUNDUH** (`2020-01 .. 2026-05`, 6.41 tahun, strictly pra-holdout!) |
| **Dukascopy** (`dukascopy.com`, `datafeed.dukascopy.com`) | 2003–2026 (tick `.bi5`) | **Gagal diakses:** `SSLCertVerificationError: Hostname mismatch` pada kedua domain (indikasi blokir/pengalihan DNS ISP lokal terhadap domain broker forex asing). Tidak mem-bypass jaringan; dilaporkan jujur. | **TIDAK TERSEDIA DI LINGKUNGAN INI** |
| **HuggingFace** (`Nomancryinprod/xauusd-gold-price-historical-data-2004-2025`) | 2004–2025 (JSONL) | `200 OK` (API/README), namun **tidak memiliki field `license` di `cardData`**, merupakan mirror sekunder dari Kaggle `novandraanugrah`, tidak mendokumentasikan broker sumber/zona waktu, dan berhenti 2025. | **DITOLAK** (provenance & lisensi tidak sejelas HistData) |
| **MT5 HFM** (`HFMarketsGlobal-Demo4`) | M5 hanya ~17 bln | Terbatas cap server 100.000 bar (`2025-07-28 .. 2026-12-29`). | **TIDAK CUKUP UNTUK >=5 TH M5** |

### 6.2 Dataset Eksternal Terkonsolidasi (`6.41 Tahun`, Pra-Holdout)

- **File:** `riset/fase1_data/external/XAUUSD_M5_histdata_2020_202605_utc.csv.gz`
- **SHA256:** `da9d20f0f92f38e19a5824d90111e00ef8c0993895449c9e3420651edb87a6b0`
- **Cakupan:** `2020-01-01T23:00:00+00:00` s/d `2026-06-01T03:55:00+00:00` (**2.342,20 hari / 6,41 tahun**), hasil resample kausal dari **2.225.189 bar M1** menjadi **445.166 bar M5 True UTC**.
- **Isolasi Holdout:** **0 bar** `>= 2026-06-07T00:00:00Z` (diverifikasi assert di `06_build_percobaan_and_verify.py`).
- **Integritas:** 0 duplikat, 0 NaN, 0 `H<L`, 0 `H<max(O,C)`, 0 `L>min(O,C)`, 0 harga `<= 0`; `0.111%` (492) bin M5 terbentuk dari `<5` bar M1 (kolom `m1_bars` disimpan agar Fase 5 dapat menyaring jika perlu).
- **Temuan Forensik Kritis (Bug FAQ HistData):** Audit NFP 2020–2025 (`05e`) dan Yahoo `GC=F` 1H (`05d`) membuktikan FAQ HistData (*"EST without DST"*) **SALAH** untuk XAUUSD. Tanpa koreksi, korelasi return M5 vs HFM anjlok ke `r = 0.7336` karena meleset 1 jam sepanjang musim panas. Dengan konversi terbukti `(dt_raw + 7h) -> tz_localize("Europe/Athens") -> tz_convert("UTC")`, lag = `0.0 jam` di semua 5 rezim DST!

### 6.3 Validasi Silang HistData True-UTC M5 vs HFM `XAUUSD_M5.csv` (Overlap Pra-Holdout)

Periode tumpang tindih: `2025-08-28T10:50:00Z .. 2026-06-01T03:55:00Z` (`52.969` bar HFM vs `53.133` bar HistData):

| Metrik Validasi Silang | Hasil Terukur | Interpretasi |
|---|---:|---|
| Bar M5 cocok (exact timestamp True UTC) | **52.846 / 52.969 (99.768%)** | Cakupan tumpang tindih sangat tinggi |
| Pasangan return kontinu (`dt = 300s`) | **52.648** | — |
| Korelasi Pearson return log M5 (`r`) | **0.997878** (`R² = 0.99576`) | Hampir identik pada skala M5 |
| Korelasi Spearman return log M5 (`ρ`) | **0.997310** | Kuat dan tahan outlier |
| Kesesuaian tanda arah bar (`sign agreement`) | **98.464%** | — |
| Persentil-95 selisih return absolut | **0.845 bps** | — |
| Basis harga Bid (`HFM_close - HistData_close`) | Median **`+$0.165/oz`** (IQR `+$0.085..+$0.255`, p95 abs `$0.482` / `1.06 bps`, maks abs `$22.30`) | Mid-price hampir identik (~$0.01/oz); selisih Bid berasal dari perbedaan spread broker |
| Korelasi range bar `(H-L)` & rasio median | `r = 0.997475`; rasio HFM/HistData = **`0.9873`** (`$4.45` vs `$4.52`) | Struktur volatilitas M5 sangat sebangun |
| **Perbandingan Spread (Sampel Tick Okt 2025, `n = 9.259.985` tick, `6.204` bar M5 overlap)** | Median tick spread HistData = **`$0.677/oz`** (p95 `$1.080`; min-bar median `$0.297`) vs HFM M5 median = **`$0.320/oz`** (p95 `$0.390`) | Beda half-spread `($0.677 - $0.320)/2 = +$0.1785/oz` cocok nyaris persis dengan basis Bid `+$0.165/oz`! |

### 6.4 Keterbatasan Jujur Dataset Eksternal HistData

1. **Tahun `2023` mengalami dropout intraday:** Jumlah bar M5 tahun 2023 hanya **61.794 bar** (dibanding `70.686–71.133` bar/tahun pada 2020, 2021, 2022, 2024, 2025) dengan **745 gap 5m–4h** (vs normal `201–209`/tahun), sehingga ~9.000 bar M5 (~12.8% tahun 2023) hilang akibat jeda 1–2 jam sporadis di arsip HistData 2023. Fase 5 wajib mendeteksi `diff(time_utc) > 300` agar simulasi tidak menjembatani posisi melewati jam hilang!
2. **Tanpa kolom spread pada file M1:** HistData M1 hanya merekam harga Bid (`volume=0`). Fase 5 wajib menerapkan skenario biaya resmi HFM dari Fase 2 (`cost_scenarios.json`), bukan spread nol.
3. **Tanpa garansi komersial (*as-is*):** Sumber gratis komunitas, cocok sebagai uji ketahanan multi-tahun (*pre-holdout walk-forward*), sementara ujian akhir Fase 7 WAJIB memakai data resmi HFM `XAUUSD_M5.csv`.

---

## 7. Penguncian Blok Holdout 6 Bulan Terakhir (`holdout_lock.json`)

Blok holdout dikunci pada **tepat 6 bulan kalender terakhir** dari dataset utama `XAUUSD_M5.csv` (setelah membuang 1 bar terakhir yang terbukti forming/unclosed) dengan batas akhir pekan bersih:

- **File kunci:** `riset/fase1_data/holdout_lock.json` (`SHA256: 31ada2aeadd2590c6036f27a38989ae28628a004ff2b3ec42532e2cc022ce036`) & `riset/fase1_data/holdout_lock.sha256`
- **Cutoff Tegas (UTC):** `true_utc >= 2026-06-07T00:00:00+00:00` (Hari Minggu — nol trade terpotong di tengah hari!)
- **Train/Validation HFM M5 (`54.277` bar, `281.42` hari):**
  - `train_val_start_utc`: `2025-08-28T10:50:00+00:00` (server `2025-08-28T13:50:00`, epoch `1756389000`)
  - `train_val_end_utc`: `2026-06-05T20:55:00+00:00` (server `2026-06-05T23:55:00`, epoch `1780703700`)
  - `train_val_block_csv_sha256`: `c26b44d6d9569af3b86ab87cf97aa31b7fe4c723653b12f3d18790018193ec4f`
- **Holdout Terkunci HFM M5 (`35.722` bar, `182.11` hari — HANYA audit integritas, 0 statistik return/arah!):**
  - `holdout_start_utc`: `2026-06-07T22:00:00+00:00` (server `2026-06-08T01:00:00`, epoch `1780880400`)
  - `holdout_end_utc`: `2026-12-07T00:40:00+00:00` (server `2026-12-07T02:40:00`, epoch `1796611200`)
  - Integritas blok holdout: `0` duplikat, `strictly_increasing=True`, `0` NaN/OHLC invalid, `0` gap intraday (`300s < dt < 3000s`).
  - `holdout_block_csv_sha256`: `2a35f8cfd1c478b9c26373d10a4b4dad06abe88ad16a0c637beb089928e8d713`
  - `XAUUSD_M5_csv_sha256`: `9810a0f400ef1c80e9e9f763bb619b50c121f042238bbaac712ee6daed09ef6e`
- **Bar Ekstra MT5 (`2026-12-07 .. 2026-12-29`):** Ikut dilarang disentuh pada Fase 2, 3, 5, dan 6.

### Peringatan Kontaminasi Model AI (`hfm-trader:3b`) untuk Fase 6 & 7

Di `colab_rl_grpo_qwen25_3b.ipynb`, setiap timeframe di `XAUUSD_10Y_RL.csv.gz` di-split `85% train / 15% OOS` secara terpisah. Berdasarkan timestamp saja (tanpa melihat OHLC/return), batas akhir 85% data latih `hfm-trader:3b` adalah:
- `D1`: `2018-01-18T00:00:00Z`
- `H1`: `2025-07-25T14:00:00Z`
- `M15`: `2026-04-22T12:00:00Z`
- **`M5`: `2026-09-22T17:00:00Z`** -> **MENCEMARI ~3.5 BULAN PERTAMA BLOK HOLDOUT (`2026-06-07 .. 2026-09-22`) KHUSUS UNTUK EVALUASI `hfm-trader:3b`!**

Implikasi tegas:
- Untuk strategi kuantitatif murni (Fase 3, 5, 7 tanpa `hfm-trader:3b`): seluruh 6 bulan holdout (`2026-06-07 .. 2026-12-07`) **100% bersih**.
- Untuk evaluasi model AI `hfm-trader:3b` (Fase 6 & 7): periode `<= 2026-09-22T17:00:00Z` **TERCEMAR IN-SAMPLE**; hanya periode **`> 2026-09-22T17:00:00Z`** (`~2.5 bulan` di `XAUUSD_M5.csv`, atau s/d `2026-12-29` di MT5 jika dibuka resmi di Fase 7) yang benar-benar *out-of-sample* bagi bobot model tersebut.

---

## 8. Cara Mengulang dari Nol (Reproducibility)

Jalankan perintah berikut dari `d:\trading + github` (PowerShell):

```powershell
# 1. Buat venv terisolasi (jika belum ada)
python -m venv riset\.venv
riset\.venv\Scripts\python.exe -m pip install pandas numpy scipy requests MetaTrader5

# 2. Jalankan seluruh rangkaian audit Fase 1 (100% read-only terhadap repo & MT5)
$PY = "riset\.venv\Scripts\python.exe"
& $PY riset\fase1_data\01_audit_local_data.py
& $PY riset\fase1_data\01b_audit_anomalies_and_10yrl.py
& $PY riset\fase1_data\01c_audit_trade_timestamps.py
& $PY riset\fase1_data\02_audit_mt5_readonly.py
& $PY riset\fase1_data\02b_probe_mt5_m5_depth.py
& $PY riset\fase1_data\03c_macro_ground_truth.py
& $PY riset\fase1_data\03d_macro_edge_cases.py
& $PY riset\fase1_data\04_create_holdout_lock.py
& $PY riset\fase1_data\05a_check_external_sources.py
& $PY riset\fase1_data\05_download_and_validate_histdata.py
& $PY riset\fase1_data\05d_atomic_clock_proof.py
& $PY riset\fase1_data\05e_check_histdata_dst_years.py
& $PY riset\fase1_data\06_build_percobaan_and_verify.py
```

Seluruh keluaran JSON/CSV/SHA256 tersimpan di `riset/fase1_data/` (`audit_local_data.json`, `audit_anomalies_and_10yrl.json`, `audit_trade_timestamps.json`, `audit_mt5_readonly.json`, `audit_mt5_depth_and_dst.json`, `audit_macro_ground_truth.json`, `audit_macro_edge_cases.json`, `holdout_lock.json`, `holdout_lock.sha256`, `audit_external_histdata.json`, `audit_atomic_clock_proof.json`, `audit_histdata_dst_all_years.json`, `percobaan_fase1.csv`, dan `external/XAUUSD_M5_histdata_2020_202605_utc.csv.gz`).
