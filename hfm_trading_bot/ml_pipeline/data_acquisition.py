"""
ml_pipeline/data_acquisition.py
=================================
Pull data historis OHLCV dari MT5 (via HFM_MT5_Connector) untuk keperluan
training model ML, dan simpan ke CSV supaya training bisa diulang tanpa
fetch ulang ke broker tiap kali.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

import pandas as pd

from core.mt5_connector import Candle, DataFetchError, HFM_MT5_Connector, TIMEFRAME_MAP


logger = logging.getLogger("data_acquisition")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


class DataAcquisitionError(Exception):
    """Base exception untuk error di layer pull data historis."""


class HistoricalDataFetcher:
    """Pull & simpan data historis OHLCV dari MT5 untuk training ML."""

    def __init__(self, connector: HFM_MT5_Connector, output_dir: str = "ml_pipeline/data"):
        self.connector = connector
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    def fetch_range(self, symbol: str, timeframe: str, years_back: float = 2.0) -> List[Candle]:
        """
        Ambil candle historis dari `years_back` tahun lalu sampai sekarang,
        via mt5.copy_rates_range() (lebih tepat untuk rentang tanggal
        dibanding copy_rates_from_pos yang berbasis jumlah bar).
        """
        if timeframe not in TIMEFRAME_MAP:
            raise DataAcquisitionError(
                f"Timeframe '{timeframe}' tidak dikenal. Pilihan valid: {list(TIMEFRAME_MAP.keys())}"
            )

        resolution = self.connector.resolve_symbol(symbol)
        mt5 = self.connector.mt5
        tf_constant = getattr(mt5, TIMEFRAME_MAP[timeframe])

        date_to = datetime.now(timezone.utc)
        date_from = date_to - timedelta(days=int(years_back * 365))

        logger.info(
            f"Fetching {resolution.resolved} {timeframe} dari {date_from.date()} s/d {date_to.date()}..."
        )
        rates = mt5.copy_rates_range(resolution.resolved, tf_constant, date_from, date_to)

        if rates is None or len(rates) == 0:
            raise DataFetchError(
                f"copy_rates_range kosong untuk {resolution.resolved} {timeframe}. "
                f"Error: {mt5.last_error()}"
            )

        candles = [
            Candle(
                time=int(r["time"]), open=float(r["open"]), high=float(r["high"]),
                low=float(r["low"]), close=float(r["close"]),
                tick_volume=int(r["tick_volume"]), spread=int(r["spread"]),
                real_volume=int(r["real_volume"]),
            )
            for r in rates
        ]
        logger.info(f"Berhasil fetch {len(candles)} candle.")
        return candles

    # ------------------------------------------------------------------ #
    def save_to_csv(self, candles: List[Candle], symbol: str, timeframe: str) -> Path:
        df = pd.DataFrame([c.__dict__ for c in candles])
        path = self.output_dir / f"{symbol}_{timeframe}.csv"
        df.to_csv(path, index=False)
        logger.info(f"Data historis disimpan: {path} ({len(df)} baris)")
        return path

    # ------------------------------------------------------------------ #
    @staticmethod
    def load_from_csv(path: str) -> List[Candle]:
        df = pd.read_csv(path)
        required_cols = {"time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"}
        missing = required_cols - set(df.columns)
        if missing:
            raise DataAcquisitionError(f"CSV '{path}' tidak lengkap, kolom hilang: {missing}")

        return [
            Candle(
                time=int(row.time), open=float(row.open), high=float(row.high),
                low=float(row.low), close=float(row.close),
                tick_volume=int(row.tick_volume), spread=int(row.spread),
                real_volume=int(row.real_volume),
            )
            for row in df.itertuples(index=False)
        ]

    # ------------------------------------------------------------------ #
    def fetch_and_save(self, symbol: str, timeframe: str, years_back: float = 2.0) -> Path:
        candles = self.fetch_range(symbol, timeframe, years_back)
        return self.save_to_csv(candles, symbol, timeframe)


# --------------------------------------------------------------------------- #
# CLI produksi -- jalankan: python -m ml_pipeline.data_acquisition
# --------------------------------------------------------------------------- #
def main() -> None:
    from config.config import ConfigError, load_config
    from core.account_manager import AccountManager, AccountManagerError

    parser = argparse.ArgumentParser(description="Pull data historis OHLCV dari MT5 HFM untuk training")
    parser.add_argument("--symbol", default=None, help="Default: dari TRADING_SYMBOL di .env")
    parser.add_argument("--timeframe", default=None, help="Default: dari TRADING_TIMEFRAME di .env")
    parser.add_argument("--years-back", type=float, default=2.0, help="Berapa tahun ke belakang (default: 2)")
    parser.add_argument("--output-dir", default="ml_pipeline/data")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    try:
        cfg = load_config()
    except ConfigError as e:
        logger.critical(f"CONFIG ERROR: {e}")
        sys.exit(1)

    symbol = args.symbol or cfg.trading.symbol
    timeframe = args.timeframe or cfg.trading.timeframe

    # Pull data historis itu read-only -- selalu pakai DEMO, aman & tidak perlu akun REAL.
    account_manager = AccountManager(cfg)
    connector = HFM_MT5_Connector(account_manager)
    try:
        connector.connect(mode="DEMO", require_interactive_confirm=False)
    except AccountManagerError as e:
        logger.critical(f"Gagal connect ke MT5: {e}")
        sys.exit(1)

    try:
        fetcher = HistoricalDataFetcher(connector, output_dir=args.output_dir)
        path = fetcher.fetch_and_save(symbol, timeframe, years_back=args.years_back)
        logger.info(f"=== SELESAI. Data historis siap: {path} ===")
        logger.info(f"Lanjut training: python -m ml_pipeline.train_export_onnx --csv {path}")
    finally:
        connector.shutdown()


if __name__ == "__main__":
    main()