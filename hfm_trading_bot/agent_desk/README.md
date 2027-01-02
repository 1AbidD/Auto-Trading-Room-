# Agent Desk — Multi-Agent Research, Backtester & Guarded HFM DEMO Executor

> **Disclaimer:** Research and educational tool only, not financial advice. Past backtests and LLM opinions do not predict future returns. LLM backtests on historical dates suffer from training-data look-ahead bias.

`agent_desk` is a clean, from-scratch re-implementation inside `hfm_trading_bot/agent_desk/` that combines the core concepts of:
- **TradingAgents** — multi-agent daily research pipeline (`technical analyst` + `news/sentiment analyst` → `bull vs bear researcher debate` → `trader proposal` → `risk manager review`, where the risk role can only downgrade `BUY` to `HOLD`, never upgrade or force a trade).
- **Vibe-Trading** — causal daily bar loader (`yfinance` / local `CSV` with strict `bar <= analysis_date` cutoff), declarative strategy backtester (`sma_cross`, `rsi_reversion`, plus external `signals.csv` `SignalEngine`-style target alignment with single-shift next-bar-open fills), and a read-only **MCP stdio server** (`desk.mcp_server`).
- **HFM DEMO Premium Guarded Executor** — strict separation between `SIGNAL` mode (default, log/report only, never imports the MT5 order module) and `AUTO_DEMO` mode (opt-in, DEMO-verified before every read/write, persistent daily loss & `HALT` latch, deduplicated order intents where `UNKNOWN` state never resends).

No code is copy-pasted from `TradingAgents` or `Vibe-Trading`, and the legacy `hfm_trading_bot` files and `.env` are untouched.

---

## 1. Quick Setup (Google AI Studio)

1. Copy `.env.example` to `.env` inside `hfm_trading_bot/agent_desk/` and paste your Google AI Studio key:
   ```ini
   GEMINI_API_KEY=your_google_ai_studio_api_key
   ```
2. Copy `config.example.json` to `config.json` and customize your `watchlist` (e.g., `["AAPL", "GC=F", "EURUSD=X"]`).
3. Verify your Google AI Studio connection (uses 1 call from your budget):
   ```powershell
   cd "D:\trading + github\hfm_trading_bot\agent_desk"
   .\.venv\Scripts\python.exe -m desk.runner check-llm
   ```

---

## 2. Running Modes & CLI Commands

All commands run from `D:\trading + github\hfm_trading_bot\agent_desk` using `.\.venv\Scripts\python.exe`:

### A. Check Status & Safety Blockers
```powershell
.\.venv\Scripts\python.exe -m desk.runner status
```

### News Log (no orders, no LLM)
Save new headlines and calendar events with their publish time into `runtime/state.db`. Run it every hour: older stories lose their exact time at the source. `status` shows the row count and the time of the last new row.
```powershell
.\.venv\Scripts\python.exe -m desk.runner news-log
```
To run it every hour while you are logged in to Windows:
```powershell
$d = "D:\trading + github\hfm_trading_bot\agent_desk"
Register-ScheduledTask -TaskName "HFM News Log" `
  -Action (New-ScheduledTaskAction -Execute "$d\.venv\Scripts\pythonw.exe" -Argument "-m desk.runner news-log" -WorkingDirectory $d) `
  -Trigger (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Hours 1)) `
  -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5))
```
Remove it with `Unregister-ScheduledTask -TaskName "HFM News Log"`.

### B. Mode 1: `SIGNAL` (Default — Analysis & Reports Only, Zero Orders)
Analyze a single ticker for today (or a specific `--date YYYY-MM-DD`):
```powershell
.\.venv\Scripts\python.exe -m desk.runner analyze AAPL
```
Run the full watchlist and save a Markdown report to `runtime/reports/report_YYYY-MM-DD.md`:
```powershell
.\.venv\Scripts\python.exe -m desk.runner signal-run
```

### C. Causal Daily Backtester (Declarative Strategies or LLM Signal CSV)
Backtest a built-in rule strategy (`sma_cross` or `rsi_reversion`):
```powershell
.\.venv\Scripts\python.exe -m desk.runner backtest --ticker AAPL --strategy sma_cross --start 2025-01-01 --end 2026-04-01
```
Export bounded LLM decisions (capped by `--max-dates` to protect API budget) and backtest them:
```powershell
.\.venv\Scripts\python.exe -m desk.runner export-signals AAPL --dates 2026-03-02,2026-03-03,2026-03-04 --out runtime/signals.csv
.\.venv\Scripts\python.exe -m desk.runner backtest --signals-csv runtime/signals.csv --start 2026-02-01 --end 2026-04-01
```

### D. MCP Server (Read-Only Research Tools over `stdio`)
See `mcp-client.example.json` to register `desk.mcp_server` in Claude Desktop, Cursor, or any MCP client. Exposes only `analyze_ticker`, `backtest_strategy`, and `desk_status` (no order tools).

### E. Mode 2: `AUTO_DEMO` (Guarded HFM DEMO Execution)
`AUTO_DEMO` is blocked by default until you explicitly configure and verify:
1. `config.json`: set `"mode": "AUTO_DEMO"`, fill `broker.expected_login`, `broker.expected_server`, `broker.terminal_path`, `broker.server_utc_offset_hours` (HFM follows Eastern European time: `2` in winter, `3` in summer; a wrong value makes every order fail the quote-age check), and `risk.max_spread_points`, `risk.max_quote_age_s`, `risk.deviation_points`, `risk.magic`.
2. `symbol_map.json`: copy from `symbol_map.example.json` and set `"verified": true, "auto_eligible": true` only for instruments whose exact HFM DEMO symbol and contract specs you have verified in MT5.
3. Run a **dry-run** first (verifies DEMO account, quotes, spreads, ATR% SL/TP, and lot sizing without sending orders):
   ```powershell
   .\.venv\Scripts\python.exe -m desk.runner auto-run
   ```
4. Only when ready for DEMO orders, set `"auto_demo_approved": true` in `config.json` and run with explicit confirmation flags:
   ```powershell
   .\.venv\Scripts\python.exe -m desk.runner auto-run --live --i-confirm-demo-only
   ```
5. Emergency Halt / Resume:
   ```powershell
   .\.venv\Scripts\python.exe -m desk.runner halt "manual stop"
   .\.venv\Scripts\python.exe -m desk.runner resume
   ```

### F. Practice on Past Candles (No Orders)
```powershell
.\.venv\Scripts\python -m desk.practice
```
The eight legends vote on past XAUUSD candles that the local model was not trained on, and each vote is scored like a live meeting. Needs MT5 and Ollama open; `qwen35-latih:4b` needs about 40 seconds per meeting on an RTX 3050, so several hours in total, and continues where it stopped. Scores stay in `runtime/practice`, apart from the live report cards. The scores there now are from `hfm-trader:3b`: move the folder away before practising with another model, or its meetings count as done.

---

## 3. Running Tests
```powershell
.\.venv\Scripts\pytest.exe tests -v
```
