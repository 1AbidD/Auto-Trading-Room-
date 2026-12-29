"""Probe MT5 M1/M5 historical depth (monthly chunks), DST transition behavior,
earliest tick date (count only), and MT5 filling/order bitmask meanings.

Strictly read-only; no holdout price/return inspection.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import MetaTrader5 as mt5
import pandas as pd

OUT_DIR = Path(__file__).resolve().parent


def probe_tf_monthly(sym: str, tf: int, start_yr: int, end_yr: int) -> dict:
    first_bar = None
    last_bar = None
    total_bars = 0
    by_year: dict[int, int] = {}
    for yr in range(start_yr, end_yr + 1):
        for mo in range(1, 13):
            t0 = dt.datetime(yr, mo, 1, tzinfo=dt.timezone.utc)
            if mo == 12:
                t1 = dt.datetime(yr + 1, 1, 1, tzinfo=dt.timezone.utc)
            else:
                t1 = dt.datetime(yr, mo + 1, 1, tzinfo=dt.timezone.utc)
            r = mt5.copy_rates_range(sym, tf, t0, t1)
            n = 0 if r is None else len(r)
            if n > 0:
                total_bars += n
                by_year[yr] = by_year.get(yr, 0) + n
                b0 = int(r[0]["time"])
                b1 = int(r[-1]["time"])
                if first_bar is None or b0 < first_bar:
                    first_bar = b0
                if last_bar is None or b1 > last_bar:
                    last_bar = b1
    return {
        "total_bars": total_bars,
        "first_server_time": dt.datetime.fromtimestamp(first_bar, dt.timezone.utc).strftime("%Y-%m-%d %H:%M") if first_bar else None,
        "last_server_time": dt.datetime.fromtimestamp(last_bar, dt.timezone.utc).strftime("%Y-%m-%d %H:%M") if last_bar else None,
        "by_year": by_year,
    }


def main() -> None:
    assert mt5.initialize(), f"MT5 init failed: {mt5.last_error()}"
    try:
        m5_meta = probe_tf_monthly("XAUUSD", mt5.TIMEFRAME_M5, 2022, 2026)
        m1_meta = probe_tf_monthly("XAUUSD", mt5.TIMEFRAME_M1, 2024, 2026)

        # Find exact earliest day with ticks (checking only len(ticks), June-July 2026)
        earliest_tick_day = None
        for d in pd.date_range("2026-05-01", "2026-07-15", freq="D"):
            t0 = dt.datetime(d.year, d.month, d.day, 12, 0, tzinfo=dt.timezone.utc)
            t1 = dt.datetime(d.year, d.month, d.day, 12, 5, tzinfo=dt.timezone.utc)
            tk = mt5.copy_ticks_range("XAUUSD", t0, t1, mt5.COPY_TICKS_ALL)
            if tk is not None and len(tk) > 0:
                earliest_tick_day = {"date": d.strftime("%Y-%m-%d"), "ticks_5m": len(tk)}
                break

        # Verify DST switch dates (US DST vs EU DST gap weeks in pre-holdout!)
        # 2025 EU DST ended Sun Oct 26, US DST ended Sun Nov 2 -> check Wed Oct 29, 2025
        # 2026 US DST started Sun Mar 8, EU DST started Sun Mar 29 -> check Wed Mar 11, Mar 18, Mar 25, Apr 1, 2026
        # During CME Gold break (always 17:00-18:00 America/New_York):
        #   - If server follows US DST (NY+7h): missing hour is ALWAYS 00:00 server time
        #   - If server follows EU DST (EET): during US-only DST weeks (Mar 8-28, Oct 26-Nov 1),
        #     17:00 NY = 21:00 UTC = 23:00 server (EET=UTC+2)! So missing hour shifts to 23:00!
        dst_checks = []
        for date_str, note in [
            ("2025-10-22", "Both US+EU in DST"),
            ("2025-10-29", "Gap week: EU winter, US still DST"),
            ("2025-11-05", "Both US+EU in winter"),
            ("2026-03-04", "Both US+EU in winter"),
            ("2026-03-11", "Gap week: US DST, EU still winter"),
            ("2026-03-18", "Gap week: US DST, EU still winter"),
            ("2026-03-25", "Gap week: US DST, EU still winter"),
            ("2026-04-01", "Both US+EU in DST"),
        ]:
            y, m, d = map(int, date_str.split("-"))
            r = mt5.copy_rates_range(
                "XAUUSD",
                mt5.TIMEFRAME_M5,
                dt.datetime(y, m, d, 0, 0, tzinfo=dt.timezone.utc),
                dt.datetime(y, m, d, 23, 59, tzinfo=dt.timezone.utc),
            )
            df = pd.DataFrame(r)
            ts = pd.to_datetime(df["time"], unit="s", utc=True)
            hrs = sorted(set(ts.dt.hour.tolist()))
            missing = [h for h in range(24) if h not in hrs]
            # Also check which server hour has highest tick_volume spike on NFP/CPI or just first/last minute around break
            diffs = ts.diff().dropna()
            gaps = [
                {
                    "prev": str(ts.iloc[i - 1])[:16],
                    "next": str(ts.iloc[i])[:16],
                    "gap_min": int(diffs.iloc[i - 1].total_seconds() // 60),
                }
                for i in range(1, len(ts))
                if diffs.iloc[i - 1].total_seconds() > 300
            ]
            dst_checks.append({"date": date_str, "note": note, "missing_hrs_server": missing, "intraday_gaps": gaps})

        # Check all SYMBOL_ constants in mt5 for filling/order
        const_dump = {
            k: getattr(mt5, k)
            for k in dir(mt5)
            if any(k.startswith(p) for p in ("SYMBOL_FILLING", "ORDER_FILLING", "SYMBOL_ORDER", "SYMBOL_EXPIRATION"))
        }

        res = {
            "M5_meta": m5_meta,
            "M1_meta": m1_meta,
            "earliest_tick_day": earliest_tick_day,
            "dst_checks": dst_checks,
            "mt5_constants": const_dump,
        }
        (OUT_DIR / "mt5_depth_and_dst.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        print(json.dumps(res, indent=2))
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
