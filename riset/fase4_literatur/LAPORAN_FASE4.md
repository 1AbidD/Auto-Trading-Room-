# LAPORAN FASE 4 — SINTESIS LITERATUR KRITIS & SKEPTIS (XAUUSD M5)

**Agen:** `literatur` | **Objek Riset:** HFM Desk XAUUSD M5 (`hfm_trading_bot/agent_desk`)  
**Korpus Terverifikasi:** **79 sumber terverifikasi 100%** (**70 paper akademik**, **7 riset institusi**, **2 buku teks kanonik**) — katalog lengkap terstruktur ada di [`riset/sumber.md`](../sumber.md).  
**Reproduksibilitas Sitasi:** Seluruh 79 DOI/arXiv/URL diverifikasi secara programatis (79/79 lulus: 59 CrossRef, 12 arXiv Atom API, 8 HTTP 200) lewat [`verify_citations.py`](verify_citations.py) dengan log bukti [`verified_sources.json`](verified_sources.json).

---

## 1. Kesimpulan Eksekutif (Satu Halaman)

Jika kita menilai arsitektur eksisting proyek — kombinasi sinyal teknikal klasik (`SMA20/50/200`, `MACD`, `RSI`) di timeframe **M5**, rencana taktik breakout/mean-reversion dengan *pending order*, konteks makro harian (`DXY`, `US10Y`, `VIX`), serta **rapat 8 legenda AI** berbasis model lokal 3B (`hfm-trader:3b`, ~60 detik/rapat) — terhadap 79 studi empiris terverifikasi, maka **hipotesis prior yang paling jujur secara ilmiah adalah SANGAT SKEPTIS**:

1. **Prior Keberhasilan Day Trading Ritel M5 Mendekati Nol:** Bukti administratif lintas negara menunjukkan **97%** *day trader* futures persisten rugi bersih (`S55`), **<1%** *day trader* individu konsisten untung (`S54`), dan **74%–89%** akun CFD ritel merugi di bawah audit regulator Uni Eropa (`S56`). Di pasar elektronik modern, trading M5 adalah permainan *negative-sum* (`S57`) melawan HFT berlatensi mikrodetik (`S35`, `S51`).
2. **Analisis Teknikal Klasik (SMA/MACD/RSI) di M5 Terbantah Kuat:** Uji 7.846 aturan TA pada data **5-menit (M5)** dengan kontrol *data snooping* menemukan **0 aturan yang menguntungkan** (`S06`); hal serupa terjadi pada 15 futures komoditas termasuk emas (`S07`) dan uji *False Discovery Rate* pasca-biaya (`S09`).
3. **Efek London Gold Fix Pra-2015 Sudah Direformasi:** Kebocoran informasi London PM Fix (`S10`) terjadi pada sistem telepon tertutup pra-20 Maret 2015. Reformasi ke lelang elektronik transparan **LBMA Gold Price** (`S15`) secara empiris memangkas asimetri informasi tersebut (`S11`).
4. **Trading Berita Makro (NFP/CPI/FOMC) & Fitur Makro Harian Tidak Cocok untuk M5:** Penyesuaian harga emas terhadap kejutan NFP/CPI terjadi dalam **detik hingga 1–2 menit** (`S33`, `S35`) — bar M5 yang sudah tutup terlambat total. Sementara itu, hubungan emas dengan DXY & US Real Yields (TIPS 10Y) adalah atribusi mingguan/bulanan (`S43`) yang mengalami **structural break berat pada 2022–2026** akibat akumulasi bank sentral dan geopolitik (`S44`, `S45`).
5. **Satu-Satunya Fenomena Intraday Emas yang Benar-Benar Terbukti adalah Struktur Volatilitas & Sesi — BUKAN Arah Harga M5:** Periodisitas volatilitas diurnal berbentuk U (`S23`, `S24`, `S31`), dominasi *price discovery* COMEX New York vs London (`S12`), klastering volatilitas (`S25`, `S26`, `S28`, `S29`), serta efek volatilitas asimetris terbalik emas (`S27`) terbukti kuat. Namun, **meramal volatilitas berguna untuk manajemen risiko, penyaringan sesi, dan *sizing* — tidak otomatis menghasilkan alpha arah positif setelah spread**.
6. **Rapat 8 Legenda AI (`hfm-trader:3b`) Berhadapan dengan 5 Tembok Bukti Empiris:** (a) Uji jangka panjang 20 tahun/100+ simbol (**FINSABER**, `S75`) membuktikan keunggulan agen LLM trading runtuh dan kalah dari *Buy-and-Hold*; (b) *look-ahead bias* & memorisasi membuat backtest dalam rentang latih tidak sah (`S72`–`S74`); (c) debat multi-agen homogen jatuh ke ***sycophancy* & *tyranny of the majority*** (`S76`–`S78`); (d) **non-determinisme** tinggi bahkan pada setelan deterministik (`S79`); dan (e) **latensi ~60 detik** (= 20% panjang bar M5) ditambah kapasitas model kecil **3B** (`S66`) tanpa teks berita aktual.

---

## 2. Sintesis Kritis PRO vs KONTRA per Topik (9 Topik Wajib)

