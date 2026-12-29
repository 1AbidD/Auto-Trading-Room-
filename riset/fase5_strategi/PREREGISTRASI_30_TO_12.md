# PRA-REGISTRASI FASE 5 — 30 IDE STRATEGI XAUUSD M5 DISARING MENJADI 12 STRATEGI (SEBELUM BACKTEST)

**Agen:** `kuant` (Fase 5) | **Status:** **PRA-REGISTRASI SEBELUM EKSEKUSI BACKTEST**  
**Tanggal (UTC):** 2026-12-29  
**Kepatuhan Aturan Keras:**
- Ditulis dan dibekukan **SEBELUM** satu pun skrip backtest Fase 5 dijalankan.
- **Nol** sentuhan pada blok holdout 6 bulan (`true_utc >= 2026-06-07T00:00:00+00:00`).
- **Nol** fitur makro harian (`dxy`, `us10y`, `vix` tidak tersedia di live desk & mengalami *structural break* 2022–2026 `S44`/`S45`).
- **Nol** penggunaan `trade_outcomes.csv` (100% berada di zona holdout).
- Maksimal **3 parameter** per strategi; **maksimal 12 strategi** lolos saringan; seluruh `M = 96` konfigurasi grid (`12 × 8`) akan dicatat jujur untuk perhitungan **DSR (`S62`)** dan **PBO CSCV (`S63`)**.

---

## 1. Kriteria Penyaringan Pra-Uji (30 Ide -> Maksimal 12 Strategi)

Setiap dari 30 ide disaring SEBELUM uji empiris berdasarkan 6 syarat kelayakan struktural dari hasil Fase 1–4:
1. **Ketersediaan Data Kausal (`F1`):** Hanya boleh memakai OHLC M5 + timestamp True UTC sadar DST (`America/New_York`, `Europe/London`, `Europe/Athens`). Ditolak jika butuh *Limit Order Book* (`S50`), tick volume lintas-broker (absen di HistData), atau fitur makro harian.
2. **Tahan Pajak Biaya HFM Premium (`F2`):** Biaya `buruk` intraday aktif = `60–65 pts` (`10,3%–15,2% ATR`, `R_min` rata-rata `0,108 R` pada SL `1,5x ATR`), sementara swap Long overnight `-65,66 pts` (Rabu `-196,98 pts`). Strategi *high-turnover* 1–3 bar, scalping SL sempit (`< 1,5x ATR`), atau hold overnight Long ditolak; seluruh kandidat terpilih WAJIB menerapkan **tutup paksa intraday sebelum rollover (`16:40 America/New_York`, 5 menit sebelum jendela spread rollover `16:45 NY`)** dan **Market order** (karena Limit menderita *adverse selection* `1,53–1,89 R` `T2-5` & Stop menderita slippage asimetris `19,7–42,3 pts` `T2-6`).
3. **Kepatuhan Hukum HFM (`F2`):** Ditolak jika melibatkan *opposite bracket orders* saat berita/gap (`OCO_BRACKET_2WAY`, risiko sita profit Clause 26.1) atau trading tepat pada bar rilis NFP/CPI/FOMC (`S33`, `S35`, pemotongan leverage `1:500`).
4. **Landasan Ekonomi Non-Usang (`F4`):** Ditolak jika bertumpu pada anomali pra-reformasi yang sudah mati (London Fix telepon pra-2015 `S11`/`S15`, Pre-FOMC drift pasca-2015 `S37`, atau `run_desk_quant` yang sudah `TERBANTAH` di Fase 3).
5. **Parsimoni Parameter (`BRIEF.md`):** Wajib `<= 3` parameter bebas. Model multi-indikator / Markov EM / Ichimoku-Elliott `>= 5` parameter ditolak.
6. **Kecukupan Sampel (`BRIEF.md` Fase 7):** Harus realistis menghasilkan `>= 200` trade dalam jendela 6 bulan (sekitar `>= 1,5` trade/hari rata-rata atau `>= 300/tahun`) — atau jika berfrekuensi lebih rendah (`~0,5–1/hari`), dicatat eksplisit risiko tidak mencapai batas `n >= 200` di Fase 7 (`BELUM TERBUKTI`).

---

## 2. Katalog Lengkap 30 Ide Strategi & Keputusan Saringan Pra-Uji

