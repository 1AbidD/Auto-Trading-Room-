# Cara membuat AI trading kita belajar (1 Januari 2027)

Riset internet ditambah empat uji di data dan AI kita sendiri. Ini bahan belajar sistem demo, bukan saran investasi.

## Kesimpulan

1. Colab bisa dipakai lagi, tapi **bukan untuk melatih AI menebak BUY/SELL emas M5**. Yang kurang bukan tenaga komputer, melainkan pola di datanya.
2. AI kita bisa membaca angka, tapi **tidak bisa menyambung langkah menjadi keputusan**. Ini yang masuk akal dilatih, karena jawabannya bisa diperiksa program.
3. Arah pasar lebih cocok dipelajari program angka biasa, di timeframe besar dan banyak pasar. **Sudah diuji di 42 pasar HFM: tidak ada yang lulus** (lihat Tahap 3).

## Uji di data dan AI kita

### A. Apakah arah emas bisa dipelajari?
Data 2020 sampai Mei 2026, dilatih dari masa lalu lalu diuji di 2022 sampai 2026. Angka = hasil rata-rata per trade dalam ATR, kurung = rentang 95%.

| Timeframe | Biaya | Mesin belajar A, bersih | Mesin belajar B, bersih | Selalu BUY, bersih |
|---|---|---|---|---|
| M5 (2 jam) | 0,177 | -0,138 [-0,208, -0,064] | -0,065 [-0,132, +0,006] | -0,069 [-0,138, +0,003] |
| M15 (4 jam) | 0,093 | -0,043 [-0,117, +0,029] | -0,013 [-0,099, +0,067] | +0,018 [-0,065, +0,101] |
| H1 (12 jam) | 0,043 | +0,037 [-0,086, +0,161] | +0,087 [-0,025, +0,200] | +0,108 [-0,011, +0,222] |
| H4 (2 hari) | 0,022 | -0,007 [-0,242, +0,213] | +0,228 [+0,010, +0,451] | +0,228 [+0,030, +0,423] |
| D1 (1 minggu) | 0,008 | +0,015 [-0,207, +0,236] | -0,087 [-0,312, +0,145] | +0,238 [+0,017, +0,464] |

A = pohon keputusan bertingkat, B = regresi linear. Dibaca begini:
- Di M5, mesin belajar dari 60 sampai 120 ribu contoh per putaran (diambil dari 444 ribu candle), dan semuanya selesai dalam 8 detik di laptop. Hasilnya tetap rugi setelah biaya. GPU lebih besar tidak menambah pola yang tidak ada.
- Tidak ada mesin yang mengalahkan "selalu BUY" di timeframe mana pun. Hasil positif di H4 dan D1 berasal dari emas yang naik selama periode itu, bukan dari kepintaran.
- Biaya M5 sekitar 22 kali biaya D1 kalau dihitung terhadap gerak harga. Itu alasan terkuat untuk pindah ke timeframe besar.

### B. Apakah AI kita bisa berpikir?
36 soal dengan aturan jelas (harga lawan SMA20 lawan SMA50), jawaban benar dihitung program. Menebak acak = 12.

| Cara bertanya | Benar |
|---|---|
| Jawab dulu, alasan belakangan (cara bot sekarang) | 27 dari 36 |
| Berpikir dulu, baru menjawab | 14 dari 36 |
| Isi dua langkah, baru menjawab | 12 dari 36 (selalu HOLD) |
| Dua langkah tadi, tapi program yang menyimpulkan | 29 dari 36 |

Langkah bacanya sendiri benar 35 dan 30 dari 36. **Koreksi dari uji D:** di ujian yang lebih luas (72 soal, tiga jenis aturan), jawab dulu dan alasan dulu hampir sama untuk AI sekarang (39 dan 36 benar). Jadi membalik urutan di bot sekarang tidak menolong, tapi belum terbukti selalu merusak.

