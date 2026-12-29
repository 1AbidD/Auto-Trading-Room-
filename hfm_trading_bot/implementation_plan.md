# Implementation Plan — TradingAgents + Vibe-Trading untuk HFM DEMO Premium

Tanggal: 2026-11-03  
Status: **PLAN ONLY — belum ada wrapper, instalasi baru, smoke test, atau order dari pekerjaan integrasi ini.**  
Default produk: **SIGNAL / log-only**. Target lanjutan: **AUTO_DEMO**, tidak pernah REAL.

## 0. Kontrak pekerjaan dan keputusan pengguna

Pengguna mengonfirmasi akun **DEMO Premium**, belum mengetahui agreement HFM yang berlaku, dan ingin dua mode untuk eksperimen/belajar:

1. **SIGNAL:** sistem menganalisis sendiri sesuai jadwal/watchlist, menampilkan dan menyimpan BUY/HOLD/SELL beserta alasan, debat, dan risiko; tidak mengirim order. Pengguna boleh mengambil tindakan manual di luar aplikasi.
2. **AUTO_DEMO:** sistem memakai sinyal yang sama, lalu executor deterministik membuka/menutup posisi DEMO sesuai kebijakan yang telah disetujui; tidak memerlukan persetujuan per order setelah sesi auto diaktifkan, tetapi semua guard selalu berlaku.

Permintaan dua mode adalah persetujuan merencanakan kemampuan tersebut, **bukan izin mengirim order sekarang**. Implementasi dilakukan bertahap, lalu meminta persetujuan eksplisit sebelum order DEMO pertama. Tidak ada mode REAL, flag bypass REAL, atau fallback ke akun lain.

### Sumber wajib, tanpa penggabungan source

- TradingAgents: https://github.com/TauricResearch/TradingAgents — Apache-2.0.
- Vibe-Trading: https://github.com/HKUDS/Vibe-Trading — MIT.
- Clone TradingAgents sudah ditemukan: `D:\trading + github\tradingagents`. **Jangan clone ulang dan jangan mengubah source-nya.** Ada struktur nested yang harus diidentifikasi sebelum memilih package root.
- Vibe-Trading diinstal dari paket `vibe-trading-ai` pada venv sendiri; baca source paket terpasang. Clone hanya jika diperlukan untuk inspeksi, tanpa memodifikasi upstream.
- Seluruh wrapper/orchestration baru berada di subfolder terpisah `hfm_trading_bot/research_bridge/`; tidak mengimpor execution engine/dashboard lama.
- Kedua proyek benar-benar digunakan dalam acceptance test: bukan mengganti salah satunya dengan mock atau mengambil namanya saja.

### Backup dan lingkup perubahan saat menyusun rencana

- **Backup telah dibuat** dengan salinan rekursif sebelum file rencana ditulis: `D:\trading + github\hfm_trading_bot_backup`.
- Backup berisi keadaan proyek sebelum `implementation_plan.md` ini; tidak menimpa/menghapus source lama.
- Backup dapat memuat `.env`, data akun, dan log lama. Perlakukan sebagai data sensitif lokal; jangan unggah backup mentah ke GitHub/Google Drive atau membagikannya ke AI.
- Pada giliran perencanaan ini hanya `[NEW] implementation_plan.md` dan salinan backup yang dibuat. Tidak ada source produksi diedit/dieksekusi, dependency dipasang, atau akun broker dihubungi.
- Verifikasi hash/kelengkapan backup belum dijalankan; jadikan pemeriksaan pertama sebelum implementasi. Jangan menimpa snapshot ini ketika melanjutkan pekerjaan.

## 1. Konsep, prinsip, dan bukti awal

### 1.1 Mengapa tiga tanggung jawab dipisahkan

**LLM menghasilkan pendapat; backtest menguji aturan; executor menegakkan izin dan risiko.** Ketiganya bukan hal yang sama.

- TradingAgents memberikan opini per ticker/tanggal, bukan streaming entry cepat. BUY bukan instruksi `order_send` yang sudah lengkap.
- Vibe-Trading menyediakan data historis, strategi, simulasi, dan laporan. Data loader historis tidak menggantikan quote executable broker.
- Executor DEMO menerima intent terstruktur, memeriksa akun, quote, ukuran, SL/TP, batas rugi, dan duplikasi. LLM tidak boleh mengubah guard, akun, mode, atau mengirim Python/order mentah.

Gunakan proses terpisah, kontrak data kecil, SQLite standar untuk state durable bila diperlukan, dan MCP stdio untuk interoperabilitas. Ini menerapkan isolasi proses serta transaksi lokal seperti pola aplikasi CLI/SQLite yang matang, bukan membangun microservices, message broker, atau dashboard baru.

### 1.2 Register fakta versus belum terverifikasi

| Hal | Bukti saat ini | Batas kesimpulan / tindak lanjut |
|---|---|---|
| Akun pengguna | Pengguna menyatakan DEMO Premium | Wajib verifikasi `account_info().trade_mode`, identitas akun/server, dan account type sebelum order; label DEMO saja tidak cukup |
| HFM_LAWS | Audit fase sebelumnya membaca 12 PDF / 209 halaman; duplikat dua folder cocok SHA256 | Entitas akun dan agreement berlaku belum diketahui; bukan sertifikasi kepatuhan |
| TradingAgents Python | `tradingagents/pyproject.toml` menyebut `>=3.11` | Kompatibilitas seluruh dependency dan venv aktual belum diuji |
| TradingAgents API | README lokal memakai `TradingAgentsGraph(config=config).propagate(ticker, date)` | Signature, struktur decision/state, package root yang benar, dan versi terpasang harus dicek pada source aktual |
| Konfigurasi TradingAgents | `TradingAgents/default_config.py` memuat provider/model/backend URL, debate/risk/tool rounds, output/cache/memory paths | Struktur nested mengandung salinan package; jangan berasumsi file yang terbaca adalah import runtime |
| Dependency | Manifest lokal TradingAgents: `pandas>=3.0.6`; manifest Vibe-Trading remote: `pandas>=2,<3` | Benturan nyata pada manifest yang dibaca; jangan memasang keduanya dalam satu interpreter |
| Vibe-Trading Python/paket | `main/pyproject.toml`: Python `>=3.11`, versi `0.1.18`, CLI `vibe-trading`, MCP `vibe-trading-mcp` | Remote main bukan bukti isi wheel terpasang atau versi PyPI terbaru; pilih rilis stabil lalu pin dan catat hash |
| MT5 | README Vibe-Trading mendokumentasikan official `MetaTrader5` Windows-only dan profile demo/paper | Konektor dideskripsikan Exness-style; **HFM belum diverifikasi** |
| MCP Vibe-Trading | Source remote `agent/mcp_server.py` menyediakan `backtest(run_dir)` tanpa shell tools | Uji initialize/list/call pada versi terpasang; order broker bukan tool MCP pada source yang diperiksa |
| Opsi 2 | Inspeksi remote runner/base engine menunjukkan input melalui `SignalEngine.generate(data_map)` | CSV `date,ticker,action` tidak diterima langsung pada jalur yang diperiksa; adapter perlu uji sandbox dan alignment |
| Runtime lokal | Audit sebelumnya menemukan CPython 3.14.4 | Inventaris ulang interpreter/venv; jangan menganggap 3.14 cocok dengan wheel MT5 dan semua dependency |

Remote source dibaca pada 2026-11-03, belum dipin commit. Semua hasil remote harus diverifikasi ulang terhadap versi yang dipasang.

### 1.3 Temuan HFM yang mengikat desain

- Dokumen 3 §14.1 mengizinkan EA secara umum, dengan tanggung jawab fungsi pada pengguna dan kompatibilitas Market Execution.
- Dokumen 15/17 §26.1 melarang arbitrage, picking/sniping, certain EA, dan abusive opposite orders pada kondisi tertentu. Nama file/strategi bukan bukti kepatuhan.
- Tidak ditemukan batas numerik holding time/order rate untuk scalping pada paket lokal. **Jangan mengarang aturan broker.** Kita memilih frekuensi harian sebagai batas eksperimen sendiri, bukan klaim syarat HFM.
- Leverage/margin bergantung instrumen, equity, news, sesi, dan holiday. Jangan hardcode satu leverage/stop-out universal.
- Minimum 0,01 lot tidak universal: volume min/max/step dan contract/tick/stops/freeze harus dibaca dari simbol aktual.
- Dua Account Opening Agreement versi `2026/03` berbeda. Jam 24/7 umum versus crypto, liquidation trigger, serta cakupan saldo negatif belum selaras. Terms of Business utama tidak tersedia.
- **SIGNAL dan backtest publik tanpa broker boleh direncanakan/dikerjakan tanpa menyatakan patuh untuk eksekusi. AUTO_DEMO tetap gated:** identifikasi entitas/ketentuan yang berlaku, selesaikan konflik material untuk instrumen dan metode yang dipakai, lalu minta persetujuan pengguna. Jika belum jelas, sampaikan blocker; jangan melonggarkan guard karena demo.

