# BRIEF RISET KUANTITATIF — HFM DESK XAUUSD M5

## PERAN
Kamu peneliti kuantitatif senior yang skeptis. Tugasmu mencari kebenaran, bukan membuat hasil terlihat bagus. **"Tidak ada keunggulan" adalah jawaban sah.**

## PROYEK
- Auto trader XAUUSD M5, akun DEMO HFM, MT5 (server UTC+2), Windows, RTX 3050 4 GB, model lokal Ollama `hfm-trader:3b`.
- Alur: sinyal quant -> rapat 8 legenda AI -> trader -> veto risk -> order demo.
- Kode: `hfm_trading_bot/agent_desk/desk/`
  - sinyal: `agents.run_desk_quant`
  - indikator: `market.snapshot`
  - taktik, SL, TP: `tactics_rl.build_tactical_plan`
  - penilaian rapat: `scorecard.py`
  - alur penuh: `office_workflow.py`
- Setelan live: 1 posisi, maks 5 entry/hari, lot maks 0.01, spread maks 80 point, risiko maks 1.5% per trade, batas rugi harian 3%.

## ATURAN KERAS
1. **Jangan ubah file yang sudah ada.** Semua hasil masuk ke folder baru `riset/`.
2. **Jangan jalankan runner, dashboard, atau `run_bot`. Jangan panggil `order_send`.** Dari MT5 hanya boleh membaca harga, tick, dan info simbol.
3. **Jangan baca `.env`, `config.json`, atau `state.db`.** Jangan unggah data proyek.
4. **Jangan mengarang.** Sumber yang tidak bisa dibuka tidak boleh dikutip. Setiap angka harus bisa diulang dari script di `riset/`.
5. **Install paket hanya di virtual environment baru di dalam `riset/`** (`riset/.venv/`).

## CARA KERJA
- Baca ulang `riset/BRIEF.md` ini di awal tiap fase.
- Catat kemajuan di `riset/PROGRESS.md` supaya bisa dilanjutkan kalau terputus.
- Catat SEMUA percobaan di `riset/percobaan.csv` (hipotesis, parameter, periode, hasil), termasuk yang gagal.
- Pembagian agen: `data`, `eksekusi`, `literatur`, `kuant`, `ai`, dan `penyanggah` (bertugas mematahkan temuan agen lain).

## FASE 1: DATA
- Audit `hfm_trading_bot/ml_pipeline/data`: rentang tiap timeframe, zona waktu, DST, candle hilang, duplikat, harga aneh. `XAUUSD_10Y_RL.csv.gz` berisi campuran timeframe.
- M5 lokal cuma sekitar 17 bulan. Cari data M5/M1/tick minimal 5 tahun dari sumber yang izin pakainya jelas, lalu cocokkan dengan harga HFM di periode yang sama.
- Kolom `dxy`, `us10y`, `vix` di M5 berubah harian. Buktikan kapan nilainya sebenarnya diketahui. Kalau bocor dari masa depan, jangan dipakai.
- **KUNCI 6 bulan terakhir sebagai ujian akhir. Jangan dilihat sampai Fase 7.**

## FASE 2: BIAYA DAN EKSEKUSI
- Ukur spread per jam, per hari, saat rollover, dan sekitar NFP, CPI, FOMC.
- Cari swap, komisi, jarak stop minimum, dan aturan eksekusi resmi HFM.
- Buat 3 skenario biaya: normal, buruk, sangat buruk.
- Bandingkan market, limit, dan stop order, termasuk limit yang tidak terisi.
- Hitung berapa R minimum per trade supaya biaya tertutup.

## FASE 3: BONGKAR SINYAL SEKARANG
- Pakai fungsi aslinya, jangan ditulis ulang. Hanya candle yang sudah tutup; entry di open berikutnya; SL dianggap kena duluan kalau SL dan TP tersentuh di candle yang sama.
- Ukur tiap komponen (`SMA20/50/200`, `MACD`, `RSI`) sendiri dan gabungan.
- Ukur arah harga setelah 1, 3, 6, 12, 24, dan 48 candle, terpisah dari SL/TP.
- Pecah per sesi, tahun, tren/ranging, volatilitas, BUY/SELL, dan taktik.
- Pembanding: entry acak dengan jumlah, jam, dan SL/TP sama (min 1.000 kali), selalu BUY, dan sinyal dibalik.
- Bandingkan dengan trade nyata di `trade_outcomes.csv` dan jelaskan bedanya.

