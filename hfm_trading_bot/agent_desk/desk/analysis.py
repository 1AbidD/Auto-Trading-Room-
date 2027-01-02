"""analyze(ticker, date): data -> desk -> validated decision, cached per (ticker, date, config)."""
from __future__ import annotations

import hashlib
import random
import re
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from . import local_onnx, market, tactics_rl
from .agents import InvalidOutput, run_desk, run_desk_quant
from .config import fingerprint, load_env
from .llm import BudgetExceeded, GeminiClient, LLMError, NineRouterClient, OllamaClient

SCHEMA_VERSION = 1
TICKER_RE = re.compile(r"^[A-Za-z0-9.=^_#-]{1,20}$")
STALE_DAYS = 4  # covers a normal weekend plus one holiday
LOOKAHEAD_WARNING = ("Historical date: the LLM may already 'know' what happened after this date, "
                     "so results can look better than real-time use. Not evidence of edge.")


class AnalysisError(ValueError):
    """Bad caller input (ticker/date). Distinct from a failed analysis result."""


def make_llm(cfg: dict, store, provider_override: str | None = None):
    env = load_env()
    prov = provider_override or cfg["llm"].get("provider", "gemini")
    if prov == "ollama":
        return OllamaClient(cfg["llm"], store)
    if prov == "9router":
        return NineRouterClient(env.get("NINEROUTER_API_KEY", ""), cfg["llm"], store)
    return GeminiClient(env.get("GEMINI_API_KEY", ""), cfg["llm"], store)


