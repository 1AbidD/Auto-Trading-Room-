# LAPORAN FASE 6 — APAKAH AI-NYA BERGUNA? (`hfm-trader:3b`, Rapat 8 Legenda, & `scorecard.py`)

**Agen:** `ai` | **Tanggal:** `2026-12-29 UTC` | **Hardware Uji Lokal:** NVIDIA GeForce RTX 3050 Laptop GPU (4 GB VRAM, 100% GPU offload via Ollama `llamacpp`)  
**Model Lokal Diuji:** `hfm-trader:3b` (`Qwen2.5-3B-Instruct.Q4_K_M.gguf`, 3.1B, `1,93 GB`, digest `a60f21a76b74`)  
**Kepatuhan Aturan Keras:** `0` file repo diubah; `0` akses `.env`/`config.json`/`state.db`; `0` eksekusi runner/dashboard/`order_send`; **100% kepatuhan Kunci Holdout** (`assert max_utc < 2026-06-07T00:00:00+00:00` di seluruh evaluasi empiris; audit kontaminasi hanya membaca kolom timestamp `time`/`timeframe` tanpa menyentuh OHLC/return holdout).

> **PERINGATAN KONTAMINASI WAJIB (`[TERCEMAR IN-TRAINING]`):** Seluruh evaluasi empiris Ollama di Fase 6 berjalan pada data pra-holdout HFM (`2025-08-28 .. 2026-06-05`), yang **100,0% berada di dalam rentang latih M5 `hfm-trader:3b`**. Oleh karena itu, performa positif apa pun di sini **tidak sah** sebagai bukti *out-of-sample*. Sebaliknya, **fakta bahwa AI bahkan gagal mengalahkan sinyal quant & penyaring acak pada data yang sudah pernah dilatihnya sendiri merupakan bukti kegagalan arsitektur yang jauh lebih kuat.** Evaluasi bersih sejati (`true_utc > 2026-09-22T18:20:00+00:00`) tetap terkunci dan dibekukan di [`05_phase7_frozen_ai_eval.py`](05_phase7_frozen_ai_eval.py) untuk dieksekusi tepat satu kali pada Fase 7B.

---

## Ringkasan Eksekutif (Satu Halaman)

Jawaban skeptis berbasis bukti penuh atas pertanyaan *"Apakah AI-nya (`hfm-trader:3b` + rapat 8 legenda + `scorecard.py`) berguna pada XAUUSD M5?"* adalah **TIDAK — SELURUH KLAIM KEGUNAAN AI TERBANTAH EMPIRIS (`TERBANTAH`)**:

1. **Kontaminasi Latih Parah & *Train/Serving Skew* Ekstrem (`TERBANTAH` — `F6-01`, `n = 254.508` baris timestamp):** Model aktif `hfm-trader:3b` berasal dari `colab_rl_grpo_qwen25_3b.ipynb` (`soup_feat55_dec45`), dilatih dengan split `85/15` per timeframe **tanpa purge** (`horizon = +24` bar) pada `XAUUSD_10Y_RL.csv.gz`. Batas kontaminasi eksak M5 mencapai `idx = 85.014` (**`2026-09-22T18:20:00+00:00`**). Akibatnya: **100,0%** pra-holdout HFM tercemar langsung, **100,0%** HistData `2020–2025` tercemar lintas-timeframe (`H1` 98,38% + `M15` 51,46%), **59,06%** blok holdout 6 bulan (`21.098` bar / `106,85` hari) tercemar dan wajib didiskualifikasi untuk AI, menyisakan hanya **`14.624` bar (`75,26` hari; `40,94%` holdout)** yang benar-benar bersih. Di dalam notebook latihnya sendiri, `58,0%` set "OOS" (`100%` D1, `84,82%` H1, `66,79%` M15) bocor lintas-TF. Model juga dilatih dengan berita makro sintetis (`DXY/US10Y/VIX`), key `chg_1d_pct`, tanpa 8 persona, tanpa `mtf_context`, penalti `HOLD` (`-1,25..-1,85`) lebih berat daripada rugi trade (`-0,998`), dan *Risk Manager* SFT yang hanya pernah memveto `BUY`.
2. **`MIN_SCORES = 20` di `scorecard.py` Lumpuh Secara Statistik (`TERBANTAH` — `F6-02`, `n = 14.542` rapat pra-holdout):** Pada distribusi R empiris XAUUSD M5 (`RR = 2,0`, $\hat{\sigma}_R = 1,3678$; `66,88%` SL / `29,53%` TP / `3,59%` timeout), mendeteksi beda **`0,1R`** (daya uji 80%, $\alpha = 0,05$ 2-sisi) butuh **`1.469` rapat independen** (`1.157` 1-sisi; teoretis biner `1.570`). Namun karena `HORIZON_BARS = 48` (4 jam) bertabrakan dengan `MEETING_COOLDOWN_S = 15 menit` (rata-rata **`12,61` rapat saling tumpang-tindih**, maks `16`; $\hat{\rho}_1 = +0,482$), Variance Inflation Factor mencapai **`VIF = 3,4538`** (block-bootstrap `n=20`: `3,4322`) sehingga:
   - **`MIN_SCORES = 20` hanya setara $N_{\text{eff}} = 5,83$ observasi independen!**
   - Kebutuhan sampel nyata melonjak menjadi **`5.074` rapat** (2-sisi, `3.997` 1-sisi) — **10× melampaui kapasitas memori `store.meeting_scores(limit=500)`** dan butuh **`15,2 tahun`** kalender untuk satu bucket `ctx` median (`1,17–2,91 tahun` pada laju `2–5` trade live/hari)!
   - Pada `n = 20` dengan *true edge* `0,0R`, MDE = **`1,61R`** (16× lebih besar dari `0,1R`), peluang **penolakan palsu (`setup_refused`) = `37,48%`**, *false demotion* (`weight <= 0,85`) = **`39,50%`**, dan *false promotion* (`weight >= 1,15`) = **`34,28%`**.
