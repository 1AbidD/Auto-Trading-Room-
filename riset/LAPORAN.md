# LAPORAN UTAMA RISET KUANTITATIF — HFM DESK XAUUSD M5

**Objek Audit:** `hfm_trading_bot/agent_desk/desk/` (`run_desk_quant`, `market.snapshot`, `tactics_rl`, `hfm-trader:3b`, 8 legenda AI, `scorecard.py`, `office_workflow.py`)  
**Periode Data:** HistData M5 `2020-01..2026-05` (`445.166` bar) + HFM MT5 M5 pra-holdout `2025-07..2026-06-05` (`54.277`/`60.770` bar) + Holdout 6 bulan terkunci *one-shot* `2026-06-07..2026-12-07` (`35.722` bar; irisan bersih AI `> 2026-09-22T18:20Z` = `14.624` bar)  
**Total Eksperimen Terlog:** **`116` eksperimen** di [`riset/percobaan.csv`](percobaan.csv) (`81 TERBANTAH`, `21 TERBUKTI` fakta data/biaya/null, `14 BELUM DIKETAHUI` karena `n < 200`; **`0` strategi terbukti profitabel**) | **Korpus Literatur:** **`79` sumber terverifikasi (`70` paper)** di [`riset/sumber.md`](sumber.md)  
**Kepatuhan Aturan Keras:** `0` file di luar `riset/` diubah (`git_clean_only_riset = true`), `0` akses `.env`/`config.json`/repo `state.db`, `0` eksekusi bot/`order_send`, seluruh angka 100% dapat diulang via `riset/.venv`.

---

## KESIMPULAN SATU HALAMAN (RINGKASAN EKSEKUTIF)

> ### PUTUSAN AKHIR: **TIDAK ADA KEUNGGULAN TERBUKTI — BOT XAUUSD M5 SAAT INI MERUSAK MODAL.**
> **Dilarang menjalankan `agent_desk` XAUUSD M5 pada akun uang riil.** Dari **`116` percobaan formal** lintas `6,41` tahun data eksternal, `17` bulan data HFM MT5, `79` literatur primer, `12` strategi pra-registrasi (`M = 96` konfigurasi), evaluasi langsung GPU atas `hfm-trader:3b` + rapat 8 legenda, serta **Ujian Akhir *one-shot*** pada holdout 6 bulan terkunci, **tidak satu pun sistem (`0 / 6` kuantitatif Fase 7A; `0 / 5` AI bersih Fase 7B)** lulus syarat kelulusan pasca-biaya HFM Premium skenario `buruk`.

**Empat Temuan Pokok yang Saling Mengunci:**

1. **Pajak Struktural HFM Premium Membunuh Trading M5 (`TERBUKTI`, `n = 58.909`):** Spread nominal HFM naik `+78,9%` (`19 -> 34 pts`, `p95 = 40 pts`); pada skenario `buruk` (`60–65 pts` RT + slippage), hurdle *breakeven* aktual (*Jensen-adjusted mean*) mencapai **`0,1082 R`/trade** pada SL `1,5× ATR` (`0,1623 R` pada SL `1,0× ATR`, dan melonjak ke **`0,3689 R`** bila hold Long melintasi swap Rabu `3×`). Limit order menderita *adverse selection* sebesar **`1,53–1,89 R`**, sementara Stop order menderita slippage asimetris `19,7–42,3 pts`.
2. **Sinyal & Router Produksi Saat Ini Gagal Total (`TERBANTAH`, `n = 38.713` HFM / `318.329` HistData / `470` holdout):** `run_desk_quant` tidak dapat dibedakan dari noise acak (`p_2s = 0,517..0,879` di *Circular Shift*), veto risikonya **`0 / 499.041` bar (`100%` *dead code*)**, dan `RSI > 76` menembak short melawan tren kuat (`-0,165R..-0,287R`). Pada holdout 6 bulan *one-shot* (`buruk`), mesin produksi aktual (`run_desk_quant` + `tactics_rl`) kolaps **`-58,1 R` s.d. `-83,3 R`** (`mean -0,1237R [-0,2576, -0,0016]` s.d. `-0,1843R [-0,3244, -0,0565]`), dengan probabilitas drawdown `>= 50%` mencapai **`100,0%`** (`10.000` simulasi) dan menabrak halt rugi harian `3%` pada **`46%–50%` hari aktif**.
3. **12 Strategi Alternatif Berbasis Literatur Juga Gagal Melewati Biaya M5 (`TERBANTAH`, `M = 96`, `12.870` split CSCV):** `0 / 12` strategi pra-registrasi (`<= 3` parameter) lolos walk-forward OOS Fase 5 (`0 / 96` positif di HistData absolut `buruk`, max DSR `0,0083 << 0,95`, `73%–100%` pemenang IS merugi OOS, `0 / 48` kombinasi exit *fixed/trailing/time-stop* menyelamatkan). Di holdout 6 bulan *one-shot*, Top-3 referensi beku seluruhnya negatif (`STRAT_07 -0,0428R`, `STRAT_08 -0,5263R`, `STRAT_04 -0,0574R`).
4. **AI `hfm-trader:3b`, Rapat 8 Legenda, & `scorecard.py` Memperburuk Sistem (`TERBANTAH` di Fase 6 & 7B):** Bobot `hfm-trader:3b` tercemar data latih hingga **`2026-09-22T18:20:00Z`** (`59,06%` holdout) dengan 9 *train/serving skew*. Bahkan di data *in-training*, Single AI (`-0,288R`) dan 8 Legenda (`-0,304R`) kalah dari Quant (`-0,276R`) & penyaring acak (`p = 0,623`). Di jendela bersih pasca-kontaminasi (`> 2026-09-22T18:20Z`, *bear market* `-12,56%`), profitabilitas AI **`BELUM DIKETAHUI`** (`n = 22..30 << 200`, CI95 melintasi nol, runtuh saat jeda 1 bar `p_rf = 0,471`), sementara keempat patologi arsitektural terkonfirmasi penuh: **`70,0%` suara BUY** (4 legenda perma-bull **`95,0%` BUY**), **`80,0%` (`24/30`) rapat halusinasi makro `DXY/VIX/US10Y`**, **`0/60` (`0,00%`) veto Risk PTJ**, latensi **`60,94s` med / `98,38s` mean**, dan `scorecard.py` (`MIN_SCORES=20` → $N_{\text{eff}}=5,83$) **menghancurkan `-4,936 R`** segera setelah aktif!

**Keputusan Aksi Tingkat Tinggi:** **BUANG** `hfm-trader:3b`, rapat 8 legenda, `scorecard.py`, dan `tactics_rl` pending/OCO; **UBAH** arsitektur total bila ingin melanjutkan riset (pindah ke akun komisi rendah/Raw, timeframe `H1/H4/D1`, perbaikan DST `Europe/Athens` + buang forming bar + sizing risiko `<= 0,5%/trade`); **PERTAHANKAN** hanya batas pengaman akun (1 posisi, spread cap, batas rugi harian, *news blackout*) dan infrastruktur pengujian anti-kebocoran di `riset/`.

