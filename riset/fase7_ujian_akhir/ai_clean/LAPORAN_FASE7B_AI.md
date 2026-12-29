# LAPORAN FASE 7B — UJIAN AKHIR AI BERSIH *ONE-SHOT* (`true_utc > 2026-09-22T18:20:00+00:00`)

**Agen:** `ai` | **Tanggal:** `2026-12-29 UTC` | **Mode Eksekusi:** *ONE-SHOT* atas skrip beku [`riset/fase6_ai/05_phase7_frozen_ai_eval.py`](../../fase6_ai/05_phase7_frozen_ai_eval.py) (SHA256 diverifikasi identik sebelum & sesudah: `fdc40cce1efdab476cc5e8755c0abc84f335a51d2b00d07a789ed3acfcfceb93`; `0` perubahan prompt/model/parameter).  
**Jendela Bersih Sejati:** `2026-09-22T18:25:00Z .. 2026-12-07T00:40:00Z` (`14.624` bar M5 tertutup, `75,26` hari kalender, Open `$4.355,35` → Close `$3.808,22`, **Buy & Hold `-12,56%`** — rezim *bear market*).  
**Akuntansi Biaya Utama:** Simulator eksak `sim_core.py` Fase 2/3/7A (DST-aware `Europe/Athens` + `America/New_York`, `ep_ref` SL/TP, swap 3× Rabu, SL-first konservatif, `open[t+1]` & stres latensi `open[t+2]`), dengan pembanding langsung terhadap `eval_utils.py`.

---

## 1. Putusan Akhir Fase 7B (Satu Halaman)

| Kategori Uji | Putusan Resmi (`BRIEF.md`) | Ringkasan Bukti Bersih (`> 2026-09-22T18:20Z`) |
|---|---|---|
| **Syarat Lulus Profitabilitas Fase 7** (`buruk`, `CI95_lo > 0`, `p_rand < 0,05`, `n >= 200`) | **`0 / 5` LULUS → `BELUM TERBUKTI`** (`BELUM DIKETAHUI` di CSV) | Seluruh `5` kondisi memiliki **`n = 22..30 << 200`**, seluruh **CI 95% melintasi nol** (`[-0,356, +0,942]`), **0 kondisi signifikan vs acak** (`p_rf = 0,085..0,529`, `p_dm = 0,061..0,222`), profit council runtuh saat jeda 1 bar (`buruk_delay1 = +0,125R`, `p_rf = 0,458`), dan **`scorecard.py` `(e)` justru menghancurkan `-4,93 R`** begitu `MIN_SCORES=20` aktif! |
| **Patologi Struktural 1 — *Echo Chamber* Perma-Bull 8 Legenda** | **`TERBANTAH`** *(klaim independen/bebas bias gagal di data bersih)* | Bahkan di ***bear market* `-12,56%`**, **`70,0%` (`168/240`, CI95 `[63,9%, 75,5%]`)** suara legenda adalah **`BUY`** dan hanya **`2,92%` (`7/240`) `HOLD`**. Blok 1 (`lipschutz` **100% BUY**, `marcus` **100% BUY**, `krieger` **90%**, `kovner` **90%**) = **`95,0%` BUY** (`90,6%` agree); Blok 2 (`soros`, `druckenmiller`, `ptj`, `lien`) = **Fleiss $\kappa = 0,7975$** (`89,4%` agree). |
| **Patologi Struktural 2 — Halusinasi Makro (`DXY/VIX/US10Y`)** | **`TERBANTAH`** *(klaim bebas halusinasi gagal di data bersih)* | Telemetri HTTP *read-only* (`390/390` panggilan Ollama) membuktikan **`24 / 30` (`80,0%`, CI95 `[62,7%, 90,5%]`)** rapat `council` menghalusinasikan `DXY` (`41×`), `VIX` (`36×`), atau `US10Y` (`10×`) tanpa suplai makro (vs `1/30 = 3,3%` di `single_ai`). |
| **Patologi Struktural 3 — Veto Risk Manager PTJ** | **`TERBANTAH`** *(veto LLM mati total di data bersih)* | **`0 / 30` (`0,00%`)** di `single_ai`, **`0 / 30` (`0,00%`)** di `council` → **`0 / 60` (`0,00%`, CI95 `[0,0%, 6,0%]`)** veto gabungan (`100%` *rubber stamp* `approve`). |
| **Patologi Struktural 4 — Latensi Eksekusi M5** | **`TERBANTAH`** *(terlalu lambat untuk M5)* | `council` memakan median **`60,94s`**, mean **`98,38s`** (`CI95 [76,5s, 123,1s]`, p95 `254,67s` saat *thermal throttling* laptop = **`32,8%` panjang 1 bar M5**) vs `single_ai` median `12,80s` (mean `19,84s`). |