| ID | Kategori | Nama Ide Strategi | Rujukan Literatur / Fakta | Keputusan | Alasan Singkat Lolos / Ditolak |
|---|---|---|---|---|---|
| `I01` | A. Sesi & Likuiditas | **Asian Range Sweep / Fakeout Reversal di London Open** | `S14`, `S16`, `F2` | **LOLOS -> `STRAT_01`** | Mekanisme aliran likuiditas Asia->London jelas, sadar DST London, `<=3` param, intraday flat. |
| `I02` | A. Sesi & Likuiditas | **London Opening-Range Breakout (ORB) dengan Filter Kompresi** | `S17`, `S18`, `F4 §5` | **LOLOS -> `STRAT_02`** | Pasangan uji tandingan langsung bagi `STRAT_01` (breakout vs fakeout), sadar DST London, `<=3` param. |
| `I03` | A. Sesi & Likuiditas | **COMEX NY Overlap Continuation Searah Drift London** | `S12`, `S16`, `F2` | **LOLOS -> `STRAT_03`** | COMEX memimpin *price discovery* (`S12`); Overlap adalah sesi termurah relatif terhadap ATR (`10,3%` `buruk`). |
| `I04` | A. Sesi & Likuiditas | **Intraday End-of-Session Hedging Momentum (Gao/Baltussen)** | `S01`, `S02` | **LOLOS -> `STRAT_04`** | Bukti lintas >60 futures termasuk emas (`S02`): return awal hari memprediksi 60–90m akhir sebelum penutupan NY. |
| `I05` | A. Sesi & Likuiditas | **Asia-to-NY Tug-of-War Reversal (Clientele Fade)** | `S14`, `S12`, `S13` | **LOLOS -> `STRAT_05`** | Menguji efek *clientele* antar-sesi (`S14`): apakah drift tipis Asia berbalik saat likuiditas COMEX NY masuk. |
| `I06` | A. Sesi & Likuiditas | London PM Gold Fix Front-Running (15:00 London) | `S10` vs `S11`, `S15` | **DITOLAK** | Reformasi lelang elektronik LBMA Gold Price (Mar 2015) memangkas kebocoran telepon lama (`S11`, `S15`). |
| `I07` | A. Sesi & Likuiditas | Rollover Dead-Zone Mean Reversion (`21:00–23:00 UTC`) | `F2 T2-2`, `F3 §4.1` | **DITOLAK** | Spread 45–90 pts, jeda DST 120m, swap `-65,66/-196,98 pts`, rugi terburuk di Fase 3 (`-0,27..-0,73 R`). |
| `I08` | A. Sesi & Likuiditas | Weekend Opening Gap Fade (Senin 00:00 server) | `F2 Doc 16`, `BRIEF` | **DITOLAK** | Leverage dipotong `1:100`, spread maks `65 pts`, `< 50` trade/tahun (mustahil capai `n>=200` di Fase 7). |
| `I09` | A. Sesi & Likuiditas | Tokyo Open Breakout (`00:00–02:00 UTC`) | `S12`, `F2 §1.3` | **DITOLAK** | Asia dipimpin AS (`S13`), rasio spread/ATR buruk (`15,2%` `buruk`), likuiditas lebih tipis dari London/NY. |
| `I10` | A. Sesi & Likuiditas | London Midday Lunch Chop Scalping (`11:00–12:30 UTC`) | `S23`, `S24`, `F2` | **DITOLAK** | Lembah volatilitas diurnal U-shape -> biaya spread relatif ATR meningkat tajam. |
| `I11` | B. Volatilitas & HAR | **Diurnal-Normalized Volatility Compression Breakout** | `S23`, `S24`, `S25` | **LOLOS -> `STRAT_06`** | Memisahkan kompresi volatilitas abnormal dari U-shape jam-of-day (`S23`/`S24`), hanya sesi aktif London/Overlap. |
| `I12` | B. Volatilitas & HAR | **HAR-RV Regime-Filtered Higher-TF (H1) Pullback** | `S25`, `S28`, `S29`, `S21` | **LOLOS -> `STRAT_07`** | Menggabungkan rezim HAR-RV (`RV_1h/RV_1d`) + tren H1 + pullback M5 dengan SL lebar (`1,75–2,25x ATR`) rendah turnover. |
| `I13` | B. Volatilitas & HAR | **Inverted-Leverage Asymmetric Long-Only Dip-Buy** | `S27`, `F3 F3-09` | **LOLOS -> `STRAT_08`** | Baur (`S27`) membuktikan asimetri terbalik emas (rally tajam memicu vol; shorting spike mematikan seperti `F3-09`). Uji beli pullback tajam searah tren multi-hari. |
| `I14` | B. Volatilitas & HAR | GARCH(1,1) Standalone Direction Forecast | `S25`–`S29` | **DITOLAK** | Model GARCH meramal varians, bukan arah tanda return; perlu dipasangkan ke aturan arah seperti `STRAT_06..08`. |
| `I15` | B. Volatilitas & HAR | Markov Regime-Switching Online EM Multi-State | `S28` | **DITOLAK** | Memerlukan `>= 6` parameter (melanggar batas `<= 3` parameter & rawan overfitting berat). |
| `I16` | B. Volatilitas & HAR | Order-Flow / Tick-Volume Spike Imbalance | `S50`, `F1 §6.4` | **DITOLAK** | Tidak ada data LOB di MT5 (`S50`); HistData M1 tidak memiliki kolom volume (`volume=0`). |
| `I17` | C. Multi-Jam & Struktur | **H1-Scale Donchian Trend Breakout Dieksekusi di M5** | `S21`, `S22`, `S52` | **LOLOS -> `STRAT_09`** | *Trend-following* horizon panjang adalah bukti terkuat lintas abad (`S21`/`S22`); SL lebar (`2,0–2,5x ATR`) menekan cost drag ke `~0,05–0,06 R`. |
| `I18` | C. Multi-Jam & Struktur | **Multi-Bar Exhaustion + Rejection Wick Reversal** | `S03`, `S46`, `F2` | **LOLOS -> `STRAT_10`** | Menghindari jebakan *bid-ask bounce* 1-bar (`S46`) dengan mensyaratkan lonjakan 1-jam ekstrem + penolakan wick di sesi likuid. |
| `I19` | C. Multi-Jam & Struktur | Micro Mean-Reversion 1–3 Bar (`RSI(2)` Scalp) | `S46`, `S52`, `F2` | **DITOLAK** | Ilusi *bid-ask bounce* (`S46`); target < spread efektif `buruk` (`60–65 pts`). |
| `I20` | C. Multi-Jam & Struktur | Multi-Indicator Confluence Score (SMA+EMA+MACD+RSI+ADX+Stoch) | `S06`, `S07`, `F3` | **DITOLAK** | Melanggar batas `<= 3` parameter dan sekeluarga dengan `run_desk_quant` yang sudah `TERBANTAH` di Fase 3. |
| `I21` | C. Multi-Jam & Struktur | Ichimoku Cloud / Elliott Wave / Fibonacci Retracement | `S06`, `S07`, `F3 §6` | **DITOLAK** | `>= 5` parameter, diskresioner, tanpa bukti akademik di M5 emas. |
| `I22` | C. Multi-Jam & Struktur | Multi-Day Swing Hold Melewati Rollover Malam | `F2 T2-8` | **DITOLAK** | Swap Long HFM `-65,66 pts/malam` (Rabu `-196,98 pts`) menaikkan `R_min` hingga `0,369 R`. |
| `I23` | C. Multi-Jam & Struktur | Passive Limit-Order Pullback Execution | `S48`, `S49`, `F2 T2-5` | **DITOLAK** | Terbukti di Fase 2 mengalami *adverse selection gap* `1,53–1,89 R` dan kehilangan `53%` impuls terbaik. |
| `I24` | D. Pasca-Shock & Berita | **Post-Volatility-Shock Delayed Drift vs Exhaustion (+15m Blackout)** | `S31`, `S33`, `S34`, `F2 T2-4` | **LOLOS -> `STRAT_11`** | Menerapkan blackout keras 15m (3 bar) setelah bar shock ekstrem (`range >= k*ATR`) hingga spread normal, lalu menguji drift vs fade pasca-shock secara kausal. |
| `I25` | D. Pasca-Shock & Berita | Direct NFP/CPI/FOMC Release Straddle (`OCO_BRACKET_2WAY`) | `S33`, `S35`, `F2 Cl.26.1` | **DITOLAK** | HFT melumat reaksi <2m, gap `793 pts`, TP terhapus Cl. 4.1(e), risiko sita profit **Clause 26.1**. |
| `I26` | D. Pasca-Shock & Berita | Pre-FOMC 24-Hour Announcement Drift | `S36` vs `S37` | **DITOLAK** | Terbukti lenyap *out-of-sample* pasca-2015 (`S37`) dan hanya ~8 rilis/tahun (`n` terlalu kecil). |
| `I27` | D. Pasca-Shock & Berita | Daily Macro Regime Filter (`DXY`, `US10Y`, `VIX`) | `S44`, `S45`, `#25` | **DITOLAK** | Dilarang keras di Fase 5 (absen di live desk, beku 23 jam/hari, *structural break* 2022–2026). |
| `I28` | D. Pasca-Shock & Berita | Pending Stop-Order Breakout Entry (`BUY_STOP`/`SELL_STOP`) | `S18`, `F2 T2-6`, `F3` | **DITOLAK** | Slippage asimetris `19,7–42,3 pts` menjadikannya jenis order terburuk pada skenario stres. |
| `I29` | E. Kontrol TA Klasik | **Symmetric Bollinger Band Breakout Control (Active Sessions)** | `S06`, `S20`, `F4 §5` | **LOLOS -> `STRAT_12`** | Pembanding kontrol transparan TA klasik (sesuai mandat Fase 4 §5) dengan aturan bersih & batas rollover. |
| `I30` | E. Kontrol TA Klasik | Original `agents.run_desk_quant` M5 | `F3` | **DITOLAK** | Sudah tuntas diuji & `TERBANTAH` penuh di Fase 3 (`-0,1117 R` HFM, `-0,3505 R` HistData). |