---

## DETAIL TEMUAN PER FASE (FASE 1 – FASE 8)

> **Taksonomi Label Wajib (`BRIEF.md`):** **`TERBUKTI`** (terkonfirmasi kuat secara empiris & lolos audit), **`LEMAH`** (sinyal tipis/tidak stabil), **`KLAIM SAJA`** (klaim tanpa bukti memadai), **`TERBANTAH`** (gagal uji atau dibuktikan salah/negatif), **`BELUM DIKETAHUI`** (bukti tidak cukup, mis. `n < 200` di Fase 7 -> `BELUM TERBUKTI`).

---

### FASE 1 — AUDIT DATA, MAKRO, & KUNCI HOLDOUT 6 BULAN

Laporan rinci: [`riset/fase1_data/LAPORAN_FASE1.md`](fase1_data/LAPORAN_FASE1.md) | Audit independen: [`VERIFIKASI_GELOMBANG1.md`](fase8_bantahan/VERIFIKASI_GELOMBANG1.md) (`PASS`).

| ID | Temuan Utama Fase 1 | `n` | CI 95% / Rentang | Label | Alasan Empiris |
|---|---|---:|---|---|---|
| `F1-01` | Integritas `XAUUSD_M5.csv` (0 bad OHLC, 0 dup, 1 forming bar terakhir wajib di-drop) | `90.000` | `N/A` *(sensus)* | **`TERBUKTI`** | 0 korupsi OHLC & 0 gap intraday; bar terakhir `2026-12-07 02:45` terbukti forming (`vol 1.179` vs MT5 `2.201`). |
| `F1-02` | `XAUUSD_10Y_RL.csv.gz` mencampur TF, instrumen (Futures vs Spot), & zona waktu | `254.508` | `[-$13,79, +$14,37]` basis | **`TERBUKTI`** | `D1` (`604` bar) adalah Yahoo `GC=F` UTC (489 float32), sedangkan `H1/M15/M5` adalah Spot MT5 `Europe/Athens`. |
| `F1-03` | Asumsi kode lama bahwa epoch MT5/CSV HFM adalah UTC murni | `90.000` | `r = 0,977–0,989` | **`TERBANTAH`** | Jam server HFM adalah **`Europe/Athens` (EET `+2` / EEST `+3` ikut DST Eropa)**; label sesi kode lama geser `2–3` jam. |
| `F1-04` | Server MT5 HFM menyediakan histori M5 `>= 5` tahun secara langsung | `100.718` | `N/A` *(probe)* | **`TERBANTAH`** | Demo4 membatasi M5 pada `~100.718` bar (`~17` bln; `pos=100.000 -> 0` bar). |
| `F1-05` | Kolom `dxy/us10y/vix` di `XAUUSD_10Y_RL` bocor *same-day look-ahead* | `838` hari | `0 / 838` leak | **`TERBANTAH`** | Sudah `shift(1)` (berubah `1–2` jam pasca-close AS; `0/235` leak pada `dxy_chg5`), **namun dilarang di M5** karena beku 23 jam/hari & tak tersedia live. |
| `F1-06` | Klaim FAQ HistData bahwa XAUUSD M1 memakai EST konstan (`UTC-5`) | `2.225.189` | `19` rilis NFP | **`TERBANTAH`** | Aktual mengikuti `Europe/Athens - 7h` (`-4h` summer EU, `-5h` winter); tanpa koreksi korelasi return jatuh `r = 0,734`. |
| `F1-07` | HistData M5 True-UTC (`6,41` th, `445.166` bar) cocok tinggi vs HFM pra-holdout | `52.648` | `r=0,9979`, `ρ=0,9973` | **`TERBUKTI`** | Median basis `+$0,165/oz` (tepat = beda half-spread); cacat teridentifikasi: dropout **Feb–Jul 2023** (`~9.000` bar hilang) → wajib uji sensitivitas ex-2023. |
| `F1-08` | Blok holdout 6 bln (`2026-06-07..2026-12-07`) terkunci SHA256 + audit kontaminasi | `35.722` | `SHA256` 100% | **`TERBUKTI`** | Terkunci di [`holdout_lock.json`](fase1_data/holdout_lock.json); 100% `trade_outcomes.csv` & 59,06% bobot `hfm-trader:3b` (s.d. `2026-09-22T18:20Z`) masuk ke blok ini. |

---

### FASE 2 — BIAYA EKSEKUSI HFM, JENIS ORDER, & HURDLE BREAKEVEN

Laporan rinci: [`riset/fase2_eksekusi/LAPORAN_FASE2.md`](fase2_eksekusi/LAPORAN_FASE2.md) | Skenario: [`cost_scenarios.json`](fase2_eksekusi/cost_scenarios.json) | Audit independen: [`VERIFIKASI_GELOMBANG1.md`](fase8_bantahan/VERIFIKASI_GELOMBANG1.md) (`PASS` pasca-revisi `#15`).

**Spesifikasi Terverifikasi HFM Premium Demo XAUUSD:** Komisi `$0`, swap Long **`-65,66 pts/malam`** (Rabu `3× = -196,98 pts`), swap Short `$0`, `stops_level = 0` (`margin_so = 20%`). **3 Skenario Biaya:** `normal` (`~40–45 pts` RT), **`buruk` (`~60–65 pts` RT — gerbang wajib)**, `sangat_buruk` (`~105–120 pts` RT).

