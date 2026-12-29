"""
Fase 1 — Verifikasi Presisi Tinggi Kebocoran Masa Depan Kolom Makro di `XAUUSD_10Y_RL.csv.gz`.

Mengukur tanpa bias toleransi:
1. Untuk setiap perubahan nilai (jump) pada `dxy_close`, `us10y`, `vix` di slice M5, M15, H1, dan D1:
   - Nilai baru cocok PERSIS (error <= 0.0015) dengan close Yahoo Finance tanggal bursa AS mana (`yahoo_us_date`)?
   - Kapan close resmi pasar AS untuk `yahoo_us_date` itu BENAR-BENAR selesai di dunia nyata (dalam UTC):
     * `DX-Y.NYB` (ICE US Dollar Index): 17:00 ET (21:00 UTC saat EDT / 22:00 UTC saat EST) [Yahoo close 16:00-17:00 ET]
     * `^TNX` (CBOE 10Y Treasury Yield): 15:00-16:00 ET (19:00-20:00 UTC saat EDT / 20:00-21:00 UTC saat EST)
     * `^VIX` (CBOE VIX): 16:15 ET (20:15 UTC saat EDT / 21:15 UTC saat EST)
   - Kapan bar XAUUSD tempat nilai baru PERTAMA KALI muncul benar-benar terjadi dalam **TRUE UTC** (dikoreksi terhadap offset server MT5 HFM UTC+2 / UTC+3) DAN jika dibaca mentah sebagai UTC (seperti yang dilakukan `colab_rl_grpo_qwen25_3b.ipynb`)!
2. Cek khusus untuk:
   - Apakah ada baris di M5, M15, H1, atau D1 di mana `bar_true_utc < real_world_release_utc` (BOCOR MASA DEPAN)?
   - Cek juga apakah nilai pada hari libur/transisi DST/awal dataset (`bfill()` di notebook!) membocorkan masa depan!
   - Cek bagaimana `colab_rl_grpo_qwen25_3b.ipynb` membangun/memakai kolom makro vs apa yang tersimpan di `XAUUSD_10Y_RL.csv.gz`.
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
EU_TZ = ZoneInfo("Europe/Athens")  # EET/EEST (UTC+2 winter, UTC+3 summer) — akan diverifikasi vs MT5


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
    return df.drop_duplicates("us_date").sort_values("us_date").reset_index(drop=True)


def real_world_close_utc(us_date_str: str, symbol_key: str) -> pd.Timestamp:
    """Waktu rilis close harian resmi pasar AS dalam UTC (memperhitungkan EST/EDT NY)."""
    # Konservatif sesuai jadwal bursa resmi:
    # ^TNX: 16:00 ET (official close 15:00-16:00 ET)
    # ^VIX: 16:15 ET (CBOE regular close 16:15 ET)
    # DX-Y.NYB: 17:00 ET (ICE US Dollar Index settlement/close 17:00 ET; Yahoo maps ~16:00-17:00 ET)
    close_hm = {"us10y": (16, 0), "vix": (16, 15), "dxy_close": (17, 0)}[symbol_key]
    y, m, d = map(int, us_date_str.split("-"))
    dt_ny = pd.Timestamp(year=y, month=m, day=d, hour=close_hm[0], minute=close_hm[1], tz=NY_TZ)
    return dt_ny.tz_convert("UTC")


def raw_mt5_to_true_utc(raw_ts_series: pd.Series, rule: str = "EET_EU") -> pd.Series:
    """
    Konversi timestamp mentah MT5 (server time yang di-encode sebagai unix epoch seolah UTC)
    menjadi TRUE UTC.
    rule='EET_EU': mengikuti DST Eropa (Europe/Athens: UTC+2 winter, UTC+3 summer)
    rule='US_EET': mengikuti DST AS (UTC+2 saat EST, UTC+3 saat EDT)
    """
    naive = pd.to_datetime(raw_ts_series, unit="s")
    if rule == "EET_EU":
        return naive.dt.tz_localize(EU_TZ, ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC")
    elif rule == "US_EET":
        # Cek offset NY pada tanggal tsb: jika EDT (-4) -> server +3; jika EST (-5) -> server +2
        ny_noon = naive.dt.normalize() + pd.Timedelta(hours=12)
        ny_loc = ny_noon.dt.tz_localize(NY_TZ)
        is_dst = ny_loc.map(lambda x: x.dst().total_seconds() > 0)
        offset_h = np.where(is_dst, 3, 2)
        return pd.to_datetime(raw_ts_series - offset_h * 3600, unit="s", utc=True)
    raise ValueError(rule)


def audit_tf_leakage(
    df_tf: pd.DataFrame,
    tf_name: str,
    yh_tables: dict[str, pd.DataFrame],
    sample_start: str,
    sample_end: str,
) -> dict[str, Any]:
    d = df_tf.sort_values("time").drop_duplicates("time").copy()
    d["raw_dt"] = pd.to_datetime(d["time"], unit="s", utc=True)
    # Cek apakah server MT5 atau true UTC: untuk D1 di 10Y_RL (2016-2018), berasal dari Yahoo GC=F (UTC midnight)!
    is_mt5 = tf_name in ("M5", "M15", "H1")
    if is_mt5:
        d["true_utc_eu"] = raw_mt5_to_true_utc(d["time"], "EET_EU")
        d["true_utc_us"] = raw_mt5_to_true_utc(d["time"], "US_EET")
    else:
        d["true_utc_eu"] = d["raw_dt"]
        d["true_utc_us"] = d["raw_dt"]

    d = d[(d["raw_dt"] >= sample_start) & (d["raw_dt"] <= sample_end)].reset_index(drop=True)
    res: dict[str, Any] = {"timeframe": tf_name, "rows_checked": int(len(d)), "window": f"{sample_start}..{sample_end}", "cols": {}}

    for col in ("dxy_close", "us10y", "vix"):
        yh = yh_tables[col]
        yh_map = list(zip(yh["us_date"].values, yh["close_r3"].values))

        val = pd.to_numeric(d[col], errors="coerce").round(3)
        # Temukan setiap hari/saat nilai BERUBAH (atau setiap bar pertama tiap hari untuk D1)
        if tf_name == "D1":
            idx_iter = list(range(len(d)))
        else:
            chg = (val != val.shift(1)) & val.notna() & val.shift(1).notna()
            idx_iter = list(np.where(chg.values)[0])

        n_matched = 0
        n_exact_0 = 0
        leak_vs_eu_utc = 0
        leak_vs_us_utc = 0
        leak_vs_raw_utc = 0
        lead_hours_eu = []
        lead_hours_raw = []
        lag_trading_days = []
        examples = []
        leak_examples = []

        # Map us_date -> index untuk hitung lag hari perdagangan
        us_dates_arr = yh["us_date"].values
        date_idx = {ds: i for i, ds in enumerate(us_dates_arr)}

        for idx in idx_iter:
            v = float(val.iloc[idx])
            bar_raw = d["raw_dt"].iloc[idx]
            bar_eu = d["true_utc_eu"].iloc[idx]
            bar_us = d["true_utc_us"].iloc[idx]
            bar_d_str = bar_raw.strftime("%Y-%m-%d")
            bar_d_ts = pd.Timestamp(bar_d_str)

            # Cari tanggal Yahoo dalam jendela [-5, +5] hari yang error-nya PALING KECIL (dan paling dekat dgn bar_d_ts jika tie)
            cands = []
            for yd, yc in yh_map:
                dd = (bar_d_ts - pd.Timestamp(yd)).days
                if -3 <= dd <= 7:
                    err = abs(v - float(yc))
                    if err <= 0.002:
                        cands.append((err, abs(dd), dd, yd, float(yc)))
            if not cands:
                continue
            cands.sort()
            err, _, dd, matched_yd, matched_yc = cands[0]
            n_matched += 1
            if err < 1e-6:
                n_exact_0 += 1

            rel_utc = real_world_close_utc(matched_yd, col)
            # Positif = bar terjadi SESUDAH rilis dunia nyata (AMAN / KAUSAL)
            # Negatif = bar terjadi SEBELUM rilis dunia nyata (BOCOR MASA DEPAN!)
            diff_eu_h = (bar_eu - rel_utc).total_seconds() / 3600.0 if pd.notna(bar_eu) else np.nan
            diff_us_h = (bar_us - rel_utc).total_seconds() / 3600.0 if pd.notna(bar_us) else np.nan
            diff_raw_h = (bar_raw - rel_utc).total_seconds() / 3600.0

            if pd.notna(diff_eu_h):
                lead_hours_eu.append(diff_eu_h)
                if diff_eu_h < 0:
                    leak_vs_eu_utc += 1
            if pd.notna(diff_us_h) and diff_us_h < 0:
                leak_vs_us_utc += 1
            lead_hours_raw.append(diff_raw_h)
            if diff_raw_h < 0:
                leak_vs_raw_utc += 1

            lag_trading_days.append(dd)

            rec = {
                "bar_raw_ts": str(bar_raw),
                "bar_true_utc_eu": str(bar_eu),
                "val": v,
                "matched_yahoo_us_date": matched_yd,
                "real_world_close_utc": str(rel_utc),
                "bar_eu_minus_release_hours": round(diff_eu_h, 2) if pd.notna(diff_eu_h) else None,
                "bar_raw_minus_release_hours": round(diff_raw_h, 2),
                "calendar_lag_days": int(dd),
            }
            if len(examples) < 8:
                examples.append(rec)
            if pd.notna(diff_eu_h) and diff_eu_h < 0 and len(leak_examples) < 10:
                leak_examples.append(rec)

        res["cols"][col] = {
            "n_events": len(idx_iter),
            "n_matched_exact_002": n_matched,
            "n_matched_zero_err": n_exact_0,
            "leak_count_true_utc_eu": leak_vs_eu_utc,
            "leak_count_true_utc_us": leak_vs_us_utc,
            "leak_count_if_raw_treated_as_utc": leak_vs_raw_utc,
            "min_hours_after_release_true_utc_eu": round(float(np.min(lead_hours_eu)), 2) if lead_hours_eu else None,
            "median_hours_after_release_true_utc_eu": round(float(np.median(lead_hours_eu)), 2) if lead_hours_eu else None,
            "max_hours_after_release_true_utc_eu": round(float(np.max(lead_hours_eu)), 2) if lead_hours_eu else None,
            "min_hours_after_release_raw_ts": round(float(np.min(lead_hours_raw)), 2) if lead_hours_raw else None,
            "calendar_lag_days_dist": pd.Series(lag_trading_days).value_counts().sort_index().to_dict() if lag_trading_days else {},
            "sample_events": examples,
            "leak_examples": leak_examples,
        }

    # Cek juga bfill / baris awal D1 & M5 (apakah baris paling awal meng-backfill nilai masa depan)
    first5 = d.head(5)[["raw_dt", "dxy_close", "us10y", "vix"]].copy()
    first5["raw_dt"] = first5["raw_dt"].astype(str)
    res["first_5_rows"] = first5.to_dict(orient="records")
    return res


def main() -> None:
    df_10y = pd.read_csv(DATA_DIR / "XAUUSD_10Y_RL.csv.gz")

    # Tarik Yahoo daily untuk 2 rentang:
    # A) 2025-07-01 .. 2026-06-05 (pra-holdout untuk M5/M15/H1)
    # B) 2015-12-20 .. 2018-06-10 (untuk D1 & awal H1)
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

    report: dict[str, Any] = {}
    for tf in ("M5", "M15", "H1"):
        sub = df_10y[df_10y["timeframe"] == tf]
        report[f"{tf}_recent_pre_holdout"] = audit_tf_leakage(
            sub, tf, yh_recent, "2025-07-10T00:00:00Z", "2026-05-31T23:59:59Z"
        )
    sub_d1 = df_10y[df_10y["timeframe"] == "D1"]
    report["D1_2016_2018"] = audit_tf_leakage(
        sub_d1, "D1", yh_early, "2016-01-01T00:00:00Z", "2018-05-31T23:59:59Z"
    )

    # Tambahan: cek D1 baris 0 (2016-01-04) terhadap Yahoo 2015-12-31 vs 2016-01-04 vs 2016-01-05 (cek efek bfill!)
    report["D1_bfill_check_2016_01"] = {
        "rl_first_5": sub_d1.head(5)[["time", "dxy_close", "us10y", "vix"]].assign(
            dt=lambda x: pd.to_datetime(x["time"], unit="s", utc=True).astype(str)
        ).to_dict(orient="records"),
        "yahoo_dxy_first_5": yh_early["dxy_close"].head(6)[["us_date", "close_r3"]].to_dict(orient="records"),
        "yahoo_us10y_first_5": yh_early["us10y"].head(6)[["us_date", "close_r3"]].to_dict(orient="records"),
        "yahoo_vix_first_5": yh_early["vix"].head(6)[["us_date", "close_r3"]].to_dict(orient="records"),
    }

    # Cek juga: pada 2025-07-10 .. 2026-05-31, kapan nilai makro M5 berubah pada hari Senin/Selasa/Rabu/Kamis/Jumat
    # dan apakah dxy_chg1/us10y_chg_bps/vix_chg1 konsisten dengan lag 1 hari perdagangan
    sub_m5 = df_10y[df_10y["timeframe"] == "M5"].sort_values("time").copy()
    sub_m5["raw_dt"] = pd.to_datetime(sub_m5["time"], unit="s", utc=True)
    # Cek distribusi jam perubahan (raw_dt) di bulan Oktober 2026 (minggu DST gap) vs bulan normal
    chg_dxy = sub_m5["dxy_close"] != sub_m5["dxy_close"].shift(1)
    oct_nov_2026 = sub_m5[chg_dxy & (sub_m5["raw_dt"] >= "2026-10-20") & (sub_m5["raw_dt"] <= "2026-11-10")]
    report["m5_dst_gap_oct_nov_2026_jumps"] = [
        {"raw_dt": str(r.raw_dt), "dxy_close": float(r.dxy_close), "us10y": float(r.us10y), "vix": float(r.vix)}
        for r in oct_nov_2026.itertuples()
    ]

    # Cek juga apakah ada hari libur/transisi Maret 2026 (US DST 8 Mar vs EU DST 29 Mar 2026)
    mar_2026 = sub_m5[chg_dxy & (sub_m5["raw_dt"] >= "2026-03-01") & (sub_m5["raw_dt"] <= "2026-04-05")]
    report["m5_dst_gap_mar_2026_jumps"] = [
        {"raw_dt": str(r.raw_dt), "dxy_close": float(r.dxy_close), "us10y": float(r.us10y), "vix": float(r.vix)}
        for r in mar_2026.itertuples()
    ]

    out_path = OUT_DIR / "audit_macro_exact.json"
    out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(f"Saved: {out_path}")

    for k in ("M5_recent_pre_holdout", "M15_recent_pre_holdout", "H1_recent_pre_holdout", "D1_2016_2018"):
        print(f"\n=== {k} ===")
        for col, st in report[k]["cols"].items():
            print(
                f"  {col}: events={st['n_events']} matched={st['n_matched_exact_002']} "
                f"leak_eu={st['leak_count_true_utc_eu']} leak_us={st['leak_count_true_utc_us']} "
                f"leak_raw={st['leak_count_if_raw_treated_as_utc']} "
                f"min_h_after_rel_eu={st['min_hours_after_release_true_utc_eu']} "
                f"med_h_eu={st['median_hours_after_release_true_utc_eu']} "
                f"lag_days={st['calendar_lag_days_dist']}"
            )
            if st["leak_examples"]:
                print("    LEAK EXAMPLES:", st["leak_examples"][:3])


if __name__ == "__main__":
    main()
