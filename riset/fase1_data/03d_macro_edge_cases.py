"""
Fase 1 — Cek Edge Cases Makro (`bfill` 2016-01-04, kolom `*_chg*`, `two_td_ago`, dan lompatan jam 00:00).
"""

from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

DATA_DIR = Path(r"d:\trading + github\hfm_trading_bot\ml_pipeline\data")
OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
NY_TZ = ZoneInfo("America/New_York")
HFM_TZ = ZoneInfo("Europe/Athens")


def fetch_yahoo(sym: str, s: str, e: str) -> pd.DataFrame:
    p1 = int(pd.Timestamp(s, tz="UTC").timestamp())
    p2 = int(pd.Timestamp(e, tz="UTC").timestamp())
    r = requests.get(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
        params={"period1": p1, "period2": p2, "interval": "1d"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20,
    )
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    df = pd.DataFrame({"ts": res["timestamp"], "close": res["indicators"]["quote"][0]["close"]}).dropna()
    df["us_date"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(NY_TZ).dt.strftime("%Y-%m-%d")
    df["close_r3"] = df["close"].round(3)
    df = df.drop_duplicates("us_date").sort_values("us_date").reset_index(drop=True)
    df["chg1_r3"] = (df["close"].pct_change(1) * 100.0).round(3)
    df["diff_bps_r3"] = (df["close"].diff(1) * 100.0).round(3)
    return df


def main() -> None:
    df_10y = pd.read_csv(DATA_DIR / "XAUUSD_10Y_RL.csv.gz")
    out = {}

    # 1. Cek D1 2016-01-04..2016-01-08 vs Yahoo 2015-12-30..2016-01-08
    yh_16 = {
        "dxy": fetch_yahoo("DX-Y.NYB", "2015-12-28", "2016-01-12"),
        "us10y": fetch_yahoo("^TNX", "2015-12-28", "2016-01-12"),
        "vix": fetch_yahoo("^VIX", "2015-12-28", "2016-01-12"),
    }
    d1 = df_10y[df_10y["timeframe"] == "D1"].sort_values("time").head(6)
    out["d1_start_rows"] = d1[
        ["time", "dxy_close", "dxy_chg1", "us10y", "us10y_chg_bps", "vix", "vix_chg1"]
    ].assign(dt=lambda x: pd.to_datetime(x["time"], unit="s", utc=True).astype(str)).to_dict(orient="records")
    out["yahoo_2015_2016_turn"] = {
        k: v[["us_date", "close_r3", "chg1_r3", "diff_bps_r3"]].to_dict(orient="records") for k, v in yh_16.items()
    }

    # 2. Cek apakah dxy_chg1, us10y_chg_bps, vix_chg1 di M5 pre-holdout cocok dgn prev_td (bukan same day)
    yh_rec = {
        "dxy": fetch_yahoo("DX-Y.NYB", "2025-07-01", "2026-06-05"),
        "us10y": fetch_yahoo("^TNX", "2025-07-01", "2026-06-05"),
        "vix": fetch_yahoo("^VIX", "2025-07-01", "2026-06-05"),
    }
    m5 = df_10y[df_10y["timeframe"] == "M5"].sort_values("time").copy()
    m5["raw_dt"] = pd.to_datetime(m5["time"], unit="s", utc=True)
    m5_pre = m5[(m5["raw_dt"] >= "2025-07-11") & (m5["raw_dt"] <= "2026-06-05")].copy()
    m5_pre["raw_date"] = m5_pre["raw_dt"].dt.strftime("%Y-%m-%d")

    chg_check = {}
    for rl_col, yh_key, yh_col in [
        ("dxy_chg1", "dxy", "chg1_r3"),
        ("us10y_chg_bps", "us10y", "diff_bps_r3"),
        ("vix_chg1", "vix", "chg1_r3"),
    ]:
        yh = yh_rec[yh_key]
        dates = list(yh["us_date"].values)
        vals = list(yh[yh_col].values)
        idx_map = {ds: i for i, ds in enumerate(dates)}
        m_prev = m_same = m_other = 0
        for rd, grp in m5_pre.groupby("raw_date"):
            v = round(float(grp.iloc[0][rl_col]), 3)
            prev_tds = [ds for ds in dates if ds < rd]
            if not prev_tds:
                continue
            p_val = vals[idx_map[prev_tds[-1]]]
            s_val = vals[idx_map[rd]] if rd in idx_map else None
            if pd.notna(p_val) and abs(v - float(p_val)) <= 0.05:
                m_prev += 1
            elif s_val is not None and pd.notna(s_val) and abs(v - float(s_val)) <= 0.05:
                m_same += 1
            else:
                m_other += 1
        chg_check[rl_col] = {"matches_prev_td": m_prev, "matches_same_day_LEAK": m_same, "other_e_g_holiday_lag2": m_other}
    out["m5_chg_cols_audit"] = chg_check

    # 3. Cek semua baris pada jam 00:00 raw server di M5, M15, H1 saat nilai makro berubah
    zero_hour_events = {}
    for tf in ("M5", "M15", "H1"):
        sub = df_10y[df_10y["timeframe"] == tf].sort_values("time").copy()
        sub["raw_dt"] = pd.to_datetime(sub["time"], unit="s", utc=True)
        naive = pd.to_datetime(sub["time"].astype("int64"), unit="s")
        sub["true_utc"] = naive.dt.tz_localize(HFM_TZ, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")
        chg = sub["dxy_close"] != sub["dxy_close"].shift(1)
        z = sub[chg & (sub["raw_dt"].dt.hour == 0)]
        # Catat hanya timestamp & nilai makro (ZERO OHLC!)
        zero_hour_events[tf] = {
            "count": int(len(z)),
            "true_utc_hours": z["true_utc"].dt.strftime("%H:%M").value_counts().to_dict(),
            "first_10": [
                {"raw_dt": str(r.raw_dt), "true_utc": str(r.true_utc), "dxy_close": float(r.dxy_close)}
                for r in z.head(10).itertuples()
            ],
        }
    out["zero_server_hour_macro_changes"] = zero_hour_events

    # 4. Cek 6 hari 'matches_two_td_ago' di M5 pre-holdout (konfirmasi itu hari libur AS)
    yh_dxy = yh_rec["dxy"]
    dates = list(yh_dxy["us_date"].values)
    closes = list(yh_dxy["close_r3"].values)
    idx_map = {ds: i for i, ds in enumerate(dates)}
    lag2_days = []
    for rd, grp in m5_pre.groupby("raw_date"):
        v = round(float(grp.iloc[0]["dxy_close"]), 3)
        prev_tds = [ds for ds in dates if ds < rd]
        if len(prev_tds) < 2:
            continue
        p1, p2 = prev_tds[-1], prev_tds[-2]
        c1, c2 = float(closes[idx_map[p1]]), float(closes[idx_map[p2]])
        if abs(v - c1) > 0.0025 and abs(v - c2) <= 0.0025:
            lag2_days.append({"raw_date": rd, "first_bar": str(grp.iloc[0]["raw_dt"]), "rl_val": v, "prev_td": p1, "c_prev1": c1, "prev2_td": p2, "c_prev2": c2})
    out["m5_lag2_days_detail"] = lag2_days

    p = OUT_DIR / "audit_macro_edge_cases.json"
    p.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
