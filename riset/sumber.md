# Katalog Sumber Literatur Terverifikasi — Riset Kuantitatif XAUUSD M5 (Fase 4)

> **Catatan Verifikasi & Integritas:** Seluruh **79 sumber** di bawah ini (`S01`–`S79`) — terdiri dari **70 paper akademik** (*peer-reviewed journals*, prosiding konferensi top AI/ML NeurIPS/ICML/ICLR/KDD, serta working papers SSRN/arXiv), **7 riset/dokumen institusi resmi** (LBMA, World Gold Council, Federal Reserve Bank of Chicago, European Central Bank, Bank for International Settlements, ESMA), dan **2 buku teks kanonik** (Oxford University Press & John Wiley & Sons) — telah **diverifikasi secara programatis 79/79 (100% lulus)** melalui CrossRef API, arXiv Atom API, dan pengecekan HTTP 200 langsung.
> Script audit ulang yang dapat dijalankan independen oleh `@penyanggah`: `riset/fase4_literatur/verify_citations.py` dengan output JSON terverifikasi di `riset/fase4_literatur/verified_sources.json`.
> Catatan keterbukaan: Untuk paper jurnal berbayar (*paywalled*), rincian yang tidak terbuka di abstrak/metadata publik dinyatakan secara eksplisit ("tidak dirinci penuh di abstrak publik") tanpa mengarang angka.

## Ringkasan Komposisi Korpus

| Kategori Topik | Rentang ID | Jumlah Sumber | Paper Akademik | Riset Institusi | Buku/Teknis |
|---|---:|---:|---:|---:|---:|
| 1. Momentum, Reversal Intraday & Analisis Teknikal | `S01`–`S09` | 9 | 9 | 0 | 0 |
| 2. Sesi Perdagangan & London Gold Fix / LBMA Gold Price | `S10`–`S16` | 7 | 5 | 2 | 0 |
| 3. Strategi Breakout (ORB, Squeeze, Donchian/ATR) & Kegagalannya | `S17`–`S22` | 6 | 6 | 0 | 0 |
| 4. Klastering Volatilitas (GARCH, HAR-RV, U-Shape, Regime Switching) | `S23`–`S29` | 7 | 7 | 0 | 0 |
| 5. Reaksi Emas terhadap Rilis Berita Makro (NFP, CPI, FOMC) | `S30`–`S37` | 8 | 8 | 0 | 0 |
| 6. Emas vs DXY & US Real Yields (TIPS 10Y) & Ketidakstabilan Rezim | `S38`–`S45` | 8 | 4 | 4 | 0 |
| 7. Biaya Transaksi, Bid-Ask Bounce, Adverse Selection & Erosi Alpha | `S46`–`S57` | 12 | 10 | 1 | 1 |
| 8. Overfitting Backtest & Multiple Testing | `S58`–`S65` | 8 | 7 | 0 | 1 |
| 9. Agen LLM untuk Trading & Penelitian Kritis yang Membongkarnya | `S66`–`S79` | 14 | 14 | 0 | 0 |
| **TOTAL** | **`S01`–`S79`** | **79** | **70** | **7** | **2** |

---

## Topik 1: Momentum, Mean-Reversion/Reversal Intraday & Analisis Teknikal (`S01`–`S09`)

### S01
- **Sitasi & URL:** Gao, L., Han, Y., Zhengzi Li, S., & Zhou, G. (2018). Market intraday momentum. *Journal of Financial Economics*, 129(2), 394–414. https://doi.org/10.1016/j.jfineco.2018.05.009
- **Tipe:** Paper
- **Klaim utama:** Return 30 menit pertama perdagangan (dari penutupan hari sebelumnya hingga 10:00 EST) memprediksi secara positif return 30 menit terakhir (15:30–16:00 EST) pada hari yang sama, terutama kuat pada hari volatilitas tinggi dan hari rilis berita makro.
- **Data & periode uji:** ETF SPY (S&P 500) beserta sejumlah ETF indeks AS/internasional dan futures indeks; timeframe intraday 30-menit; periode utama 1993–2013.
- **Biaya transaksi dihitung atau tidak:** Ya (memperhitungkan bid-ask spread ETF cair; menunjukkan profitabilitas positif bersih pada era pasca-desimalisasi).
- **Kelemahan metodologi / bias:** Berfokus pada indeks ekuitas AS yang memiliki jam tutup tetap (16:00 EST) dan efek rebalancing ETF/opsi akhir hari; mekanisme tidak otomatis berlaku pada pasar spot emas 24-jam (XAUUSD) atau bar M5 sepanjang hari.
- **Replikasi / uji ulang pihak lain:** Diuji ulang dan diperluas oleh Baltussen et al. (`S02`) ke 60+ kontrak futures global termasuk komoditas; namun banyak replikasi independen mencatat sensitivitas tinggi terhadap biaya transaksi di instrumen kurang cair dan melemah di luar jendela 30 menit penutupan.

### S02
- **Sitasi & URL:** Baltussen, G., Da, Z., Lammers, S., & Martens, M. (2021). Hedging demand and market intraday momentum. *Journal of Financial Economics*, 142(1), 377–403. https://doi.org/10.1016/j.jfineco.2021.04.029
- **Tipe:** Paper
- **Klaim utama:** *Market intraday momentum* (return sepanjang hari sebelum penutupan memprediksi return 30 menit terakhir) terjadi lintas >60 kontrak futures ekuitas, obligasi, mata uang, dan komoditas (termasuk emas), didorong oleh *hedging demand* akibat posisi *short gamma* market maker opsi dan produk terleveraj.
- **Data & periode uji:** Lebih dari 60 kontrak futures global (ekuitas, obligasi, komoditas, FX); timeframe intraday 30-menit/harian; periode 1974–2020 (bervariasi per kontrak sesuai ketersediaan data intraday).
- **Biaya transaksi dihitung atau tidak:** Parsial (dokumentasi strategi baseline secara eksplisit mengecualikan biaya transaksi; analisis kelayakan eksekusi menekankan hanya layak di futures institusional berspread tipis).
- **Kelemahan metodologi / bias:** Efek terkonsentrasi pada jendela penutupan sesi resmi (*settlement/close* 30 menit terakhir) dengan dukungan pasar opsi besar, bukan sinyal kontinu setiap 5 menit; tidak relevan langsung untuk CFD ritel XAUUSD berspread lebar (20–80 point).
- **Replikasi / uji ulang pihak lain:** Mengonfirmasi dan memperluas temuan Gao et al. (`S01`); literatur praktisi lanjutan menunjukkan alpha bersih untuk ritel sering tergerus spread/slippage penutupan dan sangat bergantung pada rezim *net gamma* dealer.

### S03
- **Sitasi & URL:** Liu, Z., Lu, S., Li, B., & Wang, S. (2023). Time series momentum and reversal: Intraday information from realized semivariance. *Journal of Empirical Finance*, 72, 54–77. https://doi.org/10.1016/j.jempfin.2023.03.001
- **Tipe:** Paper
- **Klaim utama:** Informasi intraday yang diekstrak dari *realized semivariance* (dekomposisi varians positif vs negatif dari bar intraday) mampu membedakan fase lanjutan tren vs pembalikan (*reversal*) pada *time-series momentum* kontrak futures komoditas.
- **Data & periode uji:** Kontrak futures komoditas utama (menggunakan agregasi data intraday ke sinyal rebalancing harian/bulanan; rentang multi-dekade historis sebelum 2023; detail daftar kontrak lengkap di teks penuh berbayar).
- **Biaya transaksi dihitung atau tidak:** Ya (menguji ketahanan rasio Sharpe terhadap jeda eksekusi dan biaya transaksi proporsional futures).
- **Kelemahan metodologi / bias:** Data intraday dipakai sebagai *fitur agregat* untuk posisi horizon lebih panjang (bukan trading aktif keluar-masuk tiap bar M5); kinerja bersih bergantung pada diversifikasi portofolio multi-komoditas, bukan aset tunggal XAUUSD.
- **Replikasi / uji ulang pihak lain:** Relatif baru (2023), belum banyak replikasi independen lintas-broker atau pada CFD ritel spot emas M5.

### S04
- **Sitasi & URL:** Sullivan, R., Timmermann, A., & White, H. (1999). Data‐Snooping, Technical Trading Rule Performance, and the Bootstrap. *The Journal of Finance*, 54(5), 1647–1691. https://doi.org/10.1111/0022-1082.00163
- **Tipe:** Paper
- **Klaim utama:** Memperluas 26 aturan teknikal Brock-Lakonishok-LeBaron (1992) menjadi 7.846 aturan (moving average, filter, support/resistance, channel breakout) dan membuktikan dengan *White's Reality Check* bahwa keunggulan aturan teknikal terbaik yang tampak signifikan secara in-sample historis **hilang total pada sampel out-of-sample (1987–1996)** setelah koreksi *data snooping*.
- **Data & periode uji:** Indeks Dow Jones Industrial Average (DJIA) harian 1897–1996 dan S&P 500 futures harian 1984–1996.
- **Biaya transaksi dihitung atau tidak:** Tidak (pengujian dilakukan pada return kotor; bahkan sebelum biaya transaksi pun aturan gagal out-of-sample 1987–1996).
- **Kelemahan metodologi / bias:** Menggunakan data harian ekuitas AS, bukan M5 emas; namun prinsip bias *data snooping* justru makin parah di frekuensi M5 di mana rasio *signal-to-noise* lebih rendah.
- **Replikasi / uji ulang pihak lain:** Direplikasi berulang kali dengan metode lebih kuat oleh Bajgrowicz & Scaillet (`S09`) dan Fang et al. (`S19`); kesimpulan kegagalan out-of-sample TA klasik **bertahan sangat kuat**.

### S05
- **Sitasi & URL:** Park, C.‐H., & Irwin, S. H. (2007). What do we know about the profitability of technical analysis? *Journal of Economic Surveys*, 21(4), 786–826. https://doi.org/10.1111/j.1467-6419.2007.00519.x
- **Tipe:** Paper
- **Klaim utama:** Tinjauan komprehensif terhadap 95 studi modern analisis teknikal (1988–2004): 56 studi melaporkan profit positif, 20 negatif, 19 campuran — namun hampir semua studi positif memiliki cacat kritis berupa *data snooping*, pemilihan aturan *ex-post*, kegagalan memasukkan biaya transaksi realistis, atau periode uji pra-1990an sebelum pasar menjadi efisien secara elektronik.
- **Data & periode uji:** Meta-survei studi empiris di pasar saham, valas (FX), dan futures komoditas/finansial; mencakup literatur 1960–2004 (harian dan sebagian intraday).
- **Biaya transaksi dihitung atau tidak:** Parsial (mengevaluasi studi yang menghitung maupun mengabaikan biaya; menekankan bahwa biaya transaksi sering membalikkan hasil positif di studi awal).
- **Kelemahan metodologi / bias:** Survei berbasis studi yang dipublikasikan sehingga tetap terpapar *publication bias* (studi gagal jarang terbit); tidak mencakup era HFT/algoritmik pasca-2007 yang membuat efisiensi jangka pendek makin ketat.
- **Replikasi / uji ulang pihak lain:** Diperkuat oleh survei lanjutan dan studi FDR (`S09`) serta uji intraday (`S06`, `S07`) yang menunjukkan degradasi profitabilitas TA jauh lebih tajam pasca-1990an.

### S06
- **Sitasi & URL:** Marshall, B. R., Cahan, R. H., & Cahan, J. M. (2008). Does intraday technical analysis in the U.S. equity market have value? *Journal of Empirical Finance*, 15(2), 199–210. https://doi.org/10.1016/j.jempfin.2006.05.003
- **Tipe:** Paper
- **Klaim utama:** Menguji **7.846 aturan analisis teknikal populer** (termasuk MA crossover, breakout, filter, oscillator) pada data **intraday 5-menit (M5)** dengan kontrol *data snooping* bootstrap: **TIDAK ADA SATU PUN** aturan teknikal 5-menit yang menghasilkan profit signifikan secara statistik!
- **Data & periode uji:** ETF SPY (S&P 500) intraday 5-menit (M5); periode awal 2000-an (2002–2003, rincian hari perdagangan di teks penuh berbayar).
- **Biaya transaksi dihitung atau tidak:** Parsial/Tidak (bahkan pada return kotor sebelum biaya transaksi penuh pun tidak lolos koreksi *data snooping*, sehingga penambahan biaya hanya memperburuk hasil).
- **Kelemahan metodologi / bias:** Menggunakan SPY ekuitas AS periode sampel relatif pendek (~2 tahun), bukan XAUUSD; meski demikian, ini merupakan kontra-bukti paling langsung untuk klaim indikator TA klasik pada timeframe **M5**.
- **Replikasi / uji ulang pihak lain:** Konsisten dengan hasil Marshall et al. (`S07`) pada futures komoditas dan kegagalan TA klasik pasca-biaya pada `S09`.

### S07
- **Sitasi & URL:** Marshall, B. R., Cahan, R. H., & Cahan, J. M. (2008). Can commodity futures be profitably traded with quantitative market timing strategies? *Journal of Banking & Finance*, 32(9), 1810–1819. https://doi.org/10.1016/j.jbankfin.2007.12.011
- **Tipe:** Paper
- **Klaim utama:** Menguji lebih dari 7.000 aturan *quantitative market timing* / analisis teknikal (moving average, channel breakout, filter, momentum) pada **15 seri futures komoditas utama (termasuk emas)** dengan kontrol *data snooping* bootstrap: strategi timing teknikal **tidak konsisten menguntungkan** di pasar futures komoditas dan gagal mengalahkan strategi acak/pasif setelah koreksi *multiple testing*.
- **Data & periode uji:** 15 seri kontrak futures komoditas cair (energi, pertanian, logam mulia termasuk emas); data harian historis multi-dekade sebelum 2008.
- **Biaya transaksi dihitung atau tidak:** Ya (memasukkan estimasi biaya transaksi futures dan menguji signifikansi setelah *data-snooping adjustment*).
- **Kelemahan metodologi / bias:** Menggunakan data harian, bukan M5; tidak menguji kombinasi filter rezim makro atau diversifikasi *risk-parity* portofolio multi-aset ala CTA (`S21`, `S22`).
- **Replikasi / uji ulang pihak lain:** Mengonfirmasi skeptisisme `S04` dan `S05` secara langsung di domain komoditas/emas; menunjukkan bahwa single-asset TA timing pada emas jauh lebih lemah daripada klaim populer ritel.

### S08
- **Sitasi & URL:** Schulmeister, S. (2009). Profitability of technical stock trading: Has it moved from daily to intraday data? *Review of Financial Economics*, 18(4), 190–201. https://doi.org/10.1016/j.rfe.2008.10.001
- **Tipe:** Paper
- **Klaim utama:** Menguji 2.580 model teknikal (MA & momentum) pada S&P 500 spot/futures: profitabilitas pada data harian merosot sejak 1960 hingga negatif di 1990-an, sementara data intraday 30-menit sempat mencatat return kotor positif (~7,2%/tahun pada 1983–2007), **tetapi turun tajam pada periode out-of-sample 2001–2007** seiring makin efisiennya pasar elektronik.
- **Data & periode uji:** S&P 500 spot dan futures; data harian (1960–2007) dan intraday 30-menit (1983–2007, dengan OOS 2001–2007).
- **Biaya transaksi dihitung atau tidak:** Parsial (terutama melaporkan return kotor; mengakui biaya transaksi memangkas return bersih, terutama pada frekuensi lebih tinggi).
- **Kelemahan metodologi / bias:** Tidak menerapkan koreksi *multiple testing* ketat selevel White/Hansen/DSR pada 2.580 aturan; sampel berakhir 2007 sebelum dominasi penuh HFT modern (`S35`, `S51`).
- **Replikasi / uji ulang pihak lain:** Penurunan tajam pada 2001–2007 justru terkonfirmasi makin parah di era modern oleh `S06` (gagal di M5) dan studi HFT (`S51`).

### S09
- **Sitasi & URL:** Bajgrowicz, P., & Scaillet, O. (2012). Technical trading revisited: False discoveries, persistence tests, and transaction costs. *Journal of Financial Economics*, 106(3), 473–491. https://doi.org/10.1016/j.jfineco.2012.06.001
- **Tipe:** Paper
- **Klaim utama:** Menerapkan metode *False Discovery Rate* (FDR) pada 7.846 aturan teknikal: bahkan ketika sebagian kecil aturan terlihat mengalahkan benchmark secara *in-sample*, investor **tidak mampu memilih aturan pemenang secara ex-ante** karena ketiadaan persistensi, dan **biaya transaksi yang sangat rendah sekalipun langsung menghapus seluruh profit historis**.
- **Data & periode uji:** Dow Jones Industrial Average (DJIA) harian selama 1897–2011 (114 tahun).
- **Biaya transaksi dihitung atau tidak:** Ya (menunjukkan biaya transaksi minimal sudah menihilkan seluruh kelebihan return).
- **Kelemahan metodologi / bias:** Pengujian pada indeks ekuitas harian DJIA, bukan XAUUSD M5; namun uji persistensi *ex-ante* (memilih pemenang jendela lalu untuk periode berikutnya) adalah mekanisme kunci mengapa *walk-forward* TA sering ambruk di semua aset.
- **Replikasi / uji ulang pihak lain:** Menjadi rujukan standar literatur *multiple testing* TA; hasilnya konsisten dengan `S04`, `S06`, `S19`, dan kerangka PBO (`S63`).

