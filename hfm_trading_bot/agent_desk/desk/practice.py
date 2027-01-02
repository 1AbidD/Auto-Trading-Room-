"""Practice: the council votes on past candles, so its report cards fill in hours instead of months.

Run `python -m desk.practice`. It is safe to stop: the next run continues where this one ended.
Scores go to runtime/practice, apart from the live report cards, and nothing here can place an order.
"""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from . import agents, config, market, scorecard, store, tactics_rl
from .llm import LLMError, OllamaClient
from .office_workflow import STANCE_CALL

SYMBOL = "XAUUSD"
SERVER_TZ = "Europe/Athens"  # HFM candle times
# Broker time. hfm-trader:3b was trained on candles up to the start, qwen35-latih:4b on invented charts only; live meetings are scored from the end.
START, END = pd.Timestamp("2026-09-22 21:25"), pd.Timestamp("2026-12-29 12:00")
STEP = 24  # one meeting per 2 hours of M5: enough for MIN_SCORES with as little overlap as the period allows
SPREAD = 0.33  # every live meeting so far; MT5 history gives candles without the quote


def _snapshot(frames: dict[str, pd.DataFrame], i: int) -> dict:
    """What the desk would have seen when M5 candle `i` closed."""
    bars = frames["M5"].iloc[max(0, i - 399):i + 1].copy()
    bid, now = float(bars["close"].iloc[-1]), bars.index[-1] + pd.Timedelta(minutes=5)
    bars.attrs["hfm_live"] = {
        "source": "HFM MT5", "timeframe": "M5", "bid": bid, "ask": round(bid + SPREAD, 2), "digits": 2,
        "spread_points": round(SPREAD * 100), "bar_time": now.strftime("%Y-%m-%d %H:%M"),
    }
    snap = market.snapshot(bars)
    # build_mtf_context drops the last candle, which is the one still open at `now`.
    snap["mtf_context"] = market.build_mtf_context(
        SYMBOL, "M5", fetcher=lambda _, timeframe, count: frames[timeframe].loc[:now].iloc[-count:])
    return snap


def run(frames: dict[str, pd.DataFrame], llm, st: store.Store, risk: dict, start=START, end=END) -> None:
    m5 = frames["M5"]
    done, failed = {r["meeting_id"] for r in st.meeting_scores()}, 0
    for i in range(m5.index.searchsorted(start), m5.index.searchsorted(end), STEP):
        mid = int(m5.index[i].timestamp()) // 300 - 10_000_000  # negative: older than every live meeting
        if mid in done:
            continue
        snap = _snapshot(frames, i)
        now = (m5.index[i] + pd.Timedelta(minutes=5)).tz_localize(SERVER_TZ, ambiguous=False).tz_convert("UTC")
        quant = agents.run_desk_quant(SYMBOL, now.date().isoformat(), snap)["action"]
        if quant == "HOLD":
            continue

        def ask(system, prompt, schema, tier="quick"):
            if tier == "deep":  # only the council is practising; trader and risk manager are not asked or scored
                return {"action": quant, "rationale": "-", "key_risks": [], "verdict": "approve", "notes": "-", "risk_flags": []}
            return llm(system, prompt, schema, tier)

        sl_dist = snap["atr14"] * float(risk["sl_atr_mult"])
        result = scorecard.side_results(m5.iloc[i + 1:], snap["close"], sl_dist, float(risk["tp_rr"]), SPREAD)
        if result is None:
            break
        try:
            # shortcut: old headlines are not available, so legends vote without news; add them if a news archive is found
            res = agents.run_desk(ask, SYMBOL, now.date().isoformat(), snap, None, 1, debate_mode="council")
        except (LLMError, agents.InvalidOutput) as e:
            failed += 1
            print(f"{m5.index[i]} dilewati: {e}", flush=True)
            if failed == 5:
                raise  # five in a row is a dead model server, not a garbled answer
            continue
        failed = 0
        session = tactics_rl.classify_session(now.to_pydatetime())[0]
        regime = tactics_rl.classify_regime(snap, quant, None, session, float(risk["max_spread_points"]))[0]
        calls = {"pemantau": quant, "analis": STANCE_CALL[res["reports"]["technical"]["stance"]],
                 **{c["id"]: c["action"] for c in res["persona_debate"]["council"]}}
        st.record_meeting_score(mid, f"{session}|{regime}|{quant}", quant, *result, calls, time.time())
        print(f"{m5.index[i]} sinyal {quant} suara {res['persona_debate']['votes']} BUY {result[0]:+}R SELL {result[1]:+}R", flush=True)


def main() -> None:
    cfg = config.load_config()
    st = store.Store(Path(cfg["_runtime"]) / "practice")
    frames = {tf: market.fetch_mt5_bars(SYMBOL, tf, 22000) for tf in ("M5", *market.HIGHER_TF_MAP["M5"])}
    if frames["M5"].index[0] > START - pd.Timedelta(days=3):
        raise SystemExit(f"Candle MT5 baru mulai {frames['M5'].index[0]}; latihan butuh sebelum {START}.")
    run(frames, OllamaClient(cfg["llm"], st), st, cfg["risk"])
    print(f"Selesai: {len(st.meeting_scores())} rapat latihan dinilai.")


if __name__ == "__main__":
    main()