### 1.4 Pelajaran dari proyek lama — jangan diulang

Audit statis dan agregasi sebelumnya menemukan:

| Masalah terbukti | Implikasi untuk implementasi baru |
|---|---|
| Historical backtest melewatkan bar pertama sesudah entry | Test kausalitas dengan fixture bar kecil dan expected fills eksplisit |
| TP-first / trailing dari ekstrem candle yang sama | Ungkap asumsi intrabar; jangan klaim OHLC mengetahui urutan tick |
| Historical/replay/Optuna berbeda aturan dan PnL units | Satu kontrak timing, posisi, biaya, dan currency; bedakan hasil proxy/HFM |
| Position sizing salah tick/point dan clamp minimum lot | Gunakan perhitungan broker/account currency; reject jika minimum lot melebihi budget |
| Trigger closed candle memakai snapshot forming | Hanya gunakan bar selesai, cutoff dan freshness eksplisit |
| Gagal membaca posisi dianggap kosong | Fail-closed, error bukan posisi nol |
| Daily loss baseline hanya memori | Persisten per akun/hari dengan latch; restart tidak reset |
| Retry order ambigu tanpa rekonsiliasi | Persist intent sebelum send; UNKNOWN tidak boleh resend otomatis |
| `PENDING,0` dihitung LOSS pada synergy | Status nonterminal tidak masuk WIN/LOSS; jangan impor state learning lama |
| Parser `bool("false")` menerima true | Validasi tipe ketat dan NaN/Infinity/boolean numerik |
| REAL/bypass tersedia, tidak ada global log-only gate | Executor baru DEMO-only, signal mode secara struktural tidak punya jalur write |
| Dashboard bind 0.0.0.0 tanpa auth, toggles tidak sinkron subprocess | Tidak memakai dashboard lama sebagai kontrol integrasi |

Ledger lama: 442 CLOSED, WR 54,30%, PF sekitar 0,542; unit currency tidak tersedia. Delapan baris MANUAL tidak cocok dengan audit, sehingga seluruh kerugian tidak boleh diatribusikan ke bot. Tidak ada satu penyebab kausal semua loss yang sudah terbukti. Tests lama belum dijalankan pada audit; cache bukan hasil test baru.

## 2. Red Team — risiko, batas keselamatan, dan non-goals

### 2.1 Failure vectors dan mitigasi wajib

| Risiko | Respons yang harus dapat diuji |
|---|---|
| Terminal berpindah ke REAL saat runner aktif | Verifikasi DEMO + expected login/server sebelum setiap broker read/write yang dipakai executor, reconnect, entry, close, dan perubahan SL/TP; mismatch HALT tanpa order; jangan auto-switch ke akun lain |
| Race akun berubah antara check/send | Dedicated terminal DEMO, satu owner proses/account lock, guard sedekat mungkin sebelum send, audit post-send; akui MT5 tidak menyediakan transaksi atomik check-account+send sehingga race eksternal tidak bisa dijamin hilang |
| Prompt injection dari berita atau tool output | Perlakukan teks sebagai data; LLM tidak dapat mengubah file izin, config safety, executable path, atau memberi perintah broker; executor menerima schema kecil saja |
| Output keputusan ambigu/rusak | Simpan raw output tersanitasi untuk diagnosis; `status=invalid`, `action=null`, `executable=false`, bukan default BUY atau menyamarkan error sebagai HOLD |
| Quote lama/data tidak lengkap | Reject, jangan memakai harga Yahoo/cache backtest sebagai fill broker |
| Order timeout/response hilang | Status UNKNOWN, rekonsiliasi posisi/order/deal pada akun terikat; HALT bila belum pasti, tidak resend buta |
| Dua runner/restart mengulang sinyal | Account-scoped OS lock + unique durable intent; restart reconcile sebelum konsumsi sinyal, tidak mengulang backlog |
| Partial fill / SL ditolak | Kelola hanya posisi teratribusi; latch HALT, rekonsiliasi, recovery policy eksplisit; jangan menambah exposure ketika proteksi tak dapat dipastikan |
| Biaya LLM melonjak meskipun tanpa trade | Budget run/call/token/time, debat kecil, cache, serial execution; retry bounded. Harga usage tidak diketahui dilabel unknown, bukan nol |
| Backtest cantik akibat pengetahuan masa lalu LLM | Warning permanen, provenance, chronological memory, forward demo observation; jangan meluluskan auto hanya karena Sharpe/WR tinggi |
| Sandbox/generated strategy menyentuh akun | Proses riset tidak menerima demo credentials; batasi env/path, shell off, audit source sandbox; jangan mengeksekusi generated code dalam proses executor |
| Backup/Drive membocorkan secrets | Ekspor manual sanitized source/reports saja, exclude .env, auth stores, account IDs, raw logs, venv, state credentials; jangan upload otomatis |

### 2.2 Batas scope

Termasuk: wrapper MCP TradingAgents, integrasi Vibe-Trading, signal runner minimal, executor DEMO minimal setelah gate, tests, config, README, laporan verifikasi.

Tidak termasuk: REAL, HFT/scalping cepat, arbitrage, grid/martingale, multi-broker auto, copy trading, retraining ML, memory self-modifying, optimasi semua strategi, UI/dashboard baru, Telegram/WhatsApp, cloud deployment, dan upload Google Drive otomatis. Tidak memperbaiki seluruh bug proyek lama dalam tugas integrasi.

### 2.3 Skills yang dipakai saat merencanakan

- `agency-master-plan-architect`: blueprint, risiko, validation dan rollback; tidak mengeksekusi source produksi.
- `agency-minimal-change-engineer`: satu dokumen sekarang, subfolder integrasi terisolasi nanti, tanpa refactor legacy.
- `agency-backend-architect`: batas proses, kontrak state, idempotensi dan recovery.
- `agency-mcp-builder`: schema tool, stdio, error semantics, capability test.
- `agency-application-security-engineer`: trust boundary, prompt injection, secret isolation dan fail-closed.
- `agency-ai-engineer`: validasi output/model, biaya, cache, bias dan evidence.
- Audit fase sebelumnya menggunakan `agency-codebase-onboarding-engineer` untuk pemetaan berbasis source.

Gunakan skill relevan menurut pekerjaan, bukan memuat seluruh katalog atau mengikuti template enterprise yang tidak dibutuhkan. Instruksi pengguna tentang `.env` lokal tetap berlaku; tidak menambah secrets-manager service untuk MVP ini.

## 3. Blueprint implementasi

### 3.1 Arsitektur dan alur dua mode

```mermaid
flowchart TD
    Operator[Operator lokal] --> Research[Client MCP riset]
    Research --> TA[Wrapper TradingAgents stdio]
    Research --> Vibe[Vibe-Trading MCP stdio]
    TA --> Opinion[Opini harian tervalidasi]
    Vibe --> Evidence[Backtest dan laporan bertanda provenance]
    Opinion --> Runner[Runner dan policy deterministik]
    Evidence --> Review[Review strategi offline]
    Review --> Approved[Policy yang disetujui operator]
    Approved --> Runner
    Runner --> Signal[Mode SIGNAL: laporan dan log saja]
    Runner --> Gate[Mode AUTO_DEMO: account dan risk gate]
    Gate --> Broker[MT5 HFM DEMO Premium]
    Halt[HALT persisten] --> Gate
```

- MCP research tidak mengekspos `place_order`, raw Python, penggantian akun, atau enable-auto tool.
- Dua server berada dalam **satu client MCP riset**. Pilih client yang benar-benar tersedia; schema Zed tidak diasumsikan sama dengan `mcpServers` Claude Desktop.
- Untuk otomatisasi harian tanpa chat terbuka, runner harus benar-benar menjadwalkan pipeline; sekadar mendaftarkan dua MCP server tidak menciptakan scheduler. Pilih satu supervisor sederhana, tanpa server loop rekursif Vibe→client→Vibe.
- Vibe digunakan saat riset/backtest dan validasi policy, bukan diminta backtest ulang mahal sebelum setiap entry. Approval mengikat artifact/hash strategi; perubahan mengharuskan review ulang.
- Runner tetap memakai wrapper TradingAgents yang sama; jika proses runner perlu MCP client SDK, pisahkan dari venv Vibe dan jangan impor paket kedua repo dalam satu proses.

### 3.2 Kontrak mode

