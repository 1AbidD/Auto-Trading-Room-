# HFM MT5 Algorithmic Trading Bot

Bot trading otomatis untuk **MetaTrader 5** dengan broker **HFM (HF Markets)**, trading **XAUUSD**, dijalankan lokal di laptop (Windows, Intel i7-12700H, RTX 3050 4GB VRAM). Kombinasi sinyal AI/ML lokal, manajemen risiko berlapis, dan dashboard monitoring web.

---

## Struktur Folder

```
hfm_trading_bot/
├── config/              # Konfigurasi (.env, kalender berita)
│   ├── config.py
│   ├── .env.example
│   └── news_calendar.json
├── core/                # Inti bot: koneksi, risk, eksekusi, orchestrasi
│   ├── account_manager.py
│   ├── mt5_connector.py
│   ├── feature_engine.py
│   ├── risk_manager.py
│   ├── execution_engine.py
│   ├── main_loop.py
│   ├── trade_tracker.py
│   └── news_calendar.py
├── ai_engine/           # Sinyal AI (ML tabular + LLM opsional)
│   ├── local_ai_engine.py
│   └── ollama_client.py
├── ml_pipeline/         # Training model & retraining otomatis
│   ├── data_acquisition.py
│   ├── feature_engineering.py
│   ├── labeling.py
│   ├── validation.py
│   ├── train_export_onnx.py
│   └── retrain_pipeline.py
├── strategies/          # Multi-strategi eksperimental (observe-only)
│   ├── base.py
│   ├── snr.py
│   ├── fvg.py
│   └── observer.py
├── scripts/             # Utility
│   └── sync_news_calendar.py
├── templates/
│   └── dashboard.html
├── tests/               # 72 automated test (pytest)
├── run_bot.py           # Entry point: jalankan bot
├── dashboard.py         # Entry point: jalankan dashboard web
├── requirements.txt
└── .gitignore
```

---

## Fitur

### 1. Koneksi & Safety Akun
- Auto-connect ke MT5, auto-detect symbol suffix broker (`.m`, `.b`, dll) dan filling mode (IOC/FOK/RETURN).
- Switch DEMO/REAL dengan validasi ketat — `trade_mode` dicek setelah connect, auto-abort kalau tidak sesuai yang diminta.
- Konfirmasi manual wajib (ketik `"SAYA YAKIN LIVE"`) sebelum bot boleh live trading di akun REAL.
- Lock file (`run_bot.lock`) mencegah 2 instance bot jalan bersamaan ke akun yang sama — akar masalah bug "double order".

### 2. Sinyal Trading
- **Fallback heuristik**: EMA crossover (fast/slow) + filter RSI + konfirmasi trend EMA — aktif secara default kalau belum ada model AI.
- **Model AI**: XGBoost yang di-training dari data historis, di-export ke ONNX, inference cepat di CPU.
- **LLM konfirmasi (opsional)**: Ollama lokal (rekomendasi: Qwen2.5 1.5B-Instruct) sebagai lapisan konfirmasi tambahan sebelum sinyal ML dieksekusi — bukan sumber sinyal utama, fail-open kalau server LLM down.

### 3. Risk Management
- Position sizing otomatis dari % risk per equity, tick value, dan contract size broker.
- SL/TP dua mode: **ATR-based** (dinamis mengikuti volatilitas) atau **FIXED** (jarak tetap dalam points, bisa diatur di `.env`).
- Daily drawdown limit dan batas maksimum posisi terbuka bersamaan.
- **Compliance Guard** (mitigasi Clause 26 HFM — Prohibited Trading):
  - Opposite position guard (cegah buka posisi berlawanan di symbol sama)
  - Gap anomaly detection (skip eksekusi saat gap harga ekstrem)
  - News blackout guard (bisa dinonaktifkan via `.env`, tetap tampil informatif di dashboard)
- Rate limiter mencegah order flooding akibat bug/sinyal yang tidak stabil.

### 4. Eksekusi Order
- Retry otomatis untuk kondisi transient broker (requote, trade context busy).
- Fallback filling mode otomatis kalau ditolak (IOC → FOK → RETURN).
- Trailing stop otomatis: geser SL ke breakeven saat profit capai 1R, lalu trailing bertahap.

### 5. Trade Tracking & Retraining
- `trade_outcomes.csv`: catat entry, exit, profit/loss, dan outcome (WIN/LOSS/BREAKEVEN) tiap trade secara otomatis.
- **Reconciliation**: posisi yang "kelewat" tercatat (mis. karena error transient) otomatis ke-tangkap di candle berikutnya — tidak ada trade yang hilang permanen.
- **Retraining pipeline**: cek otomatis kapan model perlu di-retrain (berdasarkan jadwal waktu, jumlah trade baru, atau penurunan win rate/drift) — dijalankan terpisah dari bot utama (bukan real-time, supaya tidak overfit ke noise jangka pendek).