### C. Kenapa latihan Colab kemarin tidak membuatnya pintar
Dari isi notebook `colab_rl_grpo_qwen25_3b.ipynb`:
- AI diajari menulis BUY/SELL dulu, lalu alasan dari kalimat jadi. Ia belajar membenarkan jawaban, bukan berpikir.
- Contoh latihan dipilih dari situasi yang sudah ketahuan menang besar, dan HOLD dihukum. Ia tidak belajar kapan harus diam.
- "Berita" di latihannya buatan rumus dari dolar dan obligasi, bukan berita asli.
- Latihan hadiahnya cuma 72 langkah, sekitar 576 jawaban. Pembanding: riset peramalan memakai 10.000 soal [6].
- Ujian akhirnya cuma 60 situasi, terlalu sedikit untuk membedakan pintar dan beruntung.

### D. Uji tanding AI sekarang lawan Qwen3.5 4B (tanpa latihan)
Syarat menang ditulis sebelum Qwen menjawab satu soal pun, dan **ketiganya** harus lolos. Ujian dan hasil mentahnya ada di folder `ujian`.

| Ujian | AI sekarang | Qwen3.5 4B | Lolos? |
|---|---|---|---|
| Soal aturan, 72 butir (acak = 24) | 39 | 45 jawab langsung, **64 alasan dulu** | Ya (p = 0,000005) |
| Grafik dibalik, 32 pasang | **27** | 20 jawab langsung, 21 alasan dulu | Tidak |
| Rapat penuh di candle lama, 2 rapat | 36 detik | 119 dan 125 detik, panggilan terlama 18 detik | Ya (batas 300 dan 90 detik) |

**Hasil: Qwen3.5 tidak menggantikan AI sekarang.** Catatan:
- Selisih di grafik dibalik (27 lawan 21) masih bisa kebetulan (p = 0,21). Yang pasti, Qwen tidak terbukti setara.
- Kalimat soal di rapat dulu disetel memakai AI sekarang, jadi ujian grafik dibalik agak menguntungkan AI sekarang.
- Qwen memilih HOLD di 38 dari 58 suara yang sah. Dari delapan alasan yang dibaca, ada yang salah membaca fakta, misalnya menyebut harga di bawah SMA50 padahal di atasnya.
- Mode berpikir panjang Qwen butuh 51 detik per soal (median dari 3). Terlalu lambat untuk 12 panggilan per rapat.
- Hanya 66% modelnya muat di kartu grafis 4 GB, sisanya jalan di prosesor.

## Jawaban tujuh pertanyaan

**1. Supaya AI trading bagus.** Belum ada bukti kuat bahwa AI bahasa punya keunggulan arah. Catatan enam bulan dari ribuan agen menyimpulkan tidak ada keunggulan arah; di satu kelompok 16,2% yang untung, di kelompok lain 15% akun aktif per minggu [1]. Di lomba uang asli, 4 dari 6 AI rugi, termasuk GPT-5 sekitar -63% [2]. Uji jangka panjang juga menemukan AI kalah dari beli dan simpan [3]. Jadi AI bahasa lebih pas untuk membaca berita dan memeriksa aturan, bukan peramal harga.

**2. Supaya reasoning bagus.** Model kecil umumnya jauh lebih tepat kalau berpikir dulu: Gemma 4B dari 27% ke 84% di soal hitungan [4]. Tapi modelnya harus memang dilatih begitu, dan AI kita tidak (uji B). Resepnya: soal dengan jawaban yang bisa diperiksa, hadiah untuk jawaban benar, dan biarkan program yang menghitung angka.

**3. Supaya mereka belajar.** Hadiah untung/rugi mentah terlalu acak, sehingga AI mencari jalan pintas. Di satu riset, latihan begitu menaikkan hasil di pasar tempat ia dilatih (32,6% ke 37,6%) tapi menurunkannya di pasar lain (16,9% ke 12,6%) [5]. Itu tanda menghafal, bukan paham. Yang terbukti lebih baik: AI memberi peluang dalam persen, lalu dinilai dari ketepatan peluangnya. Model 14B membaik dengan 10.000 soal dan 8 GPU H100 selama 3 hari [6].

