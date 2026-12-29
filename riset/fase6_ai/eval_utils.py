"""Shared read-only evaluation utilities for Fase 6 (pre-holdout) & frozen Fase 7 (post-contamination).

NEVER reads .env, config.json, or repo state.db.
NEVER modifies any existing repo file.
"""
from __future__ import annotations

import copy
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO = Path(r"d:\trading + github")
sys.path.insert(0, str(REPO / "hfm_trading_bot" / "agent_desk"))

from desk import agents, config, llm, market, scorecard, store, tactics_rl

HFM_TZ = ZoneInfo("Europe/Athens")
HOLDOUT_CUTOFF_UTC = pd.Timestamp("2026-06-07T00:00:00+00:00")
TRAIN_VAL_START_UTC = pd.Timestamp("2025-08-28T10:50:00+00:00")
AI_CONTAM_END_UTC = pd.Timestamp("2026-09-22T18:20:00+00:00")
POINT = 0.01


def load_cost_scenarios() -> dict:
    return json.loads((REPO / "riset" / "fase2_eksekusi" / "cost_scenarios.json").read_text(encoding="utf-8"))


def load_pre_holdout_df() -> pd.DataFrame:
    """Load pre-holdout HFM M5 (2025-07-27 .. 2026-06-05) with strict holdout assertion."""
    p = REPO / "riset" / "fase2_eksekusi" / "pre_holdout_m5.csv.gz"
    df = pd.read_csv(p)
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df = df.sort_values("ts_utc").reset_index(drop=True)
    assert df["ts_utc"].max() < HOLDOUT_CUTOFF_UTC, f"STRICT HOLDOUT VIOLATION: {df['ts_utc'].max()}"
    return df


