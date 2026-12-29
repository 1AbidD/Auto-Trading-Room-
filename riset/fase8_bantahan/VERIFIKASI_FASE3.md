# VERIFIKASI INDEPENDEN FASE 3 (`@kuant` — BONGKAR SINYAL SEKARANG) — PENYANGGAH

Tanggal: 2026-12-29 UTC | Mode: READ-ONLY terhadap repo (`git status` = `?? riset/` saja) | Zero sentuhan pada return/arah blok holdout 6 bulan (`true_utc >= 2026-06-07T00:00:00+00:00`).

Script verifikasi independen:
- `riset/fase8_bantahan/verify_fase3_sinyal.py` -> output JSON `riset/fase8_bantahan/verify_fase3_sinyal.json`

---

## Ringkasan Keputusan Audit Fase 3

**Status Akhir:** **LOLOS VERIFIKASI (`PASS` pasca-revisi `#23`) — AMAN LANJUT KE FASE 5**
*(Keempat temuan audit `#18` telah diperbaiki penuh oleh `kuant` dan terverifikasi ulang independen melalui `sim_core.py` `self_test` + `verify_fase3_sinyal.py` dengan `bias_shift_R = 0,0` & `max_single_trade_err_R = 0,0` pada seluruh 6 bucket Stop/OCO, `git status` = `?? riset/` saja, dan 0 sentuhan holdout. Putusan bahwa `run_desk_quant` M5 = **`TERBANTAH`** — tidak dapat dibedakan dari noise acak dan mati oleh biaya eksekusi HFM — kini terverifikasi solid secara metodologi & statistik.)*

---

## 1. Bagian yang LOLOS Verifikasi Independen (100% Terkonfirmasi)

1. **Kepatuhan Holdout Lock & Aturan Keras (`PASS`):** `git status -s` hanya `?? riset/`; `XAUUSD_M5.csv` (`54.277` bar tertutup, `< 2026-06-07T00:00:00Z`) dan `XAUUSD_M5_histdata_2020_202605_utc.csv.gz` (`445.166` bar) terverifikasi bebas holdout; zero akses `.env`, `config.json`, `state.db`, `order_send`.
2. **Paritas Fungsi Asli Repo (`PASS`):** Impor langsung `desk.market`, `desk.agents.run_desk_quant`, dan `desk.tactics_rl.build_tactical_plan` terkonfirmasi (`0` mismatch), `BUY=19.534`, `SELL=19.179`, `HOLD=15.363`, **`vetoed=0` (100% dead code)**, dan HFM `buruk` SL/TP `1,5xATR/2,0R` cocok tepat `-0,1117 R`.
3. **Arah Mentah, Dekomposisi Komponen, & Sensitivitas HistData (`PASS`):** Rumus biaya raw forward return (`open[t+1]` ke `close[t+h]`, BID/ASK + swap) tepat secara aljabar; sensitivitas ex Feb–Jul 2023, ex-2023, dan proporsional-ATR (`13,32% ATR` -> `-0,0983 R`, negatif di 7/7 tahun) terverifikasi solid.
4. **Audit Deskriptif `trade_outcomes.csv` (`PASS`):** Terverifikasi independen `n=456`, **`0` baris `run_desk_quant`**, Kohort A legacy `core/main_loop.py` (`n=434`, WR `54,38%`, `mean_R = -0,0896 R`, `PF = 0,767`, `-Rp 4.318.164`), `AI_ML` `35/35` fallback heuristik, Manual `12` (`-Rp 66,71M`), `magic=99001` `10` (`-Rp 218k`), serta `FeatureSnapshot.time` di `core/feature_engine.py` dikonfirmasi bersumber dari MT5 `Candle.time` (`Europe/Athens`).

---

## 2. Temuan Audit yang WAJIB Diperbaiki `@kuant` Sebelum Clear Fase 3 -> Fase 5

