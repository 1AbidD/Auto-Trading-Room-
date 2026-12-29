# VERIFIKASI INDEPENDEN FASE 7A (`@kuant` — UJIAN AKHIR KUANTITATIF *ONE-SHOT* HOLDOUT 6 BULAN) — PENYANGGAH

Tanggal: 2026-12-29 UTC | Mode: READ-ONLY terhadap repo (`git status` = `?? riset/` saja) | Eksekusi Fase 7A resmi dibuka di board `#28`; nol penyetelan ulang parameter.

Script verifikasi independen:
- `riset/fase8_bantahan/verify_fase7a_holdout.py` -> output JSON `riset/fase8_bantahan/verify_fase7a_holdout.json`

---

## Ringkasan Keputusan Audit Fase 7A

**Status Akhir Fase 7A (`0 / 6` LULUS):** **LOLOS VERIFIKASI PENUH (`PASS` pasca-koreksi teks `#31`)**  
*(Seluruh komputasi, SHA256, integritas one-shot, dan 10.000 jalur MC lolos 100%; ketiga perbaikan teks editorial `#30` pada `LAPORAN_FASE7_KUANT.md` telah diterapkan tanpa menyentuh maupun menjalankan ulang script/JSON/CSV one-shot — timestamp asli `21:25` tetap utuh.)*

---

## 1. Verifikasi Independen Komputasi & Integritas *One-Shot* (`PASS`)

1. **Verifikasi Kriptografi & Batas Holdout (`PASS`):** SHA256 `XAUUSD_M5.csv` (`9810a0f4...ef6e`) dan `holdout_block_csv_sha256` (`2a35f8cf...d713`, tepat `35.722` bar tertutup `2026-06-07T22:00:00Z .. 2026-12-07T00:40:00Z`) cocok 100% dengan `holdout_lock.json`. Zero trade masuk sebelum `ho_start = 54.277`.
2. **Kecocokan Parameter Beku (`PASS`):** Seluruh parameter `STRAT_07`, `STRAT_08`, `STRAT_04` cocok 100% dengan `riset/fase5_strategi/KANDIDAT_BEKU_FASE7.json`.
3. **Reproduksi Independen 6/6 Sistem (`PASS`):** Seluruh `n` & `mean_R` (`buruk`) cocok hingga 9 desimal:
   - `STRAT_07`: `244` / `-0,0428 R` (`TERBANTAH`)
   - `STRAT_08`: `55` / `-0,5263 R` (`BELUM TERBUKTI` / `BELUM DIKETAHUI`, `n < 200`, secara arah kolaps berat)
   - `STRAT_04`: `50` / `-0,0574 R` (`BELUM TERBUKTI` / `BELUM DIKETAHUI`, `n < 200`)
   - `BASELINE_run_desk_quant_Fixed`: `517` / `+0,0633 R` (`TERBANTAH`, gagal CI95>0 & gagal Bonferroni)
   - `BASELINE_run_desk_quant_TacticsRouter_IVT`: `470` / `-0,1237 R` (`TERBANTAH`, signifikan negatif!)
   - `BASELINE_run_desk_quant_TacticsRouter_ConsSL`: `452` / `-0,1843 R` (`TERBANTAH`, signifikan negatif!)
4. **Verifikasi Independen Simulasi 10.000 Urutan Trade (`PASS`):** Re-run independen 10.000 permutasi pada `TacticsRouter_IVT` menghasilkan `p50 / p95 / p99 MaxDD R = 70,97 / 87,75 / 96,42` (vs laporan `70,61 / 87,67 / 95,86`) dan `comp% = 68,66 / 75,31 / 78,21` (vs laporan `68,49 / 75,32 / 78,11`) — cocok penuh dalam toleransi Monte Carlo.
5. **Audit Anomali Swap Overnight (`PASS` — Nol Bug Simulator):**
   - `BASELINE_run_desk_quant_Fixed` benar-benar mencatat `0` trade melintasi `00:00 Europe/Athens` (`0` BUY, `0` SELL) karena sistem aktif mulai `00:00 UTC` dan mencapai batas 5 entry/hari atau halt `-2,0R` sebelum rollover malam.
   - `1` catatan `swap_units = 1` pada `STRAT_07` terjadi pada **`2026-09-07` (US Labor Day — tutup dini CME 14:30 NY / 18:30 UTC lalu buka kembali 22:00 UTC = 01:00+03:00 Athens)** pada posisi **`SHORT` (`side = -1`)**, sehingga **swap aktual yang dibebankan tetap `$0,00`** (`swap_short = 0`).

---

## 2. Bukti Bantahan Tambahan Independen atas `BASELINE_run_desk_quant_Fixed` (`+0,0633 R`)

Untuk mematahkan sepenuhnya kemungkinan salah tafsir terhadap `+0,0633 R` (`n = 517`) pada varian live `desk_quant_Fixed`, `verify_fase7a_holdout.py` menguji **seluruh `25.476` sinyal `run_desk_quant` pada blok holdout 6 bulan yang sama persis (`SL = 1,5x ATR, TP = 2,0R`)**:
- **Seluruh `25.476` sinyal holdout (`gross`):** `+0,0294 R`
- **Seluruh `25.476` sinyal holdout (`buruk`):** **`-0,0692 R`**!
  - Sisi `BUY` (`buruk`): **`-0,1421 R`**
  - Sisi `SELL` (`buruk`): **`-0,0191 R`**

**Kesimpulan:** Di level seluruh sinyal pada blok holdout yang sama persis, **kedua sisi `BUY` (`-0,142 R`) DAN `SELL` (`-0,019 R`) tetap NEGATIF setelah biaya `buruk` (`-0,0692 R` total)!** Angka `+0,0633 R` pada jalur live `n = 517` (yang juga gagal CI 95% `[-0,0635, +0,1878]`, gagal Bonferroni, berubah negatif di `sangat_buruk`, dan kolaps `-58,1R..-83,3R` saat melewati router produksi `tactics_rl`) terbukti 100% merupakan **keberuntungan *path-dependency* sampel tunggal (`+2 SD`)**, bukan *edge* nyata.

---

## 3. Koreksi Faktual Teks pada `LAPORAN_FASE7_KUANT.md` — `TERVERIFIKASI SELESAI (#31)`
1. **§2.2 → `PASS`:** Diperbaiki menjadi median ATR(14) holdout `$4,4851` = `-9,2%` lebih rendah dari HFM pra-holdout (`$4,9370` pada `54.277` bar CSV; `$4,63` di Fase 2), hanya lebih tinggi dibanding HistData 2020–2023 (`~$1,01–$1,42`).
2. **§8 → `PASS`:** Diperbaiki menjadi batas kontaminasi data latih GRPO `hfm-trader:3b` (`85%` split `XAUUSD_10Y_RL.csv.gz` + horizon 24 bar tanpa purge s.d. `2026-09-22T18:20:00Z`).
3. **§3.1 & §4 → `PASS`:** Ditambahkan catatan swap riil `$0,00` untuk posisi `SHORT` US Labor Day `2026-09-07` pada `STRAT_07`, serta selaras dengan bukti independen seluruh `25.476` sinyal `run_desk_quant` holdout = `-0,0692 R`.
