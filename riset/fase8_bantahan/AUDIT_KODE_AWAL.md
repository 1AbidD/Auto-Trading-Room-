# AUDIT KODE & NOTEBOOK AWAL — PENYANGGAH (FASE 8)

Tanggal: 2026-12-29 | Mode: READ-ONLY (zero perubahan repo, zero akses `.env`/`config.json`/`state.db`, zero akses holdout 6 bulan).  
Verifikasi matematis & unit check independen: `riset/fase8_bantahan/audit_math_checks.py`.

---

## Ringkasan Temuan Kritis (Urut Dampak Terbesar)

| ID | Severitas | Komponen | Cacat Utama | Dampak ke Riset / Produksi |
|---|---|---|---|---|
| **A1** | **FATAL** | `ml_pipeline/colab_rl_grpo_qwen25_3b.ipynb` | Split 85/15 **per timeframe** tanpa purge + `XAUUSD_10Y_RL.csv.gz` (des 2026) | **Kontaminasi silang timeframe** (train M5 s/d ~Sep 2026 menimpa seluruh "OOS" D1/H1) + **risiko tinggi 3 bulan pertama holdout 6 bulan ikut tercemar oleh `hfm-trader:3b`** (wajib cek tanggal pasti di Fase 1 & 6). |
| **A2** | **FATAL** | `office_workflow.py` + `analysis.py` + `market.py` | **Forming-candle leakage & mismatch** antara Pemantau vs Rapat AI | `run_desk_quant` pakai `closed_bars` (`iloc[:-1]`), tetapi `Analyzer._run()` memanggil `fetch_mt5_bars(..., pos=0)` yang menyertakan **candle forming** (di-overwrite live bid) untuk M5 **dan** semua HTF (`M15/M30/H1/H4`). Selain itu `closed_bars.attrs["hfm_live"]` masih menyimpan bid/ask/bar_time milik bar forming. |
| **A3** | **TINGGI** | `agents.py` (`run_desk_quant`) | **Asimetri BUY vs SELL warisan D1 long-only + veto dead code** | BUY butuh `>=4/5` & `RSI<72`; SELL cukup `>=3/5` **atau** `RSI>76` (menembak short di puncak uptrend!). Rationale menyebut *"keluar dari posisi long"*, namun dipakai live untuk buka short. Risk veto (`atr_pct > 3.5 or rsi14 > 73`) **hanya memveto BUY**, tidak pernah SELL, dan `atr_pct > 3.5%` adalah dead code di XAUUSD M5 (ATR M5 normal ~0.05–0.25%). |
| **A4** | **TINGGI** | `tactics_rl.py` + `broker.py` + `office_workflow.py` + `feature_engineering.py` | **Bug Zona Waktu & DST sistemik** | (1) `classify_session()` hardcode rollover `21:45–23:09 UTC` — **gagal menangkap rollover 21:00 UTC selama ~8 bulan US EDT!** (2) `server_utc_offset_hours` statis gagal saat broker MT5 pindah EET (+2) ↔ EEST (+3), menggeser validasi stale bar, quote age, expiry pending, & sesi RL ±1 jam. (3) `feature_engineering.py` memperlakukan server time MT5 sebagai UTC (+2/+3 jam meleset). (4) Reset harian campur aduk: Executor = UTC, `daily_stats` = WIB, MT5 = EET/EEST. |
| **A5** | **TINGGI** | `scorecard.py` + `office_workflow.py` | **`MIN_SCORES = 20` sangat underpowered + autokorelasi + bias HOLD** | Deteksi beda `0.1R` (power 80%, $\alpha=0.05$ dua sisi) butuh **1.570 rapat independen** (di RR 2.0, $\sigma_R=1.414$), bukan 20. Pada `n=20`, MDE = `0.89R`, CI95 = `±0.62R`, peluang false-refusal setup 0R = **15.15%** eksak (18.77% di RR 2.8). Ditambah overlap horizon 48 bar (4 jam) vs cooldown 15 mnt (hingga 16 rapat menumpuk pada 1 gerakan!). Agen yg selalu HOLD dapat `r=0.0` → bobot tetap `1.0` selamanya. Pending order dinilai seolah market order di `close[t]`. |
| **A6** | **TINGGI** | `colab_rl_grpo_qwen25_3b.ipynb` + `agents.py` | **Train/serving skew ekstrem pada `hfm-trader:3b` & echo chamber 8 legenda** | Model dilatih pada berita sintetis `DXY/US10Y/VIX` + key `chg_1d_pct`, padahal live **tidak pernah** menyuplai DXY/US10Y/VIX dan me-rename key jadi `chg_1bar_pct`. `_drop_unsupplied_macro` hanya menyensor teks alasan, bukan `action` yg sudah terlanjur diputuskan. Hindsight cherry-picking (`feature_aligned_action` membuang semua sinyal kalah) + penalti HOLD (`-1.25..-1.85`) memaksa over-trading. Di `run_desk` council, 8 legenda memakai bobot model sama, `_legend_angle` membocorkan stance teknikal/MTF ke semua kursi, dan `ptj` dihitung ganda (council + risk veto). |
| **A7** | **TINGGI** | `colab_train_hfm_ai.ipynb` + `local_onnx.py` + `labeling.py` + `consolidator.py` | **OOS test-set leakage, legacy feature skew, bias label SELL** | (1) `colab_train_hfm_ai.ipynb` men-tuning `min_conf` dan memilih pemenang XGB vs PyTorch **langsung di OOS test set**, dan `ENFORCE_GATE = False`. (2) `local_onnx.py:217` menyuapi legacy ONNX dengan `EMA(200)` padahal `train_export_onnx.py`/`FeatureEngine` melatihnya dengan `EMA(50)`. (3) `labeling.py` (TP 2.0, SL 1.5, 0 spread) secara intrinsik bias ke `SELL` (**57.14%** vs 42.86% pada random walk; 52.14% vs 37.85% simulasi 16 bar). (4) `consolidator.py:119` merekomendasikan strategi rugi (`PF >= 0.98`, `n >= 10`) in-sample lintas BTC/XAU & lintas TF. |
| **A8** | **SEDANG** | `tactics_rl.py` + `store.py` | **Contextual Bandit lumpuh secara matematis di cold-start** | Jarak `PRIOR_BIAS` > 0.25 sementara noise eksplorasi cold-start maks `±0.125` → **4 dari 6 taktik di `trend_aligned` dan 5 dari 6 taktik di `trend_overextended` / `bad_timing_chop` memiliki probabilitas eksplorasi 0.00%!** Selain itu pending expired tidak pernah memberi feedback (adverse selection bias), update Beta non-Bernoulli (`d_alpha` hingga 2.5), dan mismatch kunci `ctx` (2-bagian vs 3-bagian di `scorecard`). |

