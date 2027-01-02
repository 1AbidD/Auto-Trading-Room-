"""Historical & real-time HFM MT5 bars + technical indicators."""
from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from .config import ROOT

MIN_BARS = 60
OHLC = ["open", "high", "low", "close"]
TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
YF_ALIAS = {
    "XAUUSD": "GC=F", "XAGUSD": "SI=F",
    "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "USDJPY": "USDJPY=X",
    "AUDUSD": "AUDUSD=X", "USDCAD": "USDCAD=X", "USDCHF": "USDCHF=X",
    "NZDUSD": "NZDUSD=X", "USDCNH": "CNY=X",
    "#BTCUSD": "BTC-USD", "BTCUSD": "BTC-USD",
    "#ETHUSD": "ETH-USD", "ETHUSD": "ETH-USD",
}
MT5_ALIAS = {
    "GC=F": "XAUUSD", "SI=F": "XAGUSD",
    "EURUSD=X": "EURUSD", "GBPUSD=X": "GBPUSD", "USDJPY=X": "USDJPY",
    "BTC-USD": "#BTCUSD", "BTCUSD": "#BTCUSD",
    "ETH-USD": "#ETHUSD", "ETHUSD": "#ETHUSD",
}


class DataError(RuntimeError):
    pass


def _clean(df: pd.DataFrame, end: date, intraday: bool = False) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "date" in df.columns or "datetime" in df.columns:
        df = df.set_index("date" if "date" in df.columns else "datetime")
    idx = df.index if isinstance(df.index, pd.DatetimeIndex) else pd.to_datetime(df.index, errors="coerce")
    if idx.tz is not None:
        idx = idx.tz_localize(None)  # keep exchange wall-clock date; converting to UTC can shift it
    df.index = idx if intraday else idx.normalize()
    missing = [c for c in OHLC if c not in df.columns]
    if missing:
        raise DataError(f"missing columns: {missing}")
    for c in OHLC + (["volume"] if "volume" in df.columns else []):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[~df.index.isna()]
    df = df[~df.index.duplicated(keep="last")].sort_index()
    ok = np.isfinite(df[OHLC]).all(axis=1) & (df[OHLC] > 0).all(axis=1) & (df["high"] >= df["low"])
    df = df[ok]
    if not intraday:
        df = df[df.index <= pd.Timestamp(end)]  # no bar after the analysis date can ever leak in
    return df[OHLC + (["volume"] if "volume" in df.columns else [])]