| Perilaku | SIGNAL (default) | AUTO_DEMO (setelah gate) |
|---|---|---|
| Analisis watchlist terjadwal | Ya, satu daily decision per instrumen per analysis cutoff | Sama |
| Laporan BUY/HOLD/SELL, bull/bear, risiko | Ya | Ya, ditambah intent/hasil eksekusi |
| MT5 wajib | Tidak untuk riset publik; read-only DEMO hanya bila eksplisit diperlukan | Ya, dedicated terminal dan identity terverifikasi |
| Order broker | Tidak, termasuk close/trailing/cancel | Hanya melalui executor yang lolos gate |
| Persetujuan | Tidak untuk tiap sinyal; spending limit tetap berlaku | Opt-in lokal per sesi, policy/account terikat; tanpa konfirmasi per order |
| Sinyal historis/cache kedaluwarsa | Boleh dilihat dengan label | Tidak executable |
| Restart | Tetap default SIGNAL | Tidak auto-arm ulang; reconcile, lalu persetujuan sesi baru |

**Semantik posisi MVP:** long-only, tanpa hedge/reversal otomatis. BUY membuka jika flat dan guard lolos; jika sudah long tidak menambah posisi. HOLD mempertahankan posisi yang ada, bukan membuka baru. SELL menutup posisi long milik runner berdasarkan ticket; jika flat tidak melakukan apa pun. Tidak menjadikan SELL sebagai short. Strategi short hanya boleh menjadi pekerjaan lanjutan eksplisit.

SL/TP dan maksimum masa pegang berasal dari policy deterministik yang diuji, bukan angka bebas dari LLM. Evaluasi sinyal harian; pemeriksaan kill/risk dapat lebih sering tanpa memanggil LLM. Kondisi exit/time limit serta tindakan saat analisis baru gagal harus ditentukan sebelum AUTO_DEMO; tidak memakai default SL/TP asal-asalan.

### 3.3 Kontrak `analyze_ticker(ticker, date)`

Input: ticker allowlisted, tanggal ISO nyata, tidak masa depan, single ticker/single date untuk MCP MVP. Tidak menerima parameter lot/akun/perintah shell. Tentukan batas usia/lookback dari config.

Output terstruktur yang direncanakan:

- `schema_version`, `analysis_id`, `status`: ok / invalid / failed.
- `ticker`, `analysis_date`, `data_as_of`, `generated_at`, `valid_until`, seluruh timestamp bertimezone.
- `action`: BUY / HOLD / SELL / null bila invalid.
- `bull_summary`, `bear_summary`, `debate_summary`, `risk_notes`, evidence references.
- `provider`, `quick_model`, `deep_model`, `upstream_revision`, `config_hash`, `cached`, `warnings`.
- `executable`: default false dari research tool; eligibility AUTO ditentukan ulang executor, tidak dipercaya dari caller/LLM.

Baca tipe decision/state versi aktual terlebih dulu. Jika upstream memakai rating lima tingkat atau portfolio target, buat mapping eksplisit bertes; jangan regex kata BUY pertama dari paragraf. Tipe/field tak dikenal menghasilkan invalid dan tidak ada trade. Tidak membuat confidence probabilistik dari confidence verbal.

Cache minimal keyed ticker+date, ditambah fingerprint config/model/revision/data cutoff untuk menghindari hasil provider lain tertukar. Run yang identik bersamaan harus single-flight. Hasil selesai disimpan atomik; error tidak menjadi cache keputusan valid. Cache hit untuk tanggal lama bukan izin order hari ini.

MCP stdout hanya protokol; semua print/log upstream ditangkap atau diarahkan stderr. Error dilaporkan sesuai SDK `isError` tanpa secrets/stack trace ke client. Analisis panjang memerlukan timeout/progress yang disepakati; cancellation harus menghentikan worker/child process tree, bukan sekadar membiarkan thread LLM berjalan.

### 3.4 Isolasi environment dan data

- Inventaris venv TradingAgents yang sudah ada dan gunakan jika kompatibel. Jangan upgrade/memasang wrapper dependency ke venv existing secara diam-diam; cek rencana resolusi dan snapshot dependency dulu. Jika venv tidak ada/tidak memadai, dokumentasikan lalu buat environment TA-side terisolasi di luar source upstream.
- Vibe mempunyai venv terpisah. Pin paket rilis dan dependencies hasil resolver yang benar-benar diuji, bukan `latest`/range luas.
- Jika diperlukan, executor MT5 mendapat venv kecil sendiri tanpa Vibe/generated-code runtime; ini untuk isolasi broker, bukan mencampur dependency research.
- Pilih Python berdasarkan intersection wheel/OS aktual (3.11–3.13 kandidat, bukan keputusan runtime yang sudah diuji). Jangan mengubah Python global 3.14.
- Source TradingAgents tetap read-only; `__pycache__`, results, cache, checkpoint dan memory diarahkan ke runtime luar checkout. Smoke test tidak boleh menulis report/memory di source upstream.
- TradingAgents memiliki memory lintas-run yang menurut README dapat settle hasil/menulis refleksi. Pisahkan historical experiment dari forward demo; jangan memakai memory yang berisi hasil masa depan untuk analisis tanggal lama. Rekam seed/initial memory hash bila relevan.
- Set `VIBE_TRADING_HOME` ke runtime riset sendiri dan cwd bukan root bot lama, agar pencarian `.env` tidak mengambil kredensial legacy. Jangan memberikan direktori proyek/backup sebagai allowed roots umum.
- API keys di `.env` lokal terpisah sesuai pengguna; hanya key provider yang diperlukan diwariskan ke TA/Vibe. Demo credentials hanya executor dan tidak masuk prompt, report, MCP config plaintext, atau generated-code env. Tidak membuat field REAL baru.
- Shell tools Vibe tetap nonaktif: jangan set `VIBE_TRADING_ENABLE_SHELL_TOOLS=1`, jangan pass `--enable-shell-tools`; verifikasi surface tool aktual. Tidak memilih broker profile Vibe secara otomatis untuk riset.

### 3.5 Mapping simbol dan policy order

Mapping adalah tabel eksplisit: instrument identity/asset class, ticker TA, kode Vibe, exact symbol HFM, quote currency, basis harga, source dan status verifikasi. `GC=F` futures tidak otomatis sama dengan CFD spot `XAUUSD`; proxy boleh untuk riset bertanda jelas tetapi **tidak eligible AUTO** sampai perbedaan dan policy diputuskan.

Smoke test TA boleh memakai saham yang didukung, misalnya AAPL, tanpa mengklaim simbol tersebut tersedia di DEMO Premium. Order DEMO memakai satu instrumen yang benar-benar tersedia dan identitas datanya cocok. Bila TradingAgents tidak dapat menganalisis instrumen HFM secara layak, laporkan blocker; jangan diam-diam mengalihkan order ke instrumen lain.

Config yang direncanakan, semua tervalidasi ketat:

| Key konseptual | Nilai usulan / perilaku |
|---|---|
| `mode` | `SIGNAL` default; `AUTO_DEMO` opt-in; `REAL` invalid |
| `auto_enabled` | false; hanya operator lokal yang dapat arm |
| `allowed_account_type` | Premium DEMO; verifikasi metadata/konfirmasi broker, bukan nama server saja |
| `expected_account`, `expected_server`, `terminal_path` | Wajib diisi lokal untuk AUTO; tidak ditulis pada dokumen publik |
| `lot_cap` | Usulan cap 0,01 lot; hanya bila min/step/risk broker mengizinkan, selain itu reject |
| `max_positions_account`, `max_positions_per_symbol` | Usulan 1 / 1 termasuk posisi di luar runner dalam pemeriksaan exposure |
| `max_entries_per_day` | Usulan 1 untuk fase pertama |
| `max_risk_per_trade_pct` | Usulan 0,25%; parameter eksperimen, bukan aturan HFM |
| `max_daily_loss_pct` | Usulan 1%; equity akun termasuk floating, baseline/latch persisten |
| `max_spread`, `max_quote_age`, `max_signal_age`, `slippage_cap` | Wajib angka tervalidasi per simbol sebelum AUTO; tidak menebak nilai broker |
| `sl_policy`, `tp_policy`, `max_holding_sessions` | Wajib policy deterministik yang direview/dibacktest; belum ditetapkan |
| `margin_buffer`, `news_session_policy` | Wajib mempertimbangkan spesifikasi/ketentuan aktual, fail-closed bila data wajib tidak ada |
| `kill_switch_path` | File HALT lokal di runtime executor; error membaca flag/config = HALT |
| `max_analysis_runs_per_day`, `max_debate_rounds` | Usulan 1 run/instrumen/hari, debate=1 dan risk rounds=1 saat tes |
| `max_run_seconds`, `max_llm_calls`, `max_tokens`, `daily_cost_cap` | Budget sebelum real-call; accounting unknown harus dilaporkan. Jangan menjanjikan hard dollar cap tanpa instrumentation provider |

Semua angka usulan harus berada dalam config, ditinjau sebelum arm; tidak ada hardcode order lot/risk di source. Batas upstream per-response dapat overshoot; laporkan jika call-level interception tidak tersedia dan gunakan provider-side budget jika tersedia. Jangan memakai loop retry untuk menghabiskan budget.

