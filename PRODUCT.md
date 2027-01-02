# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Solo active retail and quantitative trader in Indonesia monitoring live HFM MetaTrader 5 DEMO positions (primarily XAUUSD, plus EURUSD, GBPUSD, USDJPY, #BTCUSD) on a desktop or laptop browser, primarily during dim-lit or night sessions lasting several hours at a stretch.

## Product Purpose

Give one operator an immediate, trustworthy control surface over a locally trained trading stack: live HFM MT5 Bid/Ask/Spread and multi-timeframe RSI(14), real-time AI signals from local Colab-trained ONNX models (`xauusd_m5_colab.onnx`) and fine-tuned local Ollama (`hfm-trader:3b`), 5-stage TradingAgents multi-agent analysis (with 9Router / Google AI Studio / Fast Quant fallbacks), Vibe-Trading causal daily backtesting, guarded HFM DEMO execution with Asymmetric R:R (`SL 1.0x ATR / TP 3.0x ATR`), open MT5 position monitoring, and an immediate emergency HALT latch. Success means seeing live price, active AI signal, open MT5 positions, and HALT status on the first viewport without scrolling, and trusting every number on screen as live data from MT5 or SQLite.

## Positioning

Unlike generic cloud trading dashboards or prompt-only AI wrappers, this desk runs directly against the local HFM MT5 terminal feed and locally owned trained models (Colab ONNX + fine-tuned `hfm-trader:3b`) with fail-closed DEMO-only execution gates and a SQLite durable order ledger.

## Operating Context

- Served locally via Flask (`hfm_trading_bot/Dashboard.py`) at `http://127.0.0.1:5000`: the 3D room (`hfm_trading_bot/templates/office.html`) is the main page, the analysis desk (`hfm_trading_bot/templates/dashboard.html`) is at `/analisis`.
- Polls live HFM MT5 tick & multi-timeframe RSI every 2 seconds (`/api/desk/live-tick`) and live MT5 account/positions every 5 seconds (`/api/account`, `/api/positions`).
- Used primarily in dim rooms or at night for multi-hour monitoring while live DEMO orders are open, requiring controlled dark surfaces without eye-searing glare or neon bloom.
- Indonesian-language operator copy.

## Capabilities and Constraints

- **Must preserve every working endpoint and control:** instrument selector (`XAUUSD`, `EURUSD`, `GBPUSD`, `USDJPY`, `#BTCUSD`, `#ETHUSD`, `AAPL`, `NVDA`, custom), HFM timeframe selector (`M1`, `M5`, `M15`, `M30`, `H1`, `H4`, `D1`), analysis date, engine selector (`local_onnx`, `ollama`, `auto`, `gemini`, `9router`, `quant`), Run Analysis, Dry-Run, Guarded Execute DEMO, Sync Auto-Demo Config, Emergency HALT / Resume, Settings modal (Gemini, 9Router, Ollama, debate rounds, SIGNAL/AUTO_DEMO mode, test connection), 5-stage TradingAgents detail view, Vibe-Trading backtest lab (4 strategies, SVG equity curve, trade history), and HFM DEMO safety gate blockers + open positions + SQLite order intents ledger.
- **Hard safety boundary:** `SIGNAL` and `AUTO_DEMO` only; REAL execution is strictly unsupported.
- **Single-file Flask templates:** `office.html` and `dashboard.html` in `hfm_trading_bot/templates/` must each stay self-contained without introducing a frontend build step.
- **No invented data:** every displayed price, spread, RSI, equity, position, blocker, or backtest metric must come from live API responses or render an honest empty/loading/error state.

## Brand Commitments

- Name: **HFM Trading Desk** (wordmark in typography; no custom logo mark confirmed yet).
- Language: Bahasa Indonesia for UI labels and operator guidance, keeping standard trading terms (`Bid`, `Ask`, `Spread`, `RSI(14)`, `ATR`, `MACD`, `SMA`, `BUY`, `HOLD`, `SELL`, `HALT`, `AUTO_DEMO`) intact.

## Evidence on Hand

- Live HFM MT5 DEMO feed via `/api/desk/live-tick`, `/api/account`, `/api/positions`.
- Locally trained Colab models: `ai_engine/models/xauusd_m5_colab.onnx` (OOS Profit Factor `1.517`, 58 trades, WR `53.4%`) and fine-tuned local Ollama `hfm-trader:3b`.
- SQLite ledger at `agent_desk/runtime/state.db`.
- No external testimonials, third-party trust logos, or fabricated metrics exist; none may be shown.

## Product Principles

1. **First-viewport operational truth:** live HFM price/spread, active AI verdict, open MT5 positions, and HALT control are visible immediately without scrolling.
2. **Evidence over decoration:** every color, indicator dot, border, and number represents real live state from MT5, ONNX/LLM, or SQLite.
3. **Calm authority under pressure:** dark-room ergonomics for multi-hour monitoring; danger states (`HALT`, `SELL`, loss, blocker) stand out cleanly without glowing neon noise.
4. **Progressive depth:** keep the primary execution cockpit focused while preserving full 5-stage TradingAgents debate, Vibe-Trading backtest lab, and order ledger one click away.

## Accessibility & Inclusion

- WCAG AA contrast minimum (`>= 4.5:1` body/labels, `>= 3:1` large text and interactive component boundaries) verified with contrast checker.
- Full keyboard navigation (`Tab`, `Enter`, `Space`, `Escape` for modals) with high-contrast `:focus-visible` rings, `cursor: pointer` on enabled controls, `prefers-reduced-motion` support, and clean responsive reflow across mobile, tablet, and desktop widths (`>= 44px` tap targets).