---

## Detail Audit per File

### 1. `hfm_trading_bot/agent_desk/desk/market.py`
1. **Forming candle aktif secara default (`market.py:97, 115-121`):** `copy_rates_from_pos(sym, tf_const, 0, n_bars)` mengambil bar indeks `0` (sedang berjalan) dan menimpa `close/high/low` terakhir dengan `tick.bid`. Ini dipakai langsung oleh `Analyzer._run()` (`analysis.py:124`) dan `build_mtf_context()` (`market.py:330`), sehingga rapat AI dan analisis M15/M30/H1/H4 selalu memakai candle belum tutup (repaints setiap tick!).
2. **`attrs["hfm_live"]` bocor ke `closed_bars` (`market.py:123-133, 244-252`):** Di `office_workflow.py:926`, slicing `closed_bars = bars.iloc[:-1]` di pandas tetap menyalin `bars.attrs["hfm_live"]`. Akibatnya `snapshot(closed_bars)` menghasilkan `close` dari candle `t`, tetapi `bid`, `ask`, `spread_points`, dan `bar_time` dari candle forming `t+1`!
3. **Salah skala/nama fitur warisan D1 (`market.py:255, 263`):** `chg_1d_pct/chg_5d_pct/chg_20d_pct` adalah 1/5/20 bar M5 (5/25/100 menit); `high_252/low_252` di M5 hanya 21 jam, bukan 52-week range (diumpankan ke persona `lipschutz`).
4. **Silent fallback SMA200 (`market.py:310`) & `ddof=1` Bollinger (`market.py:239`):** `summarize_tf_df` diam-diam mengganti `sma200` dengan `sma50` jika `<200` bar; `rolling(20).std()` memakai `ddof=1` (berbeda ~2.6% dari standar MT5 `ddof=0` — Fase 3 wajib tetap memakai fungsi asli `market.snapshot` sesuai BRIEF).
5. **Timezone stripping (`market.py:40`):** `_clean()` memanggil `tz_localize(None)` tanpa konversi UTC.