Sizing memakai estimasi kerugian pada SL dalam **account currency**, idealnya `order_calc_profit`, dan margin `order_calc_margin` plus `order_check`. Floor ke volume step; bila min lot melampaui budget, skip, bukan naik paksa. `order_check` sukses bukan jaminan fill. SL/TP server-side wajib diterima, tick/freeze/stops/filling valid. Tidak mengirim entry tanpa proteksi yang dapat dibuktikan tersedia.

### 3.6 State, idempotensi dan HALT

State order: `CREATED → VALIDATED → SUBMITTING → CONFIRMED / REJECTED / UNKNOWN`. Persist intent sebelum send. Unique intent mengikat account fingerprint, instrument, daily decision, action dan policy revision; jangan memakai UUID baru untuk membolehkan pengiriman ulang intent sama. Broker MT5 tidak diasumsikan mempunyai exactly-once client ID; comment/magic hanya membantu atribusi, bukan jaminan dedup.

- Single account-wide writer dan reservation posisi/order-in-flight untuk mencegah race limits.
- Restart saat SUBMITTING/UNKNOWN: rekonsiliasi, tidak resend. Atribusi ambigu menghentikan AUTO dan meminta inspeksi.
- Daily baseline/key mengikuti timezone policy yang dipilih, menyimpan currency, equity, cashflows, dan latch. Deposit/withdrawal demo tidak boleh dibaca sebagai profit/rugi atau mereset batas. Tidak ada baseline reliable → AUTO blocked.
- Ledger menyimpan fills, partials, commission, swap, fee, status terminal/nonterminal, account/run/policy identity tersanitasi. PENDING/BREAKEVEN tidak dihitung LOSS otomatis.
- HALT menghentikan **order write berikutnya** dan scheduling entry; watcher tidak bergantung pada selesainya LLM. Target respons lokal ≤1 detik setelah flag teramati dengan interval pemeriksaan terukur; bukan janji menghentikan order yang sudah dikirim/broker sedang proses.
- Kill-switch default **tidak otomatis flatten/cancel** karena itu sendiri order. Broker SL/TP yang sudah diterima tetap aktif. Emergency close terpisah, eksplisit, DEMO-verified, hanya ticket milik runner, setelah entry latch aktif. Jangan close manual/bot lain atau membuka opposite hedge untuk menutup.
- Tidak ada auto-resume setelah kill, limit rugi, identitas berubah, atau unknown order. Mode kembali SIGNAL; restart bukan penghapus latch.
- Satu terminal DEMO khusus; jangan menjalankan bot/dashboard lama bersamaan di terminal/akun yang sama.

### 3.7 Opsi 2 — pipeline sinyal eksternal, hanya setelah Opsi 1 jalan

Temuan statis remote `main`:

- `agent/src/tools/backtest_tool.py::run_backtest(run_dir)` memerlukan `config.json` dan `code/signal_engine.py`.
- Config menggunakan `codes`, `start_date`, `end_date`, `interval`, `source`, serta parameter engine; cek schema versi terpasang.
- `SignalEngine()` tanpa argumen wajib, dengan `generate(data_map)`.
- Input `dict[symbol, DataFrame]`; output `dict[symbol, Series]` target exposure/bobot berindeks bar. **Bukan order BUY/SELL mentah.**
- `BaseEngine._align()` pada jalur daily yang diperiksa reindex ke kalender simbol, isi missing dengan nol, dan shift satu bar sebelum eksekusi berikutnya. Adapter tidak boleh double-shift.
- Tidak ditemukan parameter importer langsung CSV `date,ticker,action` pada jalur tersebut. Adapter strategi user perlu mengubah event menjadi target series, mempertahankan posisi pada hari tanpa event sesuai HOLD, dan memetakan SELL menjadi 0 pada long-only.
- CSV harus berada dalam sandbox/run root yang diizinkan. Runner CWD dapat berbeda dari `run_dir`; jangan mengandalkan relative path asal-asalan. Verifikasi cara referensi file yang diizinkan AST sandbox versi terpasang sebelum memilih implementasi.

Acceptance: fixture BUY hari T terisi paling awal open bar simbol berikutnya; HOLD tidak menghilangkan posisi; SELL keluar pada bar berikutnya; libur, duplikat, sinyal di tanggal tanpa bar, dan sinyal pada bar terakhir punya hasil eksplisit. Jangan otomatis menempel sinyal sesudah cutoff ke bar lama. Dukung hanya engine daily yang diverifikasi; opsi/options/perpetual di luar scope awal.

Batch awal usulan maksimal 5 tanggal analisis dan 1 ticker, cache dan spending cap. Perlu persetujuan budget sebelum memperbesar; tidak langsung backtest harian setahun. Jika sandbox tidak mengizinkan CSV, cari jalur user strategy/data yang didokumentasikan tanpa memodifikasi upstream; bila tidak ada, laporkan Opsi 2 blocked.

### 3.8 File mutation manifest

**Perubahan sekarang:**

- `[NEW] hfm_trading_bot/implementation_plan.md`: dokumen ini.
- `[NEW COPY] hfm_trading_bot_backup/`: snapshot utuh sebelum rencana ditulis, bukan source kerja baru.
- `[MODIFY] tidak ada source aplikasi`.
- `[DELETE] tidak ada`.

**Usulan file saat implementasi, belum dibuat dan boleh diperkecil setelah discovery:**

| Status / path relatif `hfm_trading_bot/` | Tanggung jawab |
|---|---|
| `[NEW] research_bridge/README.md` | Setup Windows, dua mode, client MCP, batas, recovery dan bukti run |
| `[NEW] research_bridge/.gitignore` | Secrets, venv, runtime state/cache/report privat, tanpa mengubah ignore legacy |
| `[NEW] research_bridge/.env.example` | Nama field/key dan dummy kosong; tidak ada REAL credentials |
| `[NEW] research_bridge/config.example.json` | Default SIGNAL, spending/risk limits, path lokal yang harus diisi |
| `[NEW] research_bridge/symbol_map.example.json` | Mapping eksplisit; kandidat belum verified tidak executable |
| `[NEW] research_bridge/requirements-ta.txt` | Versi wrapper/SDK TA-side yang diuji, referensi clone/revision tanpa merge kode |
| `[NEW] research_bridge/requirements-vibe.txt` | Pin Vibe rilis teruji dan lock resolved dependencies |
| `[NEW, bila executor diperlukan] research_bridge/requirements-demo.txt` | Minimal MT5 executor dependencies, exact versions |
| `[NEW] research_bridge/mcp_server.py` | Tool `analyze_ticker` saja, validation dan transport stdio |
| `[NEW] research_bridge/analysis.py` | Adapter TradingAgents, parsing, cache, fingerprint dan timeout |
| `[NEW] research_bridge/runner.py` | CLI SIGNAL/AUTO_DEMO dan jadwal harian bounded; tidak default-arm |
| `[NEW] research_bridge/demo_executor.py` | Satu boundary broker DEMO, risk/order/reconcile/kill gates |
| `[NEW] research_bridge/state.py` | SQLite/cache/ledger sesuai kebutuhan, bukan sistem event sourcing besar |
| `[NEW] research_bridge/mcp-client.example.json` | Contoh dua server tanpa secrets; schema final sesuai client nyata |
| `[NEW] research_bridge/tests/` | Focused schema/cache/timing/MCP/demo safety/recovery tests |
| `[NEW] research_bridge/verification.md` | Versi/path/source evidence, hasil test nyata, coverage dan blockers |
| `[NEW, fase opsional] research_bridge/export_signals.py` | Batch terbatas CSV analisis, bukan submit broker |
| `[NEW, fase opsional] research_bridge/examples/external_signal_backtest/` | Config/SignalEngine user artifact dan fixture sesuai sandbox teruji |

`runtime/` dibuat hanya saat implementasi/run, berada di root integrasi dan di-ignore. Tidak menambahkan per-file scaffold kosong sekadar memenuhi tabel. Bila file aktual berubah, update manifest sebelum menulis. Source kedua upstream, bot lama, dataset lama, dan dashboard lama tidak disentuh.

## 4. Tahapan, gate, dan protokol validasi

Prinsip status: **PASS** hanya setelah command/observasi nyata; **BLOCKED/NOT RUN** tidak boleh dicatat lulus. Mock tests membuktikan guard pada fixture, bukan keberhasilan broker/model nyata.

### P0 — Pulihkan konteks dan amankan scope