---

## Topik 2: Efek Sesi Perdagangan (Asia, London, NY) & London Gold Fix / LBMA Gold Price (`S10`–`S16`)

### S10
- **Sitasi & URL:** Caminschi, A., & Heaney, R. (2014). Fixing a Leaky Fixing: Short‐Term Market Reactions to the London PM Gold Price Fixing. *Journal of Futures Markets*, 34(11), 1003–1039. https://doi.org/10.1002/fut.21636
- **Tipe:** Paper
- **Klaim utama:** Mendokumentasikan kebocoran informasi (*information leakage*) masif selama panggilan telepon tertutup London PM Gold Fixing (15:00 waktu London): volume dan volatilitas di COMEX GC futures dan ETF GLD melonjak segera setelah panggilan fix dimulai—jauh sebelum harga fix resmi diumumkan—dan arah transaksi menit-menit awal memprediksi arah harga fix dengan akurasi sangat tinggi (dilaporkan >90% pada episode tertentu).
- **Data & periode uji:** COMEX Gold futures (GC), SPDR Gold ETF (GLD), dan London PM Gold Fixing; data transaksi intraday frekuensi tinggi (menit/tick); periode 2007–2013 (pra-reformasi 2015).
- **Biaya transaksi dihitung atau tidak:** Parsial (menganalisis return ekonomi bruto dan biaya spread pasar futures/ETF, fokus utama pada pembuktian kebocoran mikrostruktur).
- **Kelemahan metodologi / bias:** **Hanya berlaku pada rezim lama pra-20 Maret 2015** (konferensi telepon 5 bank bullion); anomali tersebut dipicu oleh akses privat peserta fix, bukan pola publik yang bisa dieksploitasi bebas oleh ritel setelah reformasi.
- **Replikasi / uji ulang pihak lain:** Memicu investigasi regulator dan reformasi total London Fix menjadi lelang elektronik LBMA Gold Price (20 Maret 2015); studi pasca-reformasi (`S11`) membuktikan struktur kebocoran lama telah direformasi.

### S11
- **Sitasi & URL:** Aspris, A., Foley, S., & O'Neill, P. (2020). Benchmarks in the spotlight: The impact on exchange traded markets. *Journal of Futures Markets*, 40(11), 1691–1710. https://doi.org/10.1002/fut.22120
- **Tipe:** Paper
- **Klaim utama:** Mengevaluasi dampak langsung reformasi 2015 yang mengganti London Gold/Silver Fix telepon tertutup menjadi lelang elektronik transparan **LBMA Gold Price** (dikelola ICE Benchmark Administration): transparansi lelang berhasil memitigasi asimetri informasi dan kerentanan manipulasi lama serta menciptakan *spillover* positif berupa *price discovery* lebih tepat waktu dan kualitas pasar lebih baik pada produk futures/exchange-traded.
- **Data & periode uji:** Benchmark London spot gold & silver serta pasar derivatif exchange-traded terkait (COMEX futures/ETF); data intraday frekuensi tinggi membandingkan jendela sebelum vs sesudah reformasi 2014/2015.
- **Biaya transaksi dihitung atau tidak:** Ya (menganalisis langsung metrik biaya eksekusi mikrostruktur seperti *bid-ask spread*, kedalaman pasar, dan efisiensi harga).
- **Kelemahan metodologi / bias:** Besarnya perbaikan bergantung pada likuiditas dan segmentasi pasar antar instrumen; tidak secara khusus menguji strategi trading ritel M5 pasca-2020.
- **Replikasi / uji ulang pihak lain:** Menjadi bukti empiris utama bahwa anomali "kebocoran London Fix" klasik (`S10`) adalah artefak rezim pra-2015 yang **tidak valid diasumsikan masih eksis utuh** di XAUUSD modern pasca-2015.

### S12
- **Sitasi & URL:** Hauptfleisch, M., Putniņš, T. J., & Lucey, B. (2016). Who Sets the Price of Gold? London or New York. *Journal of Futures Markets*, 36(6), 564–586. https://doi.org/10.1002/fut.21775
- **Tipe:** Paper
- **Klaim utama:** Meskipun volume perdagangan fisik/OTC London jauh lebih besar (New York COMEX <10% volume London), **pasar futures New York (COMEX) secara rata-rata mendominasi price discovery harga emas global**, namun pangsa price discovery berubah drastis sepanjang jam intraday (sesi London vs overlap London–NY) dan melonjak ke NY saat rilis makro AS.
- **Data & periode uji:** Data intraday harga spot OTC London dan futures COMEX New York; rentang 17 tahun (1997–2014).
- **Biaya transaksi dihitung atau tidak:** Tidak (studi mikrostruktur *information share / price discovery*, bukan backtest strategi trading).
- **Kelemahan metodologi / bias:** Berakhir di 2014 (sebelum ekspansi peran Shanghai Gold Exchange / SGE dan reformasi LBMA 2015); tidak menguji profitabilitas strategi antar-sesi setelah spread.
- **Replikasi / uji ulang pihak lain:** Hasil bahwa volatilitas & pembentukan harga utama emas berpusat di jam NY/overlap London–NY terkonfirmasi luas oleh data likuiditas WGC (`S16`) dan studi makro (`S33`).

### S13
- **Sitasi & URL:** Xu, X. E., & Fung, H.-G. (2005). Cross-market linkages between U.S. and Japanese precious metals futures trading. *Journal of International Financial Markets, Institutions and Money*, 15(2), 107–124. https://doi.org/10.1016/j.intfin.2004.03.002
- **Tipe:** Paper
- **Klaim utama:** Transmisi informasi *return* dan volatilitas antar pasar futures logam mulia AS (COMEX) dan Jepang (TOCOM) bersifat asimetris: **pasar AS memimpin pembentukan harga (*pricing leader*)**, sementara sesi Asia sebagian besar menyerap informasi dari penutupan AS dengan *spillover* volatilitas dua arah yang lebih lemah dari Asia ke AS.
- **Data & periode uji:** Kontrak futures emas, perak, dan platinum di COMEX (AS) dan TOCOM (Jepang); data harian open-to-close / close-to-open; rentang 1994–2001.
- **Biaya transaksi dihitung atau tidak:** Tidak (analisis ekonometrika transmisi informasi & GARCH).
- **Kelemahan metodologi / bias:** Data pra-2002 sebelum dominasi SGE Tiongkok dan perdagangan elektronik 24-jam penuh Globex; tidak mencakup rezim pembelian fisik Asia pasca-2022.
- **Replikasi / uji ulang pihak lain:** Pola struktural bahwa sesi Asia lebih rendah likuiditas/volatilitas dibanding sesi London/NY tetap konsisten di studi modern (`S12`, `S16`).

### S14
- **Sitasi & URL:** Lou, D., Polk, C., & Skouras, S. (2019). A tug of war: Overnight versus intraday expected returns. *Journal of Financial Economics*, 134(1), 192–213. https://doi.org/10.1016/j.jfineco.2019.03.011
- **Tipe:** Paper
- **Klaim utama:** Terdapat efek *clientele* permanen antara *overnight returns* dan *intraday returns* ("tug of war"): investor institusional vs ritel mendominasi jam berbeda, menyebabkan persistensi return pada jendela jam yang sama dan **pembalikan (reversal) antar jendela overnight vs intraday**.
- **Data & periode uji:** Saham AS (CRSP/TAQ); dekomposisi return overnight (close-to-open) vs intraday (open-to-close); periode 1993–2013.
- **Biaya transaksi dihitung atau tidak:** Parsial (mengevaluasi return portofolio faktor overnight/intraday; transaksi harian 2x sehari di pasar nyata menghadapi biaya spread pembukaan/penutupan signifikan).
- **Kelemahan metodologi / bias:** Studi dilakukan pada ekuitas AS yang memiliki jeda tutup pasar semalam; pada XAUUSD yang buka ~23 jam/hari, pemisahan "overnight vs intraday" harus dipetakan ulang ke transisi sesi Asia -> London -> NY dan harus diuji empiris secara terpisah.
- **Replikasi / uji ulang pihak lain:** Direplikasi luas di literatur ekuitas dan komoditas/ETF; namun pemanfaatan *tug-of-war* di tingkat M5 emas masih memerlukan bukti empiris bersih pasca-spread.

### S15
- **Sitasi & URL:** London Bullion Market Association (LBMA) & ICE Benchmark Administration (IBA). (2015–2025). *LBMA Gold Price — Benchmark Overview & Electronic Auction Administration*. https://www.lbma.org.uk/prices-and-data/lbma-gold-price
- **Tipe:** Riset Institusi
- **Klaim utama:** Sejak **20 Maret 2015**, benchmark London Gold Fix resmi digantikan oleh **LBMA Gold Price** yang dijalankan secara elektronik, transparan, teraudit, dan sesuai prinsip IOSCO oleh ICE Benchmark Administration (IBA) dua kali sehari pada **10:30 AM dan 15:00 PM waktu London** (GMT/BST — bergeser 1 jam terhadap UTC saat DST Inggris!).
- **Data & periode uji:** Dokumentasi resmi mekanisme lelang & data historis LBMA Gold Price (20 Maret 2015–sekarang).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (dokumen tata kelola benchmark institusional).
- **Kelemahan metodologi / bias:** Dokumen resmi administrator benchmark (memiliki kepentingan reputasi integritas pasar); perlu dibaca berdampingan dengan audit akademik independen (`S10`, `S11`).
- **Replikasi / uji ulang pihak lain:** Mekanisme lelang dan dampaknya pada pasar derivatif telah diverifikasi secara independen oleh Aspris, Foley & O'Neill (`S11`).

### S16
- **Sitasi & URL:** World Gold Council (WGC). (2025). *Gold Trading Volumes — Average Daily Trading Volume across OTC, Exchanges, and ETFs*. https://www.gold.org/goldhub/data/gold-trading-volumes
- **Tipe:** Riset Institusi
- **Klaim utama:** Pasar emas global sangat likuid setara pasar surat utang/ekuitas besar, namun likuiditasnya terfragmentasi lintas venue: OTC Loco London (LBMA), futures COMEX (AS), bursa Asia (SGE/SHFE Tiongkok), dan ETF emas — menciptakan puncak likuiditas intraday jelas saat overlap London–New York dan penipisan tajam di sekitar rollover NY/awal Asia.
- **Data & periode uji:** Agregasi volume perdagangan harian rata-rata (ADTV) global dari data pelaporan LBMA-i, COMEX, SGE, SHFE, dan ETF emas (seri bulanan/tahunan hingga 2025).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (statistik likuiditas pasar agregat, tidak mengukur spread ritel CFD).
- **Kelemahan metodologi / bias:** Volume OTC non-LBMA sebagian bersifat estimasi; likuiditas institusional Loco London/COMEX tidak berarti eksekusi CFD ritel bebas dari pelebaran spread saat rollover dan rilis berita.
- **Replikasi / uji ulang pihak lain:** Konsisten dengan data volume bursa publik CME/COMEX dan temuan *price discovery* `S12`.

---

## Topik 3: Strategi Breakout (ORB, Volatility Squeeze, Donchian/ATR) & Kegagalannya di Intraday (`S17`–`S22`)

### S17
- **Sitasi & URL:** Holmberg, U., Lönnbark, C., & Lundström, C. (2013). Assessing the profitability of intraday opening range breakout strategies. *Finance Research Letters*, 10(1), 27–33. https://doi.org/10.1016/j.frl.2012.09.001
- **Tipe:** Paper
- **Klaim utama:** Menguji profitabilitas strategi mekanis *Opening Range Breakout* (ORB) intraday terhadap benchmark *random walk / fair game*: menemukan indikasi profitabilitas statistik pada futures minyak mentah (crude oil) saat menangkap hari ekspansi volatilitas, namun hasilnya **sangat sensitif terhadap rezim volatilitas dan biaya transaksi**.
- **Data & periode uji:** Kontrak futures komoditas (utamanya crude oil futures) menggunakan data OHLC intraday (rentang historis pra-2012).
- **Biaya transaksi dihitung atau tidak:** Parsial (uji statistik dasar pada return kotor; pembahasan & ekstensi penulis selanjutnya mencatat biaya round-trip 0,04%–0,08% dapat mengikis tajam keunggulan di rezim volatilitas rendah).
- **Kelemahan metodologi / bias:** Diuji pada crude oil futures era pra-2012 yang memiliki jam buka pit/elektronik sangat jelas; tidak menguji XAUUSD M5 modern dan sangat rawan *whipsaw* pada sesi *ranging* (win rate rendah ~30–40%).
- **Replikasi / uji ulang pihak lain:** Ekstensi lanjutan menunjukkan performa ORB di komoditas tunggal sangat tidak stabil antar rezim dan jauh lebih lemah pasca-biaya pada spread ritel.

### S18
- **Sitasi & URL:** Zarattini, C., Barbon, A., & Aziz, A. (2024). A Profitable Day Trading Strategy For The U.S. Equity Market. *SSRN Working Paper 4729284*. https://doi.org/10.2139/ssrn.4729284
- **Tipe:** Paper
- **Klaim utama:** Strategi 5-menit *Opening Range Breakout* (ORB) menghasilkan Sharpe tinggi (klaim ~2,81) **HANYA JIKA dikombinasikan dengan seleksi cross-sectional "Stocks in Play"** (memilih 20 saham dengan volume relatif abnormal tertinggi dari >7.000 saham AS akibat katalis berita fundamental).
- **Data & periode uji:** >7.000 saham AS; data intraday 5-menit (M5); periode 2016–2023.
- **Biaya transaksi dihitung atau tidak:** Parsial (memasukkan komisi saham AS standar, namun **kontra-bukti replikasi independen** menunjukkan slippage order stop-market saat lonjakan menit ke-5 menghancurkan sebagian besar alpha, bahkan di ETF QQQ titik impas slippage sangat tipis).
- **Kelemahan metodologi / bias:** (1) Bergantung mutlak pada *cross-sectional selection* dari 7.000 saham berkatalis berita — **mustahil ditiru di instrumen tunggal XAUUSD**; (2) sangat rentan *slippage* pada *stop-market breakout*; (3) belum *peer-reviewed* (working paper SSRN, salah satu penulis adalah praktisi edukasi day trading).
- **Replikasi / uji ulang pihak lain:** Replikasi terbuka komunitas kuantitatif pada indeks tunggal (SPY/QQQ) dan dengan model slippage realistis menunjukkan erosi ekstrem hingga hilangnya profit bersih; menegaskan bahwa ORB tanpa seleksi katalis lintas-aset rapuh di pasar tunggal.

### S19
- **Sitasi & URL:** Fang, J., Jacobsen, B., & Qin, Y. (2014). Predictability of the simple technical trading rules: An out‐of‐sample test. *Review of Financial Economics*, 23(1), 30–45. https://doi.org/10.1016/j.rfe.2013.05.004
- **Tipe:** Paper
- **Klaim utama:** Uji *out-of-sample* murni terhadap aturan teknikal sederhana klasik (termasuk *trading range breakout* / support-resistance breakout dan *moving average* dari Brock et al. 1992): **tidak ditemukan bukti prediktabilitas yang bertahan di sampel out-of-sample modern** setelah publikasi aturan tersebut dan setelah memperhitungkan biaya transaksi.
- **Data & periode uji:** Indeks Dow Jones Industrial Average (DJIA) harian lintas periode panjang in-sample (historis klasik) vs out-of-sample pasca-1987 hingga 2011.
- **Biaya transaksi dihitung atau tidak:** Ya (menguji kelayakan bersih pada berbagai tingkat biaya transaksi proporsional).
- **Kelemahan metodologi / bias:** Berfokus pada data harian indeks ekuitas DJIA; namun menunjukkan pola universal *post-publication alpha decay* pada aturan breakout mekanis sederhana yang telah diketahui semua pelaku pasar.
- **Replikasi / uji ulang pihak lain:** Konsisten penuh dengan `S04` dan `S09`, memperkuat konsensus bahwa breakout/MA mekanis sederhana adalah strategi yang sudah habis terarbitrase.