def build_htf_cache(df_m5: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Resample closed M5 bars into strictly closed HTF bars (indexed by bar close UTC time)."""
    base = df_m5.set_index("ts_utc")[["open", "high", "low", "close", "tick_volume"]].rename(
        columns={"tick_volume": "volume"}
    )
    out = {}
    for tf_name, rule, dur in (
        ("M15", "15min", pd.Timedelta(minutes=15)),
        ("M30", "30min", pd.Timedelta(minutes=30)),
        ("H1", "1h", pd.Timedelta(hours=1)),
        ("H4", "4h", pd.Timedelta(hours=4)),
    ):
        rs = base.resample(rule, label="left", closed="left").agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            volume=("volume", "sum"),
        ).dropna()
        # A bar starting at T_left is only CLOSED at T_left + dur - 5min (last M5 bar inside it).
        # To be 100% causal with zero forming-candle leakage, mark closed_at = T_left + dur - 5min.
        rs["closed_at_utc"] = rs.index + dur - pd.Timedelta(minutes=5)
        out[tf_name] = rs
    return out


def build_causal_mtf_context(ts_utc: pd.Timestamp, htf_cache: dict[str, pd.DataFrame]) -> dict:
    """Build exact desk.market.summarize_tf_df top-down MTF context using ONLY closed HTF bars <= ts_utc."""
    frames: dict[str, dict] = {}
    bull_n = bear_n = 0
    for tf_name in ("M15", "M30", "H1", "H4"):
        hdf = htf_cache[tf_name]
        closed_h = hdf[hdf["closed_at_utc"] <= ts_utc]
        if len(closed_h) < market.MIN_BARS:
            continue
        sub = closed_h.tail(220)[["open", "high", "low", "close", "volume"]]
        info = market.summarize_tf_df(sub, tf_name, digits=2)
        frames[tf_name] = info
        if info["bias"] == "bullish":
            bull_n += 1
        elif info["bias"] == "bearish":
            bear_n += 1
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
        "entry_timeframe": "M5",
        "higher_timeframes": frames,
        "bullish_count": bull_n,
        "bearish_count": bear_n,
        "total_higher_tfs": total,
        "alignment": overall,
        "summary": "Top-down for M5 -> " + ", ".join(summary_parts) + f" [{overall}]",
    }


def build_snapshot_at(df_m5: pd.DataFrame, idx: int, htf_cache: dict[str, pd.DataFrame] | None = None,
                      window: int = 350) -> dict:
    """Build exact desk.market.snapshot from strictly closed M5 bars <= idx (zero forming bar)."""
    lo = max(0, idx - window + 1)
    sub = df_m5.iloc[lo : idx + 1]
    row = df_m5.iloc[idx]
    ts_utc = row["ts_utc"]
    ohlcv = pd.DataFrame({
        "open": sub["open"].to_numpy(dtype=float),
        "high": sub["high"].to_numpy(dtype=float),
        "low": sub["low"].to_numpy(dtype=float),
        "close": sub["close"].to_numpy(dtype=float),
        "volume": sub["tick_volume"].to_numpy(dtype=float),
    }, index=sub["ts_utc"].dt.tz_convert(None))
    sp_pts = int(round(float(row["spread"])))
    bid = round(float(row["close"]), 2)
    ask = round(bid + sp_pts * POINT, 2)
    ohlcv.attrs["hfm_live"] = {
        "source": "HFM M5 Historical Closed",
        "symbol": "XAUUSD",
        "hfm_symbol": "XAUUSD",
        "timeframe": "M5",
        "bid": bid,
        "ask": ask,
        "spread_points": sp_pts,
        "digits": 2,
        "bar_time": ts_utc.strftime("%Y-%m-%d %H:%M"),
    }
    snap = market.snapshot(ohlcv)
    if htf_cache is not None:
        mtf = build_causal_mtf_context(ts_utc, htf_cache)
        if mtf:
            snap["mtf_context"] = mtf
    return snap


def make_ollama_client(tmp_store_dir: Path, model: str = "hfm-trader:3b",
                       timeout_s: int = 90, retries: int = 2) -> tuple[llm.OllamaClient, store.Store]:
    """Build real desk.llm.OllamaClient backed by an isolated temp SQLite store (never touches state.db)."""
    tmp_store_dir.mkdir(parents=True, exist_ok=True)
    st = store.Store(tmp_store_dir)
    llm_cfg = copy.deepcopy(config.DEFAULTS["llm"])
    llm_cfg.update(
        provider="ollama",
        ollama_base_url="http://localhost:11434/v1",
        ollama_model=model,
        timeout_s=timeout_s,
        retries=retries,
        max_output_tokens=1024,
    )
    return llm.OllamaClient(llm_cfg, st), st


def run_single_ai_desk(client: llm.OllamaClient, ticker: str, as_of: str, snap: dict) -> dict:
    """Condition (c): Single AI (Trader + Risk Manager PTJ, WITHOUT 8 legends / council).

    Uses the exact same system_prompt, JSON schemas (TRADE, RISK), _drop_unsupplied_macro,
    and validators from desk.agents so the only difference vs run_desk(council) is removing the council.
    """
    timeframe = snap.get("timeframe") or "M5"
    snap_clean = {k.replace("d_pct", "bar_pct"): v for k, v in snap.items()}

    def ask(role: str, prompt: str, schema: dict, tier: str = "deep") -> dict:
        r = client(agents.system_prompt(role, as_of, timeframe), prompt, schema, tier)
        for k, v in r.items():
            if isinstance(v, str) and v:
                r[k] = agents._drop_unsupplied_macro(v, prompt) or "Tanpa alasan yang bisa dicek dari data."
            elif isinstance(v, list):
                r[k] = [agents._drop_unsupplied_macro(x, prompt) if isinstance(x, str) else x for x in v]
        return r

    mtf_note = ""
    if isinstance(snap_clean.get("mtf_context"), dict) and snap_clean["mtf_context"].get("summary"):
        mtf_note = f"\nMulti-Timeframe Top-Down Context: {snap_clean['mtf_context']['summary']}"
    ctx = agents._fence({"ticker": ticker, "as_of": as_of, "technicals": snap_clean})

    t = ask(
        "trader",
        "Decide for the NEXT trading horizon, two-way: BUY = open long, SELL = open short, HOLD = wait/preserve capital. "
        f"Weigh M5 entry vs M15/M30/H1 direction and market structure.{mtf_note}\n{ctx}",
        agents.TRADE,
        "deep",
    )
    trader_action = agents._enum(t.get("action"), "trader.action", agents.ACTIONS)
    rationale = agents._text(t.get("rationale"), "trader.rationale")
    key_risks = agents._list(t.get("key_risks"), "trader.key_risks")

    ptj = agents.FOREX_LEGENDS["ptj"]
    rk = ask(
        f"risk manager channeling {ptj['name']} ({ptj['style']})",
        f"{ptj['lens']}\nReview the TWO-WAY proposed action: Proposed: {trader_action}. "
        "BUY opens a long position; SELL opens a short position; HOLD waits. "
        "Approve SELL when bearish structure/momentum confirms downside with acceptable volatility; "
        "approve BUY when bullish structure/momentum confirms upside with acceptable volatility. "
        f"Only return downgrade_to_hold if {trader_action} genuinely conflicts with higher-TF trend, "
        "faces extreme volatility/whipsaw, or lacks evidence. Never treat a SELL proposal as a BUY or reject SELL because the market is bearish.\n"
        f"{ctx}\n{agents._fence({'rationale': rationale, 'key_risks': key_risks})}",
        agents.RISK,
        "deep",
    )
    verdict = agents._enum(rk.get("verdict"), "risk.verdict", ("approve", "downgrade_to_hold"))
    notes = agents._text(rk.get("notes"), "risk.notes")
    flags = agents._list(rk.get("risk_flags"), "risk.risk_flags")
    action = "HOLD" if verdict == "downgrade_to_hold" else trader_action
    return {
        "action": action,
        "trader_action": trader_action,
        "risk_verdict": verdict,
        "debate_summary": rationale,
        "risk_notes": notes,
        "risk_flags": flags + key_risks,
    }


def _swap_cost_usd(entry_ts_utc: pd.Timestamp, exit_ts_utc: pd.Timestamp, side: str, cost_cfg: dict) -> float:
    """Exact HFM overnight swap: charge on LONG crossing 00:00 Europe/Athens (3x Wednesday)."""
    if side != "BUY":
        return 0.0
    e_srv = entry_ts_utc.tz_convert(HFM_TZ)
    x_srv = exit_ts_utc.tz_convert(HFM_TZ)
    if x_srv.date() <= e_srv.date():
        return 0.0
    swap_1d = abs(float(cost_cfg["contract_specs"]["swap_long_pts_per_night"])) * POINT
    total = 0.0
    cur = e_srv.date()
    while cur < x_srv.date():
        # Wednesday rollover (weekday()==2) is 3x
        mult = 3.0 if cur.weekday() == 2 else 1.0
        total += swap_1d * mult
        cur = pd.Timestamp(cur) + pd.Timedelta(days=1)
        cur = cur.date()
    return total


def simulate_trade_r(
    df_m5: pd.DataFrame,
    idx: int,
    side: str,
    sl_dist: float,
    rr: float,
    cost_cfg: dict,
    scenario: str = "buruk",
    horizon_bars: int = scorecard.HORIZON_BARS,
    delay_bars: int = 0,
) -> dict:
    """Conservative SL-first simulation at open[idx + 1 + delay_bars] across cost scenarios.

    - `scenario` in ("gross", "normal", "buruk", "sangat_buruk").
    - Entry at open of bar `entry_i = idx + 1 + delay_bars`.
    - Gap-open past SL on any bar executes at worse of open vs SL (never positive profit on SL!).
    - Same-bar SL & TP touch resolves strictly SL-first per BRIEF.md.
    """
    assert side in ("BUY", "SELL")
    entry_i = idx + 1 + delay_bars
    end_i = min(len(df_m5) - 1, entry_i + horizon_bars - 1)
    sign = 1 if side == "BUY" else -1
    entry_ts = df_m5["ts_utc"].iloc[entry_i]
    sess = tactics_rl.classify_session(entry_ts.to_pydatetime())[0]

    if scenario == "gross":
        sp_usd = 0.0
        slip_e = 0.0
        slip_sl = 0.0
    else:
        sc = cost_cfg["scenarios"][scenario]["sessions"].get(
            sess, cost_cfg["scenarios"][scenario]["sessions"]["all_active_sessions_weighted"]
        )
        sp_usd = float(sc["spread_effective_pts"]) * POINT
        slip_e = float(sc["slippage_entry_market_pts"]) * POINT
        slip_sl = float(sc["slippage_exit_sl_pts"]) * POINT

    o_entry = float(df_m5["open"].iloc[entry_i])
    fill = (o_entry + sp_usd + slip_e) if sign == 1 else (o_entry - slip_e)
    sl_px = fill - sl_dist if sign == 1 else fill + sl_dist
    tp_px = fill + rr * sl_dist if sign == 1 else fill - rr * sl_dist

    outcome = "TIMEOUT"
    exit_i = end_i
    exit_px = None

    opens = df_m5["open"].to_numpy(dtype=float)
    highs = df_m5["high"].to_numpy(dtype=float)
    lows = df_m5["low"].to_numpy(dtype=float)
    closes = df_m5["close"].to_numpy(dtype=float)

    for k in range(entry_i, end_i + 1):
        if sign == 1:
            # Long exits at BID
            if opens[k] <= sl_px and k > entry_i:
                exit_px = opens[k] - slip_sl
                outcome = "SL"
                exit_i = k
                break
            if lows[k] <= sl_px:
                exit_px = sl_px - slip_sl
                outcome = "SL"
                exit_i = k
                break
            if highs[k] >= tp_px:
                exit_px = tp_px
                outcome = "TP"
                exit_i = k
                break
        else:
            # Short exits at ASK = bid + sp_usd
            if opens[k] + sp_usd >= sl_px and k > entry_i:
                exit_px = opens[k] + sp_usd + slip_sl
                outcome = "SL"
                exit_i = k
                break
            if highs[k] + sp_usd >= sl_px:
                exit_px = sl_px + slip_sl
                outcome = "SL"
                exit_i = k
                break
            if lows[k] + sp_usd <= tp_px:
                exit_px = tp_px
                outcome = "TP"
                exit_i = k
                break

    if exit_px is None:
        exit_px = closes[end_i] if sign == 1 else (closes[end_i] + sp_usd)

    swap_usd = 0.0 if scenario == "gross" else _swap_cost_usd(entry_ts, df_m5["ts_utc"].iloc[exit_i], side, cost_cfg)
    pnl_usd = (exit_px - fill) * sign - swap_usd
    r_val = pnl_usd / sl_dist
    if outcome == "SL":
        assert r_val <= -0.99, f"SL trade cannot be positive: r={r_val}"
    return {
        "r": round(float(r_val), 5),
        "outcome": outcome,
        "bars_held": int(exit_i - entry_i + 1),
        "swap_usd": round(float(swap_usd), 4),
        "session": sess,
    }
