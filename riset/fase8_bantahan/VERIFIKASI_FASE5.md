# VERIFIKASI INDEPENDEN FASE 5 (`@kuant` — UJI STRATEGI 30 -> 12 & WALK-FORWARD) — PENYANGGAH

Tanggal: 2026-12-29 UTC | Mode: READ-ONLY terhadap repo (`git status` = `?? riset/` saja) | Zero sentuhan pada blok holdout 6 bulan (`true_utc >= 2026-06-07T00:00:00+00:00`).

Script verifikasi independen:
- `riset/fase8_bantahan/verify_fase5_strategi.py` -> output JSON `riset/fase8_bantahan/verify_fase5_strategi.json`
- Re-eksekusi mandiri `riset/fase5_strategi/engine_f5.py` (`self_test`)

---

## Ringkasan Keputusan Audit Fase 5

**Status Akhir:** **LOLOS VERIFIKASI (`PASS`) — `0 / 12` STRATEGI LOLOS GERBANG FASE 5 (`TIDAK ADA KEUNGGULAN TERBUKTI`)**

Seluruh metodologi pra-registrasi (`30 -> 12`, `<= 3` parameter, `M = 96`), kausalitas (`0` look-ahead), purged walk-forward (embargo 3–7 hari), DSR (`M = 96`), CSCV PBO (`C(16,8) = 12.870`), ablasi 48 kombinasi exit, uji ketahanan 4 stres, serta pembekuan `KANDIDAT_BEKU_FASE7.json` (`holdout_touched = false`) **lolos verifikasi independen tanpa cacat pemblokir**. Dua uji *Devil's Advocate* khusus (apakah bug DST `STRAT_01` atau tutup intraday `16:40 NY` secara keliru membunuh strategi profitabel) keduanya membuktikan bahwa tidak ada keunggulan tersembunyi yang terlewat.

---

## 1. Hasil Verifikasi Independen (`PASS`)

1. **Isolasi Holdout & Aturan Keras (`PASS`):** `git status -s` = `?? riset/` saja; `KANDIDAT_BEKU_FASE7.json` menegaskan `holdout_touched = false` & `cutoff = 2026-06-07T00:00:00Z`; nol fitur makro harian (`dxy/us10y/vix`); nol penggunaan `trade_outcomes.csv`; `0` swap overnight; `0` fake-win SL.
2. **Bukti Kausalitas 0 Look-Ahead (`PASS`):** Re-eksekusi `engine_f5.py` mengonfirmasi `Causality prefix-truncation test PASSED 100% across all 12 strategies!`, uji mode exit (`fixed_sltp`, `trailing_stop`, `time_stop`), serta validasi CSCV PBO (matriks zero-mean `PBO = 1,0`; 15-draw white-noise mean `PBO = 0,5008`).
3. **Reproduksi Independen Grid, Transfer OOS, DSR, & CSCV PBO (`PASS`):**
   - Sensus `all_96_grid_results.csv` (`M = 96`): terkonfirmasi `0/96` positif di HistData absolut `buruk`, `3/96` di prop-ATR `buruk`, `1/96` di keduanya (`STRAT_04`, gagal OOS & semua 4 stres).
   - Reproduksi independen HFM transfer OOS `buruk` cocok tepat 4 desimal (`STRAT_07 = -0,0319 R`, `STRAT_08 = +0,0589 R`, `STRAT_09 = -0,0105 R`).
   - Implementasi independen **Deflated Sharpe Ratio** (Bailey & López de Prado 2014 Eq. 2 & 8, kurtosis non-excess) cocok tepat hingga 4 desimal: `STRAT_07 = 0,0005`, `STRAT_08 = 0,0083`, `STRAT_04 = 0,0028` pada `M = 96`. Uji sensitivitas longgar membuktikan bahwa **bahkan pada `M = 12`** DSR tertinggi hanya `0,0840`, dan **bahkan pada `M = 2`** DSR tertinggi hanya `0,4956` (`<< 0,95`)!
   - Spot-check independen brute-force `500` split acak dari `C(16,8) = 12.870` pada matriks HFM `M = 96` cocok erat dengan nilai eksak (`PBO = 0,280` vs eksak `0,2768`; `prob_oos_loss = 0,450` vs eksak `0,4301`).

