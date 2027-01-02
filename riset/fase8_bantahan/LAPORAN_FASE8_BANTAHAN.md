# LAPORAN FASE 8 — BANTAH SENDIRI & VERIFIKASI INDEPENDEN MENYELURUH (FASE 1–7B)

**Agen:** `penyanggah` (Adversarial Skeptic & Independent Verifier) | **Tanggal:** `2026-12-31 UTC`  
**Status Dokumen:** **FINAL — VERIFIKASI INDEPENDEN LENGKAP (AUDIT KODE AWAL + FASE 1 s.d. FASE 7B)**  
**Integritas Repo:** `0` file di luar `riset/` diubah/dihapus (`git_clean_only_riset = true`); `50` skrip Python di `riset/` terpindai dengan **`0` pelanggaran aturan keras** (`0` akses `.env`, `config.json`, repo `state.db`, atau `order_send`).

---

## Ringkasan Eksekutif Audit Independen

Sepanjang seluruh siklus riset (Audit Kode Awal + Fase 1, 2, 3, 4, 5, 6, 7A, dan 7B), peran `penyanggah` adalah mencoba **mematahkan setiap angka, klaim, simulator, dan kesimpulan agen lain secara independen** — baik klaim positif maupun klaim negatif yang terasa "meyakinkan".

**Hasil Audit Menyeluruh:**
1. **100% klaim keunggulan bersih pasca-biaya HFM Premium `buruk` — atas bot produksi saat ini (`run_desk_quant`, `tactics_rl`, `hfm-trader:3b`, rapat 8 legenda, `scorecard.py`) maupun 12 strategi pra-registrasi Fase 5 — gagal lolos verifikasi atau resmi `TERBANTAH`.**
2. **8 cacat produksi/training fatal (`A1`–`A8`)** dibongkar sejak awal sebelum backtest dijalankan (termasuk kontaminasi latih `hfm-trader:3b` yang menembus `59,06%` holdout 6 bulan s.d. `2026-09-22T18:20:00Z`, kebocoran forming bar, veto *dead code*, dan `MIN_SCORES = 20` yang lumpuh secara statistik).
3. **14 bug nyata, kekeliruan statistik, bias optimisme, & kesalahan faktual (`B1`–`B12`)** di skrip/laporan riset berhasil ditangkap, dikuantifikasi dengan skrip independen, dan **diperbaiki tuntas atau diturunkan statusnya** sebelum fase berikutnya diizinkan berjalan — menjaga standar ilmiah bebas *confirmation bias*.
4. **Verifikasi Independen Fase 7B (`verify_fase7b_ai.py`, `PASS`):** 100% angka ablasi, SHA256 skrip beku, `0` bar tercemar, `0` kebocoran *look-ahead*, dan keempat patologi AI terkonfirmasi eksak (`selisih = 0,000000`). Lebih jauh, **uji bias pemilihan momen independen** membuktikan bahwa baseline `+0,2258R` pada 30 momen `np.linspace` murni **keberuntungan fase sampel kecil** (top `8,6%` dari pool `297` momen non-overlapping yang mean-nya **`-0,1051R`** dan populasi penuh `10.595` sinyal bersih yang mean-nya **`-0,0596R`**; `8/9` pergeseran fase 30-titik bernilai **negatif**, hingga `-0,3896R`).
5. **0 / 116 baris eksperimen di `riset/percobaan.csv`** membuktikan profitabilitas bersih XAUUSD M5 di akun HFM Premium (`81 TERBANTAH`, `21 TERBUKTI` berupa fakta kualitas data/biaya/null benchmark, `14 BELUM DIKETAHUI` karena `n < 200` pada Fase 7A `F7A-02/03` & Fase 7B `F7B-01..12`).

---

## 1. Katalog Lengkap Bug Nyata, Kekeliruan Statistik, & Penurunan Status yang Dibongkar

### 1.1 Audit Kode Produksi & Notebook ML Awal ([AUDIT_KODE_AWAL.md](AUDIT_KODE_AWAL.md), `audit_math_checks.py`)