---

## 2. Tabel Ablasi 5 Kondisi pada Data Bersih (`sim_core.py` Eksak DST-Aware)

Sampel *one-shot*: **`30` momen sinyal quant non-overlapping (`>= 48` bar terpisah, `13 BUY / 17 SELL`)** tersebar merata dari `2026-09-22T18:30Z` s.d. `2026-12-04T15:55Z` (`SL = 1,5×ATR`, `TP = 2,0R`, `horizon = 48` bar, `open[t+1]`, SL-first).

### 2.1 Skenario Biaya **`buruk`** (Gerbang Wajib Fase 7) & Stres Latensi **`buruk_delay1`** (`open[t+2]`)

| Kondisi (`n_momen = 30`, **BERSIH**) | Trade (`Pass%`) | `B / S / H` | `sim_core` Mean R *(CI 95%)* | `sim_core` WR / PF / Tot R | `eval_utils` Mean R *(Δ)* | `p` vs Acak *(Pass / Dir)* | `buruk_delay1` Mean R *(CI 95%, p_rf)* | Putusan Fase 7 |
|---|---:|---|---:|---|---:|---:|---:|---|
| **`(a)` Quant Saja** | `30` (`100%`) | `13 / 17 / 0` | `+0,2258` `[-0,290, +0,745]` | `43,3%` / `1,382` / `+6,77R` | `+0,2398` `(-0,014)` | *baseline* | `+0,1185` `[-0,392, +0,664]` | **`BELUM TERBUKTI`** (`n=30<200`, CI<0) |
| **`(b)` Acak Setara `(d)`** *(5.000 MC)* | `26` (`86,7%`) | *prop.* | `+0,2243` `[-0,016, +0,396]` | *null pass-rate* | — | *referensi* | `+0,1177` `[-0,141, +0,296]` | *referensi null* |
| **`(c)` Satu AI** *(Trader+Risk)* | `30` (`100%`) | `14 / 16 / 0` | `+0,3310` `[-0,216, +0,877]` | `46,7%` / `1,600` / `+9,93R` | `+0,3450` `(-0,014)` | *NA* / `0,061` | `+0,1279` `[-0,376, +0,669]` | **`BELUM TERBUKTI`** (`n=30<200`, CI<0) |
| **`(d)` 8 Legenda Setara** *(live gate)* | `26` (`86,7%`) | `14 / 12 / 4` | `+0,3593` `[-0,222, +0,942]` | `46,1%` / `1,644` / `+9,34R` | `+0,3739` `(-0,015)` | `0,085` / `0,071` | `+0,1252` `[-0,454, +0,707]` (`p=0,458`) | **`BELUM TERBUKTI`** (`n=26<200`, CI<0) |
| **`(e)` 8 Legenda Rapor** (`scorecard` WF) | **`22`** (`73,3%`) | `14 / 8 / 8` | **`+0,2003`** `[-0,356, +0,883]` | `40,9%` / `1,327` / **`+4,41R`** | `+0,2151` `(-0,015)` | **`0,529`** / `0,222` | **`+0,0636`** `[-0,490, +0,744]` (`p=0,607`) | **`BELUM TERBUKTI`** (`n=22<200`, kalah Quant!) |
| *Diagnostik: `(d_raw)` tanpa vote-gate* | `29` (`96,7%`) | `14 / 15 / 1` | `+0,3199` `[-0,203, +0,844]` | `44,8%` / `1,560` / `+9,28R` | `+0,3344` `(-0,015)` | *NA* / `0,080` | `+0,1100` `[-0,412, +0,634]` (`p=0,597`) | *diagnostik* |
| *Pasif: Always BUY / Always SELL* | `30` / `30` | `30/0` · `0/30` | `+0,0551` / `-0,0674` | `+1,65R` / `-2,02R` | — | — | `-0,0059` / `-0,0994` | *pasif* |

