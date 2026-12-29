"""
Fase 1 — Audit Integritas Timestamp `trade_outcomes.csv` & `trade_outcomes_backtest*.csv` (TANPA statistik profit/outcome!).

Memeriksa apakah `entry_time` & `exit_time` memakai UTC sungguhan atau MT5 server time (`Europe/Athens`),
dan apakah ada ketidakcocokan jam (mis. `entry_time` MT5 server vs `exit_time` UTC lokal -> `holding_seconds` negatif/bergeser 2-3 jam!).
"""

from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

DATA_DIR = Path(r"d:\trading + github\hfm_trading_bot\ml_pipeline\data")
OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
HFM_TZ = ZoneInfo("Europe/Athens")


def main() -> None:
    m5 = pd.read_csv(DATA_DIR / "XAUUSD_M5.csv", usecols=["time", "open", "high", "low", "close"])
    m5_by_raw = m5.set_index("time")["close"].to_dict()
    naive = pd.to_datetime(m5["time"].astype("int64"), unit="s")
    m5_utc_dt = naive.dt.tz_localize(HFM_TZ, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")
    m5["time_utc"] = ((m5_utc_dt - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")
    m5_by_utc = m5.set_index("time_utc")["close"].to_dict()

    out = {}

    # 1. trade_outcomes.csv — HANYA integritas timestamp & harga masuk terhadap candle (NO outcome/profit/direction!)
    to = pd.read_csv(DATA_DIR / "trade_outcomes.csv", usecols=["ticket", "symbol", "entry_time", "entry_price", "exit_time", "holding_seconds", "status"])
    et = pd.to_numeric(to["entry_time"], errors="coerce").dropna().astype("int64")
    xt = pd.to_numeric(to["exit_time"], errors="coerce").dropna().astype("int64")
    hs = pd.to_numeric(to["holding_seconds"], errors="coerce")

    # Cek apakah entry_price lebih dekat ke close M5 pada epoch mentah (MT5 server) atau epoch True UTC!
    et_bin = (et // 300) * 300
    raw_diffs, utc_diffs = [], []
    for t_b, ep in zip(et_bin.values, to.loc[et.index, "entry_price"].values):
        if t_b in m5_by_raw:
            raw_diffs.append(abs(float(ep) - float(m5_by_raw[t_b])))
        if t_b in m5_by_utc:
            utc_diffs.append(abs(float(ep) - float(m5_by_utc[t_b])))

    out["trade_outcomes_csv_timestamp_audit"] = {
        "rows": int(len(to)),
        "min_entry_raw": str(pd.to_datetime(int(et.min()), unit="s", utc=True)),
        "max_entry_raw": str(pd.to_datetime(int(et.max()), unit="s", utc=True)),
        "all_rows_inside_or_after_holdout_2026_06_07": bool(et.min() >= int(pd.Timestamp("2026-06-07", tz="UTC").timestamp())),
        "negative_holding_seconds": int((hs < 0).sum()),
        "holding_sec_min": float(hs.min()),
        "holding_sec_median": float(hs.median()),
        "holding_sec_max": float(hs.max()),
        "holding_equals_exit_minus_entry_pct": round(float(((xt - et - hs.loc[et.index]).abs() < 2.0).mean() * 100.0), 2),
        "price_match_if_entry_time_is_mt5_server_median_usd_err": round(float(pd.Series(raw_diffs).median()), 4) if raw_diffs else None,
        "price_match_if_entry_time_is_mt5_server_n": len(raw_diffs),
        "price_match_if_entry_time_is_true_utc_median_usd_err": round(float(pd.Series(utc_diffs).median()), 4) if utc_diffs else None,
        "price_match_if_entry_time_is_true_utc_n": len(utc_diffs),
    }

    # 2. trade_outcomes_backtest.csv (XAUUSD M5 backtest) — cek integritas timestamp & apakah menyentuh holdout
    for fname in ("trade_outcomes_backtest.csv", "trade_outcomes_backtest_XAUUSD_M15.csv", "trade_outcomes_backtest_XAUUSD_H1.csv"):
        bt = pd.read_csv(DATA_DIR / fname, usecols=["ticket", "symbol", "entry_time", "entry_price", "exit_time"])
        bt_et = pd.to_numeric(bt["entry_time"], errors="coerce").dropna().astype("int64")
        bt_xt = pd.to_numeric(bt["exit_time"], errors="coerce").dropna().astype("int64")
        # Cek apakah entry_time ada di range holdout (>= 1780880400 raw server)
        n_in_holdout = int((bt_et >= 1780880400).sum())
        bt_bin = (bt_et // 300) * 300
        # Sampel 500 baris pertama untuk cek apakah entry_time = MT5 server epoch atau true UTC
        rd, ud = [], []
        for t_b, ep in list(zip(bt_bin.values, bt["entry_price"].values))[:500]:
            if t_b in m5_by_raw:
                rd.append(abs(float(ep) - float(m5_by_raw[t_b])))
            if t_b in m5_by_utc:
                ud.append(abs(float(ep) - float(m5_by_utc[t_b])))
        out[fname] = {
            "rows": int(len(bt)),
            "min_entry_raw": str(pd.to_datetime(int(bt_et.min()), unit="s", utc=True)),
            "max_entry_raw": str(pd.to_datetime(int(bt_et.max()), unit="s", utc=True)),
            "rows_overlapping_holdout_zone": n_in_holdout,
            "pct_overlapping_holdout_zone": round(n_in_holdout / len(bt) * 100.0, 2),
            "negative_duration_rows": int((bt_xt < bt_et).sum()),
            "median_duration_sec": float((bt_xt - bt_et).median()),
            "sample_err_if_mt5_server_usd": round(float(pd.Series(rd).median()), 4) if rd else None,
            "sample_err_if_true_utc_usd": round(float(pd.Series(ud).median()), 4) if ud else None,
        }

    p = OUT_DIR / "audit_trade_timestamps.json"
    p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