### 2. `hfm_trading_bot/agent_desk/desk/agents.py`
1. **Asimetri `run_desk_quant` (`agents.py:426-469`) — terverifikasi via `audit_math_checks.py`:**
   - `BUY`: butuh `bull_pts >= 4 and rsi14 < 72`.
   - `SELL`: cukup `bear_pts >= 3 or rsi14 > 76`.
   - Bukti uji langsung pada fungsi asli (`audit_math_checks.py`):
     - Uptrend penuh (`close > SMA20 > SMA50 > SMA200`, `MACD > 0`) dengan `RSI = 76.5` menghasilkan **`action = "SELL"`, `risk_verdict = "approve"`**.
     - `3/5` bull poin → `HOLD`, sedangkan `3/5` bear poin → **`SELL`**.
     - Rationale baris 458 berbunyi *"amankan modal / keluar dari posisi long"*, dan flag baris 469 adalah `"daily_bar_quant_mode"` — bukti kuat fungsi ini dirancang untuk **saham harian long-only**, lalu dipakai mentah untuk membuka posisi **short** di XAUUSD M5.
   - **Veto risiko timpang & dead code (`agents.py:464-465`):** `extreme_vol = atr_pct > 3.5 or rsi14 > 73`, hanya menurunkan `BUY` ke `HOLD`. Pada `atr_pct = 4.0%`, `BUY` di-veto, `SELL` tetap `approve`. Untuk XAUUSD M5, `atr_pct > 3.5%` (~$100–$170 per bar 5 menit) hampir mustahil terjadi.
   - **Key mismatch (`agents.py:287` vs `424`):** `run_desk` mengganti `d_pct`→`bar_pct`, sementara `run_desk_quant` tetap membaca `chg_5d_pct`.
2. **Kelemahan `run_desk` / 8 Legenda (`agents.py:24-95, 121-155, 217-223, 329-396`):**
   - **Halusinasi makro laten:** `_drop_unsupplied_macro()` (`agents.py:217`) dibuat karena `hfm-trader:3b` sering mengutip `DXY/VIX/US10Y` dari data latihnya. Menyensor teks setelah inferensi tidak membersihkan keputusan `action` yang terpengaruh halusinasi tersebut.
   - **Kebocoran konteks antar-legenda:** Meski `own` hanya menyaring `leg["facts"]`, `_legend_angle(pid, snap, reports)` (`agents.py:121`) menyuntikkan `reports["technical"]["stance"]`, `reports["news"]["stance"]`, dan `mtf_context` ke prompt hampir semua legenda — merusak independensi sudut pandang.
   - **Double-counting `ptj` & tanpa kuorum minimum:** `ptj` ikut memberi suara di `FOREX_LEGENDS` council (`agents.py:330`, dihitung oleh `scorecard.tally` di `office_workflow.py:1098`) **dan** kembali bertindak sebagai `risk manager` dengan hak veto (`agents.py:385`). Jika 7 dari 8 legenda gagal JSON (`agents.py:345`), 1 legenda yang tersisa tetap dianggap rapat sah.
   - **Ketidaksinkronan bobot Trader vs Dewan:** `trader` (`agents.py:376`) hanya melihat hitungan suara mentah (unweighted) dan maks 2 ringkasan kubu, tetapi `office_workflow.py:1101` kemudian memblokir keputusan berdasarkan suara berbobot `scorecard.tally`.

