# Uji mundur: AI membaca berita harian (aturan ditulis 1 Januari 2027, sebelum ada hasil)

Pertanyaan: kalau Qwen3.5 4B (belum dilatih, `qwen35-uji:4b`) hanya membaca judul berita kemarin, bisakah ia menebak arah harga 24 jam berikutnya?

- **Pasar:** emas, minyak, S&P 500, Bitcoin, EURUSD, USDJPY. Satu keputusan per pasar per hari kerja.
- **Masa:** 2 Maret 2026 sampai 30 Desember 2026. Modelnya rilis 27 Februari 2026, jadi ia tidak mungkin ingat kejadiannya.
- **Berita:** Google News, satu pencarian per pasar per minggu (paling banyak 100 judul), diambil 1 Januari 2027. Berita lama hanya punya tanggal (hari Pasifik), jadi berita tanggal D baru dipakai besoknya. AI melihat paling banyak 12 judul per keputusan, urutan Google.
- **Harga:** masuk di harga buka candle H4 jam 12:00 server hari T (09:00 atau 10:00 UTC), keluar di candle yang sama pada hari kerja berikutnya. Berita yang dipakai bertanggal dari hari kerja sebelumnya sampai T-1, jadi sudah terbit minimal 2 jam.
- **Jawaban AI:** alasan pendek dulu, lalu nilai -2 sampai 2. Nilai dibagi 2 menjadi besar posisi.
- **Ukuran utama:** rata-rata hasil bersih per keputusan, dalam satuan gejolak harian pasar itu, sesudah spread pulang pergi dan biaya inap. Rentang 95% dihitung dengan mengacak ulang per minggu, semua pasar sekaligus.
- **Lolos** kalau batas bawah rentang di atas nol DAN rata-ratanya di atas "selalu BUY" dan "ikut arah 24 jam terakhir". Selain itu: belum terbukti.
- **Pemeriksaan alat:** nilai AI harus berhubungan positif dengan pergerakan di hari beritanya sendiri. Kalau tidak, AI-nya tidak membaca berita dengan benar dan uji ini tidak berarti.
- **Waktu laptop:** berhenti paling lambat 14:50 WIB. Urutan soal diacak dulu, jadi kalau tidak selesai, yang terjawab tetap contoh acak.
- Tidak ada pengulangan dengan kata perintah, pasar, atau jarak waktu lain sesudah hasil terlihat.

**Tambahan jam 13:40 WIB, sebelum ada hasil yang dilihat:** Google menolak sesudah 70 permintaan. Pengambilan dilanjutkan dengan jeda 8 detik. Pasar yang beritanya tidak lengkap 44 minggu tidak diikutkan, apa pun hasilnya. Emas lengkap lebih dulu, jadi dijawab lebih dulu.

Uji ini tidak menggantikan ujian maju 1 Juli 2027 (emas, 4 jam, dengan jam terbit asli).
