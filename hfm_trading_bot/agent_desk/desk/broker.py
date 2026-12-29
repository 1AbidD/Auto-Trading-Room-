"""MetaTrader 5 boundary: the ONLY module that can write orders, and only to a verified DEMO account.

Imported lazily by the runner in AUTO_DEMO only; SIGNAL mode never imports it (tested).
No password is handled here: we attach to the already logged-in terminal and verify who it is.
Windows-only (the official MetaTrader5 package needs a local terminal).
"""
from __future__ import annotations

DEMO, CONTEST, REAL = 0, 1, 2  # ACCOUNT_TRADE_MODE_*
RET_DONE = 10009
# Definite broker/terminal rejections: nothing was executed. Any OTHER non-done code, a None
# result or an exception after sending is UNKNOWN (the order may exist) and is never resent.
RET_REJECTED = {10004, 10006, 10013, 10014, 10015, 10016, 10017, 10018, 10019, 10020, 10021,
                10022, 10027, 10028, 10030, 10033, 10034}


class BrokerError(RuntimeError):
    pass


class NotDemoError(BrokerError):
    """The connected account is not the expected DEMO account. Always fatal."""


class MT5Broker:
    def __init__(self, mt5, expected_login: int, expected_server: str, terminal_path: str,
                 server_utc_offset_hours: float):
        self.mt5, self.login, self.server, self.path = mt5, expected_login, expected_server, terminal_path
        self.offset = server_utc_offset_hours

    # ---- connection / identity ------------------------------------------------------------
    def connect(self) -> dict:
        if not self.mt5.initialize(path=self.path):
            raise BrokerError(f"MT5 initialize failed: {self.mt5.last_error()}")
        return self.verify()

    def shutdown(self) -> None:
        self.mt5.shutdown()

    def verify(self) -> dict:
        """Raise NotDemoError unless the account is DEMO *and* the expected login/server."""
        a = self.mt5.account_info()
        if a is None:
            raise BrokerError("account_info unavailable")
        if a.trade_mode != DEMO:
            raise NotDemoError(f"account trade_mode={a.trade_mode} is not DEMO")
        if a.login != self.login or a.server != self.server:
            raise NotDemoError("connected login/server differ from the expected DEMO account")
        return {"id": f"{a.login}@{a.server}", "login": a.login, "server": a.server,
                "equity": float(a.equity), "balance": float(a.balance),
                "currency": a.currency, "margin_free": float(a.margin_free)}

    # ---- reads (any failure raises: callers must never treat an error as 'no positions') ----
    def symbol_spec(self, symbol: str) -> dict:
        if not self.mt5.symbol_select(symbol, True):
            raise BrokerError(f"symbol {symbol!r} not available")
        s = self.mt5.symbol_info(symbol)
        if s is None:
            raise BrokerError(f"symbol_info({symbol!r}) unavailable")
        return {"trade_allowed": s.trade_mode == 4, "volume_min": s.volume_min,  # 4 = SYMBOL_TRADE_MODE_FULL
                "volume_max": s.volume_max, "volume_step": s.volume_step, "point": s.point,
                "digits": s.digits, "tick_size": s.trade_tick_size,
                "tick_value_loss": s.trade_tick_value_loss or s.trade_tick_value,
                "stops_level": s.trade_stops_level, "filling_mode": s.filling_mode}

    def tick(self, symbol: str) -> dict:
        t = self.mt5.symbol_info_tick(symbol)
        if t is None:
            raise BrokerError(f"no tick for {symbol!r}")
        return {"bid": t.bid, "ask": t.ask,
                "utc_ts": t.time - self.offset * 3600}  # broker server time -> UTC epoch

    def positions(self) -> list[dict]:
        ps = self.mt5.positions_get()
        if ps is None:  # error, NOT an empty book (an empty book is an empty tuple)
            raise BrokerError(f"positions_get failed: {self.mt5.last_error()}")
        return [{"ticket": p.ticket, "symbol": p.symbol, "is_long": p.type == 0, "volume": p.volume,
                 "magic": p.magic, "comment": getattr(p, "comment", ""),
                 "price_open": float(getattr(p, "price_open", 0.0) or 0.0),
                 "price_current": float(getattr(p, "price_current", 0.0) or 0.0),
                 "sl": float(getattr(p, "sl", 0.0) or 0.0),
                 "tp": float(getattr(p, "tp", 0.0) or 0.0),
                 "profit": float(getattr(p, "profit", 0.0) or 0.0),
                 "utc_ts": p.time - self.offset * 3600} for p in ps]

    def pending_orders(self) -> list[dict]:
        fn = getattr(self.mt5, "orders_get", None)
        if fn is None:
            return []
        os_raw = fn()
        if os_raw is None:
            raise BrokerError(f"orders_get failed: {self.mt5.last_error()}")
        kind_names = {2: "BUY_LIMIT", 3: "SELL_LIMIT", 4: "BUY_STOP", 5: "SELL_STOP"}
        return [{
            "ticket": o.ticket, "symbol": o.symbol,
            "order_type": kind_names.get(getattr(o, "type", 0), str(getattr(o, "type", ""))),
            "volume": getattr(o, "volume_current", getattr(o, "volume_initial", 0.0)),
            "price": getattr(o, "price_open", 0.0),
            "sl": getattr(o, "sl", 0.0), "tp": getattr(o, "tp", 0.0),
            "magic": getattr(o, "magic", 0), "comment": getattr(o, "comment", ""),
        } for o in os_raw]

    # ---- writes (each re-verifies DEMO immediately before sending) ----------------------------
    def _fill(self, spec: dict) -> int:
        m = spec["filling_mode"]
        return (self.mt5.ORDER_FILLING_IOC if m & 2 else
                self.mt5.ORDER_FILLING_FOK if m & 1 else self.mt5.ORDER_FILLING_RETURN)

    def _send(self, req: dict) -> dict:
        chk = self.mt5.order_check(req)
        if chk is None or chk.retcode != 0:
            return {"state": "REJECTED", "ticket": None,
                    "detail": f"order_check: {getattr(chk, 'retcode', None)} {getattr(chk, 'comment', '')}"}
        try:
            res = self.mt5.order_send(req)
        except Exception as e:  # the request may have reached the server
            return {"state": "UNKNOWN", "ticket": None, "detail": f"order_send raised {type(e).__name__}"}
        if res is None:
            return {"state": "UNKNOWN", "ticket": None, "detail": "order_send returned None"}
        if res.retcode == RET_DONE:
            return {"state": "CONFIRMED", "ticket": res.order, "detail": f"deal={res.deal} price={res.price}"}
        state = "REJECTED" if res.retcode in RET_REJECTED else "UNKNOWN"
        return {"state": state, "ticket": None, "detail": f"retcode={res.retcode} {res.comment}"}

    def buy(self, symbol: str, volume: float, sl: float, tp: float, deviation: int, magic: int,
            comment: str, spec: dict, price: float) -> dict:
        self.verify()
        return self._send(self._req(symbol, volume, self.mt5.ORDER_TYPE_BUY, price, deviation, magic,
                                    comment, spec, sl=sl, tp=tp))

    def sell(self, symbol: str, volume: float, sl: float, tp: float, deviation: int, magic: int,
             comment: str, spec: dict, price: float) -> dict:
        self.verify()
        return self._send(self._req(symbol, volume, self.mt5.ORDER_TYPE_SELL, price, deviation, magic,
                                    comment, spec, sl=sl, tp=tp))

    def close(self, ticket: int, symbol: str, volume: float, deviation: int, magic: int,
              comment: str, spec: dict, price: float, is_long: bool = True) -> dict:
        self.verify()
        typ = self.mt5.ORDER_TYPE_SELL if is_long else self.mt5.ORDER_TYPE_BUY
        return self._send(self._req(symbol, volume, typ, price, deviation, magic,
                                    comment, spec, position=ticket))

    def place_pending(self, symbol: str, order_kind: str, volume: float, price: float,
                      sl: float, tp: float, magic: int, comment: str, spec: dict,
                      expiry_utc_ts: float | None = None) -> dict:
        self.verify()
        type_map = {
            "BUY_LIMIT": getattr(self.mt5, "ORDER_TYPE_BUY_LIMIT", 2),
            "SELL_LIMIT": getattr(self.mt5, "ORDER_TYPE_SELL_LIMIT", 3),
            "BUY_STOP": getattr(self.mt5, "ORDER_TYPE_BUY_STOP", 4),
            "SELL_STOP": getattr(self.mt5, "ORDER_TYPE_SELL_STOP", 5),
        }
        if order_kind not in type_map:
            raise BrokerError(f"unsupported pending order_kind: {order_kind!r}")
        act_pending = getattr(self.mt5, "TRADE_ACTION_PENDING", 5)
        base_req = {
            "action": act_pending, "symbol": symbol, "volume": volume,
            "type": type_map[order_kind], "price": price, "sl": sl, "tp": tp,
            "magic": int(magic), "comment": comment[:30],
            "type_time": self.mt5.ORDER_TIME_GTC, "type_filling": self._fill(spec),
        }
        if expiry_utc_ts:
            spec_req = {
                **base_req,
                "type_time": getattr(self.mt5, "ORDER_TIME_SPECIFIED", 2),
                "expiration": int(expiry_utc_ts + self.offset * 3600),
            }
            chk = self.mt5.order_check(spec_req)
            if chk is not None and chk.retcode == 0:
                return self._send(spec_req)
        return self._send(base_req)

    def cancel_order(self, ticket: int) -> dict:
        self.verify()
        req = {"action": getattr(self.mt5, "TRADE_ACTION_REMOVE", 8), "order": int(ticket)}
        return self._send(req)

    def _req(self, symbol, volume, typ, price, deviation, magic, comment, spec, **extra) -> dict:
        return {"action": self.mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": volume, "type": typ,
                "price": price, "deviation": int(deviation), "magic": int(magic), "comment": comment[:30],
                "type_time": self.mt5.ORDER_TIME_GTC, "type_filling": self._fill(spec), **extra}

