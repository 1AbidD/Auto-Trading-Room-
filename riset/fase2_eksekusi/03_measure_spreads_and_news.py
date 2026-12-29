"""Fase 2 Task 1: Empirical XAUUSD spread, rollover, and NFP/CPI/FOMC analysis.

Data: Read-only HFM MT5 historical bars strictly BEFORE 2026-06-01 00:00:00 UTC
(protecting the locked 6-month holdout completely).
Cross-checks local XAUUSD_M5.csv and multi-year MT5 M15 (2022-2026).
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import MetaTrader5 as mt5
import numpy as np
import pandas as pd

OUT_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(r"d:\trading + github\hfm_trading_bot\ml_pipeline\data")
HOLDOUT_LOCK_PATH = Path(r"d:\trading + github\riset\fase1_data\holdout_lock.json")
HOLDOUT_LOCK = json.loads(HOLDOUT_LOCK_PATH.read_text(encoding="utf-8"))
PRE_HOLDOUT_END_UTC = pd.Timestamp(HOLDOUT_LOCK["holdout_policy"]["cutoff_utc"])  # 2026-06-07T00:00:00+00:00
MAX_RAW_SERVER_EPOCH = int(HOLDOUT_LOCK["boundaries"]["train_val_end_raw_server_epoch"])  # 1780703700
TZ_SERVER = ZoneInfo(HOLDOUT_LOCK["timezone_specification"]["proven_server_tz_iana"])  # Europe/Athens
TZ_NY = ZoneInfo("America/New_York")
TZ_WIB = ZoneInfo("Asia/Jakarta")

# Official verified BLS (bls.gov) & Federal Reserve (federalreserve.gov) release dates in pre-holdout
# Format: (event_type, date_str, ny_time_str, note)
EVENTS = [
    # NFP (BLS Employment Situation, 08:30 AM ET)
    ("NFP", "2025-08-01", "08:30", "Jul 2025 NFP"),
    ("NFP", "2025-09-05", "08:30", "Aug 2025 NFP"),
    ("NFP", "2025-11-20", "08:30", "Sep 2025 NFP (delayed by Oct-Nov 2025 shutdown)"),
    ("NFP", "2025-12-16", "08:30", "Nov 2025 NFP (delayed; Oct NFP not published)"),
    ("NFP", "2026-01-09", "08:30", "Dec 2025 NFP"),
    ("NFP", "2026-02-11", "08:30", "Jan 2026 NFP (delayed by 2026 lapse)"),
    ("NFP", "2026-03-06", "08:30", "Feb 2026 NFP"),
    ("NFP", "2026-04-03", "08:30", "Mar 2026 NFP (Good Friday - verify market open)"),
    ("NFP", "2026-05-08", "08:30", "Apr 2026 NFP"),
    ("NFP", "2026-06-05", "08:30", "May 2026 NFP"),
    # CPI (BLS Consumer Price Index, 08:30 AM ET)
    ("CPI", "2025-08-13", "08:30", "Jul 2025 CPI"),
    ("CPI", "2025-09-11", "08:30", "Aug 2025 CPI"),
    ("CPI", "2025-10-24", "08:30", "Sep 2025 CPI (delayed by shutdown)"),
    ("CPI", "2025-12-18", "08:30", "Oct/Nov 2025 CPI (combined delayed release)"),
    ("CPI", "2026-01-13", "08:30", "Dec 2025 CPI"),
    ("CPI", "2026-02-13", "08:30", "Jan 2026 CPI (delayed by 2026 lapse)"),
    ("CPI", "2026-03-11", "08:30", "Feb 2026 CPI (US-EU DST mismatch week)"),
    ("CPI", "2026-04-10", "08:30", "Mar 2026 CPI"),
    ("CPI", "2026-05-12", "08:30", "Apr 2026 CPI"),
    # FOMC Statement (Federal Reserve, 14:00 PM ET)
    ("FOMC", "2025-07-30", "14:00", "Jul 2025 FOMC"),
    ("FOMC", "2025-09-17", "14:00", "Sep 2025 FOMC (SEP)"),
    ("FOMC", "2025-10-29", "14:00", "Oct 2025 FOMC (US-EU DST mismatch week)"),
    ("FOMC", "2025-12-10", "14:00", "Dec 2025 FOMC (SEP)"),
    ("FOMC", "2026-01-28", "14:00", "Jan 2026 FOMC"),
    ("FOMC", "2026-03-18", "14:00", "Mar 2026 FOMC (SEP, US-EU DST mismatch week)"),
    ("FOMC", "2026-04-29", "14:00", "Apr 2026 FOMC"),
]


def fetch_mt5_monthly(sym: str, tf: int, start_yr: int, start_mo: int, end_yr: int, end_mo: int) -> pd.DataFrame:
    chunks = []
    yr, mo = start_yr, start_mo
    while (yr, mo) <= (end_yr, end_mo):
        t0 = dt.datetime(yr, mo, 1, tzinfo=dt.timezone.utc)
        ny, nm = (yr + 1, 1) if mo == 12 else (yr, mo + 1)
        t1 = dt.datetime(ny, nm, 1, tzinfo=dt.timezone.utc)
        r = mt5.copy_rates_range(sym, tf, t0, t1)
        if r is not None and len(r) > 0:
            chunks.append(pd.DataFrame(r))
        yr, mo = ny, nm
    df = pd.concat(chunks, ignore_index=True)
    df = df.drop_duplicates(subset=["time"]).sort_values("time").reset_index(drop=True)
    # Convert MT5 server wall-clock epoch -> Europe/Nicosia -> UTC
    naive = pd.to_datetime(df["time"], unit="s")
    localized = naive.dt.tz_localize(TZ_SERVER, ambiguous="NaT", nonexistent="NaT")
    assert localized.isna().sum() == 0, f"Unexpected DST ambiguous/nonexistent bars: {localized.isna().sum()}"
    df["ts_utc"] = localized.dt.tz_convert("UTC")
    df["ts_wib"] = df["ts_utc"].dt.tz_convert(TZ_WIB)
    df["ts_ny"] = df["ts_utc"].dt.tz_convert(TZ_NY)
    # STRICT pre-holdout filter (aligned with fase1_data/holdout_lock.json)
    df = df[(df["ts_utc"] < PRE_HOLDOUT_END_UTC) & (df["time"] <= MAX_RAW_SERVER_EPOCH)].reset_index(drop=True)
    assert df["ts_utc"].max() < PRE_HOLDOUT_END_UTC, "HOLDOUT VIOLATION DETECTED!"
    assert int(df["time"].max()) <= MAX_RAW_SERVER_EPOCH, "RAW SERVER EPOCH HOLDOUT VIOLATION!"
    return df


def compute_atr14(df: pd.DataFrame) -> pd.Series:
    """Matches hfm_trading_bot/agent_desk/desk/market.py atr(df, 14) exactly."""
    pc = df["close"].shift(1)
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()


def spread_stats(s: pd.Series) -> dict:
    arr = s.to_numpy(dtype=float)
    if len(arr) == 0:
        return {"n": 0}
    q = np.percentile(arr, [25, 50, 75, 90, 95, 99])
    return {
        "n": int(len(arr)),
        "mean_pts": round(float(arr.mean()), 2),
        "p25_pts": round(float(q[0]), 2),
        "median_pts": round(float(q[1]), 2),
        "p75_pts": round(float(q[2]), 2),
        "p90_pts": round(float(q[3]), 2),
        "p95_pts": round(float(q[4]), 2),
        "p99_pts": round(float(q[5]), 2),
        "max_pts": round(float(arr.max()), 2),
        "median_usd": round(float(q[1]) * 0.01, 4),
        "p75_usd": round(float(q[2]) * 0.01, 4),
        "p90_usd": round(float(q[3]) * 0.01, 4),
        "p95_usd": round(float(q[4]) * 0.01, 4),
        "p99_usd": round(float(q[5]) * 0.01, 4),
        "max_usd": round(float(arr.max()) * 0.01, 4),
    }


def classify_session_bot(ts_utc: pd.Timestamp) -> str:
    """Exact copy of tactics_rl.classify_session logic (naive UTC)."""
    h = ts_utc.hour + ts_utc.minute / 60.0
    if 21.75 <= h <= 23.15:
        return "rollover_dead"
    if 12.0 <= h < 16.5:
        return "london_ny_overlap"
    if 7.0 <= h < 12.0:
        return "london_core"
    if 16.5 <= h < 20.5:
        return "ny_afternoon"
    return "asia_session"


def classify_session_dst_aware(ts_utc: pd.Timestamp, ts_ny: pd.Timestamp) -> str:
    """DST-aware session classification: rollover anchored to 16:45-18:30 America/New_York."""
    ny_h = ts_ny.hour + ts_ny.minute / 60.0
    if 16.75 <= ny_h < 18.50:  # 16:45-18:30 NY (15m pre-break + 60m CME break + 30m post-reopen)
        return "rollover_dead"
    h = ts_utc.hour + ts_utc.minute / 60.0
    if 12.0 <= h < 16.5:
        return "london_ny_overlap"
    if 7.0 <= h < 12.0:
        return "london_core"
    if 16.5 <= h < 20.75:
        return "ny_afternoon"
    return "asia_session"


def main() -> None:
    assert mt5.initialize(), f"MT5 init failed: {mt5.last_error()}"
    try:
        m5 = fetch_mt5_monthly("XAUUSD", mt5.TIMEFRAME_M5, 2025, 7, 2026, 6)
        m15 = fetch_mt5_monthly("XAUUSD", mt5.TIMEFRAME_M15, 2022, 9, 2026, 6)
        h1 = fetch_mt5_monthly("XAUUSD", mt5.TIMEFRAME_H1, 2025, 7, 2026, 6)
    finally:
        mt5.shutdown()

    # Self-check 1: DST conversion verification on known dates
    def check_bar_utc(server_iso: str, expected_utc_iso: str) -> None:
        epoch = int(pd.Timestamp(server_iso).timestamp())
        # Use calendar epoch from naive UTC interpretation matching MT5 server encoding
        raw_t = int(dt.datetime.fromisoformat(server_iso).replace(tzinfo=dt.timezone.utc).timestamp())
        row = m5[m5["time"] == raw_t]
        assert len(row) == 1, f"Missing expected check bar {server_iso}"
        actual = row["ts_utc"].iloc[0].strftime("%Y-%m-%d %H:%M")
        assert actual == expected_utc_iso, f"DST check failed for {server_iso}: got {actual}, want {expected_utc_iso}"

    check_bar_utc("2025-10-15 01:00:00", "2025-10-14 22:00")  # EEST (+3)
    check_bar_utc("2025-10-29 22:55:00", "2025-10-29 20:55")  # EET (+2) while US still EDT
    check_bar_utc("2025-11-19 01:00:00", "2025-11-18 23:00")  # EET (+2)
    check_bar_utc("2026-03-18 22:55:00", "2026-03-18 20:55")  # EET (+2) while US already EDT
    check_bar_utc("2026-04-01 01:00:00", "2026-03-31 22:00")  # EEST (+3)

    # Self-check 2: Cross-check local XAUUSD_M5.csv strictly on overlapping pre-holdout rows
    csv_m5 = pd.read_csv(DATA_DIR / "XAUUSD_M5.csv")
    merged_csv = m5[["time", "open", "high", "low", "close", "spread"]].merge(
        csv_m5[["time", "open", "high", "low", "close", "spread"]],
        on="time",
        suffixes=("_mt5", "_csv"),
    )
    max_close_diff = float((merged_csv["close_mt5"] - merged_csv["close_csv"]).abs().max())
    spread_match_pct = float((merged_csv["spread_mt5"] == merged_csv["spread_csv"]).mean() * 100.0)
    assert max_close_diff < 1e-6, f"CSV vs MT5 close mismatch: {max_close_diff}"
    assert spread_match_pct > 99.99, f"CSV vs MT5 spread mismatch: {spread_match_pct}%"

    # Compute ATR(14), candle range, open gap
    m5["atr14"] = compute_atr14(m5)
    m5["range_hl"] = m5["high"] - m5["low"]
    m5["body_abs"] = (m5["close"] - m5["open"]).abs()
    m5["wick_total"] = m5["range_hl"] - m5["body_abs"]
    m5["dt_prev_min"] = m5["ts_utc"].diff().dt.total_seconds() / 60.0
    # Bar-to-bar gap only on contiguous 5m bars (exclude daily break / weekend gaps separately)
    m5["open_gap_abs"] = (m5["open"] - m5["close"].shift(1)).abs()
    m5["is_contiguous"] = m5["dt_prev_min"] == 5.0

    m5["hour_utc"] = m5["ts_utc"].dt.hour
    m5["hour_wib"] = m5["ts_wib"].dt.hour
    m5["dow_utc"] = m5["ts_utc"].dt.day_of_week  # 0=Mon..6=Sun
    m5["session_bot"] = [classify_session_bot(t) for t in m5["ts_utc"]]
    m5["session_dst"] = [classify_session_dst_aware(tu, tn) for tu, tn in zip(m5["ts_utc"], m5["ts_ny"])]

    # Classify DST regime per bar
    m5["eu_offset"] = m5["ts_utc"].apply(lambda t: int(t.astimezone(TZ_SERVER).utcoffset().total_seconds() // 3600))
    m5["us_offset"] = m5["ts_utc"].apply(lambda t: int(t.astimezone(TZ_NY).utcoffset().total_seconds() // 3600))
    m5["dst_regime"] = np.where(
        (m5["eu_offset"] == 3) & (m5["us_offset"] == -4),
        "both_dst",
        np.where((m5["eu_offset"] == 2) & (m5["us_offset"] == -5), "both_winter", "us_dst_eu_winter_mismatch"),
    )

    # Save clean pre-holdout M5 dataset for Script 04
    m5_save = m5[[
        "time", "ts_utc", "ts_wib", "open", "high", "low", "close",
        "tick_volume", "spread", "atr14", "range_hl", "open_gap_abs",
        "is_contiguous", "hour_utc", "hour_wib", "dow_utc",
        "session_bot", "session_dst", "dst_regime",
    ]].copy()
    m5_save.to_csv(OUT_DIR / "pre_holdout_m5.csv.gz", index=False, compression="gzip")

    # 1. Overall & hourly (UTC + WIB) spread + ATR14 table
    hourly_rows = []
    for h_utc in range(24):
        sub = m5[m5["hour_utc"] == h_utc]
        st = spread_stats(sub["spread"])
        st["hour_utc"] = h_utc
        st["hour_wib"] = (h_utc + 7) % 24
        st["atr14_median_usd"] = round(float(sub["atr14"].dropna().median()), 4) if len(sub) else None
        st["atr14_p75_usd"] = round(float(sub["atr14"].dropna().quantile(0.75)), 4) if len(sub) else None
        st["range_hl_median_usd"] = round(float(sub["range_hl"].median()), 4) if len(sub) else None
        st["spread_pct_of_atr_median"] = (
            round(st["median_usd"] / st["atr14_median_usd"] * 100.0, 2)
            if st.get("atr14_median_usd") else None
        )
        hourly_rows.append(st)
    pd.DataFrame(hourly_rows).to_csv(OUT_DIR / "spread_by_hour_utc_wib.csv", index=False)

    # 2. Day of week (UTC)
    dow_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    dow_rows = []
    for d in [0, 1, 2, 3, 4, 6]:
        sub = m5[m5["dow_utc"] == d]
        if len(sub) == 0:
            continue
        st = spread_stats(sub["spread"])
        st["dow_utc"] = dow_names[d]
        st["atr14_median_usd"] = round(float(sub["atr14"].dropna().median()), 4)
        dow_rows.append(st)
    pd.DataFrame(dow_rows).to_csv(OUT_DIR / "spread_by_dow_utc.csv", index=False)

    # 3. Session summary (both bot naive and DST-aware)
    sess_bot_stats = {}
    sess_dst_stats = {}
    for col, target in [("session_bot", sess_bot_stats), ("session_dst", sess_dst_stats)]:
        for s_name in ["asia_session", "london_core", "london_ny_overlap", "ny_afternoon", "rollover_dead"]:
            sub = m5[m5[col] == s_name]
            st = spread_stats(sub["spread"])
            st["atr14_median_usd"] = round(float(sub["atr14"].dropna().median()), 4)
            st["atr14_p25_usd"] = round(float(sub["atr14"].dropna().quantile(0.25)), 4)
            st["atr14_p75_usd"] = round(float(sub["atr14"].dropna().quantile(0.75)), 4)
            st["atr14_mean_usd"] = round(float(sub["atr14"].dropna().mean()), 4)
            st["contiguous_gap_p90_pts"] = round(float(sub.loc[sub["is_contiguous"], "open_gap_abs"].quantile(0.90) * 100), 2)
            st["contiguous_gap_p95_pts"] = round(float(sub.loc[sub["is_contiguous"], "open_gap_abs"].quantile(0.95) * 100), 2)
            st["contiguous_gap_p99_pts"] = round(float(sub.loc[sub["is_contiguous"], "open_gap_abs"].quantile(0.99) * 100), 2)
            target[s_name] = st

    # 4. Rollover window analysis (20:30-23:45 UTC, 5-min granularity by DST regime + overall 21:00-23:00 UTC)
    rollover_21_23 = spread_stats(m5[(m5["hour_utc"] >= 21) & (m5["hour_utc"] < 23)]["spread"])
    rollover_2045_2330 = []
    m5["hhmm_utc"] = m5["ts_utc"].dt.strftime("%H:%M")
    window_slots = [
        f"{h:02d}:{mi:02d}"
        for h in (20, 21, 22, 23)
        for mi in range(0, 60, 5)
        if (h, mi) >= (20, 30) and (h, mi) <= (23, 30)
    ]
    for reg in ["both_dst", "both_winter", "us_dst_eu_winter_mismatch"]:
        sub_reg = m5[m5["dst_regime"] == reg]
        for slot in window_slots:
            s_slot = sub_reg[sub_reg["hhmm_utc"] == slot]
            if len(s_slot) == 0:
                continue
            st = spread_stats(s_slot["spread"])
            st["dst_regime"] = reg
            st["hhmm_utc"] = slot
            h_i, m_i = map(int, slot.split(":"))
            st["hhmm_wib"] = f"{(h_i + 7) % 24:02d}:{m_i:02d}"
            rollover_2045_2330.append(st)
    pd.DataFrame(rollover_2045_2330).to_csv(OUT_DIR / "spread_rollover_5m_by_dst.csv", index=False)

    # Quantify tactics_rl.py DST rollover bug directly:
    # During Summer DST (both_dst), 20:45-20:55 UTC (pre-close) and 22:00-22:15 UTC (reopen)
    # Check what spread occurs at 20:45-20:55 UTC (missed by bot's 21.75-23.15 filter!) and 23:10-23:30 UTC in winter!
    dst_bug_stats = {
        "summer_preclose_2045_2055_utc_missed_by_bot": spread_stats(
            m5[(m5["dst_regime"] == "both_dst") & (m5["hhmm_utc"].isin(["20:45", "20:50", "20:55"]))]["spread"]
        ),
        "summer_reopen_2200_2215_utc_inside_bot_filter": spread_stats(
            m5[(m5["dst_regime"] == "both_dst") & (m5["hhmm_utc"].isin(["22:00", "22:05", "22:10", "22:15"]))]["spread"]
        ),
        "winter_preclose_2145_2155_utc_inside_bot_filter": spread_stats(
            m5[(m5["dst_regime"] == "both_winter") & (m5["hhmm_utc"].isin(["21:45", "21:50", "21:55"]))]["spread"]
        ),
        "winter_reopen_2300_2305_utc_inside_bot_filter": spread_stats(
            m5[(m5["dst_regime"] == "both_winter") & (m5["hhmm_utc"].isin(["23:00", "23:05"]))]["spread"]
        ),
        "winter_post_reopen_2310_2330_utc_missed_by_bot": spread_stats(
            m5[(m5["dst_regime"] == "both_winter") & (m5["hhmm_utc"].isin(["23:10", "23:15", "23:20", "23:25", "23:30"]))]["spread"]
        ),
        "sunday_open_first_30m_utc": spread_stats(
            m5[(m5["dow_utc"] == 6) & (m5["hour_utc"].isin([22, 23])) & (m5["ts_utc"].dt.minute < 30)]["spread"]
        ),
        "friday_last_30m_utc": spread_stats(
            m5[(m5["dow_utc"] == 4) & (
                ((m5["dst_regime"] != "both_winter") & (m5["hhmm_utc"] >= "20:30")) |
                ((m5["dst_regime"] == "both_winter") & (m5["hhmm_utc"] >= "21:30"))
            )]["spread"]
        ),
    }

    # 5. MqlRates.spread minimum-of-N compression check (M5 vs M15 vs H1 on overlapping pre-holdout)
    t_overlap_start = m5["ts_utc"].min()
    m15_ov = m15[m15["ts_utc"] >= t_overlap_start].copy()
    h1_ov = h1[h1["ts_utc"] >= t_overlap_start].copy()
    # Map each M5 bar to its M15 and H1 bucket and verify min(M5.spread) == M15.spread / H1.spread
    m5_m15_grp = m5.assign(b15=m5["ts_utc"].dt.floor("15min")).groupby("b15")["spread"].agg(["min", "mean", "max", "count"])
    chk15 = m15_ov.set_index("ts_utc")[["spread"]].join(m5_m15_grp, how="inner")
    chk15 = chk15[chk15["count"] == 3]
    m5_h1_grp = m5.assign(b60=m5["ts_utc"].dt.floor("60min")).groupby("b60")["spread"].agg(["min", "mean", "max", "count"])
    chk60 = h1_ov.set_index("ts_utc")[["spread"]].join(m5_h1_grp, how="inner")
    chk60 = chk60[chk60["count"] == 12]

    compression_check = {
        "m15_exact_eq_min_of_3_m5_pct": round(float((chk15["spread"] == chk15["min"]).mean() * 100.0), 2),
        "m15_n_buckets": int(len(chk15)),
        "m15_mean_of_m5_minus_m15_pts": round(float((chk15["mean"] - chk15["spread"]).mean()), 3),
        "m15_max_of_m5_minus_m15_pts": round(float((chk15["max"] - chk15["spread"]).mean()), 3),
        "m15_p90_max_minus_min_pts": round(float((chk15["max"] - chk15["spread"]).quantile(0.90)), 2),
        "h1_exact_eq_min_of_12_m5_pct": round(float((chk60["spread"] == chk60["min"]).mean() * 100.0), 2),
        "h1_n_buckets": int(len(chk60)),
        "h1_mean_of_m5_minus_h1_pts": round(float((chk60["mean"] - chk60["spread"]).mean()), 3),
        "h1_max_of_m5_minus_h1_pts": round(float((chk60["max"] - chk60["spread"]).mean()), 3),
        "h1_p90_max_minus_min_pts": round(float((chk60["max"] - chk60["spread"]).quantile(0.90)), 2),
        "m5_overlap_stats": spread_stats(m5["spread"]),
        "m15_overlap_stats": spread_stats(m15_ov["spread"]),
        "h1_overlap_stats": spread_stats(h1_ov["spread"]),
    }

    # Multi-year M15 spread by year (2022-2026 pre-holdout)
    m15["year"] = m15["ts_utc"].dt.year
    m15_by_year = {int(yr): spread_stats(g["spread"]) for yr, g in m15.groupby("year")}

    # 6. Major Macro Releases Analysis (NFP, CPI, FOMC)
    m5_idx = m5.set_index("ts_utc")
    event_records = []
    event_window_5m_bars = []
    event_window_30m_bars = []
    event_dates_set = set()

    for ev_type, d_str, ny_t, note in EVENTS:
        dt_ny = dt.datetime.fromisoformat(f"{d_str}T{ny_t}:00").replace(tzinfo=TZ_NY)
        ts_ev_utc = pd.Timestamp(dt_ny).tz_convert("UTC")
        event_dates_set.add(ts_ev_utc.date())
        # Extract [-35m, +30m] around release
        w30 = m5[(m5["ts_utc"] >= ts_ev_utc - pd.Timedelta(minutes=30)) & (m5["ts_utc"] <= ts_ev_utc + pd.Timedelta(minutes=30))].copy()
        w5 = m5[(m5["ts_utc"] >= ts_ev_utc - pd.Timedelta(minutes=5)) & (m5["ts_utc"] <= ts_ev_utc + pd.Timedelta(minutes=5))].copy()
        bar0 = m5[m5["ts_utc"] == ts_ev_utc]
        pre_bar = m5[m5["ts_utc"] == ts_ev_utc - pd.Timedelta(minutes=35)]

        if len(bar0) == 0:
            event_records.append({
                "event_type": ev_type, "date_ny": d_str, "ts_utc": ts_ev_utc.isoformat(),
                "note": note, "market_open": False, "bars_w30": int(len(w30)),
            })
            continue

        pre_atr = float(pre_bar["atr14"].iloc[0]) if len(pre_bar) else float(w30["atr14"].iloc[0])
        w30["rel_min"] = ((w30["ts_utc"] - ts_ev_utc).dt.total_seconds() / 60.0).astype(int)
        w30["event_type"] = ev_type
        w30["event_date"] = d_str
        w30["pre_atr"] = pre_atr
        w30["range_over_pre_atr"] = w30["range_hl"] / pre_atr
        event_window_30m_bars.append(w30)

        w5["rel_min"] = ((w5["ts_utc"] - ts_ev_utc).dt.total_seconds() / 60.0).astype(int)
        w5["event_type"] = ev_type
        w5["event_date"] = d_str
        w5["pre_atr"] = pre_atr
        w5["range_over_pre_atr"] = w5["range_hl"] / pre_atr
        event_window_5m_bars.append(w5)

        b0 = bar0.iloc[0]
        peak_row = w30.loc[w30["range_hl"].idxmax()]
        event_records.append({
            "event_type": ev_type,
            "date_ny": d_str,
            "ts_utc": ts_ev_utc.isoformat(),
            "note": note,
            "market_open": True,
            "pre_atr14_usd": round(pre_atr, 3),
            "t0_spread_pts": int(b0["spread"]),
            "t0_range_hl_usd": round(float(b0["range_hl"]), 2),
            "t0_body_abs_usd": round(float(b0["body_abs"]), 2),
            "t0_wick_usd": round(float(b0["wick_total"]), 2),
            "t0_open_gap_pts": round(float(b0["open_gap_abs"] * 100), 1),
            "t0_range_over_atr": round(float(b0["range_hl"] / pre_atr), 2),
            "w5_max_spread_pts": int(w5["spread"].max()),
            "w5_max_range_usd": round(float(w5["range_hl"].max()), 2),
            "w5_max_gap_pts": round(float(w5["open_gap_abs"].max() * 100), 1),
            "w30_max_spread_pts": int(w30["spread"].max()),
            "w30_max_range_usd": round(float(w30["range_hl"].max()), 2),
            "peak_range_rel_min": int(peak_row["rel_min"]),
        })

    ev_df = pd.DataFrame(event_records)
    ev_df.to_csv(OUT_DIR / "news_events_detail.csv", index=False)

    w5_all = pd.concat(event_window_5m_bars, ignore_index=True)
    w30_all = pd.concat(event_window_30m_bars, ignore_index=True)

    # Same-hour non-event baseline (UTC hours 12,13 for NFP/CPI and 18,19 for FOMC)
    non_ev = m5[~m5["ts_utc"].dt.date.isin(event_dates_set)]
    base_nfp_cpi = non_ev[non_ev["hour_utc"].isin([12, 13])]
    base_fomc = non_ev[non_ev["hour_utc"].isin([18, 19])]

    def summarize_ev_block(df_ev: pd.DataFrame, base_df: pd.DataFrame) -> dict:
        return {
            "n_bars": int(len(df_ev)),
            "spread": spread_stats(df_ev["spread"]),
            "range_hl_median_usd": round(float(df_ev["range_hl"].median()), 3),
            "range_hl_p90_usd": round(float(df_ev["range_hl"].quantile(0.90)), 3),
            "range_hl_max_usd": round(float(df_ev["range_hl"].max()), 3),
            "range_over_pre_atr_median": round(float(df_ev["range_over_pre_atr"].median()), 2),
            "range_over_pre_atr_p90": round(float(df_ev["range_over_pre_atr"].quantile(0.90)), 2),
            "wick_median_usd": round(float(df_ev["wick_total"].median()), 3),
            "wick_p90_usd": round(float(df_ev["wick_total"].quantile(0.90)), 3),
            "open_gap_median_pts": round(float(df_ev["open_gap_abs"].median() * 100), 2),
            "open_gap_p90_pts": round(float(df_ev["open_gap_abs"].quantile(0.90) * 100), 2),
            "open_gap_max_pts": round(float(df_ev["open_gap_abs"].max() * 100), 2),
            "baseline_same_hr_spread_median_pts": round(float(base_df["spread"].median()), 2),
            "baseline_same_hr_range_median_usd": round(float(base_df["range_hl"].median()), 3),
            "baseline_same_hr_gap_p90_pts": round(float(base_df.loc[base_df["is_contiguous"], "open_gap_abs"].quantile(0.90) * 100), 2),
        }

    news_summary = {}
    for et in ["NFP", "CPI", "FOMC"]:
        base_df = base_fomc if et == "FOMC" else base_nfp_cpi
        sub_t0 = w5_all[(w5_all["event_type"] == et) & (w5_all["rel_min"] == 0)]
        sub_w5 = w5_all[w5_all["event_type"] == et]
        sub_w30 = w30_all[w30_all["event_type"] == et]
        news_summary[et] = {
            "n_events_open": int(ev_df[(ev_df["event_type"] == et) & (ev_df["market_open"] == True)].shape[0]),
            "n_events_closed": int(ev_df[(ev_df["event_type"] == et) & (ev_df["market_open"] == False)].shape[0]),
            "t0_candle": summarize_ev_block(sub_t0, base_df),
            "window_pm5m": summarize_ev_block(sub_w5, base_df),
            "window_pm30m": summarize_ev_block(sub_w30, base_df),
            "peak_at_t0_count": int((ev_df[(ev_df["event_type"] == et) & (ev_df["market_open"] == True)]["peak_range_rel_min"] == 0).sum()),
        }

    summary = {
        "pre_holdout_end_utc": PRE_HOLDOUT_END_UTC.isoformat(),
        "m5_period_utc": [m5["ts_utc"].min().isoformat(), m5["ts_utc"].max().isoformat()],
        "m5_total_bars": int(len(m5)),
        "m5_overall_spread": spread_stats(m5["spread"]),
        "m5_overall_atr14_usd": {
            "median": round(float(m5["atr14"].dropna().median()), 4),
            "mean": round(float(m5["atr14"].dropna().mean()), 4),
            "p25": round(float(m5["atr14"].dropna().quantile(0.25)), 4),
            "p75": round(float(m5["atr14"].dropna().quantile(0.75)), 4),
            "p90": round(float(m5["atr14"].dropna().quantile(0.90)), 4),
        },
        "csv_crosscheck": {
            "overlapping_bars": int(len(merged_csv)),
            "max_close_diff_usd": max_close_diff,
            "spread_exact_match_pct": round(spread_match_pct, 4),
        },
        "sessions_bot_naive": sess_bot_stats,
        "sessions_dst_aware": sess_dst_stats,
        "rollover_21_23_utc_all": rollover_21_23,
        "dst_rollover_bug_evidence": dst_bug_stats,
        "mqlrates_min_spread_compression": compression_check,
        "m15_multiyear_spread_by_year": m15_by_year,
        "news_summary": news_summary,
    }
    (OUT_DIR / "spread_and_news_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({
        "m5_period_utc": summary["m5_period_utc"],
        "m5_total_bars": summary["m5_total_bars"],
        "m5_overall_spread": summary["m5_overall_spread"],
        "m5_overall_atr14_usd": summary["m5_overall_atr14_usd"],
        "csv_crosscheck": summary["csv_crosscheck"],
        "sessions_dst_aware": {k: {m: v[m] for m in ("n", "median_pts", "p75_pts", "p90_pts", "p95_pts", "p99_pts", "max_pts", "atr14_median_usd")} for k, v in sess_dst_stats.items()},
        "rollover_21_23_utc_all": rollover_21_23,
        "dst_rollover_bug_evidence": {k: {m: v[m] for m in ("n", "median_pts", "p90_pts", "p95_pts", "max_pts")} for k, v in dst_bug_stats.items()},
        "mqlrates_min_spread_compression": {k: v for k, v in compression_check.items() if not k.endswith("_stats")},
        "m15_multiyear_spread_by_year": {k: {m: v[m] for m in ("n", "median_pts", "p90_pts", "p95_pts", "max_pts")} for k, v in m15_by_year.items()},
        "news_summary_compact": {
            et: {
                "open": d["n_events_open"],
                "closed": d["n_events_closed"],
                "peak_at_t0": d["peak_at_t0_count"],
                "t0_spread_med_p90_max": [d["t0_candle"]["spread"]["median_pts"], d["t0_candle"]["spread"]["p90_pts"], d["t0_candle"]["spread"]["max_pts"]],
                "t0_range_med_p90_max_usd": [d["t0_candle"]["range_hl_median_usd"], d["t0_candle"]["range_hl_p90_usd"], d["t0_candle"]["range_hl_max_usd"]],
                "t0_range_over_atr_med_p90": [d["t0_candle"]["range_over_pre_atr_median"], d["t0_candle"]["range_over_pre_atr_p90"]],
                "w5_gap_p90_max_pts": [d["window_pm5m"]["open_gap_p90_pts"], d["window_pm5m"]["open_gap_max_pts"]],
                "base_range_med_usd": d["t0_candle"]["baseline_same_hr_range_median_usd"],
            }
            for et, d in news_summary.items()
        },
    }, indent=2))


if __name__ == "__main__":
    main()