**4. Cara trading yang cocok untuk mesin.** Aturan sederhana, transaksi jarang, banyak pasar, risiko tiap pasar disamakan. Bukti terpanjang adalah ikut tren 1, 3, dan 12 bulan di 67 pasar sejak 1880, diatur ulang sebulan sekali. Rata-rata Sharpe satu pasar hanya sekitar 0,4 sebelum biaya [7]. Artinya dengan satu pasar saja butuh kira-kira 24 tahun untuk membuktikan keunggulannya, jadi banyak pasar itu wajib.

**5. Cara orang kaya autotrade.** Mereka tidak menebak lebih jitu, tapi menang tipis berkali-kali dengan biaya sangat murah. Medallion kabarnya benar hanya 50,75% [8]. Virtu cuma rugi 1 dari 1.238 hari karena mengambil selisih harga beli dan jual, bukan menebak arah [9]. Jane Street meraup 39,6 miliar dolar pada 2025 dari usaha sejenis [10]. Akun ritel membayar selisih itu, bukan menerimanya. Dari 1.551 day trader gigih di Brasil, 47 yang untung [11].

**6. Latihan berat di Colab lagi?** Tidak untuk arah M5 (uji A). Ya untuk melatih reasoning:
- Colab gratis maksimal 12 jam per sesi, tanpa jaminan GPU, dan batasnya tidak diumumkan [12].
- Qwen3.5 4B bisa dilatih di Colab gratis (butuh sekitar 10 GB) [13].
- H100 terukur sekitar 18 unit per jam, kira-kira 1,8 dolar, dan menurut satu sumber hanya untuk Pro+ [14]. Angka ini dari pengguna, bukan dari Google.
- Skala Trading-R1 (8 H100 lalu 8 H200) tidak mungkin di Colab. Hasilnya pun perlu dicurigai: masa ujinya berada di dalam rentang data latihnya [15].

**7. Cara melatih mereka lagi.** Lihat rencana.

## Rencana

| Tahap | Isi | Lanjut kalau |
|---|---|---|
| 1. Ujian dulu | Adu AI sekarang dengan Qwen3.5 4B (2,74 GB, muat di 4 GB) tanpa latihan: soal aturan, tes grafik dibalik, tahu kapan HOLD, kecepatan di laptop | Model baru jelas lebih tepat dan satu rapat masih selesai dalam satu candle |
| 2. Latih reasoning di Colab gratis | Ribuan soal yang jawabannya dihitung program, setiap soal BUY punya kembaran SELL, HOLD tidak dihukum, format sama persis dengan bot | Benar di atas 95% pada soal baru, dan lolos tes grafik dibalik |
| 3. Cari pola arah, di laptop | Program angka biasa, H4 dan D1, puluhan pasar HFM, biaya inap dihitung | Mengalahkan "selalu BUY" dan ikut tren sederhana di masa yang belum dilihat |
| 4. Simpan berita mulai sekarang | Setiap berita dicatat dengan jam terbitnya. **Berjalan sejak 1 Januari 2027**, lihat Tahap 4 | Lolos ujian 1 Juli 2027 |

**Tahap 1 selesai (1 Januari 2027): Qwen3.5 belum menang, jadi tahap 2 masih perlu.** Qwen3.5 4B layak jadi bahan latihannya, karena tanpa dilatih pun sudah benar 89% di soal aturan. Yang harus dilatih: membaca angka dengan benar, dan berani BUY atau SELL secara seimbang saat buktinya jelas. Setelah dilatih, ujiannya harus sama persis dengan uji D.