### Topik 1 — Momentum & Mean-Reversion/Reversal Intraday Emas (`S01`–`S09`)
- **Bukti PRO (dan batas berlakunya):**
  - *Market intraday momentum* terbukti lintas indeks ekuitas (`S01`) dan >60 kontrak futures global termasuk emas (`S02`): return awal/sepanjang hari memprediksi return **30 menit terakhir sebelum penutupan**, dipicu mekanisme *short gamma hedging* institusional.
  - Dekomposisi *realized semivariance* intraday mampu memperbaiki pemisahan tren vs pembalikan pada *time-series momentum* portofolio komoditas (`S03`).
- **Bukti KONTRA:**
  - Efek `S01`–`S02` bersifat spesifik jendela penutupan pasar (*close 30m*), bukan sinyal sepanjang hari tiap 5 menit; `S02` sendiri mengecualikan biaya transaksi di baseline dan menegaskan hanya layak pada spread futures institusional.
  - Pada sinyal teknikal klasik (MA, oscillator, filter), **0 dari 7.846 aturan** bertahan pada data **5-menit** setelah koreksi *data snooping* (`S06`); >7.000 aturan timing gagal konsisten di 15 futures komoditas termasuk emas (`S07`); profitabilitas 30-menit yang sempat ada di era 1983–2000 meluruh drastis di 2001–2007 (`S08`); dan uji FDR membuktikan investor tidak bisa memilih pemenang secara *ex-ante* serta biaya rendah langsung menghapus profit (`S04`, `S05`, `S09`).
- **Implikasi XAUUSD M5:** Jangan berharap *edge* dari indikator arah M5 generik sepanjang hari. Jika momentum atau reversal intraday diuji di Fase 5, wajib dibatasi pada **jendela transisi/penutupan sesi berdasar mekanisme aliran institusional** dengan horizon pegang lebih lebar agar return melampaui biaya spread.

### Topik 2 — Efek Sesi (Asia, London, NY) & London Gold Fix / LBMA Gold Price (`S10`–`S16`)
- **Bukti PRO:**
  - Struktur likuiditas dan *price discovery* emas sangat tidak seragam sepanjang 24 jam: **COMEX New York mendominasi *price discovery* rata-rata** meski volume OTC London >10x lipat (`S12`), pasar AS memimpin sesi Asia (`S13`), dan puncak likuiditas global terjadi di **overlap London–NY** (`S16`).
  - Efek *clientele* antar sesi (*overnight vs intraday tug-of-war*, `S14`) memberi landasan teoretis untuk menguji apakah drift tipis sesi Asia berbalik (*fade*) atau berlanjut saat likuiditas London/NY masuk.
  - Sebelum 2015, London PM Gold Fixing memang menunjukkan kebocoran informasi masif (`S10`).
- **Bukti KONTRA:**
  - Reformasi **20 Maret 2015** mengganti konferensi telepon tertutup menjadi lelang elektronik transparan **LBMA Gold Price** pada 10:30 & 15:00 waktu London (`S15`). Studi empiris pasca-reformasi (`S11`) membuktikan transparansi lelang memangkas asimetri informasi lama dan memperbaiki kualitas pasar derivatif terkait — sehingga **narasi "trading kebocoran London Fix" adalah mitos kadaluarsa pra-2015**.
  - Selain itu, jam fix mengikuti **waktu London (GMT/BST)** dan jam COMEX mengikuti **waktu New York (EST/EDT)** — hardcoding jam UTC statis (seperti bug DST yang diaudit `@penyanggah` di kode eksisting) langsung merusak pengujian efek sesi!
- **Implikasi XAUUSD M5:** Efek sesi adalah **kandidat fitur rezim/kondisional yang sah** (membedakan Asia tipis vs London open vs overlap London–NY), tetapi hipotesis "anomali London Fix" wajib diuji dengan prior skeptis tinggi dan konversi zona waktu sadar DST Eropa/AS/UK.

### Topik 3 — Strategi Breakout (ORB, Volatility Squeeze, Donchian/ATR) & Kegagalannya (`S17`–`S22`)
- **Bukti PRO:**
  - *Trend-following* / breakout berbasis arah tren lintas puluhan pasar futures termasuk emas memiliki bukti terkuat selama >1 abad (`S21`, `S22`), **tetapi pada horizon 1–12 bulan** dengan diversifikasi portofolio multi-aset.
  - *Opening Range Breakout* (ORB) mencatat profitabilitas bersyarat pada futures minyak mentah di rezim ekspansi volatilitas (`S17`) dan pada saham AS M5 *jika* dibatasi ketat ke 20 "Stocks in Play" berkatalis volume abnormal dari >7.000 saham (`S18`).
- **Bukti KONTRA:**
  - **Bollinger Bands breakout** kalah konsisten terhadap *buy-and-hold* setelah biaya transaksi (`S20`).
  - **Trading range / channel breakout** sederhana gagal total pada sampel *out-of-sample* pasca-publikasi dan pasca-biaya (`S19`, `S06`, `S07`).
  - Keberhasilan ORB M5 pada `S18` **bergantung mutlak pada seleksi cross-sectional katalis saham** (tidak tersedia pada aset tunggal XAUUSD!) dan replikasi independen menunjukkan profit ORB lenyap cepat oleh *slippage* order stop-market tepat saat momentum meledak.
  - Di aset tunggal M5, mayoritas hari adalah non-trending/ranging (*whipsaw* tinggi, *win rate* rendah ~30%–40%), sehingga breakout mentah tanpa filter rezim ekspansi volatilitas hampir pasti menjadi mesin pembakar spread.
