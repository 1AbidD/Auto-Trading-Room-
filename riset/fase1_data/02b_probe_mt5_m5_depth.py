"""
Fase 1 — Probe Kedalaman Riwayat M5/M15/H1 MT5 HFM secara Chunked (Read-Only)
+ Pemeriksaan Detail Transisi DST per Bulan & Bar Terakhir Forming di CSV.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
DATA_DIR = Path(r"d:\trading + github\hfm_trading_bot\ml_pipeline\data")


def probe_chunked_mt5() -> dict[str, Any]:
    import MetaTrader5 as mt5

    res: dict[str, Any] = {}
    if not mt5.initialize():
        return {"error": str(mt5.last_error())}
    try:
        sym = "XAUUSD"
        mt5.symbol_select(sym, True)
        # Coba tarik M5 per setengah tahun mundur dari 2026 ke 2015
        m5_chunks = []
        for year in range(2026, 2014, -1):
            for m_start, m_end in [(7, 12), (1, 6)]:
                d0 = datetime(year, m_start, 1, tzinfo=timezone.utc)
                if m_end == 12:
                    d1 = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
                else:
                    d1 = datetime(year, 7, 1, tzinfo=timezone.utc)
                rates = mt5.copy_rates_range(sym, mt5.TIMEFRAME_M5, d0, d1)
                n = 0 if rates is None else len(rates)
                chunk_info: dict[str, Any] = {"window": f"{year}-H{1 if m_start==1 else 2}", "rows": int(n)}
                if n > 0:
                    chunk_info["min_raw_ts"] = datetime.fromtimestamp(int(rates["time"].min()), tz=timezone.utc).isoformat()
                    chunk_info["max_raw_ts"] = datetime.fromtimestamp(int(rates["time"].max()), tz=timezone.utc).isoformat()
                m5_chunks.append(chunk_info)
        res["m5_halfyear_chunks"] = m5_chunks

        # Coba juga M15 per tahun mundur
        m15_chunks = []
        for year in range(2026, 2014, -1):
            d0 = datetime(year, 1, 1, tzinfo=timezone.utc)
            d1 = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
            rates = mt5.copy_rates_range(sym, mt5.TIMEFRAME_M15, d0, d1)
            n = 0 if rates is None else len(rates)
            ci: dict[str, Any] = {"year": year, "rows": int(n)}
            if n > 0:
                ci["min_raw_ts"] = datetime.fromtimestamp(int(rates["time"].min()), tz=timezone.utc).isoformat()
                ci["max_raw_ts"] = datetime.fromtimestamp(int(rates["time"].max()), tz=timezone.utc).isoformat()
            m15_chunks.append(ci)
        res["m15_yearly_chunks"] = m15_chunks

        # Coba copy_rates_from_pos dengan offset besar untuk cek batas server
        m5_pos_probe = {}
        for pos in [0, 50000, 99000, 100000, 150000, 200000, 300000]:
            rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_M5, pos, 5)
            if rates is not None and len(rates) > 0:
                m5_pos_probe[str(pos)] = {
                    "rows": int(len(rates)),
                    "min_raw_ts": datetime.fromtimestamp(int(rates["time"].min()), tz=timezone.utc).isoformat(),
                    "max_raw_ts": datetime.fromtimestamp(int(rates["time"].max()), tz=timezone.utc).isoformat(),
                }
            else:
                m5_pos_probe[str(pos)] = {"rows": 0}
        res["m5_from_pos_probe"] = m5_pos_probe

        # Cek persis bar mana yang beda antara XAUUSD_M5.csv dan MT5
        csv_m5 = pd.read_csv(DATA_DIR / "XAUUSD_M5.csv")
        mt5_tail = mt5.copy_rates_range(
            sym,
            mt5.TIMEFRAME_M5,
            datetime(2026, 12, 6, tzinfo=timezone.utc),
            datetime(2026, 12, 8, tzinfo=timezone.utc),
        )
        if mt5_tail is not None and len(mt5_tail) > 0:
            df_mt = pd.DataFrame(mt5_tail)
            m = pd.merge(csv_m5, df_mt, on="time", suffixes=("_csv", "_mt5"))
            diff_mask = (
                ((m["open_csv"] - m["open_mt5"]).abs() > 1e-6)
                | ((m["high_csv"] - m["high_mt5"]).abs() > 1e-6)
                | ((m["low_csv"] - m["low_mt5"]).abs() > 1e-6)
                | ((m["close_csv"] - m["close_mt5"]).abs() > 1e-6)
            )
            diff_rows = m[diff_mask].copy()
            diff_rows["raw_ts"] = pd.to_datetime(diff_rows["time"], unit="s", utc=True).astype(str)
            res["csv_vs_mt5_diff_bars"] = diff_rows[
                ["raw_ts", "open_csv", "open_mt5", "high_csv", "high_mt5", "low_csv", "low_mt5", "close_csv", "close_mt5", "tick_volume_csv", "tick_volume_mt5"]
            ].to_dict(orient="records")
            res["csv_last_bar_raw_ts"] = str(pd.to_datetime(int(csv_m5["time"].max()), unit="s", utc=True))
    finally:
        mt5.shutdown()

    return res


def check_dst_detailed() -> dict[str, Any]:
    """Cek semua transisi rollover di XAUUSD_M15.csv (2024-05 s/d 2026-12) dan XAUUSD_M5.csv sekitar Maret & Okt-Nov."""
    out: dict[str, Any] = {}
    for fname, exp_s in [("XAUUSD_M5.csv", 300), ("XAUUSD_M15.csv", 900)]:
        df = pd.read_csv(DATA_DIR / fname)
        t = df["time"].astype("int64").sort_values().drop_duplicates()
        dt = pd.to_datetime(t, unit="s", utc=True)
        diffs = t.diff()
        # Semua gap antara 45 menit dan 24 jam (rollover & early close)
        mask = (diffs >= 2700) & (diffs <= 24 * 3600)
        ev = pd.DataFrame({
            "prev_dt": dt.shift(1)[mask].values,
            "curr_dt": dt[mask].values,
            "delta_min": (diffs[mask].values / 60.0),
        })
        ev["pair"] = ev["prev_dt"].dt.strftime("%H:%M") + "->" + ev["curr_dt"].dt.strftime("%H:%M")
        # Filter yang BUKAN pola standar 23:55->01:00 / 23:45->01:00
        std_pair = "23:55->01:00" if exp_s == 300 else "23:45->01:00"
        non_std = ev[ev["pair"] != std_pair]
        out[fname] = {
            "total_daily_or_holiday_gaps": int(len(ev)),
            "standard_pair": std_pair,
            "standard_count": int((ev["pair"] == std_pair).sum()),
            "non_standard_events": [
                {
                    "prev": str(r.prev_dt),
                    "curr": str(r.curr_dt),
                    "delta_min": round(float(r.delta_min), 1),
                    "pair": r.pair,
                }
                for r in non_std.itertuples()
            ],
        }
    return out


def main() -> None:
    res = {
        "mt5_chunked_depth": probe_chunked_mt5(),
        "dst_non_standard_gaps": check_dst_detailed(),
    }
    out_path = OUT_DIR / "audit_mt5_depth_and_dst.json"
    out_path.write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    print(f"Saved: {out_path}")
    print("\n=== M5 CHUNKED DEPTH ===")
    for c in res["mt5_chunked_depth"].get("m5_halfyear_chunks", []):
        if c["rows"] > 0:
            print(" ", c)
    print("\n=== M5 FROM_POS PROBE ===")
    print(json.dumps(res["mt5_chunked_depth"].get("m5_from_pos_probe"), indent=2))
    print("\n=== CSV VS MT5 DIFF BARS ===")
    print(json.dumps(res["mt5_chunked_depth"].get("csv_vs_mt5_diff_bars"), indent=2))
    print("\n=== NON-STANDARD ROLLOVER GAPS (XAUUSD_M5.csv) ===")
    for e in res["dst_non_standard_gaps"]["XAUUSD_M5.csv"]["non_standard_events"]:
        print(" ", e)


if __name__ == "__main__":
    main()
