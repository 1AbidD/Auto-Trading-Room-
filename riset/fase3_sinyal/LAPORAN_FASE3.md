# LAPORAN FASE 3 — BONGKAR SINYAL SEKARANG (`run_desk_quant`, `market.snapshot`, `tactics_rl`)

**Agen:** `kuant` (Fase 3) | **Tanggal Audit:** 2026-12-29 UTC  
**Dataset Pra-Holdout yang Diuji (100% Bebas Holdout):**
1. **Primer — HFM M5 (`XAUUSD_M5.csv`):** `54.277` bar tertutup (`2025-08-28T10:50:00Z` s.d. `2026-06-05T20:55:00Z`; bar terakhir forming dibuang sesuai Fase 1; konversi `Europe/Athens -> UTC`; SHA256 terverifikasi `9810a0f4...`; `54.076` bar pasca-warmup 200 bar).
2. **Panjang — HistData 6,41 Tahun (`XAUUSD_M5_histdata_2020_202605_utc.csv.gz`):** `445.166` bar True UTC (`2020-01-01T23:00:00Z` s.d. `2026-06-01T03:55:00Z`; `444.965` bar pasca-warmup) + uji sensitivitas **tanpa periode dropout Feb–Jul 2023**, **tanpa seluruh tahun 2023**, dan **biaya proporsional ATR**.