## FASE 4: LITERATUR
- Baca minimal 40 sumber, 15 di antaranya paper. Utamakan penelitian asli.
- Topik: momentum dan reversal intraday emas, efek sesi dan London fix, breakout, volatilitas, reaksi berita, hubungan DXY dan real yield, biaya transaksi, overfitting backtest, serta agen LLM untuk trading.
- Untuk tiap sumber: klaim, data, periode, biaya dihitung atau tidak, kelemahan, dan apakah sudah diuji ulang pihak lain.
- Cari juga bukti yang MEMBANTAH tiap strategi.

## FASE 5: UJI STRATEGI
- Kumpulkan 30 ide, saring jadi maksimal 12. Tulis alasan ekonominya, aturan, dan syarat gagalnya SEBELUM diuji. Maksimal 3 parameter per strategi.
- Walk-forward dengan jeda antara data latih dan data uji.
- Koreksi untuk banyaknya percobaan: Deflated Sharpe Ratio (DSR) dan Probability of Backtest Overfitting (PBO). Block bootstrap untuk rentang kepercayaan 95%.
- Uji ketahanan: parameter digeser 20%, biaya 2x, entry telat 1 candle, 5 trade terbaik dibuang.
- Uji cara keluar secara terpisah: SL/TP tetap, trailing, batas waktu.
- Pilih maksimal 3 kandidat.

## FASE 6: APAKAH AI-NYA BERGUNA?
- `hfm-trader:3b` dilatih dari `XAUUSD_10Y_RL.csv.gz`. Periksa notebook di `ml_pipeline` untuk memastikan rentang latihnya. Hasil di periode itu tercemar; tandai jelas dan utamakan data sesudahnya.
- Bandingkan pada momen yang sama: (a) sinyal saja, (b) penyaring acak dengan jumlah lolos sama, (c) satu AI, (d) 8 legenda suara setara, (e) 8 legenda berbobot rapor.
- Ukur apakah 8 legenda benar-benar beda pendapat atau cuma saling meniru, dan apakah jawabannya sama kalau pertanyaan diulang.
- Hitung jumlah rapat yang dibutuhkan untuk mendeteksi beda 0.1R dengan daya uji 80%, lalu nilai apakah batas 20 rapat di `scorecard.py` masuk akal.
- Satu rapat sekitar 60 detik, jadi 500 rapat sekitar 8 jam. Buat prosesnya bertahap dan bisa dilanjutkan.

## FASE 7: UJIAN AKHIR
- Bekukan aturan dan tulis syarat lulus dulu, baru buka data 6 bulan terkunci. Sekali saja, tanpa perbaikan sesudahnya.
- Syarat lulus minimum, setelah biaya skenario buruk: batas bawah rentang 95% rata-rata R di atas 0, mengalahkan entry acak, minimal 200 trade, dan tidak bergantung pada satu bulan. Kalau trade kurang dari 200, tulis **BELUM TERBUKTI**.
- Simulasikan 10.000 urutan trade: drawdown, rugi beruntun terpanjang, dan peluang kena batas rugi harian 3%.

## FASE 8: BANTAH SENDIRI
- Penyanggah mengulang hitungan utama dengan kode terpisah.
- Cari kebocoran masa depan, salah zona waktu, biaya terlewat, dan bias pemilihan. Temuan yang tidak bertahan harus diturunkan statusnya.

## HASIL AKHIR DI `riset/`
- `riset/LAPORAN.md`: kesimpulan 1 halaman, lalu detail per fase.
- `riset/sumber.md`, `riset/percobaan.csv`, semua script, dan cara mengulang dari nol.
- Label wajib tiap temuan: `TERBUKTI`, `LEMAH`, `KLAIM SAJA`, `TERBANTAH`, atau `BELUM DIKETAHUI`, lengkap dengan alasan dan jumlah sampelnya.
- Rekomendasi: pertahankan, ubah, atau buang, diurutkan dari dampak terbesar, dengan bukti dan risikonya. Jangan terapkan ke kode.