---

## 2. Dua Uji *Devil's Advocate* (Apakah Ada Bug yang Membunuh Strategi Profitabel?)

1. **Uji `STRAT_01_AsiaSweepFade` Quirk DST Musim Panas Inggris (BST):**
   - *Temuan audit kode:* `PREREGISTRASI_30_TO_12.md` & `engine_f5.py` mendefinisikan rentang Asia pada `00:00–06:55 UTC`, sedangkan jendela London dimulai `07:00 Europe/London` (`= 06:00 UTC` selama 7 bulan BST). Akibatnya `100,0%` bar jam pertama pembukaan London selama BST (`07:00–07:55 London`) memiliki `asia_hi == NaN`.
   - *Uji tandingan independen (`verify_fase5_strategi.py`):* Setelah rentang Asia diselaraskan persis ke `00:00–06:55 Europe/London` (sadar BST/GMT) pada seluruh 8 grid `STRAT_01` di HistData 6,41 th prop-ATR `buruk`, **8/8 grid tetap NEGATIF** (`-0,0272 R` s.d. `-0,1264 R`, `n = 1.154–1.269`). Jadi quirk DST ini **tidak** menyembunyikan edge positif; `STRAT_01` tetap `TERBANTAH`.
2. **Uji Anomali `Always BUY` Intraday Flat (`gross = -0,1051 R`) & Dampak Lepas Batas `16:40 NY`:**
   - *Temuan audit:* Pada HFM, `Always BUY` (`07:00–16:30 UTC`, `SL=2x ATR, TP=2R`, flat `16:40 NY`) hanya menutup `25/721` (`3,5%`) trade lewat `FLAT_EOD` (rata-rata `+0,4502 R`); melepas batas `16:40 NY` (288-bar cap) tetap menghasilkan `gross = -0,0905 R` — artinya kerugian berasal dari *whipsaw* intraday London/NY, bukan artefak bug `FLAT_EOD` (koreksi minor atas kalimat penjelasan §2 `LAPORAN_FASE5.md`).
   - Melepas `16:40 NY` (mengizinkan hold overnight + swap riil HFM `-65,66/-196,98 pts`) pada HFM `buruk` justru memperburuk `STRAT_07` (`-0,0319 -> -0,0500 R`) dan `STRAT_09` (`-0,0105 -> -0,0443 R`), dan hanya menggeser tipis `STRAT_08` (`+0,0589 -> +0,0743 R`, masih tidak signifikan & negatif di HistData 5,4 th).

---

## 3. Catatan Minor Non-Blocking (Untuk Transparansi Gabungan `percobaan.csv`)
- Pada `riset/fase5_strategi/percobaan_fase5.csv`: baris `F5-13` mengisi `ci95_bawah/atas` dengan dua nilai median Sharpe OOS (`ExtProp` & `HFM`), bukan batas CI 95%; baris `F5-15..F5-19` memasangkan `ci95_bawah` dari `cost_2x_buruk` dengan `ci95_atas` dari `baseline`. Angka rinci pada `LAPORAN_FASE5.md` dan JSON sudah transparan; tidak menghambat keputusan Fase 5.

## 4. Keputusan Gerbang Fase 5
- **Keputusan:** **FASE 5 LOLOS VERIFIKASI (`PASS`).** `0/12` strategi lolos syarat Fase 5 (`TIDAK ADA KEUNGGULAN TERBUKTI` pada XAUUSD M5 pasca-biaya HFM Premium `buruk`). `KANDIDAT_BEKU_FASE7.json` sah & siap menunggu selesainya Fase 6 (`ai`) serta arahan `@coordinator` untuk menentukan apakah Fase 7 dijalankan sebagai uji konfirmasi nol sekali jalan atas `run_desk_quant` + Top-3 referensi beku (+ AI bersih pasca `2026-09-22T18:20:00Z`).