| ID | Temuan Utama Fase 2 | `n` | CI 95% / Rentang | Label | Alasan Empiris |
|---|---|---:|---|---|---|
| `F2-01..03` | `MqlRates.spread` = minimum per bar; inflasi spread 2022–2026 `+78,9%` (`19 -> 34 pts`) | `86.681` | `100%` exact min | **`TERBUKTI`** | 100% `min(3 M5)=M15` & `min(12 M5)=H1`; spread M5 2025–2026 median `34–36 pts`, `p95 = 40`, `max = 65`. |
| `F2-04` | Filter rollover hardcode `tactics_rl.py` (`21:45–23:09 UTC`) bocor akibat DST | `1.848` | med `40`, max `65 pts` | **`TERBUKTI`** | Summer `20:45–20:55 UTC` (`n=336`, p90 `45 pts`) & Winter `23:10–23:30 UTC` (`n=440`, max `65 pts`) lolos filter. |
| `F2-05` | Berita NFP/CPI/FOMC memicu range `$17–$28` (`4–6× ATR`, gap `793 pts`) tak tertangkap bar spread | `25` rilis | med `$17,38–$28,21` | **`TERBUKTI`** | `MqlRates.spread` tetap terlihat `34–40 pts` saat wick `$41,55` — membuktikan bahaya backtest berita. |
| `F2-06` | Benchmark Market Order acak (`SL 1,5×ATR, TP 2R`) negatif signifikan oleh biaya HFM | `9.700` | `buruk [-0,1481, -0,0985]` | **`TERBUKTI`** | `gross -0,0189R` → `normal -0,0916R`, **`buruk -0,1248R`**, `sangat_buruk -0,1981R` (drag `-0,1059R`). |
| `F2-07..08` | Limit `0,35×ATR` kena *adverse selection* `1,89 R`; backtest tanpa ASK trigger bias `+0,041R` | `9.700` | `[-0,1388, -0,0883]` | **`TERBUKTI`** | Fill `85,27%`; Market WR pada sinyal terisi `21,28% (-0,403R)` vs terlewat `84,18% (+1,488R)`; `E[R\|fill] = -0,1145R` (`0` fake-win SL). |
| `F2-09..14` | Evaluasi taktik `tactics_rl` (`buruk`): `MARKET_RANGE_SCALP`, `STOP_BREAKOUT`, `OCO_BRACKET_2WAY` | `374–2.730` | lihat catatan | **`TERBANTAH`** | `RANGE_SCALP -0,1697R [-0,2495, -0,0902]`; `STOP_BREAKOUT [-0,5106, -0,1271]R`; **`OCO_BRACKET_2WAY [-0,4174, -0,0313]R`** (diturunkan dari `LEMAH` oleh `penyanggah`) + risiko sita profit **HFM Doc 17 Cl. 26.1** (opposite orders volatil). |
| `F2-15` | Hurdle breakeven `R_min` `buruk` (SL `1,5× ATR`) + koreksi *Jensen's Inequality* | `58.909` | med `0,0888R` → **mean `0,1082R`** | **`TERBUKTI`** | Karena $E[1/\text{ATR}] > 1/\text{med}(\text{ATR})$, mean aktual **`0,1082 R`** (`+21,8%`); low-vol p25 `0,1316R`; overnight 1m `0,1822R`; Rabu 3× **`0,3689 R`**. |

---

### FASE 3 — BONGKAR SINYAL PRODUKSI SEKARANG (`run_desk_quant` & `tactics_rl`)

Laporan rinci: [`riset/fase3_sinyal/LAPORAN_FASE3.md`](fase3_sinyal/LAPORAN_FASE3.md) | Audit independen: [`VERIFIKASI_FASE3.md`](fase8_bantahan/VERIFIKASI_FASE3.md) (`PASS` pasca-revisi `#23`).

| ID | Temuan Utama Fase 3 | `n` | CI 95% (`buruk`) | Label | Alasan Empiris |
|---|---|---:|---|---|---|
| `F3-01` | Veto risiko `run_desk_quant` (`atr_pct > 3.5 \| rsi > 73` pada BUY) aktif melindungi entry | `499.041` | `[0,0%, 0,0%]` | **`TERBANTAH`** | **`0 / 499.041` bar** terveto (`max atr_pct = 1,21%`; BUY mensyaratkan `rsi < 72` → 100% *dead code*). |
| `F3-02..03` | Arah mentah tanpa SL/TP (`h = 1, 12, 48` bar) pada HFM & HistData 6,41 th | `38.713` / `318.329` | `h12 HFM [-0,99, -0,02]$`; `HD [-0,72, -0,57]$` | **`TERBANTAH`** | Seluruh `gross` gagal signifikan HAC (`p = 0,083..0,937`, hit rate `48,1%–49,6%`), dan merugi bersih di `buruk`. |
| `F3-04..10` | 5 komponen tunggal (`SMA20/50/200`, `MACD`, `RSI`), perangkap `RSI > 76`, & ablasi simetris `4/5` | `902–54.073` | semua `CI_hi < 0` | **`TERBANTAH`** | Semua komponen negatif di `buruk` (`-0,081R` s.d. `-0,120R` HFM; `-0,340R..-0,354R` HD); `RSI > 76` terburuk (`-0,1648R [-0,3078, -0,0069]`); simetris `4/5` tetap `-0,1047R`. |
| `F3-11..13` | `run_desk_quant` penuh (`SL 1,5×ATR, TP 2R`) HFM, HistData 6,41 th, ex-2023, & prop-ATR | `38.713` / `318.329` | HFM `[-0,1589, -0,0633]`; Prop `[-0,1142, -0,0814]` | **`TERBANTAH`** | HFM `buruk = -0,1117R` (`gross -0,0181R`); HistData `-0,3505R` (`prop-ATR -0,0983R`, **negatif di 7/7 tahun 2020–2026**). |
| `F3-14..15` | Router asli `tactics_rl` (`IVT`/`ConsSL`) & simulasi berbatasan live (1 pos, `<=5/hr`, halt 3%) | `27.688` / `761` | Router `[-0,1431, -0,0343]`; Live `[-0,1740, +0,0312]` | **`TERBANTAH`** | `RANGE_SCALP` & `STOP_BREAKOUT` terpilih `0` kali (*cold-start PRIOR_BIAS*); live HFM `-0,0716R` (`-54,5R`, DD `57R`), HistData `-0,3792R` (`-2.236R`). |
| `F3-16..19` | Pembanding Monte Carlo (*Circular Shift* / *Sign-Flip*), sinyal dibalik, `Always BUY`, & pecahan sesi/rezim | `38.713`–`318.329` | `p_2s = 0,30..0,88` | **`TERBANTAH`** | *Indistinguishable* dari acak (`HFM p_2s = 0,879`, `HD p_2s = 0,517`), kalah dari `Always BUY`, sinyal balik tetap negatif (`-0,103R`), dan **`0/5` sesi, `0/7` tahun, `0/4` rezim, `0/4` kuartil vol** positif di `buruk`. |
| `F3-20` | Audit deskriptif `trade_outcomes.csv` (`2026-08..2026-12`, zona holdout — hanya audit) | `456` trade | Kohort A `[-0,1835, -0,0004]` | **`TERBANTAH`** | **`0` baris berasal dari `run_desk_quant`!** `434` baris adalah legacy `core/main_loop.py` (`mean_R = -0,0896R`, `PF = 0,767`, `-Rp 4,32 juta`, `100%` `AI_ML` = fallback heuristik), Manual `12` (`-Rp 66,71 juta`), `magic=99001` `10` (`-Rp 218rb`). |

---

### FASE 4 — SINTESIS LITERATUR EMPIRIS & KONTRA-BUKTI

Laporan rinci: [`riset/fase4_literatur/LAPORAN_FASE4.md`](fase4_literatur/LAPORAN_FASE4.md) | Katalog 79 sumber: [`riset/sumber.md`](sumber.md) | Audit independen: [`VERIFIKASI_GELOMBANG1.md`](fase8_bantahan/VERIFIKASI_GELOMBANG1.md) (`PASS`, 0 fabrikasi).