- **Implikasi XAUUSD M5:** Jika strategi breakout masuk dalam 30 ide Fase 5, **wajib diuji berdampingan dengan versi kebalikannya (*false-breakout / sweep fade*)**, wajib memodelkan *slippage* tambahan pada *stop order* breakout, dan wajib menghindari optimasi banyak parameter lookback.

### Topik 4 — Klastering Volatilitas (GARCH, HAR-RV, Intraday U-Shape, Regime Switching) (`S23`–`S29`)
- **Bukti PRO (Paling Kuat di Seluruh Korpus):**
  - Volatilitas 5-menit menunjukkan **periodisitas diurnal berbentuk U/multi-puncak** mengikuti jam buka-tutup pasar global (`S23`, `S24`, `S31`).
  - Klastering dan *long memory* volatilitas emas sangat kuat dan dapat diramal dengan baik oleh **HAR-RV** (`S25`, `S29`) serta **Markov Regime-Switching GARCH** (`S28`), melampaui model volatilitas statis satu-rezim (`S26`).
  - **Temuan unik emas (`S27`):** Emas memiliki **efek volatilitas asimetris terbalik (*inverted leverage effect*)** — lonjakan harga *naik* tajam memicu volatilitas lebih tinggi dibanding kejatuhan harga berukuran sama akibat sifat *safe haven*.
- **Bukti KONTRA (Batas Pemanfaatan):**
  - Seluruh literatur `S23`–`S29` membuktikan **volatilitas (varians) dapat diramal**, **BUKAN arah return berikutnya**! Peramalan volatilitas tidak otomatis menghasilkan strategi arah ber-expectancy positif.
  - Menggunakan threshold ATR atau persentase pergerakan mentah yang seragam sepanjang hari (mis. `atr_pct > 3.5` atau batas ATR tetap di semua sesi) secara metodologis salah karena mencampur komponen diurnal deterministik dengan rezim volatilitas abnormal (`S23`, `S24`).
- **Implikasi XAUUSD M5:** Ini adalah **fondasi rekayasa terkuat untuk Fase 5**: gunakan normalisasi volatilitas berdasarkan jam (*time-of-day normalized volatility* / rasio volatilitas jangka pendek vs HAR/harian) untuk (1) penyaringan rezim mati vs ekspansi, (2) penyesuaian jarak SL/TP (termasuk mewaspadai asimetri risiko *short* saat lonjakan bullish emas `S27`), dan (3) pengendalian risiko *drawdown*.

### Topik 5 — Reaksi Harga Emas terhadap Rilis Berita Makro: NFP, CPI, FOMC (`S30`–`S37`)
- **Bukti PRO:**
  - Emas adalah komoditas yang paling sensitif terhadap kejutan makro AS terjadwal (`S32`), khususnya **NFP (employment), CPI, GDP, Durable Goods, dan FOMC** (`S30`, `S31`, `S33`), dengan amplifikasi volatilitas seiring tingkat ketidaksepakatan analis (`S34`).
- **Bukti KONTRA (Fatal bagi Trading Berita di M5):**
  - Pada data frekuensi tinggi COMEX, **sebagian besar *price discovery* dan lompatan harga (*jump*) akibat NFP/CPI selesai dalam detik hingga 1–2 menit pertama** (`S33`). Di era perdagangan algoritmik modern, mesin HFT menyerap kejutan berita dalam **milidetik** dan menyapu semua *stale quotes* (`S35`, `S51`).
  - Memasuki pasar pada *open* candle M5 berikutnya (menit ke-5) — apalagi setelah rapat LLM 60 detik (menit ke-6!) — berarti trader ritel hanya menelan *aftershock* volatilitas acak dan spread yang melebar ekstrem!
  - Bahkan anomali kalender FOMC yang dulu sangat terkenal (*Pre-FOMC Announcement Drift*, `S36`) telah **menghilang secara out-of-sample pasca-2015** (`S37`).
- **Implikasi XAUUSD M5:** Berita makro berdampak tinggi (NFP, CPI, FOMC) **BUKAN sumber sinyal entry M5** bagi bot ritel, melainkan **sumber *jump risk* dan *spread blow-up*** yang wajib ditangani sebagai **jendela blackout ketat** (dan dievaluasi terpisah di Fase 2 & Fase 5 apakah *post-news exhaustion* 15–60 menit setelahnya memiliki efek nyata atau juga noise).

### Topik 6 — Hubungan Emas dengan DXY & US Real Yields (TIPS 10Y) & Ketidakstabilan Rezim (`S38`–`S45`)
- **Bukti PRO (Periode Historis Tertentu & Horizon Makro):**
  - Secara tradisional dalam horizon mingguan–tahunan (khususnya 1997–2021), emas menunjukkan korelasi negatif kuat terhadap **US Real Yields (TIPS 10Y)** (`S40`, `S42`) dan bertindak sebagai *hedge* terhadap USD (`S38`) serta *safe haven* jangka pendek (~15 hari) saat kejatuhan ekstrem ekuitas (`S39`).
