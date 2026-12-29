"""Read-only probe of HFM MT5 XAUUSD specifications, server UTC offset, and history depth.

Strictly read-only MT5 calls: initialize, symbol_info, symbol_info_tick,
copy_rates_range (metadata only), copy_ticks_range (count only), shutdown.
Never touches order_send, order_check, account_info, or holdout returns.
"""
from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

import MetaTrader5 as mt5
import pandas as pd

OUT_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(r"d:\trading + github\hfm_trading_bot\ml_pipeline\data")


def decode_enum(prefix: str, val: int) -> list[str]:
    return [k for k in dir(mt5) if k.startswith(prefix) and getattr(mt5, k) == val]


def decode_bitmask(prefix: str, val: int) -> list[str]:
    return [k for k in dir(mt5) if k.startswith(prefix) and (val & getattr(mt5, k))]


def main() -> None:
    assert mt5.initialize(), f"MT5 init failed: {mt5.last_error()}"
    try:
        info = mt5.symbol_info("XAUUSD")
        assert info is not None, "XAUUSD symbol_info returned None"
        tick = mt5.symbol_info_tick("XAUUSD")
        now_utc = time.time()

        raw_info = info._asdict()
        raw_tick = tick._asdict() if tick is not None else None
        offset_sec = (tick.time - now_utc) if tick is not None else None
        offset_hrs = round(offset_sec / 3600.0, 2) if offset_sec is not None else None

        decoded = {
            "trade_exemode": decode_enum("SYMBOL_TRADE_EXECUTION_", info.trade_exemode),
            "swap_mode": decode_enum("SYMBOL_SWAP_MODE_", info.swap_mode),
            "trade_calc_mode": decode_enum("SYMBOL_CALC_MODE_", info.trade_calc_mode),
            "trade_mode": decode_enum("SYMBOL_TRADE_MODE_", info.trade_mode),
            "filling_mode_flags": decode_bitmask("SYMBOL_FILLING_", info.filling_mode),
            "order_mode_flags": decode_bitmask("SYMBOL_ORDER_", info.order_mode),
            "swap_rollover3days_name": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][info.swap_rollover3days],
        }

        # History depth metadata only (counts + first/last bar server timestamps)
        history_meta: dict[str, list[dict]] = {}
        for name, tf in [("M1", mt5.TIMEFRAME_M1), ("M5", mt5.TIMEFRAME_M5), ("M15", mt5.TIMEFRAME_M15), ("H1", mt5.TIMEFRAME_H1)]:
            rows = []
            for yr in range(2018, 2027):
                r = mt5.copy_rates_range(
                    "XAUUSD",
                    tf,
                    dt.datetime(yr, 1, 1, tzinfo=dt.timezone.utc),
                    dt.datetime(yr, 12, 31, 23, 59, tzinfo=dt.timezone.utc),
                )
                n = 0 if r is None else len(r)
                if n > 0:
                    t0 = dt.datetime.fromtimestamp(int(r[0]["time"]), dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
                    t1 = dt.datetime.fromtimestamp(int(r[-1]["time"]), dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
                    rows.append({"year": yr, "bars": n, "first_server_time": t0, "last_server_time": t1})
            history_meta[name] = rows

        # Probe earliest date with ticks (count only, no price analysis)
        tick_months = []
        for yr, mo in [(2025, 10), (2025, 12), (2026, 2), (2026, 4), (2026, 6), (2026, 7), (2026, 8), (2026, 9), (2026, 10), (2026, 11), (2026, 12)]:
            n_tk = 0
            probe_day = None
            for day in (10, 11, 12, 13, 14):
                t0 = dt.datetime(yr, mo, day, 12, 0, tzinfo=dt.timezone.utc)
                t1 = dt.datetime(yr, mo, day, 12, 5, tzinfo=dt.timezone.utc)
                tk = mt5.copy_ticks_range("XAUUSD", t0, t1, mt5.COPY_TICKS_ALL)
                if tk is not None and len(tk) > 0:
                    n_tk = len(tk)
                    probe_day = f"{yr}-{mo:02d}-{day:02d}"
                    break
            tick_months.append({"month": f"{yr}-{mo:02d}", "probe_day": probe_day, "ticks_5m": n_tk})

        # Verify server time vs CSV timestamp alignment on 2 pre-holdout days (summer DST + winter)
        csv_m5 = pd.read_csv(DATA_DIR / "XAUUSD_M5.csv")
        alignment_checks = []
        for label, d_start, d_end in [
            ("2025-10-15 (DST)", dt.datetime(2025, 10, 15, 0, 0, tzinfo=dt.timezone.utc), dt.datetime(2025, 10, 15, 23, 59, tzinfo=dt.timezone.utc)),
            ("2025-11-19 (Winter)", dt.datetime(2025, 11, 19, 0, 0, tzinfo=dt.timezone.utc), dt.datetime(2025, 11, 19, 23, 59, tzinfo=dt.timezone.utc)),
            ("2026-04-15 (DST)", dt.datetime(2026, 4, 15, 0, 0, tzinfo=dt.timezone.utc), dt.datetime(2026, 4, 15, 23, 59, tzinfo=dt.timezone.utc)),
        ]:
            r = mt5.copy_rates_range("XAUUSD", mt5.TIMEFRAME_M5, d_start, d_end)
            mt5_df = pd.DataFrame(r)
            # Find missing hour (daily gold market break) in MT5 server timestamps
            mt5_hrs = sorted(set(pd.to_datetime(mt5_df["time"], unit="s", utc=True).dt.hour.tolist()))
            missing_hrs = [h for h in range(24) if h not in mt5_hrs]
            # Match exact timestamp & close with CSV
            sample_t = int(mt5_df["time"].iloc[len(mt5_df) // 2])
            sample_c = float(mt5_df["close"].iloc[len(mt5_df) // 2])
            sample_sp = int(mt5_df["spread"].iloc[len(mt5_df) // 2])
            csv_match = csv_m5[csv_m5["time"] == sample_t]
            csv_exact = (
                len(csv_match) == 1
                and abs(float(csv_match["close"].iloc[0]) - sample_c) < 1e-6
                and int(csv_match["spread"].iloc[0]) == sample_sp
            )
            alignment_checks.append({
                "date": label,
                "mt5_bars": len(mt5_df),
                "mt5_present_hours_raw_epoch": mt5_hrs,
                "mt5_missing_hours_raw_epoch": missing_hrs,
                "sample_epoch": sample_t,
                "sample_dt_raw": dt.datetime.fromtimestamp(sample_t, dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
                "csv_exact_match": csv_exact,
            })

        out = {
            "captured_utc": dt.datetime.fromtimestamp(now_utc, dt.timezone.utc).isoformat(),
            "tick_time_raw_as_utc": dt.datetime.fromtimestamp(tick.time, dt.timezone.utc).isoformat() if tick else None,
            "server_minus_utc_hours": offset_hrs,
            "symbol_info": raw_info,
            "decoded_enums": decoded,
            "live_tick": raw_tick,
            "history_meta": history_meta,
            "tick_probe_5m": tick_months,
            "alignment_checks": alignment_checks,
        }
        out_path = OUT_DIR / "hfm_symbol_info.json"
        out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(json.dumps({
            "captured_utc": out["captured_utc"],
            "server_minus_utc_hours": offset_hrs,
            "decoded_enums": decoded,
            "key_specs": {
                "point": info.point,
                "digits": info.digits,
                "spread": info.spread,
                "spread_float": info.spread_float,
                "contract_size": info.trade_contract_size,
                "tick_size": info.trade_tick_size,
                "tick_value_acct_ccy": info.trade_tick_value,
                "stops_level": info.trade_stops_level,
                "freeze_level": info.trade_freeze_level,
                "swap_long": info.swap_long,
                "swap_short": info.swap_short,
                "swap_rollover3days": decoded["swap_rollover3days_name"],
                "volume_min": info.volume_min,
                "volume_max": info.volume_max,
                "volume_step": info.volume_step,
            },
            "history_meta": history_meta,
            "tick_probe_5m": tick_months,
            "alignment_checks": alignment_checks,
        }, indent=2))
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
