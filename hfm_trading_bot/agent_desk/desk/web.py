"""Web API & HTTP server for the TradingAgents + Vibe-Trading HTML Control Center.

Shared by both `python -m desk.runner web` (stdlib ThreadingHTTPServer, zero extra deps)
and `hfm_trading_bot/Dashboard.py` (Flask).
"""
from __future__ import annotations

import atexit
import json
import os
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import agents, backtest, local_onnx, market, scorecard, tactics_rl
from .analysis import AnalysisError, Analyzer, TICKER_RE, make_llm
from .config import ConfigError, LLM_PROVIDERS, ROOT, auto_demo_blockers, load_config, load_env, validate
from .store import Store

HTML_PATH = ROOT.parent / "templates" / "dashboard.html"
OFFICE_HTML_PATH = ROOT.parent / "templates" / "office.html"
WIB_TZ = timezone(timedelta(hours=7))
DEFAULT_WATCHLIST = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "#BTCUSD", "AAPL"]
_OFFICE_RUNNER_LOCK = threading.Lock()
_OFFICE_RUNNER_PROC: subprocess.Popen | None = None
_OFFICE_RUNNER_LOG_FH = None


def _office_log_path(st: Store) -> Path:
    return st.dir / "office_runner.log"


def _tail_office_log(st: Store, lines: int = 15) -> list[str]:
    p = _office_log_path(st)
    if not p.exists():
        return []
    try:
        raw_lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    out: list[str] = []
    banned = ("api_key", "password", "expected_login", "balance", "gemini_api_key", "ninerouter_api_key")
    for ln in raw_lines[-lines:]:
        s = ln.strip()
        if not s:
            continue
        low = s.lower()
        if any(b in low for b in banned):
            continue
        out.append(s.replace("—", ":")[:300])
    return out


def _close_office_log_fh() -> None:
    global _OFFICE_RUNNER_LOG_FH
    if _OFFICE_RUNNER_LOG_FH is not None:
        try:
            _OFFICE_RUNNER_LOG_FH.close()
        except Exception:
            pass
        _OFFICE_RUNNER_LOG_FH = None


def _kill_pid_tree(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if os.name == "nt":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            r = subprocess.run(
                ["taskkill", "/PID", str(int(pid)), "/T", "/F"],
                capture_output=True, timeout=5, creationflags=flags,
            )
            return r.returncode == 0
        os.kill(int(pid), 15)
        return True
    except Exception:
        return False


def _kill_orphan_office_watchers() -> bool:
    if os.name != "nt":
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        ps_cmd = (
            "$ps = Get-CimInstance Win32_Process -Filter \"Name LIKE '%python%'\" | "
            "Where-Object { $_.CommandLine -like '*desk.runner*office-watch*' }; "
            "$n = 0; foreach ($p in $ps) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue; $n++ }; "
            "Write-Output $n"
        )
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, timeout=8, creationflags=flags,
        )
        return r.returncode == 0 and int((r.stdout or "0").strip() or 0) > 0
    except Exception:
        return False


def _cleanup_office_runner_on_exit() -> None:
    global _OFFICE_RUNNER_PROC
    with _OFFICE_RUNNER_LOCK:
        proc = _OFFICE_RUNNER_PROC
        if proc is not None and isinstance(proc, subprocess.Popen) and proc.poll() is None:
            _kill_pid_tree(proc.pid)
        _OFFICE_RUNNER_PROC = None
        _close_office_log_fh()


atexit.register(_cleanup_office_runner_on_exit)


def _office_runner_status() -> dict:
    global _OFFICE_RUNNER_PROC
    with _OFFICE_RUNNER_LOCK:
        if _OFFICE_RUNNER_PROC is not None and _OFFICE_RUNNER_PROC.poll() is not None:
            _OFFICE_RUNNER_PROC = None
        running = _OFFICE_RUNNER_PROC is not None
        return {"managed_running": running, "pid": _OFFICE_RUNNER_PROC.pid if running else None}


def _append_office_log(st: Store, stage: str, outcome: str, detail: str, is_error: bool = False) -> None:
    now_wib = datetime.now(timezone.utc).astimezone(WIB_TZ).strftime("%Y-%m-%d %H:%M WIB")
    raw = st.get_kv("office:activity_log")
    try:
        items = json.loads(raw) if raw else []
        if not isinstance(items, list):
            items = []
    except Exception:
        items = []
    items.append({
        "time_wib": now_wib,
        "stage": stage,
        "outcome": outcome,
        "detail": str(detail).replace("—", ":")[:240],
        "is_error": bool(is_error),
    })
    st.set_kv("office:activity_log", json.dumps(items[-12:], ensure_ascii=False))


def api_office_runner_start(body: dict | None = None) -> dict:
    """Start desk.runner office-watch in strictly SIGNAL mode from /office, capturing logs."""
    global _OFFICE_RUNNER_PROC, _OFFICE_RUNNER_LOG_FH
    cfg, st = _cfg_and_store()
    symbol = _arg(body or {}, "symbol", "XAUUSD").upper()
    if not TICKER_RE.match(symbol):
        symbol = "XAUUSD"
    notice = None
    with _OFFICE_RUNNER_LOCK:
        if _OFFICE_RUNNER_PROC is not None and _OFFICE_RUNNER_PROC.poll() is None:
            notice = "Runner sudah berjalan."
        else:
            _OFFICE_RUNNER_PROC = None
            _close_office_log_fh()
            hb_raw = st.get_kv("office:heartbeat")
            ext_alive = False
            if hb_raw:
                try:
                    hb = json.loads(hb_raw)
                    age_s = datetime.now(timezone.utc).timestamp() - float(hb.get("ts") or 0.0)
                    ext_alive = (age_s < 25.0) and (not hb.get("is_error"))
                except Exception:
                    ext_alive = False
            if ext_alive:
                notice = "Runner sudah aktif di terminal lain."
            else:
                venv_py = ROOT / ".venv" / "Scripts" / "python.exe"
                py_exe = str(venv_py) if venv_py.exists() else sys.executable
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                log_path = _office_log_path(st)
                ts_wib = datetime.now(timezone.utc).astimezone(WIB_TZ).strftime("%Y-%m-%d %H:%M:%S WIB")
                log_fh = open(log_path, "a", encoding="utf-8", buffering=1)
                log_fh.write(f"\n=== [{ts_wib}] START office-watch ({symbol}) ===\n")
                log_fh.flush()
                cmd = [py_exe, "-m", "desk.runner", "office-watch", "--symbol", symbol, "--poll-seconds", "15"]
                if cfg.get("mode") == "AUTO_DEMO" and not auto_demo_blockers(cfg, live=True):
                    cmd.append("--allow-auto-demo")
                try:
                    proc = subprocess.Popen(
                        cmd,
                        cwd=str(ROOT),
                        env={**os.environ, "PYTHONPATH": str(ROOT)},
                        stdout=log_fh,
                        stderr=subprocess.STDOUT,
                        creationflags=flags,
                    )
                except Exception as e:
                    log_fh.write(f"[START ERROR] {type(e).__name__}: {e}\n")
                    log_fh.close()
                    msg = f"Gagal spawn runner ({type(e).__name__}: {e})"
                    _append_office_log(st, "PANTAU", "start_error", msg, is_error=True)
                    return {"status": "error", "error": msg, "runner_log": _tail_office_log(st, 15)}

                if isinstance(proc, subprocess.Popen):
                    time.sleep(0.25)
                rc = proc.poll()
                if rc is not None:
                    try:
                        log_fh.close()
                    except Exception:
                        pass
                    tail = _tail_office_log(st, 15)
                    msg = f"Runner langsung berhenti (exit {rc})."
                    _append_office_log(st, "PANTAU", "start_error", msg, is_error=True)
                    return {"status": "error", "error": msg, "runner_log": tail}

                _OFFICE_RUNNER_PROC = proc
                _OFFICE_RUNNER_LOG_FH = log_fh
                if isinstance(proc, subprocess.Popen):
                    st.set_kv("office:runner_pid", str(proc.pid))
                _append_office_log(st, "PANTAU", "started", f"Runner dinyalakan dari halaman /office ({symbol})")
    out = api_office_state({"symbol": symbol})
    if notice:
        out["notice"] = notice
    return out