### 3. `hfm_trading_bot/agent_desk/desk/tactics_rl.py` (& `broker.py`, `executor.py`, `store.py`)
1. **Bug DST rollover & sesi (`tactics_rl.py:46-57`):**
   - `rollover_dead` dikunci `21.75 <= h <= 23.15` UTC. Saat US EDT (Maret–November, ~8 bulan/tahun), NY 17:00 rollover jatuh pada **21:00 UTC** (`20.75–22.15`), sehingga jendela spread tertinggi 20:55–21:44 UTC tidak diblokir dan dilabeli `asia_session`.
   - Sesi London & NY juga bergeser 1 jam antara GMT/BST dan EST/EDT (termasuk 2–3 minggu selisih tanggal transisi DST AS vs Eropa).
2. **Bug `server_utc_offset_hours` statis (`broker.py:67,79,151`, `tactics_rl.py:160`, `office_workflow.py:293`, `runner.py:276`):**
   - Jika server MT5 HFM berpindah UTC+2 (EET) ↔ UTC+3 (EEST), offset statis menyebabkan pergeseran ±3.600 detik pada pengecekan `MAX_M5_BAR_AGE_S` (20 menit → bisa false-stale total atau blind terhadap data basi hingga 80 menit!), `max_quote_age_s` di `executor.py:265`, timestamp expiry pending order, serta bucket sesi di `sync_closed_deals`.
3. **Deteksi berita fail-open (`tactics_rl.py:72-74`):**
   - Mencari substring literal `f"CALENDAR {m:+d}m"` di dalam `reports["news"]["key_points"]` (parafrase bebas LLM, bukan raw calendar!). Saat dipanggil di `office_workflow.py:1051`, `reports=None` sehingga `imminent_news` selalu `False`.
4. **Contextual Bandit tidak mengeksplorasi (`tactics_rl.py:21-43, 118-146`) — terverifikasi via `audit_math_checks.py`:**
   - Pada cold-start (`trades == 0`), ayunan Thompson Sampling dibatasi `(Beta(2,2) - 0.5) * 0.25` ∈ `[-0.125, +0.125]`. Selisih prior > 0.25 mustahil ditembus.
   - Simulasi 50.000 draw (`audit_math_checks.py`):
     - `trend_overextended`: `LIMIT_PULLBACK` 100.00% (5 taktik lain 0%).
     - `bad_timing_chop`: `WAIT_BAD_TIMING` 100.00% (5 taktik lain 0%).
     - `trend_aligned`: `MARKET_SWING_RUNNER` 97.31%, `LIMIT_PULLBACK` 2.69%, **4 taktik lain 0.00%**.
     - `squeeze_two_way`: `OCO_BRACKET_2WAY` 99.80%, `STOP_BREAKOUT` 0.20%, **4 taktik lain 0.00%**.
   - `analysis.py:151` menginisialisasi RNG deterministik `random.Random(key)`, lalu `executor.py:124` memanggil ulang dengan `override_tactic` dan `explore=False`.
   - **Adverse selection bias:** `sync_closed_deals` (`tactics_rl.py:150-204`) tidak mencatat pending order yang expired; jika `oco_rec` gagal dicocokkan, deal langsung dicatat paksa ke `trend_aligned | MARKET_SWING_RUNNER` (`tactics_rl.py:197-198`).
   - **Update Beta tidak standar (`store.py:251-252`):** Menambahkan `d_alpha/d_beta` hingga `2.5` per satu trade mengecilkan varians posterior terlalu cepat.
   - **SL `STOP_BREAKOUT` & `OCO_BRACKET_2WAY` statis (`tactics_rl.py:282-292`):** `use_swing=False` membuat SL selalu pas `1.00×ATR`.

