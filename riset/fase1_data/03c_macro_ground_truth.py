"""
Fase 1 — Uji Langsung Ground-Truth Kolom Makro (`XAUUSD_10Y_RL.csv.gz`) vs Yahoo Finance.

Tidak memakai pencocokan nilai terdekat yang bisa ambigu jika dua hari punya close sama.
Sebaliknya, membandingkan LANGSUNG nilai `dxy_close`, `us10y`, `vix` pada setiap hari kalender D
terhadap close Yahoo tanggal:
  - D (same-day close -> LOOK-AHEAD LEAKAGE jika muncul sebelum market close AS!)
  - prev_trading_day(D) (1 trading day lag -> kausal HANYA jika muncul SETELAH close AS!)
  - next_trading_day(D) (future day -> LOOK-AHEAD LEAKAGE!)
Juga memeriksa:
  - Jam tepat (True UTC dan WIB) saat nilai berubah untuk setiap hari di M5, M15, H1.
  - Efek `bfill()` pada awal D1 (`2016-01-04`).
  - Apakah `dxy_chg1`, `dxy_chg5`, `us10y_chg_bps`, `vix_chg1` juga punya shift yang sama atau berbeda!
  - Apa yang terjadi jika pipeline pengguna (seperti `colab_rl_grpo_qwen25_3b.ipynb`) menggabungkan
    MT5 server time (UTC+2/UTC+3) vs Yahoo UTC time atau pada hari transisi DST / libur AS.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

REPO_ROOT = Path(r"d:\trading + github")
DATA_DIR = REPO_ROOT / "hfm_trading_bot" / "ml_pipeline" / "data"
OUT_DIR = REPO_ROOT / "riset" / "fase1_data"

NY_TZ = ZoneInfo("America/New_York")
HFM_TZ = ZoneInfo("Europe/Athens")


def fetch_yahoo_daily(symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
    p1 = int(pd.Timestamp(start_date, tz="UTC").timestamp())
    p2 = int(pd.Timestamp(end_date, tz="UTC").timestamp())
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    params = {"period1": p1, "period2": p2, "interval": "1d", "events": "history"}
    r = requests.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    df = pd.DataFrame({
        "yahoo_ts": res["timestamp"],
        "close": res["indicators"]["quote"][0]["close"],
    }).dropna()
    df["yahoo_dt_utc"] = pd.to_datetime(df["yahoo_ts"], unit="s", utc=True)
    df["us_date"] = df["yahoo_dt_utc"].dt.tz_convert(NY_TZ).dt.strftime("%Y-%m-%d")
    df["close_r3"] = df["close"].round(3)
    df = df.drop_duplicates("us_date").sort_values("us_date").reset_index(drop=True)
    df["chg1_r3"] = (df["close"].pct_change(1) * 100.0).round(3)
    df["diff_bps_r3"] = (df["close"].diff(1) * 100.0).round(3)
    return df


def us_close_utc(us_date: str, col: str) -> pd.Timestamp:
    hm = {"us10y": (16, 0), "vix": (16, 15), "dxy_close": (17, 0)}[col]
    y, m, d = map(int, us_date.split("-"))
    return pd.Timestamp(year=y, month=m, day=d, hour=hm[0], minute=hm[1], tz=NY_TZ).tz_convert("UTC")


def direct_lag_audit(df_tf: pd.DataFrame, tf_name: str, yh_tables: dict[str, pd.DataFrame], start_iso: str, end_iso: str) -> dict[str, Any]:
    d = df_tf.sort_values("time").drop_duplicates("time").copy()
    d["raw_dt"] = pd.to_datetime(d["time"], unit="s", utc=True)
    if tf_name in ("M5", "M15", "H1"):
        naive = pd.to_datetime(d["time"].astype("int64"), unit="s")
        d["true_utc"] = naive.dt.tz_localize(HFM_TZ, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")
    else:
        d["true_utc"] = d["raw_dt"]

    d = d[(d["raw_dt"] >= start_iso) & (d["raw_dt"] <= end_iso)].reset_index(drop=True)
    d["raw_date"] = d["raw_dt"].dt.strftime("%Y-%m-%d")

    out: dict[str, Any] = {"timeframe": tf_name, "rows": int(len(d)), "cols": {}}

    for col in ("dxy_close", "us10y", "vix"):
        yh = yh_tables[col]
        # Buat tabel lookup berdasarkan us_date
        dates = list(yh["us_date"].values)
        closes = list(yh["close_r3"].values)
        idx_map = {ds: i for i, ds in enumerate(dates)}

        # Untuk setiap tanggal kalender raw_date yang ada di data intraday/D1:
        # Ambil bar PERTAMA pada tanggal raw_date tersebut, dan bandingkan langsung ke:
        #   - yh_close(last trading day STRICTLY BEFORE raw_date) -> expected causal lag1
        #   - yh_close(raw_date) -> SAME DAY (lag0, LEAK!)
        #   - yh_close(next trading day AFTER raw_date) -> FUTURE (LEAK!)
        counts = {
            "total_days": 0,
            "matches_prev_td_only": 0,
            "matches_same_day_only_LEAK": 0,
            "matches_both_prev_and_same_flat": 0,
            "matches_two_td_ago": 0,
            "matches_future_only_LEAK": 0,
            "unmatched": 0,
        }
        strict_causal_after_close_true_utc = 0
        violates_real_close_true_utc = 0
        min_margin_after_close_hours = 999.0
        min_margin_example = None
        same_day_leaks = []
        unmatched_examples = []

        # Cek juga bar-bar saat nilai BERUBAH untuk memastikan jam pastinya dalam True UTC & WIB
        val_r = pd.to_numeric(d[col], errors="coerce").round(3)
        chg_mask = (val_r != val_r.shift(1)) & val_r.notna() & val_r.shift(1).notna()
        chg_true_utc = d.loc[chg_mask, "true_utc"]
        chg_wib = chg_true_utc.dt.tz_convert("Asia/Jakarta")

        for raw_d, grp in d.groupby("raw_date", sort=True):
            first_row = grp.iloc[0]
            v = round(float(first_row[col]), 3)
            # Cari trading day terakhir strictly < raw_d
            prev_tds = [ds for ds in dates if ds < raw_d]
            if not prev_tds:
                continue
            prev_td = prev_tds[-1]
            prev_idx = idx_map[prev_td]
            c_prev = float(closes[prev_idx])
            c_prev2 = float(closes[prev_idx - 1]) if prev_idx >= 1 else None
            c_same = float(closes[idx_map[raw_d]]) if raw_d in idx_map else None
            next_tds = [ds for ds in dates if ds > raw_d]
            c_next = float(closes[idx_map[next_tds[0]]]) if next_tds else None

            counts["total_days"] += 1
            tol = 0.0025
            m_prev = abs(v - c_prev) <= tol
            m_same = (c_same is not None) and (abs(v - c_same) <= tol)
            m_prev2 = (c_prev2 is not None) and (abs(v - c_prev2) <= tol)
            m_next = (c_next is not None) and (abs(v - c_next) <= tol)

            if m_prev and not m_same:
                counts["matches_prev_td_only"] += 1
                src_date = prev_td
            elif m_prev and m_same:
                counts["matches_both_prev_and_same_flat"] += 1
                src_date = prev_td
            elif m_same and not m_prev:
                counts["matches_same_day_only_LEAK"] += 1
                src_date = raw_d
                if len(same_day_leaks) < 10:
                    same_day_leaks.append({
                        "raw_date": raw_d,
                        "bar_raw_dt": str(first_row["raw_dt"]),
                        "bar_true_utc": str(first_row["true_utc"]),
                        "rl_val": v,
                        "c_prev": c_prev,
                        "prev_td": prev_td,
                        "c_same": c_same,
                    })
            elif m_prev2:
                counts["matches_two_td_ago"] += 1
                src_date = dates[prev_idx - 1]
            elif m_next:
                counts["matches_future_only_LEAK"] += 1
                src_date = next_tds[0]
            else:
                counts["unmatched"] += 1
                src_date = None
                if len(unmatched_examples) < 10:
                    unmatched_examples.append({
                        "raw_date": raw_d,
                        "bar_raw_dt": str(first_row["raw_dt"]),
                        "rl_val": v,
                        "prev_td": prev_td,
                        "c_prev": c_prev,
                        "c_same": c_same,
                    })

            if src_date is not None:
                rel = us_close_utc(src_date, col)
                margin_h = (first_row["true_utc"] - rel).total_seconds() / 3600.0
                if margin_h >= 0:
                    strict_causal_after_close_true_utc += 1
                else:
                    violates_real_close_true_utc += 1
                if margin_h < min_margin_after_close_hours:
                    min_margin_after_close_hours = margin_h
                    min_margin_example = {
                        "raw_date": raw_d,
                        "bar_raw_dt": str(first_row["raw_dt"]),
                        "bar_true_utc": str(first_row["true_utc"]),
                        "source_us_date": src_date,
                        "real_world_close_utc": str(rel),
                        "margin_hours": round(margin_h, 3),
                        "rl_val": v,
                    }

        # Cek juga apakah nilai berubah DI TENGAH HARI (bukan jam pertama hari)
        chg_hours_true_utc = chg_true_utc.dt.strftime("%H:%M").value_counts().head(10).to_dict() if len(chg_true_utc) else {}
        chg_hours_wib = chg_wib.dt.strftime("%H:%M").value_counts().head(10).to_dict() if len(chg_wib) else {}

        out["cols"][col] = {
            "counts": counts,
            "strict_causal_after_us_close_true_utc": strict_causal_after_close_true_utc,
            "violates_real_close_true_utc": violates_real_close_true_utc,
            "min_margin_after_close_hours": round(min_margin_after_close_hours, 3) if min_margin_after_close_hours < 900 else None,
            "min_margin_example": min_margin_example,
            "change_times_true_utc_top": chg_hours_true_utc,
            "change_times_wib_top": chg_hours_wib,
            "same_day_leaks": same_day_leaks,
            "unmatched_examples": unmatched_examples,
        }
    return out


def main() -> None:
    df_10y = pd.read_csv(DATA_DIR / "XAUUSD_10Y_RL.csv.gz")
    yh_recent = {
        "dxy_close": fetch_yahoo_daily("DX-Y.NYB", "2025-07-01", "2026-06-05"),
        "us10y": fetch_yahoo_daily("^TNX", "2025-07-01", "2026-06-05"),
        "vix": fetch_yahoo_daily("^VIX", "2025-07-01", "2026-06-05"),
    }
    yh_early = {
        "dxy_close": fetch_yahoo_daily("DX-Y.NYB", "2015-12-20", "2018-06-10"),
        "us10y": fetch_yahoo_daily("^TNX", "2015-12-20", "2018-06-10"),
        "vix": fetch_yahoo_daily("^VIX", "2015-12-20", "2018-06-10"),
    }

    res = {
        "M5_pre_holdout": direct_lag_audit(df_10y[df_10y["timeframe"] == "M5"], "M5", yh_recent, "2025-07-11T00:00:00Z", "2026-06-05T23:59:59Z"),
        "M15_pre_holdout": direct_lag_audit(df_10y[df_10y["timeframe"] == "M15"], "M15", yh_recent, "2025-07-11T00:00:00Z", "2026-06-05T23:59:59Z"),
        "H1_pre_holdout": direct_lag_audit(df_10y[df_10y["timeframe"] == "H1"], "H1", yh_recent, "2025-07-11T00:00:00Z", "2026-06-05T23:59:59Z"),
        "D1_2016_2018": direct_lag_audit(df_10y[df_10y["timeframe"] == "D1"], "D1", yh_early, "2016-01-04T00:00:00Z", "2018-05-31T23:59:59Z"),
    }

    # Cek juga bfill pada D1 baris 0 (2016-01-04) & cek apakah dxy_chg1 di M5 cocok dgn prev_td
    d1 = df_10y[df_10y["timeframe"] == "D1"].sort_values("time").head(5)
    res["D1_first5_vs_yahoo"] = {
        "rl_D1_first5": d1[["time", "dxy_close", "dxy_chg1", "us10y", "us10y_chg_bps", "vix", "vix_chg1"]].assign(
            dt=lambda x: pd.to_datetime(x["time"], unit="s", utc=True).astype(str)
        ).to_dict(orient="records"),
        "yh_dxy": yh_early["dxy_close"].head(6)[["us_date", "close_r3", "chg1_r3"]].to_dict(orient="records"),
        "yh_us10y": yh_early["us10y"].head(6)[["us_date", "close_r3", "diff_bps_r3"]].to_dict(orient="records"),
        "yh_vix": yh_early["vix"].head(6)[["us_date", "close_r3", "chg1_r3"]].to_dict(orient="records"),
    }

    # Cek khusus minggu DST Oct 2026 (hanya timestamp + macro, TANPA OHLC/return emas!)
    # Cek apakah di hari 2026-10-27..30 jam 00:00 server (= 22:00 UTC), macro berubah pada 22:00 UTC (setelah close 21:00 UTC)
    m5_all = df_10y[df_10y["timeframe"] == "M5"].sort_values("time").copy()
    naive = pd.to_datetime(m5_all["time"].astype("int64"), unit="s")
    m5_all["true_utc"] = naive.dt.tz_localize(HFM_TZ, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")
    m5_all["raw_dt"] = pd.to_datetime(m5_all["time"], unit="s", utc=True)
    chg_any = (m5_all["dxy_close"] != m5_all["dxy_close"].shift(1)) | (m5_all["vix"] != m5_all["vix"].shift(1))
    chg_df = m5_all[chg_any].copy()
    res["m5_all_macro_change_times_true_utc"] = chg_df["true_utc"].dt.strftime("%H:%M").value_counts().to_dict()
    res["m5_all_macro_change_times_wib"] = chg_df["true_utc"].dt.tz_convert("Asia/Jakarta").dt.strftime("%H:%M").value_counts().to_dict()
    res["m5_all_macro_change_times_raw_server"] = chg_df["raw_dt"].dt.strftime("%H:%M").value_counts().to_dict()

    out_path = OUT_DIR / "audit_macro_ground_truth.json"
    out_path.write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    print(f"Saved: {out_path}")
    for k in ("M5_pre_holdout", "M15_pre_holdout", "H1_pre_holdout", "D1_2016_2018"):
        print(f"\n=== {k} ===")
        for col, st in res[k]["cols"].items():
            print(f"  {col}: {st['counts']} | causal_true_utc={st['strict_causal_after_us_close_true_utc']} | violates={st['violates_real_close_true_utc']} | min_margin_h={st['min_margin_after_close_hours']}")
            if st["same_day_leaks"]:
                print("    SAME_DAY_LEAKS:", st["same_day_leaks"][:3])
            if st["unmatched_examples"]:
                print("    UNMATCHED:", st["unmatched_examples"][:3])
    print("\n=== ALL M5 MACRO CHANGE TIMES ===")
    print("  raw_server:", res["m5_all_macro_change_times_raw_server"])
    print("  true_utc  :", res["m5_all_macro_change_times_true_utc"])
    print("  wib       :", res["m5_all_macro_change_times_wib"])
    print("\n=== D1 FIRST 5 VS YAHOO ===")
    print(json.dumps(res["D1_first5_vs_yahoo"], indent=2))


if __name__ == "__main__":
    main()