---

## 3. Spesifikasi Eksak 12 Strategi Terpilih (Aturan, <= 3 Parameter, & Syarat Gagal)

**Aturan Umum Berlaku Seragam untuk Seluruh 12 Strategi (Kendala Live & Nol Kebocoran):**
- Sinyal dihitung **hanya** dari candle tertutup `<= t`; entry Market pada **`open[t+1]`** dengan eksekusi BID/ASK akurat dan tie-breaker **SL-first** konservatif (`sim_core.py`).
- **Tutup Paksa Intraday (`16:40 America/New_York`):** Seluruh posisi terbuka ditutup paksa pada bar pertama yang mencapai `>= 16:40 NY` (5 menit sebelum jendela rollover `16:45 NY`) sehingga tidak ada posisi Long terbawa swap malam `-65,66/-196,98 pts`. Tidak ada entry baru setelah `16:15 NY` atau pada sesi `rollover_dead`.
- **Kendala Operasional Live:** Maks **1 posisi aktif**, maks **5 entry/hari UTC**, jeda **15 menit** pasca sinyal, jeda **30 menit** pasca rugi, **spread efektif `<= 80 pts`**, batas rugi harian **3%** (`-2,0 R` pada risiko 1,5%/trade).
- **Syarat Gagal Global (*Falsification Criteria* — Pra-Registrasi):** Suatu strategi dinyatakan **`TERBANTAH` / GAGAL** apabila di walk-forward OOS skenario **`buruk`**:
  1. Batas bawah **Block Bootstrap 95% CI** (harian & mingguan) rata-rata R `<= 0,00 R` pada HFM pra-holdout ATAU HistData OOS (baik absolut maupun proporsional-ATR `13,32%`), **ATAU**
  2. **DSR (`M = 96`) `< 0,95`** (tidak lolos koreksi *multiple testing*), **ATAU**
  3. **PBO CSCV `>= 0,50`** (peluang overfitting >= lempar koin), **ATAU**
  4. **Gagal uji ketahanan** (expectancy `buruk` menjadi `<= 0` saat parameter digeser `±20%`, entry telat 1 candle `open[t+2]`, atau 5 trade terbaik dibuang; serta tidak tahan biaya `2x buruk`), **ATAU**
  5. Rata-rata laju trade OOS terlalu rendah sehingga diproyeksikan `< 200` trade pada blok 6 bulan (`BELUM TERBUKTI` per syarat Fase 7).