def api_office_runner_stop(body: dict | None = None) -> dict:
    """Stop the managed office-watch subprocess tree (and optionally any orphaned watcher)."""
    global _OFFICE_RUNNER_PROC
    body = body or {}
    _, st = _cfg_and_store()
    symbol = _arg(body, "symbol", "XAUUSD").upper()
    stopped = False
    killed_pid: int | None = None
    with _OFFICE_RUNNER_LOCK:
        proc = _OFFICE_RUNNER_PROC
        if proc is not None and proc.poll() is None:
            killed_pid = int(getattr(proc, "pid", 0) or 0) or None
            if isinstance(proc, subprocess.Popen):
                _kill_pid_tree(proc.pid)
            else:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except Exception:
                    proc.kill()
            stopped = True
        _OFFICE_RUNNER_PROC = None
        _close_office_log_fh()
    saved_pid_raw = st.get_kv("office:runner_pid")
    if saved_pid_raw and str(saved_pid_raw).isdigit():
        saved_pid = int(saved_pid_raw)
        if saved_pid != killed_pid and _kill_pid_tree(saved_pid):
            stopped = True
    st.set_kv("office:runner_pid", "")
    if not stopped and body.get("force_orphan"):
        stopped = _kill_orphan_office_watchers()
    if stopped or body.get("force_orphan"):
        st.set_kv("office:heartbeat", "")
        msg = "Runner dihentikan dari halaman /office" if stopped else "Status runner lama dibersihkan (proses sudah tidak aktif)"
        _append_office_log(st, "PANTAU", "stopped", msg)
    return api_office_state({"symbol": symbol})


def _cfg_and_store() -> tuple[dict, Store]:
    cfg_file = ROOT / "config.json"
    cfg = load_config(cfg_file if cfg_file.exists() else None)
    if not cfg["watchlist"]:
        cfg["watchlist"] = list(DEFAULT_WATCHLIST)
    return cfg, Store(cfg["_runtime"])