- [x] Audit awal aturan/proyek tersedia dalam percakapan, termasuk diagnosis dan ketidakpastian.
- [x] Pengguna menyebut DEMO Premium dan dua mode yang diinginkan.
- [x] Backup rekursif dibuat sebelum menulis rencana.
- [ ] Verifikasi backup inventory/hash tanpa mengungkap secrets; simpan hasil aman dalam verification report saat implementasi.
- [ ] Revalidasi file yang akan disentuh dan perubahan pengguna sejak audit. Tidak perlu audit ulang 209 halaman jika hash dokumen tidak berubah; jika berubah baca revisinya.
- [ ] Gate riset: lanjut discovery tanpa MT5/order. Gate eksekusi: entitas/agreement yang berlaku dan ketentuan material tetap unresolved.

### P1 — Discovery kedua upstream dan environment (read-only dulu)

- [ ] Identifikasi git/worktree/package root TradingAgents yang benar di struktur nested; cek remote/revision/status read-only dan jangan checkout/pull/reset.
- [ ] Cari venv yang ada, interpreter, distribusi terpasang dan `module.__file__` pada smoke terisolasi yang tidak membuat bytecode upstream. Laporkan shadowing/path mismatch; jangan rename source untuk memperbaiki.
- [ ] Baca graph, decision/state/parser, vendor config, memory side effects, dan entry point versi aktual.
- [ ] Pilih/pin rilis Vibe stabil, install di venv sendiri, catat Python/executable/package metadata/hash dan `pip check`.
- [ ] Baca backtest schema/SignalEngine/align, MCP registry, sandbox, dan MT5 connector **versi terpasang**, bukan README main saja.
- [ ] Verifikasi client MCP yang tersedia, config path, env inheritance, timeout dan per-tool permissions. Jangan menimpa config client yang sudah ada; merge hanya entry yang disetujui.
- [ ] Tentukan provider/model/budget dari pilihan pengguna atau konfigurasi provider yang tersedia tanpa membaca keras rahasianya; jika tidak ada, tanya sebelum paid call. Jangan menganggap langganan chat otomatis memberi API credit.

**Gate P1:** environment terpisah sehat; package origin benar; laporan kontrak API/schema dan Opsi 2 mempunyai path/function/versi, atau blocker eksplisit.

### P2 — Smoke test mandiri (tanpa broker)

- [ ] TradingAgents: satu ticker didukung, satu tanggal, debate/risk rounds kecil, timeout; simpan state/raw decision tersanitasi dan usage nyata. Bukan model dummy yang dinyatakan berhasil nyata.
- [ ] Vibe: backtest strategi deterministik sederhana, satu instrumen, window kecil plus warmup yang benar, source eksplisit; laporkan config, trades, fees dan metrics, bukan jawaban LLM saja.
- [ ] Offline fixture lebih dulu memverifikasi timing/fills/accounting; network data real test terpisah.
- [ ] Pastikan tidak ada output/cache/memory baru di source upstream atau konfigurasi home lama yang tidak dimaksudkan.

**Gate P2:** kedua sistem benar-benar jalan sendiri; jika satu gagal, jangan membangun integrasi untuk menyembunyikannya.

### P3 — Wrapper MCP TradingAgents

- [ ] Implement schema input/output, strict action parsing, cache/config hash, serialized worker, secret redaction dan stdout isolation.
- [ ] Unit tests: ticker/date invalid/future, output ambigu, rating tak dikenal, null fields, budget/timeout/cancellation, duplicate concurrent calls, cache fingerprint berubah, error cache tidak menjadi sinyal valid.
- [ ] MCP initialize → tools/list → tools/call lewat stdio subprocess; satu ticker/tanggal nyata dan panggilan ulang cache tanpa biaya LLM tambahan.

**Gate P3:** MCP protocol bersih dan keputusan tervalidasi; tanpa tool order atau broker credentials.

### P4 — Satu client, dua MCP server, mode SIGNAL

- [ ] Daftarkan wrapper TA dan `vibe-trading-mcp` dengan executable absolut venv masing-masing; paths dengan spasi ditest, bukan concatenated shell string.
- [ ] Jalur pengguna: analisis ticker → ide aturan jelas → Vibe backtest → laporan membedakan opini harian dengan performa strategi yang diuji. Backtest ide bukan backtest historis keputusan LLM.
- [ ] SIGNAL dapat run once dan bounded daily schedule tanpa order; no duplicate daily jobs, timezone/cutoff/TTL jelas, usage cap persisten.
- [ ] Pastikan `order_send` tidak bisa dijangkau pada SIGNAL, termasuk close/cancel/trailing; uji dengan broker spy yang gagal jika ada write.
- [ ] README memberi warning LLM look-ahead, proxy mismatch, historis bukan realtime, biaya dan riset bukan nasihat.

**Gate P4:** deliverable utama wrapper + alur uji + README selesai. AUTO masih off. Jangan menganggap tanda backtest positif adalah izin trading.

### P5 — Persiapan DEMO dan executor (belum mengirim order)

- [ ] Tentukan entitas/ketentuan broker yang berlaku; tanya HFM bila konflik material tak dapat diselesaikan. Tidak perlu menunggu ini untuk P1–P4, tetapi tetap blocker order.
- [ ] Baca MT5 connector Vibe terpasang untuk kemungkinan reuse demo-only. Reuse hanya jika dapat memenuhi boundary tanpa expose jalur REAL; jika tidak, adapter tipis official MT5 di luar upstream. Jangan membangun dua jalur eksekusi aktif.
- [ ] Hubungkan dedicated terminal DEMO hanya setelah izin untuk pemeriksaan broker; observasi akun/server/currency/type dan simbol secara lokal tersanitasi.
- [ ] Sahkan satu mapping instrumen, tick/lot/stops/filling/sesi dan risk policy. Belum ada auto order bila mapping hanya proxy.
- [ ] Fake MT5 tests: REAL/contest/unknown/wrong login/wrong server ditolak; identitas berganti sebelum close/modify ditolak; metadata/read failure ditolak; dry-run nol writes.
- [ ] Tests sizing min/step/tick, foreign currency, insufficient margin, stale quote/signal, market closed, spread tinggi, posisi manual, account-wide limits/reservation.
- [ ] Tests loss latch melewati restart/day rollover/cashflow, kill saat LLM blocked, kill sebelum retry, unknown response, partial fill, crash setelah SUBMITTING, dual runner race, tidak resend/backlog.
- [ ] Jalankan shadow dry-run pada DEMO read-only; simpan intent yang akan dikirim, verifikasi tidak ada order write.

**Gate P5:** seluruh safety tests lulus; ketentuan/mapping/policy jelas; report dibaca pengguna. Tidak ada bypass gate demi mencoba semua.

### P6 — AUTO_DEMO terbatas, hanya setelah persetujuan eksplisit

- [ ] Minta pengguna menyetujui akun DEMO, simbol, lot/risk cap, daily loss, exit policy, kill behavior dan durasi sesi.
- [ ] Operator arm sesi lokal. Mulai satu instrumen, account max satu posisi, lot cap kecil, dan batas entry harian dari config.
- [ ] Pertama uji satu lifecycle open → proteksi terkonfirmasi → close sesuai policy pada DEMO, bukan tes yang sengaja menyentuh REAL.
- [ ] Cocokkan ledger lokal dengan broker fills/history termasuk fees/commission/swap. Uji stop/HALT tanpa berpura-pura order in-flight dapat dibatalkan.
- [ ] Forward observation beberapa sesi; ukur invalid output, missed/duplicate intents, execution latency/slippage, costs, drawdown, trade expectancy dan error recovery, bukan hanya WR.
- [ ] Kegagalan identity/risk/unknown state → HALT dan kembali SIGNAL; tidak auto-upgrade risiko berdasarkan keuntungan pendek.

**Gate P6:** keberhasilan operasional demo dan batasnya terdokumentasi; tidak menyatakan profitabilitas atau kesiapan akun REAL.

### P7 — Opsi 2, opsional sesudah Opsi 1 berfungsi

- [ ] Uji dukungan adapter SignalEngine versi terpasang dengan fixture; jangan ubah upstream untuk memaksakan CSV.
- [ ] Ekspor maksimal 5 tanggal / 1 ticker awal dengan budget disetujui, cache, cutoff dan memory isolation.
- [ ] Uji target exposure/hold, timing next-symbol-bar, holiday, last bar, no double shift dan data leakage.
- [ ] Laporan diberi judul eksperimen keputusan LLM historis rentan look-ahead, dibanding baseline sederhana dan biaya; bukan bukti keunggulan strategi.

### Matriks penerimaan akhir

