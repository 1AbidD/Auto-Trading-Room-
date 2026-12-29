"""
core/mt5_connector.py
======================
HFM_MT5_Connector -- lapisan koneksi & data access ke MT5 yang spesifik untuk
broker HFM (HF Markets).

Tanggung jawab modul ini:
    1. Auto-detect symbol suffix (EURUSD vs EURUSD.m vs EURUSD.b, dst) dan
       otomatis symbol_select() ke Market Watch.
    2. Auto-detect order filling mode yang didukung symbol (IOC/FOK/RETURN)
       untuk mencegah error TRADE_RETCODE_INVALID_FILL (10030).
    3. Fetch data OHLCV historis (candle) untuk FeatureEngine & AI Engine.
    4. Auto-reconnect dengan backoff kalau koneksi terputus di tengah jalan
       (mis. saat MainLoop sedang berjalan lama).

Modul ini TIDAK menangani pemilihan mode akun (Demo/Real) atau validasi
trade_mode -- itu tanggung jawab core/account_manager.py. HFM_MT5_Connector
menerima AccountManager yang sudah terkonfigurasi dan memakainya untuk
connect/reconnect.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, List, Optional

from core.account_manager import AccountManager, AccountManagerError, ConnectionResult


logger = logging.getLogger("mt5_connector")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #
class MT5ConnectorError(Exception):
    """Base exception untuk error di layer connector."""


class SymbolNotFoundError(MT5ConnectorError):
    """Tidak ada varian suffix symbol yang ditemukan di Market Watch HFM."""


class ReconnectFailedError(MT5ConnectorError):
    """Auto-reconnect gagal setelah semua percobaan retry habis."""


class DataFetchError(MT5ConnectorError):
    """Gagal mengambil data OHLCV dari MT5."""


# --------------------------------------------------------------------------- #
# Data classes
# --------------------------------------------------------------------------- #
@dataclass
class Candle:
    time: int          # unix timestamp (detik)
    open: float
    high: float
    low: float
    close: float
    tick_volume: int
    spread: int = 0
    real_volume: int = 0


@dataclass
class SymbolResolution:
    requested: str          # symbol yang diminta user, mis. "EURUSD"
    resolved: str            # symbol asli di broker, mis. "EURUSD.m"
    point: float
    trade_tick_value: float
    trade_contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    supported_filling_mode: int  # konstanta ORDER_FILLING_* yang dipilih

    @property
    def name(self) -> str:
        """Alias supaya SymbolResolution kompatibel dengan RiskManager.SymbolInfoLite (yang pakai .name)."""
        return self.resolved


TIMEFRAME_MAP = {
    "M1": "TIMEFRAME_M1",
    "M5": "TIMEFRAME_M5",
    "M15": "TIMEFRAME_M15",
    "M30": "TIMEFRAME_M30",
    "H1": "TIMEFRAME_H1",
    "H4": "TIMEFRAME_H4",
    "D1": "TIMEFRAME_D1",
}


# --------------------------------------------------------------------------- #
# HFM_MT5_Connector
# --------------------------------------------------------------------------- #
class HFM_MT5_Connector:
    """
    Connector spesifik HFM: auto-detect suffix symbol, auto-detect filling
    mode, fetch OHLCV, dan auto-reconnect.
    """

    def __init__(
        self,
        account_manager: AccountManager,
        symbol_suffix_candidates: tuple = (".m", ".r", ".b", ".pro", ""),
        max_reconnect_attempts: int = 5,
        reconnect_backoff_seconds: float = 3.0,
    ):
        self.account_manager = account_manager
        self.mt5 = account_manager.mt5
        self.symbol_suffix_candidates = symbol_suffix_candidates
        self.max_reconnect_attempts = max_reconnect_attempts
        self.reconnect_backoff_seconds = reconnect_backoff_seconds

        self._connection_result: Optional[ConnectionResult] = None
        self._resolved_symbols: dict[str, SymbolResolution] = {}
        self._active_mode: Optional[str] = None

    # ------------------------------------------------------------------ #
    def connect(self, mode: Optional[str] = None, require_interactive_confirm: bool = True) -> ConnectionResult:
        """Delegasikan koneksi ke AccountManager (yang sudah handle safety guard)."""
        result = self.account_manager.connect(
            mode=mode, require_interactive_confirm=require_interactive_confirm
        )
        self._connection_result = result
        self._active_mode = result.mode
        self.mt5 = self.account_manager.mt5
        return result

    # ------------------------------------------------------------------ #
    def _ensure_connected(self) -> None:
        """
        Cek koneksi masih hidup (via mt5.terminal_info()). Kalau mati,
        coba auto-reconnect dengan backoff sebelum melempar error.
        """
        if self.mt5 is None:
            raise MT5ConnectorError("mt5 module belum tersedia (belum connect()).")

        terminal_info = self.mt5.terminal_info()
        if terminal_info is not None and getattr(terminal_info, "connected", True):
            return

        logger.warning("Koneksi MT5 terputus, mencoba auto-reconnect...")
        self._auto_reconnect()

    def _auto_reconnect(self) -> None:
        if self._active_mode is None:
            raise ReconnectFailedError("Tidak ada mode akun aktif untuk direconnect.")

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_reconnect_attempts + 1):
            wait_time = self.reconnect_backoff_seconds * attempt
            logger.info(f"Reconnect attempt {attempt}/{self.max_reconnect_attempts} "
                        f"(tunggu {wait_time:.1f}s)...")
            time.sleep(wait_time)
            try:
                self.connect(mode=self._active_mode, require_interactive_confirm=False)
                logger.info("Auto-reconnect BERHASIL.")
                return
            except AccountManagerError as exc:
                last_error = exc
                logger.warning(f"Reconnect attempt {attempt} gagal: {exc}")

        raise ReconnectFailedError(
            f"Auto-reconnect gagal setelah {self.max_reconnect_attempts} percobaan. "
            f"Error terakhir: {last_error}"
        )

    # ------------------------------------------------------------------ #
    def resolve_symbol(self, base_symbol: str, force: bool = False) -> SymbolResolution:
        """
        Cari varian symbol yang valid di Market Watch HFM (mis. EURUSD,
        EURUSD.m, EURUSD.b) dan aktifkan via symbol_select().

        Args:
            base_symbol: symbol dasar tanpa suffix, mis. "EURUSD".
            force: kalau True, abaikan cache dan resolve ulang.

        Returns:
            SymbolResolution dengan info lengkap symbol yang ditemukan.

        Raises:
            SymbolNotFoundError: kalau tidak ada varian suffix yang valid.
        """
        self._ensure_connected()

        if not force and base_symbol in self._resolved_symbols:
            return self._resolved_symbols[base_symbol]

        clean_symbol = base_symbol.lstrip("#")
        base_candidates = [
            base_symbol,
            f"#{clean_symbol}",
            clean_symbol,
        ]
        candidates = []
        for b in base_candidates:
            for suffix in self.symbol_suffix_candidates:
                c = f"{b}{suffix}"
                if c not in candidates:
                    candidates.append(c)
        tried = []

        for candidate in candidates:
            info = self.mt5.symbol_info(candidate)
            tried.append(candidate)
            if info is None:
                continue

            # Symbol ditemukan di daftar broker -- pastikan aktif di Market Watch
            if not info.visible:
                selected = self.mt5.symbol_select(candidate, True)
                if not selected:
                    logger.warning(f"symbol_select gagal untuk kandidat '{candidate}', lanjut coba kandidat lain.")
                    continue
                # re-fetch info setelah select
                info = self.mt5.symbol_info(candidate)
                if info is None:
                    continue

            filling_mode = self._detect_filling_mode(info)

            resolution = SymbolResolution(
                requested=base_symbol,
                resolved=candidate,
                point=info.point,
                trade_tick_value=info.trade_tick_value,
                trade_contract_size=info.trade_contract_size,
                volume_min=info.volume_min,
                volume_max=info.volume_max,
                volume_step=info.volume_step,
                supported_filling_mode=filling_mode,
            )
            self._resolved_symbols[base_symbol] = resolution
            logger.info(
                f"Symbol resolved: '{base_symbol}' -> '{candidate}' "
                f"(point={info.point}, filling_mode={filling_mode})"
            )
            return resolution

        raise SymbolNotFoundError(
            f"Tidak ditemukan symbol valid untuk '{base_symbol}' di Market Watch HFM. "
            f"Kandidat yang dicoba: {tried}. Cek nama symbol / suffix broker kamu manual "
            f"di MT5 Market Watch."
        )

    # ------------------------------------------------------------------ #
    def _detect_filling_mode(self, symbol_info: Any) -> int:
        """
        Baca symbol_info.filling_mode (bitmask) dan pilih order filling type
        yang didukung, dengan prioritas: IOC > FOK > RETURN.

        Prioritas IOC dipilih karena secara umum paling toleran terhadap
        partial fill di kondisi market cepat -- tapi bisa disesuaikan kalau
        strategi kamu butuh full-fill-only (FOK).
        """
        filling_bitmask = getattr(symbol_info, "filling_mode", 0)

        symbol_fok_flag = getattr(self.mt5, "SYMBOL_FILLING_FOK", 1)
        symbol_ioc_flag = getattr(self.mt5, "SYMBOL_FILLING_IOC", 2)

        order_filling_fok = getattr(self.mt5, "ORDER_FILLING_FOK", 0)
        order_filling_ioc = getattr(self.mt5, "ORDER_FILLING_IOC", 1)
        order_filling_return = getattr(self.mt5, "ORDER_FILLING_RETURN", 2)

        if filling_bitmask & symbol_ioc_flag:
            return order_filling_ioc
        if filling_bitmask & symbol_fok_flag:
            return order_filling_fok

        # Tidak ada bit IOC/FOK yang ter-set -> fallback ke RETURN
        # (umum untuk akun market-execution HFM tipe tertentu)
        logger.info(
            f"Symbol '{getattr(symbol_info, 'name', '?')}' tidak mendukung IOC/FOK secara "
            f"eksplisit (filling_mode bitmask={filling_bitmask}), fallback ke ORDER_FILLING_RETURN."
        )
        return order_filling_return

    # ------------------------------------------------------------------ #
    def fetch_ohlcv(
        self,
        symbol: str,
        timeframe: str,
        count: int = 500,
        start_pos: int = 0,
    ) -> List[Candle]:
        """
        Ambil data OHLCV historis via mt5.copy_rates_from_pos().

        Args:
            symbol: symbol dasar (akan di-resolve otomatis ke suffix HFM).
            timeframe: salah satu dari M1/M5/M15/M30/H1/H4/D1.
            count: jumlah candle yang diambil.
            start_pos: posisi mulai (0 = candle paling baru).

        Returns:
            List[Candle] terurut dari yang paling lama ke paling baru.

        Raises:
            DataFetchError: kalau data gagal diambil.
        """
        self._ensure_connected()

        if timeframe not in TIMEFRAME_MAP:
            raise DataFetchError(
                f"Timeframe '{timeframe}' tidak dikenal. Pilihan valid: {list(TIMEFRAME_MAP.keys())}"
            )

        resolution = self.resolve_symbol(symbol)
        tf_constant = getattr(self.mt5, TIMEFRAME_MAP[timeframe])

        rates = self.mt5.copy_rates_from_pos(resolution.resolved, tf_constant, start_pos, count)

        if rates is None or len(rates) == 0:
            raise DataFetchError(
                f"copy_rates_from_pos mengembalikan kosong untuk symbol="
                f"{resolution.resolved}, timeframe={timeframe}. Error: {self.mt5.last_error()}"
            )

        candles = [
            Candle(
                time=int(r["time"]),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                tick_volume=int(r["tick_volume"]),
                spread=int(r["spread"]),
                real_volume=int(r["real_volume"]),
            )
            for r in rates
        ]
        logger.info(f"Fetched {len(candles)} candle {timeframe} untuk {resolution.resolved}")
        return candles

    # ------------------------------------------------------------------ #
    def get_current_tick(self, symbol: str) -> Any:
        """Ambil tick harga terkini (bid/ask) untuk symbol yang sudah di-resolve."""
        self._ensure_connected()
        resolution = self.resolve_symbol(symbol)
        tick = self.mt5.symbol_info_tick(resolution.resolved)
        if tick is None:
            raise DataFetchError(
                f"symbol_info_tick gagal untuk {resolution.resolved}. Error: {self.mt5.last_error()}"
            )
        return tick

    # ------------------------------------------------------------------ #
    def shutdown(self) -> None:
        self.account_manager.shutdown()
        self._connection_result = None
        self._active_mode = None
        self._resolved_symbols.clear()


# --------------------------------------------------------------------------- #
# Simulasi manual dengan mock mt5 module (jalankan: python -m core.mt5_connector)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from config.config import (
        AccountCredentials as _Creds,
        AppConfig as _AppConfig,
        MT5TerminalConfig as _MT5Cfg,
        RiskConfig as _RiskCfg,
        TradingConfig as _TradingCfg,
    )

    mock_config = _AppConfig(
        account_mode="DEMO",
        demo_credentials=_Creds(login=111, password="x", server="HFMarkets-Demo", label="DEMO"),
        real_credentials=_Creds(login=222, password="y", server="HFMarkets-Live", label="REAL"),
        mt5_terminal=_MT5Cfg(terminal_path="/fake/terminal64.exe"),
        risk=_RiskCfg(),
        trading=_TradingCfg(),
    )

    mock_mt5 = MagicMock()
    mock_mt5.ACCOUNT_TRADE_MODE_DEMO = 0
    mock_mt5.ACCOUNT_TRADE_MODE_REAL = 2
    mock_mt5.SYMBOL_FILLING_FOK = 1
    mock_mt5.SYMBOL_FILLING_IOC = 2
    mock_mt5.ORDER_FILLING_FOK = 0
    mock_mt5.ORDER_FILLING_IOC = 1
    mock_mt5.ORDER_FILLING_RETURN = 2
    mock_mt5.TIMEFRAME_M15 = 15

    mock_mt5.initialize.return_value = True
    mock_mt5.last_error.return_value = (0, "no error")
    mock_mt5.account_info.return_value = SimpleNamespace(
        login=111, server="HFMarkets-Demo", balance=1000.0, equity=1000.0,
        currency="USD", trade_mode=0,
    )
    mock_mt5.terminal_info.return_value = SimpleNamespace(connected=True)

    # Simulasi: XAUUSD tanpa suffix tidak ada, tapi XAUUSD.m ada (IOC didukung)
    def fake_symbol_info(name):
        if name == "XAUUSD.m":
            return SimpleNamespace(
                name="XAUUSD.m", visible=True, point=0.01,
                trade_tick_value=1.0, trade_contract_size=100.0,
                volume_min=0.01, volume_max=50.0, volume_step=0.01,
                filling_mode=2,  # IOC bit set
            )
        return None

    mock_mt5.symbol_info.side_effect = fake_symbol_info
    mock_mt5.symbol_select.return_value = True

    import numpy as np
    dtype = [("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
             ("close", "f8"), ("tick_volume", "i8"), ("spread", "i4"), ("real_volume", "i8")]
    fake_rates = np.array(
        [(1710000000 + i * 900, 2400 + i, 2405 + i, 2398 + i, 2402 + i, 100, 2, 0) for i in range(5)],
        dtype=dtype,
    )
    mock_mt5.copy_rates_from_pos.return_value = fake_rates

    am = AccountManager(mock_config, mt5_module=mock_mt5)
    connector = HFM_MT5_Connector(am)

    print("=== Connect ===")
    connector.connect(mode="DEMO", require_interactive_confirm=False)

    print("\n=== Resolve symbol XAUUSD (harus ketemu XAUUSD.m) ===")
    res = connector.resolve_symbol("XAUUSD")
    print(res)

    print("\n=== Fetch OHLCV M15 ===")
    candles = connector.fetch_ohlcv("XAUUSD", "M15", count=5)
    for c in candles:
        print(c)

    print("\n=== Resolve symbol tidak ada (harus SymbolNotFoundError) ===")
    try:
        connector.resolve_symbol("BTCUSD")
    except SymbolNotFoundError as e:
        print(f"EXPECTED ERROR: {e}")

    connector.shutdown()
    print("\nSimulasi selesai.")