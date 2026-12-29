"""Read-only MCP stdio server for agent_desk: analyze_ticker, backtest_strategy, desk_status.

Never imports the broker or order executor; no tool here can place/close orders or flip modes.
All tool bodies redirect stray stdout to stderr so vendor prints cannot corrupt MCP stdio.
"""
from __future__ import annotations

import contextlib
import sys
from datetime import date, datetime, timezone

from mcp.server import MCPServer

from . import backtest, market
from .analysis import AnalysisError, Analyzer, TICKER_RE
from .config import ConfigError, auto_demo_blockers, load_config
from .store import Store

mcp = MCPServer("agent_desk")
_analyzer_override = None
_config_path = None


def _ctx():
    cfg = load_config(_config_path)
    store = Store(cfg["_runtime"])
    az = _analyzer_override or Analyzer(cfg, store)
    return cfg, store, az


@mcp.tool()
def analyze_ticker(ticker: str, analysis_date: str = "") -> dict:
    """Run the multi-agent research desk for one ticker and date (YYYY-MM-DD, default today UTC).
    Research only; never places orders."""
    with contextlib.redirect_stdout(sys.stderr):
        try:
            _, _, az = _ctx()
            day = analysis_date.strip() or datetime.now(timezone.utc).date().isoformat()
            res = az.analyze(ticker, day)
            res["executable"] = False
            return res
        except (AnalysisError, ConfigError) as e:
            return {"status": "failed", "ticker": ticker, "analysis_date": analysis_date,
                    "action": None, "executable": False, "error": str(e)}
        except Exception as e:
            return {"status": "failed", "ticker": ticker, "analysis_date": analysis_date,
                    "action": None, "executable": False, "error": f"unexpected {type(e).__name__}"}


@mcp.tool()
def backtest_strategy(ticker: str, start: str, end: str, strategy: str = "sma_cross",
                      fee_bps: float = 1.0, slippage_bps: float = 2.0) -> dict:
    """Backtest a declarative daily strategy (sma_cross or rsi_reversion) on one ticker."""
    with contextlib.redirect_stdout(sys.stderr):
        try:
            if not TICKER_RE.match(ticker or ""):
                return {"status": "failed", "error": "invalid ticker"}
            if strategy not in backtest.STRATEGIES:
                return {"status": "failed", "error": f"unknown strategy {strategy!r}"}
            s, e = date.fromisoformat(start), date.fromisoformat(end)
            if s >= e:
                return {"status": "failed", "error": "start must be before end"}
            cfg, _, _ = _ctx()
            bars = market.load_bars(cfg, ticker, e, s)
            sigs = {ticker: backtest.STRATEGIES[strategy](bars)}
            res = backtest.run_backtest({ticker: bars}, sigs, fee_bps, slippage_bps)
            r = res["per_ticker"][ticker]
            return {"status": "ok", "ticker": ticker, "strategy": strategy,
                    "metrics": r["metrics"], "trades": r["trades"], "open_trade": r["open_trade"],
                    "warnings": res["warnings"], "disclaimer": backtest.DISCLAIMER}
        except (ConfigError, market.DataError, ValueError) as e:
            return {"status": "failed", "error": str(e)}
        except Exception as e:
            return {"status": "failed", "error": f"unexpected {type(e).__name__}"}


@mcp.tool()
def desk_status() -> dict:
    """Return current mode, halt state, today's LLM call usage, and AUTO_DEMO blockers."""
    with contextlib.redirect_stdout(sys.stderr):
        try:
            cfg, store, _ = _ctx()
            today = datetime.now(timezone.utc).date().isoformat()
            return {"status": "ok", "mode": cfg["mode"], "halt": store.halt_reason(),
                    "llm_calls_today": store.llm_calls(today),
                    "auto_blockers": auto_demo_blockers(cfg)}
        except Exception as e:
            return {"status": "failed", "error": f"unexpected {type(e).__name__}"}


if __name__ == "__main__":
    mcp.run(transport="stdio")