| ID | Syarat | Bukti yang harus dicatat |
|---|---|---|
| A1 | Kedua upstream tetap terpisah/tidak berubah source | Before/after revision/status atau hash yang relevan |
| A2 | Dependency terisolasi dan pinned | Python/path, exact versions, resolved locks, pip check |
| A3 | Masing-masing jalan sendiri | Command, waktu, hasil, usage dan artefak smoke |
| A4 | Dua MCP satu client | Initialize/list/call dan trace alur nyata |
| A5 | SIGNAL tanpa write | Test broker spy dan observasi dry-run |
| A6 | Invalid/stale data tidak jadi order | Negative tests dan reason codes |
| A7 | AUTO hanya akun DEMO terikat | Mock REAL rejection + actual demo identity check tersanitasi |
| A8 | Lot, posisi, loss, kill berlaku | Boundary/restart/race tests dan config aktif |
| A9 | UNKNOWN tidak resend | Crash/timeout reconciliation test |
| A10 | Opsi 2 tidak diasumsikan | Source path/versi, adapter tests atau blocker |
| A11 | Laporan jujur | NOT RUN/FAILED/UNKNOWN dipertahankan, bias/cost warnings |
| A12 | Aman dijadikan aset belajar | README, sanitized export checklist, tanpa secrets/raw backup |

## 5. Rollback, containment, dan handoff

### 5.1 Hentikan eksperimen tanpa merusak proyek lama

1. Buat HALT / nonaktifkan auto session melalui kontrol lokal, lalu stop runner. Tidak menunggu LLM selesai untuk melarang order baru.
2. Periksa terminal DEMO dan posisi milik runner. HALT bukan likuidasi; SL/TP broker tetap berjalan. Jika perlu close, gunakan recovery close terpisah yang tetap DEMO-verified.
3. Simpan ledger/UNKNOWN state untuk investigasi; jangan hapus DB/lock/halt demi memaksa start.
4. Nonaktifkan dua entry MCP integrasi saja, bukan menimpa seluruh config client.
5. Karena source lama/upstream tidak diedit, rollback aplikasi tidak perlu restore seluruh backup. Jangan menjalankan bot lama otomatis sebagai fallback.
6. Jika ingin menghapus integrasi setelah eksperimen, lakukan atas persetujuan pengguna setelah export aman; backup tetap tidak ditimpa.

Containment dapat dimulai segera secara lokal, tetapi tidak menjanjikan posisi selalu flat dalam 60 detik: broker/jaringan/market closure berada di luar kontrol aplikasi.

### 5.2 Handoff wajib setelah setiap fase

Update `verification.md` dan checklist rencana dengan:

- fase, tanggal, source/package revision, Python/executable/venv;
- command yang benar-benar dijalankan dan exit/result, dengan secrets disunting;
- files changed, backup path, artifacts, usage/cost known/unknown;
- hal belum diuji, error dan blocker, serta gate fase berikutnya;
- keputusan pengguna tentang budget/policy/auto approval, bukan diasumsikan dari percakapan samar.

Pada delivery implementasi akhir, sediakan struktur folder, seluruh kode wrapper, config MCP, cara menjalankan kedua mode, hasil smoke/integration/demo tests yang benar-benar dijalankan, temuan Opsi 2, serta kendala. Jangan menandai rencana sebagai implementasi selesai.

### 5.3 Yang masih diperlukan, ditanyakan pada fase terkait

Tidak perlu mengirim secrets di chat. Pada discovery/activation nanti perlu:

- Provider/model dan batas spending, atau pilihan model lokal yang tersedia.
- Client MCP yang akan dipakai dan lokasi environment TradingAgents yang benar.
- Instrumen pertama yang ingin diuji; HFM exact symbol dan kecocokan TA/Vibe harus diobservasi.
- Entitas/agreement berlaku; user saat ini belum tahu, jadi masih tercatat unresolved.
- Risk/exit policy dan persetujuan order DEMO pertama setelah SIGNAL berhasil.

## Referensi verifikasi awal

### Lokal

