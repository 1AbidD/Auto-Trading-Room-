"""Small honest daily backtester (long-only, next-bar-open fills) + signal adapters.

Timing contract (one shift, applied exactly once in `simulate`):
  a decision made with the close of bar t is filled at the OPEN of the next available bar.
  Signals on non-bar dates attach to the last bar on/before them; a signal with no following
  bar is never filled (and is reported). HOLD keeps the previous target.
Costs: (fee_bps + slippage_bps) charged on each side's traded notional. No intrabar stops,
no leverage, no shorting: it answers 'did the rule make sense on daily bars', not 'will it pay'.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import market

VALID_ACTIONS = ("BUY", "HOLD", "SELL")
LOOKAHEAD_NOTE = ("LLM look-ahead bias: the model was trained on data that includes these past "
                  "dates, so a backtest of LLM decisions can look better than real-time use. "
                  "It is NOT evidence of edge.")
DISCLAIMER = "Research tool, not financial advice. Past results do not predict future results."


# ---- adapters ---------------------------------------------------------------------------------
def actions_to_target(actions: pd.Series, bar_index: pd.DatetimeIndex) -> tuple[pd.Series, list[str]]:
    """BUY->1, SELL->0, HOLD->unchanged, mapped onto bar dates. Returns (target-after-bar, warnings)."""
    warns: list[str] = []
    tgt = pd.Series(np.nan, index=bar_index)
    a = actions.sort_index()
    for ts, act in a.items():
        if act not in VALID_ACTIONS:
            raise ValueError(f"invalid action {act!r} on {ts}")
        pos = bar_index.searchsorted(pd.Timestamp(ts), side="right") - 1
        if pos < 0:
            warns.append(f"signal {pd.Timestamp(ts).date()} is before the first bar: dropped")
            continue
        if pos == len(bar_index) - 1:
            warns.append(f"signal {pd.Timestamp(ts).date()} has no following bar: never filled")
        if act == "BUY":
            tgt.iloc[pos] = 1.0
        elif act == "SELL":
            tgt.iloc[pos] = 0.0  # HOLD leaves NaN so the previous target persists
    return tgt.ffill().fillna(0.0), warns


def signals_from_csv(path) -> dict[str, pd.Series]:
    """CSV with columns date,ticker,action -> {ticker: Series(action) indexed by date}."""
    df = pd.read_csv(path, dtype=str)
    df.columns = [c.strip().lower() for c in df.columns]
    if not {"date", "ticker", "action"} <= set(df.columns):
        raise ValueError("CSV needs columns: date,ticker,action")
    df = df[["date", "ticker", "action"]].apply(lambda s: s.str.strip())
    if df.isna().any().any() or (df == "").any().any():
        raise ValueError("CSV has empty cells")
    df["action"] = df["action"].str.upper()
    bad = df[~df["action"].isin(VALID_ACTIONS)]
    if len(bad):
        raise ValueError(f"invalid action(s): {sorted(bad['action'].unique())}")
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    if df.duplicated(["date", "ticker"]).any():
        raise ValueError("duplicate (date, ticker) rows")
    return {t: g.set_index("date")["action"].sort_index() for t, g in df.groupby("ticker")}


# ---- built-in declarative strategies (no generated code is ever executed) ---------------------
def sma_cross(bars: pd.DataFrame, fast: int = 20, slow: int = 50) -> pd.Series:
    if not 1 <= fast < slow:
        raise ValueError("need 1 <= fast < slow")
    f, s = market.sma(bars["close"], fast), market.sma(bars["close"], slow)
    out = pd.Series(np.where(f > s, "BUY", "SELL"), index=bars.index, dtype=object)
    return out.where(s.notna() & f.notna(), "HOLD")


def rsi_reversion(bars: pd.DataFrame, n: int = 14, buy_below: float = 30, sell_above: float = 55) -> pd.Series:
    if not 0 < buy_below < sell_above < 100:
        raise ValueError("need 0 < buy_below < sell_above < 100")
    r = market.rsi(bars["close"], n)
    out = pd.Series("HOLD", index=bars.index, dtype=object)
    out[r < buy_below] = "BUY"
    out[r > sell_above] = "SELL"
    return out


def donchian_breakout(bars: pd.DataFrame, entry_n: int = 20, exit_n: int = 10) -> pd.Series:
    if not 1 <= exit_n < entry_n:
        raise ValueError("need 1 <= exit_n < entry_n")
    hi = bars["high"].shift(1).rolling(entry_n, min_periods=entry_n).max()
    lo = bars["low"].shift(1).rolling(exit_n, min_periods=exit_n).min()
    out = pd.Series("HOLD", index=bars.index, dtype=object)
    out[bars["close"] > hi] = "BUY"
    out[bars["close"] < lo] = "SELL"
    return out


def macd_trend(bars: pd.DataFrame, fast: int = 12, slow: int = 26, sig: int = 9) -> pd.Series:
    line, signal, _ = market.macd(bars["close"], fast, slow, sig)
    s200 = market.sma(bars["close"], 50)
    out = pd.Series("HOLD", index=bars.index, dtype=object)
    out[(line > signal) & (bars["close"] > s200)] = "BUY"
    out[line < signal] = "SELL"
    return out


STRATEGIES = {
    "sma_cross": sma_cross,
    "rsi_reversion": rsi_reversion,
    "donchian_breakout": donchian_breakout,
    "macd_trend": macd_trend,
}


# ---- simulation -------------------------------------------------------------------------------
def simulate(bars: pd.DataFrame, target: pd.Series, fee_bps: float = 1.0, slippage_bps: float = 2.0,
             init_cash: float = 10_000.0) -> dict:
    if fee_bps < 0 or slippage_bps < 0:
        raise ValueError("costs must be >= 0")
    side = (fee_bps + slippage_bps) / 1e4
    pos_new = target.reindex(bars.index).shift(1).fillna(0.0)  # THE one-bar shift: fill at next open
    pos_prev = pos_new.shift(1).fillna(0.0)
    o, c = bars["open"], bars["close"]
    gap = (o / c.shift(1) - 1).fillna(0.0)
    ret = pos_prev * gap + pos_new * (c / o - 1) - (pos_new - pos_prev).abs() * side
    equity = init_cash * (1 + ret).cumprod()

    trades, entry = [], None
    for ts in bars.index:
        before, after = pos_prev[ts], pos_new[ts]
        if after > before and entry is None:
            entry = (ts, o[ts] * (1 + side))
        elif after < before and entry is not None:
            px = o[ts] * (1 - side)
            trades.append({"entry": entry[0].date().isoformat(), "exit": ts.date().isoformat(),
                           "ret_pct": (px / entry[1] - 1) * 100})
            entry = None
    open_trade = None
    if entry is not None:
        open_trade = {"entry": entry[0].date().isoformat(),
                      "mtm_ret_pct": (c.iloc[-1] * (1 - side) / entry[1] - 1) * 100}

    rets = [t["ret_pct"] for t in trades]
    wins, losses = [r for r in rets if r > 0], [r for r in rets if r < 0]
    std = ret.std()
    years = (bars.index[-1] - bars.index[0]).days / 365.25
    total = equity.iloc[-1] / init_cash - 1
    dd = (equity / equity.cummax() - 1).min()
    bh = c.iloc[-1] / c.iloc[0] - 1
    metrics = {
        "bars": len(bars), "total_return_pct": total * 100,
        "cagr_pct": ((1 + total) ** (1 / years) - 1) * 100 if years >= 0.25 and total > -1 else None,
        "max_drawdown_pct": dd * 100,
        "sharpe": float(ret.mean() / std * math.sqrt(252)) if std and std > 0 else None,
        "trades": len(trades), "win_rate_pct": len(wins) / len(rets) * 100 if rets else None,
        "profit_factor": (sum(wins) / -sum(losses)) if losses else None,
        "avg_trade_pct": float(np.mean(rets)) if rets else None,
        "exposure_pct": float((pos_new > 0).mean() * 100), "buy_hold_return_pct": bh * 100,
    }
    return {"metrics": metrics, "trades": trades, "open_trade": open_trade, "equity": equity}


def run_backtest(bars_map: dict[str, pd.DataFrame], actions_map: dict[str, pd.Series],
                 fee_bps: float = 1.0, slippage_bps: float = 2.0) -> dict:
    results, warns = {}, []
    for t, bars in bars_map.items():
        if t not in actions_map:
            warns.append(f"{t}: no signals, skipped")
            continue
        target, w = actions_to_target(actions_map[t], bars.index)
        warns += [f"{t}: {x}" for x in w]
        results[t] = simulate(bars, target, fee_bps, slippage_bps)
    return {"per_ticker": results, "warnings": warns, "fee_bps": fee_bps, "slippage_bps": slippage_bps}


def _fmt(v, nd=2):
    return "n/a" if v is None else f"{v:.{nd}f}"


def format_report(res: dict, title: str, llm_signals: bool = False) -> str:
    lines = [f"# {title}", "", f"> {DISCLAIMER}"]
    if llm_signals:
        lines += ["", f"> **WARNING** {LOOKAHEAD_NOTE}"]
    lines += ["", f"Costs per side: fee {res['fee_bps']} bps + slippage {res['slippage_bps']} bps. "
              "Long-only, fills at next bar open, no stops, no leverage.", "",
              "| ticker | bars | return % | buy&hold % | max DD % | sharpe | trades | win % | PF | exposure % |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for t, r in res["per_ticker"].items():
        m = r["metrics"]
        lines.append(f"| {t} | {m['bars']} | {_fmt(m['total_return_pct'])} | {_fmt(m['buy_hold_return_pct'])} | "
                     f"{_fmt(m['max_drawdown_pct'])} | {_fmt(m['sharpe'])} | {m['trades']} | "
                     f"{_fmt(m['win_rate_pct'], 1)} | {_fmt(m['profit_factor'])} | {_fmt(m['exposure_pct'], 1)} |")
        if r["open_trade"]:
            lines.append(f"|  | open since {r['open_trade']['entry']} (MTM {_fmt(r['open_trade']['mtm_ret_pct'])}%) |||||||||")
    if res["warnings"]:
        lines += ["", "Warnings:"] + [f"- {w}" for w in res["warnings"]]
    return "\n".join(lines)


def export_signals(analyzer, ticker: str, days: list[str], out_csv, max_dates: int = 5) -> dict:
    """Run the desk over a few dates and write date,ticker,action for status=ok results only."""
    if len(days) > max_dates:
        raise ValueError(f"{len(days)} dates exceeds max_dates={max_dates}: raise it deliberately")
    rows, skipped = [], []
    for d in days:
        r = analyzer.analyze(ticker, d)
        if r["status"] == "ok":
            rows.append({"date": d, "ticker": ticker, "action": r["action"]})
        else:
            skipped.append({"date": d, "status": r["status"], "error": r["error"]})
    pd.DataFrame(rows, columns=["date", "ticker", "action"]).to_csv(out_csv, index=False)
    return {"written": len(rows), "skipped": skipped, "warning": LOOKAHEAD_NOTE}