- **Bukti KONTRA (Ketidakstabilan Rezim & Ketidakcocokan M5):**
  - Korelasi emas–USD sudah sejak awal terbukti **sangat bervariasi antar waktu (*time-varying*)** (`S38`, `S41`), dan emas gagal sebagai lindung nilai inflasi andal dalam horizon investasi praktis (`S40`).
  - **Structural Break 2022–2026:** Laporan **ECB Financial Stability Review (Mei 2025, `S44`)** dan **BIS Working Paper No. 1380 (Oktober 2026, `S45`)** membuktikan patahnya hubungan klasik emas–US Real Yields pada 2022–2026: emas mencetak rekor demi rekor saat suku bunga riil tinggi akibat pembelian struktural bank sentral dan risiko geopolitik (*state-dependent* terhadap kondisi finansial global). Model atribusi WGC GRAM (`S43`) pun beroperasi pada frekuensi **mingguan/bulanan** (*ex-post*), bukan prediktif M5, dan mencatat residual besar tak-terjelaskan.
  - **Bahaya Look-Ahead di M5:** Memasukkan kolom `dxy`, `us10y`, `vix` berfrekuensi harian ke bar M5 (seperti di dataset lama proyek) menyebabkan **kebocoran masa depan fatal** jika nilai *close* harian AS dipakai pada bar Asia/London di hari yang sama!
- **Implikasi XAUUSD M5:** **Jangan pernah gunakan fitur makro harian mentah di M5 tanpa lag publikasi T-1 yang terverifikasi ketat (dan bahkan dengan lag T-1, daya prediksi arah M5 sangat lemah & tidak stasioner antar rezim 2016–2021 vs 2022–2026).**

### Topik 7 — Biaya Transaksi, Bid-Ask Bounce, Adverse Selection & Erosi Alpha 1m–5m (`S46`–`S57`)
- **Bukti EMPIRIS KUAT (Seluruhnya Mengarah ke Erosi Alpha Ekstrem di M5):**
  - **Bid-Ask Bounce (`S46`):** Pasar acak murni menghasilkan autokorelasi negatif artifisial karena pantulan Bid–Ask — menciptakan ilusi *mean-reversion* palsu di M1–M5 jika spread tidak dimodelkan benar.
  - **Adverse Selection & Limit-Order Non-Fill Bias (`S47`, `S48`, `S49`):** Order pasif (*limit order*) menderita seleksi merugikan: paling sering terisi ketika arus terinformasi menembus harga melawan kita, dan paling sering **gagal terisi** ketika harga langsung bergerak menguntungkan. Backtest naif yang menganggap *touch = fill* (`S49`) — atau menilai *pending order* seperti *market order* di `close[t]` — menghasilkan bias positif artifisial besar!
  - **Ketiadaan Data Order Book & Dominasi HFT (`S50`, `S51`):** Prediktabilitas sejati di 10 detik–5 menit didorong *Order Flow Imbalance* (OFI) di LOB (`S50`) yang dikuasai HFT (`S51`) dan sama sekali tidak terlihat di OHLC MT5 ritel.
  - **Erosi Turnover (`S52`, `S53`) & Base Rate Ritel (`S54`, `S55`, `S56`, `S57`):** Strategi *high-turnover* hampir semuanya mati sesudah biaya transaksi dan *implementation shortfall* riil (`S52`, `S53`). Dengan batas live 5 entry/hari (~100 trade/bulan) dan spread XAUUSD ritel hingga 80 point ($0,80/oz), strategi M5 membutuhkan rata-rata profit kotor per trade yang jauh melampaui *cost-to-ATR ratio* normal bar M5!
- **Implikasi XAUUSD M5:** Di Fase 5, **kurangi frekuensi transaksi secara drastis** (lebih sedikit trade berkualitas tinggi pada horizon pegang multi-jam lebih realistis secara matematis daripada scalping 1–3 bar M5), dan gunakan **3 skenario biaya Fase 2 (normal, buruk, sangat buruk)** serta simulasi *non-fill* & *penetration* realistis untuk limit/stop order.

### Topik 8 — Overfitting Backtest & Multiple Testing (`S58`–`S65`)
- **Konsensus Metodologi TERBUKTI:**
  - Menguji banyak aturan/parameter pada sampel terbatas hampir pasti melahirkan *false discovery* (`S61`, `S64`). Ambang klasik $t > 2{,}0$ ($p < 0{,}05$) **tidak lagi sah** di bawah *multiple testing*; Harvey, Liu & Zhu (`S64`) merekomendasikan ambang **$t > 3{,}0$** untuk klaim sinyal baru.
  - Kontrol bias seleksi wajib menggunakan kombinasi: **White's Reality Check** (`S58`), **Hansen's SPA** (`S59`), **Romano–Wolf StepM** (`S60`), **Deflated Sharpe Ratio / DSR** (`S62`) yang mengoreksi jumlah percobaan $N$ dan non-normalitas (*skewness/kurtosis*), serta **Probability of Backtest Overfitting / PBO via CSCV** (`S63`).
  - Walk-forward standar tanpa *purging* dan *embargo* rentan bocor saat label posisi (mis. horizon 48 bar = 4 jam) tumpang-tindih melintasi batas latih–uji (`S65`).
- **Implikasi Fase 5 & 7:** Setiap satu pun percobaan (termasuk yang gagal!) **WAJIB dicatat di `riset/percobaan.csv`** agar nilai $N$ pada perhitungan DSR jujur; strategi dibatasi maksimal **3 parameter**, dipilih lewat *purged walk-forward* berjeda, dan data holdout 6 bulan dikunci ketat hingga Fase 7 dibuka tepat satu kali.