def _save_cfg(patch: dict) -> dict:
    cfg, _ = _cfg_and_store()
    clean = {k: v for k, v in cfg.items() if not k.startswith("_")}
    if "mode" in patch and patch["mode"] in ("SIGNAL", "AUTO_DEMO"):
        clean["mode"] = patch["mode"]
    if "auto_demo_approved" in patch and isinstance(patch["auto_demo_approved"], bool):
        clean["auto_demo_approved"] = patch["auto_demo_approved"]
    if "watchlist" in patch and isinstance(patch["watchlist"], list):
        clean["watchlist"] = [str(x).strip() for x in patch["watchlist"] if str(x).strip()]
    if "risk" in patch and isinstance(patch["risk"], dict):
        clean.setdefault("risk", {})
        for k, v in patch["risk"].items():
            if v is not None:
                clean["risk"][k] = v
    if "broker" in patch and isinstance(patch["broker"], dict):
        clean.setdefault("broker", {})
        for k, v in patch["broker"].items():
            if v is not None:
                clean["broker"][k] = v
    if "analysis" in patch and isinstance(patch["analysis"], dict):
        clean.setdefault("analysis", {})
        for k in ("max_signal_age_hours", "restrict_to_watchlist"):
            if k in patch["analysis"] and patch["analysis"][k] is not None:
                clean["analysis"][k] = patch["analysis"][k]
    if "data" in patch and isinstance(patch["data"], dict):
        clean.setdefault("data", {})
        for k in ("provider", "lookback_days"):
            if k in patch["data"] and patch["data"][k] not in (None, ""):
                clean["data"][k] = patch["data"][k]
    if "scheduler" in patch and isinstance(patch["scheduler"], dict):
        clean.setdefault("scheduler", {})
        for k in ("run_at_local", "poll_seconds"):
            if k in patch["scheduler"] and patch["scheduler"][k] not in (None, ""):
                clean["scheduler"][k] = patch["scheduler"][k]
    if "llm" in patch and isinstance(patch["llm"], dict):
        for k in ("provider", "ninerouter_base_url", "ollama_base_url", "ollama_model",
                  "quick_model", "deep_model", "debate_rounds", "max_calls_per_day",
                  "max_calls_per_run", "timeout_s", "max_output_tokens", "retries"):
            if k in patch["llm"] and patch["llm"][k] not in (None, ""):
                clean["llm"][k] = patch["llm"][k]
    validate(clean)
    (ROOT / "config.json").write_text(json.dumps(clean, indent=2), encoding="utf-8")

    # Preserve existing .env keys while updating any newly supplied API keys
    env = load_env()
    changed = False
    if patch.get("gemini_api_key"):
        env["GEMINI_API_KEY"] = str(patch["gemini_api_key"]).strip()
        changed = True
    if patch.get("ninerouter_api_key"):
        env["NINEROUTER_API_KEY"] = str(patch["ninerouter_api_key"]).strip()
        changed = True
    if changed:
        lines = [f"{k}={v}" for k, v in env.items() if k in ("GEMINI_API_KEY", "NINEROUTER_API_KEY") and v]
        (ROOT / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return load_config(ROOT / "config.json")


def api_state() -> dict:
    cfg, st = _cfg_and_store()
    today = datetime.now(timezone.utc).date().isoformat()
    env = load_env()
    prov = cfg["llm"].get("provider", "gemini")
    has_gemini = bool(env.get("GEMINI_API_KEY"))
    has_9router = bool(env.get("NINEROUTER_API_KEY"))
    has_active_key = True if prov == "ollama" else (has_9router if prov == "9router" else has_gemini)

    latest = {}
    for t in cfg["watchlist"]:
        hit = st.latest_analysis(t)
        if hit:
            latest[t] = hit
    return {
        "status": "ok",
        "today": today,
        "mode": cfg["mode"],
        "auto_demo_approved": bool(cfg.get("auto_demo_approved", False)),
        "halt": st.halt_reason(),
        "has_api_key": has_active_key,
        "has_gemini_key": has_gemini,
        "has_ninerouter_key": has_9router,
        "watchlist": cfg["watchlist"],
        "strategies": list(backtest.STRATEGIES),
        "personas": agents.list_personas(),
        "llm": {
            "provider": prov,
            "ninerouter_base_url": cfg["llm"].get("ninerouter_base_url", "http://localhost:20128/v1"),
            "ollama_base_url": cfg["llm"].get("ollama_base_url", "http://localhost:11434/v1"),
            "ollama_model": cfg["llm"].get("ollama_model", "hfm-trader:3b"),
            "quick_model": cfg["llm"]["quick_model"],
            "deep_model": cfg["llm"]["deep_model"],
            "debate_rounds": cfg["llm"]["debate_rounds"],
            "calls_today": st.llm_calls(today),
            "max_calls_per_day": cfg["llm"]["max_calls_per_day"],
            "max_calls_per_run": cfg["llm"]["max_calls_per_run"],
            "timeout_s": cfg["llm"]["timeout_s"],
            "max_output_tokens": cfg["llm"]["max_output_tokens"],
            "retries": cfg["llm"]["retries"],
        },
        "risk": cfg["risk"],
        "broker": cfg["broker"],
        "analysis": cfg["analysis"],
        "data": cfg["data"],
        "scheduler": cfg["scheduler"],
        "auto_blockers": auto_demo_blockers(cfg),
        "recent_intents": st.intents(10),
        "latest_analyses": latest,
        "onnx_models": local_onnx.list_onnx_models(),
        "tactics_rl": st.rl_summary(),
        "tactic_choices": list(tactics_rl.TACTICS),
    }


def _arg(body: dict, key: str, default: str = "") -> str:
    v = body.get(key, default)
    if isinstance(v, list):
        v = v[0] if v else default
    return str(v or default).strip()


def api_live_tick(body: dict) -> dict:
    ticker = _arg(body, "ticker", "XAUUSD")
    tf = _arg(body, "timeframe", "M5").upper()
    if tf not in market.TIMEFRAMES:
        tf = "M5"
    df = market.fetch_mt5_bars(ticker, timeframe=tf, count=350)
    snap = market.snapshot(df)
    tf_rsi = {}
    for t_name in market.TIMEFRAMES:
        try:
            sub = df if t_name == tf else market.fetch_mt5_bars(ticker, timeframe=t_name, count=120)
            tf_rsi[t_name] = market._f(market.rsi(sub["close"], 14).iloc[-1], 2)
        except Exception:
            tf_rsi[t_name] = None
    return {
        "status": "ok",
        "ticker": ticker,
        "timeframe": tf,
        "hfm_live": getattr(df, "attrs", {}).get("hfm_live") or {},
        "technical": snap,
        "tf_rsi": tf_rsi,
    }


def _live_news_items(ticker: str) -> list[str]:
    """Pull local high-impact economic calendar + live RSS headlines for the News Analyst stage."""
    items: list[str] = []
    cal_path = ROOT.parent / "config" / "news_calendar.json"
    if cal_path.exists():
        try:
            now = datetime.now(timezone.utc)
            for ev in json.loads(cal_path.read_text(encoding="utf-8"))[:25]:
                syms = ev.get("symbols") or []
                if syms and ticker not in syms:
                    continue
                t_str = ev.get("time_utc") or ""
                try:
                    dt_ev = datetime.fromisoformat(t_str)
                    mins = int((dt_ev - now).total_seconds() / 60)
                    if -360 <= mins <= 1440:
                        items.append(f"[{str(ev.get('impact','HIGH')).upper()} CALENDAR {mins:+d}m] {ev.get('name')}")
                except Exception:
                    items.append(f"[CALENDAR] {ev.get('name')} ({t_str})")
        except Exception:
            pass
    try:
        import urllib.request
        import xml.etree.ElementTree as ET
        q = "Gold+XAUUSD+Federal+Reserve+USD" if "XAU" in ticker.upper() else f"{ticker}+forex+market"
        req = urllib.request.Request(
            f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            root = ET.fromstring(resp.read())
            for it in root.findall("./channel/item")[:5]:
                title = (it.findtext("title") or "").strip()
                if title:
                    items.append(f"[LIVE WIRE] {title}")
    except Exception:
        pass
    return items[:8]


def api_analyze(body: dict) -> dict:
    cfg, st = _cfg_and_store()
    ticker = str(body.get("ticker") or "XAUUSD").strip()
    if ticker not in cfg["watchlist"]:
        cfg["watchlist"] = [*cfg["watchlist"], ticker]
    tf = str(body.get("timeframe") or "M5").strip().upper()
    cfg["_use_mt5"] = True
    cfg["_timeframe"] = tf if tf in market.TIMEFRAMES else "M5"
    today_iso = datetime.now(timezone.utc).date().isoformat()
    day = str(body.get("date") or today_iso).strip()
    force = bool(body.get("force", False))
    req_engine = str(body.get("engine") or "auto").strip().lower()
    env = load_env()
    prov = cfg["llm"].get("provider", "gemini")
    has_active = True if prov == "ollama" else bool(
        env.get("NINEROUTER_API_KEY") if prov == "9router" else env.get("GEMINI_API_KEY")
    )
    if req_engine in ("quant", "local_onnx"):
        engine = req_engine
    elif req_engine in LLM_PROVIDERS:
        engine = req_engine
    elif req_engine == "auto":
        engine = prov if has_active else ("9router" if env.get("NINEROUTER_API_KEY") else "gemini" if env.get("GEMINI_API_KEY") else "quant")
    else:
        engine = prov
    news = body.get("news") if isinstance(body.get("news"), list) else (_live_news_items(ticker) if day == today_iso else None)
    debate_mode = str(body.get("debate_mode") or "duel").strip().lower()
    bull_persona = str(body.get("bull_persona") or "auto").strip().lower()
    bear_persona = str(body.get("bear_persona") or "auto").strip().lower()
    az = Analyzer(cfg, st)
    return az.analyze(ticker, day, news=news, force=force, engine=engine,
                      debate_mode=debate_mode, bull_persona=bull_persona, bear_persona=bear_persona)


def api_backtest(body: dict) -> dict:
    cfg, _ = _cfg_and_store()
    ticker = str(body.get("ticker") or "XAUUSD").strip()
    if not TICKER_RE.match(ticker):
        raise ValueError(f"invalid ticker {ticker!r}")
    strategy = str(body.get("strategy") or "sma_cross").strip()
    if strategy not in backtest.STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    today = datetime.now(timezone.utc).date()
    end = date.fromisoformat(str(body.get("end") or today.isoformat()))
    start = date.fromisoformat(str(body.get("start") or (end - timedelta(days=365)).isoformat()))
    if start >= end:
        raise ValueError("start must be before end")
    fee_bps = float(body.get("fee_bps", 1.0))
    slippage_bps = float(body.get("slippage_bps", 2.0))

    bars = market.load_bars(cfg, ticker, end, start)
    sigs = {ticker: backtest.STRATEGIES[strategy](bars)}
    res = backtest.run_backtest({ticker: bars}, sigs, fee_bps, slippage_bps)
    r = res["per_ticker"][ticker]
    eq = r["equity"]
    step = max(1, len(eq) // 120)
    curve = [{"date": ts.date().isoformat(), "equity": round(float(val), 2)}
             for ts, val in eq.iloc[::step].items()]
    if eq.index[-1].date().isoformat() != curve[-1]["date"]:
        curve.append({"date": eq.index[-1].date().isoformat(), "equity": round(float(eq.iloc[-1]), 2)})
    return {
        "status": "ok",
        "ticker": ticker,
        "strategy": strategy,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "fee_bps": fee_bps,
        "slippage_bps": slippage_bps,
        "metrics": r["metrics"],
        "trades": r["trades"][-30:],
        "open_trade": r["open_trade"],
        "equity_curve": curve,
        "warnings": res["warnings"],
        "disclaimer": backtest.DISCLAIMER,
    }


def _mt5_already_connected() -> bool:
    try:
        import MetaTrader5 as mt5
        return mt5.terminal_info() is not None
    except Exception:
        return False


def api_execute_demo(body: dict) -> dict:
    from .executor import Executor, load_symbol_map
    from .runner import make_broker

    cfg, st = _cfg_and_store()
    ticker = str(body.get("ticker") or "XAUUSD").strip()
    dry_run = bool(body.get("dry_run", True))
    override_tactic = str(body.get("tactic") or "").strip().upper() or None
    if override_tactic and override_tactic not in tactics_rl.TACTICS:
        override_tactic = None
    d = st.latest_analysis(ticker)
    if not d:
        return {"outcome": "skipped", "reasons": [f"Belum ada hasil analisis untuk {ticker}. Jalankan Analisis dulu."]}
    blockers = auto_demo_blockers(cfg, live=not dry_run)
    if blockers:
        return {"outcome": "blocked", "reasons": blockers}
    was_connected = _mt5_already_connected()
    broker = make_broker(cfg)
    try:
        broker.connect()
        ex = Executor(cfg, st, broker, load_symbol_map(), dry_run=dry_run)
        return ex.handle(d, override_tactic=override_tactic)
    except Exception as e:
        return {"outcome": "error", "reasons": [str(e)]}
    finally:
        if not was_connected:
            try:
                broker.shutdown()
            except Exception:
                pass


def _sync_closed_deals_to_rl(mt5_mod, cfg: dict, st: Store) -> int:
    """Absorb newly closed MT5 desk deals into the Contextual Thompson-Sampling Bandit."""
    return tactics_rl.sync_closed_deals(mt5_mod, cfg, st)


def api_tactical_sync(body: dict | None = None) -> dict:
    """5-second background heartbeat: reconciles OCO pending legs + learns from closed MT5 deals."""
    from .executor import Executor, load_symbol_map
    from .runner import make_broker

    cfg, st = _cfg_and_store()
    try:
        import MetaTrader5 as mt5
    except ImportError:
        return {"status": "ok", "mt5_online": False, "pending_orders": [], "oco_events": [],
                "newly_learned": 0, "rl_summary": st.rl_summary()}

    was_connected = mt5.terminal_info() is not None
    if not was_connected and not mt5.initialize():
        return {"status": "ok", "mt5_online": False, "pending_orders": [], "oco_events": [],
                "newly_learned": 0, "rl_summary": st.rl_summary()}

    oco_events: list[dict] = []
    newly_learned = 0
    pending_list: list[dict] = []
    try:
        if (cfg["mode"] == "AUTO_DEMO" and not st.halt_reason()
                and not auto_demo_blockers(cfg, live=True) and st.active_oco_legs()):
            try:
                broker = make_broker(cfg)
                broker.connect()
                ex = Executor(cfg, st, broker, load_symbol_map(), dry_run=False)
                oco_events = ex.reconcile_oco()
            except Exception:
                pass

        active_map = {int(r["ticket"]): r for r in st.active_oco_legs()}
        kind_names = {2: "BUY_LIMIT", 3: "SELL_LIMIT", 4: "BUY_STOP", 5: "SELL_STOP"}
        for o in (mt5.orders_get() or []):
            tkt = int(getattr(o, "ticket", 0) or 0)
            meta = active_map.get(tkt) or {}
            pending_list.append({
                "ticket": tkt,
                "symbol": str(getattr(o, "symbol", "")),
                "order_type": kind_names.get(int(getattr(o, "type", 0)), str(getattr(o, "type", ""))),
                "volume": float(getattr(o, "volume_current", getattr(o, "volume_initial", 0.0)) or 0.0),
                "price": float(getattr(o, "price_open", 0.0) or 0.0),
                "sl": float(getattr(o, "sl", 0.0) or 0.0),
                "tp": float(getattr(o, "tp", 0.0) or 0.0),
                "comment": str(getattr(o, "comment", "") or ""),
                "oco_group": meta.get("grp"),
                "tactic": meta.get("tactic"),
                "expires_ts": meta.get("expires_ts"),
            })
        try:
            newly_learned = _sync_closed_deals_to_rl(mt5, cfg, st)
        except Exception:
            newly_learned = 0
    finally:
        if not was_connected:
            try:
                mt5.shutdown()
            except Exception:
                pass

    return {
        "status": "ok",
        "mt5_online": True,
        "pending_orders": pending_list,
        "oco_events": oco_events,
        "newly_learned": newly_learned,
        "rl_summary": st.rl_summary(),
    }


def api_cancel_pending(body: dict) -> dict:
    from .runner import make_broker

    cfg, st = _cfg_and_store()
    ticket = int(body.get("ticket") or 0)
    if ticket <= 0:
        raise ValueError("Nomor ticket pending order tidak valid.")
    blockers = auto_demo_blockers(cfg, live=True)
    if blockers:
        return {"status": "error", "error": "; ".join(blockers)}
    was_connected = _mt5_already_connected()
    broker = make_broker(cfg)
    try:
        broker.connect()
        res = broker.cancel_order(ticket)
        if res["state"] == "CONFIRMED":
            st.cancel_oco_by_ticket(ticket)
            return {"status": "ok", "ticket": ticket, "detail": res["detail"]}
        return {"status": "error", "error": f"Gagal membatalkan order #{ticket}: {res['detail']}"}
    finally:
        if not was_connected:
            try:
                broker.shutdown()
            except Exception:
                pass


def _summarize_calendar_deals(deals: list, month_str: str, currency: str = "USD",
                              account: str = "-", server: str = "-") -> dict:
    """Group MT5 deals into per-day PnL/WR records and monthly performance metrics."""
    opens: dict[int, dict] = {}
    for d in deals:
        if getattr(d, "entry", None) == 0 and getattr(d, "position_id", 0):
            opens[int(d.position_id)] = {
                "price": float(getattr(d, "price", 0.0) or 0.0),
                "comment": str(getattr(d, "comment", "") or ""),
                "type": int(getattr(d, "type", 0)),
            }

    days: dict[str, dict] = {}
    for d in deals:
        entry = int(getattr(d, "entry", -1))
        dtype = int(getattr(d, "type", -1))
        sym = str(getattr(d, "symbol", "") or "").strip()
        if entry not in (1, 2, 3) or dtype not in (0, 1) or not sym:
            continue
        ts = int(getattr(d, "time", 0))
        dt = datetime.fromtimestamp(ts, timezone.utc)
        day_iso = dt.strftime("%Y-%m-%d")
        if not day_iso.startswith(month_str):
            continue

        profit = float(getattr(d, "profit", 0.0) or 0.0)
        swap = float(getattr(d, "swap", 0.0) or 0.0)
        comm = float(getattr(d, "commission", 0.0) or 0.0)
        fee = float(getattr(d, "fee", 0.0) or 0.0)
        net = round(profit + swap + comm + fee, 2)
        pos_id = int(getattr(d, "position_id", 0) or 0)
        op = opens.get(pos_id) or {}
        # Closing deal type is opposite of position direction (SELL closes BUY; BUY closes SELL)
        pos_dir = ("BUY" if op.get("type") == 0 else "SELL") if "type" in op else ("BUY" if dtype == 1 else "SELL")
        close_comment = str(getattr(d, "comment", "") or "").strip()
        open_comment = str(op.get("comment", "") or "").strip()
        note = " | ".join(x for x in (open_comment, close_comment) if x)

        rec = days.setdefault(day_iso, {
            "date": day_iso, "net_pnl": 0.0, "trades": 0, "wins": 0, "losses": 0,
            "breakeven": 0, "volume": 0.0, "gross_profit": 0.0, "gross_loss": 0.0, "deals": [],
        })
        rec["net_pnl"] = round(rec["net_pnl"] + net, 2)
        rec["trades"] += 1
        rec["volume"] = round(rec["volume"] + float(getattr(d, "volume", 0.0) or 0.0), 4)
        if net > 0:
            rec["wins"] += 1
            rec["gross_profit"] = round(rec["gross_profit"] + net, 2)
        elif net < 0:
            rec["losses"] += 1
            rec["gross_loss"] = round(rec["gross_loss"] + abs(net), 2)
        else:
            rec["breakeven"] += 1

        rec["deals"].append({
            "ticket": int(getattr(d, "ticket", 0) or 0),
            "position_id": pos_id,
            "time": dt.strftime("%H:%M:%S"),
            "datetime": dt.strftime("%Y-%m-%d %H:%M:%S"),
            "symbol": sym,
            "direction": pos_dir,
            "volume": round(float(getattr(d, "volume", 0.0) or 0.0), 4),
            "open_price": op.get("price"),
            "close_price": float(getattr(d, "price", 0.0) or 0.0),
            "profit": round(profit, 2),
            "swap": round(swap, 2),
            "commission": round(comm + fee, 2),
            "net": net,
            "comment": note or "-",
        })

    tot_pnl = tot_gp = tot_gl = 0.0
    tot_trades = tot_wins = tot_losses = tot_be = green_days = red_days = 0
    best_day, worst_day = None, None

    for day_iso, rec in sorted(days.items()):
        rec["win_rate_pct"] = round(rec["wins"] / rec["trades"] * 100.0, 1) if rec["trades"] else 0.0
        rec["profit_factor"] = round(rec["gross_profit"] / rec["gross_loss"], 2) if rec["gross_loss"] > 0 else (None if rec["gross_profit"] == 0 else 99.0)
        rec["deals"].sort(key=lambda x: x["time"], reverse=True)
        tot_pnl = round(tot_pnl + rec["net_pnl"], 2)
        tot_gp = round(tot_gp + rec["gross_profit"], 2)
        tot_gl = round(tot_gl + rec["gross_loss"], 2)
        tot_trades += rec["trades"]
        tot_wins += rec["wins"]
        tot_losses += rec["losses"]
        tot_be += rec["breakeven"]
        if rec["net_pnl"] > 0:
            green_days += 1
        elif rec["net_pnl"] < 0:
            red_days += 1
        if best_day is None or rec["net_pnl"] > best_day["net_pnl"]:
            best_day = {"date": day_iso, "net_pnl": rec["net_pnl"]}
        if worst_day is None or rec["net_pnl"] < worst_day["net_pnl"]:
            worst_day = {"date": day_iso, "net_pnl": rec["net_pnl"]}

    wr = round(tot_wins / tot_trades * 100.0, 1) if tot_trades else None
    pf = round(tot_gp / tot_gl, 2) if tot_gl > 0 else (None if tot_gp == 0 else 99.0)
    if tot_trades < 5:
        retrain_status = "need_more_data"
        retrain_hint = f"Baru {tot_trades} trade tertutup di bulan ini. Kumpulkan minimal 5-10 trade DEMO sebelum memutuskan retrain."
    elif tot_pnl < 0 or (pf is not None and pf < 1.2):
        retrain_status = "retrain_recommended"
        retrain_hint = "Net P/L atau Profit Factor bulan ini di bawah target (PF < 1.2). Export CSV bulan ini dan latih ulang model di Colab."
    else:
        retrain_status = "healthy"
        retrain_hint = f"Performa bulan ini positif (WR {wr}%, PF {pf}). Pertahankan batas risiko dan evaluasi rutin di akhir pekan."

    return {
        "status": "ok",
        "month": month_str,
        "currency": currency,
        "account": account,
        "server": server,
        "summary": {
            "net_pnl": tot_pnl, "trades": tot_trades, "wins": tot_wins,
            "losses": tot_losses, "breakeven": tot_be,
            "win_rate_pct": wr, "profit_factor": pf,
            "gross_profit": tot_gp, "gross_loss": tot_gl,
            "green_days": green_days, "red_days": red_days,
            "best_day": best_day, "worst_day": worst_day,
            "retrain_status": retrain_status, "retrain_hint": retrain_hint,
        },
        "days": days,
    }


def api_trade_calendar(body: dict) -> dict:
    month_str = _arg(body, "month", datetime.now().strftime("%Y-%m"))
    try:
        year, month = (int(x) for x in month_str.split("-"))
        if not (2000 <= year <= 2100 and 1 <= month <= 12):
            raise ValueError
        month_str = f"{year:04d}-{month:02d}"
    except Exception:
        raise ValueError("parameter month harus berformat YYYY-MM") from None

    start_dt = datetime(year, month, 1) - timedelta(days=7)
    next_month = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    end_dt = next_month + timedelta(days=2)

    try:
        import MetaTrader5 as mt5
    except ImportError as e:
        raise ValueError("Modul MetaTrader5 tidak tersedia di lingkungan Python ini.") from e

    if mt5.terminal_info() is None and not mt5.initialize():
        raise ValueError("Terminal HFM MT5 tidak terhubung. Buka dan login MT5 untuk melihat kalender riwayat trade.")

    acc = mt5.account_info()
    currency = str(getattr(acc, "currency", "USD") or "USD") if acc else "USD"
    account = str(getattr(acc, "login", "-") or "-") if acc else "-"
    server = str(getattr(acc, "server", "-") or "-") if acc else "-"
    deals = mt5.history_deals_get(start_dt, end_dt)
    return _summarize_calendar_deals(list(deals or []), month_str, currency=currency, account=account, server=server)


def api_office_state(body: dict | None = None) -> dict:
    """Strictly read-only, sanitized payload for /office (no login, balance, equity, or secrets)."""
    cfg, st = _cfg_and_store()
    symbol = _arg(body or {}, "symbol", "XAUUSD").upper()
    if not TICKER_RE.match(symbol):
        symbol = "XAUUSD"
    now_utc = datetime.now(timezone.utc)
    now_wib = now_utc.astimezone(WIB_TZ)
    today_wib = now_wib.date().isoformat()
    live = st.get_office_state() or {}
    lessons_rows = st.recent_office_lessons(5)

    candles_m15: list[dict] = []
    mt5_online = False
    bid = ask = spread_pts = None
    price = live.get("price")
    try:
        df = market.fetch_mt5_bars(symbol, timeframe="M15", count=64)
        meta = getattr(df, "attrs", {}).get("hfm_live") or {}
        nd = int(meta.get("digits", 2) or 2)
        bid = meta.get("bid")
        ask = meta.get("ask")
        spread_pts = meta.get("spread_points")
        price = bid if bid is not None else round(float(df["close"].iloc[-1]), nd)
        mt5_online = True
        for ts, row in df.tail(48).iterrows():
            candles_m15.append({
                "t": ts.strftime("%H:%M"),
                "o": round(float(row["open"]), nd),
                "h": round(float(row["high"]), nd),
                "l": round(float(row["low"]), nd),
                "c": round(float(row["close"]), nd),
            })
    except Exception:
        pass

    ds_raw = live.get("daily_stats")
    if not isinstance(ds_raw, dict) or ds_raw.get("date_wib") != today_wib:
        kv_raw = st.get_kv(f"office:daily_stats:{today_wib}")
        if kv_raw:
            try:
                ds_raw = json.loads(kv_raw)
            except Exception:
                ds_raw = None
    daily_stats = {
        "date_wib": today_wib,
        "trades": int((ds_raw or {}).get("trades", 0)),
        "sl_count": int((ds_raw or {}).get("sl_count", 0)),
        "pips": round(float((ds_raw or {}).get("pips", 0.0)), 1),
        "net_pnl": round(float((ds_raw or {}).get("net_pnl", 0.0)), 2),
        "currency": str((ds_raw or {}).get("currency") or ""),
    }

    raw_eval = live.get("last_evaluation")
    if not raw_eval and lessons_rows:
        loss_only = [r for r in lessons_rows if r["verdict"] in ("market_variance", "decision_error")]
        if loss_only:
            r0 = loss_only[0]
            raw_eval = {
                "deal_ticket": int(r0["deal_ticket"]),
                "verdict": r0["verdict"],
                "boss_mood": r0["boss_mood"],
                "initial_boss_line": "Posisi kena rugi! Hentikan dulu, semua kumpul di meja rapat: kita bedah trade ini.",
                "team_defense": r0["team_defense"],
                "boss_reply": r0["boss_reply"],
                "lesson": r0["lesson"],
                "entry_reason": r0["entry_reason"],
                "what_happened": r0["what_happened"],
                "net_pnl": r0["net_pnl"],
                "pips": r0["pips"],
            }
    last_evaluation = None
    if isinstance(raw_eval, dict):
        last_evaluation = {
            "deal_ticket": raw_eval.get("deal_ticket"),
            "verdict": str(raw_eval.get("verdict") or ""),
            "boss_mood": str(raw_eval.get("boss_mood") or "calmed"),
            "initial_boss_line": str(raw_eval.get("initial_boss_line") or "").replace("—", ":"),
            "team_defense": str(raw_eval.get("team_defense") or "").replace("—", ":"),
            "boss_reply": str(raw_eval.get("boss_reply") or "").replace("—", ":"),
            "lesson": str(raw_eval.get("lesson") or "").replace("—", ":"),
            "entry_reason": str(raw_eval.get("entry_reason") or "").replace("—", ":"),
            "what_happened": str(raw_eval.get("what_happened") or "").replace("—", ":"),
            "net_pnl": raw_eval.get("net_pnl"),
            "pips": raw_eval.get("pips"),
        }

    mode = "AUTO_DEMO" if cfg.get("mode") == "AUTO_DEMO" else "SIGNAL"
    halt_val = st.halt_reason()
    rl_sum = st.rl_summary()
    pelajar = {
        "learned_trades": rl_sum["learned_trades"],
        "avg_r": rl_sum["avg_r"],
        "learned_net_pnl": rl_sum["learned_net_pnl"],
        "top_arms": [
            {
                "ctx": str(a.get("ctx") or ""),
                "tactic": str(a.get("tactic") or ""),
                "trades": int(a.get("trades") or 0),
                "wins": int(a.get("wins") or 0),
                "ewma_r": round(float(a.get("ewma_r") or 0.0), 3),
            }
            for a in (rl_sum.get("top_arms") or [])[:3]
        ],
        "lessons_count": st.office_lesson_count(),
    }
    scores = st.meeting_scores()
    report_cards = scorecard.report_cards(scores)
    curve: dict[str, list[float]] = {"bos": [], "pemantau": []}
    for row in scores[-100:]:
        for who, points in curve.items():
            r = {"BUY": row["r_buy"], "SELL": row["r_sell"]}.get(row["calls"].get(who), 0.0)
            points.append(round((points[-1] if points else 0.0) + r, 2))
    learning = {
        "scored": len(scores),
        "pending": len(st.unscored_meetings(symbol, now_utc.timestamp() - 14 * 86400)),
        "needed": scorecard.MIN_SCORES,
        "books": len(scores) + pelajar["lessons_count"],
        "curve": curve,
    }
    planner = {
        "mode": mode,
        "demo_only": True,
        "halt_active": bool(halt_val),
        "meetings_count": len(st.office_meetings(50)),
        "auto_blockers_count": len(auto_demo_blockers(cfg)),
    }

    default_bubbles = {
        "pemantau": "Pantau candle M5 tertutup...",
        "berita": "Siaga kalender ekonomi ±30m",
        "analis": "Menunggu sinyal quant M5",
        "trader": "Disiplin lot & batas risiko",
        "pelajar": f"RL: {pelajar['learned_trades']} deal · Buku: {pelajar['lessons_count']} pelajaran",
        "planner": f"Blueprint & guard {mode} terkunci (DEMO-only)",
        "risk": "Paul Tudor Jones: veto risiko & HALT aktif",
        "bos": "Awasi proses, bukan emosi.",
        "soros": "Siaga: reflexivity & perubahan rezim",
        "druckenmiller": "Siaga: likuiditas makro & tren MTF",
        "kovner": "Siaga: konfirmasi harga & stop teknikal",
        "lipschutz": "Siaga: sentimen aliran & R:R asimetris",
        "krieger": "Siaga (ABSTAIN): cari salah harga ekstrem",
        "marcus": "Siaga: cek keselarasan 3 pilar",
        "lien": "Siaga: kalender ekonomi & multi-TF",
    }
    raw_bubbles = live.get("bubbles") if isinstance(live.get("bubbles"), dict) else {}
    bubbles = {k: str(raw_bubbles.get(k) or v).replace("—", ":") for k, v in default_bubbles.items()}

    recent_lessons = [
        {
            "verdict": str(r["verdict"]),
            "boss_mood": str(r["boss_mood"]),
            "lesson": str(r["lesson"]).replace("—", ":"),
            "net_pnl": round(float(r["net_pnl"]), 2),
            "pips": round(float(r["pips"]), 1),
        }
        for r in lessons_rows
    ]
    stage = "HALTED" if halt_val else str(live.get("stage") or "PANTAU")
    headline = (
        f"HALT aktif: {halt_val}" if halt_val
        else str(live.get("headline") or "Menunggu runner office-watch mencatat candle M5 baru.").replace("—", ":")
    )

    last_m_raw = live.get("last_meeting")
    last_meeting = None
    if isinstance(last_m_raw, dict):
        last_meeting = {
            "bar_ts": last_m_raw.get("bar_ts"),
            "quant_action": last_m_raw.get("quant_action"),
            "raw_action": last_m_raw.get("raw_action"),
            "effective_action": last_m_raw.get("effective_action"),
            "risk_verdict": last_m_raw.get("risk_verdict"),
            "blocked_reason": str(last_m_raw.get("blocked_reason") or "").replace("—", ":") or None,
            "lessons_used": int(last_m_raw.get("lessons_used") or 0),
        }

    hb_raw = st.get_kv("office:heartbeat")
    hb = None
    if hb_raw:
        try:
            hb = json.loads(hb_raw)
        except Exception:
            hb = None
    hb_ts = float(hb["ts"]) if (isinstance(hb, dict) and hb.get("ts") is not None) else None
    age_s = max(0, int(now_utc.timestamp() - hb_ts)) if hb_ts is not None else None
    hb_wib = str(hb.get("time_wib") or "") if isinstance(hb, dict) else None
    runner_proc = _office_runner_status()
    if halt_val:
        runner_health = {
            "status": "HALTED",
            "label": "TERHENTI (HALT)",
            "detail": f"HALT aktif: {str(halt_val).replace('—', ':')}",
            "last_seen_wib": hb_wib,
            "age_seconds": age_s,
        }
    elif runner_proc["managed_running"] and (not isinstance(hb, dict) or hb_ts is None or (age_s is not None and age_s > 90)):
        runner_health = {
            "status": "STARTING",
            "label": "MEMULAI RUNNER",
            "detail": "Runner sedang mulai memantau M5 (tunggu beberapa detik)...",
            "last_seen_wib": hb_wib,
            "age_seconds": age_s,
        }
    elif not isinstance(hb, dict) or hb_ts is None:
        runner_health = {
            "status": "OFFLINE",
            "label": "RUNNER BELUM JALAN",
            "detail": "Belum ada detak dari runner. Jalankan desk.runner office-watch.",
            "last_seen_wib": None,
            "age_seconds": None,
        }
    elif hb.get("is_error"):
        runner_health = {
            "status": "ERROR",
            "label": "RUSAK / ERROR",
            "detail": str(hb.get("detail") or "Error saat cek data/posisi").replace("—", ":"),
            "last_seen_wib": hb_wib,
            "age_seconds": age_s,
        }
    elif age_s is not None and age_s > 90:
        runner_health = {
            "status": "STALE",
            "label": "RUNNER MATI / MACET",
            "detail": f"Tidak ada kabar {age_s} detik terakhir. Cek terminal runner.",
            "last_seen_wib": hb_wib,
            "age_seconds": age_s,
        }
    else:
        runner_health = {
            "status": "ONLINE",
            "label": "RUNNER AKTIF",
            "detail": f"Cek terakhir {age_s}d lalu ({hb.get('outcome')})",
            "last_seen_wib": hb_wib,
            "age_seconds": age_s,
        }

    log_raw = st.get_kv("office:activity_log")
    activity_log: list[dict] = []
    if log_raw:
        try:
            parsed_log = json.loads(log_raw)
            if isinstance(parsed_log, list):
                for item in parsed_log:
                    if not isinstance(item, dict):
                        continue
                    entry = {
                        "time_wib": str(item.get("time_wib") or ""),
                        "stage": str(item.get("stage") or ""),
                        "outcome": str(item.get("outcome") or ""),
                        "detail": str(item.get("detail") or "").replace("—", ":"),
                        "is_error": bool(item.get("is_error")),
                        "count": max(1, int(item.get("count") or 1)),
                    }
                    prev = activity_log[-1] if activity_log else None
                    if (
                        prev is not None
                        and prev["stage"] == entry["stage"]
                        and prev["outcome"] == entry["outcome"]
                        and prev["detail"] == entry["detail"]
                        and prev["is_error"] == entry["is_error"]
                    ):
                        prev["time_wib"] = entry["time_wib"] or prev["time_wib"]
                        prev["count"] += entry["count"]
                    else:
                        activity_log.append(entry)
                activity_log = activity_log[-8:]
        except Exception:
            activity_log = []

    pd_meta = {}
    if isinstance(last_m_raw, dict) and isinstance(last_m_raw.get("persona_debate"), dict):
        pd_meta = last_m_raw["persona_debate"]
    else:
        lat = st.latest_analysis(symbol)
        if isinstance(lat, dict) and isinstance(lat.get("persona_debate"), dict):
            pd_meta = lat["persona_debate"]
    council = None
    if pd_meta.get("council"):
        council = {
            "votes": [{
                "id": str(c.get("id") or ""), "name": str(c.get("name") or ""), "action": str(c.get("action") or "HOLD"),
                "weight": report_cards.get(c.get("id"), {}).get("weight", 1.0),
                "reason": str(c.get("rationale") or "").split(" -> ")[-1].replace("—", ":")[:300],
            } for c in pd_meta["council"]],
            "tally": last_m_raw.get("council_tally") if isinstance(last_m_raw, dict) else None,
        }
    legends = {
        "roster": agents.list_personas(),
        "mode": str(pd_meta.get("mode") or "duel"),
        "bull": pd_meta.get("bull_legend"),
        "bear": pd_meta.get("bear_legend"),
        "risk": pd_meta.get("risk_legend") or {"id": "ptj", "name": "Paul Tudor Jones", "style": "Defense First & 200-MA Filter"},
    }
    b_leg = pd_meta.get("bull_legend") or {}
    r_leg = pd_meta.get("bear_legend") or {}
    if b_leg.get("id") in bubbles and b_leg.get("id") not in raw_bubbles:
        bubbles[b_leg["id"]] = f"BULL aktif: {b_leg.get('style') or b_leg.get('name')}"
    if r_leg.get("id") in bubbles and r_leg.get("id") not in raw_bubbles:
        bubbles[r_leg["id"]] = f"BEAR aktif: {r_leg.get('style') or r_leg.get('name')}"
    for c_row in (pd_meta.get("council") or []):
        cid = c_row.get("id")
        if cid in bubbles and cid not in raw_bubbles:
            bubbles[cid] = f"Vote {c_row.get('action')}: {str(c_row.get('rationale') or '')[:120]}".replace("—", ":")

    raw_debate = live.get("debate_feed")
    debate_feed: list[dict] = []
    if isinstance(raw_debate, list):
        for item in raw_debate[:16]:
            if isinstance(item, dict) and item.get("text"):
                debate_feed.append({
                    "role": str(item.get("role") or "analis"),
                    "label": str(item.get("label") or item.get("role") or "Tim"),
                    "topic": str(item.get("topic") or "BUKA POSISI"),
                    "text": str(item.get("text") or "").replace("—", ":")[:220],
                })
    pelajar_broadcast = str(live.get("pelajar_broadcast") or "").replace("—", ":") or (
        f"Catatan terbaru Pelajar: {str(lessons_rows[0]['lesson']).replace('—', ':')[:160]}"
        if lessons_rows else "Pelajar siap mencatat hasil trade benar atau salah untuk tim."
    )

    outcome_labels = {
        "demo_order_sent": "Order DEMO dikirim",
        "demo_dry_run": "Simulasi DEMO",
        "demo_skipped": "Order dilewati",
        "demo_rejected": "Order ditolak",
        "signal_logged": "Catat sinyal saja",
        "halted": "Dihentikan HALT",
        "noop": "Tahan posisi (HOLD)",
    }
    meetings_archive: list[dict] = []
    for m in st.office_meetings(25):
        dj = {}
        if m.get("detail_json"):
            try:
                parsed = json.loads(m["detail_json"])
                if isinstance(parsed, dict):
                    dj = parsed
            except Exception:
                dj = {}
        ts_val = m.get("started_at") or m.get("finished_at")
        dt_wib = (
            datetime.fromtimestamp(float(ts_val), tz=timezone.utc).astimezone(WIB_TZ)
            if ts_val else now_wib
        )
        pd_m = dj.get("persona_debate") if isinstance(dj.get("persona_debate"), dict) else {}
        out_code = str(m.get("order_outcome") or "noop")
        meetings_archive.append({
            "id": int(m["id"]),
            "time_wib": dt_wib.strftime("%H:%M WIB"),
            "date_wib": dt_wib.strftime("%Y-%m-%d"),
            "bar_ts": str(m.get("bar_ts") or ""),
            "symbol": str(m.get("symbol") or symbol),
            "mode": str(m.get("mode") or mode),
            "quant_action": str(m.get("quant_action") or dj.get("quant_action") or "-"),
            "raw_action": str(dj.get("raw_action") or m.get("final_action") or "-"),
            "final_action": str(m.get("final_action") or "HOLD"),
            "outcome_label": outcome_labels.get(out_code, "Tahan posisi (HOLD)"),
            "blocked_reason": str(m.get("blocked_reason") or dj.get("blocked_reason") or "").replace("—", ":")[:180] or None,
            "risk_verdict": str(dj.get("risk_verdict") or ""),
            "risk_notes": str(dj.get("risk_notes") or "").replace("—", ":")[:220],
            "bull_name": str((pd_m.get("bull_legend") or {}).get("name") or "Bull"),
            "bear_name": str((pd_m.get("bear_legend") or {}).get("name") or "Bear"),
            "bull_summary": str(dj.get("bull_summary") or "").replace("—", ":")[:200],
            "bear_summary": str(dj.get("bear_summary") or "").replace("—", ":")[:200],
            "debate_summary": str(dj.get("debate_summary") or "").replace("—", ":")[:220],
            "lessons_used": int(dj.get("lessons_used") or 0),
            "votes": " · ".join(f"{c.get('name')} {c.get('action')}" for c in pd_m.get("council") or []),
        })

    return {
        "status": "ok",
        "brand": "HFM Desk",
        "account_label": "AKUN DEMO",
        "mode": mode,
        "symbol": symbol,
        "time_wib": now_wib.strftime("%H:%M:%S WIB"),
        "date_wib": today_wib,
        "mt5_online": mt5_online,
        "price": price,
        "bid": bid,
        "ask": ask,
        "spread_points": spread_pts,
        "candles_m15": candles_m15,
        "stage": stage,
        "headline": headline,
        "halt": halt_val,
        "has_runner_state": bool(live),
        "runner_health": runner_health,
        "runner_process": runner_proc,
        "activity_log": list(reversed(activity_log)),
        "runner_log": _tail_office_log(st, 15),
        "legends": legends,
        "pelajar": pelajar,
        "planner": planner,
        "cooldown_until_wib": live.get("cooldown_until_wib"),
        "loss_cooldown_until_wib": live.get("loss_cooldown_until_wib"),
        "daily_stats": daily_stats,
        "last_meeting": last_meeting,
        "last_evaluation": last_evaluation,
        "recent_lessons": recent_lessons,
        "learning": learning,
        "report_cards": report_cards,
        "council": council,
        "meetings_archive": meetings_archive,
        "debate_feed": debate_feed,
        "pelajar_broadcast": pelajar_broadcast,
        "bubbles": bubbles,
    }


def dispatch(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    body = body or {}
    try:
        if path == "/api/desk/state" and method == "GET":
            return 200, api_state()
        if path == "/api/desk/office-state" and method == "GET":
            return 200, api_office_state(body)
        if path == "/api/desk/office-runner/start" and method == "POST":
            res = api_office_runner_start(body)
            return (500 if res.get("status") == "error" else 200), res
        if path == "/api/desk/office-runner/stop" and method == "POST":
            return 200, api_office_runner_stop(body)
        if path == "/api/desk/live-tick" and method in ("GET", "POST"):
            return 200, api_live_tick(body)
        if path == "/api/desk/calendar" and method == "GET":
            return 200, api_trade_calendar(body)
        if path == "/api/desk/config" and method == "POST":
            _save_cfg(body)
            return 200, api_state()
        if path == "/api/desk/check-llm" and method == "POST":
            cfg, st = _cfg_and_store()
            prov = str(body.get("provider") or cfg["llm"].get("provider", "gemini")).strip()
            llm = make_llm(cfg, st, provider_override=prov if prov in LLM_PROVIDERS else None)
            r = llm("Reply with JSON only.", 'Return {"ok": true}.',
                    {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}, "quick")
            return 200, {"status": "ok", "provider": prov, "response": r, "calls_used": llm.calls}
        if path == "/api/desk/analyze" and method == "POST":
            return 200, api_analyze(body)
        if path == "/api/desk/backtest" and method == "POST":
            return 200, api_backtest(body)
        if path == "/api/desk/execute-demo" and method == "POST":
            return 200, api_execute_demo(body)
        if path == "/api/desk/tactical-sync" and method in ("GET", "POST"):
            return 200, api_tactical_sync(body)
        if path == "/api/desk/cancel-pending" and method == "POST":
            return 200, api_cancel_pending(body)
        if path == "/api/desk/auto-config-demo" and method == "POST":
            import MetaTrader5 as mt5
            if not mt5.initialize():
                raise ValueError("MT5 terminal gagal diinisialisasi")
            try:
                acc = mt5.account_info()
                term = mt5.terminal_info()
                if not acc or acc.trade_mode != 0:
                    raise ValueError("Akun MT5 bukan DEMO atau tidak aktif.")
                tick = mt5.symbol_info_tick("XAUUSD") or mt5.symbol_info_tick("EURUSD")
                now_utc = datetime.now(timezone.utc).timestamp()
                offset = round((tick.time - now_utc) / 3600.0) if tick and tick.time else 2.0
                term_path = "C:/Program Files/MetaTrader 5/terminal64.exe"
                if term and getattr(term, "path", None):
                    p = Path(term.path) / "terminal64.exe"
                    if p.exists():
                        term_path = p.as_posix()
                patch = {
                    "mode": "AUTO_DEMO",
                    "auto_demo_approved": True,
                    "risk": {
                        "max_spread_points": 80.0,
                        "max_quote_age_s": 60.0,
                        "deviation_points": 30.0,
                        "magic": 99001,
                    },
                    "broker": {
                        "expected_login": int(acc.login),
                        "expected_server": str(acc.server),
                        "terminal_path": term_path,
                        "server_utc_offset_hours": float(offset),
                    }
                }
                _save_cfg(patch)
                return 200, {"status": "ok", "state": api_state()}
            finally:
                mt5.shutdown()
        if path == "/api/desk/halt" and method == "POST":
            _, st = _cfg_and_store()
            st.halt_set(str(body.get("reason") or "manual halt via HTML UI"))
            return 200, api_state()
        if path == "/api/desk/resume" and method == "POST":
            _, st = _cfg_and_store()
            st.halt_clear()
            return 200, api_state()
        return 404, {"status": "error", "error": f"unknown endpoint {method} {path}"}
    except (AnalysisError, ConfigError, market.DataError, ValueError) as e:
        return 400, {"status": "error", "error": str(e)}
    except Exception as e:
        return 500, {"status": "error", "error": f"{type(e).__name__}: {e}"}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, content: bytes, ctype: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ("/", "/index.html"):
            html = HTML_PATH.read_bytes() if HTML_PATH.exists() else b"<h1>dashboard.html not found</h1>"
            return self._send(200, html, "text/html; charset=utf-8")
        if p == "/office":
            html = OFFICE_HTML_PATH.read_bytes() if OFFICE_HTML_PATH.exists() else b"<h1>office.html not found</h1>"
            return self._send(200, html, "text/html; charset=utf-8")
        if p == "/api/account":
            return self._send(200, json.dumps({"trade_mode": "DEMO (Standby)", "login": "-",
                                               "server": "HFM-Demo", "equity": 0.0, "balance": 0.0,
                                               "floating_pnl": 0.0, "currency": "USD"}).encode())
        if p == "/api/positions":
            return self._send(200, b"[]")
        code, payload = dispatch("GET", p, parse_qs(urlparse(self.path).query))
        self._send(code, json.dumps(payload, default=str).encode("utf-8"))

    def do_POST(self):
        p = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            body = {}
        code, payload = dispatch("POST", p, body)
        self._send(code, json.dumps(payload, default=str).encode("utf-8"))


def serve(host: str = "127.0.0.1", port: int = 5000) -> None:
    print(f"TradingAgents + Vibe-Trading HTML Control Center running at http://{host}:{port}")
    srv = ThreadingHTTPServer((host, port), _Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    serve()