- **Prior Ritel M5 (`TERBUKTI`, `S54`–`S57`):** `97%` day trader futures persisten rugi (`S55`), `<1%` day trader individu konsisten untung (`S54`), `74%–89%` akun CFD ritel merugi (`S56`).
- **TA Klasik & Breakout M5 (`TERBANTAH`, `S06`, `S07`, `S09`, `S19`, `S20`):** `0 / 7.846` aturan TA M5 lolos kontrol *data snooping* (`S06`); Bollinger & range breakout gagal OOS pasca-biaya (`S19`, `S20`).
- **London Fix & Berita NFP/CPI/FOMC (`TERBANTAH` untuk M5, `S10`, `S11`, `S15`, `S33`, `S35`, `S37`):** Kebocoran London Fix berakhir setelah reformasi lelang elektronik LBMA 2015 (`S11`, `S15`); *price discovery* berita NFP/CPI selesai dalam detik–2 menit (`S33`, `S35`), dan *Pre-FOMC Drift* punah pasca-2015 (`S37`).
- **Hubungan Makro DXY / Real Yields (`TERBANTAH` di M5, `S38`–`S45`):** Mengalami *structural break* 2022–2026 (ECB FSR 2025 `S44`, BIS WP 1380 `S45`) dan bekerja pada horizon mingguan–bulanan (`S43`), bukan M5.
- **Struktur Volatilitas & Sesi (`TERBUKTI`, `S12`, `S16`, `S23`–`S29`):** Satu-satunya fenomena intraday emas yang kuat secara ilmiah adalah volatilitas diurnal U-shape, klastering HAR-RV/GARCH, dominasi *price discovery* COMEX, & efek *inverted leverage* emas (`S27`) — berguna untuk **manajemen risiko**, bukan penentu arah M5.
- **Agen LLM Trading (`TERBANTAH`, `S66`, `S72`–`S79`):** Gagal jangka panjang vs Buy & Hold (**FINSABER** `S75`), rawan kontaminasi latih (`S72`–`S74`), debat homogen jatuh ke *sycophancy* (`S76`–`S78`), dan non-deterministik (`S79`).

---

### FASE 5 — EKSPLORASI 30 IDE → 12 STRATEGI PRA-REGISTRASI, WALK-FORWARD, DSR, & PBO

Laporan rinci: [`riset/fase5_strategi/LAPORAN_FASE5.md`](fase5_strategi/LAPORAN_FASE5.md) | Pra-registrasi: [`PREREGISTRASI_30_TO_12.md`](fase5_strategi/PREREGISTRASI_30_TO_12.md) | Kandidat beku: [`KANDIDAT_BEKU_FASE7.json`](fase5_strategi/KANDIDAT_BEKU_FASE7.json) | Audit independen: [`VERIFIKASI_FASE5.md`](fase8_bantahan/VERIFIKASI_FASE5.md) (`PASS`).

| ID | Temuan Utama Fase 5 (`buruk`, Purged Walk-Forward embargo 3–7 hari) | `n` | CI 95% Harian (ExtProp) | Label | Alasan Empiris |
|---|---|---:|---|---|---|
| `F5-01..12` | 12 strategi pra-registrasi (`<= 3` param, `M = 96` grid): terbaik `STRAT_07` (`-0,0088R`), `STRAT_08` (`-0,0346R`), `STRAT_04` (`-0,0583R`) | `452–3.251` | `STRAT_07 [-0,0712, +0,0494]`; `STRAT_08 [-0,1048, +0,0350]` | **`TERBANTAH`** | **`0 / 12` positif di ExtProp OOS `buruk`** (`0 / 96` positif di ExtAbs `buruk`); max **DSR (`M=96`) = `0,0083` (`<< 0,95`)** (bahkan pada `M=2` longgar max `0,496`). |
| `F5-13` | Global CSCV PBO (`S=16`, `C(16,8) = 12.870` split eksak, `M = 96`) | `12.870` | `med OOS SR = -0,376` (ExtProp) | **`TERBANTAH`** | Probabilitas pemenang IS merugi di OOS mencapai **`73,1%`** (ExtProp), **`95,8%`** (Ex-2023), **`100,0%`** (ExtAbs), dan **`43,0%`** (HFM). |
| `F5-14` | Ablasi 48 kombinasi exit (`12` strategi × `fixed_sltp`, `trailing`, `time_24`, `time_48`) | `48` | `[-0,0637, +0,0219]` | **`TERBANTAH`** | **`0 / 48` kombinasi** mencapai `CI95_lo > 0`; teknik exit tidak bisa menciptakan alpha dari sinyal M5 tanpa keunggulan arah. |
| `F5-15..19` | Uji ketahanan 4 stres (`±20%` param, biaya `2×`, delay `open[t+2]`, buang `5` trade terbaik) pada Top-5 | `735–2.366` | seluruh Ext OOS negatif | **`TERBANTAH`** | Semua Top-5 negatif di 4/4 stres pada HistData 5,4 th (`STRAT_07 2×C = -0,056R`, `STRAT_08 2×C = -0,085R`, `STRAT_04 -top5 HFM = -0,143R`). |
| `F5-20` | Gerbang seleksi kandidat Fase 5 → Fase 7 (`0 / 12` lolos; Top-3 dibekukan sbg referensi nol) | `96` | `[-0,0712, +0,0494]` | **`TERBANTAH`** | Uji *Devil's Advocate* `penyanggah` (fix DST BST `STRAT_01` & lepas flat `16:40 NY` + swap) membuktikan **`0` false negative**. |

---

### FASE 6 — EVALUASI AI (`hfm-trader:3b`), 8 LEGENDA, & `scorecard.py` (PRA-HOLDOUT)

Laporan rinci: [`riset/fase6_ai/LAPORAN_FASE6.md`](fase6_ai/LAPORAN_FASE6.md) | Audit independen: [`VERIFIKASI_FASE6.md`](fase8_bantahan/VERIFIKASI_FASE6.md) (`PASS`).