## Tahap 2: notebook latihan
Ada di `latihan/latih_qwen35.ipynb`, dirakit dari kode prompt bot yang asli oleh `latihan/buat_notebook.py`. Kalau prompt bot berubah, rakit ulang.

- **Soal:** sekitar 11.500 contoh untuk belajar (rencana percobaan 1 adalah 23.000, tetapi dihentikan sesudah bagian pertama), lalu sampai 12 putaran belajar dari hadiah khusus soal yang masih salah. Semua jawaban dihitung program, grafiknya buatan, dan setiap grafik punya kembaran terbalik.
- **Cara menilai tiap legenda** (kapan BUY, SELL, HOLD) adalah aturan yang saya tulis supaya simetris. Aturan itu membuat AI konsisten, belum terbukti untung.
- **Tidak dilatih, hanya untuk ujian:** tiga jenis soal di uji D, dan tiga jenis aturan lain untuk mengukur paham atau hafal.
- **Syarat pakai:** tetap ketiga syarat di uji D, diuji ulang di laptop dengan Ollama.
- **Nilai awal di Colab (1 Januari 2027, sebelum dilatih):** aturan 67/72 dan grafik terbalik 19/32, dekat dengan hasil laptop (64 dan 21). Nilai di soal latihan baru 55,4%.
- **Tarif resmi Colab yang terlihat hari itu:** L4 2,73 unit per jam, A100 80 GB 13,1 unit per jam. A100 2,4 kali lebih cepat dari L4.
- **Galat yang ditemukan dan dibetulkan:** latihan sesudah ujian gagal karena Qwen3.5 menyimpan catatan posisi dari jawaban terakhir. Uji singkatnya sekarang meniru urutan itu.
- **Percobaan 1 dihentikan sesudah bagian 1 dari 5.** Nilai soal latihan naik dari 55,4% ke 92,3%, tetapi aturan yang sengaja tidak dilatih turun dari 87% ke 59%. Dari 46 soal aturan itu, 19 salah. Jawaban salahnya meniru pola kalimat kunci latihan dan melewatkan syarat yang ditanyakan. Jadi model menghafal pola, bukan membaca aturan.
- **Perbaikan percobaan 2:** contoh soal aturan memakai jawaban benar milik model asli, bukan kunci berpola pendek. Bagian contoh dikurangi dari 5 ke 3, dan latihan dimulai lagi dari model asli. Bobot percobaan 1 disimpan di Drive dengan nama awalan `percobaan1_`.
- **Syarat lanjut percobaan 2 (ditetapkan sebelum hasilnya ada):** sesudah bagian 1, nilai aturan yang tidak dilatih minimal 80%. Kalau di bawah itu, latihan dihentikan lagi.
- **Hasil percobaan 2, bagian contoh (1 Januari 2027):**

  | | Sebelum | Bagian 1 | Bagian 2 | Bagian 3 |
  |---|---|---|---|---|
  | Soal latihan | 55,4% | 96,2% | 98,8% | 98,8% |
  | Aturan yang tidak dilatih (46 soal) | 87% | 91% | 96% | 87% |

  Ujian tetap sesudah bagian 3: aturan 67/72 (sama dengan sebelum dilatih), grafik terbalik 31/32 (sebelumnya 19/32). Jadi ia membaca grafik jauh lebih seimbang dan tidak menghafal seperti percobaan 1, tetapi belum lebih pintar membaca aturan.
