"""Kalender berita harus di-sync harian; kalender basi memblokir order, bukan dianggap aman."""

import os
import subprocess
import time
from types import SimpleNamespace

import pytest

import Dashboard
from core.risk_manager import BlockReason, TradeBlockedError
from scripts import sync_news_calendar as snc

NFP = {"title": "NFP", "country": "USD", "date": "2026-01-09T08:30:00-05:00", "impact": "High"}


@pytest.fixture
def calendar(tmp_path, monkeypatch):
    path = tmp_path / "cal.json"
    path.write_text("[]", encoding="utf-8")
    os.utime(path, (time.time() - 48 * 3600,) * 2)
    monkeypatch.setattr(snc, "_last_try", 0.0)
    return path


def feed(monkeypatch, payload):
    calls = []
    monkeypatch.setattr(snc.requests, "get", lambda *a, **k: calls.append(1) or SimpleNamespace(
        raise_for_status=lambda: None, json=lambda: payload))
    return calls


def test_stale_calendar_is_synced_once(calendar, monkeypatch):
    calls = feed(monkeypatch, [NFP])
    assert [e.name for e in snc.fresh_news_calendar(str(calendar))] == ["NFP (USD)"]
    snc.fresh_news_calendar(str(calendar))
    assert len(calls) == 1


@pytest.mark.parametrize("payload", [[], {"error": "rate limited"}])
def test_bad_feed_blocks_orders_and_is_not_hammered(calendar, monkeypatch, payload):
    calls = feed(monkeypatch, payload)
    for _ in range(3):
        with pytest.raises(TradeBlockedError) as exc:
            snc.fresh_news_calendar(str(calendar))
        assert exc.value.reason == BlockReason.NEWS_BLACKOUT
    assert len(calls) == 1


def test_default_symbols_cover_every_traded_symbol():
    events = snc.convert_to_news_events([NFP], snc.DEFAULT_SYMBOLS)
    assert {"XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "#BTCUSD"} <= set(events[0].symbols)


def test_dashboard_sync_runs_the_script_and_reports_failure(monkeypatch):
    real_run = subprocess.run
    # --help: script benar-benar dijalankan (import harus jalan) tanpa menyentuh jaringan
    monkeypatch.setattr(Dashboard.subprocess, "run", lambda cmd, **kw: real_run([*cmd, "--help"], **kw))
    client = Dashboard.app.test_client()
    assert client.post("/api/news/sync").get_json()["returncode"] == 0

    monkeypatch.setattr(Dashboard.subprocess, "run",
                        lambda cmd, **kw: SimpleNamespace(returncode=1, stdout="", stderr="boom"))
    assert client.post("/api/news/sync").status_code == 500