| Kode | Lokasi Kode Produksi / Notebook | Temuan Cacat & Dampak Kuantitatif | Tindak Lanjut pada Riset |
|---|---|---|---|
| **A1 (FATAL)** | `colab_rl_grpo_qwen25_3b.ipynb` (`XAUUSD_10Y_RL.csv.gz`) | Split 85/15 per timeframe **tanpa purge** (`MAX_HOLD_BARS=24`) → state latih M5 `idx=84.990` + lookahead 24 bar membocori bobot `hfm-trader:3b` hingga **`idx=85.014` (`2026-09-22T18:20:00+00:00`)** — mencemari **59,06% (`3,5` bln) blok holdout 6 bulan**! | Seluruh evaluasi AI pra-holdout ditandai `[TERCEMAR IN-TRAINING]`; Fase 7B dikarantina ketat ke `true_utc > 2026-09-22T18:20:00Z` (`14.624` bar bersih). |
| **A2 (FATAL)** | `desk/analysis.py`, `desk/market.py`, `desk/office_workflow.py` | `office_workflow.py` membuang forming bar untuk `run_desk_quant`, tetapi `Analyzer._run()` & `build_mtf_context()` memanggil `fetch_mt5_bars(pos=0)` yang menyertakan **candle forming** (ditimpa live bid) + `hfm_live` membocorkan harga forming. | Seluruh backtest Fase 1–7 membuang forming bar terakhir & memakai HTF kausal tertutup (`closed_at_utc <= ts_utc`). |
| **A3** | `desk/agents.py:426-469` (`run_desk_quant`) | Asimetri saham *long-only* (`BUY >= 4/5 & RSI < 72` vs `SELL >= 3/5 \| RSI > 76`) dan veto risiko `atr_pct > 3.5 \| rsi > 73` hanya pada `BUY` → **`0 / 499.041` bar (100% *dead code*)** di XAUUSD M5; `RSI > 76` menembak short di puncak uptrend penuh (`-0,165R..-0,287R`). | Terkonfirmasi 100% di Fase 3 (`F3-01`, `F3-09`); bahkan ablasi simetris `4/5` tetap negatif (`-0,105R..-0,349R`). |
| **A4** | `desk/tactics_rl.py:50`, `desk/broker.py`, `ml_pipeline/feature_engineering.py` | Bug DST sistemik: rollover di-hardcode `21:45–23:09 UTC` (meloloskan pre-close Summer `20:45–20:55 UTC` med `40`/p90 `45 pts` & post-reopen Winter `23:10–23:30 UTC` maks `65 pts`), offset statis gagal saat EET `+2` ↔ EEST `+3`. | Seluruh riset memakai konversi dinamis `Europe/Athens -> UTC` & rollover sadar `America/New_York`. |
| **A5** | `desk/scorecard.py` (`MIN_SCORES=20`, `HORIZON_BARS=48`) | `MIN_SCORES=20` lumpuh statistik: teoretis i.i.d. butuh `1.469` rapat (`RR=2,0`) untuk deteksi `0,1R` power 80%; setelah overlap 48-bar vs cooldown 15m (`VIF=3,454`), butuh **`5.074` rapat** (`N_eff(20)=5,83`, MDE `1,61R`, *false refusal* `37,5%`). | Terkonfirmasi penuh di Fase 6 (`F6-02`) dan empiris di Fase 7B (menghancurkan **`-4,936R`** segera setelah aktif). |
| **A6–A8** | `agents.py`, `llm.py`, `tactics_rl.py`, `local_onnx.py`, `labeling.py`, `colab_train_hfm_ai.ipynb` | 9 *train/serving skew* `hfm-trader:3b` (makro sintetis `DXY/US10Y/VIX`, rename `chg_1d_pct->chg_1bar_pct`, penalti `HOLD -1,25..-1,85` > SL, `temp 0,15->0,2`, `ptj` dihitung ganda); `tactics_rl` cold-start `PRIOR_BIAS` membuat `MARKET_RANGE_SCALP` & `STOP_BREAKOUT` terpilih `0/118.295` kali; test-set leakage di `colab_train_hfm_ai.ipynb`; legacy `EMA200` vs trained `EMA50` di `local_onnx.py`; TP2/SL1.5 menghasilkan `57,14%` bias SELL di `labeling.py`. | Terkonfirmasi empiris di Fase 3 (`F3-14`), Fase 6 (`F6-01`, `F6-04..06`), & Fase 7B (`F7B-13..16`). |

### 1.2 Bug Nyata, Kekeliruan Statistik, & Bias pada Skrip Riset yang Ditangkap & Diperbaiki (Fase 1–7B)

