"""Independent verification & adversarial audit of Fase 1 (data).

Verifies WITHOUT importing any Fase 1 code:
1. Holdout lock SHA256 hashes, zero holdout leakage in external 6.4Y HistData file.
2. Independent overlap cross-validation of HistData M5 vs HFM XAUUSD_M5.csv (strictly pre-holdout).
3. Month-by-month missing bar breakdown for HistData 2023.
4. Full bar-by-bar (not just first-bar-of-day) macro causality audit on XAUUSD_10Y_RL.csv.gz M5 pre-holdout,
   including `dxy_chg5` (which Fase 1 03d skipped!).
5. Exact `hfm-trader:3b` training contamination horizon (including unpurged +24 bar label window).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
from scipy import stats

ROOT = Path(r"d:\trading + github")
DATA_DIR = ROOT / "hfm_trading_bot/ml_pipeline/data"
F1_DIR = ROOT / "riset/fase1_data"
TZ_ATHENS = ZoneInfo("Europe/Athens")
TZ_NY = ZoneInfo("America/New_York")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_yahoo_daily(sym: str, s: str, e: str) -> pd.DataFrame:
    p1 = int(pd.Timestamp(s, tz="UTC").timestamp())
    p2 = int(pd.Timestamp(e, tz="UTC").timestamp())
    r = requests.get(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
        params={"period1": p1, "period2": p2, "interval": "1d", "events": "history"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20,
    )
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    df = pd.DataFrame({"ts": res["timestamp"], "close": res["indicators"]["quote"][0]["close"]}).dropna()
    df["us_date"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(TZ_NY).dt.strftime("%Y-%m-%d")
    df = df.drop_duplicates("us_date").sort_values("us_date").reset_index(drop=True)
    df["close_r3"] = df["close"].round(3)
    df["chg5_r3"] = (df["close"].pct_change(5) * 100.0).round(3)
    return df


def main() -> None:
    lock = json.loads((F1_DIR / "holdout_lock.json").read_text(encoding="utf-8"))
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])
    cutoff_ep = int(cutoff.timestamp())

    # 1. Verify raw file hashes & canonical block hashes (strictly integrity only on holdout!)
    p_m5 = DATA_DIR / "XAUUSD_M5.csv"
    p_m15 = DATA_DIR / "XAUUSD_M15.csv"
    p_10y = DATA_DIR / "XAUUSD_10Y_RL.csv.gz"
    assert sha256_file(p_m5) == lock["hashes"]["XAUUSD_M5_csv_sha256"]
    assert sha256_file(p_m15) == lock["hashes"]["XAUUSD_M15_csv_sha256"]
    assert sha256_file(p_10y) == lock["hashes"]["XAUUSD_10Y_RL_csv_gz_sha256"]

    df_m5 = pd.read_csv(p_m5).sort_values("time").reset_index(drop=True)
    assert len(df_m5) == 90000
    df_closed = df_m5.iloc[:-1].copy()
    dt_utc = pd.to_datetime(df_closed["time"], unit="s").dt.tz_localize(TZ_ATHENS).dt.tz_convert("UTC")
    df_closed["time_utc"] = ((dt_utc - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")
    tv = df_closed[df_closed["time_utc"] < cutoff_ep].copy()
    ho = df_closed[df_closed["time_utc"] >= cutoff_ep].copy()
    cols = ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
    assert hashlib.sha256(tv[cols].to_csv(index=False, lineterminator="\n").encode()).hexdigest() == lock["hashes"]["train_val_block_csv_sha256"]
    assert hashlib.sha256(ho[cols].to_csv(index=False, lineterminator="\n").encode()).hexdigest() == lock["hashes"]["holdout_block_csv_sha256"]
    assert len(tv) == 54277 and len(ho) == 35722

    # 2. Verify external 6.4Y HistData M5 file independently
    ext_path = F1_DIR / "external/XAUUSD_M5_histdata_2020_202605_utc.csv.gz"
    ext_meta = json.loads((F1_DIR / "audit_external_histdata.json").read_text(encoding="utf-8"))
    assert sha256_file(ext_path) == ext_meta["external_m5_integrity"]["sha256"]
    ext = pd.read_csv(ext_path)
    assert int((ext["time_utc"] >= cutoff_ep).sum()) == 0, "External leaked into holdout!"
    assert int(ext["time_utc"].duplicated().sum()) == 0
    assert bool(ext["time_utc"].is_monotonic_increasing)
    o, h, l, c = ext["open"], ext["high"], ext["low"], ext["close"]
    assert int((o.isna() | h.isna() | l.isna() | c.isna()).sum()) == 0
    assert int(((o <= 0) | (h <= 0) | (l <= 0) | (c <= 0)).sum()) == 0
    assert int((h < l).sum()) == 0
    assert int((h < np.maximum(o, c) - 1e-9).sum()) == 0
    assert int((l > np.minimum(o, c) + 1e-9).sum()) == 0

    # Month-by-month 2023 bar counts
    ext_dt = pd.to_datetime(ext["time_utc"], unit="s", utc=True)
    ext_2023_by_mo = ext_dt[ext_dt.dt.year == 2023].dt.strftime("%Y-%m").value_counts().sort_index().to_dict()

    # Independent overlap cross-validation on pre-holdout HFM tv vs ext
    max_ext_t = int(ext["time_utc"].max())
    tv_ov = tv[tv["time_utc"] <= max_ext_t][["time_utc", "close", "high", "low"]].copy()
    ext_ov = ext[ext["time_utc"] >= int(tv["time_utc"].min())][["time_utc", "close", "high", "low"]].copy()
    m = pd.merge(tv_ov, ext_ov, on="time_utc", suffixes=("_hfm", "_ext"))
    m["dt"] = m["time_utc"].diff()
    m["r_hfm"] = np.log(m["close_hfm"] / m["close_hfm"].shift(1))
    m["r_ext"] = np.log(m["close_ext"] / m["close_ext"].shift(1))
    cont = m[m["dt"] == 300].dropna(subset=["r_hfm", "r_ext"])
    r_p = float(stats.pearsonr(cont["r_hfm"], cont["r_ext"])[0])
    r_s = float(stats.spearmanr(cont["r_hfm"], cont["r_ext"])[0])
    med_basis = float((m["close_hfm"] - m["close_ext"]).median())
    match_pct = len(m) / len(tv_ov) * 100.0
    assert abs(r_p - ext_meta["overlap_cross_validation"]["return_pearson_r"]) < 1e-5
    assert abs(r_s - ext_meta["overlap_cross_validation"]["return_spearman_rho"]) < 1e-5
    assert abs(med_basis - ext_meta["overlap_cross_validation"]["price_basis_hfm_minus_ext_usd"]["median"]) < 1e-4

    # 3. Full BAR-BY-BAR macro check on XAUUSD_10Y_RL.csv.gz M5 pre-holdout + dxy_chg5 check!
    df_10y = pd.read_csv(p_10y)
    m5_rl = df_10y[df_10y["timeframe"] == "M5"].sort_values("time").drop_duplicates("time").reset_index(drop=True)
    dt_rl = pd.to_datetime(m5_rl["time"], unit="s").dt.tz_localize(TZ_ATHENS).dt.tz_convert("UTC")
    m5_rl["time_utc"] = ((dt_rl - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")
    m5_rl["dt_utc"] = dt_rl
    m5_rl["raw_dt"] = pd.to_datetime(m5_rl["time"], unit="s", utc=True)
    m5_rl["raw_date"] = m5_rl["raw_dt"].dt.strftime("%Y-%m-%d")

    # Pre-holdout M5 slice only!
    m5_pre = m5_rl[m5_rl["time_utc"] < cutoff_ep].copy()
    # Check if ANY macro column EVER changes mid-day within the same raw_date!
    midday_changes = {}
    for col in ("dxy_close", "dxy_chg1", "dxy_chg5", "us10y", "us10y_chg_bps", "vix", "vix_chg1"):
        nunq = m5_pre.groupby("raw_date")[col].nunique()
        bad_days = nunq[nunq > 1]
        midday_changes[col] = {
            "days_with_gt1_value": int(len(bad_days)),
            "sample_days": list(bad_days.index[:5]),
        }

    # Check dxy_chg5 directly against Yahoo Finance (which Fase 1 03d skipped!)
    yh_dxy = fetch_yahoo_daily("DX-Y.NYB", "2025-06-20", "2026-06-05")
    dates = list(yh_dxy["us_date"].values)
    chg5s = list(yh_dxy["chg5_r3"].values)
    idx_map = {ds: i for i, ds in enumerate(dates)}
    c5_prev = c5_same_leak = c5_other = 0
    for rd, grp in m5_pre.groupby("raw_date"):
        v = round(float(grp.iloc[0]["dxy_chg5"]), 3)
        prev_tds = [ds for ds in dates if ds < rd]
        if not prev_tds:
            continue
        p_val = chg5s[idx_map[prev_tds[-1]]]
        s_val = chg5s[idx_map[rd]] if rd in idx_map else None
        if pd.notna(p_val) and abs(v - float(p_val)) <= 0.05:
            c5_prev += 1
        elif s_val is not None and pd.notna(s_val) and abs(v - float(s_val)) <= 0.05:
            c5_same_leak += 1
        else:
            c5_other += 1

    # 4. Exact unpurged training label horizon for hfm-trader:3b (stride=18, MAX_HOLD_BARS=24 on M5)
    split_i = int(len(m5_rl) * 0.85)
    last_train_i = max(i for i in range(210, len(m5_rl) - 25, 18) if i < split_i)
    last_label_bar_i = last_train_i + 24
    unpurged_end_utc = m5_rl["dt_utc"].iloc[last_label_bar_i].isoformat()

    report = {
        "hashes_and_holdout_lock": "PASS",
        "external_m5_integrity": "PASS",
        "external_m5_rows": len(ext),
        "external_m5_leaked_holdout": 0,
        "external_overlap_recomputed": {
            "matched_bars": len(m),
            "match_rate_pct": round(match_pct, 3),
            "continuous_return_pairs": len(cont),
            "pearson_r": round(r_p, 6),
            "spearman_rho": round(r_s, 6),
            "median_basis_usd": round(med_basis, 4),
        },
        "histdata_2023_bars_by_month": ext_2023_by_mo,
        "macro_midday_changes_within_raw_date": midday_changes,
        "macro_dxy_chg5_vs_yahoo": {
            "matches_prev_td": c5_prev,
            "matches_same_day_LEAK": c5_same_leak,
            "other_holiday_lag2": c5_other,
        },
        "hfm_trader_3b_m5_contamination_exact": {
            "split_i": split_i,
            "last_train_state_idx": last_train_i,
            "last_train_state_utc": m5_rl["dt_utc"].iloc[last_train_i].isoformat(),
            "last_unpurged_label_bar_idx": last_label_bar_i,
            "last_unpurged_label_bar_utc": unpurged_end_utc,
        },
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