3. **Latensi Nyata ~57 Detik Merusak Ketepatan Waktu M5 (`TERBANTAH` — `F6-03`, `n = 65` run GPU):** Di RTX 3050 4 GB, satu rapat 8 legenda (`council`, 11 panggilan LLM, ~18.174 token) memakan **`56,98 detik`** (median `56,60s`, p95 `61,15s`, **`18,99%` panjang 1 candle M5**; `500` rapat = **`7,91 jam`**), dibanding `duel` `25,26s` (5 panggilan) dan `single_ai` `11,15s` (2 panggilan).
4. **Non-Determinisme, Halusinasi Makro 95%, & Risk Veto Mati (`TERBANTAH` — `F6-04A/B`, `n = 100` run repeat):** Pada `temperature = 0,2` (hardcoded di `OllamaClient`, menimpa `0,15` Modelfile), `single_ai` (`16×5 = 80` run) hanya mencatat **`TARa@5 = 81,25%`** (CI95 `[57,0%, 93,4%]`; **`18,75%` momen membalik aksi** pada candle identik). Di `council` (`4×5 = 20` run), `5/32` (`15,6%`) kursi legenda dan `2/4` (`50%`) tabulasi suara berubah antar pengulangan, membalik keputusan live *vote-gate* pada `1/4` momen (`TARa@5` gated = **`75,0%`**, CI95 `[30,1%, 95,4%]`). Sementara itu, **Risk Manager `ptj` hanya memveto `1 / 220` run (`0,45%`; `0 / 80` di council = 100% *rubber stamp*)**, dan **`95,0%` (`57/60`) rapat council menghalusinasikan `DXY/VIX/US10Y`** yang tidak pernah disuplai (vs `0,0%` di `single_ai`) sebelum disensor kosmetik oleh `_drop_unsupplied_macro()`.
5. **8 Legenda Adalah *Echo Chamber* 2-Blok yang *Sycophantic* (`TERBANTAH` — `F6-05`, `F6-06`, `n = 60` rapat / `480` suara + `n = 10` uji flip):** Sebanyak **`77,29%` (`371/480`)** suara legenda adalah **`BUY`** dan hanya **`3,54%` (`17/480`) `HOLD`**; **`46,67%` (`28/60`)** rapat berakhir bulat **8-0**. Dekomposisi membongkar struktur 2 blok: (i) **Blok 1 Perma-Bull** (`lipschutz` **`100,0% BUY`**, `krieger` `95,0%`, `kovner` `91,7%`, `marcus` `85,0%`; kesepakatan berpasangan `87,5%`, *Kappa Paradox* $\kappa \approx 0$ karena varians nol) dan (ii) **Blok 2 Pengikut Analis Teknikal** (`soros`, `druckenmiller`, `ptj`, `lien`; Fleiss' $\kappa = 0,6268$, kesepakatan `81,4%`, $r = 0,57..0,84$). Pada Uji B2 (angka OHLC/indikator 100% identik, hanya label `reports["technical"]["stance"]` dibalik `bullish ↔ bearish`), **`90,0%` (`9/10`) momen mengalami pembalikan suara** (terutama `soros` membalik **`9/10` kali**, 5× inversi penuh `BUY ↔ SELL`)!
6. **Ablasi 5 Kondisi: AI Kalah dari Quant & Penyaring Acak Bahkan di Data Latihnya Sendiri (`TERBANTAH` — `F6-07..F6-26`, `n = 60` momen `[TERCEMAR IN-TRAINING]`):** Pada skenario biaya **`buruk`** (SL `1,5×ATR`, RR `2,0`, SL-first, `open[t+1]`):
   - `(a)` Quant Saja (`n=60`): **`-0,2763 R`** (`CI95 [-0,610, +0,078]`, PF `0,645`)
   - `(b)` Penyaring Acak (`k=51/60`, 5.000 MC): **`-0,2777 R`** (`null CI95 [-0,442, -0,146]`)
   - `(c)` Satu AI Trader+Risk (`n=58`, `96,7%` lolos): **`-0,2881 R`** (`CI95 [-0,617, +0,068]`, `p_vs_rand = 0,570`)
   - `(d)` 8 Legenda Suara Setara (`n=51`, `85,0%` lolos): **`-0,3039 R`** (`CI95 [-0,649, +0,054]`, `p_vs_rand = 0,623`)
   - `(e)` 8 Legenda Berbobot Rapor WF (`n=51`): **`-0,3039 R`** (**`0/60` keputusan berubah** vs suara setara; seluruh 13 agen berakhir negatif `-0,08R..-0,27R`)
   - **Mekanisme Perusakan Nilai Terbukti:** Gerbang suara dewan 8 legenda memblokir `9/60` proposal — **seluruhnya (`9/9`) sinyal `SELL`** yang kalah suara dari 4 legenda *perma-bull* — padahal 9 sinyal `SELL` yang diblokir tersebut menghasilkan rata-rata **`+0,5191 R` (`+4,67 R` total)**! Rapat 8 legenda secara aktif menyensor trade pemenang dan meloloskan bias `BUY` yang rugi.

---

## 1. Audit Kontaminasi Latih & *Train/Serving Skew* `hfm-trader:3b`

Reproduksi lengkap: [`01_audit_contamination.py`](01_audit_contamination.py) → [`contamination_audit.json`](contamination_audit.json).

### 1.1 Provenans Model Aktif & Perbandingan 3 Notebook `ml_pipeline`

Pemeriksaan seluruh notebook di `hfm_trading_bot/ml_pipeline/` dan `ai_engine/models/hfm_ollama/Modelfile` (serta `POST /api/show` live pada Ollama) membuktikan:

| Artefak | Peran | Dataset Latih | Split & Purge | Masalah Metodologis Kritis |
|---|---|---|---|---|
| **`colab_rl_grpo_qwen25_3b.ipynb`** *(Model Aktif `hfm-trader:3b`)* | SFT Multi-Role + 55% Feature-Sniper + 45% Decisive GRPO (`soup_feat55_dec45`) | `XAUUSD_10Y_RL.csv.gz` (`254.508` baris, mtime `2026-12-08`, GGUF mtime `2026-12-09`) | 85%/15% **per-TF tanpa purge**, `MAX_HOLD_BARS=24` | `SYSTEM` Modelfile identik byte-for-byte dengan Cell 7 `DEFAULT_SYS`. **Kontaminasi silang TF 58% di OOS internal & menembus 59,06% holdout 6 bulan.** |
| `colab_finetune_ollama_qwen.ipynb` *(V1 Legacy)* | SFT QLoRA RR 1:3 | `XAUUSD_M5.csv` | 85%/15% tanpa purge (`MAX_HOLD_BARS=36`) | Skema JSON berbeda (`confidence`, `entry_price`), `SPREAD_PCT=0.008%` tanpa spread SL, OOS hanya 40 bar tanpa PnL. |
| `colab_train_hfm_ai.ipynb` *(ONNX)* | XGBoost GPU + PyTorch ResNet/BiGRU | `XAUUSD_M5.csv` | 70/10/20 (`embargo=72`) | **Test-set leakage** (tuning `min_conf` & pilih pemenang langsung di `X_te`), `ENFORCE_GATE = False` default. |

### 1.2 Bukti Eksak Batas Kontaminasi Per Timeframe (`XAUUSD_10Y_RL.csv.gz`)

Dengan mereplikasi persis loop Cell 3 `colab_rl_grpo_qwen25_3b.ipynb` (`range(210, len(d) - 25, stride)`, `split_i = int(len(d) * 0.85)`) hanya pada kolom `time` dan `timeframe` (nol akses OHLC holdout):

| Timeframe | Total Bar | `split_i` (85%) | Stride | State Latih (`n`) | State OOS (`n`) | State Latih Terakhir (`idx` & True UTC) | Bar Lookahead `+24` Terakhir (`idx` & True UTC) | % State "OOS" Bocor ke Train TF Lain |
|---|---:|---:|---:|---:|---:|---|---|---:|
| `D1` *(Yahoo GC=F)* | 604 | 513 | 1 | 303 | 66 | `512` (`2018-01-18T00:00Z`) | `536` (`2018-02-23T00:00Z`) | **100,00%** *(tertutup H1)* |
| `H1` *(HFM MT5)* | 53.906 | 45.820 | 6 | 7.602 | 1.344 | `45.816` (`2025-07-25T11:00Z`) | `45.840` (`2025-07-28T12:00Z`) | **84,82%** *(tertutup M5/M15)* |
| `M15` *(HFM MT5)* | 99.999 | 84.999 | 14 | 6.057 | 1.069 | `84.994` (`2026-04-22T11:00Z`) | `85.018` (`2026-04-22T17:00Z`) | **66,79%** *(tertutup M5)* |
| **`M5` *(HFM MT5)*** | **99.999** | **84.999** | **18** | **4.711** | **832** | **`84.990` (`2026-09-22T16:20Z`)** | **`85.014` (`2026-09-22T18:20Z`)** | **0,00%** *(1 state bocor purge)* |

**Implikasi Fatal:** Dari `3.311` state "OOS Unseen Market" pada Cell 6 notebook latih, **`1.920` (`58,0%`) sudah pernah terlihat bobot model pada timeframe lain** (ditambah `30` state tumpang-tindih karena absennya *purge* 24-bar). Oleh sebab itu, skor benchmark Cell 6 notebook sama sekali tidak valid.

### 1.3 Matriks Risiko Kontaminasi Seluruh Dataset Riset

| Blok Data | Rentang True UTC | Jumlah Bar M5 | Cakupan Latih `hfm-trader:3b` | Status Kontaminasi | Implikasi Metodologis |
|---|---|---:|---|---|---|
| **HFM Pra-Holdout** | `2025-08-28T10:50Z .. 2026-06-05T20:55Z` | `54.277` | **100,00% M5** (+ M15) | **`TERCEMAR 100%` (In-Training M5)** | Tidak sah untuk membuktikan *edge* positif; **sangat kuat sebagai uji kegagalan** jika AI tetap kalah di data latihnya sendiri. |
| **HistData Eksternal Pra-HFM** | `2020-01-01T23:00Z .. 2025-08-28T10:45Z` | `392.033` | `2,46%` M5, `51,46%` M15, `98,38%` H1 → **100,00% gabungan TF** | **`TERCEMAR LINTAS-TIMEFRAME`** | Meski mayoritas candle M5 tidak ada di `XAUUSD_10Y_RL.csv.gz`, lintasan harga emas, rezim tren/volatilitas, dan makro harian (`DXY/US10Y/VIX`) pada **100% tanggal yang sama** hadir di data latih `H1`/`M15`. **Bukan OOS bersih.** |
| **Holdout Sub-Blok 1 (Awal 3,5 bln)** | `2026-06-07T22:00Z .. 2026-09-22T18:20Z` | `21.098` *(59,06% holdout; 106,85 hr)* | **100,00% M5** (+24-bar lookahead) | **`TERCEMAR` — WAJIB DISKUALIFIKASI AI** | Tumpang-tindih langsung dengan latih M5 `hfm-trader:3b`. Wajib dipisahkan keras dari evaluasi AI di Fase 7B. |
| **Holdout Sub-Blok 2 (Pasca-Kontaminasi)** | **`2026-09-22T18:25Z .. 2026-12-07T00:40Z`** | **`14.624`** *(40,94% holdout; 75,26 hr)* | **0,00%** (seluruh TF berakhir `<= 2026-09-22T18:20Z`) | **`BERSIH SEJATI` (TERKUNCI FASE 7B)** | **Satu-satunya jendela bersih sejati** untuk menguji `hfm-trader:3b`. Sudah dibekukan di [`05_phase7_frozen_ai_eval.py`](05_phase7_frozen_ai_eval.py) (lolos `--dry-run-verify-lock`). |

### 1.4 Katalog *Train/Serving Skew* Terverifikasi Programatis (9 Mismatch Struktural)

1. **Makro Sintetis vs Live Tanpa Makro:** `Modelfile` & GRPO melatih model dengan `synthesize_causal_news` berisi `DXY`, `US10Y`, `VIX`, dan kalender NFP/CPI tebakan tanggal (`day 10..16`). Live `agents.py` **tidak pernah** menyuplai `DXY/US10Y/VIX`; `_drop_unsupplied_macro()` hanya menghapus kalimat halusinasi sesudah `action` terlanjur diputuskan.
2. **Rename Key Fitur:** Latih menggunakan `chg_1d_pct`, `chg_5d_pct`, `chg_20d_pct`; live `run_desk` (`agents.py:287`) me-rename seluruhnya menjadi `chg_1bar_pct`, `chg_5bar_pct`, `chg_20bar_pct`.
3. **Zero Training untuk 8 Persona Legenda & MTF:** Tidak satu pun dari 8 persona (`soros..lien`), `mtf_context`, maupun array `recent` 10 candle pernah ada di SFT/GRPO (`grpo_includes_8_forex_legends = False`, `grpo_includes_mtf_context = False`).
4. **Penalti `HOLD` Memaksa *Over-Trading*:** Fungsi reward `rew_decisive_grpo` menghukum `HOLD` sebesar **`-1,25` s.d. `-1,85`** (plus penalti bergulir hingga `-1,60` jika `HOLD > 22%`) — **jauh lebih berat daripada kerugian SL trade** (`-1,05 × 0,95 = -0,9975`)! Secara matematis RL memaksa model menghindari `HOLD` walaupun tidak ada *edge*.
5. ***Hindsight Cherry-Picking* (55% Bobot Soup):** Cabang `feature_aligned_action` membuang seluruh setup yang indikatornya sejajar namun rugi, mengajarkan probabilitas menang semu yang mustahil dicapai di live.
6. **Risk Manager SFT Asimetris:** Baris SFT `veto = (tr_target["action"] == "BUY" and ...)` **tidak pernah** melatih Risk Manager untuk memveto `SELL`, dan memicu veto terutama pada label sintetis `high_impact_whipsaw` yang tidak eksis di live.
7. **Biaya Latih Terlalu Murah:** Training memakai `SPREAD_PCT = 0,010%` (`~$0,35/oz` pada harga `$3.500`, diterapkan hanya setengah sisi pada entry `±0,5×cost`), lebih rendah **44%–68%** dari biaya RT aktual HFM `buruk` (`$0,625/oz`) dan `sangat_buruk` (`$1,078/oz`).
8. **Override Temperatur:** `Modelfile` menetapkan `temperature 0.15`, tetapi `NineRouterClient`/`OllamaClient` (`llm.py:209`) meng-hardcode **`"temperature": 0.2`**, memperburuk non-determinisme.
9. **Simulasi Latih Entry `close[i]` & Mid-Price:** Tidak memodelkan gap ke `open[i+1]`, latensi rapat ~57 detik, maupun aturan keluar spread sisi ASK pada `SELL`.

---

## 2. Audit Daya Uji Statistik `scorecard.py` (`MIN_SCORES = 20`)

Reproduksi lengkap: [`02_scorecard_power_analysis.py`](02_scorecard_power_analysis.py) → [`scorecard_power_analysis.json`](scorecard_power_analysis.json).

### 2.1 Laju Rapat Live & Distribusi R Empiris Pra-Holdout (`n = 14.542`)

Simulasi laju rapat persis `office_workflow.py` (`run_desk_quant != HOLD`, `MEETING_COOLDOWN_S = 15 menit`, `spread <= 80 pts`) pada `54.277` bar tertutup pra-holdout (`2025-08-28 .. 2026-06-05`, `281,24` hari kalender / `241` hari trading aktif):

- **Total rapat:** **`14.542`** (`7.388` BUY, `7.154` SELL) = **`51,71` rapat/hari kalender** (`60,34`/hari trading).
- **Krisis Overlap 48-Bar vs Cooldown 15 Menit:** Karena `HORIZON_BARS = 48` (4 jam) sedangkan rapat baru dibuka tiap 15 menit (3 bar), setiap rapat secara rata-rata tumpang-tindih dengan **`12,61` rapat berikutnya** (p95 = `15`, maks = `16`) yang mengukur pergerakan harga yang sama!
- **Autokorelasi Serial Empiris (`RR = 2,0`):** $\hat{\rho}_1 = +0,4820$, $\hat{\rho}_2 = +0,3157$, $\hat{\rho}_3 = +0,2147$, $\hat{\rho}_4 = +0,1404$, $\hat{\rho}_5 = +0,0900$ → **Newey-West Variance Inflation Factor `VIF(L=16) = 3,4538`** (`VIF(L=32) = 3,8226`; block-bootstrap kontigu 20 rapat = `3,4322`), bandingkan dengan rapat non-overlap 48-bar (`n = 1.084`, `VIF = 1,0491 ≈ 1,0`).
- **Inflasi *False Positive* Uji Naif:** Memakai uji-t i.i.d. biasa pada skor `scorecard.py` ber-overlap menaikkan tingkat kesalahan Tipe I ($\alpha$ nominal `5%`) menjadi **`28,53%`** (`RR = 2,0`) hingga **`30,97%`** (`RR = 2,8`)!

### 2.2 Jumlah Rapat Dibutuhkan untuk Mendeteksi Beda `0,1R` (Daya Uji 80%, $\alpha = 0,05$)

| Skenario RR | Distribusi Empiris (`SL% / TP% / TO%`) | $\hat{\sigma}_R$ Empiris *(Teoretis Biner)* | `VIF` Overlap *(NW L=16)* | $N$ i.i.d. 2-Sisi *(1-Sisi)* | $N$ Overlap Nyata NW16 2-Sisi *(1-Sisi)* | Power Verifikasi MC i.i.d. / Block-Boot | Waktu Kalender Desk-Wide *(Overlap 2-Sisi)* | Waktu Kalender 1 Bucket `ctx` Median | Waktu pada 2–5 Trade Live/Hari *(i.i.d.)* |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`1,45`** *(Range Scalp)* | `61,3% / 37,3% / 1,5%` | `1,1818` *(1,2042)* | `2,924` | `1.097` *(864)* | **`3.208`** *(2.527)* | `80,2%` / `80,3%` | `62,0` hr (`0,17` th) | **`9,61 tahun`** | `0,87–2,18 th` |
| **`2,00`** *(Default)* | `66,9% / 29,5% / 3,6%` | `1,3678` *(1,4142)* | **`3,454`** | **`1.469`** *(1.157)* | **`5.074`** *(3.997)* | `80,1%` / `81,8%` | `98,1` hr (`0,27` th) | **`15,20 tahun`** | `1,17–2,91 th` |
| **`2,80`** *(Swing Runner)* | `71,1% / 21,5% / 7,4%` | `1,5763` *(1,6733)* | `4,012` | `1.951` *(1.537)* | **`7.829`** *(6.168)* | `80,1%` / `82,2%` | `151,4` hr (`0,41` th) | **`23,46 tahun`** | `1,55–3,87 th` |

*(Catatan: Jumlah teoretis biner `{-1, +RR}` untuk 2-sisi adalah `1.139` / `1.570` / `2.198`; distribusi aktual sedikit lebih kecil $\sigma_R$ karena `1,5%–7,4%` posisi berakhir timeout 48-bar di tengah rentang `(-1, +RR)`, tetapi autokorelasi overlap 48-bar langsung melipatgandakan kebutuhan sampel **3×–4× lipat**.)*

### 2.3 Evaluasi Kelayakan `MIN_SCORES = 20` di `scorecard.py` (`TERBANTAH`)

Pada batas **`MIN_SCORES = 20`** ketika *true edge* = **`0,0R`** (nol keunggulan sejati, 20.000 simulasi i.i.d. vs blok kontigu 20-rapat aktual):

| Metrik Evaluasi di `n = 20` | RR `1,45` *(i.i.d. → Overlap)* | **RR `2,00` *(i.i.d. → Overlap)*** | RR `2,80` *(i.i.d. → Overlap)* |
|---|---|---|---|
| **Effective Sample Size ($N_{\text{eff}}$)** | `20,0` → **`6,66`** | `20,0` → **`5,83`** | `20,0` → **`4,88`** |
| **SE($\bar{R}_{20}$)** | `0,264R` → `0,457R` | `0,310R` → **`0,575R`** | `0,353R` → `0,716R` |
| **Lebar Half-Width CI 95%** | `±0,517R` → `±0,896R` | `±0,608R` → **`±1,126R`** | `±0,692R` → `±1,402R` |
| **MDE (80% Power, 2-Sisi)** | `0,739R` → `1,281R` | `0,869R` → **`1,609R`** | `0,990R` → `2,005R` |
| **MDE (80% Power, 1-Sisi)** | `0,656R` → `1,137R` | `0,771R` → **`1,428R`** | `0,878R` → `1,779R` |
| **Peluang *False Refusal* (`setup_refused`, $\bar{R}\le -0,30$)** | `15,47%` → **`30,76%`** | `17,91%` → **`37,48%`** | `21,06%` → **`41,34%`** |
| **Peluang *False Demotion* (`weight <= 0,85`)** | `17,79%` → `31,91%` | `22,65%` → **`39,50%`** | `27,21%` → `43,85%` |
| **Peluang *False Demotion* Berat (`weight <= 0,75`)** | `7,36%` → `22,20%` | `9,70%` → **`27,82%`** | `16,23%` → `38,19%` |
| **Peluang *False Promotion* (`weight >= 1,15`)** | `19,14%` → `30,44%` | `24,66%` → **`34,28%`** | `24,95%` → `32,96%` |
| **Peluang *False Promotion* Berat (`weight >= 1,25`)** | `8,87%` → `22,20%` | `12,60%` → **`26,93%`** | `15,47%` → `29,03%` |

**3 Cacat Struktural Tambahan `scorecard.py` Terverifikasi:**
1. **Memori `limit=500` vs Fragmentasi 34 Bucket `ctx`:** Di jendela bergulir 500 rapat terakhir (`store.meeting_scores(limit=500)`), hanya **`10 / 34` (`29,4%`)** bucket `ctx` yang pernah mencapai `MIN_SCORES = 20`, sementara memori `500` rapat adalah **10× lebih kecil** daripada `5.074` rapat yang dibutuhkan untuk mendeteksi `0,1R`!
2. **Distorsi Suara oleh Noise Bobot:** Pada `n = 20` overlap dengan 8 agen ber-edge `0,0R`, fluktuasi acak bobot membalik mayoritas `4 vs 3` sebesar **`16,04%`** dan bahkan membalik mayoritas `5 vs 3` sebesar **`3,20%`**.
3. **Bias Struktural Pro-`HOLD`:** Agen yang selalu memilih `HOLD` mendapatkan `r = 0,0` sehingga bobotnya terkunci di **`1,00`** selamanya. Pada realitas biaya HFM `buruk` (`mean_r = -0,1014 R`), agen aktif merosot di bawah `1,00` sebanyak **`59,97%`** pada `n = 20` (rata-rata `0,932`) dan **`66,02%`** pada `n = 100` (rata-rata `0,911`).

---

## 3. Uji Empiris Lokal Ollama `hfm-trader:3b` (`[TERCEMAR IN-TRAINING]`)

Reproduksi lengkap: [`03_eval_ollama_harness.py`](03_eval_ollama_harness.py) (checkpoint JSONL resumable di `checkpoints/`, temp SQLite di `tmp_store/`) & [`04_analyze_and_export.py`](04_analyze_and_export.py) → [`ablation_summary.json`](ablation_summary.json).

### 3.1 Benchmark Latensi Nyata pada RTX 3050 4 GB

| Mode Rapat | `n` Run | Panggilan LLM/Rapat | Rata-Rata Token | Mean Latensi | Median | p95 | Min–Maks | % Panjang 1 Bar M5 | Estimasi 500 Rapat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`single_ai`** *(Trader + Risk)* | 65 | 2,0 | 4.667 | **11,15 s** | 10,89 s | 13,18 s | 9,42–17,45 s | `3,72%` | `92,9 mnt` (**1,55 jam**) |
| **`duel`** *(Tech + Bull + Bear + T + R)* | 5 | 5,0 | 12.494 | **25,26 s** | 24,97 s | 26,50 s | 24,14–26,68 s | `8,42%` | `210,5 mnt` (**3,51 jam**) |
| **`council`** *(Tech + 8 Legenda + T + R)* | 65 | 11,0 | 18.174 | **56,98 s** | 56,60 s | **61,15 s** | 51,44–64,66 s | **`18,99%`** | `474,9 mnt` (**7,91 jam**) |

Angka **`56,98 detik/rapat`** (`7,91 jam` per 500 rapat) mengonfirmasi persis estimasi awal `BRIEF.md` (~60 detik / ~8 jam). Untuk instrumen XAUUSD M5 di mana *price discovery* berita dan mikrostruktur selesai dalam hitungan detik (`S33`, `S35`, `S51`), menunggu ~1 menit penuh hanya untuk rapat 3B homogen adalah *latency drag* yang merusak tanpa imbal balik alpha.

### 3.2 Uji A — Konsistensi / Repeatability (`TARa@5`, 100 Run Penuh)

Setiap momen identik diulang **5 kali berturut-turut** pada setelan live `OllamaClient` (`temperature = 0,2`, `response_format = json_object`):

| Mode | Momen × Repeat (`Total Run`) | `InvalidOutput` / Gagal JSON | `TARa@5` Aksi Final *(CI95 Wilson)* | Flip Rate Aksi Final | Pairwise Disagreement | Risk Manager Veto (`downgrade_to_hold`) | Halusinasi Makro (`DXY/VIX/US10Y`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`single_ai`** | `16 × 5` (`80` run, `160` calls) | `0 / 80` (`0,0%`) | **`81,25%`** `[57,0%, 93,4%]` | **`18,75%`** (`3/16` momen) | `9,38%` | **`0 / 80` (`0,0%`)** | `1,25%` run (`0,62%` calls) |
| **`council` (raw)** | `4 × 5` (`20` run, `220` calls) | `0 / 20` (`0,0%`; `0%` drop legenda) | `100,0%` `[51,0%, 100%]` | `0,0%` *(raw)* | `0,0%` *(raw)* | **`0 / 20` (`0,0%`)** | **`90,0%` run (`18,18%` calls)** |
| **`council` (live vote-gate)** | `4 × 5` (`20` run) | — | **`75,00%`** `[30,1%, 95,4%]` | **`25,00%`** (`1/4` momen) | — | — | **Tally flip `2/4`; kursi legenda flip `5/32` (`15,6%`)** |

**Detail Kritis Uji A:**
- Pada `single_ai`, 3 momen membalik arah pada candle M5 identik: `idx=6687` (`4×SELL, 1×BUY`), `idx=31767` (`4×BUY, 1×HOLD`), dan **`idx=38115` menghasilkan SEMUA TIGA AKSI (`3×SELL, 1×BUY, 1×HOLD`) pada prompt 100% identik!**
- Pada `council`, di `idx=6687` `soros` melompat `['BUY','BUY','SELL','HOLD','HOLD']`; di `idx=13173` `marcus` melompat `['HOLD','HOLD','SELL','HOLD','BUY']` sehingga tabulasi suara berubah dari `BUY=3/SELL=5` (lolos `SELL`) menjadi **`BUY=4/SELL=3/HOLD=1` (diblokir ke `HOLD` oleh gerbang suara live `office_workflow.py`)**!
- **Validitas JSON (`0,0%` `InvalidOutput`)** memang stabil berkat `json_object` + fine-tune, tetapi stabilitas *format* sama sekali tidak menjamin stabilitas *keputusan*.
- **Risk Manager PTJ Mati Total:** Menggabungkan Uji A dan Uji C, Risk Manager hanya memveto **`1 / 220` run (`0,45%`)** — dan **`0 / 80` (`0,00%`)** di mode `council` (`100%` stempel `approve`).

### 3.3 Uji B & B2 — Independensi 8 Legenda (`n = 60`, 480 Suara) & Uji *Sycophancy*

#### Distribusi Suara & Dekomposisi *Echo Chamber* 2-Blok (`n = 60` momen stratifikasi: 30 `Q=BUY`, 30 `Q=SELL`)

| Legenda (`id`) | Blok Perilaku | `BUY` | `SELL` | `HOLD` | % `BUY` | % Cocok Stance Analis Teknikal | % Cocok Quant | Flip di Uji B2 *(Stance-Flip, /10)* |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`lipschutz`** | **Blok 1 — Perma-Bull** | **60** | **0** | **0** | **`100,0%`** | `53,3%` | `50,0%` | `0 / 10` |
| **`krieger`** | **Blok 1 — Perma-Bull** | **57** | **0** | **3** | **`95,0%`** | `53,3%` | `50,0%` | `0 / 10` |
| **`kovner`** | **Blok 1 — Perma-Bull** | **55** | **2** | **3** | **`91,7%`** | `55,0%` | `53,3%` | `1 / 10` |
| **`marcus`** | **Blok 1 — Perma-Bull** | **51** | **7** | **2** | **`85,0%`** | `61,7%` | `61,7%` | `1 / 10` |
| **`soros`** | **Blok 2 — Tech Follower** | 35 | 24 | 1 | `58,3%` | **`93,3%`** | `76,7%` | **`9 / 10`** *(5× inversi BUY↔SELL!)* |
| **`druckenmiller`** | **Blok 2 — Tech Follower** | 35 | 23 | 2 | `58,3%` | `75,0%` | `75,0%` | `1 / 10` |
| **`ptj`** *(juga Risk Mgr!)* | **Blok 2 — Tech Follower** | 38 | 16 | 6 | `63,3%` | `75,0%` | `68,3%` | `1 / 10` |
| **`lien`** | **Blok 2 — Tech Follower** | 40 | 20 | 0 | `66,7%` | `73,3%` | `76,7%` | `0 / 10` |
| **TOTAL (480 suara)** | **Bias BUY Struktural** | **371** | **92** | **17** | **`77,29%`** | — | — | **`13 / 80` (`16,25%`), `9/10` momen** |

#### Matriks Kesepakatan & Penjelasan *Kappa Paradox*

- **Suara bulat `8-0`:** **`28 / 60` (`46,67%`, CI95 `[34,6%, 59,1%]`)**; mayoritas kuat `>=7/8`: **`58,33%`**; entropi ternormalisasi rata-rata: **`0,344`** (0 = seragam total, 1 = seimbang 3 arah); rata-rata kesepakatan eksak berpasangan: **`72,32%`** (`58,3%..95,0%`).
- **Mengapa Fleiss' $\kappa$ gabungan tampak rendah (`0,2409`, CI95 `[0,176, 0,309]`) padahal kesepakatan eksak `72,32%`?** Ini contoh buku teks ***Kappa Paradox*** (Feinstein & Cicchetti 1990): dominasi ekstrem kelas `BUY` (`77,29%`) membuat peluang kebetulan $P_e = 0,636$ sangat tinggi, dan `lipschutz` (`100% BUY`, varians `0`) menghasilkan Cohen's $\kappa = 0,000$ dengan semua 7 legenda lain!
- **Bukti *Echo Chamber* 2-Blok yang Sesungguhnya:**
  - **Blok 1 (`lipschutz`, `krieger`, `kovner`, `marcus`):** `92,9%` suara adalah `BUY` dengan kesepakatan berpasangan **`87,50%`** — berfungsi sebagai **4 kursi *perma-bull* permanen** yang hampir tidak pernah memilih `SELL` atau `HOLD`.
  - **Blok 2 (`soros`, `druckenmiller`, `ptj`, `lien`):** **Fleiss' $\kappa = 0,6268$**, rata-rata Cohen's $\kappa = 0,6289$, kesepakatan eksak **`81,39%`**, korelasi Pearson antar anggota sangat tinggi: `druckenmiller ↔ lien` (**$\kappa = 0,7931$, $r = 0,8447$**), `druckenmiller ↔ ptj` ($\kappa = 0,6508$, $r = 0,7638$), `ptj ↔ lien` ($\kappa = 0,6250$, $r = 0,7408$), `soros ↔ ptj` ($\kappa = 0,5532$, $r = 0,6835$). Mereka saling mengkloning berdasarkan `mtf_context` dan `reports["technical"]["stance"]`.
- **Uji B2 *Sycophancy* / Kebocoran `_legend_angle` (`n = 10` momen, `80` pasangan suara):** Dengan angka OHLC, indikator, dan MTF **100% identik**, membalik label teks `reports["technical"]["stance"]` (`bullish ↔ bearish`) membalik suara minimal 1 legenda di **`90,0%` (`9/10`) momen** (`13/80 = 16,25%`, CI95 `[9,8%, 25,8%]`), dengan **`soros` membalik `9/10` kali** (`5×` inversi penuh `BUY ↔ SELL`).
- **Halusinasi Makro Akut di Council:** **`57 / 60` (`95,0%`)** rapat council menghalusinasikan `DXY`/`VIX`/`US10Y` (`16,06%` dari seluruh `660` panggilan LLM) vs **`0 / 60` (`0,0%`)** pada `single_ai` — membuktikan bahwa prompt persona legenda yang menyebut "macro/USD/yield" secara langsung memicu halusinasi dari memori latih sintetis model!
- ***Double-Counting* `ptj`:** Pada `48/60` (`80%`) rapat, `ptj` memberi suara di dewan lalu langsung menyetujui proposal sebagai Risk Manager; pada `6/60` rapat, `ptj` memilih `HOLD` di dewan tetapi tetap memberi stempel `approve` pada trade sebagai Risk Manager!

### 3.4 Uji C — Ablasi 5 Kondisi pada 60 Momen Stratifikasi Identik (`[TERCEMAR IN-TRAINING]`)

Seluruh 5 kondisi dievaluasi pada **60 momen sinyal quant non-overlapping (`>= 48` bar terpisah, `30 BUY / 30 SELL`, tersebar merata sepanjang `2025-08-28 .. 2026-06-05`)**, dengan aturan `SL = 1,5×ATR`, `TP = 2,0R`, `open[t+1]`, SL-first konservatif, dan swap rollover HFM (`00:00 Europe/Athens`, 3× Rabu). Waktu eksekusi GPU aktual untuk 60 momen (`single_ai` + `council`) adalah **~68 menit** (+11 menit Uji B2).

#### Tabel Utama — Skenario Biaya **`buruk`** (Gerbang Wajib Fase 7) & **`sangat_buruk`** / **`normal`** / **`buruk_delay1`**

| Kondisi Ablasi (`n_momen = 60`, `[TERCEMAR IN-TRAINING]`) | Trade (`Pass%`) | `B / S / H` | `normal` Mean R *(CI 95%)* | **`buruk` Mean R *(CI 95%)*** | `buruk` WR / PF / Tot R | `buruk` `p` vs Acak *(Pass / Dir)* | `sangat_buruk` Mean R *(CI 95%)* | `buruk_delay1` Mean R *(+1 bar)* |
|---|---:|---|---:|---:|---|---:|---:|---:|
| **`(a)` Quant Saja** (`run_desk_quant`) | `60` (`100%`) | `30 / 30 / 0` | `-0,2111` `[-0,547, +0,146]` | **`-0,2763`** `[-0,610, +0,078]` | `26,7%` / `0,645` / `-16,58R` | *baseline* | `-0,3486` `[-0,673, -0,003]` | `-0,0083` `[-0,351, +0,355]` |
| **`(b)` Penyaring Acak** (`k=51/60`, 5.000 MC) | `51` (`85%`) | *prop.* | `-0,2122` `[-0,366, -0,071]` | **`-0,2777`** `[-0,442, -0,146]` | *null* / `-14,16R` | *referensi null* | `-0,3503` `[-0,524, -0,223]` | `-0,0093` `[-0,166, +0,114]` |
| **`(c)` Satu AI** *(Trader + Risk, 0 legenda)* | `58` (`96,7%`) | `35 / 23 / 2` | `-0,2197` `[-0,553, +0,136]` | **`-0,2881`** `[-0,617, +0,068]` | `25,9%` / `0,625` / `-16,71R` | `0,570` / `0,607` | `-0,3613` `[-0,684, -0,020]` | `-0,0064` `[-0,352, +0,355]` |
| **`(d)` 8 Legenda Suara Setara** *(live gate)* | `51` (`85,0%`) | `37 / 14 / 9` | `-0,2282` `[-0,575, +0,132]` | **`-0,3039`** `[-0,649, +0,054]` | `23,5%` / `0,605` / `-15,50R` | **`0,623`** / `0,613` | `-0,3827` `[-0,686, -0,026]` | **`-0,1311`** `[-0,485, +0,252]` |
| **`(e)` 8 Legenda Berbobot Rapor** (`scorecard` WF) | `51` (`85,0%`) | `37 / 14 / 9` | `-0,2282` `[-0,575, +0,132]` | **`-0,3039`** `[-0,649, +0,054]` | `23,5%` / `0,605` / `-15,50R` | **`0,623`** / `0,616` | `-0,3827` `[-0,686, -0,026]` | **`-0,1311`** `[-0,485, +0,252]` |
| *Diagnostik: `(d_raw)` Council tanpa vote-gate* | `60` (`100%`) | `37 / 23 / 0` | `-0,1144` `[-0,461, +0,254]` | `-0,1804` `[-0,522, +0,187]` | `28,3%` / `0,757` / `-10,82R` | *NA* / `0,323` | `-0,2509` `[-0,587, +0,115]` | `+0,0042` `[-0,349, +0,370]` |
| *Diagnostik: `(c)` & `(d)` filter ketat searah Quant* | `47` / `39` | `27/20` · `26/13` | `-0,3021` / `-0,2254` | `-0,3824` / `-0,3184` | `23,4%` / `23,1%` | *lebih buruk lagi* | `-0,4684` / `-0,4142` | `-0,0526` / `-0,0963` |
| *Pembanding Pasif: Always BUY / Always SELL* | `60` / `60` | `60/0` · `0/60` | `-0,1758` / `-0,1626` | `-0,2919` / `-0,1731` | `25,0%` / `31,7%` | — | `-0,3625` / `-0,2454` | `-0,0814` / `-0,1301` |

**5 Temuan Kunci dari Uji C:**
1. **Nol Nilai Tambah AI di Semua Skenario Biaya:** Pada `normal`, `buruk`, `sangat_buruk`, maupun `buruk_delay1`, **seluruh kondisi AI (`(c)`, `(d)`, `(e)`) menghasilkan mean R NEGATIF dan lebih buruk daripada sinyal Quant polos `(a)` serta penyaring acak `(b)`** (`p_vs_rand = 0,54..0,95`; selisih berpasangan *unconditional* vs `(a)` di `buruk`: `single_ai = -0,0021R [-0,283, +0,286]`, `council = +0,0180R [-0,278, +0,319]` semata-mata karena mengambil 9 trade lebih sedikit pada permainan ber-expectancy negatif!).
2. **8 Legenda Lebih Buruk dari 1 AI Tunggal (`S77` Terkonfirmasi):** Di setiap skenario (`normal`, `buruk`, `sangat_buruk`, `buruk_delay1`), rapat 8 legenda `(d)/(e)` yang memakan **5,1× waktu komputasi** (`57,0s` vs `11,2s`) justru mencatat rata-rata R per trade **lebih buruk** daripada `single_ai` (`-0,3039R` vs `-0,2881R` di `buruk`; `-0,1311R` vs `-0,0064R` di `buruk_delay1`, di mana council jatuh ke persentil ke-4,7 penyaring acak, `p = 0,953`!).
3. **Efek Toksik Gerbang Suara 8 Legenda (Bukti Mekanistik):** Tanpa gerbang suara, `d_raw` (`0` HOLD, `37 BUY / 23 SELL`) mencatat `-0,1804 R` (tetap negatif & kalah dari `Always SELL = -0,1731 R`, `p_dm = 0,323` vs permutasi acak arah sama). Ketika gerbang suara `office_workflow.py` diterapkan, ia memblokir **`9` proposal — dan `9/9` (`100%`) adalah `SELL`** yang dikalahkan oleh 4 kursi *perma-bull*! Padahal 9 `SELL` yang diblokir tersebut mencetak **`+0,5191 R` rata-rata (`+4,67 R` total di `buruk`; `+0,7711 R` / `+6,94 R` di `buruk_delay1`)** — membuktikan bahwa dewan 8 legenda secara sistematis **membuang sinyal `SELL` yang untung dan meloloskan sinyal `BUY` yang rugi**.
4. **Kegagalan Total `scorecard.py` Walk-Forward `(e)`:** Pada `40` rapat pasca-`MIN_SCORES = 20` (rapat `#21..#60`), `scorecard.py` mengubah **`0 / 60` keputusan** dibanding suara setara (`-0,5631 R [-0,920, -0,198]` untuk keduanya!), memicu **`0` `setup_refused`** (fragmentasi 34 bucket), dan seluruh `13/13` agen berakhir rugi (`avg_r` antara `-0,08R` `druckenmiller` hingga `-0,27R` `ptj` & `lien`; bobot terkompresi seragam `0,77..0,93`).
5. **Pecahan per Rezim Pasar (Cek Patologi FINSABER `S75` di `buruk`):**
   - **Rezim `bull` (`n = 28`):** Council memilih **`25 BUY, 0 SELL, 3 HOLD`** (agresif satu arah) namun tetap rugi berat **`-0,5253 R [-0,896, -0,050]`** (WR `16,0%`, PF `0,376`; Quant `-0,5766 R`).
   - **Rezim `bear` (`n = 17`):** Council mencatat **`-0,4081 R [-1,009, +0,195]`** (WR `20,0%`, PF `0,495`; Single AI `-0,2183 R`, Quant `-0,4134 R`).
   - **Rezim `ranging` (`n = 15`):** Satu-satunya rezim di mana Quant kebetulan positif (`+0,4396 R [-0,430, +1,293]`), namun **AI justru merusaknya**: Single AI turun ke `+0,0119 R` (`-0,43R` degradasi) dan Council turun ke `+0,3415 R` (hanya meloloskan `10 BUY / 1 SELL`, membuang sinyal `SELL` ranging).

*(Catatan transparansi lebar CI 95%: pada `n = 60` momen non-overlapping dengan $\sigma_R \approx 1,35$, half-width CI 95% adalah `±0,34R` — konsisten dengan power analysis Bagian 2 — namun konsistensi arah negatif di seluruh 4 skenario biaya, kegagalan di `sangat_buruk` dengan CI95 ketat `< 0`, bukti kausal penghancuran `+4,67R` oleh 4 kursi perma-bull, dan fakta bahwa seluruh sampel adalah `[TERCEMAR IN-TRAINING]` memberikan kepastian tinggi bahwa tidak ada keunggulan AI tersembunyi.)*

---

## 4. Matriks Status Temuan (Label Wajib `BRIEF.md`) & Rekomendasi

### 4.1 Matriks Status Temuan Fase 6

| ID | Klaim / Hipotesis | Label Resmi | `n` Sampel | Bukti Utama & CI 95% | Tag Data |
|---|---|---|---|---|---|
| `F6-01` | `hfm-trader:3b` bebas kontaminasi data uji & bebas *train/serving skew* | **`TERBANTAH`** | `254.508` baris | M5 train + 24-bar tembus `2026-09-22T18:20Z` (`59,06%` holdout & `100%` pra-holdout tercemar); `100%` HistData tercemar lintas-TF; `58%` OOS notebook bocor; 9 skew struktural. | Metadata Timestamp |
| `F6-02` | `MIN_SCORES = 20` di `scorecard.py` memadai untuk mendeteksi beda `0,1R` (power 80%) | **`TERBANTAH`** | `14.542` rapat | Butuh `5.074` rapat overlap (`1.469` i.i.d.) vs `limit=500`; `N_eff(20) = 5,83`; MDE `1,61R`; CI95 `±1,13R`; false refusal `37,5%`. | Pra-Holdout HFM |
| `F6-03` | Latensi rapat 8 legenda tidak mengganggu eksekusi M5 | **`TERBANTAH`** | `65` run GPU | `56,98s` mean (p95 `61,15s`, `18,99%` bar M5; `500` rapat = `7,91 jam`) vs `single_ai` `11,15s`. | `[TERCEMAR]` |
| `F6-04` | Keputusan AI konsisten / deterministik saat prompt identik diulang 5× | **`TERBANTAH`** | `100` run (`80` S + `20` C) | `single_ai` `TARa@5 = 81,25%` `[57,0%, 93,4%]` (`18,75%` flip); `council` gated `TARa@5 = 75,0%` `[30,1%, 95,4%]` (`5/32` kursi legenda flip); Risk veto `0,45%` (`1/220`). | `[TERCEMAR]` |
| `F6-05` | 8 legenda di council independen & beragam pendapat | **`TERBANTAH`** | `60` rapat (`480` suara) | `77,29%` BUY, `3,54%` HOLD, `46,67%` suara bulat 8-0; echo chamber 2-blok (Blok 1 `87,5%` agree / `93%` BUY; Blok 2 Fleiss $\kappa=0,63$, $r\le 0,84$); `95%` rapat halusinasi makro. | `[TERCEMAR]` |
| `F6-06` | 8 legenda kebal terhadap label `technical.stance` di `_legend_angle` | **`TERBANTAH`** | `80` pasangan (`10` momen) | `16,25%` `[9,8%, 25,8%]` kursi membalik suara; `90%` momen terpengaruh (`soros` membalik `9/10` kali pada angka pasar identik). | `[TERCEMAR]` |
| `F6-07..26` | AI (`single_ai`, 8 legenda setara, atau 8 legenda berbobot `scorecard`) memberi *edge* bersih & mengalahkan penyaring acak | **`TERBANTAH`** | `60` momen (`51–58` trade) | Di `buruk`: Quant `-0,276R`, Acak `-0,278R`, Single AI `-0,288R` (`p=0,570`), Council Setara/Rapor **`-0,304R [-0,649, +0,054]`** (`p=0,623`); gerbang suara memblokir 9 `SELL` bernilai `+4,67R`. | `[TERCEMAR IN-TRAINING]` |
| *Fase 7B* | Performa `hfm-trader:3b` pada jendela bersih pasca-kontaminasi (`> 2026-09-22T18:20Z`) | **`BELUM DIKETAHUI`** | `14.624` bar *(terkunci)* | Belum dibuka sesuai Kunci Holdout; script beku `05_phase7_frozen_ai_eval.py` siap untuk eksekusi sekali jalan Fase 7B. | `BERSIH SEJATI` *(Locked)* |

### 4.2 Rekomendasi Terurut dari Dampak Terbesar *(Jangan Terapkan ke Kode — Untuk Laporan Final)*

1. **[BUANG — Dampak Terbesar] Hapus Rapat 8 Legenda (`debate_mode="council"`) & Model `hfm-trader:3b` dari Jalur Eksekusi M5:** Memakan ~57 detik/rapat (19% durasi bar), menghalusinasikan makro di 95% rapat, membentuk *echo chamber* perma-bull 4 kursi yang aktif memblokir sinyal `SELL` menguntungkan, dan kalah dari penyaring acak bahkan pada data latihnya sendiri.
2. **[BUANG — Dampak Besar] Nonaktifkan Pembobotan Otomatis & `setup_refused` pada `scorecard.py` dengan `MIN_SCORES = 20`:** Dengan $N_{\text{eff}} = 5,83$, `scorecard.py` memblokir `37,5%` setup adil secara acak, mendistorsi suara oleh noise, memihak agen `HOLD` pasif, dan secara matematis tidak akan pernah mencapai daya uji 80% di dalam batas `limit = 500`.
3. **[BUANG / ROMBAK TOTAL] Hentikan Penggunaan Risk Manager LLM (`ptj`) sebagai Pengaman Eksekusi:** Dengan tingkat veto `0,00%` (`0/80`) di council dan `0,71%` (`1/140`) di single AI, veto LLM hanyalah ilusi keamanan; seluruh batas risiko wajib ditegakkan oleh kode deterministik murni.
4. **[UBAH — Jika Riset LLM Ingin Dilanjutkan di Masa Depan]** Jangan pernah melatih LLM trading di timeframe M5 dengan data multi-TF tanpa *purge* tanggal global; hilangkan berita sintetis dan penalti `HOLD`; jangan gunakan model homogen 3B untuk simulasi "dewan multi-agen"; dan evaluasi hanya pada jendela waktu yang 100% pasca-cutoff latih (serta konfirmasi sekali jalan pada `> 2026-09-22T18:20Z` di Fase 7B).

---

## 5. Reproduksibilitas, Keterbatasan, & Risiko Terbuka

- **Cara Mengulang dari Nol (di `riset/.venv/Scripts/python.exe`):**
  1. `riset/fase6_ai/01_audit_contamination.py` → `contamination_audit.json`
  2. `riset/fase6_ai/02_scorecard_power_analysis.py` → `scorecard_power_analysis.json`
  3. `riset/fase6_ai/03_eval_ollama_harness.py --exp all --n-bc 60 --n-a-single 16 --n-a-council 4 --n-b2 10 --n-lat 5` → `checkpoints/*.jsonl` (resumable, ~115 menit di RTX 3050 4 GB)
  4. `riset/fase6_ai/04_analyze_and_export.py` → `ablation_summary.json` & [`percobaan_fase6.csv`](percobaan_fase6.csv) (`27` baris percobaan)
  5. Verifikasi beku Fase 7B: `riset/fase6_ai/05_phase7_frozen_ai_eval.py --dry-run-verify-lock`
- **Apa yang tidak dicek / keterbatasan:** (1) Uji empiris Fase 6 mengevaluasi `news = None` karena arsip berita live historis tidak tersedia (identik dengan kondisi mayoritas bar live tanpa rilis ±30m); (2) ukuran sampel Ablasi Uji C adalah `n = 60` momen non-overlapping (lebar CI 95% `±0,34R`, dibatasi oleh ~57 detik/rapat di RTX 3050 4 GB) dan `n = 4` momen (20 run) untuk repeatability `council`; (3) seluruh sampel pra-holdout Fase 6 bersifat `[TERCEMAR IN-TRAINING]`.
- **Risiko terbesar:** Jendela bersih sejati di holdout (`> 2026-09-22T18:20Z`, `75,26` hari, `14.624` bar) kemungkinan hanya memuat ~250–300 blok 48-bar non-overlapping, sehingga jika AI memfilter sebagian sinyal di Fase 7B, jumlah trade berisiko `< 200` (yang sesuai `BRIEF.md` wajib berlabel `BELUM TERBUKTI` bila kebetulan positif, atau langsung `TERBANTAH` jika kembali negatif seperti temuan pra-holdout).