**Kepatuhan Aturan Keras & Verifikasi Fungsi Asli Repo:**
- **Isolasi Holdout 100%:** Seluruh skrip memverifikasi keras `assert max_utc < 2026-06-07T00:00:00+00:00` terhadap [holdout_lock.json](file:///d:/trading%20+%20github/riset/fase1_data/holdout_lock.json). Zero perubahan file repo (`git status` hanya `riset/`); zero akses ke `.env`, `config.json`, `state.db`, atau `order_send`.
- **Fungsi Asli Repo (Bukan Tulis Ulang):** Seluruh indikator, sinyal, dan rencana taktik mengimpor langsung `desk.market`, `desk.agents.run_desk_quant`, dan `desk.tactics_rl.build_tactical_plan` dari `hfm_trading_bot/agent_desk`. Verifikasi paritas bit-for-bit pada **500 bar sampel acak per dataset** membuktikan **`0` mismatch** terhadap `desk.market.snapshot(df.iloc[:t+1])`, **`0` beda aksi** terhadap jendela live 399-bar (`max_ind_diff_399 = 0.0`), dan **`0/200` mismatch** terhadap `desk.tactics_rl.build_tactical_plan()` ([sim_core.py](file:///d:/trading%20+%20github/riset/fase3_sinyal/sim_core.py)).
- **Aturan Eksekusi Konservatif:** Hanya candle tertutup `<= t`, entry di `open[t+1]`, SL menang jika SL & TP tersentuh di candle yang sama, eksekusi BID/ASK sesuai HFM Cl. 4.1(a), penghapusan TP saat gap sesuai Cl. 4.1(e), swap rollover `00:00 Europe/Athens` (3x Rabu), `0` fake-win SL (`assert`), dan 3 skenario biaya [cost_scenarios.json](file:///d:/trading%20+%20github/riset/fase2_eksekusi/cost_scenarios.json).

---

## 1. Kesimpulan Eksekutif & Matriks Status Temuan

**Putusan Inti Fase 3: Sinyal `agents.run_desk_quant` pada XAUUSD M5 (`TERBANTAH`) TIDAK MEMILIKI KEUNGGULAN PREDIKTIF SAMA SEKALI.**

Ia menyala pada **71,6% dari seluruh candle M5** (hampir setiap 5 menit), mencatat **expectancy kotor (gross, biaya nol) negatif** di kedua dataset (`-0,0181 R` HFM; `-0,0149 R` HistData 6,41 th), **hancur setelah biaya eksekusi HFM** (`-0,1117 R` HFM `buruk`; `-0,3505 R` HistData nominal / `-0,0983 R` HistData proporsional-ATR `buruk`), **tidak dapat dibedakan dari noise acak** pada uji Monte Carlo penjaga overlap & autokorelasi (*Circular Shift* & *Daily-Block Sign-Flip*: HFM `p_2s = 0,78–0,88`; HistData `p_2s = 0,29–0,52`; Live MC HFM `p_2s = 0,96–0,99`), **kalah dari Always BUY**, **kalah dari sinyalnya sendiri yang dibalik**, dan **gagal di 0/5 sesi, 0/7 tahun, 0/4 rezim tren/ranging, 0/4 kuartil volatilitas, serta 0/5 taktik `tactics_rl`**. Bahkan apabila seluruh cacat kodenya (veto *dead code*, jebakan short `RSI > 76`, asimetri `3/5 vs 4/5`) diperbaiki, kinerjanya tetap **`~0 R` kotor dan `-0,105 R` hingga `-0,349 R` di skenario `buruk`**.

| ID | Klaim / Hipotesis yang Diuji | n Sampel | Temuan Utama (Terukur) | CI 95% (Blok Harian) | Status | Script |
|---|---|---:|---|---|---|---|
| `F3-01` | Veto risiko `run_desk_quant` (`atr_pct>3.5 \| rsi>73` pada BUY) aktif melindungi entry M5 | 499.041 bar | **`0` kali aktif (0,000%)** di HFM (`0/54.076`) & HistData (`0/444.965`). Max `atr_pct` 6,41 th = `1,21%`; `rsi>73` mustahil karena BUY mensyaratkan `rsi<72` | `[0,0, 0,0]` | **`TERBANTAH`** (100% *dead code*) | `01_raw_returns_and_components.py` |
| `F3-02` | Sinyal `run_desk_quant` memprediksi arah mentah (tanpa SL/TP) pada horizon 1–48 bar (HFM) | 38.713 | Gross `h=1..48`: `-0,002$` s.d. `+0,799$` (`p_HAC = 0,23..0,94`, kalah dari Always BUY `+0,814$`); `buruk`: `-0,636$` (`h=1`), `-0,532$` (`h=12`), `+0,093$` (`h=48`, CI lintas 0) | `h=12 buruk: [-0,993, -0,016]$` | **`TERBANTAH`** | `01_raw_returns_and_components.py` |
| `F3-03` | Sinyal `run_desk_quant` memprediksi arah mentah (tanpa SL/TP) 6,41 th (HistData) | 318.329 | Gross `h=1..48`: `-0,004$` s.d. `+0,165$` (`p_HAC = 0,08..0,97`, setengah dari Always BUY `+0,324$`); `buruk`: `-0,638$` s.d. `-0,544$` (ketat `< 0` di semua 6 horizon) | `h=12 buruk: [-0,718, -0,575]$` | **`TERBANTAH`** | `01_raw_returns_and_components.py` |
| `F3-04`..`08` | Masing-masing dari 5 komponen (`SMA20`, `SMA50`, `SMA200`, `MACD_hist`, `RSI14`) menghasilkan expectancy R positif di `buruk` | 44.217–444.887 | **0/5 komponen** positif di `normal`, `buruk`, maupun `sangat_buruk` pada kedua dataset (HFM `buruk`: `-0,081 R` s.d. `-0,120 R`; HistData: `-0,340 R` s.d. `-0,354 R`) | HFM `[-0,170, -0,040]` | **`TERBANTAH`** | `01_raw_returns_and_components.py` |
| `F3-09` | Override short `RSI > 76` saat uptrend (`bull_pts >= 4`) adalah sumber edge reversal | 902 (HFM) / 5.750 (6,4 th) | **Jebakan terburuk:** `91,4%–92,3%` pemicu `RSI>76` menembak short di puncak uptrend penuh; HFM `raw12 = -6,30 bp`, `buruk = -0,1648 R`; HistData `gross = -0,0573 R`, `buruk = -0,2869 R` | HFM `[-0,308, -0,007]` | **`TERBANTAH`** (jebakan *anti-trend*) | `01_raw_returns_and_components.py` |
| `F3-10` | Memperbaiki asimetri (`BUY>=4` vs `SELL>=4` & hapus `RSI>76`) menjadikan sinyal profitabel | 28.597 / 234.721 | Hanya mengurangi rugi tipis: HFM `buruk` `-0,1117 -> -0,1047 R` (`gross -0,0083 R`); HistData `-0,3505 -> -0,3486 R` (`gross -0,0080 R`). Sinyal dasar tetap tanpa alpha | HFM `[-0,156, -0,051]` | **`TERBANTAH`** | `01_raw_returns_and_components.py` |
| `F3-11`..`12` | Sinyal `run_desk_quant` SL/TP `1,5x ATR / 2,0R` positif pasca-biaya `buruk` | 38.713 / 318.329 | HFM: `gross -0,0181 R`, `normal -0,0800 R`, **`buruk -0,1117 R` (`PF 0,846`)**, `sgt_buruk -0,1737 R`. HistData: `gross -0,0149 R`, **`buruk -0,3505 R` (`PF 0,581`)** | HFM `[-0,159, -0,063]`; 6,4 th `[-0,366, -0,336]` | **`TERBANTAH`** | `02_sltp_tactics_and_mc.py` |
| `F3-13` | Kegagalan HistData tetap konstan tanpa dropout Feb–Jul 2023 & dengan biaya proporsional ATR | 299.579 / 318.329 | Ex Feb–Jul 2023: `gross -0,0090 R`, `buruk -0,3426 R`; Ex semua 2023: `buruk -0,3271 R`; **Biaya proporsional `13,32% ATR` (tanpa swap): `-0,0983 R` (negatif di 7/7 tahun!)** | `[-0,114, -0,081]` (prop.) | **`TERBUKTI`** (tahan sensitivitas) | `04_verify_and_build_percobaan.py` |
| `F3-14` | Router asli `tactics_rl.build_tactical_plan` memperbaiki sinyal menjadi positif di `buruk` | 27.688 / 54.649 filled | HFM: `[-0,1246, -0,0906] R` (SL-first..IVT, fill `71,5%`); HistData: `[-0,3359, -0,2992] R`. **2 dari 6 taktik (`MARKET_RANGE_SCALP`, `STOP_BREAKOUT`) terpilih `0` kali (`0,0%`)!** | HFM `[-0,143, -0,034]` (IVT) | **`TERBANTAH`** | `02_sltp_tactics_and_mc.py` |
| `F3-15` | Batasan live (1 pos, maks 5/hari, jeda 15m/30m, halt 3%) menjadikan sinyal positif di `buruk` | 761 (HFM) / 5.897 (6,4 th) | HFM fixed: **`-0,0716 R`** (total `-54,5 R`, DD `57,0 R`); Router: `[-0,0813, -0,0652] R`. HistData fixed: **`-0,3792 R`** (total `-2.236 R`, streak rugi `36`) | HFM `[-0,174, +0,031]`; 6,4 th `[-0,415, -0,345]` | **`TERBANTAH`** | `02_sltp_tactics_and_mc.py` |
| `F3-16` | Sinyal mengalahkan entry acak Monte Carlo (`B>=1.000`, penjaga overlap/autokorelasi & live jam-UTC) | 38.713 / 318.329 | HFM CircShift `43,9%` (`p_2s=0,879`), SignFlip `41,2%` (`p_2s=0,825`), live `49,5%` (`p_2s=0,991`); HistData CircShift gross `21,1%` (`p_2s=0,422`), buruk `25,8%` (`p_2s=0,517`) — **indistinguishable dari noise acak** | HFM CircShift p5–p95 `[-0,138, -0,078]` | **`TERBANTAH`** | `02_sltp_tactics_and_mc.py` |
| `F3-17`..`18` | Sinyal dibalik (`BUY<->SELL`) menghasilkan alpha bersih, atau quant mengalahkan Always BUY | 38.713 / 318.329 | Sinyal dibalik sedikit membaik (+0,012R) namun tetap `~0R` gross (`-0,0057 / -0,0018 R`) & negatif di `buruk` (`-0,1027 / -0,3383 R`). Quant juga kalah dari Always BUY di kedua dataset | HFM inv `[-0,140, -0,067]` | **`TERBANTAH`** | `02_sltp_tactics_and_mc.py` |
| `F3-19` | Ada segmen sesi, tahun, rezim tren/ranging, atau kuartil volatilitas yang terbukti positif di `buruk` | 318.329 | **0/5 sesi, 0/7 tahun, 0/4 rezim, 0/4 kuartil vol** bernilai positif di `buruk` pada kedua dataset | HFM terbaik Asia `[-0,108, +0,031]` | **`TERBANTAH`** | `02_sltp_tactics_and_mc.py` |
| `F3-20` | `trade_outcomes.csv` mencerminkan kinerja positif `run_desk_quant` M5 `agent_desk` | 456 (100% holdout) | **`0` baris dari `run_desk_quant`!** `434` baris dari bot legacy `core/main_loop.py` (`15` strategi, `100%` AI_ML = fallback heuristik, maks `19` posisi serentak): WR semu `54,38%` tapi **`mean_R = -0,0896 R`, `PF = 0,767`, `-Rp 4,32M`**! | `[-0,1835, -0,0004]` | **`TERBANTAH`** | `03_audit_trade_outcomes.py` |

---

## 2. Bedah Anatomi & Dekomposisi Komponen `run_desk_quant` (Tugas 1 & 2)

### 2.1 Frekuensi Sinyal, Asimetri BUY/SELL, dan Bukti Empiris 100% *Dead Code* pada Veto

Fungsi asli `desk.agents.run_desk_quant` (`agents.py:426-469`) menetapkan aturan asimetris warisan saham harian *long-only*:
- `BUY`: `bull_pts >= 4 and rsi14 < 72`
- `SELL`: `bear_pts >= 3 or rsi14 > 76`
- Veto risiko: `downgrade_to_hold` hanya jika `trader_action == "BUY" and (atr_pct > 3.5 or rsi14 > 73)`.

Hasil eksekusi langsung pada **499.041 bar tertutup pra-holdout** membongkar 3 patologi struktural:

| Metrik Diagnostik `run_desk_quant` | HFM M5 (`54.076` bar) | HistData 6,41 Th (`444.965` bar) | Diagnosis Kuantitatif |
|---|---:|---:|---|
| Sinyal `BUY` | `19.534` (`36,12%`) | `154.941` (`34,82%`) | — |
| Sinyal `SELL` | `19.179` (`35,47%`) | `163.388` (`36,72%`) | Meski emas naik >3x lipat (2020–2026), `SELL` **lebih banyak** daripada `BUY` (`rasio 1,055`) karena ambang longgar `bear_pts >= 3` + `RSI > 76`! |
| `HOLD` | `15.363` (`28,41%`) | `126.636` (`28,46%`) | Sinyal aktif **`71,59%` / `71,54%`** dari seluruh waktu pasar (over-trading masif) |
| `SELL` murni dari `RSI > 76` (tanpa `bear >= 3`) | `982` (`5,12%` SELL) | `6.217` (`3,80%` SELL) | `902` (HFM, **`91,4%`**) & `5.750` (HistData, **`92,3%`**) terjadi saat `bull_pts >= 4` (melawan uptrend penuh!) |
| **Jumlah `BUY` di-veto oleh `extreme_vol`** | **`0` (`0,000%`)** | **`0` (`0,000%`)** | **100% *DEAD CODE*!** |
| Bar dengan `atr_pct > 3.5%` (max teramati) | **`0`** (`max = 1,170%`, med `0,110%`) | **`0`** (`max = 1,210%`, med `0,068%`) | Ambang `3,5%` adalah skala harian (D1), 3x lebih tinggi dari puncak volatilitas M5 6,41 tahun |
| Bar dengan `trader_action == BUY` & `rsi14 > 73` | **`0`** | **`0`** | **Secara matematis mustahil:** `BUY` sudah mensyaratkan `rsi14 < 72`! |

### 2.2 Dekomposisi Masing-Masing Komponen & Ablasi Aturan

Setiap komponen `market.snapshot` + `run_desk_quant` diuji sendiri-sendiri dan dalam kombinasi ablasi menggunakan SL/TP standar sistem (`1,5x ATR / 2,0R`, entry `open[t+1]`, SL-first, `MAX_HOLD=288`) serta return mentah 12 bar (1 jam):

| Komponen / Aturan Ablasi | HFM `n` | HFM `raw12` Gross (bp) | HFM Gross `E[R]` (WR%) | HFM `buruk` `E[R]` [CI95] | HistData `n` | HistData Gross `E[R]` | HistData `buruk` `E[R]` [CI95] |
|---|---:|---:|---:|---:|---:|---:|---:|
| `C1: Close vs SMA20` | 54.039 | +0,25 | -0,0161 (33,1%) | **-0,1118** `[-0,149, -0,075]` | 443.972 | -0,0151 | **-0,3529** `[-0,367, -0,340]` |
| `C2: SMA20 vs SMA50` | 54.049 | +0,84 | +0,0150 (34,2%) | **-0,0814** `[-0,121, -0,040]` | 444.005 | -0,0003 | **-0,3403** `[-0,354, -0,327]` |
| `C3: Close vs SMA200` | 54.064 | +0,82 | -0,0016 (33,6%) | **-0,0959** `[-0,147, -0,046]` | 444.687 | -0,0092 | **-0,3474** `[-0,364, -0,332]` |
| `C4: MACD Histogram` | 54.073 | -0,01 | -0,0150 (33,1%) | **-0,1108** `[-0,143, -0,082]` | 444.887 | -0,0183 | **-0,3536** `[-0,367, -0,339]` |
| `C5: RSI14 (aturan quant)` | 44.217 | -0,29 | -0,0195 (33,0%) | **-0,1198** `[-0,170, -0,068]` | 363.470 | -0,0068 | **-0,3539** `[-0,371, -0,337]` |
| `  └─ C5a: RSI 45..68 (BUY)` | 34.029 | +0,08 | -0,0237 (32,9%) | **-0,1280** `[-0,192, -0,064]` | 278.478 | +0,0082 | **-0,3562** `[-0,378, -0,337]` |
| `  └─ C5b: RSI < 40 (SELL)` | 8.973 | -0,97 | +0,0076 (33,9%) | **-0,0831** `[-0,168, -0,006]` | 77.233 | -0,0573 | **-0,3528** `[-0,381, -0,326]` |
| `  └─ C5d: RSI > 76 Override SELL` | 987 | **-5,70** | **-0,1180** (29,3%) | **-0,1754** `[-0,306, -0,027]` | 6.233 | **-0,0461** | **-0,2826** `[-0,336, -0,223]` |
| `  └─ C5e: RSI > 76 Uptrend Trap` | 902 | **-6,30** | **-0,1081** (29,6%) | **-0,1648** `[-0,308, -0,007]` | 5.750 | **-0,0573** | **-0,2869** `[-0,342, -0,232]` |
| **`Combo Asli: run_desk_quant`** | **38.713** | **+0,25** | **-0,0181 (33,1%)** | **-0,1117 `[-0,159, -0,063]`** | **318.329** | **-0,0149** | **-0,3505 `[-0,366, -0,336]`** |
| `Ablasi 1: Tanpa Override RSI>76` | 37.731 | +0,41 | -0,0155 (33,2%) | **-0,1100** `[-0,156, -0,058]` | 312.112 | -0,0143 | **-0,3518** `[-0,368, -0,336]` |
| `Ablasi 2: Simetris BUY>=4 & SELL>=4` | 28.597 | +0,68 | -0,0083 (33,4%) | **-0,1047** `[-0,156, -0,051]` | 234.721 | -0,0080 | **-0,3486** `[-0,366, -0,331]` |

**Bukti Ketidak-Monotonan Skor (`bull_pts` & `bear_pts` 0..5):**
Skor teknikal yang sah seharusnya menunjukkan kenaikan expectancy seiring skor naik (`0 -> 5`). Fakta empiris menunjukkan **tidak ada hubungan monoton** — bahkan **terbalik pada sisi SELL**:
- **HFM `bull_pts` sebagai BUY (gross):** `0: -0,027 R`, `1: -0,021 R`, **`2: +0,042 R`** (tertinggi justru skor rendah!), `3: -0,019 R`, `4: +0,014 R`, **`5: -0,023 R`** (`buruk: -0,1322 R` — skor sempurna 5/5 justru terburuk!).
- **HistData 6,41 th `bull_pts` sebagai BUY (gross):** `0: +0,011 R`, **`1: +0,029 R`**, `2: +0,004 R`, `3: +0,003 R`, `4: +0,016 R`, `5: +0,004 R` (nol diskriminasi).
- **HistData 6,41 th `bear_pts` sebagai SELL (gross):** `0: -0,019 R`, `1: -0,026 R`, `2: -0,024 R`, `3: -0,031 R`, **`4: -0,046 R`**, **`5: -0,046 R`** — makin "kuat" skor bearish, makin dalam kerugiannya (khas sinyal tren terlambat di M5 yang menjual setelah harga sudah jatuh!).

---

## 3. Arah Harga Mentah (Tanpa SL/TP) pada Horizon `1, 3, 6, 12, 24, 48` Candle (Tugas 3)

Diukur murni dari `open[t+1]` ke `close[t+h]` tanpa SL/TP, menggunakan **Newey-West HAC** (lag `max(h, 12)`) dan **block bootstrap 95% CI harian** (`B=1.000`) untuk mengoreksi autokorelasi overlap antar-bar. Catatan satuan XAUUSD: `1 USD/oz = 10 pips = 100 points HFM`.

### 3.1 Dataset Primer — HFM M5 Pra-Holdout (`54.277` bar)

| Sinyal | Horizon (`h`) | `n` | Gross Hit% | Gross Mean ($ / bp) | Gross Med ($) | `t_HAC` (`p`) | `normal` ($) | **`buruk` Mean ($ / bp)** | **`buruk` CI95 ($)** | `sgt_buruk` ($) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`quant_ALL`** | **1** (5m) | 38.713 | 48,49% | -0,0021 (-0,00) | -0,080 | -0,08 (0,937) | -0,4103 | **-0,6363 (-1,45)** | `[-0,685, -0,584]` | -1,0947 |
| | **3** (15m) | 38.713 | 48,53% | +0,0490 (+0,11) | -0,170 | +0,68 (0,499) | -0,3616 | **-0,5876 (-1,34)** | `[-0,713, -0,443]` | -1,0461 |
| | **6** (30m) | 38.713 | 48,45% | +0,0768 (+0,16) | -0,250 | +0,59 (0,557) | -0,3373 | **-0,5634 (-1,29)** | `[-0,805, -0,294]` | -1,0218 |
| | **12** (1j) | 38.709 | 48,15% | +0,1171 (+0,25) | -0,420 | +0,54 (0,590) | -0,3064 | **-0,5323 (-1,23)** | `[-0,993, -0,016]` | -0,9906 |
| | **24** (2j) | 38.697 | 48,30% | +0,2937 (+0,57) | -0,560 | +0,80 (0,421) | -0,1496 | **-0,3753 (-0,95)** | `[-1,162, +0,445]` | -0,8336 |
| | **48** (4j) | 38.685 | 49,55% | +0,7994 (+1,71) | -0,240 | +1,20 (0,231) | +0,3190 | **+0,0933 (+0,10)** | `[-1,226, +1,697]` | -0,3650 |
| `quant_BUY` | 12 / 48 | 19.534 | 50,7 / 53,2% | +0,400 / +1,593 | +0,155 / +1,520 | +1,40 / +1,43 | -0,039 / +1,041 | -0,264 / +0,816 | `[-1,599, +3,211]` (h48) | -0,721 / +0,358 |
| `quant_SELL` | 12 / 48 | 19.175 | **45,5 / 45,8%** | **-0,171 / -0,010** | **-1,130 / -2,150** | -0,45 / -0,01 | -0,579 / -0,418 | **-0,806 / -0,644** | `[-3,300, +2,010]` (h48) | -1,265 / -1,103 |
| `always_BUY` | 12 / 48 | 54.065 | 52,6 / 53,6% | +0,203 / **+0,814** | +0,570 / +1,750 | +0,92 / +0,95 | -0,243 / +0,247 | -0,469 / +0,021 | `[-2,135, +2,090]` (h48) | -0,928 / -0,438 |
| `inverted_ALL` | 12 / 48 | 38.709 | 51,8 / 50,4% | -0,117 / -0,799 | +0,420 / +0,240 | -0,54 / -1,20 | -0,546 / -1,289 | -0,772 / -1,515 | `[-3,109, -0,194]` (h48) | -1,231 / -1,974 |

### 3.2 Dataset Panjang — HistData 6,41 Tahun Pra-Holdout (`445.166` bar)

| Sinyal | Horizon (`h`) | `n` | Gross Hit% | Gross Mean ($ / bp) | Gross Med ($) | `t_HAC` (`p`) | `normal` ($) | **`buruk` Mean ($ / bp)** | **`buruk` CI95 ($)** | `sgt_buruk` ($) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`quant_ALL`** | **1** (5m) | 318.329 | 48,74% | -0,0038 (-0,02) | -0,020 | -0,97 (0,331) | -0,4119 | **-0,6380 (-2,99)** | `[-0,645, -0,631]` | -1,0966 |
| | **3** (15m) | 318.327 | 48,48% | +0,0004 (-0,02) | -0,043 | +0,04 (0,967) | -0,4108 | **-0,6369 (-2,99)** | `[-0,657, -0,616]` | -1,0956 |
| | **6** (30m) | 318.324 | 48,40% | +0,0010 (-0,03) | -0,070 | +0,05 (0,959) | -0,4146 | **-0,6408 (-3,03)** | `[-0,678, -0,602]` | -1,0994 |
| | **12** (1j) | 318.318 | 48,17% | +0,0040 (-0,05) | -0,117 | +0,13 (0,899) | -0,4213 | **-0,6475 (-3,09)** | `[-0,718, -0,575]` | -1,1061 |
| | **24** (2j) | 318.306 | 48,35% | +0,0585 (+0,10) | -0,150 | +1,09 (0,277) | -0,3867 | **-0,6128 (-3,04)** | `[-0,731, -0,489]` | -1,0716 |
| | **48** (4j) | 318.283 | 48,96% | +0,1654 (+0,37) | -0,140 | +1,73 (0,083) | -0,3173 | **-0,5436 (-2,94)** | `[-0,748, -0,329]` | -1,0027 |
| `quant_BUY` | 12 / 48 | 154.941 | 49,9 / 51,2% | +0,110 / +0,530 | -0,007 / +0,177 | +2,52 / +3,18 | -0,333 / -0,031 | -0,559 / -0,257 | `[-0,628, +0,107]` (h48) | -1,018 / -0,716 |
| `quant_SELL` | 12 / 48 | 163.377 | **46,6 / 46,8%** | **-0,096 / -0,181** | **-0,224 / -0,435** | -1,84 / -1,07 | -0,505 / -0,589 | **-0,731 / -0,815** | `[-1,178, -0,446]` (h48) | -1,190 / -1,275 |
| `always_BUY` | 12 / 48 | 444.954 | 51,4 / 52,1% | +0,080 / **+0,324** | +0,090 / +0,290 | +2,51 / **+2,61** | -0,366 / -0,246 | -0,593 / -0,473 | `[-0,772, -0,160]` (h48) | -1,053 / -0,933 |
| `always_SELL` | 12 / 48 | 444.954 | 48,5 / 47,9% | -0,080 / -0,324 | -0,090 / -0,290 | -2,51 / -2,61 | -0,489 / -0,732 | -0,716 / -0,959 | `[-1,273, -0,661]` (h48) | -1,176 / -1,419 |

**Temuan Kunci Arah Mentah:**
1. **Hit rate arah kotor `quant_ALL` di bawah 50% (`48,15%–49,55%`) pada SELURUH 6 horizon di KEDUA dataset!** Median return kotor juga **negatif** pada seluruh 6 horizon di kedua dataset (`-$0,08` s.d. `-$0,56` di HFM; `-$0,02` s.d. `-$0,15` di HistData).
2. Satu-satunya titik di mana mean `quant_ALL` tampak sedikit positif (`+$0,799` di HFM `h=48`, `+$0,165` di HistData `h=48`) adalah **ilusi drift pasar bull emas**, terbukti karena: (a) secara HAC tidak signifikan (`p = 0,231` HFM; `p = 0,083` HistData), (b) **`Always BUY` polos menghasilkan `+$0,814` (HFM) dan `+$0,324` (HistData, 2x lebih besar dari `quant_ALL`!)**, dan (c) `quant_SELL` negatif di semua 6 horizon dengan median `-$2,15` di HFM `h=48`!

---

## 4. Pecah Kinerja SL/TP (`1,5x ATR / 2,0R`), Taktik `tactics_rl`, & Simulasi Live (Tugas 4)

Baseline SL/TP (`SL = 1,5x ATR14`, `TP = 2,0R`, `MAX_HOLD = 288` bar = 24 jam) mengikuti proposal default `agents.py:249` & `config.py:55`. Uji sensitivitas terhadap batas waktu `scorecard.py` (`HORIZON_BARS = 48` bar) menghasilkan kesimpulan identik: HFM `gross -0,0178 R` / `buruk -0,1104 R [-0,157, -0,065]`; HistData `gross -0,0156 R` / `buruk -0,3476 R [-0,362, -0,333]`.

### 4.1 Per Sesi (True UTC — Sadar DST Sesuai Fase 2)

| Sesi (DST-Aware True UTC) | HFM `n` | HFM Gross `E[R]` | HFM `normal` | **HFM `buruk` `E[R]` [CI95]** | HFM `sgt_buruk` | HistData `n` | HistData Gross | **HistData `buruk` [CI95]** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `asia_session` | 14.259 | +0,0628 | -0,0005 | **-0,0365** `[-0,108, +0,031]` | -0,1103 | 119.246 | +0,0075 | **-0,4062** `[-0,430, -0,384]` |
| `london_core` | 8.395 | **-0,1295** | -0,1879 | **-0,2175** `[-0,307, -0,129]` | -0,2747 | 70.612 | -0,0120 | **-0,2904** `[-0,318, -0,259]` |
| `london_ny_overlap` | 8.055 | +0,0187 | -0,0268 | **-0,0499** `[-0,130, +0,027]` | -0,0935 | 63.976 | -0,0013 | **-0,1969** `[-0,227, -0,168]` |
| `ny_afternoon` | 6.846 | -0,0767 | -0,1533 | **-0,1842** `[-0,302, -0,071]` | -0,2458 | 55.108 | -0,0599 | **-0,4214** `[-0,457, -0,389]` |
| `rollover_dead` | 1.158 | -0,1164 | -0,2150 | **-0,2714** `[-0,410, -0,121]` | -0,3540 | 9.387 | **-0,1512** | **-0,7256** `[-0,771, -0,678]` |

**0/5 sesi positif di `buruk` pada kedua dataset.** Di HistData 6,41 tahun, `asia_session` gross hanyalah `+0,0075 R` (membuktikan `+0,0628 R` gross HFM 9 bulan adalah kebetulan rezim, bukan keunggulan struktural). `rollover_dead` adalah penghancur modal ekstrem (`-0,27 R` HFM, `-0,73 R` HistData).

### 4.2 Per Tahun (`2020..2026`) & Uji Sensitivitas Dropout 2023 + Biaya Proporsional ATR

*Catatan Transparansi Skala Harga 2020–2026:* Pada HistData `2020–2024`, harga emas berada di `$1.775–$2.381` dengan median `ATR14 = $1,01–$1,48` (vs `$4,94` di HFM 2025–2026). Menerapkan langsung spread nominal HFM 2026 (`$0,625`) ke 2020–2024 memperbesar cost drag menjadi `~0,35–0,45 R`. Oleh karena itu, kolom kanan juga menyertakan **uji sensitivitas proporsional-ATR (`13,32% ATR14` RT, swap nol)** agar setiap tahun dinilai dengan beban biaya relatif setara HFM 2026!

| Dataset & Tahun | `n` Sinyal | Med Close / ATR14 ($) | Gross `E[R]` (WR%) | `normal` `E[R]` | **`buruk` Nominal `E[R]` [CI95]** | `sgt_buruk` | **Sensitivitas `buruk` Prop-ATR `13,3%` [CI95]** |
|---|---:|---:|---:|---:|---:|---:|---:|
| **HFM `2025`** (Agu–Des) | 17.097 | — | -0,0144 (33,0%) | -0,0906 | **-0,1318** `[-0,202, -0,067]` | -0,2093 | — |
| **HFM `2026`** (Jan–Jun) | 21.616 | — | -0,0211 (33,1%) | -0,0717 | **-0,0959** `[-0,167, -0,030]` | -0,1456 | — |
| **HistData `2020`** | 50.793 | $1.775 / $1,42 | -0,0594 (31,7%) | -0,2911 | **-0,4024** `[-0,440, -0,363]` | -0,6330 | **-0,1468** `[-0,188, -0,107]` |
| **HistData `2021`** | 50.457 | $1.794 / $1,06 | +0,0032 (33,5%) | -0,3027 | **-0,4461** `[-0,485, -0,409]` | -0,7496 | **-0,0817** `[-0,122, -0,038]` |
| **HistData `2022`** | 50.805 | $1.804 / $1,16 | +0,0087 (33,8%) | -0,2573 | **-0,3904** `[-0,426, -0,351]` | -0,6573 | **-0,0764** `[-0,114, -0,045]` |
| **HistData `2023`** *(dropout Feb–Jul)* | 44.120 | $1.941 / $1,01 | -0,0497 (32,8%) | -0,3445 | **-0,4956** `[-0,533, -0,461]` | -0,8099 | **-0,1298** `[-0,173, -0,091]` |
| **HistData `2024`** | 50.824 | $2.381 / $1,48 | -0,0005 (33,5%) | -0,2205 | **-0,3281** `[-0,365, -0,289]` | -0,5457 | **-0,0843** `[-0,123, -0,048]` |
| **HistData `2025`** | 50.556 | $3.345 / $2,76 | +0,0053 (33,6%) | -0,1103 | **-0,1672** `[-0,206, -0,126]` | -0,2807 | **-0,0745** `[-0,112, -0,034]` |
| **HistData `2026`** (Jan–Mei) | 20.774 | $4.727 / $6,13 | -0,0189 (33,0%) | -0,0627 | **-0,0868** `[-0,152, -0,019]` | -0,1367 | **-0,0994** `[-0,164, -0,033]` |
| **HistData Total (6,41 th)** | **318.329** | — | **-0,0149** | **-0,2401** | **-0,3505 `[-0,366, -0,336]`** | **-0,5776** | **-0,0983 `[-0,114, -0,081]`** |
| **HistData ex Feb–Jul 2023** | 299.579 | — | -0,0090 | -0,2334 | **-0,3426** `[-0,360, -0,325]` | -0,5671 | — |
| **HistData ex Semua 2023** | 274.209 | — | -0,0093 | -0,2233 | **-0,3271** `[-0,345, -0,309]` | -0,5402 | — |

**Temuan Kunci Multi-Tahun:** Sinyal `run_desk_quant` **kalah ketat di 7 dari 7 tahun kalender (`2020..2026`)**, bahkan setelah biaya distandarkan proporsional ke `13,32% ATR` tanpa swap (`CI95` atas `< 0` di ketujuh tahun!). Membuang periode dropout Feb–Jul 2023 maupun seluruh tahun 2023 tidak mengubah kesimpulan sedikit pun (`gross -0,009 R`, `buruk -0,343 / -0,327 R`).

### 4.3 Per Rezim Tren vs Ranging, Kuartil Volatilitas, dan Arah (`BUY` vs `SELL`)

| Dimensi & Segmen | HFM `n` | HFM Gross | **HFM `buruk` [CI95]** | HistData `n` | HistData Gross | **HistData `buruk` [CI95]** |
|---|---:|---:|---:|---:|---:|---:|
| **Rezim ADX:** Trending (`ADX >= 25`) | 16.600 | -0,0143 | **-0,0970** `[-0,162, -0,034]` | 134.245 | -0,0127 | **-0,3090** `[-0,332, -0,287]` |
| **Rezim ADX:** Ranging (`ADX < 25`) | 22.113 | -0,0210 | **-0,1228** `[-0,182, -0,063]` | 184.084 | -0,0166 | **-0,3808** `[-0,400, -0,362]` |
| **Rezim SMA:** Stacked (`C>20>50>200` / rev) | 18.976 | +0,0239 | **-0,0706** `[-0,142, -0,004]` | 154.008 | -0,0067 | **-0,3308** `[-0,355, -0,309]` |
| **Rezim SMA:** Mixed / Chop | 19.737 | -0,0585 | **-0,1512** `[-0,207, -0,100]` | 164.321 | -0,0227 | **-0,3690** `[-0,387, -0,351]` |
| **Vol `ATR%` Q1 (Terendah)** | 9.712 | **-0,1037** | **-0,2607** `[-0,336, -0,187]` | 79.163 | -0,0273 | **-0,6369** `[-0,660, -0,614]` |
| **Vol `ATR%` Q2** | 9.673 | +0,0120 | **-0,0850** `[-0,164, -0,007]` | 79.150 | -0,0254 | **-0,3817** `[-0,404, -0,357]` |
| **Vol `ATR%` Q3** | 9.783 | +0,0114 | **-0,0620** `[-0,126, +0,004]` | 79.470 | +0,0026 | **-0,2435** `[-0,270, -0,219]` |
| **Vol `ATR%` Q4 (Tertinggi)** | 9.545 | +0,0082 | **-0,0381** `[-0,124, +0,046]` | 80.546 | -0,0097 | **-0,1440** `[-0,175, -0,114]` |
| **Arah: `BUY`** | 19.534 | -0,0162 | **-0,1171** `[-0,185, -0,048]` | 154.941 | +0,0113 | **-0,3454** `[-0,370, -0,322]` |
| **Arah: `SELL` (total)** | 19.179 | -0,0201 | **-0,1062** `[-0,178, -0,039]` | 163.388 | **-0,0399** | **-0,3553** `[-0,378, -0,334]` |
| `  └─ SELL (bear_pts >= 3 saja)` | 18.192 | -0,0147 | **-0,1024** `[-0,182, -0,028]` | 157.155 | -0,0396 | **-0,3582** `[-0,380, -0,336]` |
| `  └─ SELL (RSI > 76 override)` | 987 | **-0,1180** | **-0,1754** `[-0,306, -0,027]` | 6.233 | **-0,0461** | **-0,2826** `[-0,336, -0,223]` |

*(Kuartil `ATR14 USD` di HFM mengonfirmasi pola identik: `Q1 <= $3,54` menghasilkan `-0,2404 R`, `Q2 -0,0917 R`, `Q3 -0,0605 R`, `Q4 -0,0540 R` di `buruk`.)*

### 4.4 Evaluasi Taktik Asli `tactics_rl.build_tactical_plan`

Fungsi asli `desk.tactics_rl.build_tactical_plan` dijalankan langsung (`explore=False, store=None, max_spread_points=80.0`, paritas terverifikasi `0/200` mismatch) pada **seluruh `38.713` sinyal HFM** dan **`79.582` sinyal tersampel seragam (tiap bar ke-4) HistData** dengan model fill Fase 2. Untuk `STOP_BREAKOUT` & `OCO_BRACKET_2WAY`, ditampilkan **kedua batas** `[SL-first ketat, IVT-close]` sesuai standar Fase 8:

| Mode / Taktik `tactics_rl.build_tactical_plan` | HFM `n_sig` (Fill% `buruk`) | HFM Gross `E[R\|fill]` | **HFM `buruk` `E[R\|fill]` [CI95]** | HFM `sgt_buruk` | HistData `buruk` `E[R\|fill]` |
|---|---:|---:|---:|---:|---:|
| **Router Asli (IVT-close / SL-first ketat)** | 38.713 (71,5%) | +0,0040 | **`-0,0906` `[-0,143, -0,034]`** / **`-0,1246` `[-0,172, -0,071]`** | -0,1498 | **`-0,2992` / `-0,3359`** |
| `  └─ Dipilih: MARKET_SWING_RUNNER` | 14.636 (100%) | — | -0,0715 `[-0,149, +0,005]` | — | -0,2777 `[-0,309, -0,249]` |
| `  └─ Dipilih: LIMIT_PULLBACK` *(52,4% sinyal!)* | 20.290 (52,0%) | — | **-0,1304** `[-0,176, -0,082]` (`E[R\|sig] -0,068`) | — | **-0,3036** `[-0,326, -0,282]` |
| `  └─ Dipilih: OCO_BRACKET_2WAY` | 2.554 (97,8%) | — | **`[-0,4105, -0,0346]`** *(SL-first..IVT)* | — | **`[-0,7863, -0,4042]`** |
| `  └─ Dipilih: WAIT_BAD_TIMING` | 1.233 (0%) | — | *(dilewati)* | — | *(dilewati, `2.838` sig)* |
| `  └─ Dipilih: MARKET_RANGE_SCALP` | **`0` (0,0%)** | — | **TIDAK PERNAH TERPILIH (cold-start `PRIOR_BIAS` dead code!)** | — | **`0` (0,0%)** |
| `  └─ Dipilih: STOP_BREAKOUT` | **`0` (0,0%)** | — | **TIDAK PERNAH TERPILIH (cold-start `PRIOR_BIAS` dead code!)** | — | **`0` (0,0%)** |
| *Forced:* `MARKET_SWING_RUNNER` | 38.713 (100%) | +0,0053 | **-0,0695** `[-0,141, -0,001]` | -0,1218 | -0,2791 `[-0,300, -0,256]` |
| *Forced:* `MARKET_RANGE_SCALP` | 38.713 (100%) | -0,0221 | **-0,1325** `[-0,166, -0,098]` | -0,2032 | -0,3562 `[-0,369, -0,344]` |
| *Forced:* `LIMIT_PULLBACK` | 38.713 (63,9%) | -0,0394 | **-0,1394** `[-0,186, -0,095]` | -0,1948 | -0,3139 `[-0,331, -0,296]` |
| *Forced:* `STOP_BREAKOUT` *(SL-first..IVT)* | 38.713 (67,5%) | [-0,287, +0,009] | **`[-0,4711, -0,1419]`** | [-0,604, -0,253] | **`[-0,7821, -0,4135]`** |
| *Forced:* `OCO_BRACKET_2WAY` *(SL-first..IVT)* | 38.713 (90,2%) | [-0,309, +0,003] | **`[-0,4925, -0,1468]`** | [-0,627, -0,258] | **`[-0,7932, -0,4212]`** |

**Konfirmasi Empiris Audit A8:** Pada konfigurasi cold-start aktual (`explore=False`), **`LIMIT_PULLBACK` menyerap 52,4% sinyal** (hanya terisi 52% & merugi `-0,1304 R` akibat *adverse selection* Fase 2), sementara **`MARKET_RANGE_SCALP` dan `STOP_BREAKOUT` tidak pernah dipilih 1 kali pun dari 118.295 sinyal nyata** karena kalah tetap oleh `PRIOR_BIAS`!

### 4.5 Simulasi Sekuensial dengan Batasan Operasional Live Penuh

Menerapkan seluruh batas live secara kausal bar-per-bar: **maks 1 posisi aktif** (termasuk saat pending menunggu), **maks 5 entry/hari UTC**, **jeda rapat 15 menit**, **jeda pasca rugi 30 menit**, **spread <= 80 pts**, dan **batas rugi harian 3% (`-2,0 R` pada risiko 1,5%/trade)** (juga diuji tanpa halt 3%):

| Konfigurasi Simulasi Live | Dataset | Gross `E[R]` (`n`) | `normal` `E[R]` | **`buruk` `E[R]` [CI95] (`n`, WR%)** | Total R (`buruk`) | MaxDD / Streak (`buruk`) | `sgt_buruk` `E[R]` |
|---|---|---:|---:|---:|---:|---:|---:|
| **`quant` Fixed `1,5xATR/2R` (halt 3%)** | **HFM** | +0,0215 (862) | -0,0246 | **-0,0716 `[-0,174, +0,031]`** (761, 31,7%) | **-54,5 R** | 57,0 R / 15 | -0,1510 |
| `quant` Fixed `1,5xATR/2R` (tanpa halt) | HFM | +0,0510 (1.069) | -0,0126 | **-0,0624** `[-0,145, +0,027]` (1.069, 32,0%) | **-66,7 R** | 71,9 R / 20 | -0,1180 |
| **`quant` Router `tactics_rl` (IVT / SL-first)** | **HFM** | -0,003 / -0,019 | -0,042 / -0,061 | **`-0,0652` / `-0,0813`** `[-0,187, +0,025]` (711/702) | **-46,4 / -57,1 R** | 52,2–69,9 R / 18 | -0,066 / -0,087 |
| `Inverted (BUY<->SELL)` Fixed (halt 3%) | HFM | +0,0785 (879) | +0,0096 | **-0,0202** `[-0,129, +0,082]` (792, 33,5%) | -16,0 R | 62,7 R / 14 | -0,1075 |
| `Always BUY` Live (halt 3%) | HFM | +0,0498 (882) | +0,0147 | **-0,0141** `[-0,111, +0,082]` (823, 33,7%) | -11,6 R | 72,4 R / 11 | -0,0799 |
| `Always SELL` Live (halt 3%) | HFM | -0,0086 (870) | -0,0421 | **-0,0735** `[-0,169, +0,030]` (781, 31,6%) | -57,4 R | 85,1 R / 16 | -0,1386 |
| **`quant` Fixed `1,5xATR/2R` (halt 3%)** | **HistData 6,4 th** | -0,0008 (7.332) | -0,2564 | **-0,3792 `[-0,415, -0,345]`** (5.897, 24,1%) | **-2.236,1 R** | 2.256 R / 36 | -0,6794 |
| `quant` Fixed ex Feb–Jul 2023 (halt 3%) | HistData | +0,0016 (6.791) | -0,2487 | **-0,3672** `[-0,403, -0,327]` (5.488, 24,4%) | **-2.015,1 R** | 2.035 R / 36 | -0,6606 |
| **`quant` Router `tactics_rl` (IVT / SL-first)** | **HistData 6,4 th** | +0,014 / -0,021 | -0,198 / -0,245 | **`-0,2773` / `-0,3170`** `[-0,355, -0,278]` (5.506/5.383) | **-1.527 / -1.706 R** | 1.551–1.737 R / 33 | -0,398 / -0,430 |
| `Always BUY` Live (halt 3%) | HistData 6,4 th | +0,0327 (7.401) | -0,2264 | **-0,3745** `[-0,409, -0,338]` (5.997, 24,3%) | -2.246,1 R | 2.261 R / 26 | -0,6524 |

Di akun live berisiko `1,5%/trade`, drawdown `57 R` hingga `72 R` pada HFM 9 bulan saja setara **kehancuran total modal (>85% kerugian kumulatif linear)**.

---

## 5. Pembanding Wajib: Monte Carlo Acak (`B >= 1.000`), Selalu BUY/SELL, & Sinyal Dibalik (Tugas 5)

### 5.1 Monte Carlo Entry Acak (`B >= 1.000`, Penjaga Overlap/Autokorelasi & Jam-UTC)

Karena `run_desk_quant` menyala di `71,5%` bar dengan rata-rata run searah **`13,3–13,6` bar** serta overlap posisi hingga 288 bar, uji Monte Carlo i.i.d. per bar mengecilkan SD distribusi nol sebesar **2,5x–2,9x** (`0,0025` vs `0,0067–0,0069`). Oleh karena itu, **inferensi primer** menggunakan dua distribusi nol yang mempertahankan overlap & struktur run-length secara eksak (`B = 2.000`): (1) **Circular Shift** (menggeser urutan sinyal penuh secara melingkar dengan offset acak `>= 288` bar via korelasi FFT terverifikasi `assert`), dan (2) **Daily-Block Sign-Flip** (membalik tanda semua sinyal dalam satu hari UTC secara bersama-sama, menjaga persis timestamp, jam UTC, jumlah trade, dan overlap intraday!), ditambah **Live-Constrained MC (`B = 1.000`)** yang mencocokkan jumlah & histogram jam UTC aktual masing-masing skenario `gross` dan `buruk`:

| Uji Monte Carlo (`B` iterasi) | Skenario | `n` Trade | Real `E[R]` | MC Mean (`SD`) | MC `[p5, p50, p95]` | Persentil Real | `p_emp (>= real)` | `p_2-sisi` | Putusan vs Acak |
|---|---|---:|---:|---:|---|---:|---:|---:|---|
| **HFM Signal Circular Shift (`B=2.000`)** | `gross` | 38.713 | -0,0181 | -0,0132 (0,0191) | `[-0,043, -0,013, +0,019]` | **41,20%** | 0,5882 | **0,8246** | **IDENTIK NOISE** |
| | **`buruk`** | 38.713 | **-0,1117** | -0,1083 (0,0184) | `[-0,138, -0,109, -0,078]` | **43,90%** | 0,5612 | **0,8786** | **IDENTIK NOISE** |
| **HFM Signal Daily Sign-Flip (`B=2.000`)** | `gross` / `buruk` | 38.713 | -0,0181 / -0,1117 | -0,0121 / -0,1074 (`0,021`/`0,019`) | `[-0,139, -0,107, -0,076]` (`buruk`) | **39,0% / 41,2%** | 0,610 / 0,588 | **0,781 / 0,825** | **IDENTIK NOISE** |
| **HFM Live-Constrained (`B=1.000`, 50/50)** | `gross` (`n=862`) | 862 | +0,0215 | +0,0219 (0,0472) | `[-0,060, +0,023, +0,096]` | **47,90%** | 0,5215 | **0,9590** | **IDENTIK ACAK** |
| | **`buruk` (`n=761`)** | 761 | **-0,0716** | -0,0723 (0,0532) | `[-0,160, -0,071, +0,013]` | **49,50%** | 0,5055 | **0,9910** | **IDENTIK ACAK** |
| **HistData 6,4 th Circular Shift (`B=2.000`)** | **`gross`** | 318.329 | **-0,0149** | -0,0095 (0,0067) | `[-0,021, -0,009, +0,001]` | **21,05%** | 0,7896 | **0,4218** | **IDENTIK NOISE** |
| | **`buruk`** | 318.329 | **-0,3505** | -0,3468 (0,0058) | `[-0,356, -0,347, -0,337]` | **25,80%** | 0,7421 | **0,5167** | **IDENTIK NOISE** |
| **HistData 6,4 th Daily Sign-Flip (`B=2.000`)** | `gross` / `buruk` | 318.329 | -0,0149 / -0,3505 | -0,0083 / -0,3444 (`0,007`/`0,006`) | `[-0,354, -0,344, -0,335]` (`buruk`) | **17,1% / 14,3%** | 0,830 / 0,858 | **0,342 / 0,286** | **IDENTIK NOISE** |
| **HistData ex Feb–Jul 2023 CircShift** | `gross` / `buruk` | 299.579 | -0,0090 / -0,3426 | -0,0073 / -0,3409 | — | **39,8% / 37,0%** | 0,603 / 0,631 | **0,796 / 0,740** | **IDENTIK NOISE** |
| **HistData Live (`B=1.000`)** | `gross` (`n=7.332`) | 7.332 | -0,0008 | +0,0074 (0,0161) | `[-0,019, +0,007, +0,034]` | **31,30%** | 0,6873 | **0,6274** | **IDENTIK ACAK** |
| **HistData Live Year×Hour (`B=1.000`)** | `buruk` (`n=5.897`) | 5.897 | -0,3792 | -0,3942 (0,0168) | — | **82,40%** | 0,1768 | **0,3536** | **TIDAK SIGNIFIKAN** |

*(Catatan diagnostik: bila memakai lemparan i.i.d. per bar tanpa koreksi autokorelasi, SD nol HistData terkompresi palsu dari `0,0067` menjadi `0,0025` sehingga memproduksi `p_2s` semu `0,008`; seluruh uji sah di atas yang menjaga overlap & autokorelasi membuktikan secara konsisten bahwa `run_desk_quant` **tidak dapat dibedakan dari noise acak (`p_2s = 0,29–0,99`) lalu mati mutlak oleh biaya eksekusi HFM**.)*

### 5.2 Diagnosis Sinyal Dibalik (`BUY <-> SELL`) & Pembanding Pasif

| Strategi / Pembanding (`SL=1,5xATR, TP=2,0R`) | HFM Gross | HFM `normal` | **HFM `buruk` [CI95]** | HistData Gross | **HistData `buruk` [CI95]** |
|---|---:|---:|---:|---:|---:|
| **`run_desk_quant` (Asli)** | -0,0181 | -0,0800 | **-0,1117** `[-0,159, -0,063]` | -0,0149 | **-0,3505** `[-0,366, -0,336]` |
| **`Sinyal Dibalik` (`BUY <-> SELL`)** | -0,0057 | -0,0723 | **-0,1027** `[-0,140, -0,067]` | -0,0018 | **-0,3383** `[-0,351, -0,325]` |
| **`Always BUY` (seluruh bar)** | -0,0048 | -0,0752 | **-0,1071** `[-0,156, -0,052]` | **+0,0113** | **-0,3453** `[-0,362, -0,328]` |
| **`Always SELL` (seluruh bar)** | -0,0208 | -0,0793 | **-0,1087** `[-0,162, -0,057]` | -0,0291 | **-0,3479** `[-0,364, -0,332]` |

**Putusan Diagnostik Kritis:** Membalik sinyal (`BUY <-> SELL`) memang mengalahkan sinyal asli sebesar `+0,012 R` (HFM) dan `+0,013 R` (HistData) — terutama karena menghapus jebakan short `RSI > 76` dan membalik bias over-shorting terhadap drift bull emas — **NAMUN sinyal dibalik pun tetap `~0,00 R` kotor (`-0,0057 R` / `-0,0018 R`) dan negatif berat setelah biaya (`-0,1027 R` / `-0,3383 R`)!** Jadi `run_desk_quant` **bukan indikator *anti-predictive* yang bisa dibalik menjadi profit**, melainkan **noise murni + drag struktural kecil yang dilumat habis oleh biaya eksekusi HFM**.

---

## 6. Audit Deskriptif `trade_outcomes.csv` & Rekonsiliasi Tuntas (Tugas 6)

> **PERINGATAN KARANTINA HOLDOUT:** Sesuai Fase 1 (`F1-08`), **100,0% (`456/456`) baris `hfm_trading_bot/ml_pipeline/data/trade_outcomes.csv` berada di dalam/setelah blok holdout (`2026-08-19T00:00:00Z .. 2026-12-23T14:52:57Z`)**. Bagian ini murni **audit forensik deskriptif** ([03_audit_trade_outcomes.py](file:///d:/trading%20+%20github/riset/fase3_sinyal/03_audit_trade_outcomes.py)); **nol** parameter atau aturan disetel dari file ini.

### 6.1 Isi Aktual `trade_outcomes.csv` (`n = 456`, XAUUSD, 3 Kohort Terpisah)

| Kohort di `trade_outcomes.csv` | Periode (True UTC) | `n` | Lot | WR% | Total Profit (IDR / ~USD) | PF (IDR) | `mean_R` Harga [CI95] | `med_R` | Mean Win / Loss R | Early/Trail Exit% |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| **A. Bot Legacy `core/main_loop.py`** (`sl > 0`, 15 strategi) | `2026-08-19 .. 2026-09-09` | **434** | 0,01 | **54,38%** | **-Rp 4.318.164** (`-$233,90`) | **0,767** | **-0,0896** `[-0,184, -0,0004]` | +0,0647 | +0,678 / -1,005 | **48,85%** |
| **B. Manual `magic=0`** (`sl = 0`) | `2026-08-19 .. 2026-11-05` | 12 | **0,05** | 33,33% | **-Rp 66.713.457** (`-$3.613,69`) | 0,002 | *N/A (`sl=0`)* | — | — | — |
| **C. MT5 History `magic=99001`** (`sl = 0`, comment `"sl/tp ..."`) | `2026-12-07 .. 2026-12-23` | 10 | 0,01 | **30,00%** | **-Rp 218.141** (`-$11,82`) | **0,747** | *N/A (`sl=0`)* | — | — | — |
| **Total Gabungan** | `2026-08-19 .. 2026-12-23` | **456** | 0,01–0,05 | 53,29% | **-Rp 71.249.762** (`-$3.859,41`) | 0,174 | — | — | — | — |

Rincian strategi terbesar di Kohort A (`core/main_loop.py` + `MultiStrategyEngine`, semua merujuk SL tetap `~$5,00` / TP `~$10,00`):
- `ICHIMOKU_CLOUD` (`n=92`): WR `66,3%`, `mean_R = +0,104 R [-0,085, +0,304]` (CI lintas 0), `+Rp 843k`.
- `PREMIUM_DISCOUNT` (`n=74`): WR `47,3%`, `mean_R = -0,219 R [-0,450, +0,028]`, `-Rp 1,43M`.
- `DXY_CORRELATION` (`n=64`): WR `60,9%`, `mean_R = +0,079 R [-0,173, +0,337]` (CI lintas 0), `+Rp 440k`.
- `DIVERGENCE` (`n=47`): WR `42,6%`, `mean_R = -0,310 R [-0,569, -0,036]`, `-Rp 1,33M`.
- **`AI_ML` (`n=35`, 100% `[FALLBACK HEURISTIK, BUKAN AI]`):** WR `40,0%`, **`mean_R = -0,3997 R [-0,616, -0,181]`**, `PF = 0,175`, `-Rp 2,06M`!
- `FVG` (`n=25`): WR `80,0%`, `mean_R = +0,322 R [+0,005, +0,654]` (`76%` early trailing exit), `+Rp 711k`.
- `SNR` (`n=21`): WR `47,6%`, `mean_R = -0,050 R`, `-Rp 100k`; `BB_MEAN_REVERSION` (`n=20`): `-0,217 R`; `FIBONACCI_RETRACE` (`n=20`): `-0,255 R`; `ELLIOTT_WAVE` (`n=16`): `-0,513 R`.

### 6.2 Enam Alasan Tuntas Mengapa `trade_outcomes.csv` Berbeda Total dari `run_desk_quant` M5

1. **Beda Mesin & Kode Penghasil:** `trade_outcomes.csv` dihasilkan oleh bot legacy `core/main_loop.py` + `core/trade_tracker.py` (`TradeOutcomeTracker`), **bukan** oleh `agent_desk` (`office_workflow.py` + `agents.run_desk_quant`). **0 dari 456 baris** tercatat sebagai sinyal `run_desk_quant`.
2. **Beda Strategi (15 Strategi Legacy + Manual):** Kohort A menggabungkan 15 strategi `MultiStrategyEngine` (`ICHIMOKU`, `PREMIUM_DISCOUNT`, `DXY_CORRELATION`, `DIVERGENCE`, `FVG`, `SNR`, dll.) serta `AI_ML` yang **100% (35/35) jatuh ke `[FALLBACK HEURISTIK, BUKAN AI]`** (`EMA fast/slow/trend + RSI`, bukan `SMA20/50/200 + MACD + RSI` milik `run_desk_quant`).
3. **Beda Aturan Manajemen Posisi & Over-Stacking:** `agent_desk` membatasi **1 posisi aktif & maks 5 entry/hari**, sedangkan `trade_outcomes.csv` menumpuk hingga **19 posisi terbuka bersamaan** dan mencatat hingga **217 entry dalam 1 hari UTC** (6 dari 15 hari perdagangan melanggar batas 5 entry/hari; Kohort B juga memakai `0,05 lot` tanpa SL).
4. **Ilusi Win Rate Tinggi Akibat Trailing Stop Dini (`54,38%` WR tapi RUGI BERSIH!):** Di `core/main_loop.py`, `update_trailing_stops` berjalan tiap polling, menyebabkan **`48,85%` trade Kohort A tutup lebih awal** (median hold hanya `6,6 menit`). Akibatnya banyak trade mencatat profit mikro (`median_R = +0,0647 R`, `mean_win_R = +0,678 R`), sementara trade kalah terkena SL penuh (`mean_loss_R = -1,005 R`). Inilah mengapa WR tampak "tinggi" (`54,4%` vs `~31%` pada fixed 2:1 `run_desk_quant`), padahal **secara ekonomi Kohort A tetap RUGI BERSIH (`mean_R = -0,0896 R`, `CI95 [-0,1835, -0,0004]`, `PF = 0,767`, `-Rp 4,32 juta`)** — konsisten penuh dengan temuan negatif Fase 3!
5. **Beda Geometris SL/TP:** Bot legacy menggunakan SL/TP hampir tetap (`median SL = $5,00`, `TP = $10,00`), sedangkan `agent_desk` memakai kelipatan `ATR14` dinamis (`1,5x ATR` atau rentang `0,85–2,10x ATR` di `tactics_rl.py`).
6. **Beda Periode Kalender & Campuran Reconcile MT5:** Seluruh baris `trade_outcomes.csv` berada pada `Agu–Des 2026` (zona holdout/pasca-holdout) dan mencampur 12 posisi manual (`-Rp 66,7 juta`) serta 10 deal MT5 history `magic=99001` (`Des 2026`, `sl=0` di CSV, WR `30%`, `-Rp 218 ribu`, `PF = 0,747`).

---

## 7. Implikasi Langsung, Keterbatasan, & Cara Reproduksi

### Implikasi Tegas untuk Fase 5 & Fase 6
- **Keputusan atas `run_desk_quant` saat ini:** **BUANG / GANTI TOTAL.** Menambal asimetri atau veto tidak menyelamatkan sinyal — seluruh 5 indikator klasik M5 (`SMA20/50/200`, `MACD`, `RSI`) tidak memiliki alpha pasca-biaya (konsisten 100% dengan sintesis literatur Fase 4 `S06`, `S07`, `S09`).
- **Pagar keras Fase 5:** (1) Hindari sinyal berfrekuensi tinggi (`71%` bar aktif di M5 pasti mati oleh biaya HFM Premium `0,09–0,15 R/trade`); (2) wajib blokir `rollover_dead` sadar DST dan volatilitas kuartil terendah (`Q1`); (3) **jangan pakai `tactics_rl.py` cold-start router** (membuang 52% sinyal ke `LIMIT_PULLBACK` ber-*adverse selection* dan menyalurkan `OCO_BRACKET_2WAY` yang merugi berat + berisiko Clause 26.1); (4) arahkan 30 ide Fase 5 ke mekanisme ekonomi terfokus (transisi sesi, normalisasi volatilitas diurnal, horizon pegang multi-jam rendah turnover, serta *false-breakout/sweep*) dengan protokol anti-overfitting DSR/PBO/purged walk-forward.
- **Implikasi Fase 6 (AI):** Karena gerbang awal `office_workflow.py` hanya memanggil rapat 8 legenda AI saat `run_desk_quant != "HOLD"`, rapat AI saat ini memfilter sinyal input ber-expectancy **`-0,11 R`** (`buruk`) — beban pembuktian agar AI bisa mengangkat `-0,11 R` menjadi positif bersih setelah biaya sangat berat.

### Keterbatasan & Risiko yang Harus Diketahui
- Evaluasi `build_tactical_plan` pada HistData 6,41 th menggunakan langkah sampel seragam 1-tiap-4 sinyal (`n = 79.582` sinyal) untuk bagian *forced tactics* demi kecepatan, sementara seluruh metrik utama (raw returns, dekomposisi komponen, breakdown SL/TP, Monte Carlo, dan simulasi live sekuensial) dijalankan pada **100% bar (`445.166` bar HistData & `54.277` bar HFM)**.
- Simulasi tidak memodelkan blackout kalender berita ±30m secara historis sepanjang 2020–2026 maupun biaya mark-up konversi FX IDR (HFM Clause 12.3); keduanya bersifat tambahan risiko, bukan penyelamat alpha.

### Cara Mengulang dari Nol (Reproducibility)
Jalankan dari `d:\trading + github` menggunakan PowerShell (100% read-only terhadap repo & holdout):

```powershell
$PY = "d:\trading + github\riset\.venv\Scripts\python.exe"
& $PY "d:\trading + github\riset\fase3_sinyal\sim_core.py"
& $PY "d:\trading + github\riset\fase3_sinyal\01_raw_returns_and_components.py"
& $PY "d:\trading + github\riset\fase3_sinyal\02_sltp_tactics_and_mc.py"
& $PY "d:\trading + github\riset\fase3_sinyal\03_audit_trade_outcomes.py"
& $PY "d:\trading + github\riset\fase3_sinyal\04_verify_and_build_percobaan.py"
```

Seluruh keluaran tersimpan di `riset/fase3_sinyal/`: [sim_core.py](file:///d:/trading%20+%20github/riset/fase3_sinyal/sim_core.py), [01_raw_returns_and_components.py](file:///d:/trading%20+%20github/riset/fase3_sinyal/01_raw_returns_and_components.py), [02_sltp_tactics_and_mc.py](file:///d:/trading%20+%20github/riset/fase3_sinyal/02_sltp_tactics_and_mc.py), [03_audit_trade_outcomes.py](file:///d:/trading%20+%20github/riset/fase3_sinyal/03_audit_trade_outcomes.py), [04_verify_and_build_percobaan.py](file:///d:/trading%20+%20github/riset/fase3_sinyal/04_verify_and_build_percobaan.py), [01_raw_and_components.json](file:///d:/trading%20+%20github/riset/fase3_sinyal/01_raw_and_components.json), [02_sltp_tactics_mc.json](file:///d:/trading%20+%20github/riset/fase3_sinyal/02_sltp_tactics_mc.json), [03_trade_outcomes_audit.json](file:///d:/trading%20+%20github/riset/fase3_sinyal/03_trade_outcomes_audit.json), [04_extra_checks.json](file:///d:/trading%20+%20github/riset/fase3_sinyal/04_extra_checks.json), [raw_forward_returns.csv](file:///d:/trading%20+%20github/riset/fase3_sinyal/raw_forward_returns.csv), [component_decomposition.csv](file:///d:/trading%20+%20github/riset/fase3_sinyal/component_decomposition.csv), [sltp_breakdowns.csv](file:///d:/trading%20+%20github/riset/fase3_sinyal/sltp_breakdowns.csv), [percobaan_fase3.csv](file:///d:/trading%20+%20github/riset/fase3_sinyal/percobaan_fase3.csv), dan [LAPORAN_FASE3.md](file:///d:/trading%20+%20github/riset/fase3_sinyal/LAPORAN_FASE3.md).