- **Hasil akhir percobaan 2 (1 Januari 2027, 19:58 WIB):** lima putaran belajar dari hadiah, putaran 5 dipotong batas waktu. Yang dipakai adalah putaran 3, karena putaran 4 hanya lebih baik 1 soal dari 482 dan syarat menggantinya lebih dari 0,2%.

  | Ujian di Colab | Sebelum | Sesudah contoh | Akhir |
  |---|---|---|---|
  | Soal aturan tetap | 67/72 | 67/72 | 71/72 |
  | Grafik dibalik, pasangan yang konsisten | 19/32 | 31/32 | 30/32 |
  | Di antaranya yang berani BUY atau SELL | 3 | 21 | 21 |
  | Jawaban HOLD | 44/64 | 20/64 | 19/64 |
  | Soal latihan baru | 55,4% | 98,8% | 99,1% |
  | Aturan yang tidak dilatih (46 soal) | 87% | 87% | 98% |
  | Klaim angka yang salah (482 jawaban) | 1 | 1 | 0 |

  Kenaikan soal aturan 67 ke 71 masih bisa kebetulan (paling kuat p = 0,125). Yang jelas berubah: konsistensi di grafik terbalik dan keberanian memilih arah. Ini mengukur cara berpikir, bukan keuntungan: grafik latihannya buatan dan aturan tiap legenda saya yang menulis.
- **Berkas:** `hfm-qwen35-4b-q4_k_m.gguf` di Drive `hfm_latihan`, 2.815.892.032 byte, SHA-256 `cc87599eaa8e45e7c92d62236cb41fb0cfa741b9c86f460330447cec2e464ba0`. Diunduh 1 Januari 2027 sesudah disetujui, sidik jarinya cocok, terpasang di Ollama sebagai `qwen35-latih:4b`.
- **Ujian di laptop (1 Januari 2027, 20:32-20:55 WIB), syarat yang sama dengan uji D:**

  | Ujian | AI sekarang | Qwen belum dilatih | Qwen terlatih | Lolos? |
  |---|---|---|---|---|
  | Soal aturan, 72 butir | 39 | 64 | **68** | Ya (30 lawan 1 soal, p < 0,000001) |
  | Grafik dibalik, 64 pasang yang sama | 59 | tidak diuji di 64 pasang | **62** | Ya, minimal setara (p = 0,375) |
  | Di antaranya yang berani BUY atau SELL | 52 | - | 44 | bukan syarat |
  | Rapat penuh, 4 rapat | 36 detik (2 rapat) | 119 dan 125 detik (2 rapat) | 55-70 detik, panggilan terlama 19 detik | Ya (batas 300 dan 90 detik) |

  **Ketiga syarat lolos, jadi model terlatih layak menggantikan AI sekarang.** Catatan:
  - Terhadap Qwen yang belum dilatih, kenaikan 64 ke 68 masih bisa kebetulan (p = 0,22).
  - Satu dari 72 jawaban terpotong karena batas 220 kata keluar di ujian. Batas di bot 2.048.
  - Tiga salah lainnya sama: seharusnya BUY di aturan RSI dan pita bawah, dijawab HOLD.
  - Uji D dulu memakai 32 pasang (27 lawan 21), jadi AI sekarang diuji ulang di 64 pasang. Berkas lamanya disimpan sebagai `hfm-trader_3b_none_cermin_32.json`.
  - Belum ada bukti ia menghasilkan untung. Ujian ini hanya mengukur kepatuhan pada aturan, keseimbangan, dan kecepatan.
- **Dipasang di bot (1 Januari 2027, disetujui):** setelan bot sekarang memakai `qwen35-latih:4b`, meminta alasan dulu baru jawaban, dan mematikan mode berpikir panjang. Semua 243 tes lulus. Satu rapat lengkap dengan candle MT5, berita, dan pelajaran asli selesai dalam 65 detik (12 panggilan, terlama 15 detik, prompt terpanjang 3.323 dari 4.096 token), tanpa jalur order. Bot belum dinyalakan, jadi belum ada hasil di pasar berjalan.
- **Cara kembali:** isi lagi `ollama_model` dengan `hfm-trader:3b` di setelan. Model lama masih terpasang dan tetap bisa menjawab urutan baru (ujian aturannya 36/72 dengan alasan dulu, 39/72 dengan jawaban dulu).
- **Jangan hapus `qwen35-uji:4b`:** ujian berita ke depan (Tahap 4 dan 5) sudah ditetapkan memakai model itu.