def fetch_mt5_bars(ticker: str, timeframe: str = "M5", count: int = 400) -> pd.DataFrame:
    """Fetch real-time OHLCV bars + live tick directly from the active HFM MetaTrader 5 terminal."""
    try:
        import MetaTrader5 as mt5
    except ImportError as e:
        raise DataError("MetaTrader5 package not installed") from e

    if not mt5.initialize():
        raise DataError(f"MT5 not connected: {mt5.last_error()}")

    tf_upper = str(timeframe or "M5").upper()
    tf_map = {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
        "D1": mt5.TIMEFRAME_D1,
    }
    tf_const = tf_map.get(tf_upper, mt5.TIMEFRAME_M5)

    base = MT5_ALIAS.get(ticker.upper(), ticker.upper())
    candidates = [base, ticker, f"#{base.lstrip('#')}", base.lstrip("#")]
    sym = None
    for cand in candidates:
        info = mt5.symbol_info(cand)
        if info is not None:
            sym = cand
            if not info.visible:
                mt5.symbol_select(sym, True)
            break
    if not sym:
        raise DataError(f"symbol {ticker!r} not found in HFM MT5")

    n_bars = max(int(count), 350)
    rates = mt5.copy_rates_from_pos(sym, tf_const, 0, n_bars)
    if rates is None or len(rates) < MIN_BARS:
        raise DataError(f"insufficient MT5 bars for {sym} {tf_upper}")

    raw = pd.DataFrame(rates)
    ts = pd.to_datetime(raw["time"], unit="s")
    df = pd.DataFrame({
        "open": raw["open"].to_numpy(dtype=float),
        "high": raw["high"].to_numpy(dtype=float),
        "low": raw["low"].to_numpy(dtype=float),
        "close": raw["close"].to_numpy(dtype=float),
        "volume": raw["tick_volume"].to_numpy(dtype=float) if "tick_volume" in raw else 0.0,
    }, index=ts)

    tick = mt5.symbol_info_tick(sym)
    sinfo = mt5.symbol_info(sym)
    digits = int(getattr(sinfo, "digits", 4) or 4)
    spread_pts = int(getattr(sinfo, "spread", 0) or 0)
    bid = round(float(tick.bid), digits) if tick and tick.bid else round(float(df["close"].iloc[-1]), digits)
    ask = round(float(tick.ask), digits) if tick and tick.ask else bid

    # Sync last forming bar with live Bid tick so RSI/MACD match HFM chart in real time
    if bid > 0:
        df.iloc[-1, df.columns.get_loc("close")] = bid
        if bid > df["high"].iloc[-1]:
            df.iloc[-1, df.columns.get_loc("high")] = bid
        if bid < df["low"].iloc[-1]:
            df.iloc[-1, df.columns.get_loc("low")] = bid

    df.attrs["hfm_live"] = {
        "source": "HFM MT5 Live",
        "symbol": sym,
        "hfm_symbol": sym,
        "timeframe": tf_upper,
        "bid": bid,
        "ask": ask,
        "spread_points": spread_pts,
        "digits": digits,
        "bar_time": df.index[-1].strftime("%Y-%m-%d %H:%M"),
    }
    return df


def _fetch_yahoo_http(yf_sym: str, start: date, end: date) -> pd.DataFrame:
    """Direct Yahoo Finance v8 chart HTTP loader (works even if yfinance package is absent)."""
    p1 = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
    p2 = int(datetime(end.year, end.month, end.day, 23, 59, 59, tzinfo=timezone.utc).timestamp()) + 86400
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_sym}"
    r = requests.get(
        url,
        params={"period1": p1, "period2": p2, "interval": "1d", "includeAdjustedClose": "true"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20,
    )
    if r.status_code != 200:
        raise DataError(f"Yahoo HTTP {r.status_code} for {yf_sym}")
    res = (r.json().get("chart") or {}).get("result") or []
    if not res or not res[0].get("timestamp"):
        raise DataError(f"empty Yahoo chart data for {yf_sym}")
    ts = pd.to_datetime(res[0]["timestamp"], unit="s", utc=True).tz_convert(None).normalize()
    q = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
    return pd.DataFrame({
        "open": q.get("open"),
        "high": q.get("high"),
        "low": q.get("low"),
        "close": q.get("close"),
        "volume": q.get("volume"),
    }, index=ts)


def load_bars(cfg: dict, ticker: str, end: date, start: date | None = None) -> pd.DataFrame:
    """OHLCV loader. Uses live HFM MT5 bars first when `cfg['_use_mt5']` is enabled."""
    if cfg.get("_use_mt5"):
        tf_name = str(cfg.get("_timeframe") or "M5").upper()
        try:
            # Without the unfinished candle, whose close and range still change; the live quote stays in attrs.
            return fetch_mt5_bars(ticker, timeframe=tf_name, count=cfg["data"]["lookback_days"]).iloc[:-1]
        except Exception:
            pass  # fallback to Yahoo Finance if symbol is not in MT5 (e.g. AAPL)

    start = start or end - timedelta(days=cfg["data"]["lookback_days"])
    if cfg["data"]["provider"] == "csv":
        base = Path(cfg["data"]["csv_dir"])
        base = base if base.is_absolute() else ROOT / base
        f = base / (re.sub(r"[^A-Za-z0-9._-]", "_", ticker) + ".csv")
        if not f.exists():
            raise DataError(f"no CSV for {ticker}: {f}")
        raw = pd.read_csv(f)
    else:
        yf_sym = YF_ALIAS.get(ticker.upper(), ticker)
        raw = None
        try:
            import yfinance as yf
            raw = yf.Ticker(yf_sym).history(start=start.isoformat(),
                                            end=(end + timedelta(days=1)).isoformat(),
                                            interval="1d", auto_adjust=True)
        except Exception:
            raw = None
        if raw is None or getattr(raw, "empty", True):
            try:
                raw = _fetch_yahoo_http(yf_sym, start, end)
            except Exception as e:
                raise DataError(f"market data fetch failed for {ticker} ({yf_sym}): {e}") from e
    df = _clean(raw, end)
    df = df[df.index >= pd.Timestamp(start)]
    if df.empty:
        raise DataError(f"no bars for {ticker} in [{start}, {end}]")
    return df


# ---- indicators (own implementation, pandas only) ---------------------------------------------
def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    out = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    return out.where(dn != 0, 100.0).where(up.notna())  # no losses at all -> RSI 100


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def macd(s: pd.Series, fast=12, slow=26, sig=9) -> tuple[pd.Series, pd.Series, pd.Series]:
    line = ema(s, fast) - ema(s, slow)
    signal = line.ewm(span=sig, adjust=False, min_periods=sig).mean()
    return line, signal, line - signal


def _f(x, nd: int = 4):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) or pd.isna(x) else round(float(x), nd)