### Topik 9 — Agen LLM untuk Trading & Penelitian Kritis yang Membongkarnya (`S66`–`S79`)
- **Bukti PRO (Terbatas & Sangat Bersyarat):**
  - Model frontier besar (GPT-4) dapat mengekstrak sentimen dari **teks berita korporasi saham small-cap** pasca-cutoff (`S66`), namun efeknya merosot seiring ukuran model mengecil dan meluruh seiring adopsi LLM.
  - Kerangka arsitektur seperti **FinGPT** (`S67`), **FinMem** (`S68`), **FinCon** (`S69`), **StockAgent** (`S70`), dan **TradingAgents** (`S71` — dengan debat Bull/Bear dan tim risiko yang mirip rapat 8 legenda proyek ini) melaporkan hasil positif pada backtest **saham harian** dengan jendela sangat pendek (3–6 bulan) pada 3–6 saham mega-cap atau pasar simulasi.
- **Bukti KONTRA (Sangat Berat & Langsung Relevan):**
  - **Runtuh di Uji Jangka Panjang — FINSABER (`S75`):** Saat diuji ulang bebas *survivorship bias* di 100+ simbol selama 20 tahun (2004–2024), performa agen LLM (`S68`, FinAgent) **runtuh dan kalah dari *Buy-and-Hold***; terlalu konservatif di *bull market* dan terlalu agresif di *bear market*.
  - **Kontaminasi Look-Ahead & Memorisasi (`S72`, `S73`, `S74`):** LLM menghafal data finansial dalam rentang latihnya; prompt maupun *masking* gagal menghentikan kebocoran; kemampuan prediksi *in-training-window* bersifat *non-identified*.
  - **Kegagalan Debat Multi-Agen (`S76`, `S77`, `S78`):** LLM mengalami ***sycophancy*** (`S76`); protokol *Multi-Agent Debate* (MAD) tidak andal mengalahkan baseline prompting tunggal yang jauh lebih murah (`S77`); dan agen homogen yang berbagi bobot/data latih sama jatuh ke ***"tyranny of the majority"* / *herding*** (`S78`).
  - **Non-Determinisme (`S79`):** Bahkan pada pengaturan "deterministik" (`temperature=0`), variasi akurasi antar run mencapai hingga 15% dan jurang *best–worst* mencapai 70% — menimbulkan risiko rekomendasi berubah antara BUY/SELL/HOLD pada candle M5 identik.
  - **Mismatch Skala & Latensi (`S66`, `S71`, `S51`):** `hfm-trader:3b` hanyalah model **3B** (jauh di bawah kapasitas penalaran model frontier `S66`), tidak memiliki berita fundamental unik setiap 5 menit, dan rapat 8 legenda memakan **~60 detik** — tertinggal jauh dari dinamika mikrostruktur M5 (`S33`, `S35`, `S51`).

---

## 3. Section Khusus Kontra-Bukti untuk 5 Klaim/Strategi Utama

| # | Klaim / Strategi yang Disanggah | Inti Kontra-Bukti Empiris | Sumber Kunci | Dampak Langsung ke Sistem HFM Desk |
|---|---|---|---|---|
| **1** | **TA Klasik (`SMA20/50/200`, `MACD`, `RSI`) di M5 menghasilkan alpha bersih** | 0 dari 7.846 aturan TA lolos uji *data snooping* di data **5-menit** (`S06`); >7.000 aturan gagal di 15 futures komoditas termasuk emas (`S07`); ketiadaan persistensi *ex-ante* & profit terhapus biaya rendah (`S09`, `S04`, `S19`); *mean-reversion* RSI di M5 rawan ilusi *bid-ask bounce* (`S46`). | `S04`, `S05`, `S06`, `S07`, `S09`, `S19`, `S46`, `S50` | Sinyal `run_desk_quant` saat ini memiliki prior teoretis sangat rendah; wajib dibongkar tanpa ampun terhadap entry acak di Fase 3. |
| **2** | **Breakout Intraday (ORB, Bollinger Squeeze, Donchian/ATR) profitabel di XAUUSD M5** | Bollinger breakout kalah dari *buy-and-hold* pasca-biaya (`S20`); channel breakout mati OOS pasca-publikasi (`S19`); ORB M5 (`S18`) hanya bekerja lewat seleksi cross-sectional >7.000 saham "Stocks in Play" (mustahil di XAUUSD tunggal) dan hancur oleh *slippage* stop-market; *trend-following* sejati (`S21`–`S22`) berada di horizon **1–12 bulan**, bukan 5 menit. | `S06`, `S07`, `S18`, `S19`, `S20`, `S21`, `S22`, `S49` | Strategi breakout M5 tidak boleh diasumsikan positif; wajib uji *slippage* stop order dan dibandingkan dengan strategi *false-breakout fade*. |
| **3** | **Anomali kebocoran London Gold Fix masih dapat ditradingkan di M5 saat ini** | Kebocoran masif (`S10`) hanya terjadi pada sistem telepon tertutup 5 bank **sebelum 20 Maret 2015**. Reformasi elektronik **LBMA Gold Price** (`S15`) secara empiris memangkas asimetri informasi dan memperbaiki efisiensi derivatif terkait (`S11`); harga juga dipimpin COMEX NY (`S12`) dan jam fix bergeser 1 jam saat DST London. | `S11`, `S12`, `S15` (mengontraskan `S10`) | Jangan merancang strategi berbasis asumsi kebocoran fix lama; jika jam 10:30/15:00 London diuji di Fase 5, wajib sadar DST London dan berprior skeptis. |
| **4** | **Fitur makro harian (`DXY`, `US10Y`/TIPS, `VIX`) & rilis berita (NFP/CPI/FOMC) dapat memprediksi bar M5** | Reaksi harga emas atas NFP/CPI selesai dalam **milidetik–2 menit** (`S33`, `S35`) — bar M5 terlambat total; *pre-FOMC drift* (`S36`) sudah hilang pasca-2015 (`S37`); korelasi emas–TIPS/DXY bersifat atribusi mingguan/bulanan (`S43`) dan mengalami **structural break 2022–2026** (`S44`, `S45`, `S38`, `S40`). Fitur harian di M5 juga sangat rentan *look-ahead bias*. | `S33`, `S35`, `S37`, `S38`, `S40`, `S43`, `S44`, `S45` | Buang fitur makro harian jika terbukti bocor di Fase 1; perlakukan NFP/CPI/FOMC sebagai **blackout risiko**, bukan peluang entry M5. |
| **5** | **Rapat Debat Multi-Agen 8 Legenda AI (`hfm-trader:3b`) meningkatkan kualitas sinyal M5** | Uji 20 tahun/100+ simbol **FINSABER** (`S75`) menunjukkan agen LLM trading kalah dari *Buy-and-Hold* & gagal rezim; kontaminasi pra-latih/fine-tune membatalkan validitas backtest (`S72`–`S74`); debat agen homogen memicu ***sycophancy* & *tyranny of the majority*** (`S76`–`S78`); non-determinisme akut (`S79`); model 3B lemah (`S66`) dan latensi 60 detik merusak eksekusi M5 (`S51`). | `S66`, `S71`, `S72`, `S73`, `S74`, `S75`, `S76`, `S77`, `S78`, `S79` | Wajib diuji kejam di Fase 6 terhadap **penyaring acak jumlah lolos sama** dan **1 AI tunggal**; ukur keseragaman opini 8 legenda & konsistensi pengulangan! |