### 6. ML Pipeline (Training)
| Modul | Fungsi |
|---|---|
| `data_acquisition.py` | Tarik data historis harga langsung dari broker (MT5) |
| `feature_engineering.py` | Fitur identik dengan yang dipakai live (mencegah train/serving skew) |
| `labeling.py` | Triple Barrier Method — label SELL/HOLD/BUY berbasis jarak ATR |
| `validation.py` | Purged Walk-Forward Split — cegah data leakage dari label yang mengintip masa depan |
| `train_export_onnx.py` | Training XGBoost + cross-validation, export ke model `.onnx` |

### 7. Multi-Strategy Live Engine (SNR, FVG, OB, Liquidity, Elliott Wave)
- Menjalankan multi-strategi secara **real-time live** langsung ke akun MT5 (DEMO / REAL) dengan eksekusi independen.
- **5 Strategi Utama**:
  - **SNR**: Support & Resistance bounce / rejection candle.
  - **FVG**: Fair Value Gap / Imbalance 3-candle price action fill.
  - **Order Block (OB)**: Institutional supply/demand zones & displacement retest.
  - **Liquidity**: Liquidity sweep / stop hunt pada EQH/EQL/Session High-Low.
  - **Elliott Wave (ELMethod)**: Struktur gelombang motif 1-5 dan korektif ABC dengan konfirmasi rasio Fibonacci.
- **Isolasi & Identifikasi**: Tiap strategi memiliki *Magic Number* unik (990101-990106) dan komentar tag (mis. `[SNR]`, `[OB]`, `[LIQ]`).
- **Pelacakan Performa**: Win rate, profit realized, dan jumlah trade dicatat terpisah per strategi di `trade_outcomes.csv`.
- **Kepatuhan HFM Clause 26**: Mencegah posisi berlawanan (hedging berisiko tinggi) antar-strategi pada symbol yang sama.

### 8. Dashboard Web (Monitoring & Full Control)
Dashboard lokal modern (`http://localhost:5000`), auto-refresh tiap 4 detik, berisi:
- **Info akun live**: balance, equity, floating P/L, mode DEMO/REAL.
- **Matriks Performa Strategi**: Kartu ringkasan win rate %, profit, total trade, dan switch toggle ON/OFF untuk masing-masing strategi.
- **Posisi Terbuka Real-Time**: Tampilan label strategi per posisi, tombol manual **Close** per order, dan tombol **Close All Positions** (Emergency).
- **Kontrol Bot Lengkap**: Start (DEMO / REAL dengan konfirmasi pengaman), Stop, dan live terminal log.
- **Kalender Berita & Auto-Sync**: Jadwal high-impact news, status blackout, dan tombol **Sync News** langsung dari UI.

### 9. Kalender Berita
- Auto-sync dari feed ForexFactory via `scripts/sync_news_calendar.py` atau tombol di dashboard.
- Fail-safe: kalau fetch gagal, kalender lama tetap dipakai (tidak terhapus).

### 10. Testing
- 81 automated test (pytest) mencakup seluruh strategi, multi-strategy engine, risk manager, compliance guard, trade tracker, dan connector MT5 mock.

---

## Status Saat Ini

| Bagian | Status |
|---|---|
| Trading engine (koneksi, risk, eksekusi) | ✅ Selesai, teruji |
| Fallback heuristik & Model AI (ONNX) | ✅ Selesai, teruji |
| Multi-Strategy Live Engine (SNR, FVG, OB, Liquidity, Elliott Wave) | ✅ Selesai, eksekusi real-time multi-order |
| Tracking Win Rate per Strategi | ✅ Selesai & terintegrasi |
| Dashboard Web Full Control | ✅ Selesai (Toggle strategi, close order, start/stop, sync news) |
| Kalender berita ForexFactory & Blackout Guard | ✅ Selesai |
| Kepatuhan Regulasi HFM Clause 26 | ✅ Selesai & ditegakkan oleh ComplianceGuard |

---

## Cara Pakai Singkat

```powershell
# Install dependency
pip install -r requirements.txt

# Siapkan .env
cp config/.env.example .env
# isi kredensial DEMO, path MT5, dll

# Jalankan bot
python run_bot.py --mode DEMO

# Jalankan dashboard (terminal terpisah)
python dashboard.py
# buka http://localhost:5000
```