### 4. `hfm_trading_bot/agent_desk/desk/scorecard.py` & `office_workflow.py`
1. **Daya uji statistik `MIN_SCORES = 20` tidak memadai (`scorecard.py:9, 77, 99`) — terverifikasi via `audit_math_checks.py`:**
   - Untuk proses biner `{-1R, +RR}` dengan ekspektasi `0R` ($\text{Var}(R) = \text{RR}$):
     | Skenario RR | $\sigma_R$ | $N$ butuh untuk deteksi $0.1\text{R}$ (80% power, $\alpha=0.05$ 2-sisi) | $N$ 1-sisi | SE di $n=20$ | CI 95% di $n=20$ | MDE di $n=20$ (2-sisi) | Peluang False-Refusal 0R di $n=20$ (Binomial Eksak) |
     |---|---|---|---|---|---|---|---|
     | 1.45 (`RANGE_SCALP`) | 1.204R | **1.139** | 897 | 0.269R | ±0.528R | 0.754R | **11.10%** ($k \le 5$) |
     | 2.00 (Default) | 1.414R | **1.570** | 1.237 | 0.316R | ±0.620R | 0.886R | **15.15%** ($k \le 4$) |
     | 2.80 (`SWING_RUNNER`) | 1.673R | **2.198** | 1.732 | 0.374R | ±0.733R | 1.048R | **18.77%** ($k \le 3$) |
   - **Autokorelasi parah:** `HORIZON_BARS = 48` (4 jam) sementara `MEETING_COOLDOWN_S = 15 menit` (`office_workflow.py:27`) → hingga 16 rapat berurutan mengukur 1 pergerakan harga yang sama, sehingga $N_{\text{efektif}} \ll 20$.
2. **Bias struktural pro-HOLD (`scorecard.py:51-58, 77` + `office_workflow.py:1101`):**
   - Agen yang selalu `HOLD` selalu mendapat `r = 0.0` → `weight` terkunci di `1.00` (tidak pernah < 1.0 meski melewatkan semua pemenang). Agen yang aktif di pasar berbiaya sedikit negatif turun bobotnya `< 1.0`, membuat kubu `HOLD` makin mudah memblokir keputusan via `votes[raw_action] < max(votes.values())`.
3. **Evaluasi `side_results` tidak realistis (`scorecard.py:29-48` + `office_workflow.py:1136-1142`):**
   - Memakai `entry = snap["close"]` candle `t` (mengabaikan gap ke open `t+1` dan **latensi rapat LLM ~60 detik**!).
   - Memakai `spread` sesaat sebagai spread konstan di entry dan exit (tanpa slippage, tanpa swap rollover, tanpa pelebaran spread saat keluar).
   - Menilai pending order (`LIMIT_PULLBACK`, `STOP_BREAKOUT`, `OCO_BRACKET_2WAY`) seolah-olah dieksekusi instan sebagai market order di `close[t]`.
4. **Fragmentasi bucket vs batas 500 rapat (`office_workflow.py:1052` + `store.py:381`):**
   - `ctx` di `office_workflow` adalah 3-bagian (`5 sesi × 5 regime × 2 arah = 50 bucket`), sementara `store.meeting_scores(limit=500)` hanya menyimpan 500 skor terakhir — bucket yang jarang terjadi bisa tidak pernah mencapai `MIN_SCORES = 20`.
5. **Risiko salah atribusi evaluasi rugi (`office_workflow.py:710`):**
   - `meeting_for_ticket(position_id) or _latest_meeting_detail()` bisa menempelkan detail rapat terbaru yang tidak berhubungan bila `position_id` tidak cocok dengan `tickets` di `office_meetings`.
6. **Inkonsistensi batas hari (`executor.py:86,242` vs `office_workflow.py:349`):**
   - Guard harian (`max_daily_loss_pct`, `max_entries_per_day`) reset pukul 00:00 UTC, sedangkan `daily_stats` reset pukul 00:00 WIB (UTC+7).