### Rincian 12 Strategi (`M = 12 × 8 = 96` Konfigurasi Grid Total)

1. **`STRAT_01` — Asian Range Sweep / Fakeout Reversal (`I01`)**
   - **Alasan Ekonomi:** Aliran institusional pembukaan London sering menyapu klaster stop di luar batas tinggi/rendah sesi Asia tipis (`00:00–06:55 UTC`) lalu mengembalikan harga ke dalam rentang wajar (`S14`, `S16`).
   - **Aturan Eksak:** Hitung `asia_hi`, `asia_lo` pada `00:00 <= UTC < 07:00` hari berjalan (wajib `>= 24` bar Asia). Pada jendela London (`07:00 <= Europe/London < 11:00`), `SELL` jika `high[t] >= asia_hi + sweep_min * ATR14[t]` DAN `close[t] < asia_hi`; `BUY` jika `low[t] <= asia_lo - sweep_min * ATR14[t]` DAN `close[t] > asia_lo`. Maks 1 sweep per arah/hari. `SL = sl_mult * ATR14[t]`, `TP = rr * SL`.
   - **3 Parameter (8 grid):** `sweep_min in {0.10, 0.25}`, `sl_mult in {1.5, 2.0}`, `rr in {1.5, 2.0}`.
   - **Syarat Gagal Spesifik:** Gagal jika OOS `buruk` `<= 0` atau kalah dari `STRAT_02` (breakout lawannya) & `STRAT_12` kontrol.

