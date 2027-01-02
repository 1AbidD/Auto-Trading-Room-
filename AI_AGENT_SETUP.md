# AI Agent Setup Guide (`Auto-Trading-Room-`)

> **Audience:** AI coding agents (Antigravity, Claude Code, Cursor, Codex, Gemini CLI, etc.) onboarding a new user on Windows after cloning this repository.
> Follow every step in order. Do not skip the safety rules or verification gate.

---

## 1. Hard Safety Rules (NON-NEGOTIABLE)

1. **DEMO accounts only.** Never configure, suggest, or enable a `REAL` trading account (`config.py` and `broker.py` hard-reject `REAL`).
2. **Never auto-enable `AUTO_DEMO`.** Start with `"mode": "SIGNAL"` and `"auto_demo_approved": false`. Only switch to `AUTO_DEMO` after the user explicitly confirms they want live DEMO order execution AND all preflight checks pass.
3. **Never weaken guards.** Do not remove or bypass `HALT`, `max_daily_loss_pct`, `lot_cap`, `size_volume()` floor, news blackout (`±30m`), spread check, or DEMO account identity verification.
4. **Never commit or print secrets.** Never expose or commit `.env`, `hfm_trading_bot/agent_desk/config.json`, `hfm_trading_bot/agent_desk/symbol_map.json`, `hfm_trading_bot/agent_desk/runtime/state.db`, passwords, API keys, or real account logins.
5. **Respect `tactics_rl.py` error isolation.** Workflow steps must still function if RL bandit fails.

---

## 2. Repository Map

| Path | Role |
|---|---|
| `start_hfm_desk.bat` | One-click Windows launcher (`python Dashboard.py` on `http://127.0.0.1:5000`) |
| `hfm_trading_bot/Dashboard.py` | Flask server hosting `/` (3D AI Trading Room, also at `/office`) and `/analisis` (Analysis Cockpit) |
| `hfm_trading_bot/templates/office.html` | Self-contained 3D isometric office UI (Three.js CDN, 15 chibi agents, live debates, meeting archive, runner start/stop, HALT/resume, settings drawer; never places or closes orders itself) |
| `hfm_trading_bot/agent_desk/desk/office_workflow.py` | 8-step automated M5 workflow (`PANTAU -> SIAP_RAPAT -> RAPAT -> KEPUTUSAN -> DEMO -> TUTUP -> EVALUASI -> JEDA`), open/close/OCO debates, Pelajar win/loss lesson recording |
| `hfm_trading_bot/agent_desk/desk/agents.py` | Multi-agent debate pipeline (8 Forex Legends + Trader + Paul Tudor Jones Risk Veto) |
| `hfm_trading_bot/agent_desk/desk/executor.py` | Guarded DEMO-only order executor (`size_volume`, idempotent `intents`, OCO sibling auto-cancel, `HALT` latch) |
| `hfm_trading_bot/agent_desk/desk/tactics_rl.py` | Contextual Thompson-Sampling RL bandit for SL/TP & order tactics (`MARKET_SWING_RUNNER`, `MARKET_RANGE_SCALP`, `LIMIT_PULLBACK`; stop and two-way entries were removed because they lost the most) |
| `hfm_trading_bot/agent_desk/desk/scorecard.py` | Grades every meeting against later prices, per-agent report cards, weighted council vote (equal weights until 500 graded meetings; can only veto or pick tactics, never raise lot) |
| `hfm_trading_bot/agent_desk/desk/runner.py` | CLI runner (`status`, `check-llm`, `office-step`, `office-watch`, `halt`, `resume`) |
| `hfm_trading_bot/agent_desk/desk/web.py` | Sanitized `/api/desk/office-state` API + runner subprocess supervisor (`start`/`stop`) |
| `hfm_trading_bot/agent_desk/desk/mcp_server.py` | Read-only MCP stdio server (`analyze_ticker`, `backtest_strategy`, `desk_status`) |
| `.agents/agents/*.md` | 14 custom trading subagent definitions (Bos, Planner, Pelajar, Berita, Analis, Trader, plus 8 Forex Legends) |

