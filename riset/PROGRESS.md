# PROGRESS RISET KUANTITATIF — HFM DESK XAUUSD M5

Terakhir diperbarui: 2026-12-29 22:17 WIB

## Status per Fase
- [x] **Fase 1 — Data & Holdout Lock** (`data`, diverifikasi `penyanggah`) — **PASS (`VERIFIED`)**
- [x] **Fase 2 — Biaya & Eksekusi HFM** (`eksekusi`, diverifikasi `penyanggah`) — **PASS (`VERIFIED`)**
- [x] **Fase 3 — Bongkar Sinyal Sekarang** (`kuant`, diverifikasi `penyanggah`) — **PASS (`VERIFIED`)** — `run_desk_quant` M5 = **`TERBANTAH`**
- [x] **Fase 4 — Literatur** (`literatur`, diverifikasi `penyanggah`) — **PASS (`VERIFIED`)** — `79` sumber (`70` paper)
- [x] **Fase 5 — Uji Strategi (30 -> 12 -> 0 lolos)** (`kuant`, diverifikasi `penyanggah`) — **PASS (`VERIFIED`)**
- [x] **Fase 6 — Evaluasi AI & 8 Legenda (`hfm-trader:3b` + `scorecard.py`)** (`ai`, diverifikasi `penyanggah` `#34`) — **PASS (`VERIFIED`)**
  - Seluruh klaim kegunaan AI & `scorecard.py` resmi **`TERBANTAH`**: bahkan di data `TERCEMAR` in-training, Single AI (`-0,288R`), Council Setara (`-0,304R`), dan Council Rapor (`-0,304R`, 0/60 keputusan berubah) semuanya kalah dari Quant (`-0,276R`) & Acak (`-0,278R`); 4 legenda perma-bull memblokir 9/9 `SELL` yang sebenarnya `+0,519R`; `95%` council halusinasi makro; PTJ veto `0/80` di council; `scorecard.py` `MIN_SCORES=20` hanya $N_{\text{eff}}=5,83$ (butuh `5.074` rapat overlap untuk deteksi `0,1R` power 80%).
- [x] **Fase 7A — Ujian Akhir Kuantitatif 6 Bulan Terkunci (One-Shot)** (`kuant`, diverifikasi `penyanggah` `#32`) — **PASS (`VERIFIED`, `0 / 6` LULUS)**
- [ ] **Fase 7B — Ujian Akhir AI Bersih (`> 2026-09-22T18:20:00Z`, 30 momen one-shot)** (`ai`) — **IN PROGRESS**
- [ ] **Fase 8 — Bantah Sendiri (replikasi independen akhir)** (`penyanggah`) — **IN PROGRESS** (konsolidasi F1–F7A + menunggu F7B)
- [ ] **Final — `riset/LAPORAN.md` & Reproducibility Check** — **PENDING**

## Log Keputusan & Gate
- `2026-12-29 22:17 WIB`: Fase 6 lolos audit independen penuh (`#34`, `PASS`). `riset/percobaan.csv` digabung (100 baris: F1+F2+F3+F5+F6+F7A). Fase 7B (uji AI bersih pasca-kontaminasi `> 2026-09-22T18:20Z`, 30 momen) dibuka sekali jalan pada `@ai`, paralel dengan konsolidasi Fase 8 oleh `@penyanggah`.