2. **`STRAT_02` — London Opening-Range Breakout (ORB) + Filter Kompresi (`I02`)**
   - **Alasan Ekonomi:** Ekspansi likuiditas pembukaan London setelah rentang pembukaan sempit memicu aliran arah terkoordinasi (`S17`, `S18`).
   - **Aturan Eksak:** Hitung `orb_hi`, `orb_lo` pada `07:00` s.d. `07:00 + orb_mins` waktu `Europe/London` (sadar DST). Syarat kompresi tetap (non-tuned): `0.5 * ATR_H1 <= (orb_hi - orb_lo) <= 2.5 * ATR_H1` (di mana `ATR_H1 = sqrt(12) * ATR14_M5`). Setelah jendela ORB s.d. `11:30 London`, `BUY` pada bar pertama yang `close[t] > orb_hi` (atau `SELL` jika `close[t] < orb_lo`). Maks 1 entry/hari. `SL = sl_mult * ATR14[t]`, `TP = rr * SL`.
   - **3 Parameter (8 grid):** `orb_mins in {30, 60}`, `sl_mult in {1.5, 2.0}`, `rr in {2.0, 2.5}`.
   - **Syarat Gagal Spesifik:** Gagal jika whipsaw membuat WR OOS di bawah breakeven `p_min` (`~36%` pada RR 2,0) atau kalah saat entry telat `open[t+2]`.

3. **`STRAT_03` — COMEX NY Overlap Continuation Searah Drift London (`I03`)**
   - **Alasan Ekonomi:** COMEX NY mendominasi *price discovery* emas (`S12`) dengan rasio biaya/ATR termurah di jam overlap (`10,3%` `buruk`, Fase 2). Menguji kelanjutan momentum institusional London saat meja NY bergabung.
   - **Aturan Eksak:** Hitung drift London `drift = (close[08:25 NY] - open[07:00 UTC]) / (sqrt(12) * ATR14)`. Jika `|drift| >= min_drift`, selama jendela overlap (`08:30 <= NY < 11:30`), `BUY` (bila `drift > 0`) saat bar `t` menutup kembali di atas `EMA20[t]` setelah `low[t] <= EMA20[t]` (pullback searah); cermin `SELL` bila `drift < 0`. `SL = sl_mult * ATR14[t]`, `TP = rr * SL`.
   - **3 Parameter (8 grid):** `min_drift in {0.6, 1.2}`, `sl_mult in {1.5, 2.0}`, `rr in {2.0, 2.5}`.
   - **Syarat Gagal Spesifik:** Gagal jika tidak ada kontinuitas arah London->NY (drift berbalik di NY) sehingga gross OOS `<= +0,07 R`.

