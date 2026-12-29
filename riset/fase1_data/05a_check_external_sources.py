"""
Fase 1 — Inspeksi Sumber Data Eksternal XAUUSD >=5 Tahun & Verifikasi Terms of Use / Lisensi Nyata.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import requests

OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def strip_html(html: str) -> str:
    txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    txt = re.sub(r"<[^>]+>", "\n", txt)
    lines = [re.sub(r"\s+", " ", l).strip() for l in txt.splitlines()]
    return "\n".join(l for l in lines if l)


def main() -> None:
    report: dict[str, Any] = {}

    # 1. HistData.com FAQ & XAUUSD page
    try:
        r_faq = requests.get("https://www.histdata.com/f-a-q/", headers=HEADERS, timeout=20)
        faq_txt = strip_html(r_faq.text)
        report["histdata_faq"] = {
            "url": r_faq.url,
            "status": r_faq.status_code,
            "text_full": faq_txt[:15000],
        }
    except Exception as e:
        report["histdata_faq"] = {"error": str(e)}

    try:
        r_xau = requests.get(
            "https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/xauusd",
            headers=HEADERS,
            timeout=20,
        )
        links = re.findall(r'href="([^"]*xauusd[^"]*)"[^>]*>([^<]+)<', r_xau.text, flags=re.I)
        report["histdata_xauusd_links"] = {
            "url": r_xau.url,
            "status": r_xau.status_code,
            "count": len(links),
            "items": [{"label": lbl.strip(), "href": href} for href, lbl in links],
        }
    except Exception as e:
        report["histdata_xauusd_links"] = {"error": str(e)}

    # 2. Dukascopy datafeed endpoint (bi5)
    try:
        # Dukascopy month is 0-indexed: 09 = October
        u_dk = "https://datafeed.dukascopy.com/datafeed/XAUUSD/2025/09/15/12h_ticks.bi5"
        r_dk = requests.get(u_dk, headers=HEADERS, timeout=20)
        report["dukascopy_datafeed_probe"] = {
            "url": u_dk,
            "status": r_dk.status_code,
            "content_type": r_dk.headers.get("Content-Type"),
            "bytes": len(r_dk.content),
            "first_16_hex": r_dk.content[:16].hex(),
        }
    except Exception as e:
        report["dukascopy_datafeed_probe"] = {"error": str(e)}

    # 3. Dukascopy website (cek apakah kena SSL mismatch / ISP block)
    for dk_u in [
        "https://www.dukascopy.com/swiss/english/about/terms-of-use/",
        "https://www.dukascopy.com/swiss/english/marketwatch/historical/",
    ]:
        try:
            r = requests.get(dk_u, headers=HEADERS, timeout=15)
            report[f"dukascopy_web_{dk_u.split('/')[-2]}"] = {"status": r.status_code, "url": r.url}
        except Exception as e:
            report[f"dukascopy_web_{dk_u.split('/')[-2]}"] = {"error": str(e)}

    # 4. HuggingFace API retry (dengan session)
    s = requests.Session()
    s.headers.update(HEADERS)
    for hf_url in [
        "https://huggingface.co/api/datasets/Nomancryinprod/xauusd-gold-price-historical-data-2004-2025",
        "https://huggingface.co/datasets/Nomancryinprod/xauusd-gold-price-historical-data-2004-2025/raw/main/README.md",
    ]:
        try:
            r = s.get(hf_url, timeout=20)
            report[hf_url] = {"status": r.status_code, "preview": r.text[:3000]}
        except Exception as e:
            report[hf_url] = {"error": str(e)}

    p = OUT_DIR / "external_sources_probe.json"
    p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved: {p}")

    # Print ringkas
    print("\n--- HISTDATA FAQ KEY LINES ---")
    if "text_full" in report.get("histdata_faq", {}):
        for line in report["histdata_faq"]["text_full"].splitlines():
            if any(k in line.lower() for k in ("free", "warranty", "risk", "sell", "est", "utc", "dst", "time", "format", "source", "copyright", "disclaimer", "gap", "bid")):
                print(" ", line[:200])

    print("\n--- HISTDATA XAUUSD YEARS ---")
    for it in report.get("histdata_xauusd_links", {}).get("items", []):
        print(f"  {it['label']:35s} -> {it['href']}")

    print("\n--- DUKASCOPY DATAFEED ---")
    print(" ", report.get("dukascopy_datafeed_probe"))
    print(" ", report.get("dukascopy_web_terms-of-use"))

    print("\n--- HUGGINGFACE ---")
    for k, v in report.items():
        if "huggingface" in k:
            print(" ", k, "->", str(v)[:400])


if __name__ == "__main__":
    main()