---

## 4. Matriks Status Bukti Literatur (Label Resmi `BRIEF.md`)

| Klaim / Hipotesis | Label Status | Dukungan Sumber (Pro vs Kontra) | Alasan & Batas Bukti |
|---|---|---|---|
| **TA klasik (SMA/MACD/RSI) di M5 memberi alpha positif pasca-biaya** | `TERBANTAH` | Pro: 0 (di M5 modern) · Kontra: 7 (`S04`, `S06`, `S07`, `S09`, `S19`, `S46`, `S52`) | 0/7.846 aturan lolos di 5-menit (`S06`), gagal di futures komoditas/emas (`S07`), musnah oleh biaya (`S09`, `S52`). |
| **Volatilitas intraday emas berpola diurnal (U-shape), berklaster, regime-switching, & asimetris terbalik** | `TERBUKTI` | Pro: 8 (`S12`, `S23`, `S24`, `S25`, `S26`, `S27`, `S28`, `S29`) · Kontra: 0 | Konsensus empiris terkuat lintas dekade & metode; berguna untuk risiko/filter/SL-TP, **bukan sinyal arah langsung**. |
| **Harga emas menyerap kejutan NFP/CPI/FOMC lebih cepat dari jendela 1 bar M5** | `TERBUKTI` | Pro: 5 (`S30`, `S31`, `S33`, `S34`, `S35`) · Kontra: 0 | Penyesuaian harga selesai dalam detik hingga 1–2 menit (`S33`, `S35`); M5 ritel terlambat dan hanya menelan *spread blow-up*. |
| **Anomali kebocoran London Gold Fix masih menguntungkan pasca-reformasi 2015** | `TERBANTAH` | Pro: 1 pra-2015 (`S10`) · Kontra: 2 pasca-2015 (`S11`, `S15`) | Lelang elektronik LBMA Gold Price sejak 20 Maret 2015 memitigasi kebocoran konferensi telepon lama. |
| **Korelasi emas vs DXY & US Real Yields (TIPS 10Y) stabil dan berguna sebagai prediktor M5** | `TERBANTAH` | Pro: 2 makro pra-2022 (`S40`, `S42`) · Kontra: 6 (`S38`, `S40`, `S41`, `S43`, `S44`, `S45`) | Korelasi *time-varying* dan mengalami *structural break* besar 2022–2026 (ECB `S44`, BIS `S45`); skala mingguan/bulanan, bukan M5. |
| **Breakout intraday (ORB / Bollinger / Donchian) aset tunggal M5 menguntungkan pasca-biaya** | `LEMAH` | Pro: 2 bersyarat (`S17`, `S18`) · Kontra: 5 (`S06`, `S07`, `S19`, `S20`, `S53`) | Hanya muncul bersyarat pada *Stocks in Play* lintas 7.000 saham (`S18`) atau rezim ekspansi spesifik (`S17`); rapuh terhadap *whipsaw* & *slippage* stop-market. |
| **Momentum / reversal intraday spesifik jendela sesi (London open / NY close / Asia sweep) di XAUUSD M5 pasca-biaya HFM** | `BELUM DIKETAHUI` | Pro: 4 tak-langsung (`S01`, `S02`, `S03`, `S14`) · Kontra: 3 biaya/HFT (`S51`, `S52`, `S53`) | Mekanisme aliran institusional ada di futures (`S02`, `S12`), **namun belum ada bukti bersih pada CFD ritel XAUUSD M5 pasca-spread HFM** — ini sasaran utama uji empiris Fase 5! |
| **Biaya transaksi, *adverse selection* limit order, & *turnover* tinggi menghapus mayoritas alpha M5** | `TERBUKTI` | Pro: 12 (`S46`–`S57`) · Kontra: 0 | Fondasi teori & bukti empiris mikrostruktur dan data akun riil (74%–97% ritel rugi). |
| **Backtest tanpa DSR, PBO, dan *purged CV* rentan *false discovery* parah** | `TERBUKTI` | Pro: 8 (`S58`–`S65`) · Kontra: 0 | Wajib diterapkan penuh di Fase 5 & 7 beserta pencatatan total percobaan $N$. |
| **Agen LLM multi-agen (debat 8 legenda, model 3B) memberi alpha bersih di atas baseline pada XAUUSD M5** | `KLAIM SAJA` *(condong `TERBANTAH` secara literatur umum; uji lokal di Fase 6)* | Pro: 4 harian/pendek (`S67`–`S71`) · Kontra: 8 (`S66`, `S72`–`S79`) | Klaim positif hanya di saham harian jendela 3–6 bulan (`S68`, `S71`), runtuh di FINSABER 20 tahun (`S75`), dan diterpa *look-ahead*, *sycophancy*, *herding*, non-determinisme, & latensi 60 detik. |

