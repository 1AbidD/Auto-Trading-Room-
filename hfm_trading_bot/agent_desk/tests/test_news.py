from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from desk import news, office_workflow, runner, store, web


def rss(*items) -> bytes:
    rows = "".join(f"<item><title>{t}</title><guid>{g}</guid><pubDate>{d}</pubDate><source url='x'>FXStreet</source></item>"
                   for g, t, d in items)
    return f"<rss><channel>{rows}</channel></rss>".encode()


OLD, NEW = "Thu, 31 Dec 2026 01:00:00 GMT", "Fri, 01 Jan 2027 04:00:00 GMT"
CAL = json.dumps([{"title": "CPI m/m", "country": "USD", "date": "2027-01-13T08:30:00-05:00",
                   "impact": "High", "forecast": "0.3%", "previous": "0.2%"}]).encode()


def test_meeting_reads_the_newest_headlines_of_the_last_day(monkeypatch):
    urls = []

    def get(url, timeout):
        urls.append(url)
        return rss(("a", "Old gold story", OLD), ("b", "Gold jumps", NEW))

    monkeypatch.setattr(news, "_get", get)
    want = ["[LIVE WIRE] Gold jumps", "[LIVE WIRE] Old gold story"]
    assert news.headlines("XAUUSD") == want and "when:1d" in urls[0]
    got = office_workflow.check_news("XAUUSD", datetime.now(timezone.utc))["items"]
    assert [i for i in got if "LIVE WIRE" in i] == want
    assert [i for i in web._live_news_items("XAUUSD") if "LIVE WIRE" in i] == want


def test_log_keeps_publish_time_and_first_seen_and_survives_a_dead_feed(tmp_path, monkeypatch):
    st = store.Store(tmp_path)

    def get(url, timeout):
        if url == news.CALENDAR:
            return CAL
        if "federalreserve" in url:
            raise OSError("down")
        return rss(("b", "Gold jumps", NEW))

    monkeypatch.setattr(news, "_get", get)
    first = news.record(st, seen=1000.0)
    assert first["new"] == 2 and list(first["failed"]) == ["fed"]  # the same story in every search is one row

    monkeypatch.setattr(news, "_get", lambda url, timeout: CAL.replace(b"0.3%", b"0.4%") if url == news.CALENDAR
                        else rss(("b", "Gold jumps, edited", OLD)))
    assert news.record(st, seen=2000.0)["new"] == 1  # only the changed forecast; history is never rewritten

    with st._c() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM news_log ORDER BY seen, source")]
    story = next(r for r in rows if r["title"] == "Gold jumps")
    assert story["published"] == datetime(2027, 1, 1, 4, tzinfo=timezone.utc).timestamp() and story["seen"] == 1000.0
    assert json.loads(story["detail"])["publisher"] == "FXStreet"
    cal = [r for r in rows if r["source"] == "calendar"]
    assert [json.loads(r["detail"])["forecast"] for r in cal] == ["0.3%", "0.4%"]
    assert cal[0]["published"] == datetime(2027, 1, 13, 13, 30, tzinfo=timezone.utc).timestamp()
    assert st.news_status() == {"rows": 3, "last_seen": 2000.0}


def test_news_log_command_reports_failure_when_every_feed_is_down(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(runner, "load_config", lambda p: {"_runtime": str(tmp_path), "mode": "SIGNAL"})
    monkeypatch.setattr(runner, "Analyzer", lambda cfg, st: None)
    monkeypatch.setattr(news, "_get", lambda url, timeout: CAL if url == news.CALENDAR else rss(("b", "Gold jumps", NEW)))
    assert runner.main(["news-log"]) == 0 and '"new": 2' in capsys.readouterr().out

    def down(url, timeout):
        raise OSError("offline")

    monkeypatch.setattr(news, "_get", down)
    assert runner.main(["news-log"]) == 1


@pytest.mark.parametrize("bad", [b"<html>blocked", b"[]", b"{}"])
def test_a_feed_that_changed_format_counts_as_failed(tmp_path, monkeypatch, bad):
    monkeypatch.setattr(news, "_get", lambda url, timeout: bad)
    out = news.record(store.Store(tmp_path))
    assert out["new"] == 0 and set(out["failed"]) == {*news.FEEDS, "calendar"}


def test_news_room_screen_shows_newest_gold_news_and_the_next_big_usd_release(tmp_path):
    st = store.Store(tmp_path)

    def row(uid, source, title, published, **detail):
        return {"uid": uid, "source": source, "title": title, "published": published, "detail": detail}

    gold = next(iter(news.FEEDS))
    st.add_news([row(f"g{i}", gold, f"Gold {i}", 1000.0 + i) for i in range(5)]
                + [row("btc", "bitcoin", "Not gold", 1900.0),
                   row("past", "calendar", "Past CPI", 1500.0, country="USD", impact="High"),
                   row("low", "calendar", "Small one", 2100.0, country="USD", impact="Low"),
                   row("eur", "calendar", "ECB", 2200.0, country="EUR", impact="High"),
                   row("nfp", "calendar", "Payrolls", 2300.0, country="USD", impact="High")], seen=1.0)
    board = st.news_board(now=2000.0)
    assert [h["title"] for h in board["headlines"]] == ["Gold 4", "Gold 3", "Gold 2"]
    assert board["next_event"] == {"title": "Payrolls", "published": 2300.0}
    assert store.Store(tmp_path / "empty").news_board(now=2000.0) == {"headlines": [], "next_event": None}
