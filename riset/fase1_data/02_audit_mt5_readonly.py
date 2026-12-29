"""
Fase 1 — Audit Read-Only Riwayat Harga & Zona Waktu Server MT5 HFM.

ATURAN KERAS:
- HANYA memanggil fungsi read-only MT5: initialize, terminal_info, account_info (tanpa login/password),
  symbols_get, symbol_info, symbol_info_tick, copy_rates_range, copy_rates_from_pos.
- DILARANG memanggil order_send, order_check, atau membaca .env / config.json / state.db.
- DILARANG menghitung statistik arah/return pada 6 bulan terakhir.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

OUT_DIR = Path(r"d:\trading + github\riset\fase1_data")
CSV_M5 = Path(r"d:\trading + github\hfm_trading_bot\ml_pipeline\data\XAUUSD_M5.csv")


def probe_mt5() -> dict[str, Any]:
    res: dict[str, Any] = {"status": "unknown", "utc_now": datetime.now(timezone.utc).isoformat()}
    try:
        import MetaTrader5 as mt5
    except Exception as e:
        res["status"] = f"import_failed: {e}"
        return res

    if not mt5.initialize():
        res["status"] = f"initialize_failed: {mt5.last_error()}"
        return res

    try:
        ti = mt5.terminal_info()
        ai = mt5.account_info()
        res["status"] = "connected"
        res["terminal"] = {
            "connected": bool(getattr(ti, "connected", False)) if ti else False,
            "community_account": bool(getattr(ti, "community_account", False)) if ti else False,
            "trade_allowed": bool(getattr(ti, "trade_allowed", False)) if ti else False,
            "company": getattr(ti, "company", None) if ti else None,
            "name": getattr(ti, "name", None) if ti else None,
            "build": getattr(ti, "build", None) if ti else None,
        }
        res["account_public"] = {
            "server": getattr(ai, "server", None) if ai else None,
            "company": getattr(ai, "company", None) if ai else None,
            "trade_mode": getattr(ai, "trade_mode", None) if ai else None,  # 0=DEMO, 1=CONTEST, 2=REAL
            "currency": getattr(ai, "currency", None) if ai else None,
        }

        # Cari simbol XAUUSD yang aktif
        xau_syms = mt5.symbols_get("*XAU*")
        res["xau_symbols_found"] = [s.name for s in xau_syms] if xau_syms else []

        sym = None
        for cand in ["XAUUSD", "XAUUSD.m", "XAUUSD.pro", "XAUUSD.r", "XAUUSD.b"] + res["xau_symbols_found"]:
            info = mt5.symbol_info(cand)
            if info is not None:
                mt5.symbol_select(cand, True)
                sym = cand
                break

        res["selected_symbol"] = sym
        if sym is None:
            res["error"] = "No XAUUSD symbol available"
            return res

        info = mt5.symbol_info(sym)
        tick = mt5.symbol_info_tick(sym)
        now_utc_ts = datetime.now(timezone.utc).timestamp()

        res["symbol_specs"] = {
            "name": info.name,
            "digits": info.digits,
            "point": info.point,
            "spread_current_pts": info.spread,
            "spread_float": info.spread_float,
            "trade_contract_size": info.trade_contract_size,
            "trade_stops_level": info.trade_stops_level,
            "trade_freeze_level": info.trade_freeze_level,
            "swap_long": info.swap_long,
            "swap_short": info.swap_short,
            "swap_rollover3days": info.swap_rollover3days,
        }

        if tick is not None:
            offset_sec = float(tick.time) - now_utc_ts
            offset_hours = round(offset_sec / 3600.0, 3)
            res["clock_check"] = {
                "local_utc_epoch": round(now_utc_ts, 2),
                "local_utc_iso": datetime.fromtimestamp(now_utc_ts, tz=timezone.utc).isoformat(),
                "mt5_tick_epoch": int(tick.time),
                "mt5_tick_as_utc_iso": datetime.fromtimestamp(tick.time, tz=timezone.utc).isoformat(),
                "mt5_minus_utc_sec": round(offset_sec, 1),
                "mt5_minus_utc_hours": offset_hours,
                "bid": tick.bid,
                "ask": tick.ask,
            }

        # Cek seberapa jauh histori tersedia untuk M1, M5, M15, H1, D1
        tf_map = {
            "M1": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
            "H1": mt5.TIMEFRAME_H1,
            "D1": mt5.TIMEFRAME_D1,
        }
        history_spans = {}
        date_from_far = datetime(2010, 1, 1, tzinfo=timezone.utc)
        date_to_now = datetime.now(timezone.utc) + timedelta(days=2)

        mt5_m5_df = None
        for tf_name, tf_const in tf_map.items():
            rates = mt5.copy_rates_range(sym, tf_const, date_from_far, date_to_now)
            if rates is None or len(rates) == 0:
                # Fallback: copy_rates_from_pos dengan jumlah besar
                for n_try in (500_000, 200_000, 100_000, 50_000, 10_000):
                    rates = mt5.copy_rates_from_pos(sym, tf_const, 0, n_try)
                    if rates is not None and len(rates) > 0:
                        break
            if rates is None or len(rates) == 0:
                history_spans[tf_name] = {"rows": 0, "error": str(mt5.last_error())}
                continue
            times = rates["time"].astype("int64")
            min_t, max_t = int(times.min()), int(times.max())
            span_days = round((max_t - min_t) / 86400.0, 2)
            history_spans[tf_name] = {
                "rows": int(len(rates)),
                "min_epoch": min_t,
                "max_epoch": max_t,
                "min_raw_ts": datetime.fromtimestamp(min_t, tz=timezone.utc).isoformat(),
                "max_raw_ts": datetime.fromtimestamp(max_t, tz=timezone.utc).isoformat(),
                "span_days": span_days,
                "span_years": round(span_days / 365.25, 2),
            }
            if tf_name == "M5":
                mt5_m5_df = pd.DataFrame(rates)

        res["mt5_history_spans"] = history_spans

        # Cocokkan MT5 M5 terhadap CSV lokal XAUUSD_M5.csv (integritas bar / OHLC / timestamp)
        if mt5_m5_df is not None and CSV_M5.exists():
            csv_df = pd.read_csv(CSV_M5)
            merged = pd.merge(
                csv_df[["time", "open", "high", "low", "close", "tick_volume", "spread"]],
                mt5_m5_df[["time", "open", "high", "low", "close", "tick_volume", "spread"]],
                on="time",
                suffixes=("_csv", "_mt5"),
                how="outer",
                indicator=True,
            )
            both = merged[merged["_merge"] == "both"]
            compare: dict[str, Any] = {
                "csv_rows": int(len(csv_df)),
                "mt5_rows": int(len(mt5_m5_df)),
                "in_both": int(len(both)),
                "only_in_csv": int((merged["_merge"] == "left_only").sum()),
                "only_in_mt5": int((merged["_merge"] == "right_only").sum()),
            }
            if len(both) > 0:
                for col in ("open", "high", "low", "close"):
                    diff = (both[f"{col}_csv"] - both[f"{col}_mt5"]).abs()
                    compare[f"{col}_max_abs_diff"] = round(float(diff.max()), 6)
                    compare[f"{col}_exact_match_pct"] = round(float((diff < 1e-6).mean() * 100.0), 4)
                sp_diff = (both["spread_csv"] - both["spread_mt5"]).abs()
                compare["spread_exact_match_pct"] = round(float((sp_diff == 0).mean() * 100.0), 4)
                # Cek rentang bar baru di MT5 sesudah max timestamp CSV
                after_csv = mt5_m5_df[mt5_m5_df["time"] > int(csv_df["time"].max())]
                before_csv = mt5_m5_df[mt5_m5_df["time"] < int(csv_df["time"].min())]
                compare["mt5_bars_before_csv"] = int(len(before_csv))
                compare["mt5_bars_after_csv"] = int(len(after_csv))
                if len(before_csv):
                    compare["mt5_before_csv_min"] = datetime.fromtimestamp(int(before_csv["time"].min()), tz=timezone.utc).isoformat()
                if len(after_csv):
                    compare["mt5_after_csv_max"] = datetime.fromtimestamp(int(after_csv["time"].max()), tz=timezone.utc).isoformat()
            res["compare_mt5_vs_csv_m5"] = compare

            # Cek jam rollover MT5 M5 per bulan juga untuk DST
            t_s = pd.Series(mt5_m5_df["time"].astype("int64")).sort_values().drop_duplicates()
            dt_s = pd.to_datetime(t_s, unit="s", utc=True)
            diffs = t_s.diff()
            rmask = (diffs >= 3000) & (diffs <= 5400)
            if rmask.any():
                rdf = pd.DataFrame({
                    "prev_dt": dt_s.shift(1)[rmask].values,
                    "curr_dt": dt_s[rmask].values,
                })
                rdf["ym"] = rdf["prev_dt"].dt.strftime("%Y-%m")
                rdf["pair"] = rdf["prev_dt"].dt.strftime("%H:%M") + "->" + rdf["curr_dt"].dt.strftime("%H:%M")
                res["mt5_m5_rollover_by_month"] = {
                    ym: {"n": int(len(g)), "mode": g["pair"].mode().iloc[0]}
                    for ym, g in rdf.groupby("ym")
                }

    finally:
        mt5.shutdown()

    return res


def main() -> None:
    res = probe_mt5()
    out_path = OUT_DIR / "audit_mt5_readonly.json"
    out_path.write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    print(f"Saved: {out_path}")
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