---

## 5. Implikasi Langsung bagi Desain 30 Ide Strategi di Fase 5

Berdasarkan bukti literatur di atas (dan menyelaraskan aturan `riset/BRIEF.md`: 30 ide -> saring maks 12 -> maks 3 parameter/strategi -> maks 3 kandidat), berikut pedoman operasional langsung untuk agen `kuant`:

1. **Prioritaskan Kategori Ide yang Punya Mekanisme Ekonomi Nyata (Bukan Optimasi Indikator Lag):**
   - **A. Transisi Sesi & Likuiditas (sadar DST Eropa/UK/AS, `S12`, `S13`, `S14`, `S16`):** Mis. *Asian Range Sweep / Fakeout Reversal* di London Open, *London-to-NY Overlap Continuation vs Exhaustion*, *NY Close Last-30m/60m Hedging Momentum* (`S01`, `S02`), serta *Overnight/Asia vs NY Tug-of-War* (`S14`).
   - **B. Kondisional Volatilitas Ter-Normalisasi Waktu-Hari (`S23`, `S24`, `S25`, `S27`, `S28`, `S29`):** Mis. kompresi/ekspansi menggunakan rasio volatilitas jangka pendek terhadap *time-of-day baseline* (bukan ATR mentah), *volatility regime filter* berbasis proxy HAR-RV (RV 1h / 1d / 5d), serta pemisahan aturan/SL-TP asimetris BUY vs SELL mengingat *inverted leverage effect* emas (`S27`).
   - **C. Horizon Pegang Multi-Jam (Rendah Turnover, `S21`, `S52`, `S53`):** Karena spread XAUUSD ritel membunuh target kecil 1–3 bar M5, sertakan ide sinyal entry di M5/M15 yang menyaring *pullback* searah tren H1/H4/D1 dengan target pegang beberapa jam hingga akhir sesi — menekan *turnover* sehingga rasio biaya terhadap *expected range* masuk akal.
   - **D. Pasca-Shock / Exhaustion Setelah Blackout Berita (`S31`, `S33`, `S34`):** Jendela blackout keras saat rilis NFP/CPI/FOMC (jangan masuk di bar rilis!), lalu uji secara terpisah apakah *post-shock overreaction fade* atau *drift* 15–60 menit pasca-rilis bertahan setelah spread kembali normal.
   - **E. Kontrol/Pembanding Null Wajib:** Masukkan 2–3 varian sederhana dari sinyal eksisting (`SMA/MACD/RSI`, Bollinger breakout, ORB polos) **semata-mata sebagai pembanding transparan** agar terukur apakah ide berbasis mekanisme benar-benar mengungguli TA klasik & entry acak.
2. **Dilarang Masuk Desain Fase 5:**
   - Fitur harian `dxy`, `us10y`, `vix` tanpa verifikasi *timestamp* publikasi (risiko *look-ahead* + *structural break* 2022–2026 `S44`, `S45`).
   - Trading langsung pada bar rilis NFP/CPI/FOMC (`S33`, `S35`).
   - Strategi *mean-reversion* mikro 1–2 bar M5 tanpa pemodelan *bid-ask bounce* (`S46`) dan *limit-order non-fill/adverse selection* (`S48`, `S49`).
3. **Protokol Statistik & Eksekusi Anti-Overfitting Wajib (`S58`–`S65`, `S48`–`S53`):**
   - Catat **semua** 30 ide dan seluruh konfigurasi yang diuji di `riset/percobaan.csv` untuk menghitung jumlah percobaan jujur $N$ pada **DSR (`S62`)**.
   - Terapkan **Purged & Embargoed Walk-Forward** (`S65`) — jeda (*embargo*) minimal selebar horizon pegang maksimum posisi (mis. ≥48 bar M5 = 4 jam, atau 1 hari perdagangan bersih) antara data latih dan uji.
   - Wajib lolos **PBO (CSCV) (`S63`)**, **DSR (`S62`)**, **Hansen SPA / White RC (`S58`, `S59`)**, ambang skeptis *multiple testing* (bandingkan terhadap $t > 3{,}0$ dari `S64`), **block bootstrap 95% CI**, dan uji stres biaya 2x + entry telat 1 candle + buang 5 trade terbaik.
   - Pisahkan uji *exit* (`SL/TP` tetap vs *trailing* vs batas waktu / *triple-barrier* `S65`), dan **modelkan *limit/stop order* secara realistis** (wajib menembus harga limit melewati spread untuk *fill*, dan masukkan *slippage* negatif pada *stop order* breakout `S49`, `S18`).

