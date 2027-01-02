# HFM Desk - Auto Trading Room (DEMO) STILL IN TRAINING

Ruangan trading AI otomatis multi-agen + visualisasi kantor 3D isometrik (halaman utama `/`) untuk akun **MetaTrader 5 DEMO**.

> **Disclaimer:** Proyek eksperimen dan riset trading, bukan nasihat finansial. Akun REAL ditolak otomatis oleh sistem. Selalu uji di akun DEMO terlebih dahulu.

---

## Setup Otomatis Pakai AI Agent (Paling Cepat)

Kalau kamu membuka repo ini memakai **AI coding agent** (Antigravity, Claude Code, Cursor, Gemini CLI, Codex, dll.), cukup kirim prompt ini ke AI agent kamu:

> `Baca AI_AGENT_SETUP.md dan bantu setup repo ini di Windows saya untuk akun MT5 DEMO. Jangan aktifkan akun REAL atau AUTO_DEMO otomatis sebelum saya konfirmasi.`

Panduan lengkap khusus AI agent ada di [`AI_AGENT_SETUP.md`](AI_AGENT_SETUP.md) (mencakup cek lingkungan, instalasi 2 venv Python, konfigurasi aman `.env`/`config.json`/`symbol_map.json`, gate verifikasi `pytest`, sampai troubleshooting).

Repo ini juga menyertakan **14 definisi sub-agent trading** di `.agents/agents/` (`bos-trading`, `forex-trading-planner`, `pencari-berita`, `analisis-gerakan`, `karyawan-trading`, `pelajar-rl`, dan 8 tokoh legenda Forex) serta **MCP stdio server baca-saja** (`hfm_trading_bot/agent_desk/desk/mcp_server.py`).

---

## Fitur Utama

- **Workflow Kantor Otomatis (`hfm_trading_bot/agent_desk/desk/office_workflow.py`):** memantau candle M5 tertutup, memeriksa spread/berita ±30 menit/jeda/HALT, menjalankan debat multi-tokoh (8 Legenda Forex + Trader + Veto Risiko Paul Tudor Jones), lalu mengeksekusi order DEMO terjaga lewat `Executor` (market atau limit; order stop dan 2-arah sudah dihapus karena paling rugi di uji 17 bulan).
- **Ruangan AI 3D (`/`):** halaman utama, satu layar penuh. Ruang rapat setengah lingkaran dengan maket candle M15 asli, papan nama berisi suara tiap orang, dan layar keputusan. Tombol **HALT**, laci **Setelan** (mode, risiko, AI, akun demo; dipakai saat runner dinyalakan berikutnya), dan laci **Catatan** berisi grafik live M15, tombol kontrol runner (`Jalankan Runner` / `Hentikan Runner`) + log terminal, **Debat Tim Live** (buka posisi, tunggu plan pending, tutup posisi), **Arsip Hasil Rapat** yang bisa dibuka detailnya, catatan **Pelajar** (profit & rugi) + **Contextual Bandit RL** (`tactics_rl.py`), dan 15 karakter chibi di 6 ruangan (tanpa tombol order, saldo, atau kredensial; nomor akun demo hanya ada di laci Setelan). Pilih karakternya untuk melihat rapornya.
- **Rapor & Belajar (`hfm_trading_bot/agent_desk/desk/scorecard.py`):** setiap rapat, termasuk HOLD dan veto, dinilai dari harga sesudahnya. 8 legenda punya suara yang sama sampai 500 rapat dinilai (di bawah itu selisihnya masih kebetulan), lalu bobotnya mengikuti rapor. Hasil belajar hanya memilih taktik atau menahan entry, tidak pernah menaikkan lot atau melewati guard.
- **Meja Analisis & Kontrol (`/analisis`):** dashboard lengkap 5 tahap analisis, kalender histori trade, backtest lab, ledger eksekusi, pengaturan, dan tombol darurat **HALT** (`hfm_trading_bot/Dashboard.py`).

---

## Setup Manual (Windows + MT5 DEMO)

1. **Install dependensi Python:**
   ```powershell
   pip install -r hfm_trading_bot\requirements.txt
   cd hfm_trading_bot\agent_desk
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```

2. **Buat file konfigurasi lokal (otomatis diabaikan Git):**
   - Copy `hfm_trading_bot\agent_desk\.env.example` -> `hfm_trading_bot\agent_desk\.env` (isi `GEMINI_API_KEY` atau `NINEROUTER_API_KEY`, atau kosongkan jika memakai Ollama lokal).
   - Copy `hfm_trading_bot\agent_desk\config.example.json` -> `hfm_trading_bot\agent_desk\config.json` (atur `watchlist`, `llm.provider`, `broker` DEMO, dan parameter `risk`).
   - Copy `hfm_trading_bot\agent_desk\symbol_map.example.json` -> `hfm_trading_bot\agent_desk\symbol_map.json` (tandai `verified: true` dan `auto_eligible: true` hanya setelah verifikasi simbol di MT5 DEMO).
   - *(Opsional, hanya untuk bot lama `run_bot.py`)* Copy `hfm_trading_bot\config\.env.example` -> `hfm_trading_bot\.env`.

3. **Jalankan server & buka browser:**
   - Pastikan MetaTrader 5 sudah terbuka dan login ke akun **DEMO**.
   - Klik dua kali `start_hfm_desk.bat` (atau jalankan `python Dashboard.py` dari folder `hfm_trading_bot\`).
   - Buka `http://127.0.0.1:5000` (Ruangan AI 3D) atau `http://127.0.0.1:5000/analisis` (Meja Analisis).

---

## Verifikasi & Tes

```powershell
$env:PYTHONPATH = "$PWD\hfm_trading_bot\agent_desk"
.\hfm_trading_bot\agent_desk\.venv\Scripts\pytest.exe hfm_trading_bot\agent_desk\tests\test_desk.py -v
```

Detail teknis tambahan untuk `agent_desk` CLI & MCP tersedia di [`hfm_trading_bot/agent_desk/README.md`](hfm_trading_bot/agent_desk/README.md).