- `D:\trading + github\AGENTS.MD`: perubahan minimal dan batas pemeriksaan.
- `D:\trading + github\HFM_LAWS\`: 12 PDF, audit fase sebelumnya.
- `hfm_trading_bot/`: source/data/artefak lama, audit fase sebelumnya; diagnosis bukan hasil runtime baru.
- `tradingagents/pyproject.toml`, `tradingagents/README.md` bagian Python Usage/Persistence/Reproducibility.
- `tradingagents/TradingAgents/default_config.py`; package root nested perlu resolusi P1.

### Remote (main mutable, bukan pin rilis)

- https://github.com/TauricResearch/TradingAgents
- https://github.com/HKUDS/Vibe-Trading
- https://github.com/HKUDS/Vibe-Trading/blob/main/README.md
- https://github.com/HKUDS/Vibe-Trading/blob/main/pyproject.toml
- https://github.com/HKUDS/Vibe-Trading/blob/main/agent/mcp_server.py
- https://github.com/HKUDS/Vibe-Trading/blob/main/agent/src/tools/backtest_tool.py
- https://github.com/HKUDS/Vibe-Trading/blob/main/agent/backtest/runner.py
- https://github.com/HKUDS/Vibe-Trading/blob/main/agent/backtest/engines/base.py
- https://github.com/HKUDS/Vibe-Trading/blob/main/agent/src/core/runner.py

**Disclaimer:** alat eksperimen dan riset, bukan nasihat finansial. Demo bukan bukti performa akun nyata. Backtest keputusan LLM rentan pengetahuan masa lalu, kontaminasi sumber/memory, biaya yang tidak lengkap, dan perbedaan instrumen/eksekusi. Tidak ada target profit atau janji works; hasil gagal yang terdokumentasi tetap aset belajar.

---

## 6. Progres Perbaikan RL Online & HFM Desk "Ruangan AI" — Tahap A (2026-12-23)

Status saat ini: **Perbaikan RL Online + Tahap A (Workflow mode SIGNAL saja) SELESAI & TERUJI.**  
Berhenti sesuai instruksi bertahap sebelum masuk ke Tahap B (Tampilan `/office`) dan Tahap C (Sambungan `AUTO_DEMO`).  
`agent_desk/config.json`, `agent_desk/.env`, dan data existing di `agent_desk/runtime/state.db` tidak diubah/dihapus.

### 6.1 Perbaikan Reinforcement Learning Online (`agent_desk/desk/`)
1. **Perhitungan risiko aktual (`executor.py`)**: Menambah `_actual_risk_amt(entry, sl, vol, spec, fallback)` memakai jarak SL × `tick_value_loss / tick_size` × volume aktual, sehingga reward `r_mult` pada akun 1 miliar IDR / `0.01` lot mencerminkan risiko aktual (`~1R` / `~2R`), bukan ~20× kekecilan (`0.05R`). Semua order `CONFIRMED` kini mencatat `oco_groups` beserta `risk_amt` aktual.
2. **Skala Bayesian evidence & Thompson Sampling (`tactics_rl.py`)**: Memperbaiki `_pick_bandit_tactic` menjadi update berbasis zero-centered Bayesian evidence (`base + conf * delta`), sehingga taktik yang menang (mis. 2W/1L) menaikkan skor di atas prior (`0.85`), bukan turun. Menambah mode eksplorasi `explore=True` dengan sampling Beta (`betavariate`) dan memindahkan logika sync ke helper bersama `sync_closed_deals(mt5_mod, cfg, store)`.
3. **Sync dari CLI & delegasi Web (`runner.py`, `web.py`)**: `web._sync_closed_deals_to_rl` didelegasikan ke `tactics_rl.sync_closed_deals`; `runner.run_auto` memanggil sync di blok `try/except` setelah `ex.manage()`.
4. **Isolasi error RL & dukungan pelajaran (`analysis.py`, `agents.py`)**: Pemanggilan `tactics_rl.build_tactical_plan` dibungkus `try/except` agar workflow tetap `status="ok"` bila RL gagal, memakai seed deterministik per `key` (`explore=True, rng=random.Random(key)`). Menambah parameter opsional `lessons` (maks 5 pelajaran, fenced `<untrusted_data>`, advisory saja) pada `Analyzer` dan `agents`.

### 6.2 HFM Desk "Ruangan AI" — Tahap A (Workflow Mode `SIGNAL` Saja)
1. **Tabel SQLite baru (`agent_desk/desk/store.py`)**: Menambah `office_meetings` (`UNIQUE(symbol, bar_ts)` untuk anti-duplikasi saat restart) dan `office_lessons` (`UNIQUE(deal_ticket)` agar 1 trade rugi memicu tepat 1 evaluasi), plus helper `claim_office_meeting`, `update_office_meeting`, `last_office_meeting_ts`, `record_office_lesson`, `recent_office_lessons`, `set_office_state`, dan `get_office_state` (tersanitasi: tanpa nomor akun, saldo, atau kredensial).
2. **Modul workflow (`agent_desk/desk/office_workflow.py`)**: Mengimplementasikan 8 tahap berjalan di runner (bukan browser), tanpa membuat pipeline AI kedua dan tanpa mengimpor `desk.broker` pada mode `SIGNAL`:
   - `PANTAU` → cek candle M5 tertutup tanpa panggilan AI; tolak data basi (`> 20m`).
   - `SIAP_RAPAT` → sinyal quant (`agents.run_desk_quant`), spread wajar, tidak ada posisi terbuka (fail-closed), jeda 15 menit antar rapat, jeda 30 menit pasca rugi.
   - `RAPAT` → atomic claim, cek berita (`check_news`: kalender ±30m + RSS fail-closed), baca maks 5 pelajaran terakhir, jalankan pipeline existing (`Analyzer.analyze(..., debate_mode="duel", lessons=lessons)`).
   - `KEPUTUSAN` → fail-closed untuk output rusak/kuota habis, data basi, berita gagal dicek, rilis penting ±30 menit, HALT, dan veto risiko (`downgrade_to_hold` memblokir **baik BUY maupun SELL**).
   - `DEMO` → di Tahap A (`allow_auto_demo=False`) murni `signal_logged` / `noop` (0 order).
   - `TUTUP` & `KALAU RUGI` → hitung net PnL setelah biaya (`profit + swap + commission + fee`) dan pips. Tiap rugi memicu tepat 1 evaluasi: Bos awalnya marah tegas tanpa kata kasar → `market_variance` (tim membela sopan, Bos menilai masuk akal sehingga `boss_mood="calmed"`) atau `decision_error` (`boss_mood="firm"`), simpan ke `office_lessons`, aktifkan jeda 30 menit.
   - Kembali ke `PANTAU` dan simpan snapshot tersanitasi ke `kv` (`office:live_state`).
3. **CLI runner (`agent_desk/desk/runner.py`)**: Menambah subcommand `office-step` dan `office-watch` (`--symbol XAUUSD`, `--poll-seconds 15`), terkunci `allow_auto_demo=False` (SIGNAL-only) di Tahap A.

### 6.3 Temuan Perbedaan / Gap dengan Prompt pada Kode Existing
- `config/news_calendar.json` saat ini hanya berisi 1 event lama (`2026-08-19`), jadi `check_news` mengandalkan RSS live bila kalender kedaluwarsa dan otomatis fail-closed (`ok=False`) bila keduanya gagal.
- `agents.run_desk` sebelumnya hanya menurunkan `BUY` ke `HOLD` saat `risk_verdict == "downgrade_to_hold"` (dijaga karena test lama mengujinya); pada `OfficeWorkflow` gate keputusan sudah diperketat untuk memblokir `BUY` maupun `SELL` saat veto risiko aktif.
- `agent_desk/config.json` sudah dalam keadaan `mode: "AUTO_DEMO"` dan `auto_demo_approved: true`, sehingga `OfficeWorkflow` memakai flag eksplisit `allow_auto_demo=False` di Tahap A agar tidak ada order yang terkirim.
- `office_workflow.py` saat ini masih berada dalam satu paket dengan `agent_desk`, dan sesuai perintah perbaikan RL dilakukan lebih dulu secara terpisah sebelum masuk workflow.

### 6.4 Hasil Uji (`pytest`, Broker/Data Palsu, Tanpa Order Sungguhan)
- Environment: `D:\trading + github\hfm_trading_bot\agent_desk\.venv\Scripts\pytest.exe` (Python 3.12.10).
- Command: `pytest hfm_trading_bot/agent_desk/tests/test_desk.py -v`
- Hasil: **22 passed in 3.46s** (18 test existing + 4 test baru):
  - `test_rl_actual_risk_amt_and_winning_tactic_not_punished`: PASS
  - `test_office_workflow_signal_hold_no_order_and_never_imports_broker`: PASS
  - `test_office_workflow_loss_triggers_single_evaluation_both_verdicts_and_cooldown`: PASS
  - `test_office_workflow_halt_blocks_restart_dedup_and_rl_isolation`: PASS
- Cek status read-only: `python -m desk.runner status` → exit `0`, `halt: null`, `llm_calls_today: 0`, `recent_intents` utuh (terakhir id `18` tanggal `2026-12-18`).

### 6.5 Langkah Berikutnya (Menunggu Konfirmasi Pengguna)
- **Tahap B — Tampilan `/office`**: Buat `templates/office.html` satu file (portrait 9:16, Three.js dari CDN, merek `HFM Desk`, jam WIB, label `AKUN DEMO`, mode, harga & candle M15, tahap workflow, hasil harian, kantor isometrik 7 karakter chibi jalan ke meja rapat, balon teks & animasi Bos marah/tenang dari data asli, tanpa tombol order, tanpa nomor akun/saldo/kredensial) + route `/office` & endpoint read-only di `Dashboard.py` / `web.py`.
- **Tahap C — Sambungan ke `AUTO_DEMO`**: Hubungkan Step 5 `OfficeWorkflow` ke `Executor` existing saat `allow_auto_demo=True` dan `mode == "AUTO_DEMO"` aktif, tetap mematuhi seluruh guard, HALT, dan batas rugi harian (tanpa auto-enable `AUTO_DEMO`).

---

## 7. Progres HFM Desk "Ruangan AI" — Tahap B: Tampilan `/office` (2026-12-23)

Status saat ini: **Tahap B (Tampilan `/office` portrait 9:16 Three.js baca-saja) SELESAI & TERUJI.**  
Berhenti sesuai instruksi bertahap sebelum masuk ke **Tahap C (Sambungan ke `AUTO_DEMO`)**.  
`agent_desk/config.json`, `agent_desk/.env`, `tactics_rl.py`, dan data di `agent_desk/runtime/state.db` tidak diubah.

### 7.1 File yang Diubah / Ditambah
1. **`agent_desk/desk/web.py`**: Menambah `OFFICE_HTML_PATH`, endpoint read-only `GET /api/desk/office-state` (`api_office_state`), dan route `/office` di `web._Handler`. Payload disanitasi ketat: hanya mengirim jam WIB, `AKUN DEMO`, mode (`SIGNAL`/`AUTO_DEMO`), simbol, status MT5, candle M15, tahap workflow, hasil harian (`trades`, `sl_count`, `pips`, `net_pnl`, `currency`), evaluasi terakhir Bos/tim, pelajaran terbaru, dan balon teks 7 peran. **Tidak ada** `login`, `expected_login`, `balance`, `equity`, `api_key`, atau `password`.
2. **`Dashboard.py`**: Menambah route Flask `@app.route("/office")` yang merender `templates/office.html` (endpoint `/api/desk/office-state` otomatis dijembatani route `/api/desk/<path:subpath>`).
3. **`templates/office.html`**: Halaman tunggal portrait 9:16 (`max-width: 460px`), tanpa build step, mengikuti `DESIGN.md` (*Midnight Enamel*), `antislop-ui` (mode DURING), `impeccable` (surface brief tersimpan di `.impeccable/surfaces/hfm-trading-bot-templates-office-html.md`), dan `ui-ux-pro-max`:
   - **Atas**: merek `HFM Desk`, label `AKUN DEMO`, badge mode (`SIGNAL`/`AUTO_DEMO`/`HALT`), jam live WIB, harga & Bid/Ask/Spread `XAUUSD`, tahap aktif + rel 8 tahap (2×4 agar terbaca 12px penuh), grafik candlestick M15 `<canvas>` (hijau penuh naik, merah berongga turun + teks OHLC, lengkap state loading/offline/error + tombol `Muat Ulang`), dan strip hasil hari ini WIB.
   - **Bawah**: kantor 3D isometrik Three.js (`v0.170.0` dari CDN jsDelivr, geometri/material dibuat sekali sebelum `animate()`) dengan **5 ruangan** (`Ruang Bos` + papan `HFM DESK`, `Ruang Rapat` 7 kursi + layar candle M15 live, `Ruang Kerja Utama` 4 meja, `Ruang Berita`, `Pos Risk & HALT` + lampu status beacon nyata) dan **7 karakter chibi** (`Pemantau`, `Berita`, `Analis`, `Debat`, `Trader`, `Risk`, `Bos`) yang berjalan lewat koridor pintu kaca ke meja rapat saat `RAPAT`/`KEPUTUSAN`/`EVALUASI`.
   - **Animasi Bos**: alis miring + getar + 2 kepulan uap saat evaluasi `firm`/`angry`, uap hilang + anggukan tenang saat `calmed` (`market_variance`), dengan panel baca-saja menampilkan kalimat awal Bos, pembelaan tim, putusan Bos, dan 1 pelajaran.
   - **Aksesibilitas & kontrol baca-saja**: preset kamera (`Semua`, `Rapat`, `Kerja`, `Bos`), tombol `Jeda Gerak`/`Lanjut Gerak`, fokus tiap karakter (`min-height: 44px`, `:focus-visible`, `cursor: pointer`), listener reaktif `prefers-reduced-motion`, fallback bila WebGL/CDN gagal. **Nol tombol order.**
4. **`agent_desk/tests/test_desk.py`**: Menambah `test_office_state_api_is_read_only_sanitized_and_serves_office_html`.

### 7.2 Hasil Verifikasi
- `pytest hfm_trading_bot/agent_desk/tests/test_desk.py -v`: **23 passed in 3.23s**.
- Cek Flask route `/office` (tanpa konek MT5): `Dashboard.app.test_client().get('/office')` → **HTTP 200**, `67181 bytes`, memuat `HFM Desk`.
- `impeccable detect --json hfm_trading_bot/templates/office.html`: **`[]` (0 error, 0 warning, 0 advisory)** setelah perbaikan root font-size (`html` vs `body`) sehingga seluruh teks fungsional `>= 12px` sesuai type ramp `DESIGN.md`.
- Audit keamanan statis: nol kemunculan `/api/desk/execute-demo`, `/api/desk/halt`, `/api/desk/resume`, `/api/positions/close`, em dash (`—`), maupun kredensial/saldo di `office.html` dan response `/api/desk/office-state`.
- Belum diuji: render WebGL live di browser dengan koneksi MT5 aktif & CDN Three.js (perlu dicek manual oleh pengguna lewat `start_hfm_desk.bat` → buka `http://127.0.0.1:5000/office`).

