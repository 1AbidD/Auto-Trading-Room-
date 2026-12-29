"""
Fase 1 — Audit Kebocoran Masa Depan (Look-Ahead Leakage) Kolom Makro (`dxy`, `us10y`, `vix`).

Memeriksa:
1. Keberadaan kolom makro di `XAUUSD_M5.csv` vs `XAUUSD_10Y_RL.csv.gz`.
2. Jam & menit persis (raw timestamp, true UTC, WIB) kapan nilai `dxy_close`, `us10y`, `vix`
   berubah tiap hari di `XAUUSD_10Y_RL.csv.gz` (slice M5, M15, H1, D1).
3. Pencocokan nilai aktual `dxy_close`, `us10y`, `vix` di `XAUUSD_10Y_RL.csv.gz` terhadap
   data resmi Yahoo Finance harian (`DX-Y.NYB`, `^TNX`, `^VIX`) pada periode pra-holdout
   untuk membuktikan apakah baris pada tanggal D memuat close hari D (BOCOR ~20-22 jam!),
   close hari D-1 (lagged), atau campuran/anomali saat transisi jam UTC vs server MT5.
4. Tidak menghitung return/sinyal emas pada blok 6 bulan terakhir.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

REPO_ROOT = Path(r"d:\trading + github")
DATA_DIR = REPO_ROOT / "hfm_trading_bot" / "ml_pipeline" / "data"
OUT_DIR = REPO_ROOT / "riset" / "fase1_data"


def fetch_yahoo_daily(symbol: str, start_ts: int, end_ts: int) -> pd.DataFrame:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    params = {"period1": start_ts, "period2": end_ts, "interval": "1d", "events": "history"}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    r = requests.get(url, params=params, headers=headers, timeout=20)
    r.raise_for_status()
    data = r.json()
    res = data["chart"]["result"][0]
    ts = res["timestamp"]
    closes = res["indicators"]["quote"][0]["close"]
    meta = res.get("meta", {})
    df = pd.DataFrame({"yahoo_ts": ts, "close": closes}).dropna()
    df["yahoo_dt_utc"] = pd.to_datetime(df["yahoo_ts"], unit="s", utc=True)
    # Tanggal bursa AS (America/New_York) dari timestamp Yahoo daily
    df["us_date"] = df["yahoo_dt_utc"].dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")
    df["utc_date"] = df["yahoo_dt_utc"].dt.strftime("%Y-%m-%d")
    df["meta_tz"] = meta.get("exchangeTimezoneName")
    df["meta_gmtoffset"] = meta.get("gmtoffset")
    return df


def analyze_change_times(df_tf: pd.DataFrame, col: str) -> dict[str, Any]:
    d = df_tf.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    dt = pd.to_datetime(d["time"], unit="s", utc=True)
    val = pd.to_numeric(d[col], errors="coerce")
    changed = (val != val.shift(1)) & val.notna() & val.shift(1).notna()
    ch_dt = dt[changed]
    ch_prev_dt = dt.shift(1)[changed]
    hm_counts = ch_dt.dt.strftime("%H:%M").value_counts().head(15).to_dict()
    hour_counts = ch_dt.dt.hour.value_counts().sort_index().to_dict()
    wd_counts = ch_dt.dt.day_name().value_counts().to_dict()

    # Pecah berdasarkan bulan untuk melihat apakah jam berubah ikut DST!
    by_ym = {}
    if len(ch_dt):
        tmp = pd.DataFrame({"dt": ch_dt})
        tmp["ym"] = tmp["dt"].dt.strftime("%Y-%m")
        tmp["hm"] = tmp["dt"].dt.strftime("%H:%M")
        for ym, g in tmp.groupby("ym"):
            by_ym[ym] = {"n": int(len(g)), "top_hm": g["hm"].value_counts().head(3).to_dict()}

    # Cek contoh 10 perubahan pertama pada periode pra-holdout
    samples = []
    idx_list = np.where(changed.values)[0][:10]
    for i in idx_list:
        samples.append({
            "prev_raw_ts": str(dt.iloc[i - 1]),
            "curr_raw_ts": str(dt.iloc[i]),
            "prev_val": float(val.iloc[i - 1]),
            "curr_val": float(val.iloc[i]),
        })

    return {
        "n_changes": int(changed.sum()),
        "top_raw_hm": hm_counts,
        "raw_hour_counts": {str(int(k)): int(v) for k, v in hour_counts.items()},
        "weekday_counts": wd_counts,
        "by_month_top_hm": by_ym,
        "first_10_changes": samples,
    }


def match_against_yahoo(
    df_tf: pd.DataFrame,
    col_rl: str,
    yh_df: pd.DataFrame,
    label: str,
    sample_start: str,
    sample_end: str,
) -> dict[str, Any]:
    """
    Untuk setiap hari D (pada tanggal kalender raw timestamp di RL), cek apakah nilai
    `col_rl` yang muncul pada jam pertama hari D (mis. 00:00 raw) dan jam 12:00 raw
    cocok dengan close Yahoo tanggal D (lag=0 -> BOCOR!), D-1 (lag=1), atau D-2 (lag=2).
    """
    d = df_tf.sort_values("time").drop_duplicates("time").copy()
    d["dt"] = pd.to_datetime(d["time"], unit="s", utc=True)
    d = d[(d["dt"] >= sample_start) & (d["dt"] <= sample_end)].copy()
    if len(d) == 0:
        return {"error": "empty sample range"}

    # Lookup tabel Yahoo berdasarkan us_date
    yh_sorted = yh_df.sort_values("us_date").drop_duplicates("us_date").reset_index(drop=True)
    yh_map = dict(zip(yh_sorted["us_date"], yh_sorted["close"].round(3)))
    yh_dates = list(yh_sorted["us_date"])
    date_to_pos = {dt_s: idx for idx, dt_s in enumerate(yh_dates)}

    # Ambil snapshot pertama tiap tanggal kalender raw (misal 00:00 atau 01:00) dan tengah hari (~12:00)
    d["raw_date"] = d["dt"].dt.strftime("%Y-%m-%d")
    matches = {"lag0_same_day_LEAK": 0, "lag1_prev_trading_day": 0, "lag2_two_days_ago": 0, "lag_neg1_next_day_LEAK": 0, "unmatched": 0}
    detailed_examples = []

    for raw_date, grp in d.groupby("raw_date"):
        if raw_date not in date_to_pos:
            continue
        pos = date_to_pos[raw_date]
        # Cek nilai yang muncul PALING AWAL pada tanggal raw_date (mis. 00:00/01:00)
        first_row = grp.iloc[0]
        val = round(float(first_row[col_rl]), 3)

        c0 = yh_map.get(yh_dates[pos])
        c_m1 = yh_map.get(yh_dates[pos - 1]) if pos - 1 >= 0 else None
        c_m2 = yh_map.get(yh_dates[pos - 2]) if pos - 2 >= 0 else None
        c_p1 = yh_map.get(yh_dates[pos + 1]) if pos + 1 < len(yh_dates) else None

        tol = 0.02  # toleransi pembulatan / sedikit revisi Yahoo
        tag = "unmatched"
        if c0 is not None and abs(val - c0) <= tol:
            tag = "lag0_same_day_LEAK"
        elif c_m1 is not None and abs(val - c_m1) <= tol:
            tag = "lag1_prev_trading_day"
        elif c_m2 is not None and abs(val - c_m2) <= tol:
            tag = "lag2_two_days_ago"
        elif c_p1 is not None and abs(val - c_p1) <= tol:
            tag = "lag_neg1_next_day_LEAK"
        matches[tag] += 1

        if len(detailed_examples) < 15:
            detailed_examples.append({
                "raw_date": raw_date,
                "first_bar_raw_ts": str(first_row["dt"]),
                "rl_value": val,
                "yahoo_D_close": c0,
                "yahoo_D_minus_1_close": c_m1,
                "yahoo_D_minus_2_close": c_m2,
                "matched": tag,
            })

    # Cek juga: pada saat perubahan nilai (jump) di intraday M5, nilai BARU itu milik tanggal Yahoo mana?
    d["val_r"] = pd.to_numeric(d[col_rl], errors="coerce").round(3)
    chg_mask = (d["val_r"] != d["val_r"].shift(1)) & d["val_r"].notna() & d["val_r"].shift(1).notna()
    jump_audit = []
    for row in d[chg_mask].head(20).itertuples():
        # Cari tanggal Yahoo mana yang close-nya paling dekat dengan row.val_r dalam ±5 hari
        bar_date = row.dt.strftime("%Y-%m-%d")
        best_match = None
        best_diff = 999.0
        for yh_d, yh_c in yh_map.items():
            # hanya tanggal dalam ±7 hari dari bar_date
            ddiff = (pd.Timestamp(bar_date) - pd.Timestamp(yh_d)).days
            if -5 <= ddiff <= 7:
                err = abs(row.val_r - yh_c)
                if err < best_diff:
                    best_diff = err
                    best_match = (yh_d, yh_c, ddiff)
        jump_audit.append({
            "bar_raw_ts": str(row.dt),
            "new_rl_val": float(row.val_r),
            "matched_yahoo_us_date": best_match[0] if best_match and best_diff <= 0.05 else None,
            "matched_yahoo_close": best_match[1] if best_match and best_diff <= 0.05 else None,
            "bar_date_minus_yahoo_date_days": int(best_match[2]) if best_match and best_diff <= 0.05 else None,
            "abs_err": round(float(best_diff), 4) if best_match else None,
        })

    return {
        "label": label,
        "sample_window": f"{sample_start} .. {sample_end}",
        "first_bar_of_day_matches": matches,
        "detailed_examples": detailed_examples,
        "intraday_jump_to_yahoo_date_audit": jump_audit,
    }


def main() -> None:
    report: dict[str, Any] = {}

    # 1. Cek kolom XAUUSD_M5.csv
    df_m5_cols = list(pd.read_csv(DATA_DIR / "XAUUSD_M5.csv", nrows=0).columns)
    df_m15_cols = list(pd.read_csv(DATA_DIR / "XAUUSD_M15.csv", nrows=0).columns)
    report["XAUUSD_M5_csv_columns"] = df_m5_cols
    report["XAUUSD_M5_csv_has_macro"] = any(c in df_m5_cols for c in ("dxy", "dxy_close", "us10y", "vix"))
    report["XAUUSD_M15_csv_columns"] = df_m15_cols

    # 2. Load XAUUSD_10Y_RL.csv.gz
    df_10y = pd.read_csv(DATA_DIR / "XAUUSD_10Y_RL.csv.gz")
    report["XAUUSD_10Y_RL_columns"] = list(df_10y.columns)

    macro_cols = ["dxy_close", "us10y", "vix"]
    report["change_time_analysis"] = {}
    for tf in ("M5", "M15", "H1", "D1"):
        sub = df_10y[df_10y["timeframe"] == tf]
        if len(sub) == 0:
            continue
        report["change_time_analysis"][tf] = {
            col: analyze_change_times(sub, col) for col in macro_cols if col in sub.columns
        }

    # 3. Tarik Yahoo Finance daily untuk periode pra-holdout (2025-09-01 s/d 2026-04-30)
    # (Aman jauh sebelum blok holdout 6 bulan terakhir!)
    start_ts = int(pd.Timestamp("2025-08-20", tz="UTC").timestamp())
    end_ts = int(pd.Timestamp("2026-05-10", tz="UTC").timestamp())
    yahoo_data: dict[str, pd.DataFrame] = {}
    yahoo_meta: dict[str, Any] = {}
    for key, sym in [("dxy_close", "DX-Y.NYB"), ("us10y", "^TNX"), ("vix", "^VIX")]:
        try:
            ydf = fetch_yahoo_daily(sym, start_ts, end_ts)
            yahoo_data[key] = ydf
            yahoo_meta[key] = {
                "symbol": sym,
                "rows": int(len(ydf)),
                "min_us_date": ydf["us_date"].min(),
                "max_us_date": ydf["us_date"].max(),
                "sample_timestamps_utc": ydf["yahoo_dt_utc"].head(5).astype(str).tolist(),
                "meta_tz": ydf["meta_tz"].iloc[0] if len(ydf) else None,
            }
        except Exception as e:
            yahoo_meta[key] = {"symbol": sym, "error": str(e)}

    report["yahoo_reference_meta"] = yahoo_meta

    # 4. Cocokkan M5 dan D1 di XAUUSD_10Y_RL.csv.gz terhadap Yahoo Finance pada periode pra-holdout
    report["yahoo_cross_check"] = {}
    sample_start = "2025-09-01T00:00:00Z"
    sample_end = "2026-04-30T23:59:59Z"
    for tf in ("M5", "M15", "H1", "D1"):
        sub = df_10y[df_10y["timeframe"] == tf]
        if len(sub) == 0:
            continue
        report["yahoo_cross_check"][tf] = {}
        for col in macro_cols:
            if col in yahoo_data:
                report["yahoo_cross_check"][tf][col] = match_against_yahoo(
                    sub, col, yahoo_data[col], f"{tf}:{col}", sample_start, sample_end
                )

    out_path = OUT_DIR / "audit_macro_leakage.json"
    out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(f"Saved: {out_path}")

    print("\n=== SUMMARY: MACRO CHANGE TIMES (M5) ===")
    for col in macro_cols:
        info = report["change_time_analysis"].get("M5", {}).get(col, {})
        print(f"  {col}: n_changes={info.get('n_changes')} | top_raw_hm={info.get('top_raw_hm')}")
        xc = report["yahoo_cross_check"].get("M5", {}).get(col, {})
        print(f"    first_bar_matches={xc.get('first_bar_of_day_matches')}")
        if xc.get("intraday_jump_to_yahoo_date_audit"):
            print("    sample jumps:")
            for j in xc["intraday_jump_to_yahoo_date_audit"][:5]:
                print("     ", j)


if __name__ == "__main__":
    main()
