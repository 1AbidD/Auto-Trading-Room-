# HFM Desk - Auto Trading Room (DEMO)

Automated multi-agent AI trading desk and 3D isometric office viewer (`/office`) for **MetaTrader 5 DEMO** accounts.

> **Disclaimer:** Research and experimental trading software only. Not financial advice. REAL accounts are blocked by default; always verify settings on a DEMO account first.

## Features
- **Automated Office Workflow (`agent_desk/desk/office_workflow.py`):** watches closed M5 candles, enforces spread/news/cooldown/HALT guards, runs multi-persona debate (8 Forex Legends + Trader + Paul Tudor Jones Risk Veto), routes guarded DEMO orders via `Executor`, and reconciles 2-plan OCO pending orders automatically.
- **3D Isometric Trading Room (`/office`):** live M15 chart, runner health & start/stop controls, live open/close/OCO debate feed, collapsible meeting archive (`Arsip Hasil Rapat`), Pelajar win/loss lesson book + Contextual Bandit RL (`tactics_rl.py`), and 15 animated chibi agents in a 5-room office (no order buttons, account numbers, balances, or credentials exposed).
- **Analysis & Control Dashboard (`/`):** full 5-stage analysis cockpit, trade calendar, backtest lab, execution ledger, and HALT controls (`Dashboard.py`).

## Quick Setup (Windows + MT5 DEMO)

1. **Install Python dependencies:**
   ```powershell
   pip install -r hfm_trading_bot\requirements.txt
   cd hfm_trading_bot\agent_desk
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```

2. **Create your local config & env files (excluded from Git):**
   - Copy `hfm_trading_bot\config\.env.example` -> `hfm_trading_bot\.env` (fill in your **DEMO** credentials if using legacy bot scripts).
   - Copy `hfm_trading_bot\agent_desk\.env.example` -> `hfm_trading_bot\agent_desk\.env` (add `GEMINI_API_KEY` or `NINEROUTER_API_KEY`, or run Ollama locally).
   - Copy `hfm_trading_bot\agent_desk\config.example.json` -> `hfm_trading_bot\agent_desk\config.json` and fill `broker.expected_login`, `broker.expected_server`, `broker.terminal_path`, and risk parameters for your DEMO account.
   - Copy `hfm_trading_bot\agent_desk\symbol_map.example.json` -> `hfm_trading_bot\agent_desk\symbol_map.json`.

3. **Run the server & open `/office`:**
   - Open MetaTrader 5 logged into your **DEMO** account (and Ollama if using local LLM).
   - Double-click `start_hfm_desk.bat` (or run `python Dashboard.py` inside `hfm_trading_bot\`).
   - Open `http://127.0.0.1:5000/office` for the 3D AI Trading Room, or `http://127.0.0.1:5000` for the Analysis Dashboard.

## Tests
```powershell
$env:PYTHONPATH = "$PWD\hfm_trading_bot\agent_desk"
.\hfm_trading_bot\agent_desk\.venv\Scripts\pytest.exe hfm_trading_bot\agent_desk\tests\test_desk.py -v
```
