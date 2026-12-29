"""
Fase 1 — Audit Lanjutan:
1. Cek bar range ekstrem (>2%) & zero-range pada `XAUUSD_M5.csv` dan `XAUUSD_M15.csv`
   (hanya integritas bar / unsigned range / spread / tick_volume — TIDAK menghitung return berarah di blok holdout!).
2. Verifikasi apakah selisih `XAUUSD_M15.csv` vs `XAUUSD_10Y_RL[M15]` (15.22) juga hanya 1 bar forming terakhir.
3. Bukti komposisi campuran `XAUUSD_10Y_RL.csv.gz`:
   - Sumber D1 (Yahoo Futures GC=F, float32 artifact, midnight UTC) vs H1/M15/M5 (HFM MT5 Spot, EET/EEST server time!)
   - Tumpang tindih periode antar-timeframe (D1 vs H1, H1 vs M15, M15 vs M5) & perbedaan harga basis (D1 vs H1)!
   - Selisih timestamp/zona waktu internal dalam satu file yang sama (`D1` UTC vs `H1/M15/M5` UTC+2/+3)!
4. Cek anomali Tahun Baru 2026-01-01 (bar 15:25, 15:30, 17:25, 17:30) di `XAUUSD_M5.csv`.
"""

from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

DATA_DIR = Path(r"d:\trading + github\hfm_trading_bot\ml_pipeline\data")
OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
HFM_TZ = ZoneInfo("Europe/Athens")
CUTOFF_UTC = pd.Timestamp("2026-06-07T00:00:00+00:00")


def to_true_utc(epoch_s: pd.Series) -> pd.Series:
    return pd.to_datetime(epoch_s.astype("int64"), unit="s").dt.tz_localize(
        HFM_TZ, ambiguous="infer", nonexistent="shift_forward"
    ).dt.tz_convert("UTC")


