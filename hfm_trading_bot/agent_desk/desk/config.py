"""Strict config loading. Defaults are SIGNAL / log-only; AUTO_DEMO needs explicit opt-in.

Only agent_desk/.env is ever read (never the legacy bot's .env, which may hold REAL creds).
MT5 needs no password here: we attach to an already logged-in terminal and verify identity.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent  # .../agent_desk
PROMPT_VERSION = "v1"
MODES = ("SIGNAL", "AUTO_DEMO")  # REAL is deliberately not a valid mode
LLM_PROVIDERS = ("gemini", "9router", "ollama")


class ConfigError(ValueError):
    pass


DEFAULTS: dict = {
    "mode": "SIGNAL",
    # Set true by the human only after reviewing every limit below. Code never flips it.
    "auto_demo_approved": False,
    "runtime_dir": "runtime",
    "watchlist": [],
    "llm": {
        "provider": "gemini",  # "gemini", "9router", or "ollama" (local fine-tuned Qwen2.5-3B)
        "ninerouter_base_url": "http://localhost:20128/v1",
        "ollama_base_url": "http://localhost:11434/v1",
        "ollama_model": "qwen35-latih:4b",
        "quick_model": "gemini-3.5-flash-lite",
        "deep_model": "gemini-3.8-flash",
        "api_revision": "2026-05-20",
        "thinking_level": None,  # None = server default; else minimal|low|medium|high
        "max_output_tokens": 2048,
        "timeout_s": 90,
        "retries": 2,
        "debate_rounds": 1,
        "max_calls_per_run": 0,
        "max_calls_per_day": 0,
    },
    "data": {"provider": "yfinance", "csv_dir": "data", "lookback_days": 400},
    "analysis": {"max_signal_age_hours": 36, "restrict_to_watchlist": True},
    "risk": {
        "lot_cap": 0.01,
        "max_positions_account": 1,
        "max_positions_per_symbol": 1,
        "max_entries_per_day": 1,
        "max_risk_per_trade_pct": 0.25,
        "max_daily_loss_pct": 1.0,
        "sl_atr_mult": 1.5,
        "tp_rr": 2.0,
        "max_holding_days": 10,
        # No sensible universal value -> must be filled before AUTO_DEMO:
        "max_spread_points": None,
        "max_quote_age_s": None,
        "deviation_points": None,
        "magic": None,
    },
    # server_utc_offset_hours: MT5 tick/position times are in BROKER server time; look it up in
    # your terminal (do not guess). Needed to judge quote age.
    "broker": {"expected_login": None, "expected_server": None, "terminal_path": None,
               "server_utc_offset_hours": None},
    "scheduler": {"run_at_local": "07:30", "poll_seconds": 60},
}


def _merge(base: dict, over: dict, path: str = "") -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if k not in base:
            raise ConfigError(f"unknown config key: {path}{k}")
        if isinstance(base[k], dict):
            if not isinstance(v, dict):
                raise ConfigError(f"{path}{k} must be an object")
            out[k] = _merge(base[k], v, f"{path}{k}.")
        else:
            out[k] = v
    return out


def _num(cfg: dict, section: str, key: str, lo: float, hi: float, integer: bool = False):
    v = cfg[section][key]
    ok = isinstance(v, int) if integer else isinstance(v, (int, float))
    if isinstance(v, bool) or not ok or not (lo <= v <= hi):  # bool is an int subclass
        raise ConfigError(f"{section}.{key} must be a number in [{lo}, {hi}], got {v!r}")


def validate(cfg: dict) -> dict:
    if cfg["mode"] not in MODES:
        raise ConfigError(f"mode must be one of {MODES}; REAL is not supported")
    if not isinstance(cfg["auto_demo_approved"], bool):
        raise ConfigError("auto_demo_approved must be true/false")
    wl = cfg["watchlist"]
    if not isinstance(wl, list) or not all(isinstance(t, str) and t for t in wl):
        raise ConfigError("watchlist must be a list of ticker strings")
    if cfg["data"]["provider"] not in ("yfinance", "csv"):
        raise ConfigError("data.provider must be 'yfinance' or 'csv'")
    _num(cfg, "data", "lookback_days", 60, 5000, integer=True)
    if cfg["llm"].get("provider", "gemini") not in LLM_PROVIDERS:
        raise ConfigError(f"llm.provider must be one of {LLM_PROVIDERS}")
    if not isinstance(cfg["llm"].get("ninerouter_base_url", ""), str) or not cfg["llm"]["ninerouter_base_url"].strip():
        raise ConfigError("llm.ninerouter_base_url must be a non-empty string")
    if cfg["llm"]["thinking_level"] not in (None, "minimal", "low", "medium", "high"):
        raise ConfigError("llm.thinking_level must be null/minimal/low/medium/high")
    for k, lo, hi in (("max_output_tokens", 256, 65536),
                      ("timeout_s", 5, 600), ("retries", 0, 5), ("debate_rounds", 1, 3),
                      ("max_calls_per_run", 0, 100000), ("max_calls_per_day", 0, 1000000)):
        _num(cfg, "llm", k, lo, hi)
    # When a positive per-run cap is set, it must fit at least one full pipeline. 0 means unlimited.
    need = 4 + 2 * cfg["llm"]["debate_rounds"]
    if 0 < cfg["llm"]["max_calls_per_run"] < need:
        raise ConfigError(f"llm.max_calls_per_run must be >= {need} (or 0 for unlimited) for debate_rounds="
                          f"{cfg['llm']['debate_rounds']}")
    _num(cfg, "analysis", "max_signal_age_hours", 1, 24 * 14)
    for k, lo, hi in (("lot_cap", 0.001, 1.0), ("max_positions_account", 1, 20),
                      ("max_positions_per_symbol", 1, 20), ("max_entries_per_day", 1, 50),
                      ("max_risk_per_trade_pct", 0.01, 2.0), ("max_daily_loss_pct", 0.1, 10.0),
                      ("sl_atr_mult", 0.5, 10), ("tp_rr", 0.5, 10), ("max_holding_days", 1, 365)):
        _num(cfg, "risk", k, lo, hi)
    for k in ("max_spread_points", "max_quote_age_s", "deviation_points"):
        if cfg["risk"][k] is not None:
            _num(cfg, "risk", k, 0.0001, 1e9)
    if cfg["risk"]["magic"] is not None:
        _num(cfg, "risk", "magic", 1, 2**31 - 1, integer=True)
    b = cfg["broker"]
    if b["expected_login"] is not None:
        _num(cfg, "broker", "expected_login", 1, 2**63 - 1, integer=True)
    if b["expected_server"] is not None and not isinstance(b["expected_server"], str):
        raise ConfigError("broker.expected_server must be a string")
    if b["server_utc_offset_hours"] is not None:
        _num(cfg, "broker", "server_utc_offset_hours", -14, 14)
    return cfg


def load_config(path: str | os.PathLike | None = None) -> dict:
    p = Path(path) if path else ROOT / "config.json"
    over = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    cfg = validate(_merge(DEFAULTS, over))
    rd = Path(cfg["runtime_dir"])
    cfg["_runtime"] = str(rd if rd.is_absolute() else ROOT / rd)
    return cfg


def load_env() -> dict:
    """agent_desk/.env overlaid by the process environment (process wins)."""
    env = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v}
    env.update({k: v for k, v in os.environ.items() if k in ("GEMINI_API_KEY", "NINEROUTER_API_KEY") and v})
    return env


def auto_demo_blockers(cfg: dict, live: bool = True) -> list[str]:
    """Reasons AUTO_DEMO may not run. Empty list means all required fields are filled.
    A dry run (no orders) does not need the human approval flag, everything else still applies."""
    out = []
    if live and not cfg["auto_demo_approved"]:
        out.append("auto_demo_approved is false (human approval flag)")
    for k in ("max_spread_points", "max_quote_age_s", "deviation_points", "magic"):
        if cfg["risk"][k] is None:
            out.append(f"risk.{k} is not set")
    for k in ("expected_login", "expected_server", "terminal_path"):
        if not cfg["broker"][k]:
            out.append(f"broker.{k} is not set")
    if cfg["broker"]["server_utc_offset_hours"] is None:
        out.append("broker.server_utc_offset_hours is not set")
    return out


def fingerprint(cfg: dict) -> str:
    """Hash of everything that changes an analysis result (cache key component)."""
    llm = cfg["llm"]
    parts = {
        "prompt": PROMPT_VERSION, "provider": llm.get("provider", "gemini"),
        "quick": llm["quick_model"], "deep": llm["deep_model"],
        "rounds": llm["debate_rounds"], "think": llm["thinking_level"],
        "data": cfg["data"]["provider"], "lookback": cfg["data"]["lookback_days"],
    }
    if cfg.get("_timeframe"):
        parts["tf"] = cfg["_timeframe"]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]