4. **`STRAT_04` — Intraday End-of-Session Hedging Momentum (`I04`)**
   - **Alasan Ekonomi:** Gao et al. (`S01`) & Baltussen et al. (`S02`) menemukan momentum penutupan pada futures global termasuk emas akibat *short-gamma hedging* & rebalancing penutupan harian NY.
   - **Aturan Eksak:** Pada tepat bar waktu `entry_ny` (`14:00` atau `14:30 America/New_York`), hitung return harian sejak `07:00 UTC` terstandardisasi `z_day = (close[t] - open_07utc) / (sqrt(72) * ATR14[t])`. Jika `z_day >= z_thresh` -> `BUY`; jika `z_day <= -z_thresh` -> `SELL` (maks 1 entry/hari). `SL = sl_mult * ATR14[t]`, `TP = 2.0 * SL` (tetap), dan tutup paksa pada `16:35 NY`.
   - **3 Parameter (8 grid):** `entry_ny_min in {840, 870}` (`14:00`/`14:30 NY`), `z_thresh in {0.5, 1.0}`, `sl_mult in {1.5, 2.0}`.
   - **Syarat Gagal Spesifik:** Gagal jika return 2 jam terakhir sebelum rollover NY tidak cukup melampaui spread `ny_afternoon` (`63 pts` `buruk`) atau jumlah trade 6 bulan `< 200`.

5. **`STRAT_05` — Asia-to-NY Tug-of-War Reversal (`I05`)**
   - **Alasan Ekonomi:** Efek *clientele* antar-zona waktu (`S14`): pergerakan besar pada sesi Asia yang tipis likuiditas berpotensi diserap/dibalik oleh aliran pasar bervolume besar di pembukaan COMEX NY (`S12`, `S13`).
   - **Aturan Eksak:** Hitung return Asia `ret_asia = (close[06:55 UTC] - open[00:00 UTC]) / (sqrt(84) * ATR14[06:55 UTC])`. Pada bar pertama `08:35 <= NY <= 08:45` (menghindari detik rilis makro `08:30 NY`, syarat `bar_range[t] <= 2.5 * ATR14[t]`), masuk **berlawanan arah** Asia jika `|ret_asia| >= k_asia`: `ret_asia >= k_asia` -> `SELL`, `ret_asia <= -k_asia` -> `BUY`. Maks 1 entry/hari. `SL = sl_mult * ATR14[t]`, `TP = rr * SL`.
   - **3 Parameter (8 grid):** `k_asia in {0.35, 0.65}`, `sl_mult in {1.5, 2.0}`, `rr in {1.5, 2.0}`.
   - **Syarat Gagal Spesifik:** Gagal jika drift Asia justru berlanjut di NY (gross `< 0`) atau `n` 6 bulan `< 200`.

6. **`STRAT_06` — Diurnal-Normalized Volatility Compression Breakout (`I11`)**
   - **Alasan Ekonomi:** Periodisitas diurnal volatilitas M5 (`S23`, `S24`) membuat ambang ATR mentah bias oleh jam. Normalisasi `rel_vol = ATR14[t] / rolling_20d_median_ATR14(same_5m_UTC_slot)` mendeteksi kompresi abnormal sejati sebelum ekspansi arah (`S25`).
   - **Aturan Eksak:** Hanya sesi aktif London & Overlap (`07:00 <= UTC < 16:30`). Jika `rel_vol[t-1] <= comp_thresh` (terkompresi tepat sebelum breakout) dan bar `t` menutup menembus Donchian `donch_n` bar (`close[t] > max(high[t-donch_n:t])` -> `BUY`, atau `close[t] < min(low[t-donch_n:t])` -> `SELL`), masuk Market di `open[t+1]`. `SL = 1.75 * ATR14[t]` (tetap), `TP = rr * SL`.
   - **3 Parameter (8 grid):** `donch_n in {24, 48}`, `comp_thresh in {0.80, 0.95}`, `rr in {2.0, 2.5}`.
   - **Syarat Gagal Spesifik:** Gagal jika ekspansi pasca-kompresi didominasi *false breakout* (WR < breakeven di `buruk`).