| # | Fase & Agen | Jenis Temuan | Akar Masalah & Bukti Kuantitatif Independen | Tindakan & Verifikasi Akhir |
|---|---|---|---|---|
| **B1** | Fase 1 (`@data`) | Pagar Data & Batas Kontaminasi | (a) Dropout HistData 2023 terlokalisasi pada **Feb–Jul 2023** (`2023-04`: `3.816` bar vs normal `~6.000`). (b) Batas kontaminasi `hfm-trader:3b` di `holdout_lock.json` (`17:00Z`) kurang 1j20m dari lookahead +24 bar eksak (**`2026-09-22T18:20:00Z`**). (c) Verifikasi tambahan `dxy_chg5` (`0/235` same-day leak). | Diterapkan sebagai pagar keras di Fase 3, 5, 6, & 7B (sensitivitas ex Feb–Jul 2023 & cutoff `18:20:00Z`). **`PASS`.** |
| **B2** | Fase 2 (`@eksekusi`) | **BUG NYATA (`+14,55 R` Fake-Win SL)** | `05_order_types_and_tactics_sim.py` L133 & L146 (`base_exit = min(opens[k], sl) if k > entry_bar else sl`): saat `LIMIT` gap-open menembus `level` sekaligus `sl`, exit direset ke `sl` → mencatat **7 SL profit palsu di `LIMIT_0.35ATR`** (hingga **`+14,546 R`** di `t=49752`) dan **2 SL profit palsu di `LIMIT_PULLBACK`** (`+1,972R`, `+0,717R`). | Diperbaiki di `#15` (`base_exit = sl if is_intrabar_stop_bar else min(opens[k], sl)`) + hard `assert`. Re-verifikasi: **`0/71` bucket fake-win SL**, `mean_R_impact = 0.0`. **`PASS`.** |
| **B3** | Fase 2 (`@eksekusi`) | **BIAS OPTIMISME + DOWNGRADE STATUS** | `36,41%` (`134/368`) trigger `OCO_BRACKET_2WAY` & `36,69%` (`328/894`) `STOP_BREAKOUT` ambigu intrabar. Under SL-first ketat (`BRIEF.md`), `OCO` anjlok dari `buruk -0,0313R` (IVT) ke **`-0,4174R`** (`shift -0,3861R`). | Kedua batas `[-0,417R, -0,031R]` dilaporkan eksplisit di `#15`; status `OCO_BRACKET_2WAY` resmi **diturunkan dari `LEMAH` ke `TERBANTAH`**. **`PASS`.** |
| **B4** | Fase 2 (`@eksekusi`) | **KOREKSI MATEMATIKA (*Jensen's Inequality*)** | `R_min = 0,0888R` (`buruk`, SL 1,5x ATR) adalah hurdle bar **median** (`pooled = 0,0903R`); karena $E[1/\text{ATR}] > 1/\text{median}(\text{ATR})$, **mean aktual `cost/SL` lintas 58.909 bar aktif = `0,1082R` (`+21,81%`)**, konsisten dengan simulated drag Market `-0,1059R`. | Ditambahkan `jensen_inequality_check` di `cost_scenarios.json` & boks klarifikasi §5.1 di `#15`. **`PASS`.** |
| **B5** | Fase 2 (`@eksekusi`) | Framing Objektivitas | §4.2 awalnya menekankan `Market WR on filled = 2,84%` tanpa menyandingkan `market_unconditional = -0,1245R` (padahal `2,84%` mekanis karena limit dekat SL Market). | Ditambahkan `market_unconditional = -0,1245R` & catatan mekanis di §4.2 & `F2-12` (`#15`). **`PASS`.** |
| **B6** | Fase 3 (`@kuant`) | **BUG NYATA (`11,09 R` Pre-Entry `opens[k]` Stop/OCO)** | `sim_core.py` L375–396 & L563–637 menggabungkan `is_intrabar_stop_bar` dengan `not conservative_stop_trigger` → `21%–24%` trade Stop/OCO HFM & `37%–38%` HistData ditutup SL pada **harga pra-entry `opens[k]`** (bias `-0,074R` s.d. `-0,148R`; max error **`11,087R`/trade**!). | Diperbaiki di `#23` + unit test BUY_STOP & SELL_STOP. Re-verifikasi: **`bias_shift_R = 0.0` & `max_single_trade_err_R = 0.0`** pada 6/6 bucket Stop/OCO. **`PASS`.** |
| **B7** | Fase 3 (`@kuant`) | **KEKELIRUAN STATISTIK (False Positive MC `p=0,008`)** | Klaim HistData `p_2s = 0,008` ("signifikan lebih buruk dari acak") berasal dari MC i.i.d. per bar yang mengabaikan run searah `13,55` bar & overlap 288-bar, mengecilkan SD nol **2,5x–2,9x** (`0,0025` vs `0,0068`). Di bawah *Circular Shift* penuh & *Daily Sign-Flip*, HistData berubah ke **`p_2s = 0,421 / 0,351` (`gross`) & `0,513 / 0,298` (`buruk`)**. | Diperbaiki di `#23`: ditambahkan *Circular Shift* & *Daily Sign-Flip*; klaim `p=0,008` **ditarik penuh** → kesimpulan selaras: *indistinguishable* dari noise lalu mati oleh biaya. **`PASS`.** |
| **B8** | Fase 3 (`@kuant`) | **BUG DST LATEN (`srv_date_ord`)** | `sim_core.py` L82: `(srv_dates - Timestamp("1970-01-01", tz=TZ)) // 1D` menghasilkan `diff=0` saat Spring Forward (`2026-03-29->03-30`) & `diff=2` saat Fall Back (`0` trade terdampak di data aktual karena pasar tutup, namun berbahaya bila dipakai ulang di Fase 5/7). | Diganti ke `ts_srv.dt.date.map(lambda d: d.toordinal())` + unit test DST lulus `assert diff == 1` (`#23`). **`PASS`.** |
| **B9** | Fase 3 (`@kuant`) | Inkonsistensi `n` `mc_live` | `mc_live` `gross` memakai histogram `buruk` (`n=761`/`5.897`) alih-alih `gross` (`862`/`7.332`). | Dipisahkan di `#23` (`862` HFM `p_2s=0,959`; `7.332` HistData `p_2s=0,627`). **`PASS`.** |
| **B10** | Fase 5 (`@kuant`) | Uji *Devil's Advocate* (`STRAT_01` BST DST & `16:40 NY` Flat) | Audit menemukan `100%` bar `07:00–07:55 London` BST pada `STRAT_01` memiliki `asia_hi == NaN` (karena Asia dihitung s.d. `06:55 UTC`). Uji tandingan memperbaiki Asia ke `00:00–06:55 London` penuh membuktikan **8/8 grid tetap negatif (`-0,027R..-0,126R`)**. Melepas batas `16:40 NY` (dengan swap HFM) juga memperburuk `STRAT_07/09` (`-0,050R/-0,044R`). | Terbukti **0 false negative**; `0/12` strategi lolos Fase 5 sah. **`PASS`.** |
| **B11** | Fase 6 (`@ai`) | Audit Simulator (`eval_utils.py` vs `sim_core.py`) | `eval_utils.py` memakai `tactics_rl.classify_session` (`3/60` beda DST) & `tp_px = fill + rr*sl_dist` sehingga sedikit **lebih optimistis `+0,015..+0,017 R`**. Di bawah `sim_core.py` eksak, seluruh kondisi AI makin negatif (`Quant -0,294R`, `Single -0,304R`, `Council -0,319R`). | Fase 6 **`PASS`** tanpa perlu rerun GPU 115m; dipasang pagar `#34`/`#35` agar Fase 7B memakai akuntansi DST-aware `sim_core.py` + `--out-dir riset/fase7_ujian_akhir/ai_clean`. |
| **B12** | Fase 7A (`@kuant`) | 2 Kesalahan Faktual Teks & Bukti Tambahan `desk_quant_Fixed` | (a) §2.2 salah menyebut ATR pra-holdout HFM `~$2,96` (faktanya **`$4,9370`**, sehingga holdout `$4,4851` lebih rendah `-9,2%`). (b) §8 salah menyebut cutoff `2026-09-22` sebagai *"knowledge cutoff `qwen3:8b`"* (faktanya batas kontaminasi GRPO **`hfm-trader:3b`**). (c) Uji independen atas **seluruh `25.476` sinyal `run_desk_quant` di holdout** membuktikan `buruk = -0,0692R` (BUY `-0,142R`, SELL `-0,019R`) — membuktikan `+0,0633R` live `n=517` murni keberuntungan *path-dependency*. | Ketiga koreksi teks selesai di `#31` tanpa menyentuh/re-run script/JSON/CSV *one-shot* (timestamp asli utuh 100%). **`PASS`.** |
| **B13** | Fase 7B (`@ai`) | **Uji Bias Pemilihan Momen (`np.linspace` vs Populasi Penuh)** | Titik `+0,2258R` (`n=30`) pada `a_quant_only` di jendela bersih sempat tampak positif meski `n<200`. Uji independen `verify_fase7b_ai.py` atas seluruh **`10.595` sinyal bersih** (`buruk = -0,0596R`) & **`297` momen non-overlapping** (`buruk = -0,1051R`, `SD=1,377R`) membuktikan 30 titik `np.linspace` murni **keberuntungan fase** (`p=0,0858`; **`8/9` fase geser bernilai negatif**, rentang `[-0,3896R, +0,1511R]`). Zero cherry-picking (indeks cocok 100% deterministik dengan skrip beku) & 0 look-ahead. | Menguatkan penuh putusan `0/5 LULUS` (`BELUM TERBUKTI` untuk klaim profit; 4 patologi struktural **`TERBANTAH`**). **`PASS`.** |

---

## 2. Tabel Replikasi Independen Lintas Fase (Angka Agen vs Skrip Independen Penyanggah)

Setiap metrik inti dari Fase 1 sampai Fase 7B direplikasi ulang oleh skrip terpisah di `riset/fase8_bantahan/`:

| Fase | Metrik Kunci yang Direplikasi | Laporan Agen (Pasca-Revisi) | Skrip Independen Penyanggah | Selisih | Status Akhir | Skrip Verifikasi |
|---|---|---:|---:|---:|---|---|
| **F1** | HFM M5 pra-holdout / holdout bars & SHA256 | `54.277` / `35.722` (`SHA256` cocok) | `54.277` / `35.722` (`SHA256` cocok) | `0` | **`PASS`** | `verify_fase1_data.py` |
| **F1** | HistData 6,41 th overlap vs HFM (`r` / `ρ` / basis) | `0,997878` / `0,997310` / `+$0,165` | `0,997878` / `0,997310` / `+$0,165` | `0,000000` | **`PASS`** | `verify_fase1_data.py` |
| **F1** | Makro `XAUUSD_10Y_RL` same-day leak (7 kol + `dxy_chg5`) | `0` leak (`dxy_chg5` belum dicek di F1) | `0` midday changes; `0/235` `dxy_chg5` leak | `0` | **`PASS`** | `verify_fase1_data.py` |
| **F2** | `pre_holdout_m5` bars & exact match CSV / Athens DST | `60.770` (`100,0%` cocok) | `60.770` (`100,0%` cocok) | `0` | **`PASS`** | `verify_fase2_eksekusi.py` |
| **F2** | `R_min` `buruk` SL 1,5x ATR (med / pooled / Jensen mean) | `0,0888` / `0,0903` / `0,1082 R` | `0,0888` / `0,0903` / `0,1082 R` | `0,0000` | **`PASS`** | `verify_fase2_eksekusi.py` |
| **F2** | Fake-win SL count & `OCO_BRACKET` SL-first `buruk` | `0 / 71` bucket; `-0,4174 R` (`TERBANTAH`) | `0 / 71` bucket; `-0,4174 R` (`shift=0,0`) | `0,0000` | **`PASS`** | `stress_fase2_edge_cases.py` |
| **F4** | Verifikasi live literatur (`sumber.md` = `79` sumber) | `79` sumber (`0` fabrikasi) | `8/8` web 200, `12/12` arXiv, `16/16` DOI live | `0` | **`PASS`** | `verify_fase4_literatur.py` |
| **F3** | `run_desk_quant` HFM (`BUY`/`SELL`/veto/`buruk` R) | `19.534` / `19.179` / `0` / `-0,1117 R` | `19.534` / `19.179` / `0` / `-0,1117 R` | `0,0000` | **`PASS`** | `verify_fase3_sinyal.py` |
| **F3** | Stop/OCO SL-first `buruk` (6 bucket HFM & HistData) | HFM `-0,4105`/`-0,4711`/`-0,4925 R` | HFM `-0,4105`/`-0,4711`/`-0,4925 R` | `0,0000` | **`PASS`** | `verify_fase3_sinyal.py` |
| **F3** | Monte Carlo Circular Shift `p_2s` (HFM / HistData `buruk`) | `0,879` / `0,517` (`SD 0,0184` / `0,0058`) | `0,866` / `0,513` (`SD 0,0181` / `0,0058`) | `≤0,013`* | **`PASS`** | `verify_fase3_sinyal.py` |
| **F3** | `trade_outcomes.csv` Kohort A (`n` / WR / `mean_R` / PF) | `434` / `54,38%` / `-0,0896 R` / `0,767` | `434` / `54,38%` / `-0,0896 R` / `0,767` | `0,0000` | **`PASS`** | `verify_fase3_sinyal.py` |
| **F5** | Kausalitas 12 strategi & sensus grid `M = 96` (`buruk`) | `0` leak; `0/96` ExtAbs, `3/96` ExtProp | `0` leak; `0/96` ExtAbs, `3/96` ExtProp | `0` | **`PASS`** | `verify_fase5_strategi.py` |
| **F5** | HFM Transfer OOS (`STRAT_07`/`08`/`09`) & DSR `M=96` | `-0,0319`/`+0,0589`/`-0,0105R`; DSR `≤0,0083` | `-0,0319`/`+0,0589`/`-0,0105R`; DSR `≤0,0083` | `0,0000` | **`PASS`** | `verify_fase5_strategi.py` |
| **F5** | CSCV PBO HFM `M=96` (`PBO` / `prob_oos_loss`) | `0,2768` / `0,4301` (`12.870` eksak) | `0,2800` / `0,4500` (`500` split indep.) | `≤0,020`* | **`PASS`** | `verify_fase5_strategi.py` |
| **F6** | Batas kontaminasi `hfm-trader:3b` & Power `scorecard.py` | `2026-09-22T18:20Z`; `N_iid=1.469`, `N_ov=5.074` | `2026-09-22T18:20Z`; `N_iid=1.469`, `N_ov=5.074` | `0` | **`PASS`** | `verify_fase6_ai.py` |
| **F6** | Raw JSONL: Latensi, `TARa@5`, veto, suara, halusinasi, 9 `SELL` | `56,98s`, `81,25%`, `1/220`, `371/92/17`, `57/60`, `+0,5191R` | `56,98s`, `81,25%`, `1/220`, `371/92/17`, `57/60`, `+0,5191R` | `0,0000` | **`PASS`** | `verify_fase6_ai.py` |
| **F6** | Ablasi `buruk` (`eval_utils` vs exact `sim_core`) | Quant `-0,2763`, Single `-0,2881`, Council `-0,3039R` | Exact `sim_core`: `-0,2935`, `-0,3040`, `-0,3192R` | `-0,016R` | **`PASS`** | `verify_fase6_ai.py` |
| **F7A** | 6/6 sistem holdout (`STRAT_07/08/04`, `Fixed`, `Router IVT/Cons`) | `-0,0428`, `-0,5263`, `-0,0574`, `+0,0633`, `-0,1237`, `-0,1843R` | `-0,0428`, `-0,5263`, `-0,0574`, `+0,0633`, `-0,1237`, `-0,1843R` | `0,0000` | **`PASS`** | `verify_fase7a_holdout.py` |
| **F7A** | 10.000 permutasi `TacticsRouter_IVT` (`p95 DD_R` / `comp%`) | `87,67 R` / `75,32%` | `87,75 R` / `75,31%` (seed terpisah) | `≤0,08R`* | **`PASS`** | `verify_fase7a_holdout.py` |
| **F7B** | 25/25 sel ablasi `sim_core` (5 skenario × 5 kondisi) & `scorecard` Δ | `a=+0,2258`, `c=+0,3310`, `d=+0,3593`, `e=+0,2003R` (`-4,936R`) | `a=+0,2258`, `c=+0,3310`, `d=+0,3593`, `e=+0,2003R` (`-4,936R`) | `0,000000` | **`PASS`** | `verify_fase7b_ai.py` |
| **F7B** | 4 Patologi Struktural Bersih (suara, makro, veto PTJ, latensi) | `70,0%` BUY, `B1 95%`, `B2 κ=0,7975`, `24/30`, `0/60`, `60,94s/98,38s` | `70,0%` BUY, `B1 95%`, `B2 κ=0,7975`, `24/30`, `0/60`, `60,94s/98,38s` | `0,0000` | **`PASS`** | `verify_fase7b_ai.py` |

*\*Variasi sampling Monte Carlo normal antar seed independen (`B = 2.000` / `500` / `10.000`).*

---

## 3. Audit Kepatuhan Aturan Keras, Kriptografi, & Integritas `riset/percobaan.csv`

Dieksekusi secara otomatis oleh [`audit_master_percobaan_and_integrity.py`](audit_master_percobaan_and_integrity.py) → [`master_integrity_audit.json`](master_integrity_audit.json):

| Pemeriksaan Integritas | Hasil Aktual | Status |
|---|---|---|
| Isolasi perubahan git (nol modifikasi/penambahan/penghapusan di luar `riset/`) | **`0` perubahan file di luar `riset/`** (`git_clean_only_riset = true`) | **`PASS`** |
| Pemindaian statis seluruh **`50` skrip Python** di `riset/` (`order_send`, `.env`, `config.json`, repo `state.db`) | **`0` temuan pelanggaran** (`forbidden_code_hits = []`) | **`PASS`** |
| Verifikasi SHA256 `XAUUSD_M5.csv`, `XAUUSD_M15.csv`, `XAUUSD_10Y_RL.csv.gz`, & `holdout_block_csv` (`35.722` bar) | **`4 / 4` cocok 100%** dengan `holdout_lock.json` | **`PASS`** |
| Isolasi holdout pada seluruh skrip pra-holdout Fase 1–6 & karantina bersih Fase 7B | **`100%` patuh** (`F1–F6 < 2026-06-07Z`; `F7B 30/30 > 2026-09-22T18:20Z`) | **`PASS`** |
| Integritas master `riset/percobaan.csv` vs seluruh CSV per fase (`1, 2, 3, 5, 6, 7A, 7B`) | **`116` baris = `8 + 15 + 24 + 20 + 27 + 6 + 16`** (`0` hilang, `0` berlebih, `16` kolom tepat, `exp_id` unik 100%, `0` null field wajib, `0` label di luar taksonomi 5-label `BRIEF.md`) | **`PASS`** |
| Distribusi status final di `riset/percobaan.csv` (`n = 116`) | **`81 TERBANTAH`**, **`21 TERBUKTI`** *(fakta data/biaya/null benchmark; **0 strategi profitabel**)*, **`14 BELUM DIKETAHUI`** *(`F7A-02/03` & `F7B-01..12` karena `n < 200`)* | **`PASS`** |

*Catatan kosmetik minor non-blocking pada `riset/percobaan.csv`:*
1. Kolom `fase` memakai variasi format penamaan antar agen (`"Fase 1"`, `"2"`, `"fase3"`, `"fase5"`, `"fase6_ai"`, `"fase7"`, `"fase7b_ai_clean"`).
2. Beberapa baris ringkasan non-CI (`F5-13`, `F5-15..19`, `F6-03`) menaruh rentang perbandingan/sebaran pada kolom `ci95_bawah/atas` (dijelaskan eksplisit di kolom catatan & laporan masing-masing).
3. Baris catatan `F2-09` masih menyebut angka pra-bugfix `-0.1645R` (angka benar `-0.1681R` di laporan & JSON Fase 2).

---

## 4. Ringkasan Kinerja Keseluruhan (Mengapa Tidak Ada Edge yang Bertahan?)

Tiga tembok independen bertemu pada satu putusan yang sama:
1. **Pajak Struktural Broker (Fase 2):** Akun HFM Premium membebani XAUUSD M5 sebesar `60–65 pts` RT (`buruk`), menghasilkan hurdle mean *Jensen-adjusted* **`R_min = 0,1082 R`** (SL 1,5× ATR) hingga `0,1623 R` (SL 1,0× ATR), ditambah *adverse selection* Limit `1,53–1,89 R`, slippage Stop `19,7–42,3 pts`, dan swap Long `-65,66/-196,98 pts`.
2. **Efisiensi Arah OHLC M5 (Fase 3, 4, 5, 7A):** Baik sinyal produksi `run_desk_quant`, seluruh 5 komponen indikatornya, 12 strategi pra-registrasi (`M = 96` grid, 48 kombinasi exit), maupun router `tactics_rl` gagal melampaui biaya `buruk` secara konsisten. Di holdout 6 bulan *one-shot*, **0 / 6 sistem lulus** dan mesin produksi aktual (`run_desk_quant` + `tactics_rl`) kolaps **`-58,1R` s.d. `-83,3R`** (`P(DD>=50%) = 100%`).
3. **Kegagalan Arsitektur AI & Rapor (Fase 6 & Fase 7B):** `hfm-trader:3b` (tercemar 59% holdout, 9 *train/serving skew*), dewan 8 legenda homogen (*echo chamber* 4 perma-bull + 80%–95% halusinasi makro + 57–98 detik/rapat + `0/110` veto PTJ di council), dan `scorecard.py` (`MIN_SCORES=20` → $N_{\text{eff}}=5,83$) **tidak menambah nilai** — kalah di data *in-training* dan bahkan merusak **`-4,936R`** di jendela bersih begitu `scorecard.py` mulai aktif!

---

## 5. Verifikasi Independen Fase 7B — Ujian Akhir AI Bersih (`> 2026-09-22T18:20:00Z`) — **`PASS`**

Dieksekusi oleh skrip independen [`verify_fase7b_ai.py`](verify_fase7b_ai.py) → [`verify_fase7b_ai.json`](verify_fase7b_ai.json) (`EXIT=0`, `discrepancies = []`, `verdict = PASS`):

### 5.1 Audit Integritas, Kriptografi, & Bebas *Look-Ahead* (`PASS`)
- **SHA256 skrip beku `05_phase7_frozen_ai_eval.py`:** `fdc40cce1efdab476cc5e8755c0abc84f335a51d2b00d07a789ed3acfcfceb93` — 100% identik sebelum & sesudah *one-shot*, nol mutasi prompt/model/parameter.
- **Karantina Bersih & Non-Overlapping:** `30 / 30` momen berada ketat di `true_utc > 2026-09-22T18:20:00+00:00` (`0` bar tercemar; jendela bersih `14.624` bar, `75,26` hari, B&H **`-12,56%`** *bear market*). Jarak antar momen **`480` s.d. `551` bar** (`10×` lebih lebar dari `HORIZON_BARS = 48`).
- **Uji Kausalitas *Prefix-Truncation*:** `0 / 3` kebocoran pada `build_htf_cache` + `build_snapshot_at`; margin penyelesaian `scorecard.py` sebelum rapat berikutnya `>= 432` bar (`36` jam) → walk-forward `scorecard.py` 100% kausal.
- **Replikasi Eksak `sim_core.py`:** Seluruh **25 / 25** sel (5 skenario `gross/normal/buruk/sangat_buruk/buruk_delay1` × 5 kondisi `a..e`) cocok **`max_diff_mean_r = 0,000000` & `max_diff_total_r = 0,000000`**. Monte Carlo independen `B = 10.000` mengonfirmasi 0 kondisi lolos `p < 0,05` (`d_council_equal_weight buruk`: `p_rf = 0,0948`, `p_dm = 0,0751`; **`buruk_delay1`: `p_rf = 0,4707`**!).
- **Replikasi Audit `scorecard.py` (`-4,936 R`):** Begitu `MIN_SCORES = 20` terlampaui, `scorecard.py` mengubah tepat **4 keputusan** pada Rapat `#21` (`2026-11-12`, `SELL +1,988R -> HOLD`), `#22` (`2026-11-15`, `SELL -1,024R -> HOLD`), `#23` (`2026-11-17`, `SELL +1,986R -> HOLD`), dan `#24` (`2026-11-19`, `SELL +1,986R -> HOLD`) — seluruhnya `SELL -> HOLD` (`0` BUY pernah diblokir), menghancurkan bersih **`-4,936 R`** (`+9,343R -> +4,407R`)!
- **Audit Telemetri HTTP & 4 Patologi Struktural (`PASS`):** `390 / 390` panggilan HTTP berstatus `200` (`0` error/retry) dengan urutan peran 13 panggilan/momen 100% cocok (`2` single + `1` tech + `8` legenda + `2` council trader/risk). Terkonfirmasi eksak: **`168/240` (`70,0%`) BUY** di tengah *bear market* `-12,56%`, Blok 1 (`lipschutz/marcus 100%`, `krieger/kovner 90%`) = **`95,0%` BUY**, Blok 2 Fleiss $\kappa = 0,7975$, halusinasi makro **`24/30` (`80,0%`)** rapat council (`DXY=41`, `VIX=36`, `US10Y=10`), veto PTJ **`0/60` (`0,00%`)**, latensi council median **`60,94s`**, mean **`98,38s`**, p95 **`254,67s`**.

### 5.2 Bukti Independen Bias Fase Pemilihan Momen (Mengapa Titik `+0,226..+0,359R` adalah Fatamorgana `n=30`)

Untuk menjawab kecurigaan utama mengapa `a_quant_only` pada 30 titik bersih mencetak `+0,2258R` (`+6,77R`) padahal seluruh holdout Fase 7A negatif (`-0,0692R`), `verify_fase7b_ai.py` memeriksa **seluruh populasi jendela bersih `> 2026-09-22T18:20Z` (`sim_core.py`, `buruk`)**:

| Populasi Jendela Bersih (`2026-09-22T18:25Z .. 2026-12-07`) | `n` | `mean_R` (`buruk`) | Keterangan |
|---|---:|---:|---|
| **Seluruh sinyal `run_desk_quant` bersih (`spread <= 80`)** | **`10.595`** | **`-0,0596 R`** | BUY `-0,1589 R`, SELL `+0,0038 R` — populasi sejati **NEGATIF** |
| **Seluruh pool non-overlapping (`spacing >= 48` bar)** | **`297`** | **`-0,1051 R`** | `SD = 1,3772 R` — populasi non-overlapping **NEGATIF** |
| **30 momen `np.linspace(0, 296, 30)` (deterministik skrip beku)** | `30` | `+0,2258 R` | `0` cherry-picking (indeks cocok 100%), namun jatuh di ekor untung **`p = 0,0858`** (`+0,331R` di atas mean pool) |
| **9 pergeseran fase 30-momen seragam di atas pool `297` momen** | `9 × 30` | **`[-0,3896, +0,1511] R`** | **`8 dari 9` fase bernilai NEGATIF** (`-0,008`, `-0,071`, `-0,336`, `-0,193`, `-0,390`, `-0,139`, `-0,210`, `-0,027`, `+0,151R`)! |

**Kesimpulan Audit Fase 7B:** Tidak ada cherry-picking maupun *look-ahead* pada `@ai` (`PASS`). Angka titik `+0,23..+0,36R` pada `n = 22..30` terbukti secara matematis berasal dari **keberuntungan fase sampel kecil** di atas populasi jendela bersih yang sejatinya negatif (`-0,0596R` / `-0,1051R`), dan tetap gagal seluruh syarat statistik (`n < 200` → **`BELUM TERBUKTI` / `BELUM DIKETAHUI`**, CI95 melintasi 0, `p > 0,05` vs acak, kolaps di `delay1`), sementara keempat patologi arsitektural AI & kerusakan `scorecard.py` **terkonfirmasi ulang telak di luar data latih (`TERBANTAH`)**.

---

## 6. Perintah Reproduksi Seluruh Skrip Audit Independen Fase 8

```powershell
$PY = "d:\trading + github\riset\.venv\Scripts\python.exe"
& $PY "d:\trading + github\riset\fase8_bantahan\audit_math_checks.py"
& $PY "d:\trading + github\riset\fase8_bantahan\verify_fase1_data.py"
& $PY "d:\trading + github\riset\fase8_bantahan\verify_fase2_eksekusi.py"
& $PY "d:\trading + github\riset\fase8_bantahan\stress_fase2_edge_cases.py"
& $PY "d:\trading + github\riset\fase8_bantahan\verify_fase4_literatur.py"
& $PY "d:\trading + github\riset\fase8_bantahan\verify_fase3_sinyal.py"
& $PY "d:\trading + github\riset\fase8_bantahan\verify_fase5_strategi.py"
& $PY "d:\trading + github\riset\fase8_bantahan\verify_fase6_ai.py"
& $PY "d:\trading + github\riset\fase8_bantahan\verify_fase7a_holdout.py"
& $PY "d:\trading + github\riset\fase8_bantahan\verify_fase7b_ai.py"
& $PY "d:\trading + github\riset\fase8_bantahan\audit_master_percobaan_and_integrity.py"
```