def main() -> None:
    out = {}

    # 1. XAUUSD_M5.csv extreme range & zero-range & Jan 1 2026 ghost bars
    df_m5 = pd.read_csv(DATA_DIR / "XAUUSD_M5.csv").sort_values("time").reset_index(drop=True)
    df_m5["raw_dt"] = pd.to_datetime(df_m5["time"], unit="s", utc=True)
    df_m5["true_utc"] = to_true_utc(df_m5["time"])
    df_m5["range_pct"] = (df_m5["high"] - df_m5["low"]) / df_m5["open"] * 100.0
    df_m5["in_holdout"] = df_m5["true_utc"] >= CUTOFF_UTC

    ext_m5 = df_m5[df_m5["range_pct"] > 2.0]
    out["m5_extreme_range_gt_2pct"] = {
        "total_count": int(len(ext_m5)),
        "pre_holdout_count": int((~ext_m5["in_holdout"]).sum()),
        "holdout_count": int(ext_m5["in_holdout"].sum()),
        # Hanya cetak metadata unsigned (timestamp, range_pct, tick_volume, spread) — NO direction/return!
        "events_integrity_metadata": [
            {
                "true_utc": str(r.true_utc),
                "in_holdout": bool(r.in_holdout),
                "range_pct": round(float(r.range_pct), 4),
                "tick_volume": int(r.tick_volume),
                "spread": int(r.spread),
                "ohlc_valid": bool(r.high >= max(r.open, r.close) and r.low <= min(r.open, r.close)),
            }
            for r in ext_m5.itertuples()
        ],
    }

    zr_m5 = df_m5[df_m5["high"] == df_m5["low"]]
    out["m5_zero_range_bars"] = {
        "count": int(len(zr_m5)),
        "events": [
            {
                "true_utc": str(r.true_utc),
                "in_holdout": bool(r.in_holdout),
                "tick_volume": int(r.tick_volume),
                "spread": int(r.spread),
            }
            for r in zr_m5.itertuples()
        ],
    }

    jan1 = df_m5[(df_m5["raw_dt"] >= "2026-01-01") & (df_m5["raw_dt"] < "2026-01-02")]
    out["m5_jan1_2026_anomaly"] = [
        {
            "raw_dt": str(r.raw_dt),
            "true_utc": str(r.true_utc),
            "range_usd": round(float(r.high - r.low), 3),
            "tick_volume": int(r.tick_volume),
            "spread": int(r.spread),
        }
        for r in jan1.itertuples()
    ]

    # 2. Cek selisih XAUUSD_M15.csv vs XAUUSD_10Y_RL[M15]
    df_m15 = pd.read_csv(DATA_DIR / "XAUUSD_M15.csv")
    df_10y = pd.read_csv(DATA_DIR / "XAUUSD_10Y_RL.csv.gz")
    rl_m15 = df_10y[df_10y["timeframe"] == "M15"]
    m15_cmp = pd.merge(df_m15, rl_m15, on="time", suffixes=("_csv", "_10y"))
    diff_m15 = m15_cmp[
        ((m15_cmp["open_csv"] - m15_cmp["open_10y"]).abs() > 1e-6)
        | ((m15_cmp["high_csv"] - m15_cmp["high_10y"]).abs() > 1e-6)
        | ((m15_cmp["low_csv"] - m15_cmp["low_10y"]).abs() > 1e-6)
        | ((m15_cmp["close_csv"] - m15_cmp["close_10y"]).abs() > 1e-6)
    ]
    out["m15_csv_vs_10yrl_diff_bars"] = {
        "n_diff_bars": int(len(diff_m15)),
        "total_overlap": int(len(m15_cmp)),
        "diff_timestamps": [str(pd.to_datetime(int(x), unit="s", utc=True)) for x in diff_m15["time"].values],
        "csv_max_ts": str(pd.to_datetime(int(df_m15["time"].max()), unit="s", utc=True)),
    }

    # 3. Komposisi & Tumpang Tindih XAUUSD_10Y_RL.csv.gz
    tf_spans = {}
    for tf, grp in df_10y.groupby("timeframe", sort=False):
        t = grp["time"].astype("int64").sort_values()
        # Cek jumlah angka desimal pada close (float32 Yahoo vs 2-decimal MT5 HFM)
        frac = (grp["close"] * 100 - np.round(grp["close"] * 100)).abs()
        non_2dec = int((frac > 1e-4).sum())
        tf_spans[str(tf)] = {
            "rows": int(len(grp)),
            "pct_of_file": round(len(grp) / len(df_10y) * 100.0, 2),
            "min_raw_ts": str(pd.to_datetime(int(t.min()), unit="s", utc=True)),
            "max_raw_ts": str(pd.to_datetime(int(t.max()), unit="s", utc=True)),
            "non_2decimal_close_rows": non_2dec,
            "likely_source": "Yahoo GC=F (COMEX Gold Futures, UTC midnight, float32)" if non_2dec > 0 else "MT5 HFM Spot XAUUSD (Europe/Athens EET/EEST)",
        }

    # Cek basis D1 vs H1 pada periode tumpang tindih 2017-10-11 .. 2018-05-31
    d1 = df_10y[df_10y["timeframe"] == "D1"].copy()
    h1 = df_10y[df_10y["timeframe"] == "H1"].copy()
    d1["date"] = pd.to_datetime(d1["time"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    h1["date"] = pd.to_datetime(h1["time"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    h1_daily_last = h1.sort_values("time").groupby("date")["close"].last().reset_index()
    ov = pd.merge(d1[["date", "close"]], h1_daily_last, on="date", suffixes=("_d1_gcf", "_h1_hfm"))
    basis = ov["close_d1_gcf"] - ov["close_h1_hfm"]
    out["rl_10y_mixed_composition"] = {
        "per_timeframe": tf_spans,
        "overlap_d1_vs_h1_days": int(len(ov)),
        "d1_minus_h1_close_usd": {
            "median": round(float(basis.median()), 3),
            "mean": round(float(basis.mean()), 3),
            "min": round(float(basis.min()), 3),
            "max": round(float(basis.max()), 3),
            "p95_abs": round(float(basis.abs().quantile(0.95)), 3),
        },
        "overlap_h1_vs_m15_span": f"{tf_spans['M15']['min_raw_ts']} .. {tf_spans['H1']['max_raw_ts']}",
        "overlap_m15_vs_m5_span": f"{tf_spans['M5']['min_raw_ts']} .. {tf_spans['M15']['max_raw_ts']}",
        "mixed_timezone_warning": "D1 rows use UTC midnight (Yahoo GC=F), while H1/M15/M5 rows use HFM MT5 server time (Europe/Athens UTC+2/+3) stored in the same `time` column without timezone indicator!",
    }

    # 4. Cek juga XAUUSD_M5.csv spike terbesar di pre-holdout vs holdout (berapa hari unik)
    # Cek apakah `XAUUSD_M15.csv` punya intraday missing bars = 0 (sudah dicek, tambahkan extreme range summary)
    df_m15["true_utc"] = to_true_utc(df_m15["time"])
    df_m15["range_pct"] = (df_m15["high"] - df_m15["low"]) / df_m15["open"] * 100.0
    ext_m15 = df_m15[df_m15["range_pct"] > 2.0]
    out["m15_extreme_range_gt_2pct"] = {
        "total_count": int(len(ext_m15)),
        "pre_holdout_count": int((ext_m15["true_utc"] < CUTOFF_UTC).sum()),
        "holdout_count": int((ext_m15["true_utc"] >= CUTOFF_UTC).sum()),
        "max_range_pct": round(float(df_m15["range_pct"].max()), 4),
    }

    p = OUT_DIR / "audit_anomalies_and_10yrl.json"
    p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