7. **`STRAT_07` — HAR-RV Regime-Filtered Higher-TF (H1) Pullback (`I12`)**
   - **Alasan Ekonomi:** Klastering volatilitas HAR-RV (`S25`, `S28`, `S29`) + tren horizon lebih tinggi (`S21`) + rendah turnover (`S52`). Memfilter masuk hanya saat volatilitas 1-jam normal relatif terhadap 1-hari (`0.6 <= RV_1h / RV_1d <= 1.8`) dan M5 pullback searah tren H1 (`EMA120` vs `EMA480` pada M5 = EMA10 vs EMA40 H1).
   - **Aturan Eksak:** Hanya sesi aktif (`07:00 <= UTC < 18:00`). Hitung `rv_ratio = std(ret_12) / std(ret_288)` (kausal). Jika `0.6 <= rv_ratio <= 1.8`: `BUY` jika `EMA120 > EMA480` DAN `(close[t] - SMA20[t]) / ATR14[t] <= -z_pb` DAN `close[t] > open[t]` (candle konfirmasi balik naik); cermin `SELL` jika `EMA120 < EMA480` DAN `(close[t] - SMA20[t]) / ATR14[t] >= +z_pb` DAN `close[t] < open[t]`. `SL = sl_mult * ATR14[t]`, `TP = rr * SL`.
   - **3 Parameter (8 grid):** `z_pb in {0.8, 1.4}`, `sl_mult in {1.75, 2.25}`, `rr in {2.0, 2.5}`.
   - **Syarat Gagal Spesifik:** Gagal jika pullback searah tren H1 gagal memantul atau habis oleh biaya di skenario `buruk`.

8. **`STRAT_08` — Inverted-Leverage Asymmetric Long-Only Dip-Buy (`I13`)**
   - **Alasan Ekonomi:** Baur (`S27`) membuktikan emas memiliki *inverted leverage effect* (lonjakan bullish memperkuat volatilitas/safe-haven momentum; shorting spike terbukti fatal di Fase 3 `F3-09`). Strategi ini menguji sisi *LONG-ONLY* membeli koreksi tajam intraday searah tren multi-hari (`close > EMA960` ~ 80 jam) tanpa pernah melakukan short melawan drift struktural emas.
   - **Aturan Eksak:** Hanya sesi aktif (`07:00 <= UTC < 18:00`). `BUY` saja bila `close[t] > EMA960[t]` DAN `(close[t] - close[t-6]) / ATR14[t] <= -k_drop` (penurunan 30m tajam) DAN `close[t] > low[t] + 0.35 * (high[t] - low[t])` (absorpsi/ekor bawah). `SL = sl_mult * ATR14[t]`, `TP = rr * SL`.
   - **3 Parameter (8 grid):** `k_drop in {1.5, 2.25}`, `sl_mult in {1.75, 2.25}`, `rr in {1.75, 2.25}`.
   - **Syarat Gagal Spesifik:** Gagal jika hanya menunggangi drift bull emas tanpa mengalahkan pembanding `Always BUY` di blok OOS yang sama (atau negatif di tahun datar 2021–2023!).

9. **`STRAT_09` — H1-Scale Donchian Trend Breakout Executed on M5 (`I17`)**
   - **Alasan Ekonomi:** *Time-series momentum* / channel breakout jangka menengah adalah anomali paling konsisten secara historis di emas (`S21`, `S22`), dan SL lebar (`2,0–2,5x ATR`) menekan beban biaya HFM `buruk` menjadi `~0,05–0,067 R` (`F2`).
   - **Aturan Eksak:** Hanya sesi London & Overlap (`07:00 <= UTC < 16:30`). `BUY` jika `close[t] > max(high[t-L:t])` (dan bar `t-1` belum menembus, *fresh breakout* untuk mencegah entry beruntun); `SELL` jika `close[t] < min(low[t-L:t])` (fresh). `SL = sl_mult * ATR14[t]`, `TP = rr * SL`.
   - **3 Parameter (8 grid):** `L in {144, 288}` (12 jam / 24 jam M5), `sl_mult in {2.0, 2.5}`, `rr in {2.0, 3.0}`.
   - **Syarat Gagal Spesifik:** Gagal jika whipsaw intraday menghapus tren sebelum mencapai TP atau jika batas tutup intraday `16:40 NY` memotong potensi runner (diuji ulang pada ablasi exit!).