class Analyzer:
    def __init__(self, cfg: dict, store, llm_factory: Callable | None = None,
                 loader: Callable | None = None,
                 now: Callable[[], datetime] | None = None):
        self.cfg, self.store = cfg, store
        self._factory = llm_factory
        self._loader = loader or market.load_bars
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def _validate(self, ticker: str, day: str) -> date:
        if not isinstance(ticker, str) or not TICKER_RE.match(ticker):
            raise AnalysisError("invalid ticker")
        if self.cfg["analysis"]["restrict_to_watchlist"] and ticker not in self.cfg["watchlist"]:
            raise AnalysisError(f"ticker {ticker!r} is not in the watchlist")
        try:
            d = date.fromisoformat(day)
        except (TypeError, ValueError):
            raise AnalysisError("date must be ISO YYYY-MM-DD") from None
        if d > self._now().date():
            raise AnalysisError("date is in the future")
        return d

    def key(self, ticker: str, day: str, news: list[str] | None = None, engine: str = "llm",
            debate_mode: str = "duel", bull_persona: str = "auto", bear_persona: str = "auto",
            lessons: list[str] | None = None) -> str:
        nh = hashlib.sha256("\n".join(news or []).encode()).hexdigest()[:8]
        p_suffix = "" if (debate_mode == "duel" and bull_persona == "auto" and bear_persona == "auto") else f"|{debate_mode}|{bull_persona}|{bear_persona}"
        l_suffix = "" if not lessons else ("|l:" + hashlib.sha256("\n".join(lessons[:6]).encode()).hexdigest()[:8])
        return hashlib.sha256(f"{engine}|{ticker}|{day}|{fingerprint(self.cfg)}|{nh}{p_suffix}{l_suffix}".encode()).hexdigest()

    def analyze(self, ticker: str, day: str, news: list[str] | None = None, force: bool = False,
                engine: str = "llm", debate_mode: str = "duel",
                bull_persona: str = "auto", bear_persona: str = "auto",
                lessons: list[str] | None = None) -> dict:
        d = self._validate(ticker, day)
        key = self.key(ticker, day, news, engine=engine, debate_mode=debate_mode,
                       bull_persona=bull_persona, bear_persona=bear_persona, lessons=lessons)
        with self._lock(key):  # single-flight inside this process
            if not force:
                hit = self.store.get_analysis(key)
                if hit:
                    return {**hit, "cached": True}
            result = self._run(ticker, d, day, key, news, engine=engine,
                               debate_mode=debate_mode, bull_persona=bull_persona,
                               bear_persona=bear_persona, lessons=lessons)
            if result["status"] == "ok":
                self.store.put_analysis(key, ticker, day, result)
            return result

    def _run(self, ticker: str, d: date, day: str, key: str, news, engine: str = "llm",
             debate_mode: str = "duel", bull_persona: str = "auto", bear_persona: str = "auto",
             lessons: list[str] | None = None) -> dict:
        now = self._now()
        prov_override = engine if engine in ("gemini", "9router", "ollama") else None
        active_prov = ("local_onnx" if engine == "local_onnx" else
                       "quant_desk" if engine == "quant" else
                       (prov_override or self.cfg["llm"].get("provider", "gemini")))
        q_model = ("colab-onnx" if engine == "local_onnx" else
                   "deterministic-quant" if engine == "quant" else
                   self.cfg["llm"].get("ollama_model", "qwen35-latih:4b") if active_prov == "ollama" else
                   self.cfg["llm"]["quick_model"])
        d_model = ("colab-onnx" if engine == "local_onnx" else
                   "deterministic-quant" if engine == "quant" else
                   self.cfg["llm"].get("ollama_model", "qwen35-latih:4b") if active_prov == "ollama" else
                   self.cfg["llm"]["deep_model"])
        out = {
            "schema_version": SCHEMA_VERSION, "analysis_id": key[:16], "status": "failed",
            "ticker": ticker, "analysis_date": day, "data_as_of": None,
            "generated_at": now.isoformat(),
            "valid_until": (now + timedelta(hours=self.cfg["analysis"]["max_signal_age_hours"])).isoformat(),
            "action": None, "bull_summary": None, "bear_summary": None, "debate_summary": None,
            "risk_notes": None, "technical": None, "warnings": [], "error": None,
            "provider": active_prov,
            "quick_model": q_model,
            "deep_model": d_model,
            "config_hash": fingerprint(self.cfg),
            "cached": False, "llm_calls": 0 if engine in ("quant", "local_onnx") else None,
            "executable": False,  # executor decides, never the LLM
            "disclaimer": "Research output, not financial advice.",
        }
        if d < now.date():
            out["warnings"].append(LOOKAHEAD_WARNING)
        llm, before = None, 0
        try:
            bars = self._loader(self.cfg, ticker, d)
            snap = market.snapshot(bars)
            out["timeframe"] = (snap.get("timeframe") if self.cfg.get("_use_mt5") else None) or self.cfg.get("_timeframe") or "D1"
            if self.cfg.get("_use_mt5"):
                mtf = market.build_mtf_context(ticker, out["timeframe"])
                if mtf:
                    snap["mtf_context"] = mtf
                    out["mtf_context"] = mtf
            out["data_as_of"], out["technical"] = snap["last_bar"], snap
            if (d - date.fromisoformat(str(snap["last_bar"])[:10])).days > STALE_DAYS:
                out["warnings"].append(f"stale data: last bar {snap['last_bar']} is >{STALE_DAYS} days old")
            if engine == "quant":
                res = run_desk_quant(ticker, day, snap, news, lessons=lessons)
            elif engine == "local_onnx":
                res = local_onnx.run_desk_local_onnx(ticker, day, snap, bars, timeframe=out["timeframe"])
                if res.get("local_onnx"):
                    out["quick_model"] = res["local_onnx"]["model_file"]
                    out["deep_model"] = res["local_onnx"]["arch"]
            else:
                run_cfg = self.cfg
                if debate_mode == "council" and 0 < self.cfg["llm"]["max_calls_per_run"] < 16:
                    run_cfg = {**self.cfg, "llm": {**self.cfg["llm"], "max_calls_per_run": 16}}
                factory = self._factory or (lambda: make_llm(run_cfg, self.store, provider_override=prov_override))
                llm = factory()
                before = getattr(llm, "calls", 0)
                res = run_desk(llm, ticker, day, snap, news, self.cfg["llm"]["debate_rounds"],
                               debate_mode=debate_mode, bull_persona=bull_persona,
                               bear_persona=bear_persona, lessons=lessons)
            for k in ("action", "trader_action", "risk_verdict", "bull_summary", "bear_summary", "debate_summary", "risk_notes",
                      "risk_flags", "reports", "sentiment",
                      "research_plan", "trader_proposal", "risk_debate", "portfolio_decision",
                      "local_onnx", "persona_debate"):
                if k in res:
                    out[k] = res[k]
            try:
                tplan = tactics_rl.build_tactical_plan(
                    snap, out["action"] or "HOLD", out.get("reports"),
                    store=self.store, risk_cfg=self.cfg["risk"], now_utc=now,
                    explore=True, rng=random.Random(key),
                )
            except Exception as rl_err:
                tplan = None
                out["warnings"].append(f"tactics_rl unavailable: {type(rl_err).__name__}")
            out["tactical_plan"] = tplan
            if tplan and tplan.get("legs") and isinstance(out.get("trader_proposal"), dict):
                l0 = tplan["legs"][0]
                out["trader_proposal"].update(
                    entry_price=l0["entry_price"], stop_loss=l0["sl"], take_profit=l0["tp"],
                    sl_atr_mult=l0["sl_atr_mult"], tp_rr=l0["tp_rr"],
                    order_type=l0["order_type"], tactic=tplan["tactic"],
                )
            out["status"] = "ok"
        except InvalidOutput as e:
            out.update(status="invalid", action=None, error=f"invalid model output: {e}")
        except (BudgetExceeded, LLMError, market.DataError, RuntimeError) as e:
            out.update(status="failed", action=None, error=f"{type(e).__name__}: {e}")
        except Exception as e:  # unknown: report the type only, never raw text that could hold secrets
            out.update(status="failed", action=None, error=f"unexpected {type(e).__name__}")
        if llm is not None:
            out["llm_calls"] = getattr(llm, "calls", 0) - before
            out["tokens_used"] = getattr(llm, "tokens", None)  # cumulative for this client
        return out