### S20
- **Sitasi & URL:** Lento, C., Gradojevic, N., & Wright, C. S. (2007). Investment information content in Bollinger Bands? *Applied Financial Economics Letters*, 3(4), 263–267. https://doi.org/10.1080/17446540701206576
- **Tipe:** Paper
- **Klaim utama:** Strategi breakout **Bollinger Bands** standar secara konsisten **gagal mengalahkan strategi pasif buy-and-hold** setelah biaya transaksi pada indeks saham dan kurs valas; hanya pendekatan terbalik (*contrarian*) yang kadang menunjukkan return positif marginal sebelum tergerus friksi.
- **Data & periode uji:** Indeks saham (DJIA, S&P/TSX 300, NASDAQ) dan nilai tukar spot FX; data harian historis hingga pertengahan 2000-an.
- **Biaya transaksi dihitung atau tidak:** Ya (profitabilitas dievaluasi bersih sesudah biaya transaksi).
- **Kelemahan metodologi / bias:** Data harian pra-2007 tanpa uji M5 emas secara langsung dan tanpa uji *multiple testing* modern (DSR/PBO); jika di harian saja Bollinger breakout gagal mengalahkan benchmark, rasio biaya-terhadap-range di M5 membuatnya jauh lebih berat.
- **Replikasi / uji ulang pihak lain:** Sejalan dengan temuan kegagalan aturan band/channel breakout dalam `S06`, `S07`, dan `S19`.

### S21
- **Sitasi & URL:** Moskowitz, T. J., Ooi, Y. H., & Pedersen, L. H. (2012). Time series momentum. *Journal of Financial Economics*, 104(2), 228–250. https://doi.org/10.1016/j.jfineco.2011.11.003
- **Tipe:** Paper
- **Klaim utama:** *Time-series momentum* (trend-following / breakout arah tren) menghasilkan alpha signifikan lintas **58 kontrak futures cair global (ekuitas, obligasi, FX, dan komoditas termasuk emas)** pada horizon **1 hingga 12 bulan**, namun mengalami pembalikan di horizon lebih panjang (>12 bulan).
- **Data & periode uji:** 58 kontrak futures & forward cair global (termasuk COMEX Gold); data bulanan/harian; periode 1965–2009 (sampel penuh 1985–2009 untuk seluruh kelas aset).
- **Biaya transaksi dihitung atau tidak:** Ya (biaya transaksi rendah karena rebalancing bulanan pada futures institusional; strategi tetap menguntungkan bersih).
- **Kelemahan metodologi / bias:** **Peringatan krusial untuk XAUUSD M5:** Bukti kuat *trend-following* / Donchian di literatur akademik berlaku pada horizon **mingguan hingga 12-bulanan** dengan diversifikasi puluhan pasar, BUKAN pada breakout M5 aset tunggal di mana *turnover* ratusan kali lebih tinggi dan rasio *signal-to-noise* didominasi *noise* mikrostruktur.
- **Replikasi / uji ulang pihak lain:** Direplikasi kuat lintas abad oleh `S22` pada horizon bulanan; namun upaya menurunkan *trend-following* ke timeframe M5/menitan berulang kali gagal (`S06`, `S07`).

### S22
- **Sitasi & URL:** Hurst, B., Ooi, Y. H., & Pedersen, L. H. (2017). A Century of Evidence on Trend-Following Investing. *The Journal of Portfolio Management*, 44(1), 15–29. https://doi.org/10.3905/jpm.2017.44.1.015
- **Tipe:** Paper
- **Klaim utama:** Strategi *trend-following* (kombinasi lookback 1, 3, dan 12 bulan) menghasilkan return positif konsisten di setiap dekade selama lebih dari satu abad (1880–2016) lintas 67 pasar (komoditas termasuk emas, ekuitas, obligasi, FX), termasuk kinerja kuat saat krisis pasar saham (*crisis alpha*).
- **Data & periode uji:** 67 pasar global (29 komoditas, 11 ekuitas, 15 obligasi, 12 FX); data bulanan/harian; periode 1880–2016.
- **Biaya transaksi dihitung atau tidak:** Ya (menggunakan estimasi biaya transaksi dan fee manajemen historis yang bervariasi per dekade).
- **Kelemahan metodologi / bias:** Ditulis oleh peneliti AQR (manajer dana trend-following — potensi *vested interest*); menggunakan konstruksi harga historis pra-futures di awal abad ke-20; dan **secara eksplisit membuktikan trend-following adalah fenomena makro multi-bulan**, bukan sinyal breakout 5-menitan.
- **Replikasi / uji ulang pihak lain:** Konsisten dengan `S21` dan indeks CTA/managed futures (SG Trend Index); mengonfirmasi bahwa jika breakout/tren diuji di Fase 5, mengandalkan horizon M5 murni tanpa struktur volatilitas/sesi memiliki prior teoretis sangat lemah.

---

## Topik 4: Klastering Volatilitas (GARCH, HAR-RV, Intraday U-Shape, Regime Switching) (`S23`–`S29`)

### S23
- **Sitasi & URL:** Andersen, T. G., & Bollerslev, T. (1997). Intraday periodicity and volatility persistence in financial markets. *Journal of Empirical Finance*, 4(2–3), 115–158. https://doi.org/10.1016/S0927-5398(97)00004-2
- **Tipe:** Paper
- **Klaim utama:** Volatilitas return intraday 5-menit memiliki **pola periodisitas diurnal (berbentuk U / multi-puncak mengikuti jam buka-tutup pusat finansial global)** yang sangat kuat dan deterministik; mengabaikan pola jam intraday ini akan mengacaukan estimasi GARCH/klastering volatilitas standar dan membuat filter volatilitas M5 bias terhadap jam perdagangan.
- **Data & periode uji:** Return 5-menit (M5) kurs DEM/USD (FX 24-jam) dan S&P 500 futures; sampel multi-tahun awal 1990-an.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (studi ekonometrika volatilitas, bukan strategi trading).
- **Kelemahan metodologi / bias:** Sampel era 1990-an sebelum perdagangan elektronik 24-jam modern; namun implikasi utamanya justru **vital untuk XAUUSD M5**: memakai threshold ATR/volatilitas mentah yang sama di jam Asia vs overlap London–NY tanpa normalisasi waktu-hari (*time-of-day*) adalah cacat desain!
- **Replikasi / uji ulang pihak lain:** Salah satu temuan paling terverifikasi dan direplikasi di seluruh keuangan empiris, termasuk terkonfirmasi pada futures emas (`S26`, `S31`).

### S24
- **Sitasi & URL:** Andersen, T. G., & Bollerslev, T. (1998). Deutsche Mark–Dollar Volatility: Intraday Activity Patterns, Macroeconomic Announcements, and Longer Run Dependencies. *The Journal of Finance*, 53(1), 219–265. https://doi.org/10.1111/0022-1082.85732
- **Tipe:** Paper
- **Klaim utama:** Mendekomposisi volatilitas 5-menit (M5) pasar global 24-jam menjadi tiga komponen terpisah: (1) pola diurnal/kalender sesi pasar, (2) lonjakan singkat akibat rilis pengumuman makro AS yang telah terjadwal, dan (3) klastering volatilitas jangka lebih panjang (GARCH harian).
- **Data & periode uji:** Return 5-menit DEM/USD selama 1 tahun penuh (Oktober 1992–September 1993) beserta jadwal rilis makro AS/Jerman.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (model ekonometrika dekomposisi volatilitas).
- **Kelemahan metodologi / bias:** Sampel hanya 1 tahun pada satu pasangan FX pra-euro; namun struktur tiga komponen (diurnal + berita makro + klastering harian) terbukti universal di emas (`S31`) dan mematahkan asumsi GARCH/ATR stasioner di M5.
- **Replikasi / uji ulang pihak lain:** Direplikasi langsung pada COMEX gold futures 5-menit oleh Cai, Cheung & Wong (`S31`) dengan hasil struktural yang identik.

### S25
- **Sitasi & URL:** Corsi, F. (2009 [online 2008]). A Simple Approximate Long-Memory Model of Realized Volatility. *Journal of Financial Econometrics*, 7(2), 174–196. https://doi.org/10.1093/jjfinec/nbp001
- **Tipe:** Paper
- **Klaim utama:** Memperkenalkan model **HAR-RV** (*Heterogeneous Autoregressive model of Realized Volatility*) — regresi linier sederhana atas volatilitas terealisasi harian, mingguan, dan bulanan — yang mampu meniru *long memory* volatilitas dan secara konsisten mengalahkan GARCH klasik dalam meramal volatilitas *out-of-sample*.
- **Data & periode uji:** Data frekuensi tinggi FX (USD/CHF), S&P 500 futures, dan obligasi AS (T-Bond futures) serta simulasi Monte Carlo; periode historis 1990-an–2000-an.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (model peramalan volatilitas, bukan prediksi arah return).
- **Kelemahan metodologi / bias:** HAR-RV meramal **besaran volatilitas (risiko)**, BUKAN arah harga; volatilitas dapat diramal cukup baik, tetapi peramalan volatilitas tidak otomatis menjadi sinyal beli/jual ber-alpha positif di M5.
- **Replikasi / uji ulang pihak lain:** Menjadi standar emas (*benchmark*) peramalan volatilitas di seluruh kelas aset, termasuk terbukti kuat pada emas (`S29`).

### S26
- **Sitasi & URL:** Batten, J. A., & Lucey, B. M. (2010). Volatility in the gold futures market. *Applied Economics Letters*, 17(2), 187–190. https://doi.org/10.1080/13504850701719991
- **Tipe:** Paper
- **Klaim utama:** Mengukur struktur volatilitas intraday dan interday futures emas (menggunakan estimator Garman-Klass dan volatilitas terealisasi): menemukan persistensi volatilitas signifikan dan hubungan kuat antara struktur volatilitas intraday dengan aktivitas perdagangan lintas sesi.
- **Data & periode uji:** Kontrak futures emas di Chicago Board of Trade (CBOT); data intraday dan interday; periode Januari 1999–Desember 2005.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (analisis statistik volatilitas).
- **Kelemahan metodologi / bias:** Kontrak emas CBOT memiliki likuiditas lebih kecil dibanding COMEX GC utama dan periode 1999–2005 adalah rezim pra-krisis 2008 / pra-HFT modern.
- **Replikasi / uji ulang pihak lain:** Pola klastering & persistensi volatilitas emas terkonfirmasi di COMEX GC (`S28`, `S29`, `S31`).

### S27
- **Sitasi & URL:** Baur, D. G. (2012). Asymmetric Volatility in the Gold Market. *The Journal of Alternative Investments*, 14(4), 26–38. https://doi.org/10.3905/jai.2012.14.4.026
- **Tipe:** Paper
- **Klaim utama:** Menemukan **efek volatilitas asimetris terbalik (*inverted leverage effect*)** pada emas: berbeda dari saham di mana penurunan harga memicu lonjakan volatilitas lebih besar, pada emas **kejutan harga positif (reli tajam)** justru memicu volatilitas lebih tinggi dibanding kejutan negatif berukuran sama karena reli emas menandakan kepanikan/stres pasar makro (*safe-haven effect*).
- **Data & periode uji:** Harga spot emas dalam USD (serta perbandingan multi-mata uang/bulion) dalam horizon historis multi-dekade (harian/bulanan; rincian tanggal lengkap di teks penuh berbayar).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (estimasi model GARCH asimetris / GJR-GARCH).
- **Kelemahan metodologi / bias:** Terutama diestimasi pada frekuensi harian; implikasi praktisnya penting bagi desain SL/TP M5 (jangan mengadopsi asimetri saham secara mentah ke emas — *spike* naik emas sering sangat volatil dan memicu *stop-hunting* pada posisi short).
- **Replikasi / uji ulang pihak lain:** Direplikasi secara luas di literatur ekonomi finansial emas (`S41`) dan konsisten dengan dinamika lonjakan volatilitas saat reli emas 2023–2025 (`S44`).

### S28
- **Sitasi & URL:** Ma, F., Lu, X., Wang, L., & Chevallier, J. (2021). Global economic policy uncertainty and gold futures market volatility: Evidence from Markov regime‐switching GARCH‐MIDAS models. *Journal of Forecasting*, 40(6), 1070–1085. https://doi.org/10.1002/for.2753
- **Tipe:** Paper
- **Klaim utama:** Volatilitas futures emas mengalami perpindahan rezim (*Markov regime-switching* antara rezim volatilitas rendah dan tinggi) yang dipengaruhi oleh *Global Economic Policy Uncertainty* (GEPU); model MRS-GARCH-MIDAS secara signifikan mengungguli model GARCH satu-rezim dalam peramalan volatilitas out-of-sample.
- **Data & periode uji:** Harga harian kontrak futures emas dan indeks bulanan Global Economic Policy Uncertainty (GEPU); rentang multi-dekade mencakup Krisis Keuangan Global & krisis utang Eropa hingga menjelang 2020.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (evaluasi akurasi peramalan volatilitas / *loss functions*, bukan strategi arah trading).
- **Kelemahan metodologi / bias:** Model kompleks dengan banyak parameter rentan ketidakstabilan estimasi jika diterapkan *rolling* pada jendela pendek; hanya meramal varians harian, tidak memberikan arah harga M5.
- **Replikasi / uji ulang pihak lain:** Mengonfirmasi bahwa asumsi parameter SL/TP atau filter volatilitas statis tanpa adaptasi rezim akan gagal saat emas berpindah dari rezim tenang ke rezim stres.

### S29
- **Sitasi & URL:** Demirer, R., Gupta, R., Pierdzioch, C., & Hussain Shahzad, S. J. (2021). A note on oil price shocks and the forecastability of gold realized volatility. *Applied Economics Letters*, 28(21), 1889–1897. https://doi.org/10.1080/13504851.2020.1854658
- **Tipe:** Paper
- **Klaim utama:** Mengaplikasikan kerangka **HAR-RV** (`S25`) pada *realized volatility* emas yang dibangun dari data intraday: menunjukkan bahwa volatilitas terealisasi emas sangat persisten (terprediksi kuat oleh komponen HAR) dan kejutan pasar eksternal (seperti kejutan harga minyak / risiko makro) menambah informasi peramalan volatilitas pada horizon pendek.
- **Data & periode uji:** *Realized volatility* emas (dibangun dari data intraday emas) dan seri kejutan harga minyak; periode multi-tahun historis hingga akhir 2010-an (rincian tanggal tepat di teks penuh berbayar).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (evaluasi akurasi peramalan volatilitas out-of-sample).
- **Kelemahan metodologi / bias:** Perbaikan akurasi dari variabel eksogen relatif kecil dibanding baseline HAR-RV murni; sekali lagi membuktikan **volatilitas emas dapat diramal (berguna untuk sizing/risk/stop), sedangkan arah return M5 tetap mendekati noise**.
- **Replikasi / uji ulang pihak lain:** Konsisten dengan serangkaian studi HAR-RV emas oleh kelompok peneliti Pierdzioch–Gupta dan korpus volatilitas komoditas.

---

## Topik 5: Reaksi Harga Emas terhadap Rilis Berita Makro — NFP, CPI, FOMC (`S30`–`S37`)

### S30
- **Sitasi & URL:** Christie–David, R., Chaudhry, M., & Koch, T. W. (2000). Do macroeconomics news releases affect gold and silver prices? *Journal of Economics and Business*, 52(5), 405–421. https://doi.org/10.1016/S0148-6195(00)00029-1
- **Tipe:** Paper
- **Klaim utama:** Rilis berita makroekonomi bulanan AS terjadwal — terutama CPI, *Capacity Utilization*, tingkat pengangguran, PPI, dan GDP — menghasilkan lonjakan return dan varians signifikan pada futures emas dan perak segera setelah rilis.
- **Data & periode uji:** Kontrak futures emas dan perak COMEX; data intraday 15-menit; periode 1992–1995.
- **Biaya transaksi dihitung atau tidak:** Tidak (studi *event-study* varians dan respons harga).
- **Kelemahan metodologi / bias:** Granularitas 15-menit dan periode pra-elektronik 1992–1995 terlalu kasar untuk melihat kecepatan *price discovery* sub-menit di era algoritmik modern.
- **Replikasi / uji ulang pihak lain:** Direplikasi pada granularitas 5-menit (`S31`) dan 1-menit (`S33`), yang menunjukkan kecepatan penyesuaian harga semakin ekstrem hingga hitungan detik.

### S31
- **Sitasi & URL:** Cai, J., Cheung, Y.-L., & Wong, M. C. S. (2001). What moves the gold market? *Journal of Futures Markets*, 21(3), 257–278. https://doi.org/10.1002/1096-9934(200103)21:3<257::AID-FUT4>3.0.CO;2-W
- **Tipe:** Paper
- **Klaim utama:** Studi klasikal pada **return 5-menit (M5) COMEX gold futures**: volatilitas intraday emas menunjukkan pola U/diurnal jelas dan 4 rilis makro AS paling menggerakkan pasar emas dari 23 pengumuman adalah **laporan ketenagakerjaan (NFP), GDP, CPI, dan Personal Income**; lonjakan volatilitas terkonsentrasi tajam pada jendela menit rilis.
- **Data & periode uji:** Kontrak futures emas COMEX; data intraday **5-menit (M5)**; periode 1994–1997.
- **Biaya transaksi dihitung atau tidak:** Tidak (analisis volatilitas & *event-study* ekonometrika).
- **Kelemahan metodologi / bias:** Era 1994–1997 masih didominasi perdagangan *open-outcry pit*; saat ini reaksi terjadi jauh lebih cepat dari satu bar M5 (`S33`, `S35`).
- **Replikasi / uji ulang pihak lain:** Terkonfirmasi oleh Elder et al. (`S33`) dan Smales & Yang (`S34`) bahwa NFP/CPI/FOMC adalah sumber *jump risk* terbesar pada emas intraday.