---

## 3. Automated Setup Checklist (Execute in Order)

### Step 0: Preflight Check
Run a quick read-only check:
- Confirm OS is **Windows** (official `MetaTrader5` Python library requires a local Windows MT5 terminal).
- Confirm **Python 3.10–3.12** is available (`python --version`).
- Confirm **MetaTrader 5** is installed and ask the user to log in to their **DEMO** account and enable **Algo Trading** (if they plan to test `AUTO_DEMO` later).

### Step 1: Install Both Python Environments
`Dashboard.py` uses the main/system Python (needs `Flask` + `MetaTrader5`), while `agent_desk` uses its isolated `.venv` (spawned automatically by `/office`'s **Jalankan Runner** button):

```powershell
# 1) Main environment (Dashboard.py + Flask + MT5)
pip install -r hfm_trading_bot\requirements.txt

# 2) Isolated agent_desk environment (runner + pytest + MT5 + MCP)
cd hfm_trading_bot\agent_desk
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

### Step 2: Ask the User 3 Questions Before Writing Local Configs
Ask clearly before creating `.env`, `config.json`, and `symbol_map.json`:
1. **LLM Provider:**
   - `gemini` (Google AI Studio API key in `agent_desk/.env` — lightweight, recommended for VPS/low RAM)
   - `9router` (local OpenAI-compatible gateway + `NINEROUTER_API_KEY`)
   - `ollama` (local Ollama running on `http://localhost:11434/v1`, e.g., `qwen2.5:3b` or custom fine-tuned model; note `.gguf` weights are not in Git)
2. **MT5 DEMO Account Details (only stored locally in gitignored `config.json`):**
   - `expected_login` (DEMO login number), `expected_server` (e.g., `HFMarketsGlobal-Demo`), `terminal_path` (path to `terminal64.exe`), and `server_utc_offset_hours` (can also be auto-detected from an open MT5 DEMO terminal via `POST /api/desk/auto-config-demo`).
   - Approximate DEMO account balance & currency (needed to check `max_risk_per_trade_pct` so `0.01` lot is not silently rejected by `size_volume()`).
3. **Starting Mode:**
   - Default **`SIGNAL`** (recommended first: full meetings, debates, archive, zero orders), or opt-in **`AUTO_DEMO`** (only if user explicitly requests DEMO orders).

### Step 3: Create Local Ignored Configuration Files
Verify these files remain gitignored (`git status` must NOT show them as untracked):

1. **`hfm_trading_bot/agent_desk/.env`** (copied from `.env.example`):
   - Fill `GEMINI_API_KEY` or `NINEROUTER_API_KEY` (leave blank if using local `ollama`).
2. **`hfm_trading_bot/agent_desk/config.json`** (copied from `config.example.json`):
   - Set `"watchlist": ["XAUUSD"]` (or user's verified symbols).
   - Set `"llm.provider"` (`"gemini"`, `"9router"`, or `"ollama"`). If using paid/quota API, keep `"max_calls_per_day"` conservative (e.g., `200`–`300`).
   - Set `"risk"` fields:
     - `"lot_cap": 0.01`, `"max_positions_account": 1`, `"max_positions_per_symbol": 1`, `"max_entries_per_day": 5`
     - `"max_spread_points": 80.0`, `"max_quote_age_s": 60.0`, `"deviation_points": 30.0`, `"magic": 99001`
     - **Important sizing check:** verify `size_volume()` against the user's actual MT5 DEMO equity & `tick_value_loss` for `XAUUSD`. Example: on an `IDR 15,000,000` DEMO account, `0.01` lot XAUUSD with a 5–12 USD SL risks `0.61%–1.47%` of equity, so `max_risk_per_trade_pct: 0.25` will reject every order; `1.5` (with `max_daily_loss_pct: 3.0`) fits `0.01` lot cleanly.
   - Keep `"mode": "SIGNAL"` and `"auto_demo_approved": false` until verified.
3. **`hfm_trading_bot/agent_desk/symbol_map.json`** (copied from `symbol_map.example.json`):
   - Verify the exact symbol name in MT5 (`mt5.symbol_info("XAUUSD")`). Only set `"verified": true, "auto_eligible": true` for verified DEMO symbols:
     ```json
     {
       "XAUUSD": {
         "hfm_symbol": "XAUUSD",
         "verified": true,
         "auto_eligible": true,
         "note": "Verified on local MT5 DEMO terminal"
       }
     }
     ```
4. **Optional (`hfm_trading_bot/.env`):** Only needed if the user also wants to run the legacy `run_bot.py` engine (copy from `hfm_trading_bot/config/.env.example`).

### Step 4: Verification Gate (Run All 4 Checks Before Reporting Ready)

```powershell
$env:PYTHONPATH = "$PWD\hfm_trading_bot\agent_desk"
$PY = ".\hfm_trading_bot\agent_desk\.venv\Scripts\python.exe"

# 1) Unit test suite (fake broker, zero real orders) -> expect all tests PASSED
.\hfm_trading_bot\agent_desk\.venv\Scripts\pytest.exe hfm_trading_bot\agent_desk\tests\test_desk.py -v

# 2) Config & blockers check
& $PY -m desk.runner status

# 3) LLM connectivity check (uses 1 call)
& $PY -m desk.runner check-llm

# 4) Single SIGNAL-only workflow dry cycle (zero orders)
& $PY -m desk.runner office-step --symbol XAUUSD
```

### Step 5: Launch & Optional Integrations
1. Run `start_hfm_desk.bat` (or `python Dashboard.py` from `hfm_trading_bot\`).
2. Open:
   - `http://127.0.0.1:5000` — 3D AI Trading Room with Settings and HALT (click **Jalankan Runner** to start `office-watch`; saved settings apply at the next start).
   - `http://127.0.0.1:5000/analisis` — Analysis Cockpit, Trade Calendar, and Backtest Lab.
3. **Optional — Register Read-Only MCP Server:**
   - Update paths in `hfm_trading_bot/agent_desk/mcp-client.example.json` to match the user's clone directory and merge into their MCP client config (read-only tools only: `analyze_ticker`, `backtest_strategy`, `desk_status`).
4. **Optional — Use the 14 Subagents (`.agents/agents/*.md`):**
   - If the user's AI tool supports project-level subagents under `.agents/agents/`, they are already present and ready to use (planner, news researcher, chart analyst, trader proposer, RL learner, boss, and 8 Forex Legends).

---

## 4. Common Troubleshooting (For AI Agents)

- **Edited Python (`web.py`, `office_workflow.py`, `agents.py`) but `/office` shows old behavior:** Flask reloads HTML automatically, NOT Python modules. Restart `Dashboard.py` (`start_hfm_desk.bat`) AND click **Hentikan Runner -> Jalankan Runner** in `/office`.
- **Button says `Hentikan Runner (Lama)`:** Either an orphaned `office-watch` process survived a restart or a `< 90s` heartbeat remains in `state.db`. Clicking `Hentikan Runner (Lama)` cleans up both.
- **Orders show `demo_skipped: minimum lot exceeds risk budget`:** Increase `risk.max_risk_per_trade_pct` in `config.json` (never bypass `size_volume()` or round lot up).
- **Meetings return `HOLD` with `berita gagal dicek`:** Update `hfm_trading_bot/config/news_calendar.json` (or check internet access to Google News RSS). Fail-closed behavior is intentional.
- **Emergency stop:** Run `python -m desk.runner halt "reason"` or click **HALT** on `/` (`http://127.0.0.1:5000`). Clear with `resume` only after inspecting MT5 positions.
