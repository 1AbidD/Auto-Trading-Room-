"""CLI: python -m desk.runner <command>. SIGNAL is the default; nothing here sends orders
unless `auto-run/watch --auto --live --i-confirm-demo-only` AND config AUTO_DEMO is approved."""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import backtest, market, news
from .analysis import TICKER_RE, Analyzer, AnalysisError, make_llm
from .config import ConfigError, auto_demo_blockers, load_config
from .store import Store

DISCLAIMER = "Research tool, not financial advice."


def utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def line(d: dict) -> str:
    if d["status"] != "ok":
        return f"{d['ticker']:<10} {d['status'].upper():<8} {d['error']}"
    c = " (cached)" if d["cached"] else ""
    return f"{d['ticker']:<10} {d['action']:<5} as_of={d['data_as_of']} calls={d['llm_calls']}{c}"


def write_report(cfg: dict, day: str, decisions: list[dict], extra: list[str] | None = None) -> Path:
    out = Path(cfg["_runtime"]) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    md = [f"# Daily desk report {day}", "", f"> {DISCLAIMER}", ""]
    for d in decisions:
        md += [f"## {d['ticker']}: {d['action'] or d['status'].upper()}", ""]
        if d["status"] != "ok":
            md += [f"Error: {d['error']}", ""]
            continue
        md += [f"- data as of: {d['data_as_of']} | models: {d['quick_model']} / {d['deep_model']}",
               f"- **Bull:** {d['bull_summary']}", f"- **Bear:** {d['bear_summary']}",
               f"- **Trader:** {d['debate_summary']}", f"- **Risk ({d['risk_verdict']}):** {d['risk_notes']}"]
        md += [f"- warning: {w}" for w in d["warnings"]] + [""]
    md += extra or []
    p = out / f"report_{day}.md"
    p.write_text("\n".join(md), encoding="utf-8")
    return p


def make_broker(cfg: dict):
    from .broker import MT5Broker  # lazy: SIGNAL mode must never import the order boundary
    import MetaTrader5 as mt5
    b = cfg["broker"]
    return MT5Broker(mt5, b["expected_login"], b["expected_server"], b["terminal_path"],
                     b["server_utc_offset_hours"])


def run_signals(cfg, store, analyzer, day: str) -> list[dict]:
    ds = []
    for t in cfg["watchlist"]:
        d = analyzer.analyze(t, day)
        print(line(d))
        ds.append(d)
    print("report:", write_report(cfg, day, ds))
    return ds


def run_auto(cfg, store, analyzer, day: str, live: bool, broker=None, symbol_map=None) -> list[dict]:
    from .executor import Executor, load_symbol_map
    if cfg["mode"] != "AUTO_DEMO":
        raise SystemExit("config mode is SIGNAL; set mode=AUTO_DEMO deliberately to use auto-run")
    blockers = auto_demo_blockers(cfg, live=live)
    if blockers:
        raise SystemExit("AUTO_DEMO blocked:\n- " + "\n- ".join(blockers))
    broker = broker or make_broker(cfg)
    try:
        broker.connect()
    except Exception as e:
        from .broker import NotDemoError
        if isinstance(e, NotDemoError):
            store.halt_set(f"connect refused: {e}")
        raise SystemExit(f"broker connect failed: {e}")
    results = []
    try:
        ex = Executor(cfg, store, broker, symbol_map if symbol_map is not None else load_symbol_map(),
                      dry_run=not live)
        ds = []
        for t in cfg["watchlist"]:
            d = analyzer.analyze(t, day)
            ds.append(d)
            r = ex.handle(d) if d["status"] == "ok" else {"outcome": "skipped", "reasons": [d["error"]]}
            print(line(d), "->", r["outcome"], "; ".join(r.get("reasons", [])))
            results.append(r)
            if r["outcome"] == "halted":
                break
        for r in ex.manage():
            print("manage ->", r["outcome"], "; ".join(r.get("reasons", [])))
            results.append(r)
        try:
            from . import tactics_rl
            tactics_rl.sync_closed_deals(broker.mt5, cfg, store)
        except Exception:
            pass  # RL sync must never disrupt runner execution
        print("report:", write_report(cfg, day, ds, [f"Mode: AUTO_DEMO {'LIVE' if live else 'DRY-RUN'}"]))
    finally:
        broker.shutdown()
    return results


