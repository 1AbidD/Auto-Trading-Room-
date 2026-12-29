"""Cek pola rollover & DST HistData XAUUSD M1 di setiap tahun 2020..2026 (melawan jadwal NFP 08:30 ET!)."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

RAW_DIR = Path(r"d:\trading + github\riset\fase1_data\external\histdata_raw")
OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
NY_TZ = ZoneInfo("America/New_York")

# Cek 1 NFP musim panas (Jul/Aug/Sep) dan 1 NFP musim dingin (Jan/Feb) + 1 gap Maret/Okt per tahun 2020..2026!
NFP_CHECKS = [
    # (tag, date_str, label)
    ("2020", "2020-01-10", "2020_winter"),
    ("2020", "2020-03-06", "2020_pre_us_dst"),
    ("2020", "2020-07-02", "2020_summer"),  # Thu July 2 (July 3 holiday)
    ("2020", "2020-09-04", "2020_summer2"),
    ("2021", "2021-01-08", "2021_winter"),
    ("2021", "2021-07-02", "2021_summer"),
    ("2021", "2021-09-03", "2021_summer2"),
    ("2022", "2022-01-07", "2022_winter"),
    ("2022", "2022-07-08", "2022_summer"),
    ("2022", "2022-09-02", "2022_summer2"),
    ("2023", "2023-01-06", "2023_winter"),
    ("2023", "2023-07-07", "2023_summer"),
    ("2023", "2023-09-01", "2023_summer2"),
    ("2024", "2024-01-05", "2024_winter"),
    ("2024", "2024-07-05", "2024_summer"),
    ("2024", "2024-09-06", "2024_summer2"),
    ("2025", "2025-01-10", "2025_winter"),
    ("2025", "2025-07-03", "2025_summer"),
    ("2025", "2025-09-05", "2025_summer2"),
]

# Also check rollover mode by month for each year 2020..2025!
report = {"rollover_mode_by_year_month": {}, "nfp_offset_by_year": []}
for y in range(2020, 2026):
    zp = RAW_DIR / f"HISTDATA_ASCII_XAUUSD_M1_{y}.zip"
    with zipfile.ZipFile(zp, "r") as zf:
        cname = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
        with zf.open(cname) as f:
            df = pd.read_csv(f, sep=";", header=None, names=["dt_raw", "open", "high", "low", "close", "vol"])
    dt = pd.to_datetime(df["dt_raw"], format="%Y%m%d %H%M%S", utc=True)
    ep = ((dt - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")
    df["dt"] = dt
    df["ep"] = ep
    df = df.sort_values("ep").reset_index(drop=True)

    # Daily rollover (gap 50..90 min)
    diffs = df["ep"].diff()
    rm = (diffs >= 3000) & (diffs <= 5400)
    ev = pd.DataFrame({"prev": df["dt"].shift(1)[rm].values, "curr": df["dt"][rm].values})
    ev["ym"] = ev["prev"].dt.strftime("%Y-%m")
    ev["pair"] = ev["prev"].dt.strftime("%H:%M") + "->" + ev["curr"].dt.strftime("%H:%M")
    for ym, g in ev.groupby("ym"):
        report["rollover_mode_by_year_month"][ym] = g["pair"].value_counts().head(2).to_dict()

    # Check NFP spikes in 07:00..11:00 raw window (around 08:30 EST/EDT)
    df["dstr"] = df["dt"].dt.strftime("%Y-%m-%d")
    df["rng"] = df["high"] - df["low"]
    for tag, ds, lbl in NFP_CHECKS:
        if tag != str(y):
            continue
        yy, mm, dd = map(int, ds.split("-"))
        nfp_utc = pd.Timestamp(yy, mm, dd, 8, 30, tz=NY_TZ).tz_convert("UTC")
        sub = df[(df["dstr"] == ds) & (df["dt"].dt.hour >= 7) & (df["dt"].dt.hour <= 10)]
        if len(sub) == 0:
            continue
        # Resample to 5-min bins around 07:00..10:55
        sub = sub.copy()
        sub["b5"] = (sub["ep"] // 300) * 300
        g5 = sub.groupby("b5").agg(h=("high", "max"), l=("low", "min"))
        g5["rng"] = g5["h"] - g5["l"]
        peak_ep = int(g5["rng"].idxmax())
        peak_dt = pd.to_datetime(peak_ep, unit="s", utc=True)
        imp_off = round((peak_dt - nfp_utc).total_seconds() / 3600.0, 2)
        report["nfp_offset_by_year"].append({
            "label": lbl,
            "date": ds,
            "nfp_utc": nfp_utc.strftime("%H:%M"),
            "peak_raw_hm": peak_dt.strftime("%H:%M"),
            "peak_rng_usd": round(float(g5["rng"].max()), 2),
            "implied_histdata_offset_hours": imp_off,
        })

p = OUT_DIR / "audit_histdata_dst_all_years.json"
p.write_text(json.dumps(report, indent=2), encoding="utf-8")
print("=== NFP OFFSET BY YEAR (HISTDATA RAW) ===")
for r in report["nfp_offset_by_year"]:
    print(f"  {r['label']:16s} {r['date']} (NFP={r['nfp_utc']} UTC) -> peak_raw={r['peak_raw_hm']} (${r['peak_rng_usd']:5.2f}) => offset={r['implied_histdata_offset_hours']:+.1f}h")
print("\n=== ROLLOVER BY YEAR-MONTH (MARCH / OCT / NOV / JUL) ===")
for ym, vc in sorted(report["rollover_mode_by_year_month"].items()):
    if ym.endswith(("-01", "-03", "-07", "-10", "-11")):
        print(f"  {ym}: {vc}")