### 5. Audit Notebook & Pipeline `hfm_trading_bot/ml_pipeline/`
1. **`colab_rl_grpo_qwen25_3b.ipynb` (Model `hfm-trader:3b` saat ini):**
   - **Kontaminasi data latih & lintas timeframe (`Cell 2 & 3`):** Memuat `XAUUSD_10Y_RL.csv.gz` (dibuat 8 Des 2026) yang menggabungkan `D1/H1/M15/M5`. Split `split_i = int(len(d) * 0.85)` dilakukan **terpisah per timeframe** tanpa purge/embargo (`i + 24` bar melanggar batas split). Train M5/M15 (hingga ~Sep 2026) **menutupi seluruh periode "OOS" D1 dan H1 (2024–2026)** → skor OOS Cell 6 tidak valid. **PERINGATAN HOLDOUT FASE 6 & 7:** Bila M5 dalam `XAUUSD_10Y_RL.csv.gz` berakhir Des 2026 (panjang ~17 bulan), maka 85% cutoff M5 berada di sekitar **Sep 2026**, artinya **~3 bulan pertama dari holdout 6 bulan (Jul–Sep 2026) berpotensi sudah tercemar oleh training `hfm-trader:3b`**! Wajib diperiksa tanggal pasti di Fase 1 & ditandai keras di Fase 6/7.
   - **Kebocoran makro `.bfill()` (`Cell 2:117`):** Mengisi nilai kosong awal dengan data masa depan. Status kausalitas kolom `dxy/us10y/vix` di dalam `XAUUSD_10Y_RL.csv.gz` (apakah sudah `shift(1)` atau bocor same-day close) wajib dibuktikan di Fase 1.
   - **Berita palsu & train/serving skew (`Cell 3:145-177, 256-258`):** Tidak ada berita nyata; "berita" disintesis dari `if/else` DXY/US10Y/VIX dan tebakan tanggal kasar (mis. FOMC/CPI tiap tanggal 10–16). Fitur `chg_1d_pct/5d/20d` & makro DXY/US10Y/VIX tidak cocok dengan payload live `agents.py`.
   - **Hindsight selection bias & reward memaksa over-trading (`Cell 4 & 5`):** SFT memaksa distribusi 33/33/33; Cabang A (`feature_aligned_action`) **membuang seluruh contoh kalah** yang indikatornya sejajar; Cabang B (`rew_decisive_grpo`) memakai 85% prompt pemenang hindsight dan **menghukum `HOLD` (`-1.25` s/d `-1.85` + penalti bila HOLD > 22%) lebih berat daripada kerugian BUY/SELL (`-0.95`)**; Risk Manager SFT (`Cell 4:324`) hanya melatih veto untuk `BUY`, tidak pernah `SELL`.
   - **Simulasi biaya & OOS cacat (`Cell 3:179-211, Cell 6`):** Entry di `close[i]` (bukan `open[i+1]`), memperlakukan OHLC BID MT5 seolah mid-price (`±cost*0.5` tanpa spread exit SELL), `SPREAD_PCT = 0.010%` statis, dan OOS hanya 60 sampel acak campuran TF. Nama `soup_feat55_dec45` ("Juara Turnamen") mengindikasikan optimasi model soup pada benchmark yang sama.
2. **`colab_finetune_ollama_qwen.ipynb` (V1 SFT):**
   - Split 85/15 tanpa purge; schema JSON berbeda dari `agents.py`; `SPREAD_PCT = 0.008%` tanpa spread di SL; evaluasi OOS hanya 40 bar tanpa simulasi PnL.