---

## 6. Implikasi Langsung bagi Evaluasi AI di Fase 6 (`hfm-trader:3b` & Rapat 8 Legenda)

Sintesis literatur `S66`–`S79` beresonansi langsung dengan temuan audit kode awal `@penyanggah` (papan pesan #7) dan menetapkan syarat uji keras bagi agen `ai`:

1. **Karantina Wajib Periode Tercemar Latih (`S72`, `S73`, `S74`):** Karena `hfm-trader:3b` dilatih (GRPO/LoRA) dari `XAUUSD_10Y_RL.csv.gz` (dan audit awal menunjukkan split 85/15 per-TF tanpa *purge*), **setiap hasil evaluasi `hfm-trader:3b` pada rentang data yang pernah disentuh latih bersifat *non-identified* dan tercemar memorisasi (`S74`)**. Pisahkan secara tegas hasil pada zona tercemar vs zona bersih pasca-latih!
2. **Uji Eksperimental *Sycophancy* & *Tyranny of the Majority* (`S76`, `S77`, `S78`):** Karena kedelapan legenda menggunakan **satu bobot model homogen `hfm-trader:3b` yang sama**, ukur secara kuantitatif pada Fase 6:
   - *Inter-legend agreement rate*, entropi suara 8 legenda, dan korelasi keputusan antar legenda — apakah mereka benar-benar independen atau sekadar *echo chamber*?
   - Apakah membalik urutan bicara atau menyuntikkan framing sinyal awal mengubah mayoritas suara (*sycophancy test*, `S76`)?
3. **Uji *Non-Determinism* (`S79`):** Ulangi prompt rapat identik minimal $N = 5$–$10$ kali pada sampel 30–50 momen M5 dan hitung metrik **`TARa@N`** (persentase konsistensi keputusan final BUY/SELL/HOLD) sebagaimana Atil et al. (`S79`). Jika keputusan sering berbalik pada input identik, rapat 8 legenda gagal standar reliabilitas operasional.
4. **Uji Ablasi 5 Kondisi + Analisis Rezim Bull/Bear (`S75`, `S77`):** Jalankan perbandingan paralel pada momen yang sama: `(a)` sinyal quant saja, `(b)` penyaring acak dengan tingkat kelolosan persis sama, `(c)` 1 pemanggilan AI tunggal, `(d)` 8 legenda bobot setara, `(e)` 8 legenda berbobot `scorecard.py` — lalu pecah hasil per rezim *bull* vs *bear* vs *ranging* untuk memeriksa apakah `hfm-trader:3b` mengulang patologi FINSABER (`S75`: terlalu konservatif di *bull*, terlalu agresif di *bear*) dan apakah 8 legenda kalah dari 1 AI tunggal (`S77`) atau penyaring acak!
5. **Audit Biaya Latensi 60 Detik & Daya Uji `scorecard.py` (`S33`, `S35`, `S51`, `S64`):**
   - Uji dampak keterlambatan eksekusi 1 bar M5 (atau ~60 detik *slippage* terhadap *open* bar) akibat durasi rapat 60 detik — pada XAUUSD M5, penundaan 1 menit sering menghapus sisa *drift* jangka pendek.
   - Literatur *multiple testing* & kekuatan uji (`S62`, `S64`) mendukung penuh perhitungan analitik bahwa batas `MIN_SCORES = 20` di `scorecard.py` sangat *underpowered* untuk membedakan skill 0,1R dari kebetulan murni — pembaruan bobot rapor berdasarkan 20 rapat pada dasarnya hanyalah *overfitting* pada *noise* jangka pendek!

---

## 7. Keterbatasan Telaah & Risiko Terbuka (Transparansi Skeptis)

- **Apa yang tidak dicek penuh:** Untuk sebagian paper jurnal komersial yang berbayar (*paywalled*), verifikasi difokuskan pada metadata CrossRef/arXiv, abstrak publik, dan temuan lintas-sitasi yang terkonfirmasi; kami sengaja tidak mengutip angka sub-tabel yang tidak terbuka secara publik. Selain itu, hampir seluruh literatur akademik emas intraday menggunakan data **COMEX GC futures** atau **spot OTC/GLD**, bukan feed CFD ritel HFM M5 secara spesifik — kesenjangan mikrostruktur broker ini wajib dijembatani secara empiris oleh Fase 1, 2, 3, dan 5.
- **Risiko terbesar yang harus disadari:** Seluruh bukti literatur menempatkan probabilitas awal menemukan strategi XAUUSD M5 yang benar-benar lolos uji out-of-sample pasca-biaya skenario buruk pada tingkat **rendah**. Jika hasil Fase 3, 5, 6, dan 7 mengonfirmasi **tidak ada keunggulan bersih** (baik dari quant M5 maupun dari rapat 8 legenda AI), kesimpulan tersebut bukan kegagalan riset — melainkan temuan yang paling konsisten dengan bukti ilmiah terbaik yang ada.
