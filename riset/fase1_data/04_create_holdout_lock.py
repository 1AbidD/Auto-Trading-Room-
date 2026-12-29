"""
Fase 1 — Penguncian Blok Holdout 6 Bulan Terakhir (`holdout_lock.json` + SHA256).

ATURAN KERAS:
- TIDAK menghitung return, arah harga, performa sinyal, atau statistik profit apapun
  pada blok 6 bulan terkunci!
- Hanya menghitung integritas bar (jumlah baris, gap, validitas OHLC) dan hash SHA256
  untuk memastikan blok holdout tidak berubah sampai Fase 7 resmi dibuka.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO_ROOT = Path(r"d:\trading + github")
DATA_DIR = REPO_ROOT / "hfm_trading_bot" / "ml_pipeline" / "data"
OUT_DIR = REPO_ROOT / "riset" / "fase1_data"

# HFM server mengikuti DST Eropa (Europe/Athens: EET UTC+2 winter, EEST UTC+3 summer),
# dibuktikan secara empiris di audit_mt5_depth_and_dst.json (pergeseran rollover 2025-10-27..30,
# 2026-03-09..26, dan 2026-10-26..29 cocok 100% dengan selisih EU DST vs US DST).
HFM_SERVER_TZ = ZoneInfo("Europe/Athens")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def raw_mt5_epoch_to_true_utc(epoch_series: pd.Series) -> pd.Series:
    """
    Konversi timestamp mentah MT5 HFM (server time EET/EEST yang disimpan sebagai
    epoch seolah UTC) menjadi pd.Timestamp berzona UTC sesungguhnya.
    """
    naive = pd.to_datetime(epoch_series.astype("int64"), unit="s")
    # Pada minggu ambiguitas jam 03:00..04:00 saat EU DST mundur (Minggu terakhir Oktober,
    # pasar tutup di hari Minggu 03:00 EET sehingga tidak ada bar market di jam ambigu).
    loc = naive.dt.tz_localize(HFM_SERVER_TZ, ambiguous="infer", nonexistent="shift_forward")
    return loc.dt.tz_convert("UTC")


def structural_integrity_only(df: pd.DataFrame) -> dict[str, Any]:
    """Hanya cek integritas bar (jumlah baris, gap, validitas OHLC). Zero stats arah/return!"""
    n = len(df)
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    t = df["time"].astype("int64")
    diffs = t.diff().dropna()
    return {
        "rows": int(n),
        "duplicate_timestamps": int(t.duplicated().sum()),
        "strictly_increasing": bool((diffs > 0).all()),
        "nan_ohlc": int((o.isna() | h.isna() | l.isna() | c.isna()).sum()),
        "price_le_zero": int(((o <= 0) | (h <= 0) | (l <= 0) | (c <= 0)).sum()),
        "high_lt_low": int((h < l).sum()),
        "high_lt_max_oc": int((h < np.maximum(o, c) - 1e-9).sum()),
        "low_gt_min_oc": int((l > np.minimum(o, c) + 1e-9).sum()),
        "gaps_gt_300s": int((diffs > 300).sum()),
        "intraday_gaps_300s_to_3000s": int(((diffs > 300) & (diffs < 3000)).sum()),
    }


def main() -> None:
    p_m5 = DATA_DIR / "XAUUSD_M5.csv"
    p_m15 = DATA_DIR / "XAUUSD_M15.csv"
    p_10y = DATA_DIR / "XAUUSD_10Y_RL.csv.gz"

    df_m5 = pd.read_csv(p_m5).sort_values("time").reset_index(drop=True)
    df_m5["true_utc"] = raw_mt5_epoch_to_true_utc(df_m5["time"])
    df_m5["raw_server_iso"] = pd.to_datetime(df_m5["time"], unit="s", utc=True).dt.strftime("%Y-%m-%dT%H:%M:%S")

    # Drop 1 candle terakhir yang terbukti UNCLOSED/FORMING (2026-12-07 02:45 server, tick_vol 1179 vs 2201 di MT5)
    forming_bar_epoch = int(df_m5["time"].iloc[-1])
    forming_bar_true_utc = df_m5["true_utc"].iloc[-1]
    df_closed = df_m5.iloc[:-1].copy()

    # Tepat 6 bulan kalender sebelum tanggal akhir dataset utama M5 (2026-12-07):
    # 2026-12-07 minus 6 bulan = 2026-06-07 (hari Minggu -> batas akhir pekan bersih!)
    cutoff_utc = pd.Timestamp("2026-06-07T00:00:00+00:00")

    train_val = df_closed[df_closed["true_utc"] < cutoff_utc].copy()
    holdout = df_closed[df_closed["true_utc"] >= cutoff_utc].copy()

    assert len(train_val) + len(holdout) == len(df_closed)
    assert len(train_val) > 0 and len(holdout) > 0

    # Hash SHA256 atas blok holdout (hanya time,open,high,low,close,tick_volume,spread,real_volume)
    # sehingga jika satu byte pun diubah/tercemar, verifikasi Fase 7 langsung gagal.
    holdout_canonical_bytes = holdout[
        ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
    ].to_csv(index=False, lineterminator="\n").encode("utf-8")
    holdout_block_sha256 = hashlib.sha256(holdout_canonical_bytes).hexdigest()

    train_val_canonical_bytes = train_val[
        ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
    ].to_csv(index=False, lineterminator="\n").encode("utf-8")
    train_val_block_sha256 = hashlib.sha256(train_val_canonical_bytes).hexdigest()

    # Referensi kontaminasi model AI `hfm-trader:3b` (85/15 split di colab_rl_grpo_qwen25_3b.ipynb)
    # HANYA membaca timestamp (tanpa melihat OHLC/return)!
    df_10y_ts = pd.read_csv(p_10y, usecols=["time", "timeframe"])
    ai_split_ref = {}
    for tf_k, grp in df_10y_ts.groupby("timeframe", sort=False):
        t_u = grp["time"].astype("int64").sort_values().drop_duplicates().reset_index(drop=True)
        n_tf = len(t_u)
        split_idx = int(n_tf * 0.85)
        is_mt5 = tf_k in ("M5", "M15", "H1")
        if is_mt5:
            dt_all = raw_mt5_epoch_to_true_utc(t_u)
        else:
            dt_all = pd.to_datetime(t_u, unit="s", utc=True)
        ai_split_ref[str(tf_k)] = {
            "total_bars": int(n_tf),
            "train_85pct_last_idx": int(split_idx - 1),
            "train_85pct_end_raw_server": str(pd.to_datetime(int(t_u.iloc[split_idx - 1]), unit="s", utc=True)),
            "train_85pct_end_true_utc": dt_all.iloc[split_idx - 1].isoformat(),
            "oos_15pct_start_true_utc": dt_all.iloc[split_idx].isoformat(),
            "oos_15pct_end_true_utc": dt_all.iloc[-1].isoformat(),
        }

    lock_obj: dict[str, Any] = {
        "schema_version": "1.0",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "primary_dataset": {
            "path": "hfm_trading_bot/ml_pipeline/data/XAUUSD_M5.csv",
            "sha256": sha256_file(p_m5),
            "total_rows_raw": int(len(df_m5)),
            "total_closed_bars": int(len(df_closed)),
            "excluded_last_forming_bar": {
                "raw_server_epoch": forming_bar_epoch,
                "raw_server_iso": df_m5["raw_server_iso"].iloc[-1],
                "true_utc": forming_bar_true_utc.isoformat(),
                "reason": "Proven unclosed/forming candle vs MT5 live history (tick_volume 1179 vs 2201, close 3808.05 vs 3807.45)",
            },
        },
        "timezone_specification": {
            "broker_server": "HFMarketsGlobal-Demo4",
            "raw_epoch_encoding": "MT5 broker server local time encoded as naive Unix seconds (NOT UTC!)",
            "proven_server_tz_iana": "Europe/Athens",
            "winter_offset": "UTC+2 (EET)",
            "summer_offset": "UTC+3 (EEST, follows European DST: last Sunday of March to last Sunday of October)",
            "conversion_rule": "pd.to_datetime(time, unit='s').dt.tz_localize('Europe/Athens').dt.tz_convert('UTC')",
        },
        "holdout_policy": {
            "rule": "Exact last 6 calendar months of primary M5 dataset (2026-06-07 .. 2026-12-07), clean weekend boundary.",
            "cutoff_utc": cutoff_utc.isoformat(),
            "strict_lock_notice": "DO NOT inspect returns, direction, signals, or strategy metrics on true_utc >= 2026-06-07T00:00:00+00:00 (including post-CSV MT5 bars 2026-12-07..2026-12-29) until Phase 7.",
        },
        "boundaries": {
            "train_val_start_utc": train_val["true_utc"].iloc[0].isoformat(),
            "train_val_end_utc": train_val["true_utc"].iloc[-1].isoformat(),
            "train_val_start_raw_server_epoch": int(train_val["time"].iloc[0]),
            "train_val_end_raw_server_epoch": int(train_val["time"].iloc[-1]),
            "train_val_end_raw_server_iso": train_val["raw_server_iso"].iloc[-1],
            "holdout_start_utc": holdout["true_utc"].iloc[0].isoformat(),
            "holdout_end_utc": holdout["true_utc"].iloc[-1].isoformat(),
            "holdout_start_raw_server_epoch": int(holdout["time"].iloc[0]),
            "holdout_end_raw_server_epoch": int(holdout["time"].iloc[-1]),
            "holdout_start_raw_server_iso": holdout["raw_server_iso"].iloc[0],
            "holdout_end_raw_server_iso": holdout["raw_server_iso"].iloc[-1],
            "holdout_calendar_days": round(
                (holdout["true_utc"].iloc[-1] - holdout["true_utc"].iloc[0]).total_seconds() / 86400.0, 2
            ),
            "train_val_calendar_days": round(
                (train_val["true_utc"].iloc[-1] - train_val["true_utc"].iloc[0]).total_seconds() / 86400.0, 2
            ),
        },
        "integrity_only_no_returns": {
            "train_val": structural_integrity_only(train_val),
            "holdout": structural_integrity_only(holdout),
        },
        "hashes": {
            "XAUUSD_M5_csv_sha256": sha256_file(p_m5),
            "XAUUSD_M15_csv_sha256": sha256_file(p_m15),
            "XAUUSD_10Y_RL_csv_gz_sha256": sha256_file(p_10y),
            "train_val_block_csv_sha256": train_val_block_sha256,
            "holdout_block_csv_sha256": holdout_block_sha256,
        },
        "ai_model_contamination_reference_timestamps_only": {
            "note": "colab_rl_grpo_qwen25_3b.ipynb splits each timeframe 85%/15% of XAUUSD_10Y_RL.csv.gz. M5/M15/H1 train slices overlap into the 6-month holdout!",
            "per_timeframe_85pct_cutoffs": ai_split_ref,
        },
    }

    out_json = OUT_DIR / "holdout_lock.json"
    out_json.write_text(json.dumps(lock_obj, indent=2), encoding="utf-8")

    # Tulis juga file .sha256 pendamping untuk verifikasi instan
    lock_file_sha = sha256_file(out_json)
    sha_txt = (
        f"{lock_file_sha}  holdout_lock.json\n"
        f"{lock_obj['hashes']['XAUUSD_M5_csv_sha256']}  XAUUSD_M5.csv\n"
        f"{lock_obj['hashes']['holdout_block_csv_sha256']}  holdout_block_canonical_csv\n"
        f"{lock_obj['hashes']['train_val_block_csv_sha256']}  train_val_block_canonical_csv\n"
    )
    (OUT_DIR / "holdout_lock.sha256").write_text(sha_txt, encoding="utf-8")

    print(f"Saved: {out_json} (sha256={lock_file_sha})")
    print(json.dumps(lock_obj, indent=2))


if __name__ == "__main__":
    main()