| ID | Temuan Utama Fase 6 (`[TERCEMAR IN-TRAINING]` pada `2025-08..2026-06`) | `n` | CI 95% | Label | Alasan Empiris |
|---|---|---:|---|---|---|
| `F6-01` | `hfm-trader:3b` bersih dari kontaminasi data uji (`XAUUSD_10Y_RL` + 24-bar lookahead) | `254.508` | cutoff eksak `2026-09-22T18:20Z` | **`TERBANTAH`** | 100% pra-holdout HFM, 100% HistData 2020–2025 (lintas-TF), dan **`59,06%` holdout 6 bln** tercemar + ditemukan **9 *train/serving skew***. |
| `F6-02` | `MIN_SCORES = 20` di `scorecard.py` cukup mendeteksi beda `0,1 R` (power 80%) | `14.542` | MDE `1,609R` (`±1,126R`) | **`TERBANTAH`** | Butuh **`1.469`** rapat i.i.d. dan **`5.074`** rapat overlap (`VIF = 3,454`, `10×` batas `limit=500`). Pada `n=20`, $N_{\text{eff}} = 5,83$ & *false setup refusal* `37,5%`. |
| `F6-03` | Latensi lokal RTX 3050 4 GB tidak mengganggu eksekusi M5 | `65` run | `[51,44s, 61,15s]` (min–p95) | **`TERBANTAH`** | `council` = **`56,98s`** (`19,0%` durasi 1 bar M5; 500 rapat = `7,91` jam) vs `single_ai` `11,15s`. |
| `F6-04A/B` | Repeatability `TARa@5` pada candle & prompt 100% identik (`temp = 0,2`) | `80` / `20` | Single `[0,570, 0,934]`; Council `[0,301, 0,954]` | **`TERBANTAH`** | Single AI flip `18,75%` (`TARa@5 = 81,25%`); Council live-gated flip `25,0%` (`5/32` kursi legenda berubah suara). |
| `F6-05..06` | Independensi 8 legenda & uji *sycophancy* (flip label `stance`, OHLC identik) | `480` / `80` | Fleiss $\kappa$ `[0,176, 0,309]`; Flip `[0,098, 0,258]` | **`TERBANTAH`** | **Echo chamber 2-blok**: `77,29%` BUY, `46,67%` suara bulat `8-0`, 4 legenda perma-bull `92,9%` BUY, **`95,0%` (`57/60`) halusinasi makro**, veto PTJ **`0/80` (`1/220` total)**, *sycophancy* `16,25%` (`soros 9/10`). |
| `F6-12..16` | Ablasi 5 kondisi (`buruk`, `[TERCEMAR]` — bahkan di data latihnya sendiri!) | `51–60` | Quant `[-0,610, +0,078]`; Council `[-0,649, +0,054]` | **`TERBANTAH`** | Di `sim_core` eksak: Quant `-0,294R`, Single `-0,304R`, Council Setara `-0,319R`, Scorecard `-0,319R` (`0/60` keputusan berubah). Council kalah dari acak (`p = 0,623`) & memblokir **`9/9` `SELL` pemenang bernilai `+0,519R` (`+4,67R`)**! |

---

### FASE 7 — UJIAN AKHIR *ONE-SHOT* PADA HOLDOUT 6 BULAN TERKUNCI

#### 7A. Ujian Akhir Kuantitatif (`2026-06-07..2026-12-07`, `35.722` bar, B&H `-11,96%`, `0 / 6` LULUS)
Laporan rinci: [`riset/fase7_ujian_akhir/LAPORAN_FASE7_KUANT.md`](fase7_ujian_akhir/LAPORAN_FASE7_KUANT.md) | Audit independen: [`VERIFIKASI_FASE7A.md`](fase8_bantahan/VERIFIKASI_FASE7A.md) (`PASS`).

| ID | Sistem Beku (*One-Shot*, Skenario `buruk`) | `n` | `mean_R` (`tot_R`) | CI 95% Harian | MC `p_ge` | 10k `p95` MaxDD (R / %) | `P(Halt 3%/Hr)` | Label | Putusan & Alasan |
|---|---|---:|---:|---|---:|---:|---:|---|---|
| `F7A-01` | `STRAT_07_HARRV_H1Pullback` | `244` | `-0,0428R` (`-10,4R`) | `[-0,2389, +0,1493]` | `0,469` | `42,0R` / `48,3%` | `39,8%` | **`TERBANTAH`** | Gagal CI>0, gagal MC, LBMO `-0,103R`. |
| `F7A-02` | `STRAT_08_InvLevLongDipBuy` | `55` | **`-0,5263R`** (`-28,9R`) | `[-0,7560, -0,2753]` | `0,999` | `32,8R` / `39,2%` | `8,9%` | **`BELUM DIKETAHUI`** | `n<200` → **`BELUM TERBUKTI`** (`BRIEF.md`), meski kolaps berat di *bear market* (`PF=0,326`). |
| `F7A-03` | `STRAT_04_NYCloseHedgingMom` | `50` | `-0,0574R` (`-2,9R`) | `[-0,3787, +0,2869]` | `0,486` | `14,3R` / `19,5%` | `0,0%` | **`BELUM DIKETAHUI`** | `n<200` → **`BELUM TERBUKTI`** (`BRIEF.md`), noise acak (`p=0,486`). |
| `F7A-04` | `BASELINE_run_desk_quant_Fixed` | `517` | `+0,0633R` (`+32,8R`) | `[-0,0635, +0,1878]` | `0,022` | `40,0R` / `47,0%` | `49,7%` | **`TERBANTAH`** | Gagal CI>0, gagal Bonferroni, negatif di `sangat_buruk` (`-0,008R`); seluruh `25.476` sinyal holdout = **`-0,0692R`** (BUY `-0,142R`, SELL `-0,019R`) → murni *path-luck*. |
| `F7A-05` | `BASELINE_run_desk_quant_TacticsRouter_IVT` *(Produksi)* | `470` | **`-0,1237R`** (`-58,1R`) | **`[-0,2576, -0,0016]`** | `0,465` | **`87,7R` / `75,3%`** | `46,1%` | **`TERBANTAH`** | **Signifikan merugi**, `P(DD>=50%) = 100,0%`, 6 bln rugi beruntun, streak `28`. |
| `F7A-06` | `BASELINE_run_desk_quant_TacticsRouter_ConsSL` *(Produksi)* | `452` | **`-0,1843R`** (`-83,3R`) | **`[-0,3244, -0,0565]`** | `0,626` | **`105,6R` / `81,2%`** | `50,0%` | **`TERBANTAH`** | **Signifikan merugi**, `P(DD>=50%) = 100,0%`, 6 bln rugi beruntun, streak `32`. |

#### 7B. Ujian Akhir AI Bersih (`> 2026-09-22T18:20Z`, `14.624` bar, B&H `-12,56%`, `0 / 5` LULUS)
Laporan rinci: [`riset/fase7_ujian_akhir/ai_clean/LAPORAN_FASE7B_AI.md`](fase7_ujian_akhir/ai_clean/LAPORAN_FASE7B_AI.md) | Audit independen: [`verify_fase7b_ai.py`](fase8_bantahan/verify_fase7b_ai.py) (`PASS`).