def is_due(now_local: datetime, run_at: str, last_done: str | None) -> bool:
    hh, mm = (int(x) for x in run_at.split(":"))
    return last_done != now_local.date().isoformat() and (now_local.hour, now_local.minute) >= (hh, mm)


def watch(cfg, store, analyzer, auto: bool, live: bool, max_iterations=None, sleep=time.sleep):
    mode = "auto" if auto else "signal"
    n = 0
    while max_iterations is None or n < max_iterations:
        n += 1
        if auto and store.halt_reason():
            print("HALT active, auto watch stops:", store.halt_reason())
            return
        now = datetime.now().astimezone()
        key = f"watch:{mode}"
        if is_due(now, cfg["scheduler"]["run_at_local"], store.get_kv(key)):
            store.set_kv(key, now.date().isoformat())  # mark first: a crash must not loop-spend the LLM budget
            run_auto(cfg, store, analyzer, utc_today(), live) if auto else run_signals(cfg, store, analyzer, utc_today())
        sleep(cfg["scheduler"]["poll_seconds"])


def _parse_params(items: list[str]) -> dict:
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        out[k] = float(v) if "." in v else int(v)
    return out


def cmd_backtest(cfg, a) -> None:
    end = date.fromisoformat(a.end)
    start = date.fromisoformat(a.start)
    if start >= end:
        raise SystemExit("start must be before end")
    if a.signals_csv:
        sigs, llm = backtest.signals_from_csv(a.signals_csv), True
    else:
        sigs, llm = None, False
    tickers = list(sigs) if sigs else [a.ticker]
    bars = {}
    for t in tickers:
        if not TICKER_RE.match(t):
            raise SystemExit(f"invalid ticker {t!r}")
        bars[t] = market.load_bars(cfg, t, end, start)
    if sigs is None:
        fn = backtest.STRATEGIES[a.strategy]
        sigs = {t: fn(b, **_parse_params(a.param)) for t, b in bars.items()}
    res = backtest.run_backtest(bars, sigs, a.fee_bps, a.slippage_bps)
    title = f"Backtest {'LLM signals CSV' if llm else a.strategy} {a.start}..{a.end}"
    md = backtest.format_report(res, title, llm_signals=llm)
    out = Path(cfg["_runtime"]) / "reports"
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"backtest_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    p.write_text(md, encoding="utf-8")
    print(md, "\n\nsaved:", p)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="desk", description=DISCLAIMER)
    ap.add_argument("--config", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("check-llm")
    sub.add_parser("news-log", help="save new headlines and calendar events with their times")
    p = sub.add_parser("analyze"); p.add_argument("ticker"); p.add_argument("--date", default=None)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("signal-run"); p.add_argument("--date", default=None)
    for name in ("auto-run", "watch"):
        p = sub.add_parser(name)
        if name == "watch":
            p.add_argument("--auto", action="store_true")
        p.add_argument("--live", action="store_true", help="send orders to the DEMO account (default: dry-run)")
        p.add_argument("--i-confirm-demo-only", action="store_true")
    p = sub.add_parser("backtest")
    p.add_argument("--ticker"); p.add_argument("--strategy", choices=list(backtest.STRATEGIES), default="sma_cross")
    p.add_argument("--param", action="append", default=[], help="k=v, e.g. fast=10")
    p.add_argument("--signals-csv"); p.add_argument("--start", required=True); p.add_argument("--end", required=True)
    p.add_argument("--fee-bps", type=float, default=1.0); p.add_argument("--slippage-bps", type=float, default=2.0)
    p = sub.add_parser("export-signals"); p.add_argument("ticker"); p.add_argument("--dates", required=True)
    p.add_argument("--out", required=True); p.add_argument("--max-dates", type=int, default=5)
    p = sub.add_parser("halt"); p.add_argument("reason", nargs="?", default="manual halt")
    sub.add_parser("resume")
    p = sub.add_parser("office-step"); p.add_argument("--symbol", default="XAUUSD")
    p.add_argument("--allow-auto-demo", action="store_true", help="route BUY/SELL through guarded DEMO Executor")
    p = sub.add_parser("office-watch"); p.add_argument("--symbol", default="XAUUSD")
    p.add_argument("--poll-seconds", type=int, default=15)
    p.add_argument("--allow-auto-demo", action="store_true", help="route BUY/SELL through guarded DEMO Executor")
    a = ap.parse_args(argv)

    try:
        cfg = load_config(a.config)
    except (ConfigError, json.JSONDecodeError) as e:
        print("config error:", e, file=sys.stderr)
        return 2
    store = Store(cfg["_runtime"])
    analyzer = Analyzer(cfg, store)

    try:
        if a.cmd == "status":
            print(json.dumps({"mode": cfg["mode"], "halt": store.halt_reason(),
                              "llm_calls_today": store.llm_calls(utc_today()),
                              "auto_blockers": auto_demo_blockers(cfg),
                              "news_log": store.news_status(),
                              "recent_intents": store.intents(5)}, indent=2, default=str))
        elif a.cmd == "news-log":
            res = news.record(store)
            print(json.dumps({**res, **store.news_status()}))
            return 1 if len(res["failed"]) > len(news.FEEDS) else 0
        elif a.cmd == "check-llm":
            llm = make_llm(cfg, store)
            schema = {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}
            r = llm("Reply with JSON only.", 'Return {"ok": true}.', schema, "quick")
            print("LLM OK:", r, "| calls used:", llm.calls)
        elif a.cmd == "analyze":
            d = analyzer.analyze(a.ticker, a.date or utc_today(), force=a.force)
            print(json.dumps(d, indent=2, ensure_ascii=False))
        elif a.cmd == "signal-run":
            run_signals(cfg, store, analyzer, a.date or utc_today())
        elif a.cmd in ("auto-run", "watch"):
            auto = a.cmd == "auto-run" or a.auto
            if a.live and not (auto and a.i_confirm_demo_only):
                raise SystemExit("--live needs --auto (for watch) and --i-confirm-demo-only")
            if a.cmd == "auto-run":
                run_auto(cfg, store, analyzer, utc_today(), a.live)
            else:
                watch(cfg, store, analyzer, auto, a.live)
        elif a.cmd == "backtest":
            if not a.signals_csv and not a.ticker:
                raise SystemExit("give --ticker or --signals-csv")
            cmd_backtest(cfg, a)
        elif a.cmd == "export-signals":
            print(json.dumps(backtest.export_signals(analyzer, a.ticker, a.dates.split(","), a.out, a.max_dates), indent=2))
        elif a.cmd == "halt":
            store.halt_set(a.reason)
            print("HALT set. No further orders will be sent.")
        elif a.cmd == "resume":
            store.halt_clear()
            print("HALT cleared. Auto mode still needs a new explicit --live --i-confirm-demo-only start.")
        elif a.cmd in ("office-step", "office-watch"):
            from .office_workflow import OfficeWorkflow
            broker_inst = None
            wf_kwargs: dict = {"symbol": a.symbol, "allow_auto_demo": False}
            if a.allow_auto_demo:
                blockers = auto_demo_blockers(cfg, live=True)
                if cfg.get("mode") != "AUTO_DEMO" or blockers:
                    why = "mode bukan AUTO_DEMO" if cfg.get("mode") != "AUTO_DEMO" else "; ".join(blockers)
                    print(f"[AUTO_DEMO BLOCKED] Tetap jalan SIGNAL-only: {why}", flush=True)
                else:
                    import MetaTrader5 as mt5
                    from . import tactics_rl
                    from .broker import MT5Broker
                    from .executor import Executor, load_symbol_map
                    b = cfg["broker"]
                    broker_inst = MT5Broker(
                        mt5, b["expected_login"], b["expected_server"],
                        b["terminal_path"], b["server_utc_offset_hours"],
                    )
                    broker_inst.connect()
                    ex = Executor(cfg, store, broker_inst, load_symbol_map(), dry_run=False)
                    magic = int(cfg["risk"]["magic"])
                    offset_s = float(b["server_utc_offset_hours"]) * 3600.0

                    def _read_closed_deals() -> list[dict]:
                        now_d = datetime.now(timezone.utc)
                        raw = list(mt5.history_deals_get(now_d - timedelta(days=1), now_d + timedelta(hours=4)) or [])
                        entries = {int(getattr(d, "position_id", 0)): d for d in raw if int(getattr(d, "entry", -1)) == 0}
                        out_rows: list[dict] = []
                        for d in raw:
                            if int(getattr(d, "entry", -1)) != 1 or int(getattr(d, "magic", -1)) != magic:
                                continue
                            pid = int(getattr(d, "position_id", 0))
                            ent = entries.get(pid)
                            direction = ("BUY" if int(getattr(ent, "type", 0)) == 0 else "SELL") if ent else (
                                "SELL" if int(getattr(d, "type", 0)) == 0 else "BUY"
                            )
                            out_rows.append({
                                "deal_ticket": int(getattr(d, "ticket", 0)),
                                "position_id": pid,
                                "symbol": str(getattr(d, "symbol", a.symbol)),
                                "direction": direction,
                                "open_price": float(getattr(ent, "price", 0.0) or 0.0) if ent else None,
                                "close_price": float(getattr(d, "price", 0.0) or 0.0),
                                "profit": float(getattr(d, "profit", 0.0) or 0.0),
                                "swap": float(getattr(d, "swap", 0.0) or 0.0),
                                "commission": float(getattr(d, "commission", 0.0) or 0.0),
                                "fee": float(getattr(d, "fee", 0.0) or 0.0),
                                "comment": str(getattr(d, "comment", "") or ""),
                                "closed_at": float(getattr(d, "time", time.time())) - offset_s,
                            })
                        return out_rows

                    wf_kwargs.update({
                        "allow_auto_demo": True,
                        "executor": ex,
                        "positions_reader": broker_inst.positions,
                        "pending_orders_reader": broker_inst.pending_orders,
                        "closed_deals_reader": _read_closed_deals,
                        "mt5_rl_sync": lambda: tactics_rl.sync_closed_deals(mt5, cfg, store),
                    })
            wf = OfficeWorkflow(cfg, store, **wf_kwargs)
            mode_lbl = "AUTO_DEMO" if wf_kwargs["allow_auto_demo"] else "SIGNAL-only"
            try:
                if a.cmd == "office-step":
                    print(json.dumps(wf.step(), indent=2, ensure_ascii=False, default=str))
                else:
                    import traceback
                    print(f"HFM Desk Ruangan AI ({mode_lbl}) watching {a.symbol} every {a.poll_seconds}s...", flush=True)
                    while True:
                        try:
                            res = wf.step()
                            print(f"[{res.get('stage')}] {res.get('outcome')} {res.get('action') or ''} {res.get('blocked_reason') or res.get('reason') or ''}".strip(), flush=True)
                        except Exception as e:
                            msg = f"{type(e).__name__}: {e}"
                            print(f"[ERROR] {msg}", flush=True)
                            traceback.print_exc()
                            sys.stderr.flush()
                            try:
                                wf._record_heartbeat(datetime.now(timezone.utc), "PANTAU", "exception", msg, is_error=True)
                            except Exception:
                                pass
                        time.sleep(max(5, int(a.poll_seconds)))
            finally:
                if broker_inst is not None:
                    broker_inst.shutdown()
    except AnalysisError as e:
        print("input error:", e, file=sys.stderr)
        return 2
    except (market.DataError, backtest.__dict__.get("ValueError", ValueError)) as e:
        print("error:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