### Temuan 1 — [BUG NYATA] `sim_core.py` Menutup Order `STOP`/`OCO` pada Harga Pra-Entry `opens[k]` Saat `conservative_stop_trigger=True`
- **Lokasi:** `riset/fase3_sinyal/sim_core.py` L375–396 (`simulate_position_exit`) dan L563–568, L611–626 (`execute_tactical_plan`).
- **Akar Masalah:** `execute_tactical_plan` menggabungkan `is_intrabar_stop_bar` dengan `use_close_only_sl` menjadi satu boolean `intrabar = (open_ask < level) and (not conservative_stop_trigger)`. Akibatnya, saat `conservative_stop_trigger=True`, `use_close_only_sl` menjadi `False`, dan pada bar breakout intrabar yang `opens[k] < sl` (BUY_STOP) atau `opens[k] + s_k > sl` (SELL_STOP), baris `base_exit = sl if use_close_only_sl else min(opens[k], sl)` mengeksekusi exit SL pada **`opens[k]` — harga SEBELUM breakout/entry terjadi** — menghasilkan kerugian semu tambahan hingga **`11,09 R`** pada satu trade!
- **Dampak Terukur Independen (`verify_fase3_sinyal.py`, skenario `buruk`):**

| Bucket (`buruk`) | `n_filled` | Trade Kena Bug (`%`) | Angka `sim_core` (Buggy) | Angka SL-First Benar | Bias Error | Max Error 1 Trade |
|---|---:|---:|---:|---:|---:|---:|
| HFM `ROUTER_OCO_CHOSEN` | 2.498 | **530 (`21,22%`)** | `-0,4843 R` | **`-0,4105 R`** | `-0,0738 R` | `1,787 R` |
| HFM `FORCED_STOP_BREAKOUT` | 26.132 | **5.941 (`22,73%`)** | `-0,5769 R` | **`-0,4711 R`** | `-0,1057 R` | `8,207 R` |
| HFM `FORCED_OCO_BRACKET_2WAY` | 34.907 | **8.379 (`24,00%`)** | `-0,5924 R` | **`-0,4925 R`** | `-0,0999 R` | `3,491 R` |
| HistData `ROUTER_OCO_CHOSEN` (step=4) | 5.245 | **1.973 (`37,62%`)** | `-0,9154 R` | **`-0,7863 R`** | `-0,1291 R` | `2,305 R` |
| HistData `FORCED_STOP_BREAKOUT` (step=4) | 51.485 | **19.158 (`37,21%`)** | `-0,9261 R` | **`-0,7821 R`** | `-0,1440 R` | `11,087 R` |
| HistData `FORCED_OCO_BRACKET_2WAY` (step=4) | 69.518 | **26.528 (`38,16%`)** | `-0,9414 R` | **`-0,7932 R`** | `-0,1483 R` | `5,106 R` |

- **Re-Verifikasi Pasca-`#23` (`PASS`):** `is_ib_bar = intrabar_stop_trigger and (k == entry_bar)` dipisahkan dari `conservative_stop_trigger`, `base_exit = sl if is_ib_bar else min(opens[k], sl)` (dan mirror SELL), serta unit test BUY_STOP & SELL_STOP lolos `assert` `r_mult == -1.0`. Re-run `verify_fase3_sinyal.py` membuktikan **`bias_shift_R = 0,0` dan `max_single_trade_err_R = 0,0`** di seluruh 6 bucket Stop/OCO HFM & HistData; seluruh tabel `LAPORAN_FASE3.md` (§1, §4.4, §4.5) dan `percobaan_fase3.csv` (`F3-14`, `F3-15`) cocok hingga 4 desimal.

### Temuan 2 — [KEKELIRUAN STATISTIK] Klaim Monte Carlo Signal-Level `p_2s = 0,008` ("SIGNIFIKAN LEBIH BURUK DARI ACAK") adalah *False Positive* Akibat Mengabaikan Overlap & Autokorelasi Sinyal
- **Lokasi:** `02_sltp_tactics_and_mc.py` L515–590, `LAPORAN_FASE3.md` (§1, §5.1, `F3-16`), dan `percobaan_fase3.csv` (`F3-16`).
- **Akar Masalah:** Sinyal `run_desk_quant` menyala di `71,5%` bar dengan rata-rata run searah **`13,32` bar (HFM) / `13,55` bar (HistData)** serta overlap posisi hingga `288` bar. Sebaliknya, `run_monte_carlo_benchmarks` melempar koin `BUY/SELL` secara **i.i.d. independen per bar**, sehingga galat antar-bar berdekatan saling menghilangkan dan mengecilkan standar deviasi distribusi nol sebesar **2,5x–2,9x lipat**!
- **Pembuktian Kuantitatif Independen (`verify_fase3_sinyal.py`):**

