# VERIFIKASI INDEPENDEN FASE 6 (`@ai` — APAKAH AI-NYA BERGUNA?) — PENYANGGAH

Tanggal: 2026-12-29 UTC | Mode: READ-ONLY terhadap repo (`git status` = `?? riset/` saja) | Zero sentuhan pada OHLC/return blok holdout 6 bulan (`true_utc >= 2026-06-07T00:00:00+00:00`).

Script verifikasi independen:
- `riset/fase8_bantahan/verify_fase6_ai.py` -> output JSON `riset/fase8_bantahan/verify_fase6_ai.json`
- Verifikasi lock beku Fase 7B: `riset/fase6_ai/05_phase7_frozen_ai_eval.py --dry-run-verify-lock` (`EXIT=0`)

---

## Ringkasan Keputusan Audit Fase 6

**Status Akhir:** **LOLOS VERIFIKASI (`PASS`) — SELURUH KLAIM KEGUNAAN AI (`hfm-trader:3b`, 8 LEGENDA, `scorecard.py`) RESMI `TERBANTAH`**

Seluruh isolasi holdout, audit kontaminasi `XAUUSD_10Y_RL.csv.gz`, analisis daya uji `scorecard.py`, dan reproduksi mentah dari seluruh file JSONL checkpoint (`latency`, `exp_a`, `exp_b`, `exp_b2`, `exp_c`) lolos verifikasi independen tanpa cacat pemblokir. Audit simulator komparatif (`eval_utils.py` vs `sim_core.py` Fase 2/3) membuktikan bahwa `eval_utils.py` justru sedikit lebih **optimistis (`+0,015..+0,017 R`)** sehingga hasil di bawah simulator Fase 2/3 eksak menjadi **lebih buruk lagi bagi AI (`-0,3192 R`)**.

---

## 1. Hasil Verifikasi Independen (`PASS`)

1. **Kepatuhan Holdout Lock & Aturan Keras (`PASS`):** `git status -s` = `?? riset/` saja; seluruh baris pada 5 berkas checkpoint (`latency_bench.jsonl`, `exp_a_repeatability.jsonl`, `exp_bc_ablation.jsonl`, `exp_b2_sycophancy.jsonl`, `selected_moments_n60_seed202606.json`) ketat `< 2026-06-07T00:00:00Z` dengan jarak non-overlapping `>= 48` bar di Uji C; `01_audit_contamination.py` hanya membaca kolom `time`/`timeframe` tanpa menyentuh OHLC/return holdout; `05_phase7_frozen_ai_eval.py --dry-run-verify-lock` lolos `EXIT=0`.
2. **Audit Kontaminasi Latih `hfm-trader:3b` (`PASS`):** Replikasi independen langsung pada kolom `time`/`timeframe` `XAUUSD_10Y_RL.csv.gz` mengonfirmasi eksak state latih M5 terakhir `idx = 84.990` + lookahead 24 bar = **`idx = 85.014` (`2026-09-22T18:20:00+00:00`)** — memotong `59,06%` holdout sebagai tercemar dan menyisakan tepat `14.624` bar (`40,94%`, `75,26` hari) bersih sejati untuk Fase 7B.
3. **Power Analysis `scorecard.py` (`PASS`):** Rekomputasi analitik independen cocok eksak (`RR = 2,0`, $\hat{\sigma}_R = 1,3678$, `VIF(NW16) = 3,4538`): `N_iid_2s = 1.469`, `N_iid_1s = 1.157`, **`N_overlap_2s = 5.074`** (`N_eff(20) = 5,83`, MDE `1,61R`, false setup refusal `37,5%`).
4. **Reproduksi Langsung dari Raw JSONL Checkpoints (`PASS` — 100% Cocok):**
   - Latensi GPU RTX 3050 4 GB (`n = 65` run): `council = 56,98s`, `single_ai = 11,15s`.
   - Uji A Repeatability: `single_ai TARa@5 = 81,25%`; total veto Risk Manager PTJ lintas **220 run** = **`1 / 220` (`0,45%`)** dan **`0 / 80` (`0,00%`)** di council!
   - Uji B 8 Legenda (`n = 60`, `480` suara): **`371` BUY (`77,29%`) / `92` SELL (`19,17%`) / `17` HOLD (`3,54%`)**, `28/60` (`46,67%`) suara bulat `8-0`, halusinasi makro **`57/60` (`95,0%`)** di council vs `0/60` di single AI.
   - Uji B2 *Sycophancy* (`n = 10`, `80` pasangan): **`13/80` (`16,25%`)** flip, **`soros = 9/10`**.
   - Uji C Ablasi (`n = 60`): `9/9` trade yang diblokir gerbang suara council adalah sinyal `SELL` yang bernilai rata-rata **`+0,5191 R` (`+4,67 R` total)**!