def snapshot(df: pd.DataFrame) -> dict:
    """Facts for the analysts, computed from bars <= the last bar only."""
    if len(df) < MIN_BARS:
        raise DataError(f"need >= {MIN_BARS} bars, got {len(df)}")
    c = df["close"]
    m, ms, mh = macd(c)
    a = atr(df)
    mid, sd = sma(c, 20), c.rolling(20, min_periods=20).std()
    last = c.iloc[-1]
    meta = getattr(df, "attrs", {}).get("hfm_live") or {}
    nd = int(meta.get("digits", 4))

    def chg(n):
        return _f((last / c.iloc[-1 - n] - 1) * 100, 2) if len(c) > n else None

    snap = {
        "last_bar": df.index[-1].date().isoformat(),
        "bar_time": meta.get("bar_time", df.index[-1].strftime("%Y-%m-%d")),
        "source": meta.get("source", "Yahoo Finance"),
        "timeframe": meta.get("timeframe", "D1"),
        "bid": meta.get("bid", _f(last, nd)),
        "ask": meta.get("ask", _f(last, nd)),
        "spread_points": meta.get("spread_points"),
        "close": _f(last, nd), "bars": len(df),
        "chg_1d_pct": chg(1), "chg_5d_pct": chg(5), "chg_20d_pct": chg(20),
        "sma20": _f(sma(c, 20).iloc[-1], nd), "sma50": _f(sma(c, 50).iloc[-1], nd),
        "sma200": _f(sma(c, 200).iloc[-1], nd), "ema12": _f(ema(c, 12).iloc[-1], nd),
        "macd": _f(m.iloc[-1], 4), "macd_signal": _f(ms.iloc[-1], 4), "macd_hist": _f(mh.iloc[-1], 4),
        "rsi14": _f(rsi(c).iloc[-1], 2), "atr14": _f(a.iloc[-1], nd),
        "atr_pct": _f(a.iloc[-1] / last * 100, 3),
        "bb_upper": _f((mid + 2 * sd).iloc[-1], nd), "bb_lower": _f((mid - 2 * sd).iloc[-1], nd),
        "high_252": _f(df["high"].tail(252).max(), nd), "low_252": _f(df["low"].tail(252).min(), nd),
        "recent": [{"d": i.strftime("%Y-%m-%d %H:%M") if meta else i.date().isoformat(),
                    "o": _f(r.open, nd), "h": _f(r.high, nd),
                    "l": _f(r.low, nd), "c": _f(r.close, nd)} for i, r in df.tail(10).iterrows()],
    }
    if "volume" in df.columns and df["volume"].tail(20).sum() > 0:
        snap["volume_ratio_20"] = _f(df["volume"].iloc[-1] / df["volume"].tail(20).mean(), 2)
    if snap["atr14"] is None or snap["atr14"] <= 0:
        raise DataError("ATR unavailable")
    return snap


