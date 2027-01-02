"""Headlines for the meeting, and a dated news log the AI can later be trained on.

`published` is the time the source gives, `seen` is when we first read it. Rows are never
rewritten: a changed forecast or an edited story must not leak back into the past.
Google keeps only the date of older stories, so an hour that is not logged is lost for good.
"""
from __future__ import annotations

import json
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

GOOGLE = "https://news.google.com/rss/search?q={}+when:1d&hl=en-US&gl=US&ceid=US:en"
CALENDAR = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FEEDS = {
    **{q: GOOGLE.format(q) for q in (
        "gold+price+-22K+-24K+-jewellery+-%22gold+rate%22", "Federal+Reserve", "inflation+OR+CPI+OR+payrolls",
        "dollar+OR+treasury+yields", "war+OR+sanctions+OR+ceasefire",
        "crude+oil", "stock+market", "bitcoin", "ECB+OR+BOJ",
        "EUR%2FUSD", "GBP%2FUSD", "USD%2FJPY", "silver+price", "copper+price")},
    "fed": "https://www.federalreserve.gov/feeds/press_all.xml",
}


def _get(url: str, timeout: float) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout) as r:
        return r.read()


def read_rss(source: str, url: str, timeout: float = 15) -> list[dict]:
    channel = ET.fromstring(_get(url, timeout)).find("./channel")
    if channel is None:
        raise ValueError("not an RSS feed")
    rows = []
    for it in channel.findall("item"):
        title, date = (it.findtext("title") or "").strip(), it.findtext("pubDate")
        if title and date:
            rows.append({"uid": it.findtext("guid") or it.findtext("link") or title, "source": source, "title": title,
                         "published": parsedate_to_datetime(date).timestamp(),
                         "detail": {"publisher": it.findtext("source"), "link": it.findtext("link")}})
    return rows


def read_calendar() -> list[dict]:
    events = json.loads(_get(CALENDAR, 15))
    if not isinstance(events, list) or not events:
        raise ValueError("calendar is empty or changed format")
    # forecast and previous are in the uid, so every revision becomes its own row
    return [{"uid": "|".join(str(e.get(k)) for k in ("date", "country", "title", "forecast", "previous")),
             "source": "calendar", "title": e["title"], "published": datetime.fromisoformat(e["date"]).timestamp(),
             "detail": {k: e.get(k) for k in ("country", "impact", "forecast", "previous")}} for e in events]


def headlines(ticker: str) -> list[str]:
    """Newest five of the last day. Google sorts by relevance, which served stories up to 69 hours old."""
    q = "spot+gold" if "XAU" in ticker.upper() else f"{ticker}+forex+market"
    rows = sorted(read_rss("live", GOOGLE.format(q), timeout=2.5), key=lambda r: -r["published"])
    return [f"[LIVE WIRE] {r['title']}" for r in rows[:5]]


def record(store, seen: float | None = None) -> dict:
    """Save everything not seen before. One dead feed never stops the others."""
    rows, failed = [], {}
    for name, read in {**{n: lambda n=n, u=u: read_rss(n, u) for n, u in FEEDS.items()}, "calendar": read_calendar}.items():
        try:
            rows += read()
        except Exception as e:
            failed[name] = f"{type(e).__name__}: {e}"
    return {"new": store.add_news(rows, time.time() if seen is None else seen), "failed": failed}
