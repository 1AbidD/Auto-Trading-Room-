# Aturan uji arah di banyak pasar (ditulis 1 Januari 2027, sebelum ada hasil)

**Pertanyaan:** adakah keunggulan arah di D1 atau H4 kalau dipakai di banyak pasar HFM sekaligus?

**Pasar (42, dipilih supaya beragam, bukan karena hasilnya):** 13 mata uang lawan dolar, 13 indeks, 7 komoditas, 2 minyak, emas, perak, 3 obligasi, 2 kripto. Pasangan silang tidak dipakai karena mengulang pasar yang sama. USDTRY tidak dipakai karena di HFM hanya boleh ditutup.

**Cara yang diadu**
1. `beli`: selalu BUY di semua pasar (pembanding).
2. `tren`: rata-rata arah 1, 3, dan 12 bulan terakhir. Angkanya dari riset lama, tidak disetel di data ini. Di H4: 5, 20, dan 60 hari.
3. `mesin`: dua mesin belajar (regresi linear dan pohon keputusan, dirata-rata), dilatih ulang tiap tahun hanya dari masa lalu, semua pasar digabung.

**Cara menghitung**
- Keputusan dari candle yang sudah tutup, masuk di harga buka candle berikutnya. Diatur ulang tiap 5 hari (D1) dan tiap hari (H4).
- Ukuran tiap pasar disamakan menurut gejolaknya. Gejolak portofolio dilaporkan pada 10% setahun.
- Biaya: 1,5 kali spread untuk bolak-balik, ditambah biaya inap HFM hari ini untuk sisi BUY atau SELL.
- Masa uji: 2015 sampai 2026. Pasar masuk begitu datanya cukup.

**Syarat lulus (semuanya)**
- Hasil bersih di atas nol, dengan rentang 98,75% seluruhnya di atas nol (ada empat calon, jadi rentangnya diperketat dari 95%).
- Untung di dua paruh masa uji (2015-2020 dan 2021-2026).
- `tren` harus mengalahkan `beli`. `mesin` harus mengalahkan `beli` dan `tren`. Selisihnya memakai rentang yang sama.

**Kalau ada yang lulus:** lanjut ke demo, belum ke uang asli. **Kalau tidak ada:** ditulis apa adanya, tanpa menyetel angka sampai lulus.

## Tambahan sesudah memeriksa mutu data, sebelum melihat hasil (1 Januari 2027)
- Riwayat HFM untuk indeks, komoditas, obligasi, emas, dan perak baru mulai sekitar 2017. Jadi tahun 2015 sampai 2017 hampir hanya mata uang.
- Data sebelum lubang yang lebih panjang dari 60 hari dibuang (AUS200, JPN225, SUI20, Copper, #ETHUSD).
- Komoditas dan obligasi loncat saat kontraknya berganti, misalnya Cotton -34% pada 23 Juni 2022. Loncatan di harga buka yang lebih dari 4 gejolak harian disambung. Pergantian yang lebih kecil tidak ketahuan, jadi hasil tanpa dua kelompok ini juga dilaporkan sebagai pembanding.
- Semua pasar memakai biaya hari ini untuk seluruh masa. Biaya inap di masa lalu bisa berbeda.