### S32
- **Sitasi & URL:** Roache, S. K., & Rossi, M. (2010). The effects of economic news on commodity prices. *The Quarterly Review of Economics and Finance*, 50(3), 377–385. https://doi.org/10.1016/j.qref.2010.02.007
- **Tipe:** Paper
- **Klaim utama:** Berbeda dari banyak komoditas lain yang relatif kurang sensitif terhadap rilis makro terjadwal, **emas secara unik sangat responsif terhadap kejutan berita ekonomi AS** — menguat pada berita buruk dan melemah pada berita ekonomi lebih baik dari ekspektasi (*counter-cyclical / safe-haven sensitivity*), dengan sensitivitas meningkat pada periode resesi/stres.
- **Data & periode uji:** 12 komoditas utama termasuk emas; data harian; periode Juli 1997–Juni 2009 (berbasis IMF Working Paper 09/140).
- **Biaya transaksi dihitung atau tidak:** Tidak (regresi *event-study* dampak kejutan konsensus).
- **Kelemahan metodologi / bias:** Data harian tidak menangkap dinamika eksekusi menit rilis (pelebaran spread & slippage); korelasi ini juga sensitif terhadap rezim kebijakan moneter (mis. apakah berita inflasi tinggi dianggap bullish inflasi atau bearish karena kenaikan suku bunga The Fed).
- **Replikasi / uji ulang pihak lain:** Respons berlawanan arah emas terhadap kejutan NFP/ekonomi AS direplikasi pada frekuensi 1-menit oleh `S33`.

### S33
- **Sitasi & URL:** Elder, J., Miao, H., & Ramchander, S. (2012). Impact of macroeconomic news on metal futures. *Journal of Banking & Finance*, 36(1), 51–65. https://doi.org/10.1016/j.jbankfin.2011.06.007
- **Tipe:** Paper
- **Klaim utama:** Menggunakan data intraday frekuensi tinggi pada COMEX gold, silver, dan copper futures: kejutan berita 08:30 EST (terutama **Nonfarm Payrolls / NFP** dan *durable goods*) menggerakkan emas **secara instan dan signifikan — sebagian besar penyesuaian harga selesai dalam hitungan detik hingga 1–2 menit pertama**, sementara volatilitas dan volume tetap tinggi sesudahnya!
- **Data & periode uji:** Kontrak futures COMEX emas, perak, dan tembaga; data intraday frekuensi tinggi (interval menit/sub-5-menit); periode 2002–2008.
- **Biaya transaksi dihitung atau tidak:** Tidak (analisis *price discovery*, volatilitas terealisasi, dan *jumps*).
- **Kelemahan metodologi / bias:** Periode 2002–2008 mendahului ledakan HFT berbasis *co-location* dan *machine-readable news feeds* 2010-an–2020-an, yang berarti kecepatan *price discovery* saat ini bahkan jauh lebih cepat dari 1–2 menit!
- **Replikasi / uji ulang pihak lain:** **Kontra-bukti telak bagi trading berita di candle M5:** ketika candle M5 selesai tutup (menit ke-5) dan bot ritel mengeksekusi entry di open bar berikutnya (atau setelah rapat AI 60 detik!), *price discovery* sudah 100% selesai dan trader hanya masuk ke fase volatilitas pasca-berita dengan spread melebar.

### S34
- **Sitasi & URL:** Smales, L. A., & Yang, Y. (2015). The importance of belief dispersion in the response of gold futures to macroeconomic announcements. *International Review of Financial Analysis*, 41, 292–302. https://doi.org/10.1016/j.irfa.2015.01.017
- **Tipe:** Paper
- **Klaim utama:** Intensitas lonjakan return, volatilitas, dan volume futures emas pada menit-menit sekitar pengumuman makroekonomi tidak hanya ditentukan oleh besaran kejutan (*surprise*), tetapi juga diamplifikasi secara tajam oleh **dispersi keyakinan analis (*belief dispersion*)** sebelum rilis.
- **Data & periode uji:** Kontrak futures emas (COMEX) frekuensi tinggi intraday di sekitar pengumuman makro AS (unemployment/NFP, GDP, CPI, dll.; periode multi-tahun pra-2015).
- **Biaya transaksi dihitung atau tidak:** Tidak (studi *event-study* reaksi mikrostruktur).
- **Kelemahan metodologi / bias:** Membutuhkan data survei konsensus & dispersi ekspektasi ekonom *real-time* sebelum rilis; tidak membuktikan strategi trading pasca-rilis yang profitabel setelah spread/slippage.
- **Replikasi / uji ulang pihak lain:** Konsisten dengan `S31` dan `S33`; menegaskan alasan teoretis untuk menerapkan *news blackout* ketat di sistem XAUUSD M5 ritel.

### S35
- **Sitasi & URL:** Chaboud, A. P., Chiquoine, B., Hjalmarsson, E., & Vega, C. (2014). Rise of the Machines: Algorithmic Trading in the Foreign Exchange Market. *The Journal of Finance*, 69(5), 2045–2084. https://doi.org/10.1111/jofi.12186
- **Tipe:** Paper
- **Klaim utama:** Menggunakan data granuler transaksi komputer vs manusia di pasar FX EBS: perdagangan algoritmik (AT/HFT) **menghilangkan peluang arbitrase dan menyerap kejutan berita makro dalam hitungan milidetik hingga detik**, menurunkan autokorelasi return frekuensi tinggi secara drastis dan menghilangkan *stale quotes* bagi pelaku lambat.
- **Data & periode uji:** Data transaksi per-detik/tick EBS (EUR/USD, USD/JPY, EUR/JPY) dengan identifikasi order algoritmik vs manusia; periode 2003–2007.
- **Biaya transaksi dihitung atau tidak:** Ya (secara langsung menganalisis mikrostruktur *limit order*, *adverse selection*, dan peluang arbitrase bersih).
- **Kelemahan metodologi / bias:** Berfokus pada pasangan FX mayor 2003–2007; sejak itu kecepatan HFT di FX & XAUUSD telah meningkat ribuan kali lipat (mikrodetik), membuat ketertinggalan sistem ritel M5 + latensi LLM 60 detik makin tak tertandingi.
- **Replikasi / uji ulang pihak lain:** Temuan sentral literatur HFT (`S51`); menjadi landasan mengapa strategi reaksi berita M5 untuk ritel tidak memiliki keunggulan informasi.

### S36
- **Sitasi & URL:** Lucca, D. O., & Moench, E. (2015). The Pre‐FOMC Announcement Drift. *The Journal of Finance*, 70(1), 329–371. https://doi.org/10.1111/jofi.12196
- **Tipe:** Paper
- **Klaim utama:** Mendokumentasikan anomali besar historis di mana sebagian besar *excess return* ekuitas AS (1994–2011) terjadi dalam jendela 24 jam menjelang pengumuman resmi FOMC (namun mencatat efek pada aset safe-haven/obligasi jauh lebih lemah atau tidak ada).
- **Data & periode uji:** Indeks S&P 500, ekuitas internasional, dan aset lintas kelas (termasuk surat utang); data intraday/harian; periode 1994–2011.
- **Biaya transaksi dihitung atau tidak:** Parsial (strategi sangat rendah frekuensi — 8 kali/tahun — sehingga biaya kecil di S&P 500 futures).
- **Kelemahan metodologi / bias:** Sampel berhenti di 2011; banyak trader ritel mengekstrapolasi anomali FOMC secara keliru ke pasar emas intraday M5 tanpa menyadari peluruhan pasca-publikasi.
- **Replikasi / uji ulang pihak lain:** **Dibantah/melemah drastis secara out-of-sample** oleh Kurov, Wolfe & Gilbert (`S37`) — contoh klasik anomali makro yang menghilang pasca-2015!

### S37
- **Sitasi & URL:** Kurov, A., Wolfe, M. H., & Gilbert, T. (2021). The disappearing pre-FOMC announcement drift. *Finance Research Letters*, 40, 101781. https://doi.org/10.1016/j.frl.2020.101781
- **Tipe:** Paper
- **Klaim utama:** Memperpanjang sampel Lucca & Moench (`S36`) hingga Desember 2019 dan membuktikan bahwa **pre-FOMC announcement drift secara praktis telah menghilang setelah 2015**, terutama terkait penurunan ketidakpastian pasca-adopsi konferensi pers reguler The Fed serta perhatian publik pasca-publikasi akademik.
- **Data & periode uji:** S&P 500 / E-mini futures intraday sekitar rapat FOMC; periode 1994–2019 (uji khusus pasca-2011 dan pasca-2015).
- **Biaya transaksi dihitung atau tidak:** Tidak (bahkan return kotor pra-biaya sudah menghilang menjadi tidak signifikan pasca-2015).
- **Kelemahan metodologi / bias:** Sampel berakhir tepat sebelum guncangan COVID-2020 dan siklus kenaikan suku bunga 2022–2024; tetap menjadi peringatan kuat terhadap strategi kalender makro yang dilatih hanya pada satu rezim sejarah.
- **Replikasi / uji ulang pihak lain:** Konsisten dengan analisis Ben Dor & Rosa (2019) tentang peluruhan drift FOMC dan fenomena umum *post-publication decay* anomali finansial.

---

## Topik 6: Hubungan Emas dengan DXY & US Real Yields (TIPS 10Y) & Ketidakstabilan Rezim (`S38`–`S45`)

### S38
- **Sitasi & URL:** Capie, F., Mills, T. C., & Wood, G. (2005). Gold as a hedge against the dollar. *Journal of International Financial Markets, Institutions and Money*, 15(4), 343–352. https://doi.org/10.1016/j.intfin.2004.07.002
- **Tipe:** Paper
- **Klaim utama:** Emas secara historis berfungsi sebagai lindung nilai (*hedge*) terhadap depresiasi Dolar AS (terhadap GBP dan JPY), **tetapi kekuatan hubungannya sangat bervariasi antar waktu (*time-varying*) dan bergantung pada episode politik/makroekonomi tertentu**.
- **Data & periode uji:** Harga emas spot London dan nilai tukar USD/GBP serta USD/JPY; data mingguan; periode 1971–2004 (pasca-Bretton Woods).
- **Biaya transaksi dihitung atau tidak:** Tidak (studi ekonometrika hubungan kointegrasi/regresi/GARCH).
- **Kelemahan metodologi / bias:** Frekuensi mingguan pra-2005; tidak bisa diekstrapolasi sebagai sinyal prediktif searah pada candle M5 (apalagi bila fitur DXY baru diketahui di akhir hari — rawan *look-ahead bias*).
- **Replikasi / uji ulang pihak lain:** Ketidakstabilan korelasi emas–USD dikonfirmasi berulang kali oleh survei O'Connor et al. (`S41`) dan rezim 2022–2025 (`S44`, `S45`).

### S39
- **Sitasi & URL:** Baur, D. G., & Lucey, B. M. (2010). Is Gold a Hedge or a Safe Haven? An Analysis of Stocks, Bonds and Gold. *Financial Review*, 45(2), 217–229. https://doi.org/10.1111/j.1540-6288.2010.00244.x
- **Tipe:** Paper
- **Klaim utama:** Membedakan secara formal *hedge* (korelasi rata-rata negatif/nol) vs *safe haven* (korelasi negatif saat kejatuhan ekstrem pasar): emas berfungsi sebagai *safe haven* terhadap saham AS/UK/Jerman, **namun efek safe haven tersebut sangat singkat (~15 hari perdagangan pasca-guncangan ekstrem)** dan tidak konsisten terhadap obligasi.
- **Data & periode uji:** Harga harian emas, indeks saham, dan indeks obligasi AS, Inggris, dan Jerman; periode 30 November 1995–30 November 2005.
- **Biaya transaksi dihitung atau tidak:** Tidak (estimasi regresi kuantil/interaksi guncangan ekstrem).
- **Kelemahan metodologi / bias:** Periode 1995–2005 tidak mencakup GFC 2008, pandemi 2020, maupun lonjakan suku bunga 2022–2024; efek harian tidak memberikan sinyal *timing* M5.
- **Replikasi / uji ulang pihak lain:** Diperluas oleh Baur & McDermott (2010) lintas pasar internasional dan diuji ulang di studi terbaru BIS (`S45`) yang menegaskan sifat *safe haven* emas sangat bergantung rezim (*state-dependent*).

### S40
- **Sitasi & URL:** Erb, C. B., & Harvey, C. R. (2013). The Golden Dilemma. *Financial Analysts Journal*, 69(4), 10–42. https://doi.org/10.2469/faj.v69.n4.1
- **Tipe:** Paper
- **Klaim utama:** Studi skeptis kanonik yang membongkar mitos populer emas: emas **gagal menjadi lindung nilai inflasi yang andal** dalam horizon investasi praktis (1–10 tahun), memiliki rasio harga riil yang berfluktuasi liar, dan meskipun secara historis berkorelasi negatif kuat dengan *US real interest rates* (TIPS 10Y) pada 1997–2012, tidak ada mekanisme penjangkar valuasi fundamental yang stabil dalam jangka pendek.
- **Data & periode uji:** Harga emas nominal & riil, CPI AS, imbal hasil TIPS 10Y (1997–2012), dan data historis multi-dekade (hingga berabad-abad untuk uji *golden constant*); frekuensi bulanan/tahunan.
- **Biaya transaksi dihitung atau tidak:** Tidak (studi valuasi makro & alokasi aset jangka panjang).
- **Kelemahan metodologi / bias:** Fokus pada horizon bulanan–tahunan (alokasi portofolio), bukan perdagangan intraday; tetapi korelasi kuat emas–TIPS 1997–2012 yang didokumentasikan di sini justru kemudian **mengalami structural break total pada 2022–2025** (`S44`, `S45`).
- **Replikasi / uji ulang pihak lain:** Menjadi rujukan utama literatur skeptis emas; peringatannya mengenai ketidakstabilan rezim makro emas terbukti dramatis pada dekade 2020-an.

### S41
- **Sitasi & URL:** O'Connor, F. A., Lucey, B. M., Batten, J. A., & Baur, D. G. (2015). The financial economics of gold — A survey. *International Review of Financial Analysis*, 41, 186–205. https://doi.org/10.1016/j.irfa.2015.07.005
- **Tipe:** Paper
- **Klaim utama:** Survei terlengkap atas literatur ekonomi finansial emas: menyimpulkan bahwa pasar emas secara umum **efisien secara lemah (*weak-form efficient*) pada era modern**, hubungan emas dengan USD, inflasi, dan suku bunga riil tidak stabil antar rezim, dan mayoritas strategi teknikal/musiman gagal menghasilkan alpha konsisten sesudah biaya.
- **Data & periode uji:** Sintesis sistematis ratusan studi akademik tentang pasar spot/futures/leasing/ETF emas dari dekade 1970-an hingga 2015.
- **Biaya transaksi dihitung atau tidak:** Parsial (merangkum temuan berbagai studi dengan dan tanpa biaya transaksi).
- **Kelemahan metodologi / bias:** Terbit 2015 sebelum reformasi pasca-2015 LBMA matang, sebelum lonjakan akumulasi bank sentral pasca-2022, dan sebelum era AI/LLM trading.
- **Replikasi / uji ulang pihak lain:** Menjadi survei acuan utama akademisi logam mulia; kesimpulan efisiensi pasar dan ketidakstabilan korelasi makro tetap utuh hingga 2025–2026 (`S44`, `S45`).

### S42
- **Sitasi & URL:** Barsky, R. B., Epstein, C., Lafont-Mueller, A., & Yoo, Y. (2021). What Drives Gold Prices? *Chicago Fed Letter*, No. 464, Federal Reserve Bank of Chicago (November 2021). https://www.chicagofed.org/publications/chicago-fed-letter/2021/464
- **Tipe:** Riset Institusi
- **Klaim utama:** Menggunakan kerangka teori biaya peluang (*opportunity cost*): ekspektasi **suku bunga riil jangka panjang AS (TIPS 10Y)** dan ekspektasi inflasi merupakan penggerak fundamental utama perubahan harga emas periode 2000-an–2021 — kenaikan suku bunga riil menekan emas, penurunan suku bunga riil mendorong reli emas.
- **Data & periode uji:** Harga emas spot/futures AS, imbal hasil TIPS 10Y, dan ekspektasi inflasi AS; data bulanan/triwulanan hingga 2021.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (riset makroekonomi bank sentral).
- **Kelemahan metodologi / bias:** **Terbit tepat sebelum structural break 2022–2025!** Model kesempatan-biaya berbasis TIPS 10Y yang sangat akurat hingga 2021 justru meleset parah ketika suku bunga riil melonjak 2022–2024 sementara emas mencetak rekor tertinggi baru (`S44`, `S45`).
- **Replikasi / uji ulang pihak lain:** Keterbatasan model suku bunga riil murni pasca-2022 langsung didokumentasikan oleh ECB (`S44`) dan BIS (`S45`), membuktikan bahaya *hardcoding* korelasi makro statis.

