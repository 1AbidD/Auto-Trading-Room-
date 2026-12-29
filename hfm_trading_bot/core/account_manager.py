"""
core/account_manager.py
========================
Account switcher (DEMO vs REAL) + Safety Guard untuk HFM trading bot.

Tanggung jawab modul ini:
    1. Menentukan mode akun aktif (DEMO/REAL) dari config, dengan konfirmasi
       manual WAJIB jika REAL/LIVE dipilih.
    2. Melakukan koneksi ke MT5 menggunakan kredensial sesuai mode.
    3. Memvalidasi bahwa akun yang benar-benar ter-connect SESUAI dengan mode
       yang dipilih user (mt5.account_info().trade_mode) -- kalau mismatch,
       LANGSUNG abort/shutdown. Ini mencegah kasus paling berbahaya: user
       kira sedang di DEMO, ternyata tereksekusi di akun REAL (atau sebaliknya).
    4. Menyediakan prefix logging visual [DEMO MODE] / [LIVE REAL MODE] yang
       dipakai modul lain (execution_engine, main_loop) di setiap log order.

Desain testable: mt5_module di-inject (default: package `MetaTrader5` asli).
Ini memungkinkan unit test tanpa perlu terminal MT5 sungguhan berjalan.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from typing import Any, Optional, Protocol

from config.config import AccountCredentials, AppConfig, MT5TerminalConfig


# --------------------------------------------------------------------------- #
# ANSI colors untuk visual logging (tanpa dependency eksternal)
# --------------------------------------------------------------------------- #
class _Ansi:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    RED = "\033[31m"
    BOLD_RED = "\033[1;31m"


logger = logging.getLogger("account_manager")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #
class AccountManagerError(Exception):
    """Base exception untuk error di layer account management."""


class LiveConfirmationAbortedError(AccountManagerError):
    """User tidak mengkonfirmasi banner peringatan live trading dengan benar."""


class AccountModeMismatchError(AccountManagerError):
    """
    Mode akun yang diminta user TIDAK SAMA dengan mode akun yang sebenarnya
    ter-connect di MT5. Ini adalah safety-critical error -- bot HARUS abort.
    """


class MT5ConnectionError(AccountManagerError):
    """Koneksi ke terminal MT5 gagal."""


# --------------------------------------------------------------------------- #
# Protocol untuk mt5 module (memudahkan mocking/testing)
# --------------------------------------------------------------------------- #
class MT5ModuleProtocol(Protocol):
    ACCOUNT_TRADE_MODE_DEMO: int
    ACCOUNT_TRADE_MODE_CONTEST: int
    ACCOUNT_TRADE_MODE_REAL: int

    def initialize(self, **kwargs) -> bool: ...
    def account_info(self) -> Any: ...
    def last_error(self) -> tuple: ...
    def shutdown(self) -> None: ...


def _load_default_mt5_module() -> Optional[Any]:
    """
    Coba import package MetaTrader5 asli. Kalau tidak tersedia (mis. sedang
    develop/test di non-Windows), kembalikan None -- caller wajib inject
    mt5_module sendiri (mock) untuk testing di lingkungan tersebut.
    """
    try:
        import MetaTrader5 as mt5  # type: ignore
        return mt5
    except ImportError:
        logger.warning(
            "Package 'MetaTrader5' tidak ter-install / tidak tersedia di OS ini "
            "(paket resmi hanya jalan penuh di Windows). "
            "Inject mt5_module manual (mock) kalau sedang testing di non-Windows."
        )
        return None


# --------------------------------------------------------------------------- #
# AccountManager
# --------------------------------------------------------------------------- #
@dataclass
class ConnectionResult:
    mode: str  # "DEMO" atau "REAL"
    login: int
    server: str
    balance: float
    equity: float
    currency: str


class AccountManager:
    """
    Mengelola pemilihan akun (Demo/Real), koneksi MT5, dan safety guard
    validasi trade_mode.
    """

    REQUIRED_CONFIRMATION_PHRASE = "SAYA YAKIN LIVE"

    def __init__(self, config: AppConfig, mt5_module: Optional[Any] = None):
        self.config = config
        self.mt5 = mt5_module if mt5_module is not None else _load_default_mt5_module()
        self._connected_mode: Optional[str] = None

    # ------------------------------------------------------------------ #
    def get_log_prefix(self) -> str:
        """Prefix visual untuk setiap log console/notifikasi order."""
        if self._connected_mode == "REAL":
            return f"{_Ansi.BOLD_RED}[LIVE REAL MODE]{_Ansi.RESET}"
        return f"{_Ansi.GREEN}[DEMO MODE]{_Ansi.RESET}"

    def log(self, message: str, level: int = logging.INFO) -> None:
        """Log dengan prefix mode akun otomatis."""
        prefix = self.get_log_prefix()
        logger.log(level, f"{prefix} {message}")

    # ------------------------------------------------------------------ #
    def confirm_live_trading_interactive(self) -> None:
        """
        Tampilkan banner peringatan risiko besar dan minta user mengetik
        frasa konfirmasi PERSIS sebelum melanjutkan ke akun REAL.

        Raises:
            LiveConfirmationAbortedError: kalau user tidak mengetik frasa
                dengan benar.
        """
        banner = f"""
{_Ansi.BOLD_RED}
==============================================================
   PERINGATAN: KAMU AKAN TERHUBUNG KE AKUN REAL / LIVE TRADING