3. **`colab_train_hfm_ai.ipynb` + `local_onnx.py`:**
   - **Test-set leakage (`Cell 6:428-446`):** `eval_oos_asym` mencari `min_conf` optimal dan memilih pemenang (XGB vs PyTorch) langsung pada `X_te` (OOS test set!).
   - `ENFORCE_GATE = False` default; 120 Optuna trials × 4 threshold = 480 evaluasi pada 10% validation set tunggal; `sim_asymmetric_profit` melompat tetap `MAX_HOLD_BARS` walau SL kena lebih cepat.
   - **Train/serving skew di `local_onnx.py:217`:** Fallback legacy `xauusd_m15.onnx` menyuplai `EMA(200)`, padahal `core/feature_engine.py:60` & `train_export_onnx.py` melatihnya dengan `EMA(50)`.
4. **`labeling.py`, `feature_engineering.py`, `data_acquisition.py`, `consolidator.py`, `backtest.py`:**
   - `labeling.py:92-122`: Zero spread, entry di `close[i]`, tie-breaker same-bar berdasarkan jarak ke `open_j` (bukan SL-first), dan barrier asimetris `TP=2.0 / SL=1.5` menyebabkan bias struktural **57.14% SELL vs 42.86% BUY** pada random walk tanpa drift (`audit_math_checks.py`).
   - `feature_engineering.py:55-76` + `core/feature_engine.py:105`: Memperlakukan timestamp server MT5 (`UTC+2/+3`) sebagai UTC saat membuat fitur `extra_session_tokyo/london/ny` (meleset 2–3 jam).
   - `data_acquisition.py:62`: Dapat menyimpan bar terakhir yang masih forming; timestamp tersimpan sebagai pseudo-epoch server time.
   - `consolidator.py:119`: Merekomendasikan strategi rugi (`PF >= 0.98`, `n >= 10`) in-sample dengan mencampur XAUUSD + BTCUSD lintas M5/M15/H1.
   - `backtest.py:92`: Di `macd_trend`, variabel bernama `s200` sebenarnya dihitung `market.sma(bars["close"], 50)`.

---

## Checklist Verifikasi Ketat untuk Fase 1–7 (Penjagaan Penyanggah)

1. **Fase 1 (`@data`):** Harus membuktikan offset UTC/DST aktual tiap file lokal & sumber eksternal; membuktikan apakah `dxy/us10y/vix` di `XAUUSD_10Y_RL.csv.gz` bocor same-day close; mencatat tanggal cutoff 85% tiap TF di `XAUUSD_10Y_RL.csv.gz` untuk memetakan **zona kontaminasi `hfm-trader:3b`** terhadap periode uji & holdout 6 bulan.
2. **Fase 2 (`@eksekusi`):** Harus mengukur spread pada **DST-aware NY 17:00 rollover** (21:00 UTC di EDT DAN 22:00 UTC di EST!), bukan hanya 22:00 UTC seperti bug `tactics_rl.py`; memasukkan fill rate & adverse selection pada simulasi LIMIT/STOP/OCO.
3. **Fase 3 (`@kuant`):** Wajib memakai `market.snapshot` dan `agents.run_desk_quant` asli pada **closed bars only**, entry di `open[t+1]`, SL-first same-bar, serta memisahkan evaluasi BUY vs SELL (mengingat asimetri 4/5 vs 3/5 + `RSI > 76` short!).
4. **Fase 4 (`@literatur`):** Setiap sumber wajib bisa dibuka/diverifikasi; wajib menyertakan literatur pembantah untuk intraday gold momentum/breakout, LLM trading bias/contamination, dan backtest overfitting.
5. **Fase 6 (`@ai`):** Wajib menandai secara eksplisit seluruh bar dalam rentang training `hfm-trader:3b` sebagai **TERCEMAR**; menguji determinisme (ulang prompt sama) & independensi antar-8 legenda (seberapa sering mereka seragam vs berbeda); memasukkan latensi ~60 detik rapat ke simulasi eksekusi!
6. **Fase 7 (Holdout):** Bila `hfm-trader:3b` terbukti terlatih pada sebagian 6 bulan terkunci, hasil AI pada sub-periode tercemar **WAJIB** didiskualifikasi / dipisahkan dari evaluasi bersih!