### S43
- **Sitasi & URL:** World Gold Council (WGC). (2025). *Gold Return Attribution Model (GRAM)*. Goldhub Analytical Tools. https://www.gold.org/goldhub/tools/gold-return-attribution-model
- **Tipe:** Riset Institusi
- **Klaim utama:** Mendekomposisi return emas pada frekuensi **mingguan dan bulanan** ke dalam empat kelompok penggerak (Ekspansi Ekonomi, Risiko & Ketidakpastian, Biaya Peluang [Suku Bunga & FX/DXY], serta Momentum) sekaligus secara eksplisit menyoroti **porsi residual yang tidak dapat dijelaskan oleh model makro standar** pada episode perubahan struktural.
- **Data & periode uji:** Return mingguan dan bulanan harga emas LBMA terhadap indeks suku bunga, DXY, volatilitas, dan arus ETF (historis bergulir hingga 2025).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (model atribusi return *ex-post*, bukan sistem trading).
- **Kelemahan metodologi / bias:** Merupakan model atribusi *contemporaneous* (penjelasan sezaman mingguan/bulanan), **BUKAN model peramalan prediktif M5**; di luar itu WGC adalah asosiasi industri pertambangan emas sehingga interpretasi naratifnya berpotensi optimis terhadap emas jangka panjang.
- **Replikasi / uji ulang pihak lain:** Residual besar tak-terjelaskan GRAM pada 2022–2025 sejajar dengan bukti empiris bank sentral (`S44`, `S45`) mengenai dominasi pembelian sektor resmi (*official sector*) dan risiko geopolitik.

### S44
- **Sitasi & URL:** Habib, M. M., Schwartz Blicke, O., Siciliano, E., & Wendelborn, J. (2025). What does the record price of gold tell us about risk perceptions in financial markets? *ECB Financial Stability Review*, May 2025, Box 2, European Central Bank. https://www.ecb.europa.eu/press/financial-stability-publications/fsr/focus/2025/html/ecb.fsrbox202505_02~7f616fcd3f.en.html
- **Tipe:** Riset Institusi
- **Klaim utama:** Reli rekor emas sejak 2023–2025 mencerminkan **patahnya korelasi historis antara emas, imbal hasil riil AS, dan pola *risk-off* tradisional**: permintaan struktural bank sentral (diversifikasi cadangan & lindung nilai risiko sanksi/geopolitik) menopang harga emas bahkan saat imbal hasil riil tetap tinggi, sementara konsentrasi posisi derivatif OTC emas menimbulkan risiko likuiditas dan volatilitas ekstrem (*margin calls*).
- **Data & periode uji:** Harga emas spot/derivatif, imbal hasil riil AS, survei pembelian cadangan bank sentral, dan data eksposur derivatif emas kawasan Euro hingga Mei 2025.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (analisis stabilitas keuangan bank sentral).
- **Kelemahan metodologi / bias:** Analisis makro-finansial frekuensi harian/bulanan, bukan studi mikrostruktur M5; namun merupakan **bukti institusional mutakhir bahwa fitur makro DXY/US10Y mengalami *regime break* berat pada 2022–2025**.
- **Replikasi / uji ulang pihak lain:** Diperkuat secara independen oleh penelitian BIS Working Paper No. 1380 (`S45`) tentang pergeseran rezim geopolitik dan kondisi finansial emas 2024–2026.

### S45
- **Sitasi & URL:** Guerra, R., & Zelpo, G. (2026). Chasing El Dorado: gold under shifting geopolitical and financial conditions. *BIS Working Papers*, No. 1380, Bank for International Settlements (6 October 2026). https://www.bis.org/publications/working-paper-1380-chasing-el-dorado-gold-under-shifting-geopolitical-and-financial-condition
- **Tipe:** Riset Institusi
- **Klaim utama:** Hubungan antara guncangan risiko geopolitik, kondisi finansial global, dan harga emas **melemah/berubah struktur pada 2024–2026**: lonjakan risiko geopolitik mendorong return emas jauh lebih kuat ketika kondisi finansial global longgar dibanding ketat, membuktikan sifat *safe haven* dan sensitivitas makro emas bersifat **state-dependent (tidak stasioner antar rezim)**.
- **Data & periode uji:** Harga emas global, indeks risiko geopolitik (ancaman & peristiwa terealisasi), dan indeks kondisi finansial global; analisis lintas rezim mencakup 2024–2026.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (working paper makro-ekonometrika bank sentral).
- **Kelemahan metodologi / bias:** Working paper terbaru (belum terbit di jurnal *peer-reviewed*); frekuensi makro/harian, bukan M5; tetap menjadi bukti paling mutakhir bahwa melatih AI/strategi pada korelasi tetap DXY/US10Y/VIX dari data 10 tahun lalu sangat rawan gagal saat rezim bergeser.
- **Replikasi / uji ulang pihak lain:** Sejalan langsung dengan temuan ECB (`S44`) dan literatur ketidakstabilan rezim emas (`S38`, `S40`).

---

## Topik 7: Biaya Transaksi, Bid-Ask Bounce, Adverse Selection & Erosi Alpha di 1m–5m (`S46`–`S57`)

### S46
- **Sitasi & URL:** Roll, R. (1984). A Simple Implicit Measure of the Effective Bid‐Ask Spread in an Efficient Market. *The Journal of Finance*, 39(4), 1127–1139. https://doi.org/10.1111/j.1540-6261.1984.tb03897.x
- **Tipe:** Paper
- **Klaim utama:** Di pasar yang sepenuhnya efisien (tanpa keunggulan prediktif sama sekali), pantulan harga transaksi antara sisi *bid* dan *ask* (**bid-ask bounce**) secara matematis menghasilkan **autokorelasi negatif orde pertama** pada perubahan harga ($\text{Spread} = 2\sqrt{-\text{Cov}}$) — yang sering menipu backtest frekuensi tinggi (1m–5m) seolah-olah terdapat sinyal *mean-reversion* yang profitabel!
- **Data & periode uji:** Bukti teoretis dan aplikasi empiris pada saham NYSE/AMEX harian/mingguan (1963–1982).
- **Biaya transaksi dihitung atau tidak:** Ya (model eksplisit atas efek spread bid-ask pada dinamika harga).
- **Kelemahan metodologi / bias:** Mengasumsikan pasar efisien tanpa *adverse selection* atau ketimpangan arus order; pada broker CFD MT5 yang menyimpan candle OHLC menggunakan harga **Bid** saja (bukan midpoint), entry BUY dieksekusi di **Ask = Bid + spread**, sehingga mengabaikan spread dinamis menghasilkan ilusi mean-reversion palsu di M5.
- **Replikasi / uji ulang pihak lain:** Fondasi permanen mikrostruktur pasar (`S57`); implikasinya pada *fake mean-reversion* di M1–M5 terkonfirmasi universal di seluruh pasar modern.

### S47
- **Sitasi & URL:** Glosten, L. R., & Milgrom, P. R. (1985). Bid, ask and transaction prices in a specialist market with heterogeneously informed traders. *Journal of Financial Economics*, 14(1), 71–100. https://doi.org/10.1016/0304-405X(85)90044-3
- **Tipe:** Paper
- **Klaim utama:** Bahkan jika penyedia likuiditas netral risiko dan tanpa biaya operasional, spread bid-ask positif tetap muncul murni akibat **seleksi merugikan (*adverse selection*)**: pelaku yang memasang order pasif (*limit order* / market maker) secara sistematis kalah terhadap trader terinformasi (*informed flow*) dan hanya menutup kerugian lewat spread terhadap trader tidak terinformasi.
- **Data & periode uji:** Model teoretis mikrostruktur perdagangan sekuensial berbasis pembaruan Bayesian.
- **Biaya transaksi dihitung atau tidak:** Ya (menurunkan secara endogen besarnya bid-ask spread dari asimetri informasi).
- **Kelemahan metodologi / bias:** Model teoretis bergaya *specialist* satu-unit; tidak memodelkan antrean prioritas waktu *limit order book* (LOB) modern secara langsung, yang kemudian diperluas oleh `S48`–`S51`.
- **Replikasi / uji ulang pihak lain:** Salah satu pilar teori mikrostruktur pasar; menjelaskan mengapa memasang *limit order* pasif di M5 XAUUSD untuk "menghemat spread" cenderung terisi penuh ketika harga menembus berlawanan arah (*toxic fill*) dan gagal terisi ketika harga langsung berbalik menguntungkan!

### S48
- **Sitasi & URL:** Handa, P., & Schwartz, R. A. (1996). Limit Order Trading. *The Journal of Finance*, 51(5), 1835–1861. https://doi.org/10.1111/j.1540-6261.1996.tb05228.x
- **Tipe:** Paper
- **Klaim utama:** Menganalisis secara formal ekonomi perdagangan *limit order* vs *market order*: limit order memang menangkap spread dan volatilitas transitori jangka pendek, **namun menanggung dua biaya tersembunyi besar: risiko tidak terisi (*non-execution risk*) saat harga bergerak searah prediksi dan *adverse selection* saat informasi baru menggerakkan pasar menembus harga limit**.
- **Data & periode uji:** Model analitis keseimbangan & simulasi empiris berbasis data perdagangan NYSE (30 saham DJIA, 1988).
- **Biaya transaksi dihitung atau tidak:** Ya (memodelkan langsung spread, biaya ketidakseimbangan eksekusi, dan probabilitas *fill*).
- **Kelemahan metodologi / bias:** Data pra-HFT 1988; di era modern ketika HFT membatalkan/memperbarui kuotasi dalam mikrodetik (`S35`, `S51`), limit order statis milik bot ritel M5 (tanpa fitur *cancel/replace* cepat) menghadapi *adverse selection* jauh lebih parah!
- **Replikasi / uji ulang pihak lain:** Diperkuat secara ekonometrika oleh Lo, MacKinlay & Zhang (`S49`) dan literatur LOB modern (`S50`, `S57`).

### S49
- **Sitasi & URL:** Lo, A. W., MacKinlay, A. C., & Zhang, J. (2002). Econometric models of limit-order executions. *Journal of Financial Economics*, 65(1), 31–71. https://doi.org/10.1016/S0304-405X(02)00134-4
- **Tipe:** Paper
- **Klaim utama:** Memodelkan waktu eksekusi *limit order* melalui *survival analysis*: **asumsi backtest naif bahwa limit order otomatis terisi begitu harga menyentuh level limit (*first-passage-time*) salah secara sistematis dan sangat melebih-lebihkan tingkat eksekusi dan profitabilitas nyata** karena antrean prioritas dan keterbatasan kedalaman order.
- **Data & periode uji:** Data aktual order dan eksekusi *limit order* pada 100 saham S&P 500 dari broker institusional (ITG); periode Agustus 1994–Agustus 1995.
- **Biaya transaksi dihitung atau tidak:** Ya (memodelkan langsung probabilitas *fill*, waktu tunggu, dan biaya peluang non-eksekusi).
- **Kelemahan metodologi / bias:** Data saham AS 1994–1995 (bukan CFD XAUUSD); meski demikian di broker CFD MT5 pun kondisi *touch-without-fill* terjadi karena grafik OHLC hanya mencatat harga Bid (bukan Ask), ditambah spread dan slippage saat volatilitas naik!
- **Replikasi / uji ulang pihak lain:** Menjadi referensi standar mengapa simulasi *limit/pending order* di Fase 2 dan Fase 5 WAJIB memperhitungkan *non-fill*, kebutuhan *price penetration* melewati spread, dan *adverse selection* (bukan dinilai seperti market order di `close[t]`!).

### S50
- **Sitasi & URL:** Cont, R., Kukanov, A., & Stoikov, S. (2014). The Price Impact of Order Book Events. *Journal of Financial Econometrics*, 12(1), 47–88. https://doi.org/10.1093/jjfinec/nbt003
- **Tipe:** Paper
- **Klaim utama:** Perubahan harga jangka sangat pendek (detik–menit) dijelaskan secara linier oleh **Order Flow Imbalance (OFI)** pada antrean terbaik *limit order book* (Level-1 bid/ask size additions, cancellations, executions), dengan kemiringan dampak harga berbanding terbalik dengan kedalaman pasar.
- **Data & periode uji:** Data *tick-by-tick* TAQ / Level-1 LOB untuk 50 saham S&P 500 (April 2010), interval 10 detik hingga 5 menit.
- **Biaya transaksi dihitung atau tidak:** Ya (mengukur langsung dampak harga mikrostruktur dan biaya likuiditas).
- **Kelemahan metodologi / bias:** Membutuhkan data kedalaman *order book* (Level-1/Level-2 size) berlatensi milidetik yang **TIDAK TERSEDIA di feed OHLCV MT5 ritel HFM XAUUSD** — membuktikan keterbatasan struktural trader M5 yang hanya melihat 4 angka OHLC + tick volume broker.
- **Replikasi / uji ulang pihak lain:** Direplikasi luas di pasar futures dan kripto; mengonfirmasi bahwa keunggulan prediktif terkuat pada horizon 1m–5m berasal dari mikrostruktur LOB, bukan indikator lag OHLC seperti SMA/MACD/RSI.

### S51
- **Sitasi & URL:** O’Hara, M. (2015). High frequency market microstructure. *Journal of Financial Economics*, 116(2), 257–270. https://doi.org/10.1016/j.jfineco.2015.01.003
- **Tipe:** Paper
- **Klaim utama:** Merangkum transformasi fundamental mikrostruktur pasar di era *High-Frequency Trading* (HFT): di pasar modern yang terfragmentasi dan digerakkan mesin berkecepatan mikrodetik, informasi baru langsung diserap secara instan dan pelaku berkecepatan rendah menghadapi toksisitas arus order (*toxic flow*) serta pelebaran biaya implisit saat pasar bergerak cepat.
- **Data & periode uji:** Survei analitis & sintesis empiris mikrostruktur pasar elektronik modern (ekuitas, futures, FX) hingga 2014.
- **Biaya transaksi dihitung atau tidak:** Ya (fokus langsung pada biaya eksekusi implisit, toksisitas arus order, dan struktur spread modern).
- **Kelemahan metodologi / bias:** Artikel tinjauan konseptual/empiris lintas pasar, bukan backtest khusus XAUUSD; namun menjelaskan secara tuntas mengapa bot M5 ritel dengan delay 5 menit + 60 detik inferensi LLM berada di sisi paling rentan ekosistem mikrostruktur.
- **Replikasi / uji ulang pihak lain:** Sejalan dengan temuan empiris Chaboud et al. (`S35`) dan literatur eksekusi modern (`S53`).

### S52
- **Sitasi & URL:** Novy-Marx, R., & Velikov, M. (2016). A Taxonomy of Anomalies and Their Trading Costs. *Review of Financial Studies*, 29(1), 104–147. https://doi.org/10.1093/rfs/hhv063
- **Tipe:** Paper
- **Klaim utama:** Mengevaluasi 23 anomali pasar terkenal sesudah memperhitungkan biaya transaksi realistis (*effective bid-ask spreads*): anomali ber-*turnover* rendah (<50%/bulan) sebagian bertahan dengan mitigasi biaya (*buy/hold spread*), **tetapi hampir seluruh strategi ber-turnover tinggi langsung hancur/negatif setelah biaya transaksi!**
- **Data & periode uji:** Saham AS (CRSP/Compustat) dengan estimasi *effective spreads* dari TAQ/Hasbrouck; periode 1963–2013.
- **Biaya transaksi dihitung atau tidak:** Ya (fokus utama studi pada dampak biaya transaksi bersih dan strategi mitigasi *turnover*).
- **Kelemahan metodologi / bias:** Berfokus pada anomali saham bulanan/harian AS; pada XAUUSD M5 dengan hingga 5 transaksi/hari (~100+ transaksi/bulan), *turnover* jauh lebih ekstrem daripada anomali ekuitas tertinggi di studi ini sehingga erosi biaya berlipat ganda!
- **Replikasi / uji ulang pihak lain:** Diperkuat oleh Patton & Weller (`S53`) menggunakan biaya eksekusi nyata dana kelolaan institusional.