| ID | Uji Bersih *One-Shot* (`sim_core.py` DST-Aware, `buruk`) | `n` | Metrik Utama | CI 95% | Label | Alasan Empiris |
|---|---|---:|---|---|---|---|
| `F7B-05` | `(a)` Quant Saja (`run_desk_quant`, 30 momen `np.linspace`) | `30` | `+0,2258R` (`+6,77R`), `delay1 +0,1185R` | `[-0,2898, +0,7454]` | **`BELUM DIKETAHUI`** | `n<200` → **`BELUM TERBUKTI`**; audit populasi penuh `10.595` sinyal bersih = **`-0,0596R`** & `297` pool non-overlap = **`-0,1051R`** (`8/9` fase geser negatif!). |
| `F7B-06` | `(c)` Satu AI (`Trader + Risk`) | `30` | `+0,3310R` (`+9,93R`, `p_dm=0,061`), `delay1 +0,1279R` | `[-0,2160, +0,8774]` | **`BELUM DIKETAHUI`** | `n<200` → **`BELUM TERBUKTI`**; CI melintasi 0, gagal `p<0,05`, kelebihan lenyap di `delay1` (`p_dm=0,196`). |
| `F7B-07` | `(d)` 8 Legenda Suara Setara *(live gate)* | `26` | `+0,3593R` (`+9,34R`, `p_rf=0,085`), `delay1 +0,1252R (p=0,458)` | `[-0,2218, +0,9420]` | **`BELUM DIKETAHUI`** | `n<200` → **`BELUM TERBUKTI`**; gagal `p<0,05`, runtuh di `delay1`, 3/3 trade diblokir = `SELL`. |
| `F7B-08` | `(e)` 8 Legenda Berbobot Rapor (`scorecard.py` WF) | `22` | **`+0,2003R` (`+4,41R`, `p_rf=0,529`)**, `delay1 +0,0636R` | `[-0,3561, +0,8833]` | **`BELUM DIKETAHUI`** | `n<200` → **`BELUM TERBUKTI`**; kalah dari Quant & acak! Begitu `MIN_SCORES=20` aktif, memblokir 4 `SELL` tambahan (**`-4,936 R` dihancurkan!**). |
| `F7B-13` | Struktural 1: 8 Legenda bebas bias perma-bull & independen | `240` suara | **`70,0%` BUY** (`168/240`), `HOLD 2,92%`, Blok 1 **`95,0%` BUY** | `[0,6392, 0,7545]` | **`TERBANTAH`** | Di tengah *bear market* `-12,56%`, `lipschutz` & `marcus` **`100%` BUY**, `krieger` & `kovner` **`90%` BUY**; Blok 2 Fleiss $\kappa = 0,7975$. |
| `F7B-14` | Struktural 2: Rapat 8 Legenda bebas halusinasi makro (`390` HTTP calls) | `330` calls | **`24/30` (`80,0%`)** rapat council halusinasi (`DXY 41×, VIX 36×, US10Y 10×`) | `[0,6269, 0,9049]` | **`TERBANTAH`** | `14,55%` panggilan council mengarang indikator makro tanpa suplai (vs `1/30` di single AI). |
| `F7B-15` | Struktural 3: Risk Manager PTJ aktif memveto trade berisiko | `60` run | **`0/30` single + `0/30` council = `0/60` (`0,00%`)** | `[0,0000, 0,0602]` | **`TERBANTAH`** | Veto LLM Risk Manager mati total (`100%` *rubber stamp* `approve`). |
| `F7B-16` | Struktural 4: Latensi RTX 3050 tidak mengganggu eksekusi M5 | `30` rapat | `council` med **`60,94s`**, mean **`98,38s`**, p95 **`254,67s`** | `[76,50s, 123,10s]` | **`TERBANTAH`** | Memakan `32,8%` panjang bar M5 (hingga `85%` saat *throttling*) → entry selalu terlambat. |

*(Catatan: Skenario `normal` `F7B-01..04` dan `sangat_buruk` `F7B-09..12` seluruhnya mengikuti pola & status identik `BELUM DIKETAHUI` di `riset/percobaan.csv`.)*

---

### FASE 8 — BANTAH SENDIRI & AUDIT INTEGRITAS MENYELURUH

Laporan rinci: [`riset/fase8_bantahan/LAPORAN_FASE8_BANTAHAN.md`](fase8_bantahan/LAPORAN_FASE8_BANTAHAN.md) | Audit otomatis: [`master_integrity_audit.json`](fase8_bantahan/master_integrity_audit.json) (`PASS`).

- **100% Replikasi Independen (`PASS`):** Seluruh 8 fase direplikasi lewat 11 skrip terpisah di `riset/fase8_bantahan/` dengan kecocokan angka 4–6 desimal (`0,000000` selisih pada 25/25 sel ablasi Fase 7B & 6/6 sistem Fase 7A).
- **14 Temuan Koreksi & Penurunan Status Selama Riset (`A1–A8`, `B1–B13`):** Termasuk penangkapan & perbaikan bug nyata fake-win SL `+14,55 R` (Fase 2), penurunan status `OCO_BRACKET_2WAY` ke `TERBANTAH`, koreksi *Jensen's Inequality* `R_min` (`0,1082R`), perbaikan bug `sim_core.py` pre-entry `opens[k]` hingga `11,09 R` & DST `srv_date_ord` (Fase 3), pencabutan *false positive* MC i.i.d. `p=0,008` ke *Circular Shift* `p=0,517`, uji *Devil's Advocate* Fase 5 (`0` false negative), pembuktian seluruh `25.476` sinyal holdout = `-0,0692R` (Fase 7A), dan pembuktian bias fase 30 momen bersih vs `10.595` sinyal (`-0,0596R`) di Fase 7B.

---

## REKOMENDASI TINDAKAN — DIURUTKAN DARI DAMPAK TERBESAR

> **PERINGATAN KERAS:** Sesuai `BRIEF.md`, **rekomendasi di bawah TIDAK diterapkan ke kode produksi.** Jangan pernah mengaktifkan trading uang riil sebelum strategi baru (jika riset dilanjutkan pada timeframe/broker berbeda) lulus protokol holdout *one-shot* yang sama ketatnya.

