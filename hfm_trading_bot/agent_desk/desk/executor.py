"""Deterministic DEMO executor: turns a validated daily decision into at most one guarded order.

The LLM only supplies BUY/HOLD/SELL. Everything else (eligibility, sizing, SL/TP, limits,
halt) is code driven by config. BUY opens a long and SELL opens a short, each only if every
guard passes; a decision the risk manager vetoed never executes.
Any doubt (read error, unknown order state, identity change, loss limit) -> HALT latch.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .broker import BrokerError, NotDemoError
from .config import ROOT, auto_demo_blockers


def load_symbol_map(path: str | Path | None = None) -> dict:
    p = Path(path) if path else ROOT / "symbol_map.json"
    if not p.exists():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    for t, e in raw.items():
        if not isinstance(e, dict) or not {"hfm_symbol", "verified", "auto_eligible"} <= set(e):
            raise ValueError(f"symbol_map[{t!r}] needs hfm_symbol, verified, auto_eligible")
    return raw


def size_volume(equity: float, risk_pct: float, stop_dist: float, spec: dict, lot_cap: float) -> float | None:
    """Lots so that a stop-out loses <= risk_pct of equity. Floors to step; None if even the
    minimum lot exceeds the budget or the cap (we never round UP past risk)."""
    if min(equity, stop_dist, spec["tick_size"], spec["tick_value_loss"], spec["volume_step"]) <= 0:
        return None
    loss_per_lot = stop_dist / spec["tick_size"] * spec["tick_value_loss"]
    raw = equity * risk_pct / 100 / loss_per_lot
    step = spec["volume_step"]
    vol = math.floor(min(raw, lot_cap, spec["volume_max"]) / step + 1e-9) * step
    vol = round(vol, 8)
    return vol if vol >= spec["volume_min"] else None


def _actual_risk_amt(entry: float, sl: float, vol: float, spec: dict, fallback: float) -> float:
    """Actual stop-out risk in account currency so RL reward uses real R-multiples."""
    dist = abs(entry - sl)
    ts = float(spec.get("tick_size") or 0.0)
    tvl = float(spec.get("tick_value_loss") or 0.0)
    if ts > 0 and tvl > 0 and dist > 0 and vol > 0:
        return max(0.01, (dist / ts) * tvl * vol)
    return max(0.01, float(fallback))


def _q(price: float, spec: dict) -> float:
    ts = spec["tick_size"]
    return round(round(price / ts) * ts, spec["digits"])


class Executor:
    def __init__(self, cfg: dict, store, broker, symbol_map: dict, dry_run: bool = True,
                 now: Callable[[], datetime] | None = None):
        self.cfg, self.store, self.broker, self.map = cfg, store, broker, symbol_map
        self.dry_run = dry_run
        self._now = now or (lambda: datetime.now(timezone.utc))
        self.r = cfg["risk"]

    # ---- helpers --------------------------------------------------------------------------
    def _out(self, outcome: str, *reasons: str, **extra) -> dict:
        return {"outcome": outcome, "reasons": list(reasons), **extra}

    def _uk(self, key: str) -> str:
        return "dry|" + key if self.dry_run else key  # dry-run records must never block a real order

    def _halt(self, reason: str) -> dict:
        self.store.halt_set(reason)
        return self._out("halted", reason)

    def preflight(self) -> tuple[dict | None, dict | None]:
        """(account, None) when safe to trade, else (None, outcome)."""
        why = self.store.halt_reason()
        if why:
            return None, self._out("skipped", f"halted: {why}")
        if self.cfg["mode"] != "AUTO_DEMO":
            return None, self._out("skipped", "mode is not AUTO_DEMO")
        blockers = auto_demo_blockers(self.cfg, live=not self.dry_run)
        if blockers:
            return None, self._out("skipped", *blockers)
        try:
            acct = self.broker.verify()
        except NotDemoError as e:
            return None, self._halt(f"account verification failed: {e}")
        except BrokerError as e:
            return None, self._out("skipped", f"broker unavailable: {e}")
        if self.store.unresolved_intents():
            return None, self._halt("unresolved order intent (SUBMITTING/UNKNOWN): reconcile in the "
                                    "terminal, then `resume`")
        day = self._now().date().isoformat()
        base = self.store.baseline(acct["id"], day, acct["equity"], acct["currency"])
        loss = (base - acct["equity"]) / base * 100 if base > 0 else 100.0
        if loss >= self.r["max_daily_loss_pct"]:
            return None, self._halt(f"daily loss limit hit: {loss:.2f}% >= {self.r['max_daily_loss_pct']}%")
        return acct, None

    def _eligible(self, d: dict) -> tuple[dict | None, str | None]:
        if d.get("status") != "ok" or d.get("action") not in ("BUY", "HOLD", "SELL"):
            return None, "decision is not a valid ok analysis"
        if d.get("risk_verdict") == "downgrade_to_hold":
            return None, "veto: risk manager downgraded this decision to HOLD"
        now = self._now()
        if d["analysis_date"] != now.date().isoformat():
            return None, "decision is not for today (stale/cached historical signals never execute)"
        if now > datetime.fromisoformat(d["valid_until"]):
            return None, "decision expired"
        if any("stale data" in w for w in d.get("warnings", [])):
            return None, "decision was made on stale data"
        m = self.map.get(d["ticker"])
        if not m or not m.get("hfm_symbol") or not m["verified"] or not m["auto_eligible"]:
            return None, f"no verified auto-eligible symbol mapping for {d['ticker']}"
        return m, None

    # ---- main entry -----------------------------------------------------------------------
    def handle(self, d: dict, override_tactic: str | None = None) -> dict:
        m, why = self._eligible(d)
        if why:
            return self._out("skipped", why)
        acct, stop = self.preflight()
        if stop:
            return stop
        symbol = m["hfm_symbol"]
        has_tactical = ("tactical_plan" in d) or bool(override_tactic)
        if not has_tactical:
            if d["action"] == "HOLD":
                return self._out("noop", "HOLD")
            try:
                return self._open(d, symbol, acct, d["action"])
            except NotDemoError as e:
                return self._halt(f"account verification failed before write: {e}")
            except BrokerError as e:
                return self._out("skipped", f"broker read failed (fail-closed): {e}")

        from . import tactics_rl
        try:
            tick = self.broker.tick(symbol)
            live_snap = {**d["technical"], "bid": tick["bid"], "ask": tick["ask"], "close": (tick["bid"] + tick["ask"]) / 2}
            plan = tactics_rl.build_tactical_plan(
                live_snap, d["action"], d.get("reports"), self.store, self.r, now_utc=self._now(),
                # The tactic the meeting chose, or the bandit would learn from a plan nobody discussed.
                override_tactic=override_tactic or (d.get("tactical_plan") or {}).get("tactic"),
            )
            if not override_tactic and plan["recommended_tactic"] == "WAIT_BAD_TIMING":
                return self._out("skipped", f"Tunda Entry ({plan['session_label']}): {plan['regime_reason']}.", tactical_plan=plan)
            if plan["timing_verdict"] == "SKIP_BAD_TIMING" or not plan["legs"]:
                return self._out("skipped", plan["headline"], tactical_plan=plan)
            if plan["tactic"] in ("MARKET_SWING_RUNNER", "MARKET_RANGE_SCALP"):
                leg = plan["legs"][0]
                res = self._open(d, symbol, acct, leg["side"],
                                 sl_mult=leg["sl_atr_mult"], tp_rr=leg["tp_rr"],
                                 tactic=plan["tactic"], ctx=plan["context_key"])
            else:
                res = self._place_pending_plan(d, symbol, acct, plan)
            res.setdefault("tactical_plan", plan)
            return res
        except NotDemoError as e:
            return self._halt(f"account verification failed before write: {e}")
        except BrokerError as e:
            return self._out("skipped", f"broker read failed (fail-closed): {e}")

    def reconcile_oco(self) -> list[dict]:
        """Auto-cancel sibling OCO pending orders when one leg triggers, and remove expired pending orders."""
        active = self.store.active_oco_legs()
        acct, stop = self.preflight()
        if stop:
            return [stop] if active else []
        events: list[dict] = []
        now_ts = self._now().timestamp()
        pos = [p for p in self.broker.positions() if p["magic"] == self.r["magic"]]
        pos_syms = {p["symbol"] for p in pos}
        pend_map = {o["ticket"]: o for o in self.broker.pending_orders() if o["magic"] == self.r["magic"]}
        if not active and not any(o["symbol"] in pos_syms for o in pend_map.values()):
            return []

        by_grp: dict[str, list[dict]] = {}
        for leg in active:
            by_grp.setdefault(leg["grp"], []).append(leg)

        cancelled_tickets: set[int] = set()
        for grp, legs in by_grp.items():
            grp_filled = (
                any(grp in str(p.get("comment", "")) for p in pos)
                or any(lg["symbol"] in pos_syms for lg in legs)
            )
            for lg in legs:
                tkt = lg["ticket"]
                if tkt not in pend_map:
                    new_st = "FILLED" if grp_filled else "CLOSED"
                    self.store.set_oco_leg_state(grp, tkt, new_st)
                    events.append({"grp": grp, "ticket": tkt, "symbol": lg.get("symbol"), "side": lg.get("side"), "event": new_st.lower()})
                elif grp_filled:
                    res = {"state": "DRYRUN"} if self.dry_run else self.broker.cancel_order(tkt)
                    if res["state"] in ("CONFIRMED", "DRYRUN"):
                        self.store.set_oco_leg_state(grp, tkt, "OCO_CANCELLED")
                        cancelled_tickets.add(tkt)
                        events.append({"grp": grp, "ticket": tkt, "symbol": lg.get("symbol"), "side": lg.get("side"), "event": "oco_cancelled"})
                elif now_ts >= float(lg["expires_ts"]):
                    res = {"state": "DRYRUN"} if self.dry_run else self.broker.cancel_order(tkt)
                    if res["state"] in ("CONFIRMED", "DRYRUN"):
                        self.store.set_oco_leg_state(grp, tkt, "EXPIRED")
                        cancelled_tickets.add(tkt)
                        events.append({"grp": grp, "ticket": tkt, "symbol": lg.get("symbol"), "side": lg.get("side"), "event": "expired_cancelled"})

        # Symbol-level guard: if our desk has an open position on a symbol, cancel any lingering pending order on that symbol
        for tkt, o in pend_map.items():
            if tkt in cancelled_tickets or o["symbol"] not in pos_syms:
                continue
            res = {"state": "DRYRUN"} if self.dry_run else self.broker.cancel_order(tkt)
            if res["state"] in ("CONFIRMED", "DRYRUN"):
                self.store.cancel_oco_by_ticket(tkt)
                events.append({"grp": "symbol_guard", "ticket": tkt, "symbol": o["symbol"], "side": o.get("order_type", ""), "event": "oco_cancelled"})
        return events

    def manage(self) -> list[dict]:
        """No-LLM maintenance: OCO sibling auto-cancel, pending expiry, and max_holding_days exit."""
        acct, stop = self.preflight()
        if stop:
            return [stop]
        out = []
        try:
            out.extend(self.reconcile_oco())
            now_ts = self._now().timestamp()
            for p in self.broker.positions():
                if p["magic"] == self.r["magic"] and \
                        (now_ts - p["utc_ts"]) / 86400 >= self.r["max_holding_days"]:
                    out.append(self._close_one(p, acct, "TIMEEXIT"))
        except NotDemoError as e:
            out.append(self._halt(f"account verification failed before write: {e}"))
        except BrokerError as e:
            out.append(self._out("skipped", f"broker read failed (fail-closed): {e}"))
        return out

    # ---- BUY / SELL (Two-Way Market + Dynamic Swing SL/TP) --------------------------------
    def _open(self, d: dict, symbol: str, acct: dict, side: str,
              sl_mult: float | None = None, tp_rr: float | None = None,
              tactic: str = "MARKET", ctx: str = "default") -> dict:
        r, day = self.r, self._now().date().isoformat()
        is_buy = (side == "BUY")
        pos = self.broker.positions()
        if any(p["symbol"] == symbol and p["magic"] == r["magic"] and p["is_long"] == is_buy for p in pos):
            return self._out("noop", f"already {'long' if is_buy else 'short'} (no pyramiding)")

        # Close opposite desk position on the same symbol before flipping direction
        opp = [p for p in pos if p["symbol"] == symbol and p["magic"] == r["magic"] and p["is_long"] != is_buy]
        for p in opp:
            cr = self._close_one(p, acct, "CLOSE_OPP")
            if cr.get("outcome") in ("halted", "rejected", "skipped"):
                return cr
        if opp and not self.dry_run:
            pos = self.broker.positions()
        elif opp and self.dry_run:
            pos = [p for p in pos if p not in opp]

        if len(pos) >= r["max_positions_account"]:
            return self._out("skipped", f"account position cap reached ({len(pos)})")
        if sum(p["symbol"] == symbol for p in pos) >= r["max_positions_per_symbol"]:
            return self._out("skipped", "per-symbol position cap reached")
        if self.store.entries_today(acct["id"], day) >= r["max_entries_per_day"]:
            return self._out("skipped", "daily entry cap reached")

        spec, tick = self.broker.symbol_spec(symbol), self.broker.tick(symbol)
        if not spec["trade_allowed"]:
            return self._out("skipped", "symbol trading is not fully enabled right now")
        if tick["ask"] <= 0 or tick["bid"] <= 0 or tick["ask"] < tick["bid"]:
            return self._out("skipped", "invalid quote")
        age = self._now().timestamp() - tick["utc_ts"]
        if age > r["max_quote_age_s"] or age < -5:
            return self._out("skipped", f"quote age {age:.0f}s outside limit (stale or clock offset wrong)")
        spread = (tick["ask"] - tick["bid"]) / spec["point"]
        if spread > r["max_spread_points"]:
            return self._out("skipped", f"spread {spread:.1f} pts > {r['max_spread_points']}")

        t = d["technical"]
        eff_sl_mult = float(sl_mult if sl_mult is not None else r["sl_atr_mult"])
        eff_tp_rr = float(tp_rr if tp_rr is not None else r["tp_rr"])
        entry = tick["ask"] if is_buy else tick["bid"]
        stop_dist = entry * (t["atr14"] / t["close"]) * eff_sl_mult  # ATR% so proxy price levels don't matter
        if stop_dist < (spec["stops_level"] * spec["point"] + (tick["ask"] - tick["bid"])):
            return self._out("skipped", "stop distance below broker minimum stops level + spread")
        if is_buy:
            sl, tp = _q(entry - stop_dist, spec), _q(entry + stop_dist * eff_tp_rr, spec)
            if sl <= 0 or sl >= entry:
                return self._out("skipped", "invalid stop-loss")
        else:
            sl, tp = _q(entry + stop_dist, spec), _q(entry - stop_dist * eff_tp_rr, spec)
            if tp <= 0 or sl <= entry:
                return self._out("skipped", "invalid stop-loss or take-profit")
        vol = size_volume(acct["equity"], r["max_risk_per_trade_pct"], abs(entry - sl), spec, r["lot_cap"])
        if vol is None:
            return self._out("skipped", "minimum lot exceeds risk budget or lot cap (not rounded up)")

        req = {"symbol": symbol, "side": side, "tactic": tactic, "volume": vol, "price": entry, "sl": sl, "tp": tp}
        ukey_raw = (f"{acct['id']}|{symbol}|{day}|{side}" if r["max_entries_per_day"] <= 1
                    else f"{acct['id']}|{symbol}|{day}|{side}|{d['analysis_id'][:16]}")
        iid = self.store.create_intent(self._uk(ukey_raw), acct["id"], symbol, day, side)
        if iid is None:
            return self._out("skipped", "order intent untuk analisis/hari ini sudah ada (tidak dikirim ulang)")
        if self.dry_run:
            self.store.set_intent(iid, "DRYRUN", detail=json.dumps(req))
            return self._out("dry_run", "no order sent", request=req)
        self.store.set_intent(iid, "SUBMITTING", detail=json.dumps(req))
        short_tac = tactic[:8].lower()
        try:
            fn = self.broker.buy if is_buy else self.broker.sell
            res = fn(symbol, vol, sl, tp, r["deviation_points"], r["magic"],
                     f"dsk {short_tac} {d['analysis_id'][:6]}", spec, entry)
        except NotDemoError as e:
            self.store.set_intent(iid, "REJECTED", detail=f"not demo: {e}")  # raised before sending
            raise
        except Exception as e:  # unknown whether the order left the process: treat as UNKNOWN
            self.store.set_intent(iid, "UNKNOWN", detail=f"exception {type(e).__name__}")
            return self._halt("order state unknown after exception")
        self.store.set_intent(iid, res["state"], ticket=res["ticket"], detail=res["detail"])
        if res["state"] == "CONFIRMED" and res["ticket"]:
            budget_risk = acct["equity"] * (r["max_risk_per_trade_pct"] / 100.0)
            risk_amt = _actual_risk_amt(entry, sl, vol, spec, budget_risk)
            tactic_name = tactic if tactic != "MARKET" else "MARKET_SWING_RUNNER"
            self.store.add_oco_leg(f"mkt{d['analysis_id'][:6]}", res["ticket"], symbol, side, tactic_name, ctx, risk_amt, self._now().timestamp() + 86400)
            self.store.set_oco_leg_state(f"mkt{d['analysis_id'][:6]}", res["ticket"], "FILLED")
        if res["state"] == "UNKNOWN":
            return self._halt("order state UNKNOWN: check the terminal, then `resume`")
        return self._out("sent" if res["state"] == "CONFIRMED" else "rejected", res["detail"], request=req,
                         tickets=[res["ticket"]] if res["ticket"] else [])

    def _place_pending_plan(self, d: dict, symbol: str, acct: dict, plan: dict) -> dict:
        r, day = self.r, self._now().date().isoformat()
        pos = self.broker.positions()
        if len(pos) >= r["max_positions_account"]:
            return self._out("skipped", f"account position cap reached ({len(pos)})")
        if sum(p["symbol"] == symbol for p in pos) >= r["max_positions_per_symbol"]:
            return self._out("skipped", "per-symbol position cap reached")
        if self.store.entries_today(acct["id"], day) >= r["max_entries_per_day"]:
            return self._out("skipped", "daily entry cap reached")

        spec, tick = self.broker.symbol_spec(symbol), self.broker.tick(symbol)
        if not spec["trade_allowed"]:
            return self._out("skipped", "symbol trading is not fully enabled right now")
        age = self._now().timestamp() - tick["utc_ts"]
        if age > r["max_quote_age_s"] or age < -5:
            return self._out("skipped", f"quote age {age:.0f}s outside limit")
        spread = (tick["ask"] - tick["bid"]) / spec["point"]
        if spread > r["max_spread_points"]:
            return self._out("skipped", f"spread {spread:.1f} pts > {r['max_spread_points']}")

        min_dist = spec["stops_level"] * spec["point"] + (tick["ask"] - tick["bid"])
        prepared: list[dict] = []
        for leg in plan["legs"]:
            ep = _q(leg["entry_price"], spec)
            sl = _q(leg["sl"], spec)
            tp = _q(leg["tp"], spec)
            kind = leg["order_type"]
            if kind in ("BUY_LIMIT", "SELL_STOP") and ep >= tick["bid"] - min_dist:
                ep = _q(tick["bid"] - min_dist * 1.1, spec)
            elif kind in ("SELL_LIMIT", "BUY_STOP") and ep <= tick["ask"] + min_dist:
                ep = _q(tick["ask"] + min_dist * 1.1, spec)
            sl_d = abs(ep - sl)
            if sl_d < min_dist:
                sl_d = min_dist * 1.2
            rr = float(leg.get("tp_rr") or 2.2)
            if leg["side"] == "BUY":
                sl, tp = _q(ep - sl_d, spec), _q(ep + sl_d * rr, spec)
            else:
                sl, tp = _q(ep + sl_d, spec), _q(ep - sl_d * rr, spec)
            vol = size_volume(acct["equity"], r["max_risk_per_trade_pct"], abs(ep - sl), spec, r["lot_cap"])
            if vol is None:
                return self._out("skipped", "minimum lot exceeds risk budget or lot cap (not rounded up)")
            prepared.append({"symbol": symbol, "order_type": kind, "side": leg["side"], "tactic": plan["tactic"],
                             "volume": vol, "price": ep, "sl": sl, "tp": tp,
                             "expiry_minutes": int(leg.get("expiry_minutes") or 90)})

        act_tag = "OCO" if len(prepared) >= 2 else prepared[0]["side"]
        ukey_raw = (f"{acct['id']}|{symbol}|{day}|{plan['tactic']}" if r["max_entries_per_day"] <= 1
                    else f"{acct['id']}|{symbol}|{day}|{plan['tactic']}|{d['analysis_id'][:16]}")
        iid = self.store.create_intent(self._uk(ukey_raw), acct["id"], symbol, day, act_tag)
        if iid is None:
            return self._out("skipped", "order intent untuk taktik/analisis ini sudah ada (tidak dikirim ulang)")
        req_out = prepared[0] if len(prepared) == 1 else {"tactic": plan["tactic"], "legs": prepared}
        if self.dry_run:
            self.store.set_intent(iid, "DRYRUN", detail=json.dumps(req_out))
            return self._out("dry_run", plan["headline"], request=req_out, tactical_plan=plan)

        grp = f"oco{d['analysis_id'][:6]}{iid}"
        exp_ts = self._now().timestamp() + prepared[0]["expiry_minutes"] * 60.0
        budget_risk = acct["equity"] * (r["max_risk_per_trade_pct"] / 100.0)
        self.store.set_intent(iid, "SUBMITTING", detail=json.dumps(req_out))
        tickets: list[int] = []
        details: list[str] = []
        for lg in prepared:
            res = self.broker.place_pending(
                symbol, lg["order_type"], lg["volume"], lg["price"], lg["sl"], lg["tp"],
                r["magic"], f"{grp} {lg['order_type'][:6]}", spec, expiry_utc_ts=exp_ts,
            )
            if res["state"] == "UNKNOWN":
                self.store.set_intent(iid, "UNKNOWN", detail=res["detail"])
                return self._halt("pending order state UNKNOWN: check terminal, then `resume`")
            if res["state"] != "CONFIRMED" or not res["ticket"]:
                for prev_t in tickets:
                    self.broker.cancel_order(prev_t)
                self.store.set_intent(iid, "REJECTED", detail=res["detail"])
                return self._out("rejected", res["detail"], request=req_out)
            tickets.append(int(res["ticket"]))
            details.append(f"{lg['order_type']}#{res['ticket']}@{lg['price']}")
            leg_risk_amt = _actual_risk_amt(lg["price"], lg["sl"], lg["volume"], spec, budget_risk)
            self.store.add_oco_leg(grp, int(res["ticket"]), symbol, lg["side"], plan["tactic"], plan["context_key"], leg_risk_amt, exp_ts)

        self.store.set_intent(iid, "CONFIRMED", ticket=tickets[0], detail=" | ".join(details))
        return self._out("sent", " | ".join(details), request=req_out, oco_group=grp, tickets=tickets)

    # ---- exits ----------------------------------------------------------------------------
    def _close_one(self, p: dict, acct: dict, action: str) -> dict:
        day = self._now().date().isoformat()
        iid = self.store.create_intent(self._uk(f"{acct['id']}|{p['symbol']}|{day}|{action}|{p['ticket']}"),
                                       acct["id"], p["symbol"], day, action)
        if iid is None:
            return self._out("skipped", f"close intent for ticket {p['ticket']} already exists today")
        if self.dry_run:
            self.store.set_intent(iid, "DRYRUN", ticket=p["ticket"])
            return self._out("dry_run", f"would close ticket {p['ticket']}")
        spec, tick = self.broker.symbol_spec(p["symbol"]), self.broker.tick(p["symbol"])
        close_price = tick["bid"] if p["is_long"] else tick["ask"]
        self.store.set_intent(iid, "SUBMITTING", ticket=p["ticket"])
        try:
            res = self.broker.close(p["ticket"], p["symbol"], p["volume"], self.r["deviation_points"],
                                    self.r["magic"], f"desk {action}", spec, close_price, is_long=p["is_long"])
        except NotDemoError as e:
            self.store.set_intent(iid, "REJECTED", detail=f"not demo: {e}")
            raise
        except Exception as e:
            self.store.set_intent(iid, "UNKNOWN", detail=f"exception {type(e).__name__}")
            return self._halt("close state unknown after exception")
        self.store.set_intent(iid, res["state"], detail=res["detail"])
        if res["state"] == "UNKNOWN":
            return self._halt("close state UNKNOWN: check the terminal, then `resume`")
        return self._out("sent" if res["state"] == "CONFIRMED" else "rejected", res["detail"], ticket=p["ticket"])