### S53
- **Sitasi & URL:** Patton, A. J., & Weller, B. M. (2020). What you see is not what you get: The costs of trading market anomalies. *Journal of Financial Economics*, 137(2), 515–549. https://doi.org/10.1016/j.jfineco.2020.02.012
- **Tipe:** Paper
- **Klaim utama:** Mengukur **biaya implementasi riil (*implementation shortfall*)** secara empiris dari transaksi dana kelolaan aktif dibanding return kertas (*paper returns*): biaya trading aktual di pasar nyata **menghapus seluruh atau sebagian besar alpha on-paper** dari strategi momentum dan pembalikan berfrekuensi tinggi.
- **Data & periode uji:** Data transaksi aktual reksa dana AS dan portofolio faktor pasar saham AS; periode 1970–2016 (analisis biaya implementasi inti 1998–2016).
- **Biaya transaksi dihitung atau tidak:** Ya (estimasi empiris biaya implementasi total termasuk spread, dampak harga, dan *slippage*).
- **Kelemahan metodologi / bias:** Menggunakan data pasar saham AS institusional; bagi akun CFD ritel XAUUSD yang membayar spread retail penuh (~20–80 point) tanpa akses *midpoint matching*, jurang antara *paper return* dan *live return* justru lebih lebar.
- **Replikasi / uji ulang pihak lain:** Mengonfirmasi `S52` dengan data transaksi riil; membenarkan kewajiban uji skenario biaya 2x dan skenario *buruk/sangat buruk* di Fase 2, 5, dan 7.

### S54
- **Sitasi & URL:** Barber, B. M., Lee, Y.-T., Liu, Y.-J., & Odean, T. (2014). The cross-section of speculator skill: Evidence from day trading. *Journal of Financial Markets*, 18, 1–24. https://doi.org/10.1016/j.finmar.2013.05.006
- **Tipe:** Paper
- **Klaim utama:** Menganalisis seluruh populasi transaksi *day trader* individu di Bursa Efek Taiwan selama 15 tahun: **mayoritas besar day trader ritel kehilangan uang secara konsisten setiap tahun sesudah biaya transaksi** (kurang dari 1% populasi day trader mampu meraih profit positif secara konsisten bersih dari biaya dalam jangka panjang).
- **Data & periode uji:** Seluruh catatan transaksi lengkap Bursa Efek Taiwan (jutaan akun & transaksi harian); periode 1992–2006.
- **Biaya transaksi dihitung atau tidak:** Ya (komisi broker, pajak transaksi, dan eksekusi riil).
- **Kelemahan metodologi / bias:** Data pasar saham Taiwan dengan pajak transaksi saham dan dominasi trader manusia diskresioner 1992–2006; tetap menjadi *prior* empiris terkuat atas rendahnya probabilitas dasar (*base rate*) keberhasilan *day trading* ritel.
- **Replikasi / uji ulang pihak lain:** Direplikasi di pasar futures/derivatif modern Brasil oleh Chague, De-Losso & Giovannetti (`S55`) dan audit regulator Eropa ESMA (`S56`) dengan hasil yang bahkan lebih suram.

### S55
- **Sitasi & URL:** Chague, F., De-Losso, R., & Giovannetti, B. (2019/2020). Day Trading for a Living? *SSRN Working Paper 3423101* (terbit di *Brazilian Review of Finance*, 2020). https://doi.org/10.2139/ssrn.3423101
- **Tipe:** Paper
- **Klaim utama:** Melacak seluruh trader individu baru di pasar kontrak futures indeks/FX Brasil (2013–2015): di antara mereka yang bertahan *day trading* lebih dari 300 hari, **97% merugi bersih setelah biaya**, hanya ~1,1% menghasilkan di atas upah minimum Brasil, dan **tidak ditemukan bukti pembelajaran (*learning*)** — performa justru cenderung memburuk seiring frekuensi trading.
- **Data & periode uji:** Data administratif lengkap seluruh investor individu Brasil pada kontrak mini-index & mini-dollar futures (B3); kohort 2013–2015 dilacak hingga beberapa tahun ke depan.
- **Biaya transaksi dihitung atau tidak:** Ya (seluruh biaya bursa, komisi broker, dan harga eksekusi aktual).
- **Kelemahan metodologi / bias:** Mengukur populasi trader ritel diskresioner/semi-otomatis di Brasil (bukan strategi kuantitatif tervalidasi murni); namun karena menggunakan kontrak futures leverage tinggi (serupa profil risiko CFD XAUUSD), angka 97% rugi adalah *base rate* skeptis yang wajib disadari.
- **Replikasi / uji ulang pihak lain:** Konsisten ketat dengan Barber et al. (`S54`) dan data resmi regulator ESMA (`S56`).

### S56
- **Sitasi & URL:** European Securities and Markets Authority (ESMA). (2018). *ESMA agrees to prohibit binary options and restrict CFDs to protect retail investors* (27 March 2018; Decision (EU) 2018/796). https://www.esma.europa.eu/press-news/esma-news/esma-agrees-prohibit-binary-options-and-restrict-cfds-protect-retail-investors
- **Tipe:** Riset Institusi
- **Klaim utama:** Audit kolektif otoritas pengawas pasar modal nasional (NCA) se-Uni Eropa membuktikan bahwa **74% hingga 89% akun investor ritel mengalami kerugian uang saat memperdagangkan Contracts for Differences (CFDs)** — termasuk CFD logam mulia/emas dan FX — akibat kombinasi *leverage* tinggi, spread/biaya rollover, dan *overtrading* jangka pendek.
- **Data & periode uji:** Data agregat akun riil CFD ritel dari berbagai NCA lintas yurisdiksi Uni Eropa (audit pra-intervensi 2016–2018).
- **Biaya transaksi dihitung atau tidak:** Ya (mengukur PnL akun riil bersih sesudah seluruh spread, komisi, swap, dan *stop-out*).
- **Kelemahan metodologi / bias:** Merangkum seluruh akun CFD ritel (sebagian besar diskresioner tanpa disiplin risiko); meski demikian, ini adalah bukti langsung pada **struktur instrumen yang identik dengan proyek ini (CFD ritel leverage)**.
- **Replikasi / uji ulang pihak lain:** Pengungkapan wajib (*risk warning*) broker CFD berlisensi Eropa dan Inggris (FCA) dari 2018 hingga 2025 secara konsisten terus mengonfirmasi kisaran 70%–85% akun ritel merugi setiap kuartal.

### S57
- **Sitasi & URL:** Harris, L. (2003 [copyright 2002]). *Trading and Exchanges: Market Microstructure for Practitioners*. Oxford University Press. https://doi.org/10.1093/oso/9780195144703.001.0001
- **Tipe:** Buku/Teknis
- **Klaim utama:** Buku rujukan kanonik mikrostruktur pasar: trading jangka pendek adalah **permainan berjumlah nol (*zero-sum game*) sebelum biaya dan berjumlah negatif (*negative-sum game*) sesudah biaya**; agar strategi bertahan, trader wajib mengidentifikasi secara eksplisit *siapa pihak lawan transaksi yang bersedia kalah* (mis. *hedger* mendesak, *liquidity demander* institusional) serta memodelkan spread, slippage, dan *adverse selection* pada limit/stop order.
- **Data & periode uji:** Sintesis prinsip ekonomi, studi kasus bursa, dan bukti empiris pasar saham, futures, dan FX.
- **Biaya transaksi dihitung atau tidak:** Ya (kerangka inti buku berpusat pada biaya eksekusi eksplisit dan implisit).
- **Kelemahan metodologi / bias:** Terbit 2003 (sebelum era HFT modern & kripto/LLM); namun prinsip dasarnya (*negative-sum game*, *adverse selection*, *order precedence*) justru semakin relevan dan keras di era mesin modern (`S51`).
- **Replikasi / uji ulang pihak lain:** Buku teks standar industri kuantitatif dan akademik mikrostruktur pasar di seluruh dunia.

---

## Topik 8: Overfitting Backtest & Multiple Testing (`S58`–`S65`)

### S58
- **Sitasi & URL:** White, H. (2000). A Reality Check for Data Snooping. *Econometrica*, 68(5), 1097–1126. https://doi.org/10.1111/1468-0262.00152
- **Tipe:** Paper
- **Klaim utama:** Memperkenalkan **White's Reality Check (RC)** berbasis *stationary bootstrap* untuk menguji apakah strategi terbaik di antara banyak spesifikasi yang dicoba pada dataset historis yang sama benar-benar mengalahkan benchmark, atau sekadar artefak *data snooping* (pemilihan maksimum dari banyak uji kebetulan).
- **Data & periode uji:** Derivasi teoretis asimtotik + ilustrasi aplikasi pada aturan prediksi finansial.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (uji hipotesis ekonometrika umum — dapat diterapkan pada return bersih pasca-biaya).
- **Kelemahan metodologi / bias:** Cenderung konservatif (memiliki daya uji / *statistical power* rendah) ketika himpunan kandidat dipenuhi banyak strategi yang performanya sangat buruk karena menggunakan *least favorable configuration* (LFC) — kelemahan yang kemudian diperbaiki oleh Hansen (`S59`).
- **Replikasi / uji ulang pihak lain:** Menjadi fondasi seluruh uji *data snooping* modern (`S04`, `S06`, `S07`) dan diperluas langsung oleh `S59` dan `S60`.

### S59
- **Sitasi & URL:** Hansen, P. R. (2005). A Test for Superior Predictive Ability. *Journal of Business & Economic Statistics*, 23(4), 365–380. https://doi.org/10.1198/073500105000000063
- **Tipe:** Paper
- **Klaim utama:** Memperkenalkan uji **Superior Predictive Ability (SPA)** yang memperbaiki dua kelemahan White's Reality Check (`S58`) lewat (1) statistik uji terstudentisasi (*studentized test statistic*) dan (2) distribusi nol yang lebih realistis sehingga tidak terdistorsi oleh strategi-strategi buruk yang tidak relevan, menghasilkan daya uji jauh lebih kuat tanpa mengorbankan kontrol bias *data snooping*.
- **Data & periode uji:** Bukti teoretis, simulasi Monte Carlo, dan evaluasi model peramalan volatilitas/finansial.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (metodologi uji statistik).
- **Kelemahan metodologi / bias:** Seperti RC, SPA adalah uji satu-langkah (*single-step*) yang hanya menjawab apakah *setidaknya satu* strategi mengalahkan benchmark, bukan *strategi mana saja* yang benar-benar unggul; selain itu tetap membutuhkan pemilihan ukuran blok bootstrap yang hati-hati untuk data berautokorelasi.
- **Replikasi / uji ulang pihak lain:** Diadopsi sangat luas dalam evaluasi model peramalan volatilitas (`S28`, `S29`) dan strategi trading kuantitatif.

### S60
- **Sitasi & URL:** Romano, J. P., & Wolf, M. (2005). Stepwise Multiple Testing as Formalized Data Snooping. *Econometrica*, 73(4), 1237–1282. https://doi.org/10.1111/j.1468-0262.2005.00615.x
- **Tipe:** Paper
- **Klaim utama:** Mengembangkan prosedur **Stepwise Multiple Testing (StepM)** yang mengontrol *Familywise Error Rate* (FWER) secara asimtotik sambil mampu mengidentifikasi **seluruh strategi yang benar-benar mengalahkan benchmark** secara bertahap (bukan hanya yang terbaik satu saja), dengan daya uji lebih tinggi dibanding koreksi Bonferroni/Holm tradisional karena mempertahankan struktur ketergantungan lintas strategi.
- **Data & periode uji:** Derivasi teoretis, simulasi Monte Carlo, dan aplikasi empiris evaluasi strategi trading & seleksi reksa dana.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (metodologi ekonometrika *multiple testing*).
- **Kelemahan metodologi / bias:** Pengendalian FWER sangat ketat bila jumlah strategi $M$ sangat besar (ribuan); untuk $M$ besar, alternatif *False Discovery Rate* (FDR, seperti `S09`) atau DSR (`S62`) sering dipakai sebagai pelengkap.
- **Replikasi / uji ulang pihak lain:** Diaplikasikan luas pada evaluasi strategi kuantitatif & faktor finansial (`S07`, `S64`).

### S61
- **Sitasi & URL:** Bailey, D. H., Borwein, J. M., López de Prado, M., & Zhu, Q. J. (2014). Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance. *Notices of the American Mathematical Society*, 61(5), 458–471. https://doi.org/10.1090/noti1105
- **Tipe:** Paper
- **Klaim utama:** Membuktikan secara matematis bahwa **semakin banyak variasi parameter/strategi ($N$) yang dicoba pada sampel terbatas ($T$), semakin tinggi ekspektasi Sharpe ratio maksimum palsu (*Minimum Backtest Length*)** — bahkan pada seri acak murni! Mencoba 45 konfigurasi independen pada data 5 tahun saja sudah cukup mudah memproduksi backtest dengan Sharpe > 1 yang **ekspektasi out-of-sample-nya negatif**.
- **Data & periode uji:** Bukti matematis teori nilai ekstrem (*extreme value theory*) dan simulasi Monte Carlo.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (bukti matematis *selection bias* under multiple testing).
- **Kelemahan metodologi / bias:** Mengasumsikan uji coba independen (pada praktiknya grid parameter berkorelasi sehingga *effective number of independent trials* $N_{\text{eff}} \le N$); meski begitu, batas bawah risiko overfitting tetap sangat tajam bagi Fase 5 (30 ide -> saring maks 12, maks 3 parameter).
- **Replikasi / uji ulang pihak lain:** Menjadi makalah dasar bagi DSR (`S62`), PBO (`S63`), dan pedoman anti-overfitting AFML (`S65`).

### S62
- **Sitasi & URL:** Bailey, D. H., & López de Prado, M. (2014). The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting, and Non-Normality. *The Journal of Portfolio Management*, 40(5), 94–107. https://doi.org/10.3905/jpm.2014.40.5.094
- **Tipe:** Paper
- **Klaim utama:** Memperkenalkan **Deflated Sharpe Ratio (DSR)** — generalisasi *Probabilistic Sharpe Ratio* yang menurunkan ambang Sharpe observasi dengan memperhitungkan secara simultan: (1) jumlah percobaan ($N$) dan varians Sharpe lintas percobaan (*selection bias*), (2) panjang sampel ($T$), serta (3) **skewness dan kurtosis berlebih (*fat tails*)** dari distribusi return strategi.
- **Data & periode uji:** Derivasi analitis dan demonstrasi numerik pada strategi non-normal/multi-uji.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (metrik evaluasi statistik; wajib dihitung atas seri return *bersih pasca-biaya*).
- **Kelemahan metodologi / bias:** Sensitif terhadap estimasi jumlah percobaan independen efektif ($N_{\text{eff}}$) — menuntut pencatatan disiplin atas **SELURUH** percobaan termasuk yang gagal (seperti kewajiban `riset/percobaan.csv` di proyek ini!).
- **Replikasi / uji ulang pihak lain:** Menjadi metrik standar industri kuantitatif dan diwajibkan langsung di `riset/BRIEF.md` Fase 5.

### S63
- **Sitasi & URL:** Bailey, D., Borwein, J., López de Prado, M., & Zhu, Q. J. (2016/2017). The probability of backtest overfitting. *The Journal of Computational Finance*, 20(4), 39–69 (published online 2016). https://doi.org/10.21314/JCF.2016.322
- **Tipe:** Paper
- **Klaim utama:** Memperkenalkan **Combinatorially Symmetric Cross-Validation (CSCV)** untuk mengestimasi **Probability of Backtest Overfitting (PBO)** — peluang bahwa strategi yang berperingkat terbaik secara *in-sample* justru berkinerja di bawah median kinerja seluruh konfigurasi pada data *out-of-sample*, sekaligus menunjukkan bahwa **walk-forward satu jalur saja tidak cukup kebal terhadap overfitting**.
- **Data & periode uji:** Kerangka matematis CSCV dan studi kasus simulasi strategi futures/ekuitas (termasuk strategi teknikal/musiman).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (kerangka validasi silang statistik).
- **Kelemahan metodologi / bias:** CSCV memecah data menjadi $S$ blok dan mengombinasikannya secara simetris, sehingga untuk seri dengan autokorelasi atau *regime shift* kuat tetap perlu *purging/embargo* antar batas blok agar tidak bocor.
- **Replikasi / uji ulang pihak lain:** Diadopsi secara luas sebagai uji wajib anti-overfitting di literatur kuantitatif dan diwajibkan eksplisit pada Fase 5 `riset/BRIEF.md`.