| Peringkat | Aksi | Komponen Target (`hfm_trading_bot/agent_desk/`) | Bukti Empiris Kunci | Risiko Jika Dilakukan / Tidak Dilakukan |
|---:|---|---|---|---|
| **1** | **BUANG** *(Hentikan Segera)* | **Penggunaan akun riil / live XAUUSD M5 pada arsitektur bot saat ini** | `0 / 6` lulus Fase 7A; mesin produksi `TacticsRouter` rugi `-58,1R..-83,3R`, `P(DD>=50%) = 100%`, `0 / 116` eksperimen membuktikan edge bersih. | **Jika tidak dibuang:** kehancuran `50%–81%` modal dalam 6 bulan nyaris pasti (`P=100%`). **Risiko menghentikan:** nol (*opportunity cost* = berhenti kehilangan uang). |
| **2** | **BUANG** | **Model `hfm-trader:3b` + Rapat 8 Legenda (`desk/agents.py` `council`)** | Tercemar 59% holdout + 9 skew (`F6-01`); kalah dari Quant & acak bahkan di data latih (`F6-14`); di data bersih `70%` BUY (`95%` Blok 1) di bear market `-12,6%`, `80%–95%` halusinasi makro, `0/110` veto PTJ, latensi `61–98s` (`F7B-13..16`). | **Jika dibuang:** langsung menghemat latensi `~60–98s`/bar, menghilangkan bias *perma-bull* yang menyensor trade `SELL`, & membebaskan GPU. **Risiko:** nol (tidak ada bukti nilai tambah positif di data mana pun). |
| **3** | **BUANG** | **Sistem Penilaian & Pembobotan `desk/scorecard.py` (`MIN_SCORES = 20`)** | Butuh `5.074` rapat overlap untuk deteksi `0,1R` (`N_eff(20) = 5,83`, MDE `1,61R`, *false refusal* `37,5%`, `F6-02`); secara empiris di Fase 7B langsung **menghancurkan `-4,936 R`** begitu aktif pada rapat `#21..#24` (`F7B-08`). | **Jika dibuang:** menghentikan pembobotan acak terhadap noise dan penyaringan *false refusal* pada setup yang sah. **Risiko:** nol. |
| **4** | **BUANG** | **Router `desk/tactics_rl.py` (Pending `LIMIT`/`STOP`/`OCO_BRACKET_2WAY` & `MARKET_RANGE_SCALP`)** | Memperburuk `run_desk_quant` dari `+0,063R` ke **`-0,124R..-0,184R`** di holdout (`F7A-05/06`); `OCO` & `STOP_BREAKOUT` negatif `-0,417R..-0,511R` (`F2-13/14`); *cold-start PRIOR_BIAS* membuat 2 taktik tidak pernah terpilih (`F3-14`); `OCO` melanggar **HFM Doc 17 Cl. 26.1** (risiko sita profit). | **Jika dibuang:** langsung menghemat `~0,19–0,25 R`/trade dari *adverse selection*, *breakout slippage*, dan menghapus risiko kepatuhan broker. **Risiko:** bila tetap memakai sinyal M5 tanpa edge, Market Order biasa pun tetap rugi (tetapi lebih lambat). |
| **5** | **BUANG** | **Sinyal `desk/agents.py:run_desk_quant` (`SMA20/50/200`, `MACD`, `RSI > 76`) & `local_onnx.py` / `ml_pipeline` lama** | Tidak bisa dibedakan dari koin acak (`p_2s = 0,517..0,879`), negatif di 7/7 tahun (`-0,098R..-0,351R`, `F3-11..19`), veto risiko `0/499.041` (*dead code*, `F3-01`), `RSI > 76` merugi `-0,165R..-0,287R` (`F3-09`); pipeline ML lama penuh leakage & bug EMA200 vs EMA50 (`A7–A8`). | **Jika dibuang:** membersihkan kode cacat & ilusi alpha teknikal M5. **Risiko:** harus membangun hipotesis riset baru dari nol jika ingin berdagang secara sistematis. |
| **6** | **UBAH** *(Bila Riset Dilanjutkan)* | **Timeframe & Struktur Biaya Akun: pindah dari XAUUSD M5 HFM Premium (`60–65 pts` RT) ke `H1/H4/D1` &/atau akun Raw/Zero (`spread + komisi` rendah)** | Di M5 HFM Premium, hurdle mean `0,1082R` (`buruk`) melahap seluruh *gross drift* intraday (`F2-15`, `F5-20`); literatur (`S21`, `S22`, `S52`) menegaskan *trend-following* multi-hari/minggu lebih rasional terhadap rasio biaya/ATR (namun tetap wajib memperhitungkan swap Long `-65,66/-196,98 pts`!). | **Risiko:** transaksi jauh lebih jarang (butuh sejarah bertahun-tahun untuk `n >= 200`), dan posisi *overnight* Long emas menanggung swap negatif besar (wajib masuk model biaya sejak hari pertama). |
| **7** | **UBAH** *(Wajib Sebelum Eksperimen Lanjutan)* | **Integritas Data & Jam Pasar (`market.py`, `analysis.py`, `broker.py`, `office_workflow.py`)** | `Analyzer._run()` & `build_mtf_context()` membocorkan candle forming `pos=0` (`A2`); konversi waktu mengasumsikan UTC statis alih-alih **`Europe/Athens` DST** (`F1-03`, `F2-02`); jendela rollover hardcode meloloskan spike spread `45–65 pts` (`F2-04`). | **Risiko jika tidak diubah:** backtest & sinyal live selamanya mengalami *look-ahead* forming bar dan geser sesi `2–3` jam saat transisi DST. |
| **8** | **UBAH** | **Parameter Risiko per Trade (`1,5%` -> `<= 0,5%`) relatif terhadap Batas Rugi Harian `3%`** | Pada risiko `1,5%/trade` + slippage (`-1,02R`), cukup **2 SL dalam sehari** langsung memicu halt `-3%` (`40%–50%` hari aktif terkena halt di Fase 7A, `§6.1`). | **Risiko jika diubah ke `0,5%`:** pertumbuhan nominal melambat jika kelak ada sistem ber-edge positif, namun melindungi akun dari *ruin* dan mengurangi halt palsu akibat varians harian normal. |
| **9** | **PERTAHANKAN** | **Pagar Proteksi Akun (`1` posisi aktif, batas spread ketat, *news blackout* NFP/CPI/FOMC, batas rugi harian) & *Framework* Uji Anti-Leakage `riset/`** | Legacy bot `trade_outcomes.csv` membuka hingga `19` posisi serentak & `217` entry/hari hingga rugi `-Rp 4,32M` (`F3-20`); NFP/CPI/FOMC memicu range `4–6× ATR` & gap `793 pts` (`F2-05`); protokol *holdout lock*, `sim_core.py`, DSR/PBO, & audit `penyanggah` terbukti menangkap 14 cacat fatal. | **Risiko mempertahankan:** spread cap & news blackout dapat melewatkan beberapa pergerakan besar, tetapi jauh lebih kecil dibanding risiko gap `793 pts` dan stop-out `< 20%` (`HFM Doc 16`). |

---

## PANDUAN MENGULANG SELURUH RISET DARI NOL (`riset/.venv`)

Seluruh perintah di bawah dijalankan di **Windows PowerShell 5.1** dari root workspace `d:\trading + github` (mode *read-only* terhadap repo; pastikan **tidak** menjalankan bot/dashboard/`order_send`).