HIGHER_TF_MAP: dict[str, tuple[str, ...]] = {
    "M1": ("M5", "M15", "M30", "H1"),
    "M5": ("M15", "M30", "H1", "H4"),
    "M15": ("M30", "H1", "H4", "D1"),
    "M30": ("H1", "H4", "D1"),
    "H1": ("H4", "D1"),
    "H4": ("D1",),
    "D1": (),
}


def summarize_tf_df(df: pd.DataFrame, tf_name: str, digits: int = 2) -> dict:
    """Compact higher-timeframe trend, structure & momentum summary for top-down M5 execution."""
    c = df["close"]
    last = float(c.iloc[-1])
    s20 = float(sma(c, 20).iloc[-1])
    s50 = float(sma(c, 50).iloc[-1])
    s200 = float(sma(c, 200).iloc[-1]) if len(c) >= 200 else s50
    r14 = float(rsi(c, 14).iloc[-1])
    _, _, mh_s = macd(c)
    mh = float(mh_s.iloc[-1])
    if last > s50 and (s20 >= s50 or mh > 0):
        bias = "bullish"
    elif last < s50 and (s20 <= s50 or mh < 0):
        bias = "bearish"
    else:
        bias = "neutral"
    return {
        "timeframe": tf_name,
        "bias": bias,
        "close": _f(last, digits),
        "sma20": _f(s20, digits),
        "sma50": _f(s50, digits),
        "sma200": _f(s200, digits),
        "rsi14": _f(r14, 2),
        "macd_hist": _f(mh, 4),
        "above_sma200": bool(last >= s200),
    }


def build_mtf_context(ticker: str, primary_tf: str = "M5",
                      fetcher=None) -> dict:
    """Pull higher timeframes (e.g. M15, M30, H1, H4 when trading M5) so the LLM sees top-down market direction."""
    p_tf = str(primary_tf or "M5").upper()
    htfs = HIGHER_TF_MAP.get(p_tf, ())
    if not htfs:
        return {}
    fn = fetcher or fetch_mt5_bars
    frames: dict[str, dict] = {}
    bull_n = bear_n = 0
    for tf_name in htfs:
        try:
            hdf = fn(ticker, timeframe=tf_name, count=220).iloc[:-1]  # closed candles only
            nd = int((getattr(hdf, "attrs", {}).get("hfm_live") or {}).get("digits", 2))
            info = summarize_tf_df(hdf, tf_name, digits=nd)
            frames[tf_name] = info
            if info["bias"] == "bullish":
                bull_n += 1
            elif info["bias"] == "bearish":
                bear_n += 1
        except Exception:
            continue
    if not frames:
        return {}
    total = len(frames)
    if bull_n >= max(2, total - 1) and bear_n == 0:
        overall = "strong_bullish_alignment"
    elif bull_n > bear_n:
        overall = "bullish_lean"
    elif bear_n >= max(2, total - 1) and bull_n == 0:
        overall = "strong_bearish_alignment"
    elif bear_n > bull_n:
        overall = "bearish_lean"
    else:
        overall = "mixed_conflict"
    summary_parts = [f"{k}:{v['bias']}(RSI={v['rsi14']})" for k, v in frames.items()]
    return {
        "entry_timeframe": p_tf,
        "higher_timeframes": frames,
        "bullish_count": bull_n,
        "bearish_count": bear_n,
        "total_higher_tfs": total,
        "alignment": overall,
        "summary": f"Top-down for {p_tf} -> " + ", ".join(summary_parts) + f" [{overall}]",
    }
