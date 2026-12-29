"""
Fase 1 — Uji Jam Atomik (NFP 08:30 ET + Yahoo GC=F 1H True UTC) untuk membuktikan
offset UTC sesungguhnya dari HFM `XAUUSD_M5.csv` DAN `HistData.com XAUUSD M1` di semua musim!

Fakta jadwal rilis US NFP (Bureau of Labor Statistics):
- Selalu rilis pukul 08:30 America/New_York pada hari Jumat pertama bulan:
  * EDT (Maret–Oktober): 12:30 UTC
  * EST (November–Februari): 13:30 UTC
- Pada menit rilis NFP, bar 5-menit mengalami lonjakan range (high-low) ekstrem yang tak mungkin salah!

Kita juga cek korelasi return H1 terhadap Yahoo Finance `GC=F` (True UTC) di setiap musim!
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

DATA_DIR = Path(r"d:\trading + github\hfm_trading_bot\ml_pipeline\data")
OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
RAW_DIR = OUT_DIR / "external" / "histdata_raw"
NY_TZ = ZoneInfo("America/New_York")


def fetch_yahoo_gcf_1h() -> pd.DataFrame:
    # Yahoo GC=F 1h tersedia untuk ~2 tahun terakhir
    p1 = int(pd.Timestamp("2025-08-25", tz="UTC").timestamp())
    p2 = int(pd.Timestamp("2026-06-05", tz="UTC").timestamp())
    r = requests.get(
        "https://query1.finance.yahoo.com/v8/finance/chart/GC=F",
        params={"period1": p1, "period2": p2, "interval": "1h"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20,
    )
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({"time_utc": res["timestamp"], "open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"]}).dropna()
    df["time_utc"] = df["time_utc"].astype("int64")
    # Snap ke jam penuh jika perlu
    df["dt_utc"] = pd.to_datetime(df["time_utc"], unit="s", utc=True)
    return df.drop_duplicates("time_utc").sort_values("time_utc")


def load_histdata_raw_m5(years_tags: list[str]) -> pd.DataFrame:
    """Load HistData M1 TANPA offset (+0h), simpan timestamp mentah `dt_raw` dan epoch mentah."""
    frames = []
    for tag in years_tags:
        zp = RAW_DIR / f"HISTDATA_ASCII_XAUUSD_M1_{tag}.zip"
        with zipfile.ZipFile(zp, "r") as zf:
            cname = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
            with zf.open(cname) as f:
                df = pd.read_csv(f, sep=";", header=None, names=["dt_raw", "open", "high", "low", "close", "vol"])
                frames.append(df)
    full = pd.concat(frames, ignore_index=True)
    dt = pd.to_datetime(full["dt_raw"], format="%Y%m%d %H%M%S", utc=True)
    full["raw_epoch"] = ((dt - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")
    full["bin_t"] = (full["raw_epoch"] // 300) * 300
    g = full.sort_values("raw_epoch").groupby("bin_t", sort=True)
    return pd.DataFrame({
        "raw_epoch": g["bin_t"].first(),
        "open": g["open"].first(),
        "high": g["high"].max(),
        "low": g["low"].min(),
        "close": g["close"].last(),
    }).reset_index(drop=True)


def check_nfp_spike(df_m5: pd.DataFrame, epoch_col: str, dates_ny: list[str], label: str) -> list[dict]:
    """Cari bar M5 dengan range (H-L) terbesar di sekitar jam NFP (11:00..18:00 raw) pada tiap tanggal NFP."""
    d = df_m5.copy()
    d["dt"] = pd.to_datetime(d[epoch_col], unit="s", utc=True)
    d["date_str"] = d["dt"].dt.strftime("%Y-%m-%d")
    d["range_usd"] = d["high"] - d["low"]
    rows = []
    for ds in dates_ny:
        y, m, day = map(int, ds.split("-"))
        nfp_utc = pd.Timestamp(y, m, day, 8, 30, tz=NY_TZ).tz_convert("UTC")
        sub = d[d["date_str"] == ds].copy()
        if len(sub) == 0:
            continue
        # Cari bar M5 dengan range terbesar pada hari tersebut (khusus jam aktif)
        top = sub.sort_values("range_usd", ascending=False).head(3)
        best = top.iloc[0]
        raw_minus_true_utc_h = round((best["dt"] - nfp_utc).total_seconds() / 3600.0, 2)
        rows.append({
            "source": label,
            "nfp_date": ds,
            "true_nfp_utc": nfp_utc.strftime("%H:%M UTC"),
            "peak_bar_raw_hm": best["dt"].strftime("%H:%M"),
            "peak_range_usd": round(float(best["range_usd"]), 2),
            "implied_offset_raw_minus_utc_hours": raw_minus_true_utc_h,
        })
    return rows


def best_h1_lag(src_m5: pd.DataFrame, epoch_col: str, gcf_h1: pd.DataFrame, ws: str, we: str) -> dict:
    # Resample src_m5 to H1 on raw_epoch
    d = src_m5.copy()
    d["h1_t"] = (d[epoch_col] // 3600) * 3600
    g = d.sort_values(epoch_col).groupby("h1_t")["close"].last()
    t0 = int(pd.Timestamp(ws, tz="UTC").timestamp()) - 8 * 3600
    t1 = int(pd.Timestamp(we + " 23:59:59", tz="UTC").timestamp()) + 8 * 3600
    s_src = g[(g.index >= t0) & (g.index <= t1)]
    r_src = np.log(s_src / s_src.shift(1)).dropna()

    t0_u = int(pd.Timestamp(ws, tz="UTC").timestamp())
    t1_u = int(pd.Timestamp(we + " 23:59:59", tz="UTC").timestamp())
    s_gcf = gcf_h1[(gcf_h1["time_utc"] >= t0_u) & (gcf_h1["time_utc"] <= t1_u)].set_index("time_utc")["close"]
    r_gcf = np.log(s_gcf / s_gcf.shift(1)).dropna()

    best = (-2.0, None, 0)
    for lag_h in range(-8, 9):
        sh = r_src.copy()
        sh.index = sh.index - lag_h * 3600
        both = pd.concat([sh.rename("a"), r_gcf.rename("b")], axis=1).dropna()
        if len(both) < 20:
            continue
        r = float(both["a"].corr(both["b"]))
        if r > best[0]:
            best = (r, lag_h, len(both))
    return {"best_offset_raw_minus_utc_hours": best[1], "pearson_r": round(best[0], 5), "n_hours": best[2]}


def main() -> None:
    hfm = pd.read_csv(DATA_DIR / "XAUUSD_M5.csv")
    hd = load_histdata_raw_m5(["2025", "202601", "202602", "202603", "202604", "202605"])
    gcf = fetch_yahoo_gcf_1h()

    # Tanggal rilis US NFP (Jumat pertama tiap bulan) dalam periode pra-holdout overlap!
    nfp_dates = [
        "2025-09-05",  # EDT -> 12:30 UTC
        "2025-10-03",  # EDT -> 12:30 UTC
        "2025-11-07",  # EST -> 13:30 UTC
        "2025-12-05",  # EST -> 13:30 UTC
        "2026-01-09",  # EST -> 13:30 UTC (2nd Fri? cek juga 2026-01-02)
        "2026-02-06",  # EST -> 13:30 UTC
        "2026-03-06",  # EST -> 13:30 UTC (sebelum US DST 8 Mar)
        "2026-04-03",  # EDT -> 12:30 UTC (Good Friday -> cek juga 2026-05-01)
        "2026-05-01",  # EDT -> 12:30 UTC
    ]

    windows = [
        ("summer_2025_sep_oct", "2025-09-01", "2025-10-24"),
        ("dst_gap_oct_2025", "2025-10-26", "2025-11-01"),
        ("winter_2025_2026", "2025-11-05", "2026-03-06"),
        ("dst_gap_mar_2026", "2026-03-09", "2026-03-27"),
        ("summer_2026_apr_may", "2026-03-30", "2026-05-31"),
    ]

    # Cek rollover HistData raw juga (untuk lihat jam rollover HistData di musim panas vs dingin!)
    hd_t = hd["raw_epoch"].sort_values()
    hd_dt = pd.to_datetime(hd_t, unit="s", utc=True)
    hd_d = hd_t.diff()
    hd_rm = (hd_d >= 3000) & (hd_d <= 5400)
    hd_ev = pd.DataFrame({"prev": hd_dt.shift(1)[hd_rm].values, "curr": hd_dt[hd_rm].values})
    hd_ev["ym"] = hd_ev["prev"].dt.strftime("%Y-%m")
    hd_ev["pair"] = hd_ev["prev"].dt.strftime("%H:%M") + "->" + hd_ev["curr"].dt.strftime("%H:%M")
    hd_roll_by_m = {ym: g["pair"].mode().iloc[0] for ym, g in hd_ev.groupby("ym")}

    res = {
        "nfp_atomic_clock_hfm": check_nfp_spike(hfm, "time", nfp_dates, "HFM_raw"),
        "nfp_atomic_clock_histdata": check_nfp_spike(hd, "raw_epoch", nfp_dates, "HistData_raw"),
        "yahoo_gcf_1h_lag_proof": {
            wn: {
                "window": f"{ws}..{we}",
                "HFM_raw_vs_Yahoo_UTC": best_h1_lag(hfm, "time", gcf, ws, we),
                "HistData_raw_vs_Yahoo_UTC": best_h1_lag(hd, "raw_epoch", gcf, ws, we),
            }
            for wn, ws, we in windows
        },
        "histdata_raw_rollover_by_month": hd_roll_by_m,
    }
    p = OUT_DIR / "audit_atomic_clock_proof.json"
    p.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
