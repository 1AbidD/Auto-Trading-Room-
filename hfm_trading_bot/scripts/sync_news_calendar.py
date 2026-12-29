"""
scripts/sync_news_calendar.py
================================
Auto-sync kalender berita dari feed JSON ForexFactory yang dipakai luas
oleh komunitas EA/bot trading (nfs.faireconomy.media/ff_calendar_thisweek.json).
Convert ke format NewsEvent kita, simpan ke config/news_calendar.json.

CATATAN PENTING:
    Feed ini TIDAK RESMI (bukan API resmi ForexFactory) -- bisa berubah
    format atau berhenti berfungsi sewaktu-waktu tanpa pemberitahuan.
    Kalau fetch gagal, kalender LAMA tetap dipakai (tidak dihapus) --
    bot tidak akan tiba-tiba kehilangan data karena satu kali fetch gagal.

Cara pakai:
    python -m scripts.sync_news_calendar
    python -m scripts.sync_news_calendar --symbols XAUUSD EURUSD

Disarankan dijadwalkan otomatis (mis. Windows Task Scheduler, tiap hari
jam 6 pagi) supaya kalender selalu ter-update tanpa perlu diisi manual.
"""

from __future__ import annotations

import argparse
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

import requests

from core.news_calendar import DEFAULT_CALENDAR_PATH, save_news_calendar
from core.risk_manager import NewsEvent


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("sync_news_calendar")

FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

# Simbol -> kode currency ForexFactory yang relevan. XAU/XAG bukan kode
# currency asli di feed, jadi di-mapping manual ke USD (paling dominan
# mempengaruhi harga emas/perak).
SYMBOL_CURRENCY_MAP: Dict[str, List[str]] = {
    "XAUUSD": ["USD"],
    "XAGUSD": ["USD"],
}


class NewsSyncError(Exception):
    """Base exception untuk error di layer sync kalender berita."""


def relevant_currencies(symbol: str) -> List[str]:
    """Currency ForexFactory yang relevan buat symbol tertentu."""
    symbol_upper = symbol.upper()
    if symbol_upper in SYMBOL_CURRENCY_MAP:
        return SYMBOL_CURRENCY_MAP[symbol_upper]
    if symbol_upper.startswith("XAU") or symbol_upper.startswith("XAG"):
        return ["USD"]
    if len(symbol_upper) == 6:
        return [symbol_upper[:3], symbol_upper[3:]]
    return []


def fetch_calendar_feed(url: str = FEED_URL, timeout: float = 15.0) -> list:
    """Ambil raw JSON dari feed. Raises NewsSyncError kalau gagal."""
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        raise NewsSyncError(f"Gagal fetch feed dari {url}: {e}") from e


def convert_to_news_events(raw_events: List[Dict[str, Any]], symbols: List[str]) -> List[NewsEvent]:
    """
    Convert raw entry feed ForexFactory ke NewsEvent kita. Cuma ambil
    high-impact DAN currency yang relevan ke symbol yang ditradingkan.
    """
    all_relevant = set()
    for s in symbols:
        all_relevant.update(relevant_currencies(s))

    events: List[NewsEvent] = []
    for item in raw_events:
        impact = str(item.get("impact", "")).strip().lower()
        if impact != "high":
            continue

        currency = str(item.get("country", "")).strip().upper()
        if all_relevant and currency not in all_relevant:
            continue

        date_str = item.get("date")
        if not date_str:
            continue

        try:
            event_time = datetime.fromisoformat(date_str)
            event_time = (
                event_time.replace(tzinfo=timezone.utc)
                if event_time.tzinfo is None
                else event_time.astimezone(timezone.utc)
            )
        except ValueError:
            logger.warning(f"Melewati event dengan format tanggal tidak dikenal: {date_str}")
            continue

        title = item.get("title", "Unknown Event")
        matched_symbols = [s for s in symbols if currency in relevant_currencies(s)]

        events.append(NewsEvent(
            name=f"{title} ({currency})",
            time_utc=event_time,
            impact="high",
            symbols=matched_symbols or symbols,
        ))

    return events


def sync(symbols: List[str], output_path: str = DEFAULT_CALENDAR_PATH, url: str = FEED_URL) -> int:
    """
    Jalankan sync penuh: fetch -> convert -> save. Kalau fetch gagal,
    kalender lama TIDAK disentuh (fail-safe, bukan fail-empty).

    Returns:
        Jumlah event yang berhasil disimpan (0 kalau fetch gagal).
    """
    logger.info(f"Fetching kalender berita dari {url} ...")
    try:
        raw_events = fetch_calendar_feed(url)
    except NewsSyncError as e:
        logger.error(f"{e}. Kalender LAMA (kalau ada) tetap dipakai, tidak dihapus.")
        return 0

    events = convert_to_news_events(raw_events, symbols)
    logger.info(f"{len(events)} event high-impact relevan (dari {len(raw_events)} total event di feed).")

    save_news_calendar(events, output_path)
    return len(events)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main() -> None:
    parser = argparse.ArgumentParser(description="Sync kalender berita dari feed ForexFactory (tidak resmi)")
    parser.add_argument("--symbols", nargs="+", default=["XAUUSD"], help="Symbol yang ditradingkan")
    parser.add_argument("--output", default=DEFAULT_CALENDAR_PATH)
    parser.add_argument("--url", default=FEED_URL)
    args = parser.parse_args()

    count = sync(args.symbols, args.output, args.url)
    if count > 0:
        logger.info(f"Kalender berita ter-update: {args.output} ({count} event)")


if __name__ == "__main__":
    main()