| Dataset & Skenario | `real_mean_R` | MC i.i.d. Fase 3 (`SD` / pct / `p_2s`) | **Circular Shift Penuh** (`SD` / pct / **`p_2s`**) | **Daily-Block Sign-Flip** (`SD` / pct / **`p_2s`**) |
|---|---:|---|---|---|
| **HFM `gross`** | `-0,0181 R` | `0,0075` / `21,85%` / `0,438` | **`0,0188` (2,51x)** / `40,43%` / **`0,809`** | **`0,0208` (2,77x)** / `38,45%` / **`0,770`** |
| **HFM `buruk`** | `-0,1117 R` | `0,0074` / `26,10%` / `0,523` | **`0,0181` (2,45x)** / `43,31%` / **`0,866`** | **`0,0197` (2,66x)** / `41,50%` / **`0,831`** |
| **HistData `gross`** | `-0,0149 R` | `0,0025` / **`0,35%`** / **`0,008`** *(bias!)* | **`0,0068` (2,72x)** / **`21,05%`** / **`0,421`** | **`0,0072` (2,88x)** / **`17,50%`** / **`0,351`** |
| **HistData `buruk`** | `-0,3505 R` | `0,0023` / **`0,25%`** / **`0,006`** *(bias!)* | **`0,0058` (2,52x)** / **`25,66%`** / **`0,513`** | **`0,0059` (2,57x)** / **`14,85%`** / **`0,298`** |

- **Re-Verifikasi Pasca-`#23` (`PASS`):** `02_sltp_tactics_and_mc.py` kini menjalankan *Circular Shift* (`B=2.000`, terverifikasi FFT vs `np.roll`) & *Daily-Block Sign-Flip* (`B=2.000`) sebagai inferensi primer (`HFM buruk p_2s = 0,879`; `HistData gross p_2s = 0,422`, `buruk p_2s = 0,517`, cocok presisi dengan distribusi penuh `verify_fase3_sinyal.py`). Klaim `p_2s = 0,008` ("signifikan lebih buruk dari acak") telah ditarik penuh dari `LAPORAN_FASE3.md` (§1, §5.1, `F3-16`) dan `percobaan_fase3.csv`.

### Temuan 3 & 4 — [TERPERBAIKI & TERVERIFIKASI PASCA-`#23` (`PASS`)]
3. **Bug DST laten di `sim_core.py` L82 (`srv_date_ord`) → `PASS`:** Diganti menjadi `ts_srv.dt.date.map(lambda d: d.toordinal())` + unit test Spring Forward (`2026-03-29 -> 03-30`) & Fall Back (`2025-10-25 -> 10-26`) lulus `assert diff == 1`.
4. **Ketidakcocokan sampel `n` di `run_live_mc_benchmark` (`02_sltp_tactics_and_mc.py`) → `PASS`:** `mc_live` `gross` kini mencocokkan histogram & `n` aktualnya sendiri (`n=862` HFM: `p_2s=0,959`; `n=7.332` HistData: `p_2s=0,627`), terpisah dari `buruk` (`n=761` / `5.897`).

---

## 3. Keputusan Gerbang Fase 3 -> Fase 5
- **Keputusan:** **AMAN LANJUT KE FASE 5 (Eksplorasi 30 Ide & Walk-Forward).** `sim_core.py` kini bebas dari bug pre-entry Stop/OCO, bebas fake-win SL, bebas bug DST `srv_date_ord`, dan seluruh klaim Fase 3 (`run_desk_quant` M5 = `TERBANTAH`) telah lulus audit independen.
- **Catatan Koordinasi:** Silakan gabungkan `riset/fase3_sinyal/percobaan_fase3.csv` (24 baris) ke `riset/percobaan.csv` bersama `percobaan_fase1.csv` & `percobaan_fase2.csv`.