### 7.3 Upgrade Visual, Full-Screen & Status Mesin Runner (`/office`)
- **`templates/office.html`**: Default desktop kini **layar penuh responsif** (`grid-template-columns: 390px minmax(0, 1fr)`, `height: 100dvh`) dilengkapi tombol **Mode 9:16 / Layar Lebar**, tombol **Layar Penuh** (`requestFullscreen`), dan link kembali ke **Meja Analisis** (`/`).
- **Pencahayaan & material 3D cerah (studio diorama)**: Mengganti ruangan gelap dengan dinding krem hangat (`0xE3DDD2`), lantai koridor batu terang (`0xCFC7B8`) bertekstur ubin, karpet kontras per ruang (`RUANG BOS`, `RUANG RAPAT`, `RUANG KERJA`, `RUANG BERITA`, `POS RISK`), meja oak madu (`0xDFBC8A`), strip lampu plafon, rak buku Bos, papan label tiap ruangan, framing kamera yang menampilkan seluruh 5 ruangan & 7 karakter sekaligus, serta karakter chibi lebih cerah dengan pipi merona.
- **Pemantauan sehat/rusak runner (`office_workflow.py`, `web.py`)**: Menambah heartbeat (`office:heartbeat`) dan log aktivitas (`office:activity_log`, maks 12 entri) pada tiap siklus `OfficeWorkflow.step()`. Endpoint `/api/desk/office-state` mengembalikan `runner_health` (`ONLINE` / `OFFLINE` / `STALE` >90d / `ERROR` / `HALTED`) dan `activity_log` (tersanitasi, tanpa saldo/nomor akun/kredensial).

### 7.4 Langkah Berikutnya (Menunggu Konfirmasi Pengguna)
- **Tahap C — Sambungan ke `AUTO_DEMO`**: Hubungkan Step 5 `OfficeWorkflow` ke `Executor` existing saat `allow_auto_demo=True` dan `mode == "AUTO_DEMO"` aktif (tetap tidak menyalakan `AUTO_DEMO` otomatis), sesuaikan parameter risiko di `config.json` jika memakai saldo demo Rp 15 juta (`max_risk_per_trade_pct: 1.5`, `max_daily_loss_pct: 3.0`), jalankan uji fake broker, lalu perbarui rencana ini.

---

## 8. Progres HFM Desk "Ruangan AI" — Tahap C: `AUTO_DEMO`, Debat Buka/Tutup, Pelajar & Perbaikan Gerak 3D (2026-12-23)

Status saat ini: **Tahap C SELESAI & TERUJI pada fake broker (`pytest`).**

### 8.1 Perubahan Utama
1. **`agent_desk/config.json`**: Menyesuaikan hanya `risk.max_risk_per_trade_pct` (`0.25` -> `1.5`) dan `risk.max_daily_loss_pct` (`1` -> `3.0`) agar `0.01` lot XAUUSD pada saldo demo Rp 15.000.000 (SL 5–12 USD ≈ 0.61%–1.47%) lolos sizing floor tanpa membulatkan lot ke atas. `mode`, `auto_demo_approved`, `lot_cap`, `broker`, dan `llm` tidak diubah.
2. **`agent_desk/desk/broker.py`**: Menambah field telemetri posisi terbuka (`price_open`, `price_current`, `sl`, `tp`, `profit`) pada `MT5Broker.positions()` (tanpa login/saldo/kredensial).
3. **`agent_desk/desk/office_workflow.py`**:
   - Menyambungkan Step 5 ke `Executor.handle()` saat `allow_auto_demo=True` dan `mode == "AUTO_DEMO"`, serta menjalankan `executor.manage()` dan `mt5_rl_sync()` dalam blok `try/except` terisolasi.
   - Menambah debat live **BUKA POSISI** (9 pembicara: Pemantau, Berita, Analis, Bull legend, Bear legend, Trader, Pelajar, Risk/PTJ, Bos) dan **TUTUP POSISI** (7 pembicara saat ada posisi terbuka: Analis, Trader, Soros, Kovner, Risk/PTJ, Pelajar, Bos).
   - Memperluas **Pelajar** agar mencatat trade **untung/impas** (`good_win` / `breakeven`, `boss_mood="proud"`, tanpa `loss_cooldown_until` dan tanpa memicu evaluasi Bos marah) maupun **rugi** (`market_variance` / `decision_error`), lalu menyiarkan catatan terbaru ke seluruh tim (`pelajar_broadcast`).
4. **`agent_desk/desk/runner.py` & `agent_desk/desk/web.py`**:
   - Menambah flag `--allow-auto-demo` pada `office-step` dan `office-watch` (lazy import `MT5Broker` + `Executor` + `tactics_rl.sync_closed_deals` hanya bila `mode == "AUTO_DEMO"` dan `auto_demo_blockers(cfg, live=True)` kosong; selain itu tetap `SIGNAL-only`).
   - `api_office_runner_start` ikut meneruskan `--allow-auto-demo` bila config sudah di-arm & bersih dari blocker.
   - `api_office_state` mengirim `debate_feed` dan `pelajar_broadcast` tersanitasi, serta memfilter fallback `last_evaluation` hanya untuk baris rugi (`market_variance` / `decision_error`).
5. **`templates/office.html`**:
   - Memperbaiki bug karakter berputar & menembus tembok: `routeTo()` tidak lagi mereset waypoint di tengah jalan saat polling 2.5 detik (`if (ch.atMeeting === toMeeting) return;`), mengganti jalur dengan `MEET_PATHS` bebas meja/tembok melewati koridor `z = 0.35` & pintu terbuka, dan menambahkan interpolasi rotasi halus saat berjalan.
   - Menambah panel **Debat Tim Live** (klik tiap baris untuk fokus karakter 3D), menampilkan `pelajar_broadcast` + tag `[BENAR]`/`[IMPAS]`/`[VARIANS]`/`[SALAH]`, dan auto-cycle balon bicara saat debat aktif.

### 8.2 Hasil Verifikasi
- `pytest hfm_trading_bot/agent_desk/tests/test_desk.py -v`: **`24 passed in 5.51s`** (termasuk `test_office_workflow_auto_demo_fake_broker_debates_and_pelajar_win_loss`: valid BUY mengirim tepat 1 order, restart tanpa duplikasi, posisi terbuka memicu debat `TUTUP POSISI`, profit mencatat `good_win` + broadcast Pelajar tanpa `loss_cooldown`, rugi memicu tepat 1 evaluasi + jeda 30m, HOLD 0 order, HALT memblokir order).
- `impeccable detect --json hfm_trading_bot/templates/office.html`: **`[]`** (0 error, 0 warning, 0 advisory).
- Flask test client `/office`: **`200`** (`99901 bytes`); `/api/desk/office-state`: **`200`**, `MODE: AUTO_DEMO`, `HAS_DEBATE: True`, `HAS_BCAST: True`, `BAD_KEYS: []`.
- `desk.runner office-step --help`: menampilkan `--allow-auto-demo`; `load_config()`: `RISK: 1.5 3.0 BLOCKERS: []`.

### 8.3 Penguatan OCO 2-Plan & Monitoring Pending Order
- `agent_desk/desk/executor.py`: `reconcile_oco()` kini juga membatalkan order pending lawan berbasis **symbol-level guard** (bahkan jika komentar posisi broker terpotong atau tidak cocok dengan `grp`), dan mengembalikan field `symbol` + `side` di setiap event.
- `agent_desk/desk/office_workflow.py` & `runner.py`: menambah `pending_orders_reader` agar runner tidak membuka rapat baru selama plan pending menunggu (`PLAN PENDING` debate), serta mencatat & mendebatkan event `oco_cancelled` / `expired_cancelled` (`OCO PLAN`) begitu satu plan tersentuh dan lawannya otomatis dicabut.