---

## 2. Audit Simulator Komparatif (`eval_utils.py` vs `sim_core.py` Fase 2/3)

Pemeriksaan kode `eval_utils.py` menemukan 2 penyederhanaan kecil:
1. `eval_utils.py:279` memanggil `tactics_rl.classify_session` (yang memiliki bug DST rollover -> `3/60` momen berbeda label sesi dari `session_dst` Fase 2, `0` key tak terpetakan).
2. `eval_utils.py:295` memasang `tp_px = fill + rr * sl_dist` (sehingga trade TP tidak membayar slippage entry `slip_e`), berbeda dari `sim_core.py` Fase 2/3 (`ep_ref = open + spread`).

Pengujian langsung atas seluruh 60 momen di `buruk` (`verify_fase6_ai.py`) membuktikan bahwa `eval_utils.py` justru **sedikit lebih optimistis (`+0,015..+0,017 R`)** daripada `sim_core.py` eksak, dan **seluruh peringkat serta kesimpulan identik**:

| Kondisi (`buruk`, `n=60` `[TERCEMAR]`) | `n` Trade | `eval_utils.py` (Fase 6) | `sim_core.py` Eksak (Fase 2/3) | Selisih (`sim_core - eval_utils`) |
|---|---:|---:|---:|---:|
| `(a)` Quant Saja | 60 | `-0,2763 R` | **`-0,2935 R`** | `-0,0172 R` |
| `(c)` Satu AI (Trader+Risk) | 58 | `-0,2881 R` | **`-0,3040 R`** | `-0,0160 R` |
| `(d)` 8 Legenda Suara Setara | 51 | `-0,3039 R` | **`-0,3192 R`** | `-0,0153 R` |

Karena penyederhanaan ini tidak pernah merugikan AI secara tidak adil dan tidak mengubah satu pun putusan, **Fase 6 lulus tanpa perlu mengulang inferensi GPU 115 menit.**

---

## 3. Pagar Wajib untuk Fase 7B (`05_phase7_frozen_ai_eval.py`) & Catatan Minor
1. **Direktori output Fase 7B:** Default `--out-dir` di `05_phase7_frozen_ai_eval.py:200` mengarah ke `riset/fase7_ujian/ai_clean`; saat Fase 7B dibuka, wajib diarahkan ke **`riset/fase7_ujian_akhir/ai_clean`** agar terpadu dengan Fase 7A.
2. **Keselarasan akuntansi biaya Fase 7B:** Pada analisis pasca-eksekusi checkpoint Fase 7B (nol biaya GPU tambahan), laporkan hasil menggunakan **akuntansi biaya DST-aware `sim_core.py` (`ep_ref`)** agar 100% setara dengan Fase 7A (di samping angka bawaan `eval_utils.py`).
3. **Catatan minor non-blocking `percobaan_fase6.csv` (`27` baris):** Baris `F6-03` (latensi) mengisi `ci95_bawah/atas` dengan `[min_s, p95_s]` (`51.44, 61.15`) alih-alih CI mean; baris `F6-11/16/21/26` melabeli distribusi null acak sebagai `TERBUKTI`. Jelas dari kolom catatan, tidak menghambat kelulusan.
