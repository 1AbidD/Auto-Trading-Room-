Cara pakai nanti (di Windows)

Ini sengaja saya buat terpisah dari run_bot.py — training itu berat di CPU, tidak boleh mem-blok loop trading real-time. Jalankan sebagai proses terpisah, idealnya lewat Windows Task Scheduler (misal tiap hari jam 2 pagi):



python -m ml_pipeline.retrain_pipeline --check    # cek dulu, tidak eksekusi
python -m ml_pipeline.retrain_pipeline --auto      # cek + retrain otomatis kalau perlu
python -m ml_pipeline.retrain_pipeline --force     # paksa retrain sekarang