### 2.2 Perbandingan Skenario `normal` & `sangat_buruk` (`sim_core.py` Eksak)

| Kondisi | `normal` Mean R *(CI 95%, Tot R)* | `sangat_buruk` Mean R *(CI 95%, Tot R)* |
|---|---|---|
| `(a)` Quant Saja (`n=30`) | `+0,2428` `[-0,272, +0,762]` (`+7,28R`) | `+0,1492` `[-0,364, +0,666]` (`+4,48R`) |
| `(c)` Satu AI (`n=30`) | `+0,3475` `[-0,198, +0,892]` (`+10,42R`) | `+0,2553` `[-0,266, +0,771]` (`+7,66R`) |
| `(d)` 8 Legenda Setara (`n=26`) | `+0,3757` `[-0,203, +0,957]` (`+9,77R`) | `+0,2776` `[-0,269, +0,861]` (`+7,22R`) |
| `(e)` 8 Legenda Rapor WF (`n=22`) | `+0,2174` `[-0,337, +0,897]` (`+4,78R`) | `+0,1657` `[-0,398, +0,853]` (`+3,65R`) |

**4 Temuan Kritis dari Ablasi Bersih:**
1. **Mengapa mean R titik terlihat positif (`+0,20..+0,36R`) namun tidak membuktikan keunggulan?** Pada `n = 22..30`, *standard error* adalah **`~0,28R`** (`CI95` selebar **`±0,58R`**!). Bahkan `a_quant_only` pada 30 titik berjarak seragam ini kebetulan mencetak `+0,2258R`, padahal pada **seluruh `25.476` sinyal `run_desk_quant` di holdout Fase 7A (`#30/#32`)**, `buruk = -0,0692R` (dan `-0,124..-0,184R` lewat `tactics_rl`)! Artinya `+0,23R` pada 30 titik ini murni varians sampel kecil (`n=30`), dan tambahan AI di atas Quant gagal lolos `p < 0,05` (`p_rf = 0,085`, `p_dm = 0,071`) serta langsung menguap habis begitu latensi 1 bar (`buruk_delay1 = +0,125R`, `p_rf = 0,458`) dimasukkan!
2. **Konfirmasi Empiris Kerusakan `scorecard.py` `(e)`:** Begitu `MIN_SCORES = 20` terlampaui pada rapat `#21..#30` (`10` rapat aktif), pembobotan noise `scorecard.py` mengubah **`4` keputusan** (memblokir `4` trade `SELL` tambahan — total `7` diblokir oleh `weighted_tally`), **memotong total profit lebih dari separuh (`+9,34R` → `+4,41R`, kehilangan `-4,93R`!)** dan menjatuhkan `(e)` di bawah Quant polos (`+0,200R < +0,226R`) maupun penyaring acak (`p_rf = 0,529`)! Ini mengonfirmasi persis prediksi teoritis Fase 6 (`F6-02`: `MIN_SCORES=20` adalah mesin noise).
3. **Konfirmasi Bias `SELL` pada Gerbang Suara:** `3/3` (`100%`) trade yang diblokir oleh gerbang suara setara `(d)` adalah sinyal `SELL` (`mean = -0,0218R` pada 3 kasus ini), dan seluruh `4/4` trade tambahan yang diblokir `scorecard.py` `(e)` juga **`SELL`** (`12 SELL → 8 SELL`, sementara `14 BUY → 14 BUY`, **0 BUY pernah diblokir**!).
4. **Paritas Simulator (`sim_core.py` vs `eval_utils.py`):** Konsisten dengan audit `@penyanggah` di Fase 6 (`#34`), `eval_utils.py` lebih optimistis sekitar `+0,014..+0,015R` di `buruk` (`+0,035R` di `sangat_buruk`) dibanding `sim_core.py` eksak; seluruh peringkat dan putusan identik.

