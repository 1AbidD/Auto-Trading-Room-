"""
Fase 1 — Unduh & Validasi Silang Data Eksternal XAUUSD >=5 Tahun (HistData.com).

Sumber & Lisensi (diverifikasi langsung 2026-12-29):
- URL: https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/xauusd
- Terms/FAQ: https://www.histdata.com/f-a-q/ & https://www.histdata.com/about-us/
  ("shared for free to help you out testing your own/bought strategies", no warranty/certification,
   use at your own will and risk; robots.txt hanya melarang /wp-admin/).
- Zona waktu resmi di FAQ HistData tertulis "EST konstan TANPA DST (UTC-5)", NAMUN audit
  empiris kami (05d_atomic_clock_proof.py & 05e_check_histdata_dst_years.py melawan jadwal
  US NFP 08:30 ET dan Yahoo GC=F 1H True UTC) membuktikan klaim FAQ tersebut SALAH untuk XAUUSD:
  timestamp mentah HistData XAUUSD 2020-2026 persis mengikuti `Europe/Athens - 7 jam`
  (UTC-5 di musim dingin Eropa & minggu gap DST; UTC-4 di musim panas Eropa EEST!).
  Konversi True UTC yang terbukti akurat (r > 0.995 di semua musim):
    `(dt_naive + 7h).tz_localize("Europe/Athens").tz_convert("UTC")`.
- Harga M1: Bid OHLC (tanpa volume/spread). Sampel tick (1 bulan pra-holdout) memuat Bid & Ask.

ATURAN HOLDOUT:
- HANYA mengunduh data pra-holdout: 2020..2025 (penuh) + 2026/01..2026/05 (berakhir <= 2026-05-31),
  strictly < holdout_start_utc (2026-06-07T00:00:00Z). Tidak menyentuh 6 bulan terakhir!
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import time
import zipfile
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
from scipy import stats

REPO_ROOT = Path(r"d:\trading + github")
DATA_DIR = REPO_ROOT / "hfm_trading_bot" / "ml_pipeline" / "data"
OUT_DIR = REPO_ROOT / "riset" / "fase1_data"
EXT_DIR = OUT_DIR / "external"
RAW_DIR = EXT_DIR / "histdata_raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

HFM_TZ = ZoneInfo("Europe/Athens")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_histdata_zip(
    session: requests.Session,
    year: int,
    month: int | None,
    timeframe_slug: str = "1-minute-bar-quotes",
    tf_code: str = "M1",
) -> Path:
    """Unduh 1 file zip HistData (dengan cache lokal jika sudah ada)."""
    if month is None:
        tag = f"{year}"
        page_url = f"https://www.histdata.com/download-free-forex-historical-data/?/ascii/{timeframe_slug}/xauusd/{year}"
    else:
        tag = f"{year}{month:02d}"
        page_url = f"https://www.histdata.com/download-free-forex-historical-data/?/ascii/{timeframe_slug}/xauusd/{year}/{month}"

    out_zip = RAW_DIR / f"HISTDATA_ASCII_XAUUSD_{tf_code}_{tag}.zip"
    if out_zip.exists() and out_zip.stat().st_size > 1000:
        print(f"  [cache] {out_zip.name} ({out_zip.stat().st_size:,} bytes)")
        return out_zip

    r_page = session.get(page_url, headers=HEADERS, timeout=30)
    r_page.raise_for_status()
    m_tk = re.search(r'name="tk"[^>]+value="([^"]+)"', r_page.text)
    if not m_tk:
        raise RuntimeError(f"Token tk tidak ditemukan pada {page_url}")
    tk = m_tk.group(1)

    # Ekstrak semua hidden fields form file_down
    form_m = re.search(r'<form[^>]+id="file_down"[^>]*>(.*?)</form>', r_page.text, flags=re.S | re.I)
    payload: dict[str, str] = {"tk": tk, "date": str(year), "datemonth": tag, "platform": "ASCII", "timeframe": tf_code, "fxpair": "XAUUSD"}
    if form_m:
        for inp in re.finditer(r'<input[^>]+name="([^"]+)"[^>]+value="([^"]*)"', form_m.group(1)):
            payload[inp.group(1)] = inp.group(2)

    post_headers = dict(HEADERS)
    post_headers["Referer"] = page_url
    post_headers["Origin"] = "https://www.histdata.com"

    r_zip = session.post("https://www.histdata.com/get.php", data=payload, headers=post_headers, timeout=120)
    r_zip.raise_for_status()
    if not r_zip.content[:2] == b"PK":
        raise RuntimeError(
            f"Respon bukan file ZIP untuk {tag}: status={r_zip.status_code}, "
            f"ct={r_zip.headers.get('Content-Type')}, len={len(r_zip.content)}, head={r_zip.content[:200]!r}"
        )
    out_zip.write_bytes(r_zip.content)
    print(f"  [downloaded] {out_zip.name} ({len(r_zip.content):,} bytes)")
    time.sleep(1.0)
    return out_zip


def load_histdata_m1_zips(zip_paths: list[Path]) -> pd.DataFrame:
    frames = []
    for zp in zip_paths:
        with zipfile.ZipFile(zp, "r") as zf:
            csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            for cname in csv_names:
                with zf.open(cname) as f:
                    df = pd.read_csv(
                        f,
                        sep=";",
                        header=None,
                        names=["dt_est", "open", "high", "low", "close", "volume"],
                        dtype={"dt_est": str, "open": float, "high": float, "low": float, "close": float, "volume": float},
                    )
                    frames.append(df)
    full = pd.concat(frames, ignore_index=True)
    # Parse YYYYMMDD HHMMSS -> terbukti secara empiris mengikuti (Europe/Athens - 7 jam)
    # bukan EST konstan UTC-5 seperti tertulis di FAQ HistData!
    dt_naive = pd.to_datetime(full["dt_est"], format="%Y%m%d %H%M%S", errors="coerce")
    full = full[dt_naive.notna()].copy()
    dt_eu = (dt_naive[dt_naive.notna()] + pd.Timedelta(hours=7)).dt.tz_localize(
        HFM_TZ, ambiguous="infer", nonexistent="shift_forward"
    )
    dt_utc = dt_eu.dt.tz_convert("UTC")
    full["time_utc"] = ((dt_utc - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")
    full = full.sort_values("time_utc").drop_duplicates("time_utc", keep="last").reset_index(drop=True)
    return full[["time_utc", "open", "high", "low", "close", "volume"]]


def resample_m1_to_m5(df_m1: pd.DataFrame) -> pd.DataFrame:
    """Resample M1 UTC ke M5 UTC secara kausal (bin [t, t+300s), label kiri)."""
    d = df_m1.copy()
    d["bin_t"] = (d["time_utc"] // 300) * 300
    g = d.groupby("bin_t", sort=True)
    m5 = pd.DataFrame({
        "time_utc": g["bin_t"].first(),
        "open": g["open"].first(),
        "high": g["high"].max(),
        "low": g["low"].min(),
        "close": g["close"].last(),
        "m1_bars": g["close"].count().astype("int32"),
    }).reset_index(drop=True)
    return m5


def best_return_lag_corr(hfm_s: pd.Series, ext_s: pd.Series, max_lag_bars: int = 48) -> dict[str, Any]:
    """
    Hitung korelasi return M5 antara HFM dan HistData pada berbagai pergeseran waktu (lag bar M5).
    lag = k artinya membandingkan HFM(t + k*300s) dengan Ext(t):
      - Jika HFM raw lebih maju +3 jam (+36 bar) dari UTC, maka HFM_raw(t + 36*300) == Ext_utc(t) -> puncak di lag = +36!
      - Jika keduanya sudah selaras di true UTC -> puncak di lag = 0!
    """
    hfm_r = np.log(hfm_s / hfm_s.shift(1)).dropna()
    ext_r = np.log(ext_s / ext_s.shift(1)).dropna()
    best_lag = None
    best_r = -2.0
    best_n = 0
    lag0_r = np.nan
    lag0_n = 0
    top5 = []

    for lag in range(-max_lag_bars, max_lag_bars + 1):
        shifted = hfm_r.copy()
        shifted.index = shifted.index - lag * 300
        both = pd.concat([shifted.rename("h"), ext_r.rename("e")], axis=1).dropna()
        n = len(both)
        if n < 50:
            continue
        r = float(both["h"].corr(both["e"]))
        if lag == 0:
            lag0_r, lag0_n = r, n
        top5.append((r, lag, n))
        if r > best_r:
            best_r, best_lag, best_n = r, lag, n

    top5.sort(reverse=True)
    return {
        "best_lag_bars": best_lag,
        "best_lag_hours": round(best_lag * 5 / 60.0, 3) if best_lag is not None else None,
        "best_pearson_r": round(best_r, 6) if best_lag is not None else None,
        "best_n": best_n,
        "lag0_pearson_r": round(float(lag0_r), 6) if pd.notna(lag0_r) else None,
        "lag0_n": lag0_n,
        "top3_lags": [{"lag_bars": l, "lag_hours": round(l * 5 / 60.0, 3), "r": round(rr, 5), "n": nn} for rr, l, nn in top5[:3]],
    }


def main() -> None:
    session = requests.Session()
    m1_targets: list[tuple[int, int | None]] = [
        (2020, None),
        (2021, None),
        (2022, None),
        (2023, None),
        (2024, None),
        (2025, None),
        (2026, 1),
        (2026, 2),
        (2026, 3),
        (2026, 4),
        (2026, 5),
    ]

    print("=== Downloading HistData XAUUSD M1 (2020 .. 2026-05, strictly pre-holdout) ===")
    m1_zips: list[Path] = []
    download_log = []
    for y, m in m1_targets:
        zp = download_histdata_zip(session, y, m, timeframe_slug="1-minute-bar-quotes", tf_code="M1")
        m1_zips.append(zp)
        download_log.append({"file": zp.name, "size_bytes": zp.stat().st_size, "sha256": sha256_file(zp)})

    # Juga unduh 1 bulan sampel Tick (Bid/Ask) untuk validasi spread: Oktober 2025 (pra-holdout!)
    tick_report: dict[str, Any] = {}
    try:
        print("=== Downloading HistData Tick Sample (2025-10, pre-holdout) for spread comparison ===")
        tick_zip = download_histdata_zip(session, 2025, 10, timeframe_slug="tick-data-quotes", tf_code="T")
        tick_report["file"] = tick_zip.name
        tick_report["size_bytes"] = tick_zip.stat().st_size
        tick_report["sha256"] = sha256_file(tick_zip)
    except Exception as e:
        tick_zip = None
        tick_report["error"] = str(e)
        print(f"  [warn] Tick sample failed: {e}")

    print("=== Parsing M1 & resampling to True-UTC M5 ===")
    df_m1 = load_histdata_m1_zips(m1_zips)
    # Safety guard: pastikan tidak ada 1 bar pun >= 2026-06-07T00:00:00Z!
    cutoff_epoch = int(pd.Timestamp("2026-06-07T00:00:00+00:00").timestamp())
    df_m1 = df_m1[df_m1["time_utc"] < cutoff_epoch].copy()

    df_ext_m5 = resample_m1_to_m5(df_m1)
    out_csv_gz = EXT_DIR / "XAUUSD_M5_histdata_2020_202605_utc.csv.gz"
    df_ext_m5.to_csv(out_csv_gz, index=False, compression="gzip")
    ext_sha = sha256_file(out_csv_gz)
    print(f"Saved: {out_csv_gz} ({len(df_ext_m5):,} M5 bars, sha256={ext_sha})")

    # Audit integritas dataset eksternal 6.4 tahun
    o, h, l, c = df_ext_m5["open"], df_ext_m5["high"], df_ext_m5["low"], df_ext_m5["close"]
    t_ext = df_ext_m5["time_utc"].astype("int64")
    dt_ext = pd.to_datetime(t_ext, unit="s", utc=True)
    diffs = t_ext.diff().dropna()
    intraday_gaps = diffs[(diffs > 300) & (diffs < 3000)]

    ext_integrity = {
        "file": str(out_csv_gz.relative_to(REPO_ROOT)),
        "sha256": ext_sha,
        "m1_source_rows": int(len(df_m1)),
        "m5_rows": int(len(df_ext_m5)),
        "min_utc": dt_ext.min().isoformat(),
        "max_utc": dt_ext.max().isoformat(),
        "span_days": round(float((dt_ext.max() - dt_ext.min()).total_seconds() / 86400.0), 2),
        "span_years": round(float((dt_ext.max() - dt_ext.min()).total_seconds() / (86400.0 * 365.25)), 2),
        "duplicate_timestamps": int(t_ext.duplicated().sum()),
        "nan_ohlc": int((o.isna() | h.isna() | l.isna() | c.isna()).sum()),
        "price_le_zero": int(((o <= 0) | (h <= 0) | (l <= 0) | (c <= 0)).sum()),
        "high_lt_low": int((h < l).sum()),
        "high_lt_max_oc": int((h < np.maximum(o, c) - 1e-9).sum()),
        "low_gt_min_oc": int((l > np.minimum(o, c) + 1e-9).sum()),
        "intraday_gaps_300s_to_3000s_count": int(len(intraday_gaps)),
        "intraday_missing_m5_bars_est": int(((intraday_gaps // 300) - 1).sum()),
        "incomplete_m5_bins_lt5_m1": int((df_ext_m5["m1_bars"] < 5).sum()),
        "incomplete_m5_bins_pct": round(float((df_ext_m5["m1_bars"] < 5).mean() * 100.0), 3),
        "m5_bars_per_year": dt_ext.dt.year.value_counts().sort_index().to_dict(),
        "gaps_gt_300s_lt_14400s_per_year": {
            str(int(yr)): int(cnt)
            for yr, cnt in pd.Series(dt_ext.iloc[1:].dt.year.values[(diffs.values > 300) & (diffs.values < 14400)]).value_counts().sort_index().items()
        },
        "data_quality_note": "2023 has ~9,000 fewer M5 bars (61,794 vs ~70,900/yr) due to intermittent 1-2h intraday dropouts in HistData 2023 archive (verified in 05e_check_histdata_dst_years.py). Years 2020, 2021, 2022, 2024, 2025, 2026-01..05 have full annual counts (~70.7k-71.1k M5 bars/yr).",
    }

    # === CROSS-VALIDATION VS HFM `XAUUSD_M5.csv` (STRICTLY PRE-HOLDOUT <= 2026-05-31) ===
    print("=== Cross-validating HistData M5 vs HFM XAUUSD_M5.csv (Pre-Holdout Overlap) ===")
    df_hfm = pd.read_csv(DATA_DIR / "XAUUSD_M5.csv").sort_values("time").reset_index(drop=True)
    naive_hfm = pd.to_datetime(df_hfm["time"].astype("int64"), unit="s")
    df_hfm["true_utc_dt"] = naive_hfm.dt.tz_localize(HFM_TZ, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")
    df_hfm["time_utc"] = ((df_hfm["true_utc_dt"] - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")

    # Potong HFM strictly pada periode pra-holdout yang overlap dengan HistData (<= 2026-06-01 UTC)
    max_ext_utc = int(df_ext_m5["time_utc"].max())
    min_hfm_utc = int(df_hfm["time_utc"].min())
    hfm_ov = df_hfm[(df_hfm["time_utc"] >= min_hfm_utc) & (df_hfm["time_utc"] <= max_ext_utc)].copy()
    ext_ov = df_ext_m5[(df_ext_m5["time_utc"] >= min_hfm_utc) & (df_ext_m5["time_utc"] <= max_ext_utc)].copy()

    # 1) Uji bukti offset zona waktu & DST lewat lag cross-correlation return M5!
    # Regimes:
    #   - Summer EEST 2025: 2025-09-01 .. 2025-10-24
    #   - Autumn EU-vs-US DST gap: 2025-10-26 .. 2025-11-01 (HFM=UTC+2, US=EDT)
    #   - Winter EET: 2025-11-05 .. 2026-03-06
    #   - Spring US-vs-EU DST gap: 2026-03-09 .. 2026-03-27 (HFM=UTC+2, US=EDT)
    #   - Summer EEST 2026: 2026-03-30 .. 2026-05-31
    dst_windows = [
        ("summer_eest_2025", "2025-09-01", "2025-10-24"),
        ("dst_gap_oct_2025", "2025-10-26", "2025-11-01"),
        ("winter_eet_2025_2026", "2025-11-05", "2026-03-06"),
        ("dst_gap_mar_2026", "2026-03-09", "2026-03-27"),
        ("summer_eest_2026", "2026-03-30", "2026-05-31"),
    ]
    offset_proof = {}
    for wname, ws, we in dst_windows:
        t0 = int(pd.Timestamp(ws, tz="UTC").timestamp())
        t1 = int(pd.Timestamp(we + " 23:59:59", tz="UTC").timestamp())
        h_sub = hfm_ov[(hfm_ov["time_utc"] >= t0) & (hfm_ov["time_utc"] <= t1)]
        e_sub = ext_ov[(ext_ov["time_utc"] >= t0) & (ext_ov["time_utc"] <= t1)]
        # Raw HFM epoch vs Ext UTC epoch
        raw_res = best_return_lag_corr(h_sub.set_index("time")["close"], e_sub.set_index("time_utc")["close"], max_lag_bars=48)
        # Corrected HFM Europe/Athens->UTC vs Ext UTC
        corr_res = best_return_lag_corr(h_sub.set_index("time_utc")["close"], e_sub.set_index("time_utc")["close"], max_lag_bars=12)
        offset_proof[wname] = {
            "window_utc": f"{ws} .. {we}",
            "raw_hfm_vs_histdata_utc": raw_res,
            "corrected_hfm_utc_vs_histdata_utc": corr_res,
        }

    # 2) Pencocokan langsung bar-per-bar pada True UTC (keseluruhan periode overlap pra-holdout)
    m = pd.merge(
        hfm_ov[["time_utc", "open", "high", "low", "close", "spread", "tick_volume"]],
        ext_ov[["time_utc", "open", "high", "low", "close", "m1_bars"]],
        on="time_utc",
        suffixes=("_hfm", "_ext"),
        how="outer",
        indicator=True,
    ).sort_values("time_utc")

    both = m[m["_merge"] == "both"].copy()
    # Hitung return hanya pada bar yang berurutan 300 detik di keduanya (kontinu)
    both["dt_prev"] = both["time_utc"].diff()
    both["ret_hfm"] = np.log(both["close_hfm"] / both["close_hfm"].shift(1))
    both["ret_ext"] = np.log(both["close_ext"] / both["close_ext"].shift(1))
    cont = both[both["dt_prev"] == 300].dropna(subset=["ret_hfm", "ret_ext"])

    pearson_r, pearson_p = stats.pearsonr(cont["ret_hfm"], cont["ret_ext"])
    spearman_r, spearman_p = stats.spearmanr(cont["ret_hfm"], cont["ret_ext"])
    # Sign agreement (mengabaikan bar return 0)
    nz = cont[(cont["ret_hfm"] != 0) & (cont["ret_ext"] != 0)]
    sign_agree = float((np.sign(nz["ret_hfm"]) == np.sign(nz["ret_ext"])).mean() * 100.0)

    # Basis harga (HFM_close - HistData_close) dalam USD
    basis = both["close_hfm"] - both["close_ext"]
    abs_basis = basis.abs()
    rng_hfm = both["high_hfm"] - both["low_hfm"]
    rng_ext = both["high_ext"] - both["low_ext"]
    rng_corr = float(rng_hfm.corr(rng_ext))
    rng_ratio = (rng_hfm / rng_ext.replace(0, np.nan)).dropna()

    # Basis dalam bps dari harga
    basis_bps = (basis / both["close_hfm"]) * 10000.0

    cross_val = {
        "overlap_window_utc": f"{pd.to_datetime(min_hfm_utc, unit='s', utc=True).isoformat()} .. {pd.to_datetime(max_ext_utc, unit='s', utc=True).isoformat()}",
        "hfm_bars_in_window": int(len(hfm_ov)),
        "histdata_bars_in_window": int(len(ext_ov)),
        "matched_bars": int(len(both)),
        "only_in_hfm": int((m["_merge"] == "left_only").sum()),
        "only_in_histdata": int((m["_merge"] == "right_only").sum()),
        "match_rate_vs_hfm_pct": round(len(both) / len(hfm_ov) * 100.0, 3),
        "continuous_return_pairs": int(len(cont)),
        "return_pearson_r": round(float(pearson_r), 6),
        "return_r_squared": round(float(pearson_r ** 2), 6),
        "return_spearman_rho": round(float(spearman_r), 6),
        "return_sign_agreement_pct": round(sign_agree, 3),
        "return_diff_bps_p95": round(float(((cont["ret_hfm"] - cont["ret_ext"]).abs() * 10000.0).quantile(0.95)), 3),
        "price_basis_hfm_minus_ext_usd": {
            "mean": round(float(basis.mean()), 4),
            "median": round(float(basis.median()), 4),
            "std": round(float(basis.std()), 4),
            "p05": round(float(basis.quantile(0.05)), 4),
            "p25": round(float(basis.quantile(0.25)), 4),
            "p75": round(float(basis.quantile(0.75)), 4),
            "p95": round(float(basis.quantile(0.95)), 4),
            "p95_abs": round(float(abs_basis.quantile(0.95)), 4),
            "p99_abs": round(float(abs_basis.quantile(0.99)), 4),
            "max_abs": round(float(abs_basis.max()), 4),
            "median_bps": round(float(basis_bps.median()), 3),
            "p95_abs_bps": round(float(basis_bps.abs().quantile(0.95)), 3),
        },
        "bar_range_comparison": {
            "hfm_median_range_usd": round(float(rng_hfm.median()), 4),
            "ext_median_range_usd": round(float(rng_ext.median()), 4),
            "range_pearson_r": round(rng_corr, 6),
            "hfm_to_ext_range_ratio_median": round(float(rng_ratio.median()), 4),
        },
        "hfm_spread_in_overlap_usd": {
            "median": round(float(both["spread"].median() * 0.01), 4),
            "p75": round(float(both["spread"].quantile(0.75) * 0.01), 4),
            "p95": round(float(both["spread"].quantile(0.95) * 0.01), 4),
        },
    }

    # 3) Jika sampel Tick 2025-10 berhasil diunduh, bandingkan spread HistData Tick vs HFM M5 pada Oktober 2025!
    if tick_zip is not None and tick_zip.exists():
        print("=== Computing HistData 2025-10 Tick Spread vs HFM M5 Spread ===")
        with zipfile.ZipFile(tick_zip, "r") as zf:
            cname = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
            with zf.open(cname) as f:
                # Format tick HistData: YYYYMMDD HHMMSSNNN,Bid,Ask,Volume
                tdf = pd.read_csv(
                    f,
                    sep=",",
                    header=None,
                    names=["dt_ms", "bid", "ask", "vol"],
                    dtype={"dt_ms": str, "bid": float, "ask": float, "vol": float},
                )
        t_sec_str = tdf["dt_ms"].str.slice(0, 15)
        dt_t_naive = pd.to_datetime(t_sec_str, format="%Y%m%d %H%M%S", errors="coerce")
        valid_t = dt_t_naive.notna()
        dt_t = (dt_t_naive[valid_t] + pd.Timedelta(hours=7)).dt.tz_localize(
            HFM_TZ, ambiguous="infer", nonexistent="shift_forward"
        ).dt.tz_convert("UTC")
        tdf = tdf[valid_t].copy()
        tdf["time_utc"] = ((dt_t - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).astype("int64")
        tdf["bin_t"] = (tdf["time_utc"] // 300) * 300
        tdf["spread_usd"] = tdf["ask"] - tdf["bid"]

        # MT5 bar spread merekam spread minimum/tipikal pada bar tsb; hitung median & min spread per M5 bin
        tk_m5 = tdf.groupby("bin_t")["spread_usd"].agg(["count", "min", "median", "mean", "max"]).reset_index()
        hfm_oct = hfm_ov[(hfm_ov["true_utc_dt"] >= "2025-10-01") & (hfm_ov["true_utc_dt"] < "2025-11-01")].copy()
        hfm_oct["hfm_spread_usd"] = hfm_oct["spread"] * 0.01
        sp_m = pd.merge(hfm_oct[["time_utc", "hfm_spread_usd"]], tk_m5, left_on="time_utc", right_on="bin_t")
        tick_report["analysis_2025_10"] = {
            "total_ticks": int(len(tdf)),
            "overlap_m5_bars": int(len(sp_m)),
            "histdata_tick_spread_usd_median": round(float(tdf["spread_usd"].median()), 4),
            "histdata_tick_spread_usd_p75": round(float(tdf["spread_usd"].quantile(0.75)), 4),
            "histdata_tick_spread_usd_p95": round(float(tdf["spread_usd"].quantile(0.95)), 4),
            "histdata_m5_min_spread_median_usd": round(float(sp_m["min"].median()), 4),
            "histdata_m5_med_spread_median_usd": round(float(sp_m["median"].median()), 4),
            "hfm_m5_spread_median_usd": round(float(sp_m["hfm_spread_usd"].median()), 4),
            "hfm_m5_spread_p95_usd": round(float(sp_m["hfm_spread_usd"].quantile(0.95)), 4),
            "hfm_minus_histdata_med_spread_usd": round(float((sp_m["hfm_spread_usd"] - sp_m["median"]).median()), 4),
            "spread_bar_pearson_r": round(float(sp_m["hfm_spread_usd"].corr(sp_m["median"])), 4),
        }

    final_report = {
        "source": "HistData.com (Generic ASCII XAUUSD M1 + 2025-10 Tick Sample)",
        "terms_verified_urls": [
            "https://www.histdata.com/f-a-q/",
            "https://www.histdata.com/about-us/",
            "https://www.histdata.com/data-files-detailed-specification/",
            "https://www.histdata.com/robots.txt",
        ],
        "downloaded_m1_zips": download_log,
        "external_m5_integrity": ext_integrity,
        "timezone_dst_offset_proof": offset_proof,
        "overlap_cross_validation": cross_val,
        "tick_spread_comparison": tick_report,
    }

    out_json = OUT_DIR / "audit_external_histdata.json"
    out_json.write_text(json.dumps(final_report, indent=2, default=str), encoding="utf-8")
    print(f"\nSaved: {out_json}")
    print("\n=== EXTERNAL M5 INTEGRITY ===")
    print(json.dumps(ext_integrity, indent=2))
    print("\n=== TIMEZONE & DST LAG PROOF ===")
    for k, v in offset_proof.items():
        print(
            f"  {k:22s}: raw_peak={v['raw_hfm_vs_histdata_utc']['best_lag_hours']}h (r={v['raw_hfm_vs_histdata_utc']['best_pearson_r']}) | "
            f"corrected_peak={v['corrected_hfm_utc_vs_histdata_utc']['best_lag_hours']}h (r={v['corrected_hfm_utc_vs_histdata_utc']['best_pearson_r']})"
        )
    print("\n=== CROSS-VALIDATION SUMMARY ===")
    print(json.dumps(cross_val, indent=2))
    print("\n=== TICK SPREAD COMPARISON ===")
    print(json.dumps(tick_report, indent=2))


if __name__ == "__main__":
    main()
