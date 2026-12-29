"""Inspect HistData XAUUSD download pages & HuggingFace license metadata."""
from __future__ import annotations

import json
import re
from pathlib import Path
import requests

OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

r = requests.get(
    "https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/xauusd",
    headers=HEADERS,
    timeout=20,
)
print(f"HistData XAUUSD page status={r.status_code} len={len(r.text)}")
for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', r.text, flags=re.S | re.I):
    href = m.group(1)
    txt = re.sub(r"<[^>]+>", "", m.group(2)).strip()
    if "xauusd" in href.lower() or re.search(r"20[12]\d", txt):
        print(f"  {txt:35s} -> {href}")

# Also inspect one year page (e.g. 2025) to check if there's any CAPTCHA/anti-bot gate or clean form
r25 = requests.get(
    "https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/xauusd/2025",
    headers=HEADERS,
    timeout=20,
)
print(f"\nHistData 2025 page status={r25.status_code} len={len(r25.text)}")
has_captcha = bool(re.search(r"captcha|turnstile|recaptcha|hcaptcha|verify you are human", r25.text, flags=re.I))
print("  has_captcha_terms:", has_captcha)
for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', r25.text, flags=re.S | re.I):
    href = m.group(1)
    txt = re.sub(r"<[^>]+>", "", m.group(2)).strip()
    if "xauusd" in href.lower() or "2025" in txt or "download" in txt.lower():
        if len(txt) < 80:
            print(f"  {txt:40s} -> {href}")
forms = re.findall(r"<form[^>]*>.*?</form>", r25.text, flags=re.S | re.I)
print(f"  forms found: {len(forms)}")
for i, fm in enumerate(forms):
    if "tk" in fm or "get.php" in fm or "download" in fm.lower():
        print(f"  FORM[{i}]:", re.sub(r"\s+", " ", fm)[:500])

# Print HF metadata from probe json
print("\n=== FULL HF PROBE ===")
d = json.loads((OUT_DIR / "external_sources_probe.json").read_text(encoding="utf-8"))
for k, v in d.items():
    if "huggingface" in k:
        print("KEY:", k)
        print(v.get("preview", ""))