## Yang belum pasti
- Uji B memakai satu jenis soal dan 36 butir. Cukup untuk beda sebesar ini, tidak cukup untuk beda kecil.
- Uji A memakai satu set ciri harga. Data lain (berita, arus pesanan) bisa memberi hasil berbeda.
- Reasoning yang bagus tidak otomatis menghasilkan untung.

## Sumber
Dibaca isinya: 1, 4, 5, 6, 7, 12, 13, 15. Hanya dari ringkasan pencarian: 2, 3, 8, 9, 10, 11, 14.

1. [What LLM Trading Agents Actually Do in Production](https://arxiv.org/abs/2609.05663)
2. [Protos: lomba Alpha Arena](https://protos.com/llm-crypto-trading-contest-finds-llms-cant-trade-crypto), [GNcrypto](https://www.gncrypto.news/news/qwen-wins-alpha-arena-season-1-with-22-percent-returns/)
3. [FINSABER](https://arxiv.org/html/2505.07078v5), [StockBench](https://arxiv.org/html/2510.02209v2)
4. [Structure Tax, AACL 2026](https://aclanthology.org/2026.aacl-long.209/), Tabel 1
5. [Trade-R1](https://arxiv.org/abs/2601.03948), Tabel 1
6. [Outcome-based RL to Predict the Future](https://arxiv.org/html/2505.17989v4)
7. [A Century of Evidence on Trend-Following](https://fairmodel.econ.yale.edu/ec439/hurst.pdf). Angka 24 tahun = (1,96 / 0,4)^2, hitungan sendiri
8. [Institutional Investor tentang Medallion](https://www.institutionalinvestor.com/article/2bswymr8cih3jeaslxc00/portfolio/famed-medallion-fund-stretches-explanation-to-the-limit-professor-claims)
9. [Virtu, Fortune](https://fortune.com/2015/04/06/virtu-financial-ipo/), [kutipan dokumen IPO](https://nexusfi.com/showthread.php?p=400676)
10. [Jane Street 2025](https://finance.yahoo.com/markets/stocks/articles/jane-street-pays-9-38-162520429.html)
11. [Quantpedia: studi day trader Brasil](https://quantpedia.com/retail-day-trading-is-an-uphill-battle/)
12. [FAQ resmi Google Colab](https://research.google.com/colaboratory/faq.html)
13. [Unsloth: melatih Qwen3.5](https://unsloth.ai/docs/models/qwen3.5/fine-tune), [ukuran berkas 4B](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/tree/main)
14. [Ukuran unit H100](https://news.sulat.com/2026/11/22/google-ai-ultra-colab-credits/), [harga Colab](https://fastero.com/blog/google-colab-gpu)
15. [Trading-R1](https://arxiv.org/abs/2509.11420)

## Tahap 3: uji arah D1 dan H4 di 42 pasar (1 Januari 2027)

Aturan dan syarat lulusnya ditulis sebelum ada hasil, di `banyak_pasar/ATURAN.md`. Angka = hasil bersih per tahun kalau gejolak portofolio 10% setahun, kurung = rentang 98,75%. Masa uji 2015 sampai 2026.

| Cara | D1 bersih | H4 bersih | D1 tanpa biaya | H4 tanpa biaya | Lulus? |
|---|---|---|---|---|---|
| Selalu BUY (pembanding) | +2,1% [-5,5, +9,9] | +2,8% [-4,8, +10,0] | +9,0% [+1,2, +16,7] | +10,0% [+2,4, +17,2] | bukan calon |
| Ikut tren | -5,5% [-11,2, +0,3] | -10,1% [-17,1, -2,6] | +1,3% [-4,5, +7,2] | +3,6% [-3,4, +11,1] | Tidak |
| Mesin belajar | -6,2% [-13,4, +1,1] | -23,0% [-31,8, -16,0] | +2,3% [-4,9, +9,6] | +3,0% [-5,2, +9,8] | Tidak |

- **Keempat calon gagal di semua syarat.** Ikut tren dan mesin belajar rugi di dua paruh masa uji dan kalah dari "selalu BUY".
- **Bukan cuma karena biaya.** Tanpa biaya pun, rentang ikut tren dan mesin belajar masih mencakup nol.
- **Biaya inap HFM berat.** Selalu BUY kehilangan 6,4 dari 8,9 persen per tahun karena inap. Emas BUY kena 6,8% harga per tahun, indeks Amerika 8,1%.
- **Kripto tampak bagus, tapi belum bukti.** Ikut tren di Bitcoin dan Ethereum +10,5% (D1) dan +13,0% (H4). Ini hanya 2 pasar, dilihat sesudah hasil dipecah ke 7 kelompok, sebagian besar dari 2015-2020, dan tidak terbukti lebih baik dari selalu BUY (selisih +1,8% [-8,5, +12,3]).
- **Saldo 15 juta terlalu kecil untuk banyak pasar.** Lot terkecil bergerak paling banyak 0,5% saldo per hari di 18 dari 42 pasar saja. Emas 0,01 lot biasa bergerak sekitar 7% saldo per hari, jadi tidak cocok ditahan berhari-hari.

Batas uji ini: riwayat HFM untuk selain mata uang baru mulai sekitar 2017, jadi keunggulan kecil memang sulit dibuktikan atau dibantah. Biaya inap hari ini dipakai untuk seluruh masa. Hanya dua cara yang diuji; ini tidak membuktikan bahwa tidak ada cara lain.

Ulangi dengan: `ambil.py`, lalu `uji.py cek`, `uji.py D1`, `uji.py H4`, dan `tambahan.py D1`.

## Tahap 4: catatan berita dan ujian AI pembaca berita

**Kenapa dicatat mulai sekarang.** Google hanya menyimpan tanggal untuk berita lama: di 4 pencarian mundur, 265 dari 265 berita jamnya dibulatkan. Arsip GDELT menolak permintaan kami. Jadi jam yang tidak dicatat hari ini hilang. Uji mundur dengan data per hari tetap dicoba di beberapa pasar, lihat Tahap 5.

**Apa yang dicatat.** Tiap jam: 14 pencarian Google News (emas, Fed, inflasi, dolar dan obligasi, perang, minyak, saham, bitcoin, ECB dan BOJ, dan sejak 14.30 WIB juga EURUSD, GBPUSD, USDJPY, perak, tembaga), siaran pers Fed, dan kalender ekonomi beserta perkiraannya. Setiap baris punya jam terbit dan jam pertama kami lihat, dan tidak pernah ditimpa. Perintahnya `python -m desk.runner news-log`.

**Yang sudah diketahui.** Rilis terjadwal (NFP, CPI, FOMC) diserap harga dalam 1-2 menit (fase 4), jadi bukan itu yang diuji. Untuk minyak, satu makalah [1] mendapat daya pembeda 0,57 menjadi 0,65 dari berita per minggu, tetapi tanpa biaya trading dan tanpa membahas kebocoran ingatan AI. Makalah lain [2] melaporkan hasil sangat tinggi, tetapi angka totalnya tidak cocok dengan angka tahunannya, jadi tidak dipakai sebagai bukti.

**Aturan ujian, ditetapkan 1 Januari 2027 sebelum datanya ada:**
- Pasar: emas. Keputusan tiap 4 jam pada jam tetap, harga dinilai 4 jam sesudahnya, spread dihitung.
- AI hanya membaca berita yang jam pertama terlihatnya sebelum keputusan. Bobot AI harus lebih tua dari beritanya.
- 1 April 2027: hanya periksa kelengkapan data dan kelancaran, tidak mengubah aturan.
- 1 Juli 2027: satu kali putusan, sekitar 750 keputusan. Cukup untuk melihat tebakan yang benar sekitar 55%; keunggulan yang lebih kecil tidak akan terlihat.
- Lolos kalau untung sesudah biaya dengan batas bawah rentang 95% di atas nol, dan mengalahkan "selalu BUY" serta "ikut arah 24 jam terakhir".

[1] [Beyond Polarity, minyak WTI](https://arxiv.org/html/2603.11408v2). [2] [Interpretable Machine Learning for Macro Alpha](https://arxiv.org/html/2505.16136v1).

## Tahap 5: uji mundur AI membaca berita harian (1 Januari 2027)
Aturannya ditulis sebelum hasil ada, di `baca_berita/ATURAN.md`. Qwen3.5 4B yang belum dilatih membaca paling banyak 12 judul berita kemarin, lalu menilai arah 24 jam berikutnya. Masa Maret-Desember 2026, sesudah modelnya rilis. 857 keputusan di emas, minyak, S&P 500, dan Bitcoin. EURUSD dan USDJPY tidak ikut karena Google menolak pengambilan beritanya.

Hasil per keputusan, dalam gejolak harian, dengan rentang 95%:

| Cara | Rata-rata | Rentang |
|---|---|---|
| AI, sesudah biaya | +0,047 | -0,006 sampai +0,105 |
| AI, tanpa biaya | +0,060 | +0,007 sampai +0,118 |
| Selalu BUY, sesudah biaya | -0,070 | -0,160 sampai +0,016 |
| Ikut 24 jam terakhir, sesudah biaya | -0,028 | -0,088 sampai +0,035 |

**Putusan menurut aturan: belum terbukti**, karena batas bawahnya masih di bawah nol. Ini tetap hasil terbaik dari semua yang sudah diuji: 54,0% dari 409 tebakan berarah benar. AI-nya juga memang membaca berita: nilainya berhubungan +0,28 dengan pergerakan di hari beritanya.

**Kenapa belum boleh dipercaya** (pemeriksaan sesudah putusan, `periksa.py`):
- **Ada kebocoran.** Judul "Brent crude oil price on Dec 24, 2026 at 5:00 PM EST" diberi tanggal 23 Desember oleh Google. Dari 1.163 judul yang menyebut tanggal dekat, 18 menyebut tanggal sesudah labelnya; sebagian wajar karena membahas acara yang akan datang. Besar pengaruhnya ke hasil tidak bisa diukur dari data ini.
- **Hilang kalau masuk 24 jam lebih lambat:** -0,003. Jadi keunggulannya berumur pendek, atau berasal dari kebocoran tadi.
- **Bertumpu pada sedikit kejadian:** tanpa 3 minggu terbaik, hasil tanpa biaya turun dari 0,060 ke 0,023. Sebagian besar datang dari minyak (0,157), emas hanya 0,020.

**Ujian maju kedua, ditetapkan 1 Januari 2027 sebelum datanya ada:**
- Model dan kata perintah sama persis dengan uji ini. Keputusan sekali per hari kerja pada jam 12:00 server, hasil dinilai 24 jam sesudahnya, spread dan biaya inap dihitung.
- Sembilan pasar: emas, minyak, S&P 500, Bitcoin, EURUSD, GBPUSD, USDJPY, perak, tembaga.
- AI melihat 12 judul terbaru untuk pasar itu yang sudah kami lihat sebelum jam keputusan, jadi kebocoran tadi tidak mungkin terjadi.
- Satu kali putusan sesudah 2.400 keputusan, sekitar Januari 2028. Sebanyak itu yang dibutuhkan kalau keunggulannya memang sebesar uji ini. Lolos kalau batas bawah rentang 97,5% di atas nol (lebih ketat karena ada dua ujian) dan mengalahkan dua cara pembanding.
- Ujian emas 1 Juli 2027 di Tahap 4 tetap berlaku.