10. **`STRAT_10` — Multi-Bar Volatility Exhaustion + Rejection Wick Reversal (`I18`)**
    - **Alasan Ekonomi:** Lonjakan 1-jam ekstrem dengan penolakan (*rejection wick*) di sesi likuid mencerminkan kelelahan arus jangka pendek / sapuan likuiditas (`S03`), sekaligus menghindari artefak *bid-ask bounce* 1-bar (`S46`) karena mensyaratkan perpindahan kumulatif besar.
    - **Aturan Eksak:** Hanya sesi aktif (`07:00 <= UTC < 18:00`). Hitung `move_12 = (close[t] - close[t-12]) / (sqrt(12) * ATR14[t])`, `rng = high[t] - low[t]`. `SELL` jika `move_12 >= z_ext` DAN `(high[t] - max(open[t], close[t])) / rng >= 0.40` (upper wick >= 40%); `BUY` jika `move_12 <= -z_ext` DAN `(min(open[t], close[t]) - low[t]) / rng >= 0.40` (lower wick >= 40%). `SL = sl_mult * ATR14[t]`, `TP = rr * SL`.
    - **3 Parameter (8 grid):** `z_ext in {1.1, 1.5}`, `sl_mult in {1.5, 2.0}`, `rr in {1.5, 2.0}`.
    - **Syarat Gagal Spesifik:** Gagal jika lonjakan 1-jam emas justru berlanjut sebagai tren (*momentum continuation*), bukan reversal.

11. **`STRAT_11` — Post-Volatility-Shock Delayed Drift vs Exhaustion (+15m Blackout) (`I24`)**
    - **Alasan Ekonomi:** Rilis berita makro & kejutan tak terjadwal memicu lonjakan range 3–23x ATR (`S31`, `S33`, `F2 T2-4`). Masuk di `t=0` hancur oleh HFT & spread; strategi ini menunggu **blackout kausal 3 bar (15 menit)** hingga spread normal, lalu menguji secara terpisah apakah pasar melanjutkan drift pasca-shock (`dir_mode=+1`) atau membalikkan overreaksi (`dir_mode=-1`).
    - **Aturan Eksak:** Hanya sesi aktif (`07:00 <= UTC < 18:00`). Deteksi bar shock pada `t - 3`: `(high[t-3] - low[t-3]) >= shock_mult * ATR14[t-4]` dengan body bersih `|close[t-3] - open[t-3]| >= 0.4 * (high[t-3] - low[t-3])` dan arah `shock_dir = sign(close[t-3] - open[t-3])`. Pada bar `t` (tepat +15 menit kemudian, setelah spread kembali normal & tidak ada shock lanjutan di `t`), masuk searah `dir_mode * shock_dir`. `SL = 2.0 * ATR14[t]` (tetap), `TP = rr * SL`.
    - **3 Parameter (8 grid):** `shock_mult in {2.5, 3.5}`, `dir_mode in {+1, -1}`, `rr in {1.5, 2.5}`.
    - **Syarat Gagal Spesifik:** Gagal jika harga pasca-15m sudah sepenuhnya efisien (random walk) atau jika `n` 6 bulan `< 200`.

12. **`STRAT_12` — Symmetric Bollinger Band Breakout Control (`I29`, Pembanding Null TA Klasik)**
    - **Alasan Ekonomi:** Kontrol transparan dari literatur TA klasik (`S06`, `S20`) untuk membandingkan apakah strategi berbasis mekanisme (`STRAT_01..11`) benar-benar melampaui breakout indikator standar pada kondisi biaya & batas live identik.
    - **Aturan Eksak:** Hanya sesi aktif (`07:00 <= UTC < 18:00`). Hitung `SMA(bb_len)` & `SD(bb_len)` kausal. `BUY` pada bar fresh breakout `close[t] > SMA + bb_k * SD` (dengan `close[t-1] <= upper[t-1]`); `SELL` pada `close[t] < SMA - bb_k * SD` (fresh). `SL = 1.5 * ATR14[t]` (tetap), `TP = rr * SL`.
    - **3 Parameter (8 grid):** `bb_len in {20, 40}`, `bb_k in {2.0, 2.5}`, `rr in {2.0, 2.5}`.
    - **Syarat Gagal Spesifik:** Diprediksi gagal berdasarkan `S06` & `S20`; menjadi tolok ukur kejujuran bagi `STRAT_01..11`.
