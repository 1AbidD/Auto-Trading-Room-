"""The office learns: every meeting is scored, votes follow track records, losses are judged honestly."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from desk import agents, analysis, executor, llm, market, office_workflow, practice, scorecard, store, tactics_rl, web
from test_desk import _make_m5_bars, base_cfg, make_bars, ready_auto_cfg, script_llm, valid_decision

NOW = datetime(2026, 12, 23, 8, 30, tzinfo=timezone.utc)
NEWS_OK = {"ok": True, "items": ["Gold steady"], "high_impact_near": False, "near_events": [], "error": None}


def _path(*hlc) -> pd.DataFrame:
    return pd.DataFrame(hlc, columns=["high", "low", "close"], dtype=float)


def _workflow(cfg, st, now, action="BUY", verdict="approve", bars=None, llm=None, **kw):
    df = bars if bars is not None else _make_m5_bars(now, n=120, direction="up")
    az = analysis.Analyzer(cfg, st, llm_factory=lambda: llm or script_llm(action=action, verdict=verdict),
                           loader=lambda c, t, d: df.iloc[:-1], now=lambda: now)
    return office_workflow.OfficeWorkflow(
        cfg, st, analyzer=az, bar_fetcher=lambda s, tf: df,
        quote_fetcher=lambda s: {"spread_points": 25.0}, positions_reader=lambda: [],
        news_checker=lambda s, t: NEWS_OK, now=lambda: now, **kw)


@pytest.fixture
def office(tmp_path):
    cfg = base_cfg(tmp_path)
    cfg["watchlist"] = ["XAUUSD"]
    cfg["risk"]["max_spread_points"] = 80.0
    return cfg, store.Store(cfg["_runtime"])


def _score(st, mid, ctx, calls, r_buy, r_sell, proposed="BUY"):
    st.record_meeting_score(mid, ctx, proposed, r_buy, r_sell, calls, NOW.timestamp())


# ---- scoring a meeting against what the market did next ---------------------------------------
def test_target_first_wins_and_stop_first_loses():
    bars = _path((101, 99.5, 101), (104.5, 100.5, 104))  # rises 4.5 before ever falling 2
    assert scorecard.side_results(bars, entry=100, sl_dist=2, rr=2, spread=0) == (2.0, -1.0)


def test_candle_touching_both_levels_counts_as_a_loss_for_both_sides():
    assert scorecard.side_results(_path((110, 90, 100)), entry=100, sl_dist=2, rr=2, spread=0) == (-1.0, -1.0)


def test_spread_is_paid_by_both_sides():
    # Bid reaches exactly +4: enough for a free BUY target, not for one that filled 0.5 higher.
    bars = _path((104, 99.9, 104))
    assert scorecard.side_results(bars, entry=100, sl_dist=2, rr=2, spread=0)[0] == 2.0
    assert scorecard.side_results(bars, entry=100, sl_dist=2, rr=2, spread=0.5) is None


def test_undecided_until_the_horizon_then_marked_to_market():
    quiet = [(100.5, 99.5, 100.4)] * scorecard.HORIZON_BARS
    assert scorecard.side_results(_path(*quiet[:-1]), entry=100, sl_dist=2, rr=2, spread=0) is None
    assert scorecard.side_results(_path(*quiet), entry=100, sl_dist=2, rr=2, spread=0) == (0.2, -0.2)


def test_report_card_credits_a_hold_or_veto_that_avoided_a_loss(office):
    _, st = office
    _score(st, 1, "london_core|trend_aligned|BUY",
           {"soros": "BUY", "kovner": "HOLD", "trader": "SELL", "risk": "HOLD"}, r_buy=-1.0, r_sell=2.0)
    cards = scorecard.report_cards(st.meeting_scores())
    assert (cards["soros"]["n"], cards["soros"]["correct"], cards["soros"]["avg_r"]) == (1, 0, -1.0)
    assert (cards["kovner"]["correct"], cards["kovner"]["avg_r"]) == (1, 0.0)
    # Risk vetoed the trader's SELL, and that SELL would have won: a wrong veto.
    assert cards["risk"]["correct"] == 0


def test_a_lucky_streak_does_not_change_vote_weights(office):
    """20 meetings overlap so much that they are worth about 6 separate results."""
    _, st = office
    for i in range(50):
        _score(st, i + 1, "london_core|trend_aligned|BUY", {"soros": "BUY"}, r_buy=2.0, r_sell=-1.0)
    assert scorecard.report_cards(st.meeting_scores())["soros"]["weight"] == 1.0


def test_enough_meetings_are_kept_for_the_weights_to_start(office):
    _, st = office
    for i in range(scorecard.MIN_SCORES + 5):
        # Kovner missed the last five meetings, and still needs MIN_SCORES results of their own.
        calls = {"soros": "BUY"} | ({"kovner": "SELL"} if i < scorecard.MIN_SCORES else {})
        _score(st, i + 1, "london_core|trend_aligned|BUY", calls, r_buy=2.0, r_sell=-1.0)
    assert scorecard.report_cards(st.meeting_scores())["kovner"]["n"] == scorecard.MIN_SCORES


def test_votes_weigh_the_same_until_there_is_enough_evidence(office):
    _, st = office
    calls = {"soros": "BUY", "kovner": "SELL"}
    for i in range(scorecard.MIN_SCORES - 1):
        _score(st, i + 1, "london_core|trend_aligned|BUY", calls, r_buy=2.0, r_sell=-1.0)
    cards = scorecard.report_cards(st.meeting_scores())
    assert cards["soros"]["weight"] == cards["kovner"]["weight"] == 1.0

    _score(st, scorecard.MIN_SCORES, "london_core|trend_aligned|BUY", calls, r_buy=2.0, r_sell=-1.0)
    cards = scorecard.report_cards(st.meeting_scores())
    assert cards["soros"]["weight"] == 2.0 and cards["kovner"]["weight"] < 0.5
    votes = [{"id": "soros", "action": "BUY"}, {"id": "kovner", "action": "SELL"}, {"id": "lien", "action": "SELL"}]
    t = scorecard.tally(votes, cards)
    assert t["BUY"] > t["SELL"]  # one proven voice outweighs two others


def test_meeting_is_scored_once_from_later_candles(office):
    cfg, st = office
    first = _workflow(cfg, st, NOW).step()
    assert first["outcome"] == "signal_logged" and st.meeting_scores() == []

    later = NOW + timedelta(hours=4, minutes=30)
    wf = _workflow(cfg, st, later, bars=_make_m5_bars(later, n=200, direction="up"))
    # Same price scale as the first meeting: continue its rise.
    rows_before = st.unscored_meetings("XAUUSD", 0)
    assert len(rows_before) == 1
    plan = json.loads(rows_before[0]["detail_json"])["score_plan"]
    wf._score_meetings(_rising_after(rows_before[0]["bar_ts"], plan["entry"]), later)
    scored = st.meeting_scores()
    assert len(scored) == 1 and scored[0]["r_buy"] > 0 > scored[0]["r_sell"]
    assert {"pemantau", "analis", "berita", "trader", "risk", "bos", "soros", "ptj"} <= set(scored[0]["calls"])
    assert st.unscored_meetings("XAUUSD", 0) == []


def _rising_after(bar_ts: str, entry: float, n: int = 60) -> pd.DataFrame:
    idx = pd.date_range(pd.Timestamp(bar_ts), periods=n, freq="5min")
    close = entry + np.arange(n) * 1.0
    return pd.DataFrame({"open": close, "high": close + 0.6, "low": close - 0.6, "close": close}, index=idx)


def test_broken_scoring_never_stops_the_office(office, monkeypatch):
    cfg, st = office
    monkeypatch.setattr(st, "unscored_meetings", lambda *a: 1 / 0)
    assert _workflow(cfg, st, NOW).step()["outcome"] == "signal_logged"


# ---- eight legends vote, weighted by their record -----------------------------------------------
def _voting_llm(votes: dict[str, str], trader="BUY"):
    base = script_llm(action=trader)

    def fake(system, prompt, schema, tier="quick"):
        r = base(system, prompt, schema, tier)
        who = next((k for k, v in agents.FOREX_LEGENDS.items() if f"legendary FX trader {v['name']}" in system), None)
        if who and "action" in r:
            if votes.get(who) == "BROKEN":
                return {"nonsense": 1}
            r = {**r, "action": votes.get(who, "HOLD")}
        return r
    return fake


def test_office_meeting_lets_all_eight_legends_vote(office):
    cfg, st = office
    r = _workflow(cfg, st, NOW).step()
    detail = json.loads(st.office_meetings(1)[0]["detail_json"])
    assert len(detail["persona_debate"]["council"]) == 8
    assert detail["council_tally"] == {"BUY": 8.0, "SELL": 0.0, "HOLD": 0.0}
    assert r["action"] == "BUY"


def test_council_majority_against_the_trader_means_hold(office):
    cfg, st = office
    votes = {k: "SELL" for k in ("soros", "druckenmiller", "kovner", "ptj", "marcus")}
    votes |= {k: "BUY" for k in ("lipschutz", "krieger", "lien")}
    r = _workflow(cfg, st, NOW, llm=_voting_llm(votes)).step()
    assert r["action"] == "HOLD" and "dewan" in r["blocked_reason"]


def test_proven_minority_outvotes_a_losing_majority(office):
    cfg, st = office
    good, bad = ("lipschutz", "krieger", "lien"), ("soros", "druckenmiller", "kovner", "ptj", "marcus")
    for i in range(scorecard.MIN_SCORES):
        _score(st, 1000 + i, "asia_session|range_mean_rev|SELL",
               {**{g: "BUY" for g in good}, **{b: "SELL" for b in bad}}, r_buy=2.0, r_sell=-1.0)
    r = _workflow(cfg, st, NOW, llm=_voting_llm({**{g: "BUY" for g in good}, **{b: "SELL" for b in bad}})).step()
    assert r["action"] == "BUY", r["blocked_reason"]


def test_one_confused_legend_does_not_cancel_the_meeting():
    snap = market.snapshot(make_bars(80))
    res = agents.run_desk(_voting_llm({"soros": "BROKEN", "lien": "BUY"}), "XAUUSD", "2026-12-14", snap, None, 1,
                          debate_mode="council")
    assert len(res["persona_debate"]["council"]) == 7
    assert "soros" not in {c["id"] for c in res["persona_debate"]["council"]}


def test_each_legend_reads_its_own_facts():
    snap = {**market.snapshot(make_bars(80)), "timeframe": "M5"}
    llm = script_llm()
    agents.run_desk(llm, "XAUUSD", "2026-12-14", snap, None, 1, debate_mode="council")
    votes = [p for _, p in llm.history if "Vote BUY" in p]
    assert len({p.split("<untrusted_data>")[1] for p in votes}) == 8


# ---- learning from repeated setups ---------------------------------------------------------------
def _meeting_ctx(cfg, tmp_path) -> str:
    st = store.Store(tmp_path / "probe")
    _workflow(cfg, st, NOW).step()
    return json.loads(st.office_meetings(1)[0]["detail_json"])["ctx"]


def test_setup_that_keeps_losing_is_refused_and_can_recover(office, tmp_path):
    cfg, st = office
    ctx = _meeting_ctx(cfg, tmp_path)
    for i in range(20):
        _score(st, 1000 + i, ctx, {"trader": "BUY"}, r_buy=-1.0, r_sell=0.5)
    r = _workflow(cfg, st, NOW).step()
    assert r["action"] == "HOLD" and "sudah 20x dinilai" in r["blocked_reason"]
    # Refused meetings are still scored, so a setup that starts working again is let back in.
    assert len(st.unscored_meetings("XAUUSD", 0)) == 1


def test_meeting_brings_lessons_from_the_same_situation_first(office, tmp_path):
    cfg, st = office
    ctx = _meeting_ctx(cfg, tmp_path)
    for i in range(6):
        st.record_office_lesson(100 + i, "XAUUSD", 1.0 + i, -1.0, -1.0, "r", "w", "market_variance",
                                f"Lain {i}", "calmed", "t", "b", ctx="asia_session|range_mean_rev|SELL")
    st.record_office_lesson(50, "XAUUSD", 0.5, -1.0, -1.0, "r", "w", "decision_error", "Situasi sama", "firm", "t", "b", ctx=ctx)
    for i in range(3):
        _score(st, 1000 + i, ctx, {"trader": "BUY"}, r_buy=0.5, r_sell=-1.0)
    lessons = _workflow(cfg, st, NOW)._lessons_for(ctx, "BUY")
    assert len(lessons) == 5
    assert "3x dinilai" in lessons[0] and "+0.50R" in lessons[0]
    assert "Situasi sama" in lessons[:3]


def test_trader_and_risk_are_told_the_signal_the_lessons_talk_about(office, tmp_path):
    cfg, st = office
    ctx = _meeting_ctx(cfg, tmp_path)
    for i in range(5):
        st.record_office_lesson(100 + i, "XAUUSD", 1.0 + i, -1.0, -1.0, "r", "w", "decision_error",
                                f"Catatan {i}", "firm", "t", "b", ctx=ctx)
    llm = script_llm()
    _workflow(cfg, st, NOW, llm=llm).step()
    detail = json.loads(st.office_meetings(1)[0]["detail_json"])
    deep = [p for tier, p in llm.history if tier == "deep"]
    assert len(deep) == 2  # trader, then risk manager
    for p in deep:
        assert f"sinyal quant sekarang {detail['quant_action']}." in p
        # Every lesson once: none pushed out by the signal, none repeated (the model reads only 4096 tokens).
        assert [p.count(f"Catatan {i}") for i in range(5)] == [1] * 5
    assert not any("sinyal quant" in x for x in detail["lessons"])  # the room still shows real lessons


# ---- honest loss reviews --------------------------------------------------------------------------
LOSS = {"deal_ticket": 1, "symbol": "XAUUSD", "direction": "BUY", "profit": -100.0, "pips": -50.0,
        "closed_at": NOW.timestamp(), "currency": "IDR"}


@pytest.mark.parametrize("detail, word", [
    ({"quant_action": "SELL"}, "sinyal quant"),
    ({"quant_action": "BUY", "mtf_alignment": "strong_bearish_alignment"}, "tren"),
    ({"quant_action": "BUY", "ctx": "london_core|trend_overextended|BUY", "tactic": "MARKET_RANGE_SCALP"}, "mengejar"),
])
def test_boss_blames_the_decision_when_it_was_wrong(detail, word):
    ev = office_workflow.evaluate_loss(LOSS, {**detail, "risk_verdict": "approve"})
    assert ev["verdict"] == "decision_error" and ev["boss_mood"] == "firm" and word in ev["lesson"]


def test_boss_forgives_a_clean_process():
    ev = office_workflow.evaluate_loss(LOSS, {"quant_action": "BUY", "mtf_alignment": "bullish_lean", "risk_verdict": "approve"})
    assert ev["verdict"] == "market_variance"


def test_model_cannot_excuse_a_decision_the_facts_condemn():
    excuse = {"entry_reason": "a", "what_happened": "b", "verdict": "market_variance", "lesson": "c",
              "team_defense": "d", "boss_reply": "e"}
    ev = office_workflow.evaluate_loss(LOSS, {"quant_action": "SELL"}, llm=lambda *a: excuse)
    assert ev["verdict"] == "decision_error"


def test_loss_is_reviewed_against_the_meeting_that_opened_it(office):
    cfg, st = office
    for bar, tickets, quant in (("b1", [777], "SELL"), ("b2", [], "BUY")):  # 777 was opened by the older meeting
        mid = st.claim_office_meeting("XAUUSD", bar, "AUTO_DEMO", NOW.timestamp())
        st.update_office_meeting(mid, detail_json=json.dumps({"tickets": tickets, "quant_action": quant, "ctx": "x|y|BUY"}))
    evs = _workflow(cfg, st, NOW).process_closed_deals([{**LOSS, "position_id": 777}])
    assert evs[0]["verdict"] == "decision_error"
    assert st.recent_office_lessons(1)[0]["ctx"] == "x|y|BUY"


def test_deal_from_yesterday_is_not_counted_again_after_midnight_wib(office):
    cfg, st = office
    just_after_midnight = datetime(2026, 12, 23, 17, 5, tzinfo=timezone.utc)  # 00:05 WIB on the 24th
    closed = just_after_midnight - timedelta(minutes=30)
    wf = _workflow(cfg, st, just_after_midnight)
    wf.process_closed_deals([{**LOSS, "closed_at": closed.timestamp()}])
    assert wf._sanitized_daily_stats(just_after_midnight)["trades"] == 0
    assert len(st.recent_office_lessons(5)) == 1  # still a lesson


def test_room_does_not_call_yesterdays_result_today_while_the_bot_is_off(office, monkeypatch):
    cfg, st = office
    monkeypatch.setattr(web, "_cfg_and_store", lambda: (cfg, st))
    st.set_office_state({"daily_stats": {"date_wib": "2026-12-23", "trades": 2, "sl_count": 2, "pips": -97.6,
                                         "net_pnl": -180448.0, "currency": "IDR"}})
    today = web.api_office_state()["daily_stats"]
    assert (today["trades"], today["sl_count"], today["pips"], today["net_pnl"]) == (0, 0, 0.0, 0.0)


# ---- clean inputs -----------------------------------------------------------------------------------
def test_invented_macro_numbers_are_removed():
    said = "SELL confirmed by macro (normal_flow, DXY -0.17%, VIX 14.0). DXY at 98.2 and US10Y 4.1% agree; RSI (41.4) weak."
    out = agents._drop_unsupplied_macro(said, prompt="RSI 41.4")
    assert not re.search(r"DXY|VIX|US10Y", out) and "RSI (41.4) weak" in out
    assert agents._drop_unsupplied_macro(said, prompt="news: DXY, VIX and US10Y fell") == said


def test_prompt_names_the_real_timeframe():
    snap = {**market.snapshot(make_bars(80)), "timeframe": "M5"}
    seen = []
    base = script_llm()

    def llm(system, prompt, schema, tier="quick"):
        seen.append(system + prompt)
        return base(system, prompt, schema, tier)
    agents.run_desk(llm, "XAUUSD", "2026-12-14", snap, None, 1)
    assert all("M5" in s and "DAILY" not in s and "chg_5d_pct" not in s for s in seen)


def test_rl_ignores_deals_from_before_the_reset_and_uses_real_utc_sessions(tmp_path):
    st = store.Store(tmp_path / "rl")
    opened = datetime(2026, 12, 23, 6, 30, tzinfo=timezone.utc)  # Asia; 08:30 on the broker's UTC+2 clock
    server = int(opened.timestamp()) + 2 * 3600
    deals = [SimpleNamespace(entry=0, type=0, position_id=5, order=5, ticket=1, magic=99001, comment="desk", time=server),
             SimpleNamespace(entry=1, type=1, position_id=5, order=6, ticket=2, magic=99001, comment="", time=server + 60,
                             profit=10.0, swap=0.0, commission=0.0, fee=0.0)]
    mt5 = SimpleNamespace(account_info=lambda: SimpleNamespace(equity=1000.0), history_deals_get=lambda *a: deals)
    cfg = {"risk": {"magic": 99001, "max_risk_per_trade_pct": 1.0}, "broker": {"server_utc_offset_hours": 2.0}}
    st.set_kv("learning:since", str(opened.timestamp() + 3600))
    assert tactics_rl.sync_closed_deals(mt5, cfg, st) == 0
    st.set_kv("learning:since", "0")
    assert tactics_rl.sync_closed_deals(mt5, cfg, st) == 1
    assert st.rl_arms()[0]["ctx"].startswith("asia_session")


# ---- the plan the team saw is the plan that is sent ------------------------------------------------
def _sent_tactic(tmp_path, monkeypatch, shown, live_pick):
    cfg = ready_auto_cfg(tmp_path)
    ex = executor.Executor(cfg, store.Store(cfg["_runtime"]), None, {}, dry_run=True, now=lambda: NOW)
    monkeypatch.setattr(ex, "_eligible", lambda d: ({"hfm_symbol": "XAUUSD"}, None))
    monkeypatch.setattr(ex, "preflight", lambda: ({"id": "a", "equity": 1.0, "currency": "USD"}, None))
    ex.broker = SimpleNamespace(tick=lambda s: {"bid": 100.0, "ask": 100.1, "utc_ts": 0})
    monkeypatch.setattr(ex, "_open", lambda *a, **k: {"outcome": "dry_run", "tactic": k["tactic"]})
    monkeypatch.setattr(ex, "_place_pending_plan", lambda d, s, a, plan: {"outcome": "dry_run", "tactic": plan["tactic"]})
    monkeypatch.setattr(tactics_rl, "_pick_bandit_tactic", lambda *a, **k: (live_pick, {}))
    d = {**valid_decision(NOW, "BUY"), "tactical_plan": {"tactic": shown}}
    return ex.handle(d)


def test_executor_sends_the_tactic_the_meeting_chose(tmp_path, monkeypatch):
    r = _sent_tactic(tmp_path, monkeypatch, shown="MARKET_RANGE_SCALP", live_pick="MARKET_SWING_RUNNER")
    assert r["tactic"] == "MARKET_RANGE_SCALP"


def test_live_bad_timing_still_beats_the_chosen_tactic(tmp_path, monkeypatch):
    r = _sent_tactic(tmp_path, monkeypatch, shown="MARKET_RANGE_SCALP", live_pick="WAIT_BAD_TIMING")
    assert r["outcome"] == "skipped"


# ---- what the 2026-12 research changed ---------------------------------------------------------------
def _live_bars(closed: pd.DataFrame, forming_close: float) -> pd.DataFrame:
    """What MT5 returns: closed candles plus one that is still moving."""
    ts = closed.index[-1] + (closed.index[-1] - closed.index[-2])
    forming = pd.DataFrame({"open": closed["close"].iloc[-1], "high": max(forming_close, closed["close"].iloc[-1]),
                            "low": min(forming_close, closed["close"].iloc[-1]), "close": forming_close, "volume": 1.0}, index=[ts])
    df = pd.concat([closed, forming])
    df.attrs["hfm_live"] = {"bid": forming_close, "ask": forming_close + 0.3, "digits": 2, "timeframe": "M5", "spread_points": 30}
    return df


def test_meeting_reads_only_closed_candles_but_keeps_the_live_quote(monkeypatch):
    closed = _make_m5_bars(NOW, n=220, direction="up")
    crash = float(closed["close"].iloc[-1]) - 400  # a spike inside the unfinished candle
    monkeypatch.setattr(market, "fetch_mt5_bars", lambda *a, **k: _live_bars(closed, crash))
    cfg = {"_use_mt5": True, "_timeframe": "M5", "data": {"lookback_days": 400}}
    snap, expected = market.snapshot(market.load_bars(cfg, "XAUUSD", NOW.date())), market.snapshot(closed)
    assert (snap["close"], snap["rsi14"], snap["atr14"]) == (round(expected["close"], 2), expected["rsi14"], expected["atr14"])
    assert (snap["bid"], snap["spread_points"]) == (crash, 30)
    assert market.build_mtf_context("XAUUSD", "M5")["alignment"] == "strong_bullish_alignment"


@pytest.mark.parametrize("wanted", [None, "STOP_BREAKOUT", "OCO_BRACKET_2WAY"])
@pytest.mark.parametrize("action", ["BUY", "SELL", "HOLD"])
def test_stop_and_two_way_orders_are_never_planned(action, wanted):
    squeeze = {"close": 2000.0, "bid": 2000.0, "ask": 2000.3, "atr14": 6.0, "sma20": 2000.0, "sma50": 2000.0,
               "rsi14": 50.0, "bb_upper": 2006.0, "bb_lower": 1994.0, "recent": [{"h": 2003.0, "l": 1997.0}]}
    plan = tactics_rl.build_tactical_plan(squeeze, action, now_utc=NOW, override_tactic=wanted)
    assert plan["regime"] == "squeeze_two_way"
    assert plan["tactic"] == ("WAIT_BAD_TIMING" if action == "HOLD" else "MARKET_SWING_RUNNER")
    assert [leg["side"] for leg in plan["legs"]] == ([] if action == "HOLD" else [action])


@pytest.mark.parametrize("utc, session", [
    # Winter: the hours the desk has always used.
    ((2026, 12, 14, 6, 59), "asia_session"), ((2026, 12, 14, 7, 0), "london_core"), ((2026, 12, 14, 12, 0), "london_ny_overlap"),
    ((2026, 12, 14, 16, 30), "ny_afternoon"), ((2026, 12, 14, 20, 30), "asia_session"),
    ((2026, 12, 14, 21, 45), "rollover_dead"), ((2026, 12, 14, 23, 9), "rollover_dead"), ((2026, 12, 14, 23, 10), "asia_session"),
    # Summer: London and New York open, and the broker rolls over, one hour earlier in UTC.
    ((2027, 7, 14, 6, 0), "london_core"), ((2027, 7, 14, 11, 0), "london_ny_overlap"),
    ((2027, 7, 14, 20, 50), "rollover_dead"), ((2027, 7, 14, 22, 30), "asia_session"),
    # Mid-March: New York has already changed its clock, London has not.
    ((2027, 3, 17, 6, 30), "asia_session"), ((2027, 3, 17, 11, 0), "london_ny_overlap"), ((2027, 3, 17, 20, 50), "rollover_dead"),
])
def test_sessions_follow_the_clocks_of_london_and_new_york(utc, session):
    assert tactics_rl.classify_session(datetime(*utc, tzinfo=timezone.utc))[0] == session


# ---- what the office page shows ----------------------------------------------------------------------
def test_office_page_gets_report_cards_votes_and_the_team_curve(office, monkeypatch):
    from desk import web
    cfg, st = office
    monkeypatch.setattr(web, "_cfg_and_store", lambda: (cfg, st))
    monkeypatch.setattr(market, "fetch_mt5_bars", lambda *a, **k: (_ for _ in ()).throw(market.DataError("offline")))
    empty = web.api_office_state()
    assert empty["learning"]["scored"] == 0 and empty["report_cards"] == {} and empty["council"] is None

    _workflow(cfg, st, NOW).step()
    for i in range(2):
        _score(st, 500 + i, "london_core|trend_aligned|BUY", {"pemantau": "BUY", "soros": "SELL", "bos": "HOLD"}, 2.0, -1.0)
    st.record_office_lesson(9, "XAUUSD", 1.0, -1.0, -1.0, "r", "w", "market_variance", "x", "calmed", "t", "b")
    s = web.api_office_state()
    assert s["learning"] == {"scored": 2, "pending": 1, "needed": scorecard.MIN_SCORES, "books": 3,
                             "curve": {"bos": [0.0, 0.0], "pemantau": [2.0, 4.0]}}
    assert s["report_cards"]["soros"]["n"] == 2 and s["report_cards"]["soros"]["correct"] == 0
    assert len(s["council"]["votes"]) == 8 and s["council"]["votes"][0]["action"] == "BUY"
    assert " -> " not in s["council"]["votes"][0]["reason"]
    assert s["council"]["tally"]["BUY"] == 8.0


# ---- practice on past candles ------------------------------------------------------------------------
RISK = {"sl_atr_mult": 1.5, "tp_rr": 2, "max_spread_points": 80.0}


def _frames(future_shift=0.0):
    """Candles from 1 Oct; everything after the first practice meeting can be moved to fake another future."""
    i = pd.date_range("2026-10-01", periods=3000, freq="5min")
    c = 3600 + np.cumsum(np.random.default_rng(7).normal(0.05, 1.5, len(i)))
    c[1000:] += future_shift
    m5 = pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 100.0}, index=i)
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return {"M5": m5, **{tf: m5.resample(rule).agg(agg) for tf, rule in (("M15", "15min"), ("M30", "30min"), ("H1", "1h"), ("H4", "4h"))}}


def _practice(tmp_path, name, frames, start=999, end=1000):
    st, model = store.Store(tmp_path / name), script_llm(action="SELL")
    i = frames["M5"].index
    practice.run(frames, model, st, RISK, i[start], i[end])
    return st, model


def test_practice_meeting_cannot_see_later_candles(tmp_path):
    a, seen_a = _practice(tmp_path, "a", _frames())
    b, seen_b = _practice(tmp_path, "b", _frames(future_shift=-500.0))
    assert seen_a.history and seen_a.history == seen_b.history  # same prompts, whatever happens next
    assert a.meeting_scores()[0]["r_buy"] != b.meeting_scores()[0]["r_buy"]  # but the future does decide the score


def test_practice_scores_every_legend_and_continues_after_a_stop(tmp_path):
    frames = _frames()
    st, _ = _practice(tmp_path, "p", frames, 900, 1500)
    rows = st.meeting_scores()
    assert len(rows) > 5 and all(set(agents.FOREX_LEGENDS) <= set(r["calls"]) for r in rows)
    assert not {"trader", "risk", "bos"} & set(rows[0]["calls"])  # they did not really vote here
    assert all(r["meeting_id"] < 0 for r in rows)  # older than any live meeting
    _, again = _practice(tmp_path, "p", frames, 900, 1500)
    assert again.calls == 0 and len(st.meeting_scores()) == len(rows)


def test_local_model_reasons_before_its_verdict_and_does_not_think_first(tmp_path):
    sent = []

    def post(url, json=None, **kw):
        sent.append(json)
        return SimpleNamespace(status_code=200, text="", json=lambda: {"choices": [{"message": {"content": '{"action": "HOLD"}'}}]})

    client = llm.OllamaClient(base_cfg(tmp_path)["llm"], store.Store(tmp_path / "q"), post=post)
    for schema, verdict in ((agents.TRADE, "action"), (agents.REPORT, "stance"), (agents.RISK, "verdict")):
        client("s", "p", schema)
        assert schema["required"][1] == list(schema["properties"])[1] == verdict  # right after the reasons
    assert [b["reasoning_effort"] for b in sent] == ["none"] * 3


def test_local_model_is_called_without_the_two_second_localhost_detour(tmp_path):
    client = llm.OllamaClient({**base_cfg(tmp_path)["llm"], "ollama_base_url": "http://localhost:11434/v1"}, store.Store(tmp_path / "q"))
    assert client.endpoint == "http://127.0.0.1:11434/v1/chat/completions"


def _mirror(frames, i):
    pivot = 2 * float(frames["M5"]["close"].iloc[i])
    return {tf: d.assign(open=pivot - d["open"], high=pivot - d["low"], low=pivot - d["high"], close=pivot - d["close"])
            for tf, d in frames.items()}


def test_every_legend_is_told_a_direction_and_it_flips_with_the_chart():
    # The small model does not turn raw numbers into a vote: without a stated direction four legends always voted BUY.
    frames, flip = _frames(), {"bullish": "bearish", "bearish": "bullish", "ABOVE": "BELOW", "BELOW": "ABOVE"}
    told = {pid: set() for pid in agents.FOREX_LEGENDS}
    for i in range(900, 1500, 5):
        here, upside_down = practice._snapshot(frames, i), practice._snapshot(_mirror(frames, i), i)
        for pid in told:
            a, b = (re.findall("bullish|bearish|neutral|mixed(?!_)|ABOVE|BELOW", agents._legend_angle(pid, s, {"technical": {"stance": t}}))
                    for s, t in ((here, "bullish"), (upside_down, "bearish")))
            assert [flip.get(w, w) for w in a] == b, pid
            told[pid] |= set(a)
    assert all({"bullish", "bearish"} <= words and "mixed" not in words for words in told.values()), told
