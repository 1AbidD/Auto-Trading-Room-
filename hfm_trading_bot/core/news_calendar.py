"""
core/news_calendar.py
========================
Load/save kalender berita dari file JSON lokal -- dipakai untuk:
    1. ComplianceGuard.check_news_blackout() di MainLoop (proteksi nyata,
       bukan cuma kerangka kosong -- sebelumnya run_bot.py tidak pernah
       kasih data berita apapun ke guard ini).
    2. Dashboard News tab -- tampilkan jadwal berita & status blackout aktif.

Format file (config/news_calendar.json):
    [
      {"name": "NFP Release", "time_utc": "2026-08-20T12:30:00+00:00",
       "impact": "high", "symbols": ["XAUUSD", "EURUSD"]},
      ...
    ]

Cara isi kalender ini:
    Manual dulu -- cek jadwal high-impact news (NFP, FOMC, CPI, dst) dari
    situs kalender ekonomi (mis. forexfactory.com/calendar), masukkan ke
    file JSON ini dengan waktu UTC. Bisa diupdate kapan saja, bot & dashboard
    baca ulang file ini tiap kali dibutuhkan (tidak di-cache).
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List

from core.risk_manager import NewsEvent


logger = logging.getLogger("news_calendar")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


DEFAULT_CALENDAR_PATH = "config/news_calendar.json"


class NewsCalendarError(Exception):
    """Base exception untuk error di layer kalender berita."""


def load_news_calendar(path: str = DEFAULT_CALENDAR_PATH) -> List[NewsEvent]:
    """
    Load kalender berita dari file JSON. Kalau file tidak ada, kembalikan
    list kosong (bot tetap jalan, cuma news blackout guard jadi tidak aktif
    -- warning dicatat sekali per pemanggilan supaya user sadar).

    Raises:
        NewsCalendarError: kalau file ADA tapi isinya bukan JSON valid.
    """
    p = Path(path)
    if not p.exists():
        logger.warning(
            f"File kalender berita '{path}' tidak ditemukan -- news blackout guard "
            f"TIDAK AKTIF (tidak ada event yang bisa dicek). Buat file ini untuk "
            f"mengaktifkan proteksi Clause 26 terkait rilis berita."
        )
        return []

    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise NewsCalendarError(f"File kalender berita '{path}' bukan JSON valid: {e}") from e

    events: List[NewsEvent] = []
    for item in raw:
        try:
            events.append(
                NewsEvent(
                    name=item["name"],
                    time_utc=datetime.fromisoformat(item["time_utc"]),
                    impact=item.get("impact", "high"),
                    symbols=item.get("symbols", []),
                )
            )
        except (KeyError, ValueError) as e:
            logger.warning(f"Melewati entry kalender berita tidak valid: {item} ({e})")

    return events


def save_news_calendar(events: List[NewsEvent], path: str = DEFAULT_CALENDAR_PATH) -> None:
    """Simpan list NewsEvent ke file JSON (dipakai kalau nanti ada UI edit kalender)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)

    data = [
        {
            "name": e.name,
            "time_utc": e.time_utc.isoformat(),
            "impact": e.impact,
            "symbols": e.symbols,
        }
        for e in events
    ]
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    logger.info(f"Kalender berita disimpan: {path} ({len(events)} event)")


# --------------------------------------------------------------------------- #
# Simulasi manual (jalankan: python -m core.news_calendar)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    from datetime import timedelta, timezone

    test_path = "/tmp/test_news_calendar.json"

    print("=== Load dari file yang belum ada (harus return list kosong + warning) ===")
    events = load_news_calendar("/tmp/nonexistent_calendar.json")
    assert events == []
    print("OK\n")

    print("=== Save lalu load kembali ===")
    now = datetime.now(timezone.utc)
    sample_events = [
        NewsEvent(name="NFP Release", time_utc=now + timedelta(hours=2), impact="high", symbols=["XAUUSD"]),
        NewsEvent(name="ECB Rate Decision", time_utc=now + timedelta(days=1), impact="high", symbols=["EURUSD"]),
    ]
    save_news_calendar(sample_events, test_path)
    reloaded = load_news_calendar(test_path)
    assert len(reloaded) == 2
    assert reloaded[0].name == "NFP Release"
    print(f"Reloaded {len(reloaded)} event: {reloaded}\n")

    print("SEMUA TEST LULUS.")