==============================================================
{_Ansi.RESET}{_Ansi.RED}
   - Semua order yang dieksekusi bot akan menggunakan UANG SUNGGUHAN.
   - Kerugian yang terjadi TIDAK BISA dibatalkan.
   - Pastikan strategi sudah teruji cukup lama di akun DEMO.
   - Pastikan parameter risk management (risk %, daily drawdown limit)
     sudah sesuai toleransi risiko kamu.
{_Ansi.RESET}
Login   : {self.config.real_credentials.login}
Server  : {self.config.real_credentials.server}

Ketik persis "{self.REQUIRED_CONFIRMATION_PHRASE}" (tanpa tanda kutip) untuk melanjutkan,
atau ketik apa saja yang lain untuk membatalkan.
"""
        print(banner)
        try:
            typed = input("Konfirmasi: ").strip()
        except (EOFError, KeyboardInterrupt):
            raise LiveConfirmationAbortedError(
                "Input konfirmasi live trading dibatalkan/tidak tersedia (non-interactive)."
            )

        if typed != self.REQUIRED_CONFIRMATION_PHRASE:
            raise LiveConfirmationAbortedError(
                f"Konfirmasi tidak sesuai. Diperlukan teks persis "
                f"'{self.REQUIRED_CONFIRMATION_PHRASE}'. Live trading DIBATALKAN."
            )

        logger.warning("Konfirmasi live trading DITERIMA. Melanjutkan ke akun REAL.")

    # ------------------------------------------------------------------ #
    def _get_credentials(self, mode: str) -> AccountCredentials:
        if mode == "DEMO":
            return self.config.demo_credentials
        if mode == "REAL":
            if self.config.real_credentials is None:
                raise AccountManagerError(
                    "Kredensial akun REAL belum diisi di .env (REAL_LOGIN/REAL_PASSWORD/REAL_SERVER "
                    "masih kosong). Isi dulu di file .env kalau mau connect ke akun REAL."
                )
            return self.config.real_credentials
        raise AccountManagerError(f"Mode akun tidak dikenal: '{mode}'")

    # ------------------------------------------------------------------ #
    def connect(self, mode: Optional[str] = None, require_interactive_confirm: bool = True) -> ConnectionResult:
        """
        Connect ke MT5 sesuai mode yang diminta, dengan safety guard penuh.

        Args:
            mode: "DEMO" atau "REAL". Default: pakai config.account_mode.
            require_interactive_confirm: kalau True dan mode=="REAL", wajib
                lewati confirm_live_trading_interactive() dulu.

        Returns:
            ConnectionResult berisi info akun yang berhasil ter-connect.

        Raises:
            LiveConfirmationAbortedError, AccountModeMismatchError,
            MT5ConnectionError
        """
        mode = (mode or self.config.account_mode).upper()
        if mode not in ("DEMO", "REAL"):
            raise AccountManagerError(f"Mode akun tidak valid: '{mode}'")

        if mode == "REAL" and require_interactive_confirm:
            self.confirm_live_trading_interactive()

        if self.mt5 is None:
            raise MT5ConnectionError(
                "mt5_module belum di-inject dan package 'MetaTrader5' tidak tersedia "
                "di sistem ini. Tidak bisa connect."
            )

        creds = self._get_credentials(mode)
        terminal: MT5TerminalConfig = self.config.mt5_terminal

        logger.info(f"Menghubungkan ke MT5 [{mode}] server={creds.server} login={creds.login} ...")

        ok = self.mt5.initialize(
            path=terminal.terminal_path,
            login=creds.login,
            password=creds.password,
            server=creds.server,
            timeout=terminal.timeout_ms,
            portable=terminal.portable_mode,
        )

        if not ok:
            error = self.mt5.last_error()
            raise MT5ConnectionError(
                f"mt5.initialize() gagal untuk mode {mode}. Error: {error}"
            )

        # --- SAFETY GUARD: validasi trade_mode akun yang benar-benar connect ---
        try:
            self._validate_trade_mode(mode)
        except AccountModeMismatchError:
            self.mt5.shutdown()
            raise

        account_info = self.mt5.account_info()
        self._connected_mode = mode

        result = ConnectionResult(
            mode=mode,
            login=account_info.login,
            server=account_info.server,
            balance=account_info.balance,
            equity=account_info.equity,
            currency=account_info.currency,
        )

        self.log(
            f"Koneksi berhasil. Login={result.login} Server={result.server} "
            f"Balance={result.balance:.2f} {result.currency} Equity={result.equity:.2f} {result.currency}",
            level=logging.INFO if mode == "DEMO" else logging.WARNING,
        )
        return result

    # ------------------------------------------------------------------ #
    def _validate_trade_mode(self, expected_mode: str) -> None:
        """
        Bandingkan mt5.account_info().trade_mode dengan mode yang diminta user.
        Kalau mismatch -> AccountModeMismatchError (caller WAJIB shutdown).
        """
        account_info = self.mt5.account_info()
        if account_info is None:
            raise MT5ConnectionError(
                f"mt5.account_info() mengembalikan None setelah initialize(). Error: {self.mt5.last_error()}"
            )

        actual_trade_mode = account_info.trade_mode
        demo_value = getattr(self.mt5, "ACCOUNT_TRADE_MODE_DEMO", 0)
        real_value = getattr(self.mt5, "ACCOUNT_TRADE_MODE_REAL", 2)

        is_actual_demo = actual_trade_mode == demo_value
        is_actual_real = actual_trade_mode == real_value

        if expected_mode == "DEMO" and not is_actual_demo:
            raise AccountModeMismatchError(
                f"MISMATCH BERBAHAYA: user memilih mode DEMO, tapi akun yang "
                f"ter-connect (login={account_info.login}) punya trade_mode="
                f"{actual_trade_mode} (bukan DEMO). Koneksi DIBATALKAN demi keamanan."
            )

        if expected_mode == "REAL" and not is_actual_real:
            raise AccountModeMismatchError(
                f"MISMATCH BERBAHAYA: user memilih mode REAL, tapi akun yang "
                f"ter-connect (login={account_info.login}) punya trade_mode="
                f"{actual_trade_mode} (bukan REAL). Koneksi DIBATALKAN demi keamanan."
            )

        logger.info(
            f"Validasi trade_mode OK: expected={expected_mode}, actual_trade_mode={actual_trade_mode}"
        )

    # ------------------------------------------------------------------ #
    def shutdown(self) -> None:
        if self.mt5 is not None:
            self.mt5.shutdown()
        self.log("Koneksi MT5 ditutup.")
        self._connected_mode = None


# --------------------------------------------------------------------------- #
# CLI prompt helper (dipanggil dari run_bot.py sebelum AccountManager.connect())
# --------------------------------------------------------------------------- #
def prompt_account_mode_cli(default_mode: str = "DEMO") -> str:
    """
    Tampilkan prompt CLI interaktif untuk memilih mode akun.
    Kalau input tidak diberikan (non-interactive/piped), fallback ke default_mode.
    """
    print("\nPilih akun yang akan digunakan:")
    print("  [1] DEMO ACCOUNT   (Default & Direkomendasikan)")
    print("  [2] REAL / LIVE ACCOUNT")

    try:
        choice = input(f"Pilihan [1/2, default={('1' if default_mode=='DEMO' else '2')}]: ").strip()
    except (EOFError, KeyboardInterrupt):
        logger.warning(f"Tidak ada input interaktif, fallback ke default: {default_mode}")
        return default_mode

    if choice == "" :
        return default_mode
    if choice == "1":
        return "DEMO"
    if choice == "2":
        return "REAL"

    logger.warning(f"Input tidak dikenali ('{choice}'), fallback ke default: {default_mode}")
    return default_mode


# --------------------------------------------------------------------------- #
# Simulasi manual dengan mock mt5 module (jalankan: python -m core.account_manager)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from config.config import (
        AccountCredentials as _Creds,
        AppConfig as _AppConfig,
        MT5TerminalConfig as _MT5Cfg,
    )
    from config.config import RiskConfig as _RiskCfg, TradingConfig as _TradingCfg

    # --- Mock config (tanpa perlu file .env asli) ---
    mock_config = _AppConfig(
        account_mode="DEMO",
        demo_credentials=_Creds(login=111, password="x", server="HFMarkets-Demo", label="DEMO"),
        real_credentials=_Creds(login=222, password="y", server="HFMarkets-Live", label="REAL"),
        mt5_terminal=_MT5Cfg(terminal_path="/fake/terminal64.exe"),
        risk=_RiskCfg(),
        trading=_TradingCfg(),
    )

    # --- Mock mt5 module ---
    mock_mt5 = MagicMock()
    mock_mt5.ACCOUNT_TRADE_MODE_DEMO = 0
    mock_mt5.ACCOUNT_TRADE_MODE_CONTEST = 1
    mock_mt5.ACCOUNT_TRADE_MODE_REAL = 2
    mock_mt5.initialize.return_value = True
    mock_mt5.account_info.return_value = SimpleNamespace(
        login=111, server="HFMarkets-Demo", balance=1000.0, equity=1000.0,
        currency="USD", trade_mode=0,  # DEMO
    )
    mock_mt5.last_error.return_value = (0, "no error")

    print("=== Skenario 1: DEMO -> DEMO (harus sukses) ===")
    am = AccountManager(mock_config, mt5_module=mock_mt5)
    result = am.connect(mode="DEMO", require_interactive_confirm=False)
    print(f"Connected: {result}\n")
    am.shutdown()

    print("=== Skenario 2: User pilih DEMO, tapi akun sebenarnya REAL (harus ABORT) ===")
    mock_mt5.account_info.return_value = SimpleNamespace(
        login=222, server="HFMarkets-Live", balance=500.0, equity=500.0,
        currency="USD", trade_mode=2,  # REAL, padahal user minta DEMO
    )
    am2 = AccountManager(mock_config, mt5_module=mock_mt5)
    try:
        am2.connect(mode="DEMO", require_interactive_confirm=False)
    except AccountModeMismatchError as e:
        print(f"ABORTED (as expected): {e}\n")

    print("=== Skenario 3: REAL tanpa konfirmasi interaktif (harus gagal karena no input) ===")
    am3 = AccountManager(mock_config, mt5_module=mock_mt5)
    try:
        am3.connect(mode="REAL", require_interactive_confirm=True)
    except LiveConfirmationAbortedError as e:
        print(f"ABORTED (as expected): {e}\n")

    print("Simulasi selesai.")