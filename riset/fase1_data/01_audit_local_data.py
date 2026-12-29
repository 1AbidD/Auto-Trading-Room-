"""
Fase 1 — Audit Menyeluruh Dataset Lokal (`hfm_trading_bot/ml_pipeline/data/`).

Aturan keras:
- READ-ONLY terhadap repo. Output hanya ditulis ke `riset/fase1_data/`.
- TIDAK menghitung return berarah / performa sinyal pada blok 6 bulan terakhir (holdout).
- Hanya mengaudit integritas struktural bar: rentang waktu, jumlah baris, duplikat,
  monotonisitas, frekuensi aktual, gap market vs akhir pekan/rollover, validitas OHLC,
  anomali/spike absolut (tak berarah), zona waktu & transisi DST.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(r"d:\trading + github")
DATA_DIR = REPO_ROOT / "hfm_trading_bot" / "ml_pipeline" / "data"
OUT_DIR = REPO_ROOT / "riset" / "fase1_data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_ohlc_frame(df: pd.DataFrame, name: str, expected_sec: int | None) -> dict[str, Any]:
    """Audit integritas bar OHLC tanpa menghitung statistik arah/return."""
    n = len(df)
    res: dict[str, Any] = {"name": name, "rows": int(n), "columns": list(df.columns)}
    if n == 0:
        return res

    t = pd.to_numeric(df["time"], errors="coerce")
    res["null_time"] = int(t.isna().sum())
    t_valid = t.dropna().astype("int64")
    dt_raw = pd.to_datetime(t_valid, unit="s", utc=True)

    res["min_epoch"] = int(t_valid.min())
    res["max_epoch"] = int(t_valid.max())
    res["min_raw_ts"] = dt_raw.min().isoformat()
    res["max_raw_ts"] = dt_raw.max().isoformat()
    res["span_days"] = round(float((dt_raw.max() - dt_raw.min()).total_seconds() / 86400.0), 2)
    res["span_months_approx"] = round(res["span_days"] / 30.4375, 2)

    # Monotonisitas & duplikat
    diffs_raw = t_valid.diff().dropna()
    res["is_strictly_increasing"] = bool((diffs_raw > 0).all())
    res["non_monotonic_steps"] = int((diffs_raw < 0).sum())
    res["duplicate_timestamps"] = int(t_valid.duplicated().sum())

    # Analisis frekuensi bar aktual pada data terurut & unik
    t_sorted = t_valid.sort_values().drop_duplicates()
    diffs = t_sorted.diff().dropna().astype("int64")
    vc = diffs.value_counts().head(15)
    res["top_delta_seconds"] = {str(int(k)): int(v) for k, v in vc.items()}
    res["median_delta_sec"] = int(diffs.median()) if len(diffs) else None

    # Klasifikasi gap (untuk intraday <= 3600s)
    if expected_sec is not None and expected_sec <= 3600 and len(diffs) > 0:
        dt_s = pd.to_datetime(t_sorted, unit="s", utc=True)
        prev_dt = dt_s.shift(1).iloc[1:]
        curr_dt = dt_s.iloc[1:]
        gap_mask = diffs > expected_sec
        gap_df = pd.DataFrame({
            "prev_dt": prev_dt.values,
            "curr_dt": curr_dt.values,
            "delta_sec": diffs.values,
        })[gap_mask.values]

        # Klasifikasi:
        # 1) Weekend gap: prev Friday (weekday=4) -> curr Sunday/Monday (weekday in {6,0}) & delta >= 40h
        # 2) Daily rollover gap: delta between 3000s (50m) and 5400s (90m) around daily break
        # 3) Holiday / long market closure: delta >= 4h (14400s) not weekend
        # 4) Intraday missing bars (market hours): expected_sec < delta < 3000s OR short unexpected gap
        wknd = (
            (gap_df["prev_dt"].dt.weekday == 4)
            & (gap_df["curr_dt"].dt.weekday.isin([6, 0]))
            & (gap_df["delta_sec"] >= 36 * 3600)
        )
        # Daily rollover ~60 menit (3600s + expected_sec, misal M5: 3900s = 65 menit atau 3600s = 60 menit; M15: 4500s)
        roll_min = max(expected_sec + 1800, 3000)
        roll_max = 5400
        rollover = (~wknd) & (gap_df["delta_sec"] >= roll_min) & (gap_df["delta_sec"] <= roll_max)
        long_close = (~wknd) & (~rollover) & (gap_df["delta_sec"] > roll_max)
        intraday_gap = (~wknd) & (~rollover) & (~long_close)

        missing_bars_intraday = int(((gap_df.loc[intraday_gap, "delta_sec"] // expected_sec) - 1).sum())
        res["gap_summary"] = {
            "expected_sec": expected_sec,
            "total_gaps_gt_expected": int(len(gap_df)),
            "weekend_gaps": int(wknd.sum()),
            "daily_rollover_gaps": int(rollover.sum()),
            "holiday_or_long_closure_gaps": int(long_close.sum()),
            "intraday_market_gaps_count": int(intraday_gap.sum()),
            "intraday_missing_bars_est": missing_bars_intraday,
        }

        # Distribusi jam rollover & weekend open/close (raw timestamp) untuk deteksi zona waktu & DST!
        if rollover.any():
            r_df = gap_df.loc[rollover].copy()
            r_df["ym"] = r_df["prev_dt"].dt.strftime("%Y-%m")
            r_df["prev_hm"] = r_df["prev_dt"].dt.strftime("%H:%M")
            r_df["curr_hm"] = r_df["curr_dt"].dt.strftime("%H:%M")
            res["rollover_prev_hm_top"] = r_df["prev_hm"].value_counts().head(10).to_dict()
            res["rollover_curr_hm_top"] = r_df["curr_hm"].value_counts().head(10).to_dict()
            by_month = {}
            for ym, g in r_df.groupby("ym"):
                by_month[ym] = {
                    "n": int(len(g)),
                    "mode_prev_hm": g["prev_hm"].mode().iloc[0],
                    "mode_curr_hm": g["curr_hm"].mode().iloc[0],
                }
            res["rollover_by_month_raw_ts"] = by_month

        if wknd.any():
            w_df = gap_df.loc[wknd].copy()
            w_df["ym"] = w_df["prev_dt"].dt.strftime("%Y-%m")
            w_df["fri_last_hm"] = w_df["prev_dt"].dt.strftime("%H:%M")
            w_df["sun_mon_first_wd_hm"] = w_df["curr_dt"].dt.strftime("%a %H:%M")
            res["weekend_fri_last_hm_top"] = w_df["fri_last_hm"].value_counts().head(10).to_dict()
            res["weekend_open_wd_hm_top"] = w_df["sun_mon_first_wd_hm"].value_counts().head(10).to_dict()

        # Simpan daftar 10 intraday gap terbesar & long closure terbesar (tanggal & durasi saja)
        if intraday_gap.any():
            top_ig = gap_df.loc[intraday_gap].sort_values("delta_sec", ascending=False).head(10)
            res["largest_intraday_gaps"] = [
                {"prev": str(r.prev_dt), "curr": str(r.curr_dt), "delta_min": round(r.delta_sec / 60.0, 1)}
                for r in top_ig.itertuples()
            ]
        if long_close.any():
            top_lc = gap_df.loc[long_close].sort_values("delta_sec", ascending=False).head(15)
            res["largest_long_closures"] = [
                {"prev": str(r.prev_dt), "curr": str(r.curr_dt), "delta_hours": round(r.delta_sec / 3600.0, 2)}
                for r in top_lc.itertuples()
            ]

    # Validitas OHLC (murni integritas struktural)
    o = pd.to_numeric(df["open"], errors="coerce")
    h = pd.to_numeric(df["high"], errors="coerce")
    l = pd.to_numeric(df["low"], errors="coerce")
    c = pd.to_numeric(df["close"], errors="coerce")

    ohlc_nan = int((o.isna() | h.isna() | l.isna() | c.isna()).sum())
    non_pos = int(((o <= 0) | (h <= 0) | (l <= 0) | (c <= 0)).sum())
    h_lt_l = int((h < l).sum())
    h_lt_oc = int((h < np.maximum(o, c) - 1e-9).sum())
    l_gt_oc = int((l > np.minimum(o, c) + 1e-9).sum())
    zero_range = int((h == l).sum())

    # Spike absolut (tak berarah): range bar (H-L)/O dan gap |O_t - C_{t-1}|/C_{t-1}
    df_s = df.assign(_t=t, _o=o, _h=h, _l=l, _c=c).sort_values("_t")
    bar_range_pct = ((df_s["_h"] - df_s["_l"]) / df_s["_o"].replace(0, np.nan)) * 100.0
    prev_c = df_s["_c"].shift(1)
    open_gap_pct = ((df_s["_o"] - prev_c).abs() / prev_c.replace(0, np.nan)) * 100.0
    dt_gap = df_s["_t"].diff()

    # Hanya cek extreme spike (> 2% untuk M5/M15, > 5% untuk H1/D1)
    thresh_range = 2.0 if (expected_sec is not None and expected_sec <= 900) else 5.0
    thresh_gap = 2.0 if (expected_sec is not None and expected_sec <= 900) else 5.0

    # Untuk open_gap_pct, pisahkan continuous bar (delta == expected_sec) vs after-gap
    if expected_sec is not None:
        cont_mask = dt_gap == expected_sec
    else:
        cont_mask = pd.Series(True, index=df_s.index)

    extreme_range_n = int((bar_range_pct > thresh_range).sum())
    extreme_cont_gap_n = int(((open_gap_pct > thresh_gap) & cont_mask).sum())

    res["ohlc_integrity"] = {
        "nan_ohlc": ohlc_nan,
        "price_le_zero": non_pos,
        "high_lt_low": h_lt_l,
        "high_lt_max_oc": h_lt_oc,
        "low_gt_min_oc": l_gt_oc,
        "zero_range_bars": zero_range,
        "min_price": round(float(l.min()), 4),
        "max_price": round(float(h.max()), 4),
        "bar_range_pct_p99": round(float(bar_range_pct.quantile(0.99)), 4),
        "bar_range_pct_max": round(float(bar_range_pct.max()), 4),
        "extreme_range_threshold_pct": thresh_range,
        "extreme_range_bars": extreme_range_n,
        "continuous_open_gap_pct_max": round(float(open_gap_pct[cont_mask].max()), 4) if cont_mask.any() else None,
        "extreme_cont_gap_threshold_pct": thresh_gap,
        "extreme_cont_gap_bars": extreme_cont_gap_n,
    }

    # Audit kolom spread & volume jika ada
    if "spread" in df.columns:
        sp = pd.to_numeric(df["spread"], errors="coerce")
        res["spread_col_integrity"] = {
            "nulls": int(sp.isna().sum()),
            "negative": int((sp < 0).sum()),
            "zero_count": int((sp == 0).sum()),
            "min": float(sp.min()),
            "median": float(sp.median()),
            "p95": float(sp.quantile(0.95)),
            "max": float(sp.max()),
        }
    vol_col = "tick_volume" if "tick_volume" in df.columns else ("volume" if "volume" in df.columns else None)
    if vol_col:
        v = pd.to_numeric(df[vol_col], errors="coerce")
        res["volume_col_integrity"] = {
            "col": vol_col,
            "nulls": int(v.isna().sum()),
            "zero_or_neg": int((v <= 0).sum()),
            "min": float(v.min()),
            "median": float(v.median()),
            "max": float(v.max()),
        }

    # Distribusi jam hari (0..23) untuk melihat jam mati (rollover) pada raw timestamp
    hour_counts = dt_raw.dt.hour.value_counts().sort_index()
    res["bar_count_by_raw_hour"] = {str(int(k)): int(v) for k, v in hour_counts.items()}

    # Cek tanggal-tanggal transisi DST (AS: Mar & Nov; EU: akhir Mar & akhir Okt) pada jam rollover
    if expected_sec is not None and expected_sec <= 900:
        # Cari hari di mana jam terakhir sebelum rollover berubah
        pass

    return res


def audit_dst_transitions(df: pd.DataFrame, expected_sec: int) -> list[dict[str, Any]]:
    """Lacak secara presisi tanggal perubahan jam rollover harian untuk membuktikan DST AS vs EU vs UTC."""
    t = pd.to_numeric(df["time"], errors="coerce").dropna().astype("int64").sort_values().drop_duplicates()
    dt = pd.to_datetime(t, unit="s", utc=True)
    diffs = t.diff()
    roll_min = max(expected_sec + 1800, 3000)
    mask = (diffs >= roll_min) & (diffs <= 5400)
    events = pd.DataFrame({
        "prev_dt": dt.shift(1)[mask].values,
        "curr_dt": dt[mask].values,
        "delta_sec": diffs[mask].values,
    })
    events["prev_hm"] = events["prev_dt"].dt.strftime("%H:%M")
    events["curr_hm"] = events["curr_dt"].dt.strftime("%H:%M")
    events["pair"] = events["prev_hm"] + "->" + events["curr_hm"]

    transitions = []
    prev_pair = None
    for row in events.itertuples():
        if prev_pair is not None and row.pair != prev_pair:
            transitions.append({
                "date": str(row.prev_dt.date()),
                "prev_dt": str(row.prev_dt),
                "curr_dt": str(row.curr_dt),
                "from_pattern": prev_pair,
                "to_pattern": row.pair,
                "delta_min": round(row.delta_sec / 60.0, 1),
            })
        prev_pair = row.pair
    return transitions


def audit_trade_table(path: Path) -> dict[str, Any]:
    df = pd.read_csv(path)
    res: dict[str, Any] = {
        "file": path.name,
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "rows": int(len(df)),
        "columns": list(df.columns),
    }
    if "symbol" in df.columns:
        res["symbols"] = df["symbol"].value_counts(dropna=False).to_dict()
    if "entry_time" in df.columns:
        et = pd.to_numeric(df["entry_time"], errors="coerce").dropna()
        if len(et):
            res["entry_time_min_raw"] = pd.to_datetime(et.min(), unit="s", utc=True).isoformat()
            res["entry_time_max_raw"] = pd.to_datetime(et.max(), unit="s", utc=True).isoformat()
    if "exit_time" in df.columns:
        xt = pd.to_numeric(df["exit_time"], errors="coerce").dropna()
        if len(xt):
            res["exit_time_min_raw"] = pd.to_datetime(xt.min(), unit="s", utc=True).isoformat()
            res["exit_time_max_raw"] = pd.to_datetime(xt.max(), unit="s", utc=True).isoformat()
    if "time" in df.columns:
        res["time_min"] = str(df["time"].min())
        res["time_max"] = str(df["time"].max())
    if "strategy_name" in df.columns:
        res["n_strategies"] = int(df["strategy_name"].nunique())
        res["top_strategies"] = df["strategy_name"].value_counts().head(10).to_dict()
    if "ticket" in df.columns:
        res["duplicate_tickets"] = int(df["ticket"].duplicated().sum())
    if "status" in df.columns:
        res["status_counts"] = df["status"].value_counts(dropna=False).to_dict()
    return res


def main() -> None:
    report: dict[str, Any] = {"data_dir": str(DATA_DIR), "ohlc_files": {}, "trade_and_other_files": {}}

    # 1. XAUUSD_M5.csv
    p_m5 = DATA_DIR / "XAUUSD_M5.csv"
    df_m5 = pd.read_csv(p_m5)
    m5_audit = audit_ohlc_frame(df_m5, "XAUUSD_M5.csv", expected_sec=300)
    m5_audit["size_bytes"] = p_m5.stat().st_size
    m5_audit["sha256"] = sha256_file(p_m5)
    m5_audit["dst_rollover_transitions"] = audit_dst_transitions(df_m5, 300)
    report["ohlc_files"]["XAUUSD_M5.csv"] = m5_audit

    # 2. XAUUSD_M15.csv
    p_m15 = DATA_DIR / "XAUUSD_M15.csv"
    df_m15 = pd.read_csv(p_m15)
    m15_audit = audit_ohlc_frame(df_m15, "XAUUSD_M15.csv", expected_sec=900)
    m15_audit["size_bytes"] = p_m15.stat().st_size
    m15_audit["sha256"] = sha256_file(p_m15)
    m15_audit["dst_rollover_transitions"] = audit_dst_transitions(df_m15, 900)
    report["ohlc_files"]["XAUUSD_M15.csv"] = m15_audit

    # 3. XAUUSD_10Y_RL.csv.gz (overall + per timeframe)
    p_10y = DATA_DIR / "XAUUSD_10Y_RL.csv.gz"
    df_10y = pd.read_csv(p_10y)
    tf_expected = {"D1": 86400, "H1": 3600, "M15": 900, "M5": 300}
    rl_audit: dict[str, Any] = {
        "file": p_10y.name,
        "size_bytes": p_10y.stat().st_size,
        "sha256": sha256_file(p_10y),
        "total_rows": int(len(df_10y)),
        "columns": list(df_10y.columns),
        "timeframe_counts": df_10y["timeframe"].value_counts(dropna=False).to_dict(),
        "overall_duplicate_timestamps_across_tf": int(df_10y["time"].duplicated().sum()),
        "per_timeframe": {},
    }
    for tf_name, grp in df_10y.groupby("timeframe", sort=False):
        exp_s = tf_expected.get(str(tf_name))
        sub_audit = audit_ohlc_frame(grp, f"XAUUSD_10Y_RL[{tf_name}]", expected_sec=exp_s)
        if exp_s is not None and exp_s <= 900:
            sub_audit["dst_rollover_transitions"] = audit_dst_transitions(grp, exp_s)
        rl_audit["per_timeframe"][str(tf_name)] = sub_audit

    # Cek kesamaan M5 di XAUUSD_10Y_RL.csv.gz vs XAUUSD_M5.csv (timestamp & OHLC)
    rl_m5 = df_10y[df_10y["timeframe"] == "M5"].copy()
    if len(rl_m5) > 0:
        merged = pd.merge(
            df_m5[["time", "open", "high", "low", "close"]],
            rl_m5[["time", "open", "high", "low", "close"]],
            on="time",
            suffixes=("_m5csv", "_10yrl"),
            how="outer",
            indicator=True,
        )
        both = merged[merged["_merge"] == "both"]
        max_abs_diff = float(
            np.max([
                (both["open_m5csv"] - both["open_10yrl"]).abs().max(),
                (both["high_m5csv"] - both["high_10yrl"]).abs().max(),
                (both["low_m5csv"] - both["low_10yrl"]).abs().max(),
                (both["close_m5csv"] - both["close_10yrl"]).abs().max(),
            ])
        ) if len(both) else None
        rl_audit["compare_m5_vs_XAUUSD_M5_csv"] = {
            "only_in_XAUUSD_M5_csv": int((merged["_merge"] == "left_only").sum()),
            "only_in_10Y_RL_M5": int((merged["_merge"] == "right_only").sum()),
            "in_both": int(len(both)),
            "max_abs_ohlc_diff": max_abs_diff,
        }

    # Cek juga M15 di XAUUSD_10Y_RL.csv.gz vs XAUUSD_M15.csv
    rl_m15 = df_10y[df_10y["timeframe"] == "M15"].copy()
    if len(rl_m15) > 0:
        merged15 = pd.merge(
            df_m15[["time", "open", "high", "low", "close"]],
            rl_m15[["time", "open", "high", "low", "close"]],
            on="time",
            suffixes=("_m15csv", "_10yrl"),
            how="outer",
            indicator=True,
        )
        both15 = merged15[merged15["_merge"] == "both"]
        max_abs_diff15 = float(
            np.max([
                (both15["open_m15csv"] - both15["open_10yrl"]).abs().max(),
                (both15["high_m15csv"] - both15["high_10yrl"]).abs().max(),
                (both15["low_m15csv"] - both15["low_10yrl"]).abs().max(),
                (both15["close_m15csv"] - both15["close_10yrl"]).abs().max(),
            ])
        ) if len(both15) else None
        rl_audit["compare_m15_vs_XAUUSD_M15_csv"] = {
            "only_in_XAUUSD_M15_csv": int((merged15["_merge"] == "left_only").sum()),
            "only_in_10Y_RL_M15": int((merged15["_merge"] == "right_only").sum()),
            "in_both": int(len(both15)),
            "max_abs_ohlc_diff": max_abs_diff15,
        }

    report["ohlc_files"]["XAUUSD_10Y_RL.csv.gz"] = rl_audit

    # 4. Semua file CSV lain di ml_pipeline/data/
    for csv_path in sorted(DATA_DIR.glob("*.csv")):
        if csv_path.name in ("XAUUSD_M5.csv", "XAUUSD_M15.csv"):
            continue
        report["trade_and_other_files"][csv_path.name] = audit_trade_table(csv_path)

    # 5. Ringkas file JSON di ml_pipeline/data/ (inventaris metadata)
    json_inv = {}
    for jp in sorted(DATA_DIR.glob("*.json")):
        json_inv[jp.name] = {"size_bytes": jp.stat().st_size, "sha256": sha256_file(jp)}
    report["json_inventory"] = json_inv

    out_path = OUT_DIR / "audit_local_data.json"
    out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(f"Saved: {out_path}")

    # Cetak ringkasan inti ke stdout
    for k in ("XAUUSD_M5.csv", "XAUUSD_M15.csv"):
        a = report["ohlc_files"][k]
        print(f"\n=== {k} ===")
        print(f"  rows={a['rows']:,} | span={a['min_raw_ts']} -> {a['max_raw_ts']} ({a['span_days']}d / ~{a['span_months_approx']}m)")
        print(f"  strict_inc={a['is_strictly_increasing']} dup={a['duplicate_timestamps']} gaps={a.get('gap_summary')}")
        print(f"  ohlc={a['ohlc_integrity']}")
        print(f"  rollover_prev_top={a.get('rollover_prev_hm_top')} | rollover_curr_top={a.get('rollover_curr_hm_top')}")
        print(f"  weekend_fri_last={a.get('weekend_fri_last_hm_top')} | weekend_open={a.get('weekend_open_wd_hm_top')}")
        print(f"  dst_transitions={a.get('dst_rollover_transitions')}")

    print("\n=== XAUUSD_10Y_RL.csv.gz ===")
    print(f"  total_rows={rl_audit['total_rows']:,} | tf_counts={rl_audit['timeframe_counts']}")
    print(f"  compare_m5={rl_audit.get('compare_m5_vs_XAUUSD_M5_csv')}")
    print(f"  compare_m15={rl_audit.get('compare_m15_vs_XAUUSD_M15_csv')}")
    for tf_k, sa in rl_audit["per_timeframe"].items():
        print(f"  [{tf_k}] rows={sa['rows']:,} | {sa['min_raw_ts']} -> {sa['max_raw_ts']} | med_dt={sa['median_delta_sec']}s | dup={sa['duplicate_timestamps']} | ohlc_bad={sa['ohlc_integrity']['high_lt_low']+sa['ohlc_integrity']['high_lt_max_oc']+sa['ohlc_integrity']['low_gt_min_oc']+sa['ohlc_integrity']['price_le_zero']+sa['ohlc_integrity']['nan_ohlc']}")


if __name__ == "__main__":
    main()