---

## 3. Perbandingan Langsung: Fase 6 `[TERCEMAR]` vs Fase 7B `[BERSIH]`

| Metrik Struktural | Fase 6 Pra-Holdout (`n=60`, `[TERCEMAR]`) | Fase 7B Pasca-Kontaminasi (`n=30`, `[BERSIH]`, B&H `-12,56%`) | Konsistensi Lintas Rezim |
|---|---|---|---|
| **Bias Suara `BUY` 8 Legenda** | `77,29%` (`371/480`) | **`70,00%`** (`168/240`, CI95 `[63,9%, 75,5%]`) | **IDENTIK** (tetap 70% BUY di bear market `-12,6%`!) |
| **Proporsi `HOLD` 8 Legenda** | `3,54%` (`17/480`) | **`2,92%`** (`7/240`, CI95 `[1,4%, 5,9%]`) | **IDENTIK** (efek permanen penalti HOLD GRPO) |
| **Blok 1 Perma-Bull (`lipschutz/krieger/kovner/marcus`)** | `92,9% BUY`, agree `87,5%` | **`95,0% BUY`**, agree **`90,56%`** (`lipschutz` & `marcus` **100% BUY**) | **IDENTIK / LEBIH PARAH** |
| **Blok 2 Tech-Followers (`soros/druckenmiller/ptj/lien`)** | Fleiss $\kappa = 0,6268$, agree `81,4%` | **Fleiss $\kappa = 0,7975$**, agree **`89,44%`** | **IDENTIK / LEBIH PARAH** |
| **Halusinasi Makro `DXY/VIX/US10Y` (Council)** | `95,0%` rapat (`57/60`), `16,06%` calls | **`80,0%` rapat (`24/30`, CI95 `[62,7%, 90,5%]`)**, `14,55%` calls | **IDENTIK** |
| **Tingkat Veto Risk Manager PTJ** | `0,00%` council (`0/80`); `0,45%` total (`1/220`) | **`0,00%` council (`0/30`); `0,00%` total (`0/60`)** | **IDENTIK (MATI TOTAL)** |
| **Latensi Council (Median / Mean)** | `56,60s` / `56,98s` (`19,0%` bar M5) | **`60,94s` / `98,38s`** (`32,8%` bar M5, p95 `254,7s`) | **IDENTIK / MEMBURUK** |

---

## 4. Keterbatasan & Rekomendasi Final Fase 7B

- **Artefak & Reproduksibilitas:** [`run_fase7b_oneshot_observer.py`](run_fase7b_oneshot_observer.py), [`phase7_clean_ai_ablation.jsonl`](phase7_clean_ai_ablation.jsonl) (`30` baris bersih), [`ollama_http_telemetry.jsonl`](ollama_http_telemetry.jsonl) (`390` baris HTTP), [`analyze_fase7b_clean.py`](analyze_fase7b_clean.py), [`fase7b_clean_summary.json`](fase7b_clean_summary.json), dan [`../percobaan_fase7_ai.csv`](../percobaan_fase7_ai.csv) (`16` baris, skema 16 kolom).
- **Apa yang tidak bisa dibuktikan secara fundamental:** Karena jendela pasca-kontaminasi `hfm-trader:3b` hanya sepanjang `75,26` hari (`14.624` bar) dan rapat non-overlapping `>= 48` bar dibatasi `n = 30`, **tidak ada klaim profitabilitas positif AI yang dapat lolos ambang `n >= 200` `BRIEF.md`** (berstatus **`BELUM TERBUKTI`**). Namun keempat kegagalan arsitektural (*echo chamber* 95% perma-bull di tengah *bear market*, 80% rapat halusinasi makro, 0% veto Risk Manager, latensi 61–98 detik, plus kerusakan `-4,93R` oleh `scorecard.py`) **terkonfirmasi ulang secara telak di luar data latih**, memperkuat penuh rekomendasi **BUANG** terhadap `hfm-trader:3b`, rapat 8 legenda, dan pembobotan `scorecard.py` (`MIN_SCORES = 20`).