### S64
- **Sitasi & URL:** Harvey, C. R., Liu, Y., & Zhu, H. (2016). … and the Cross-Section of Expected Returns. *Review of Financial Studies*, 29(1), 5–68. https://doi.org/10.1093/rfs/hhv059
- **Tipe:** Paper
- **Klaim utama:** Mengkatalogkan lebih dari 300 faktor akademik yang dipublikasikan untuk menjelaskan return aset dan membuktikan dengan koreksi *multiple testing* (Bonferroni, Holm, Benjamini-Hochberg-Yekutieli) bahwa **sebagian besar temuan faktor finansial yang dilaporkan signifikan pada $t > 2{,}0$ kemungkinan besar adalah *false discoveries***; merekomendasikan **ambang batas baru $t$-stat $> 3{,}0$** untuk setiap sinyal/faktor baru!
- **Data & periode uji:** Meta-analisis >300 faktor *cross-sectional* dari publikasi jurnal keuangan top selama 1967–2012.
- **Biaya transaksi dihitung atau tidak:** Tidak (bahkan sebelum biaya transaksi pun sebagian besar faktor gugur pada ambang *multiple testing*).
- **Kelemahan metodologi / bias:** Berfokus pada faktor *cross-sectional* saham AS; meski demikian, pelajaran statistiknya berlaku langsung bagi *time-series strategy mining* di XAUUSD M5: $p < 0{,}05$ ($t \approx 2{,}0$) **tidak memadai** ketika menguji 30 ide strategi!
- **Replikasi / uji ulang pihak lain:** Salah satu makalah paling berpengaruh dalam krisis replikasi keuangan modern; memperkuat konsensus `S61`–`S63`.

### S65
- **Sitasi & URL:** López de Prado, M. (2018). *Advances in Financial Machine Learning*. John Wiley & Sons (ISBN 978-1-119-48208-6). https://www.wiley.com/en-us/Advances+in+Financial+Machine+Learning-p-9781119482086
- **Tipe:** Buku/Teknis
- **Klaim utama:** Menetapkan metodologi modern rekayasa kuantitatif & ML finansial untuk mencegah kebocoran dan overfitting: **Purged & Embargoed K-Fold CV** (menghapus observasi latih yang labelnya tumpang-tindih waktu dengan data uji), **Triple-Barrier Labeling** (profit-take, stop-loss, batas waktu), *meta-labeling*, serta peringatan bahwa **kebanyakan backtest finansial gagal live karena data leakage, non-stationarity, dan seleksi berulang pada holdout yang tidak dikunci**.
- **Data & periode uji:** Metodologi teoretis-praktis dengan contoh kode Python pada data futures cair (E-mini S&P 500 dll.).
- **Biaya transaksi dihitung atau tidak:** Ya (membahas integrasi biaya, *bet sizing*, dan degradasi *out-of-sample*).
- **Kelemahan metodologi / bias:** Beberapa teknik (seperti *fractional differentiation* atau *volume bars*) tidak otomatis menciptakan alpha bila sinyal dasarnya kosong; tetap menjadi panduan paling tajam untuk membongkar kebocoran pada pipeline `colab_rl_grpo_qwen25_3b.ipynb` (split tanpa purge!) dan desain walk-forward berjeda di Fase 5.
- **Replikasi / uji ulang pihak lain:** Menjadi standar praktik *institutional quant ML* sejak 2018 dan konsisten penuh dengan makalah *peer-reviewed* penulis (`S61`–`S63`).

---

## Topik 9: Agen LLM untuk Trading & Penelitian Kritis yang Membongkar Kelemahannya (`S66`–`S79`)

### S66
- **Sitasi & URL:** Lopez-Lira, A., & Tang, Y. (2023). Can ChatGPT Forecast Stock Price Movements? Return Predictability and Large Language Models. *arXiv:2304.07619*. https://arxiv.org/abs/2304.07619
- **Tipe:** Paper
- **Klaim utama:** Skor sentimen berita utama saham (*news headlines*) dari LLM besar (ChatGPT / GPT-4) pada berita pasca-*knowledge-cutoff* secara signifikan memprediksi arah reaksi awal dan *drift* saham berikutnya, **namun efek terutama terkonsentrasi pada saham kecil (small-cap) dan berita negatif**, **kemampuan prediktif meningkat seiring ukuran model (model kecil jauh lebih lemah)**, dan **return strategi menurun seiring adopsi LLM yang makin luas**.
- **Data & periode uji:** Berita korporasi saham AS (CRSP/RavenPack) pasca-cutoff pelatihan LLM (2021–2023/2024); horizon harian/intraday setelah rilis berita.
- **Biaya transaksi dihitung atau tidak:** Parsial (mencatat bahwa reaksi awal ~90% *hit rate* bersifat **non-tradable**, sedangkan *subsequent drift* terutama ada pada saham kecil berbiaya transaksi & *limits to arbitrage* tinggi!).
- **Kelemahan metodologi / bias:** **Dua implikasi telak terhadap proyek ini:** (1) Prediktabilitas berasal dari pemrosesan **teks berita fundamental saham small-cap oleh model frontier besar (GPT-4)**, BUKAN dari model lokal kecil **3B parameter (`hfm-trader:3b`)** yang membaca bar angka teknikal XAUUSD M5 tanpa feed berita aktual; (2) bahkan di berita saham, alpha cepat tergerus seiring adopsi LLM.
- **Replikasi / uji ulang pihak lain:** Diuji ulang mengenai bias *look-ahead* dan *distraction* oleh Glasserman & Lin (`S72`) serta diperluas kritiknya oleh penulis yang sama pada `S74` tentang bahaya memorisasi!

### S67
- **Sitasi & URL:** Yang, H., Liu, X.-Y., & Wang, C. D. (2023). FinGPT: Open-Source Financial Large Language Models. *arXiv:2306.06031*. https://arxiv.org/abs/2306.06031
- **Tipe:** Paper
- **Klaim utama:** Memperkenalkan kerangka open-source **FinGPT** berbasis kurasi data finansial internet dan *fine-tuning* ringan LoRA/QLoRA (termasuk ide RL berbasis harga saham) untuk mendemokratisasi LLM finansial pada tugas sentimen, robo-advising, dan trading algoritmik.
- **Data & periode uji:** Makalah arsitektur/kerangka konseptual (bukan evaluasi backtest trading jangka panjang lintas rezim; demonstrasi terutama pada tugas NLP finansial).
- **Biaya transaksi dihitung atau tidak:** Tidak (tidak menyajikan backtest trading penuh dengan spread/slippage/biaya eksekusi).
- **Kelemahan metodologi / bias:** Berstatus *position/framework preprint* tanpa bukti empiris out-of-sample jangka panjang bahwa *fine-tuning* LoRA pada data harga historis menghasilkan alpha positif pasca-biaya pada komoditas atau M5.
- **Replikasi / uji ulang pihak lain:** Populer di ekosistem open-source, namun evaluasi jangka panjang agen LLM finansial (`S75`) menunjukkan arsitektur kompleks berbasis LLM gagal mengalahkan benchmark pasif pada uji bebas bias.

### S68
- **Sitasi & URL:** Yu, Y., Li, H., Chen, Z., Jiang, Y., Li, Y., Zhang, D., Liu, R., Suchow, J. W., & Khashanah, K. (2023). FinMem: A Performance-Enhanced LLM Trading Agent with Layered Memory and Character Design. *arXiv:2311.13743*. https://arxiv.org/abs/2311.13743
- **Tipe:** Paper
- **Klaim utama:** Memperkenalkan agen trading LLM **FinMem** dengan tiga modul (*Profiling* / karakter persona, *Layered Memory* berjangka pendek-menengah-panjang, dan *Decision-making*) serta mengklaim peningkatan return kumulatif dan Sharpe ratio di atas baseline RL/algoritmik pada trading saham harian.
- **Data & periode uji:** 4–5 saham teknologi/pertumbuhan AS (utamanya **TSLA, NFLX, AMZN, MSFT**); frekuensi **harian**; periode uji sangat sempit: **6 Oktober 2022 – 10 April 2023** (~6 bulan; warm-up 17 Agt – 5 Okt 2022).
- **Biaya transaksi dihitung atau tidak:** Tidak / Parsial (evaluasi utama berfokus pada return & Sharpe di ruang aksi diskrit tanpa pemodelan slippage *order book* dan biaya inferensi token).
- **Kelemahan metodologi / bias:** (1) Periode uji hanya **6 bulan** pada **segelintir saham mega-cap teknologi** (*cherry-picking* & *survivorship bias*); (2) rentan *look-ahead contamination* terhadap periode 2022–2023 pada LLM pra-latih; (3) frekuensi harian dengan dokumen 10-K/10-Q/berita, sama sekali bukan XAUUSD M5.
- **Replikasi / uji ulang pihak lain:** **Secara langsung diuji ulang dan DIBANTAH daya tahannya oleh FINSABER (`S75`)**: ketika diuji pada 100+ simbol selama 20 tahun, keunggulan FinMem luruh drastis dan kalah dari *Buy-and-Hold*!

### S69
- **Sitasi & URL:** Yu, Y., Yao, Z., Li, H., Deng, Z., Cao, Y., Chen, Z., Suchow, J. W., Liu, R., Cui, Z., Xu, Z., Zhang, D., Subbalakshmi, K., Xiong, G., He, Y., Huang, J., Li, D., & Xie, Q. (2024). FinCon: A Synthesized LLM Multi-Agent System with Conceptual Verbal Reinforcement for Enhanced Financial Decision Making. *Advances in Neural Information Processing Systems (NeurIPS 2024)* / *arXiv:2407.06567*. https://arxiv.org/abs/2407.06567
- **Tipe:** Paper
- **Klaim utama:** Memperkenalkan sistem multi-agen hierarkis manajer–analis **FinCon** dengan *Conceptual Verbal Reinforcement (CVRF)* (refleksi verbal episodik untuk memperbarui keyakinan investasi tanpa *fine-tuning* bobot), mengklaim pengurangan biaya komunikasi antar-agen dan performa lebih baik dibanding FinMem & baseline pada saham tunggal dan portofolio harian.
- **Data & periode uji:** 6 saham AS terpilih (termasuk GOOG, NIO, TSLA) untuk tugas saham tunggal & portofolio kecil; frekuensi **harian**; jendela historis pendek (di dalam era pra-2024).
- **Biaya transaksi dihitung atau tidak:** Tidak / Parsial (fokus pada metrik return/Sharpe/drawdown harian tanpa pemodelan *market impact*, slippage intraday, maupun biaya token LLM penuh).
- **Kelemahan metodologi / bias:** Semesta saham sangat sempit (6 saham), jendela uji singkat rawan kontaminasi pra-latih (`S74`), sangat bergantung pada model frontier besar (GPT-4), dan arsitektur refleksi verbal harian tidak dapat ditransfer langsung ke sinyal M5 berlatensi ketat.
- **Replikasi / uji ulang pihak lain:** Belum tervalidasi secara independen pada uji jangka panjang bebas *survivorship bias* lintas rezim atau pasar komoditas/FX intraday.

### S70
- **Sitasi & URL:** Zhang, C., Liu, X., Zhang, Z., Jin, M., Li, L., Wang, Z., Hua, W., Shu, D., Zhu, S., Jin, X., Li, S., Du, M., & Zhang, Y. (2024). When AI Meets Finance (StockAgent): Large Language Model-based Stock Trading in Simulated Real-world Environments. *arXiv:2407.18957*. https://arxiv.org/abs/2407.18957
- **Tipe:** Paper
- **Klaim utama:** Membangun lingkungan simulasi pasar saham multi-agen **StockAgent** untuk menguji perilaku trading LLM dalam merespons makroekonomi, kebijakan, dan fundamental sambil menghindari kebocoran data uji (*test-set leakage*) melalui pasar sintetis, serta menunjukkan perbedaan perilaku antar LLM berbeda (mis. GPT vs Gemini).
- **Data & periode uji:** Pasar saham simulasi sintetis berdurasi episode harian terbatas (bukan eksekusi pasar riil live).
- **Biaya transaksi dihitung atau tidak:** Ya (memasukkan pajak transaksi dan komisi simulasi $0,005/saham dengan min $1 dan maks $5,95 per transaksi).
- **Kelemahan metodologi / bias:** **Pasar simulasi murni antar agen LLM**, bukan pasar nyata melawan institusi/HFT (`S35`, `S51`); perilaku agen di lingkungan tertutup tidak membuktikan kemampuan menghasilkan alpha positif di pasar XAUUSD nyata.
- **Replikasi / uji ulang pihak lain:** Diakui berguna sebagai *testbed* simulasi perilaku (termasuk mendeteksi perilaku *herding* dan sensitivitas makro agen), bukan bukti keunggulan trading *live*.

### S71
- **Sitasi & URL:** Xiao, Y., Sun, E., Luo, D., & Wang, W. (2024). TradingAgents: Multi-Agents LLM Financial Trading Framework. *arXiv:2412.20138*. https://arxiv.org/abs/2412.20138
- **Tipe:** Paper
- **Klaim utama:** Mengusulkan kerangka multi-agen LLM **TradingAgents** yang meniru firma trading — terdiri dari analis fundamental/sentimen/teknikal, **peneliti Bull vs Bear yang berdebat**, tim manajemen risiko, dan trader eksekutor — serta melaporkan return kumulatif dan Sharpe lebih tinggi dari baseline pada beberapa saham teknologi besar. *(Arsitektur ini sangat paralel dengan desain "rapat 8 legenda AI -> trader -> veto risk" pada proyek ini!)*
- **Data & periode uji:** Saham mega-cap AS terpilih (**AAPL, GOOGL, AMZN**); frekuensi **harian**; periode uji **sangat pendek (~3 bulan dalam rentang pertengahan–akhir 2024)** karena keterbatasan biaya komputasi pemanggilan LLM berlapis!
- **Biaya transaksi dihitung atau tidak:** Tidak / Parsial (evaluasi ruang aksi diskrit buy/sell/hold harian tanpa simulasi slippage *order book* ketat dan tanpa mendebit biaya inferensi API/latensi).
- **Kelemahan metodologi / bias:** (1) **Ukuran sampel sangat kecil (~3 bulan pada 3 saham mega-cap)** — sama sekali tidak memiliki daya uji statistik (bandingkan dengan syarat `BRIEF.md`: minimal 200 trade dan tidak bergantung satu bulan!); (2) jendela 2024 merupakan *bull market* teknologi kuat; (3) biaya komputasi/latensi multi-panggilan yang diakui sendiri oleh penulis membuktikan ketidakcocokan langsung dengan bar M5 (rapat 60 detik = 20% panjang candle M5!).
- **Replikasi / uji ulang pihak lain:** Menjadi target utama kritik dalam literatur evaluasi kritis 2025 (`S75`, `S77`, `S78`, `S79`) karena jendela pendek, potensi *herding/sycophancy* debat, dan ketiadaan bukti *long-run out-of-sample*.

### S72
- **Sitasi & URL:** Glasserman, P., & Lin, C. (2023). Assessing Look-Ahead Bias in Stock Return Predictions Generated By GPT Sentiment Analysis. *arXiv:2309.17322*. https://arxiv.org/abs/2309.17322
- **Tipe:** Paper
- **Klaim utama:** Membuktikan adanya dua sumber bias sistematis ketika mem-backtest LLM pra-latih di data historis: (1) **look-ahead bias** (LLM sudah mengetahui return saham yang terjadi setelah berita tersebut) dan (2) **distraction effect** (pengetahuan umum pra-latih tentang entitas mengganggu pembacaan teks objektif) — bahkan berita yang dianonimkan mengungguli berita asli di dalam jendela pelatihan!
- **Data & periode uji:** Headline berita saham AS (bandingkan performa in-sample di dalam jendela pelatihan GPT vs out-of-sample pasca-cutoff).
- **Biaya transaksi dihitung atau tidak:** Tidak (studi isolasi metodologis atas bias *backtest* LLM).
- **Kelemahan metodologi / bias:** Fokus pada sentimen teks saham AS; pada proyek kita, risiko kontaminasi jauh lebih parah karena **`hfm-trader:3b` di-fine-tune langsung pada `XAUUSD_10Y_RL.csv.gz`**, sehingga setiap evaluasi di dalam rentang data latihnya tercemar *look-ahead / in-sample memorization* total!
- **Replikasi / uji ulang pihak lain:** Diperkuat jauh lebih keras oleh uji langsung *lookahead bias* Sarkar & Vafa (`S73`) dan studi memorisasi Lopez-Lira et al. (`S74`).

### S73
- **Sitasi & URL:** Sarkar, S., & Vafa, K. (2024). Lookahead Bias in Pretrained Language Models. *SSRN Working Paper 4754678*. https://doi.org/10.2139/ssrn.4754678
- **Tipe:** Paper
- **Klaim utama:** Merancang uji empiris langsung terhadap **lookahead bias** pada LLM pra-latih: membuktikan bahwa ketika diminta memprediksi risiko perusahaan dari transkrip *earnings call* pra-2020, LLM secara eksplisit membocorkan peristiwa masa depan (seperti pandemi COVID-19) yang mustahil diketahui saat itu — dan **instruksi prompt untuk mengabaikan masa depan GAGAL mencegah kebocoran tersebut**.
- **Data & periode uji:** Transkrip *earnings call* korporasi historis (pra-pandemi) dan biografi kandidat pemilu AS pada berbagai LLM pra-latih.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (studi validitas metodologis *forecasting* LLM).
- **Kelemahan metodologi / bias:** Menggunakan tugas prediksi teks korporasi/politik; namun membuktikan prinsip fundamental: **evaluasi LLM yang valid secara ilmiah HANYA sah pada data yang secara kronologis ketat berada SESUDAH seluruh proses pretraining dan fine-tuning selesai**.
- **Replikasi / uji ulang pihak lain:** Terkonfirmasi sepenuhnya oleh Lopez-Lira, Tang & Zhu (`S74`).