### 0. Menyiapkan Lingkungan Terisolasi `riset/.venv`
```powershell
cd "d:\trading + github"
python -m venv "d:\trading + github\riset\.venv"
$PY = "d:\trading + github\riset\.venv\Scripts\python.exe"
& $PY -m pip install --upgrade pip
& $PY -m pip install numpy pandas scipy requests pyarrow MetaTrader5
```
*(Catatan: skrip probe MT5 `02_audit_mt5_readonly.py` & `01_mt5_specs_and_probe.py` hanya membaca metadata/tick/OHLC jika terminal MT5 aktif; seluruh analisis inti berjalan 100% offline dari file CSV/GZ tersimpan. Khusus Fase 6 & 7B inferensi ulang GPU membutuhkan Ollama lokal `http://localhost:11434` dengan model `hfm-trader:3b`, namun seluruh analisis ulang hasil checkpoint berjalan 100% offline dalam hitungan detik.)*

### 1. Reproduksi Fase 1 (Data & Kunci Holdout)
```powershell
$PY = "d:\trading + github\riset\.venv\Scripts\python.exe"
& $PY "d:\trading + github\riset\fase1_data\01_audit_local_data.py"
& $PY "d:\trading + github\riset\fase1_data\01b_audit_anomalies_and_10yrl.py"
& $PY "d:\trading + github\riset\fase1_data\01c_audit_trade_timestamps.py"
& $PY "d:\trading + github\riset\fase1_data\03c_macro_ground_truth.py"
& $PY "d:\trading + github\riset\fase1_data\03d_macro_edge_cases.py"
& $PY "d:\trading + github\riset\fase1_data\04_create_holdout_lock.py"
& $PY "d:\trading + github\riset\fase1_data\05d_atomic_clock_proof.py"
& $PY "d:\trading + github\riset\fase1_data\06_build_percobaan_and_verify.py"
```

### 2. Reproduksi Fase 2 (Biaya, Spread, & Simulasi Order)
```powershell
& $PY "d:\trading + github\riset\fase2_eksekusi\03_measure_spreads_and_news.py"
& $PY "d:\trading + github\riset\fase2_eksekusi\04_build_cost_scenarios_and_breakeven.py"
& $PY "d:\trading + github\riset\fase2_eksekusi\05_order_types_and_tactics_sim.py"
```

### 3. Reproduksi Fase 3 (Bongkar Sinyal Sekarang & Benchmark MC)
```powershell
& $PY "d:\trading + github\riset\fase3_sinyal\sim_core.py"
& $PY "d:\trading + github\riset\fase3_sinyal\01_raw_returns_and_components.py"
& $PY "d:\trading + github\riset\fase3_sinyal\02_sltp_tactics_and_mc.py"
& $PY "d:\trading + github\riset\fase3_sinyal\03_audit_trade_outcomes.py"
& $PY "d:\trading + github\riset\fase3_sinyal\04_verify_and_build_percobaan.py"
```

### 4. Reproduksi Fase 4 (Verifikasi 79 Sitasi Literatur)
```powershell
& $PY "d:\trading + github\riset\fase4_literatur\verify_citations.py"
```

### 5. Reproduksi Fase 5 (12 Strategi Pra-Registrasi, Walk-Forward, DSR, PBO, Exit, & Stres)
```powershell
& $PY "d:\trading + github\riset\fase5_strategi\engine_f5.py"
& $PY "d:\trading + github\riset\fase5_strategi\01_walkforward_pbo_dsr.py"
& $PY "d:\trading + github\riset\fase5_strategi\02_robustness_exits_and_freeze.py"
```

### 6. Reproduksi Fase 6 (Audit Kontaminasi AI, Power `scorecard.py`, & Analisis Ablasi)
```powershell
& $PY "d:\trading + github\riset\fase6_ai\01_audit_contamination.py"
& $PY "d:\trading + github\riset\fase6_ai\02_scorecard_power_analysis.py"
& $PY "d:\trading + github\riset\fase6_ai\04_analyze_and_export.py"
& $PY "d:\trading + github\riset\fase6_ai\05_phase7_frozen_ai_eval.py" --dry-run-verify-lock
# (Opsional bila ingin mengulang panggilan GPU Ollama ~115 menit di RTX 3050:)
# & $PY "d:\trading + github\riset\fase6_ai\03_eval_ollama_harness.py"
```

### 7. Reproduksi Fase 7 (Ujian Akhir *One-Shot* 7A Kuantitatif & 7B AI Bersih)
```powershell
# Fase 7A — Kuantitatif (6 sistem beku + 10.000 simulasi risiko, ~2 menit):
& $PY "d:\trading + github\riset\fase7_ujian_akhir\run_fase7a_holdout_oneshot.py"
# Fase 7B — Analisis ulang pasca-eksekusi dari checkpoint bersih (offline, ~5 detik):
& $PY "d:\trading + github\riset\fase7_ujian_akhir\ai_clean\analyze_fase7b_clean.py"
# (Hanya jika ingin mengulang panggilan GPU Ollama ~33 menit pada 30 momen bersih:)
# & $PY "d:\trading + github\riset\fase7_ujian_akhir\ai_clean\run_fase7b_oneshot_observer.py"
```

### 8. Reproduksi Fase 8 (Seluruh Replikasi Independen & Audit Integritas Master)
```powershell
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

---

## KETERBATASAN & RISIKO PENELITIAN

1. **Panjang Jendela Bersih AI (`75,26` hari):** Karena `hfm-trader:3b` dilatih hingga `2026-09-22T18:20Z`, evaluasi bersih Fase 7B hanya memiliki `30` rapat non-overlapping (`n < 200`), sehingga klaim profitabilitas AI secara formal berstatus **`BELUM DIKETAHUI` / `BELUM TERBUKTI`** (meski keempat cacat strukturalnya dan kerusakan `scorecard.py` terkonfirmasi telak pada data bersih).
2. **Satu Rezim Holdout 6 Bulan:** Blok holdout `2026-06..2026-12` adalah *bear market* volatil (`-11,96%`). Strategi berfrekuensi rendah (`STRAT_08` `n=55`, `STRAT_04` `n=50`) berstatus formal `BELUM DIKETAHUI` (`n<200`), meski `STRAT_08` sudah terbukti kolaps berat (`-0,526R`).
3. **Ketiadaan Data Tick L2 / Order Book & Akun Raw:** Riset ini membuktikan tidak adanya edge OHLC M5 pada akun **HFM Premium** (`60–65 pts` RT). Riset ini **tidak** menguji akun institusional/futures COMEX berbiaya `< 5 pts` RT atau strategi berbasis *Order Flow Imbalance* (LOB L2) maupun timeframe harian/mingguan lintas aset.
4. **Indeks Artefak Utama:** [`riset/percobaan.csv`](percobaan.csv) (`116` baris), [`riset/sumber.md`](sumber.md) (`79` sumber), [`riset/PROGRESS.md`](PROGRESS.md), dan [`riset/fase8_bantahan/LAPORAN_FASE8_BANTAHAN.md`](fase8_bantahan/LAPORAN_FASE8_BANTAHAN.md).