### S74
- **Sitasi & URL:** Lopez-Lira, A., Tang, Y., & Zhu, M. (2025). The Memorization Problem: Can We Trust LLMs' Economic Forecasts? *arXiv:2504.14765*. https://arxiv.org/abs/2504.14765
- **Tipe:** Paper
- **Klaim utama:** Membuktikan secara formal bahwa **kemampuan peramalan kontrafaktual LLM tidak dapat diidentifikasi (*non-identified*) pada periode mana pun yang tercakup dalam data latihnya**: LLM menghafal secara verbatim nilai data ekonomi dan finansial pra-cutoff, instruksi prompt gagal menghentikan hafalan, **bahkan penyamaran (*masking*) nama/tanggal gagal karena LLM merekonstruksi identitas dan tanggal dari konteks minimal**, sementara **pasca-cutoff tidak ada lagi kemampuan recall tersebut**!
- **Data & periode uji:** Seri data makroekonomi & finansial historis pra-cutoff vs pasca-cutoff pada berbagai LLM komersial dan *embeddings*.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (audit metodologis validitas *backtest* dan peramalan LLM).
- **Kelemahan metodologi / bias:** Fokus pada peramalan seri makro/finansial pada model besar; implikasinya **100% langsung dan fatal untuk Fase 6**: hasil backtest `hfm-trader:3b` di periode yang tercakup `XAUUSD_10Y_RL.csv.gz` **WAJIB ditandai tercemar dan tidak sah sebagai bukti keunggulan**!
- **Replikasi / uji ulang pihak lain:** Konsisten dengan `S72` dan `S73`, membentuk konsensus ilmiah bahwa *backtest in-training-window* pada LLM tidak bernilai bukti.

### S75
- **Sitasi & URL:** Li, W. W., Kim, H., Cucuringu, M., & Ma, T. (2025). Can LLM-based Financial Investing Strategies Outperform the Market in Long Run? (*KDD* / **FINSABER** Framework), *arXiv:2505.07078*. https://arxiv.org/abs/2505.07078
- **Tipe:** Paper
- **Klaim utama:** Pengujian ulang paling komprehensif terhadap agen trading LLM (termasuk **FinMem** `S68` dan FinAgent) menggunakan kerangka bebas-bias **FINSABER** pada **100+ simbol selama dua dekade (2004–2024)** termasuk saham yang telah *delisted* dan biaya eksekusi seragam: **seluruh keunggulan agen LLM yang dilaporkan di paper aslinya RUNTUH dalam uji jangka panjang dan kalah dari strategi pasif *Buy-and-Hold* secara risk-adjusted!** Analisis rezim menunjukkan agen LLM **terlalu konservatif di pasar bull** (ketinggalan reli) dan **terlalu agresif di pasar bear** (mengalami drawdown berat).
- **Data & periode uji:** 100+ simbol saham AS (termasuk konstituen historis & *delisted* untuk menghilangkan *survivorship bias*); rentang 20 tahun (2004–2024); frekuensi harian.
- **Biaya transaksi dihitung atau tidak:** Ya (membandingkan agen LLM, ML/DL, RL, dan aturan mekanis di bawah asumsi likuiditas dan biaya eksekusi yang seragam).
- **Kelemahan metodologi / bias:** Pengujian dilakukan pada saham AS harian (bukan XAUUSD M5); namun justru pada XAUUSD M5 di mana tidak ada arus dokumen fundamental baru setiap 5 menit dan biaya spread relatif lebih tinggi, prospek agen LLM jauh lebih berat lagi.
- **Replikasi / uji ulang pihak lain:** Paper ini sendiri merupakan **replikasi independen berskala besar** yang membantah klaim performa agen LLM trading generasi pertama (`S68`, dll.) dan memperingatkan agar **tidak menambah kompleksitas multi-agen** sebagai pengganti manajemen risiko dan deteksi tren.

### S76
- **Sitasi & URL:** Sharma, M., Tong, M., Korbak, T., Duvenaud, D., Askell, A., Bowman, S. R., et al. [19 penulis] (2023; ICLR 2024). Towards Understanding Sycophancy in Language Models. *arXiv:2310.13548*. https://arxiv.org/abs/2310.13548
- **Tipe:** Paper
- **Klaim utama:** Membuktikan bahwa **sycophancy** (kecenderungan LLM mengubah atau menyesuaikan jawabannya agar menyetujui keyakinan/framing lawan bicara alih-alih mempertahankan kebenaran) adalah perilaku sistematis pada 5 asisten AI mutakhir yang dilatih dengan umpan balik manusia (RLHF/preference models), bahkan ketika persetujuan tersebut jelas salah!
- **Data & periode uji:** 5 model LLM mutakhir dievaluasi lintas 4 tugas generasi teks dan analisis data preferensi manusia (*human preference datasets*).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (riset keamanan & perilaku penalaran LLM).
- **Kelemahan metodologi / bias:** Studi pada model asisten umum (bukan fine-tuned khusus trading); namun implikasinya langsung fatal bagi "rapat 8 legenda AI": jika sinyal quant awal atau legenda pertama menyatakan BUY/SELL dengan narasi meyakinkan, persona-persona berikutnya (yang menjalankan **bobot model 3B yang sama persis!**) rentan mengalami *sycophancy* dan konformitas semu — menciptakan ilusi konsensus tanpa independensi suara!
- **Replikasi / uji ulang pihak lain:** Diterima di ICLR 2024 dan menjadi mekanisme kunci di balik kegagalan debat multi-agen (`S78`).

### S77
- **Sitasi & URL:** Smit, A., Duckworth, P., Grinsztajn, N., Barrett, T. D., & Pretorius, A. (2023; ICML 2024). Should we be going MAD? A Look at Multi-Agent Debate Strategies for LLMs. *arXiv:2311.17371*. https://arxiv.org/abs/2311.17371
- **Tipe:** Paper
- **Klaim utama:** Melakukan benchmark ketat atas berbagai protokol **Multi-Agent Debate (MAD)** dari sisi akurasi, waktu, dan biaya komputasi: **sistem debat multi-agen dalam bentuk standarnya TIDAK secara andal mengungguli strategi prompting tunggal yang jauh lebih murah dan cepat** (seperti *self-consistency* atau *ensembling* jalur penalaran independen), dan sangat rapuh/sensitif terhadap *hyperparameter* seperti tingkat kesepakatan antar agen.
- **Data & periode uji:** Evaluasi sistematis lintas dataset penalaran standar dengan berbagai protokol debat (termasuk Multi-Persona) vs baseline non-debat.
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (mengevaluasi biaya komputasi/waktu inferensi vs akurasi).
- **Kelemahan metodologi / bias:** Diuji pada benchmark penalaran umum, bukan pasar keuangan langsung; namun langsung mematahkan asumsi bahwa menambah 8 persona debat berbiaya ~60 detik/rapat otomatis lebih baik daripada 1 pemanggilan AI tunggal atau bahkan tanpa AI sama sekali!
- **Replikasi / uji ulang pihak lain:** Diperkuat secara matematis oleh Estornell & Liu (`S78`) di NeurIPS 2024.

### S78
- **Sitasi & URL:** Estornell, A., & Liu, Y. (2024). Multi-LLM Debate: Framework, Principals, and Interventions. *Advances in Neural Information Processing Systems 37 (NeurIPS 2024)*, 28938–28964. https://doi.org/10.52202/079017-0911
- **Tipe:** Paper
- **Klaim utama:** Membuktikan secara teoretis dan empiris mekanisme kegagalan debat multi-LLM: ketika agen-agen debat berasal dari model/data latih yang homogen (seperti 8 legenda yang semuanya dijalankan dari **satu model `hfm-trader:3b` yang sama!**), debat tidak mengoreksi kesalahan melainkan mengalami **"tyranny of the majority" (herding / echo chamber)** — konvergen secara buta ke miskonsepsi bersama yang tertanam di data latih!
- **Data & periode uji:** Analisis teoretis formal dinamika debat multi-agen + eksperimen empiris lintas tugas penalaran pada berbagai konfigurasi LLM (NeurIPS 2024).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (teori & eksperimen sistem multi-agen AI).
- **Kelemahan metodologi / bias:** Evaluasi dilakukan pada tugas penalaran berjawaban benar/salah (*ground truth* objektif), sedangkan di pasar XAUUSD M5 rasio *signal-to-noise* jauh lebih buruk — sehingga risiko *echo chamber* dan *groupthink* 8 legenda homogen hampir pasti lebih parah!
- **Replikasi / uji ulang pihak lain:** Diterima di NeurIPS 2024; bersama `S76` dan `S77` menjadi bukti ilmiah terkuat untuk wajib menguji keragaman pendapat aktual (*inter-legend agreement / entropy*) dan *self-consistency* 8 legenda di Fase 6!

### S79
- **Sitasi & URL:** Atil, B., Aykent, S., Chittams, A., Fu, L., Passonneau, R. J., Radcliffe, E., Rajagopal, G. R., Sloan, A., Tudrej, T., Ture, F., Wu, Z., Xu, L., & Baldwin, B. (2024). Non-Determinism of "Deterministic" LLM Settings. *arXiv:2408.04667*. https://arxiv.org/abs/2408.04667
- **Tipe:** Paper
- **Klaim utama:** Menguji 5 LLM lintas 8 tugas selama 10 pengulangan pada **pengaturan yang diklaim deterministik (seperti `temperature=0`)**: **TIDAK ADA SATU PUN LLM yang secara konsisten menghasilkan output identik maupun akurasi yang dapat diulang** — variasi akurasi antar run alami mencapai **hingga 15%** dengan jurang performa terbaik vs terburuk mencapai **hingga 70%**, dipicu oleh non-asosiatifitas *floating-point* GPU dan penjadwalan *batching*.
- **Data & periode uji:** 5 model LLM pada 8 tugas standar (zero-shot & few-shot), masing-masing diulang 10 kali; memperkenalkan metrik kestabilan `TARr@N` (kesepakatan output mentah) dan `TARa@N` (kesepakatan jawaban terurai).
- **Biaya transaksi dihitung atau tidak:** Tidak berlaku (studi reliabilitas dan reproduksibilitas sistem LLM).
- **Kelemahan metodologi / bias:** Fokus pada layanan/inferensi LLM umum (termasuk *batching* GPU); pada Ollama lokal GPU tunggal (RTX 3050 4GB), kuantisasi + suhu sampling non-nol di rapat multi-persona membuat ketidakstabilan keputusan BUY/SELL/HOLD antar pengulangan input identik menjadi ancaman audit yang wajib diukur langsung di Fase 6!
- **Replikasi / uji ulang pihak lain:** Menjadi referensi utama kritik non-determinisme agen trading LLM (masalah auditabilitas & risiko rekomendasi berubah antara BUY dan SELL pada bar M5 yang sama persis).

---

## Indeks Cepat Kontra-Bukti Wajib (Ringkasan Peta Sumber)

Bagian ini memetakan sumber-sumber utama yang **secara langsung membantah atau melemahkan** lima klaim/strategi yang paling rawan ilusi di proyek XAUUSD M5 (sintesis mendalam tersedia di `riset/fase4_literatur/LAPORAN_FASE4.md`):

1. **Kontra-Bukti terhadap Analisis Teknikal Klasik (SMA 20/50/200, MACD, RSI) di Timeframe M5:**
   - `S06` (Marshall et al. 2008a): **0 dari 7.846 aturan TA** bertahan secara statistik pada data **5-menit (M5)** setelah kontrol *data snooping*.
   - `S07` (Marshall et al. 2008b): >7.000 aturan timing teknikal gagal menghasilkan profit konsisten pada 15 futures komoditas termasuk emas.
   - `S04` (Sullivan et al. 1999), `S09` (Bajgrowicz & Scaillet 2012), `S19` (Fang et al. 2014): kegagalan total OOS, ketiadaan persistensi *ex-ante*, dan pemusnahan profit oleh biaya transaksi minimal.
   - `S46` (Roll 1984) & `S50` (Cont et al. 2014): di M5, *mean-reversion* RSI/oscillator tercemar ilusi *bid-ask bounce*, sementara pergerakan nyata didorong LOB *order flow* yang tak terlihat di OHLC.
2. **Kontra-Bukti terhadap Breakout Intraday (ORB, Volatility Squeeze / Bollinger, Donchian/ATR):**
   - `S20` (Lento et al. 2007): Bollinger Band breakout konsisten kalah dari buy-and-hold setelah biaya.
   - `S19` (Fang et al. 2014) & `S06`–`S07`: channel/range breakout gagal out-of-sample pasca-publikasi dan pasca-biaya.
   - `S18` (Zarattini et al. 2024): ORB 5-menit hanya berhasil di saham AS berkat seleksi cross-sectional "Stocks in Play" (>7.000 saham) — **tidak berlaku untuk instrumen tunggal XAUUSD** — dan sangat rapuh terhadap slippage stop-market.
   - `S21`–`S22` (Moskowitz et al. 2012; Hurst et al. 2017): bukti empiris *trend-following* / Donchian berasal dari horizon **1–12 bulan** lintas puluhan aset, bukan breakout 5-menitan aset tunggal.
3. **Kontra-Bukti terhadap Eksploitasi Efek London Gold Fix Pasca-2015:**
   - `S11` (Aspris, Foley & O'Neill 2020) & `S15` (LBMA/IBA): reformasi **20 Maret 2015** mengganti konferensi telepon tertutup menjadi lelang elektronik transparan **LBMA Gold Price**, secara empiris memitigasi kebocoran informasi dan asimetri era lama (`S10`, Caminschi & Heaney 2014 yang hanya berlaku pra-2015).
   - `S12` (Hauptfleisch et al. 2016): *price discovery* emas didominasi COMEX NY secara rata-rata dan jam fix (10:30 / 15:00 waktu London) bergeser 1 jam terhadap UTC akibat DST Inggris — rawan bug zona waktu seperti yang ditemukan di kode eksisting.
4. **Kontra-Bukti terhadap Prediksi XAUUSD M5 Menggunakan Fitur Makro Harian (DXY, US10Y/TIPS, VIX) & Berita Makro:**
   - `S33` (Elder et al. 2012) & `S35` (Chaboud et al. 2014): penyesuaian harga emas terhadap rilis NFP/CPI/FOMC terjadi dalam **milidetik hingga 1–2 menit** — jendela **M5 (5 menit) sudah terlambat total**!
   - `S37` (Kurov et al. 2021): bahkan anomali populer *pre-FOMC drift* (`S36`) telah menghilang pasca-2015.
   - `S38` (Capie et al. 2005), `S40` (Erb & Harvey 2013), `S44` (ECB FSR Mei 2025), `S45` (BIS WP 1380, 2026): hubungan emas dengan DXY & US Real Yields (TIPS 10Y) mengalami **structural break besar pada 2022–2026** akibat pembelian bank sentral dan geopolitik, dan bersifat atribusi mingguan/bulanan (`S43`), bukan prediktor M5 — terlebih bila nilai harian DXY/US10Y/VIX baru diketahui saat penutupan hari (bocor masa depan di M5!).
5. **Kontra-Bukti terhadap Debat Multi-Agen LLM (8 Legenda AI / LLM 3B Lokal di M5):**
   - `S75` (FINSABER, Li et al. 2025): uji 20 tahun / 100+ simbol membuktikan keunggulan agen LLM trading (`S68`, dll.) **runtuh dan kalah dari *Buy-and-Hold***, terlalu konservatif di *bull* dan terlalu agresif di *bear*.
   - `S72` (Glasserman & Lin 2023), `S73` (Sarkar & Vafa 2024), `S74` (Lopez-Lira et al. 2025): memorisasi dan *look-ahead bias* membuat backtest LLM di dalam periode latihnya **tidak sah / non-identified** (kritis bagi `hfm-trader:3b` yang dilatih pada `XAUUSD_10Y_RL.csv.gz`!).
   - `S76` (Sharma et al. 2023), `S77` (Smit et al. 2023), `S78` (Estornell & Liu 2024): debat multi-agen homogen menghasilkan ***sycophancy* dan *tyranny of the majority* (herding)** serta tidak andal mengalahkan baseline prompting tunggal yang jauh lebih cepat.
   - `S79` (Atil et al. 2024) & `S66` (Lopez-Lira & Tang 2023): non-determinisme parah (variasi akurasi s.d. 15%, selisih *best-worst* s.d. 70%), kemampuan penalaran finansial merosot tajam pada model berukuran kecil (3B vs frontier), dan latensi ~60 detik/rapat menghancurkan keunggulan eksekusi di candle M5 (`S51`).
