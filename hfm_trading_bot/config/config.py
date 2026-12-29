"""
config/config.py
=================
Loader konfigurasi terpusat untuk HFM trading bot.

Prinsip:
    - TIDAK ADA credential hardcoded di kode manapun.
    - Semua nilai sensitif & parameter risk dibaca dari file `.env`
      (lihat `.env.example` sebagai template).
    - Validasi eksplisit: kalau ada env var wajib yang hilang/salah tipe,
      program harus GAGAL SAAT STARTUP dengan pesan jelas -- bukan gagal
      diam-diam saat sudah live trading.

Cara pakai:
    from config.config import get_config
    cfg = get_config()
    print(cfg.risk.risk_percent_per_trade)
    print(cfg.get_active_credentials().login)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #
class ConfigError(Exception):
    """Dilempar saat konfigurasi tidak valid / env var wajib hilang."""


# --------------------------------------------------------------------------- #
# Sub-configs
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class AccountCredentials:
    """Kredensial satu akun MT5 (DEMO atau REAL)."""
    login: int
    password: str
    server: str
    label: str  # "DEMO" atau "REAL", dipakai untuk logging/banner


@dataclass(frozen=True)
class MT5TerminalConfig:
    """Path & pengaturan terminal MT5 HFM."""
    terminal_path: str
    timeout_ms: int = 60_000
    portable_mode: bool = False


@dataclass(frozen=True)
class RiskConfig:
    """
    Mirror dari RiskConfig di core/risk_manager.py, tapi dibangun dari .env.
    Field HARUS tetap sinkron dengan risk_manager.RiskConfig.
    """
    risk_percent_per_trade: float = 1.0
    max_daily_drawdown_percent: float = 3.0
    max_concurrent_positions: int = 3
    atr_sl_multiplier: float = 1.5
    risk_reward_ratio: float = 3.0
    breakeven_trigger_r: float = 1.0
    trailing_step_r: float = 0.5
    news_blackout_buffer_minutes: int = 15
    max_gap_points: float = 500.0
    enable_opposite_position_guard: bool = True
    enable_news_blackout: bool = True
    enable_gap_guard: bool = True
    audit_log_path: str = "logs/audit_trail.log"

    # --- SL/TP mode: "ATR" (dinamis, default) atau "FIXED" (jarak tetap dalam points) ---
    sl_tp_mode: str = "ATR"
    fixed_sl_points: float = 500.0   # default setara ~50 "pip" (asumsi 1 pip = 10 points)
    fixed_tp_points: float = 1500.0  # default setara ~100 "pip"


@dataclass(frozen=True)
class TradingConfig:
    """Parameter instrumen & timeframe yang ditradingkan."""
    symbol: str = "XAUUSD"
    timeframe: str = "M15"  # M1/M5/M15/M30/H1/H4/D1
    magic_number: int = 990101
    symbol_suffix_candidates: tuple = (".m", ".r", ".b", ".pro", "")  # dicoba saat auto-detect


@dataclass(frozen=True)
class AppConfig:
    """Konfigurasi aplikasi lengkap, hasil agregasi semua sub-config."""
    account_mode: str  # "DEMO" atau "REAL"
    demo_credentials: AccountCredentials
    mt5_terminal: MT5TerminalConfig
    risk: RiskConfig
    trading: TradingConfig
    real_credentials: Optional[AccountCredentials] = None
    log_dir: Path = field(default_factory=lambda: Path("logs"))

    def get_active_credentials(self) -> AccountCredentials:
        """Kembalikan kredensial sesuai account_mode yang aktif."""
        if self.account_mode == "DEMO":
            return self.demo_credentials
        if self.real_credentials is None:
            raise ConfigError(
                "Kredensial akun REAL belum diisi di .env (REAL_LOGIN/REAL_PASSWORD/REAL_SERVER "
                "masih kosong). Isi dulu sebelum menjalankan bot dengan --mode REAL."
            )
        return self.real_credentials


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _require_env(key: str) -> str:
    value = os.getenv(key)
    if value is None or value.strip() == "":
        raise ConfigError(
            f"Environment variable wajib '{key}' tidak ditemukan atau kosong. "
            f"Cek file .env kamu (lihat .env.example)."
        )
    return value.strip()


def _get_env_int(key: str, default: int) -> int:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"Env var '{key}' harus berupa integer, dapat: '{raw}'") from exc


def _get_env_float(key: str, default: float) -> float:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"Env var '{key}' harus berupa float, dapat: '{raw}'") from exc


def _get_env_bool(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# --------------------------------------------------------------------------- #
# Main loader
# --------------------------------------------------------------------------- #
_cached_config: Optional[AppConfig] = None


def load_config(env_path: Optional[str] = None, force_reload: bool = False) -> AppConfig:
    """
    Load & validasi konfigurasi dari file .env.

    Args:
        env_path: path custom ke file .env. Default: cari `.env` di root project.
        force_reload: kalau True, abaikan cache dan load ulang dari file.

    Returns:
        AppConfig yang sudah divalidasi.

    Raises:
        ConfigError: kalau ada env var wajib yang hilang/invalid.
    """
    global _cached_config
    if _cached_config is not None and not force_reload:
        return _cached_config

    if env_path:
        loaded = load_dotenv(dotenv_path=env_path, override=True)
        if not loaded:
            raise ConfigError(f"File .env tidak ditemukan di path: {env_path}")
    else:
        load_dotenv(override=True)  # cari .env otomatis di cwd / parent dir

    # --- Account mode ---
    account_mode = os.getenv("ACCOUNT_MODE", "DEMO").strip().upper()
    if account_mode not in ("DEMO", "REAL"):
        raise ConfigError(
            f"ACCOUNT_MODE harus 'DEMO' atau 'REAL', dapat: '{account_mode}'"
        )

    # --- Credentials (WAJIB dua-duanya ada, terlepas dari mode aktif,
    #     supaya validasi konsisten & switching tidak butuh restart env) ---
    demo_creds = AccountCredentials(
        login=int(_require_env("DEMO_LOGIN")),
        password=_require_env("DEMO_PASSWORD"),
        server=_require_env("DEMO_SERVER"),
        label="DEMO",
    )

    # --- Kredensial REAL bersifat OPSIONAL. Kalau kamu belum punya akun REAL
    #     aktif, biarkan REAL_LOGIN/REAL_PASSWORD/REAL_SERVER kosong di .env --
    #     bot tetap bisa jalan penuh di mode DEMO. Validasi ketat baru berlaku
    #     kalau kamu benar-benar coba connect dengan mode REAL (lihat
    #     AppConfig.get_active_credentials() dan AccountManager._get_credentials()). ---
    real_login_raw = os.getenv("REAL_LOGIN", "").strip()
    real_password_raw = os.getenv("REAL_PASSWORD", "").strip()
    real_server_raw = os.getenv("REAL_SERVER", "").strip()

    if real_login_raw and real_password_raw and real_server_raw:
        real_creds: Optional[AccountCredentials] = AccountCredentials(
            login=int(real_login_raw), password=real_password_raw, server=real_server_raw, label="REAL",
        )
    else:
        real_creds = None
        if account_mode == "REAL":
            raise ConfigError(
                "ACCOUNT_MODE=REAL tapi REAL_LOGIN/REAL_PASSWORD/REAL_SERVER belum lengkap diisi di .env."
            )
        print(
            "INFO: Kredensial REAL belum diisi di .env -- ini TIDAK MASALAH kalau kamu baru pakai DEMO. "
            "Isi nanti kalau sudah siap live trading."
        )

    # --- MT5 terminal ---
    mt5_terminal = MT5TerminalConfig(
        terminal_path=_require_env("MT5_TERMINAL_PATH"),
        timeout_ms=_get_env_int("MT5_TIMEOUT_MS", 60_000),
        portable_mode=_get_env_bool("MT5_PORTABLE_MODE", False),
    )

    # --- Risk config ---
    risk = RiskConfig(
        risk_percent_per_trade=_get_env_float("RISK_PERCENT_PER_TRADE", 1.0),
        max_daily_drawdown_percent=_get_env_float("MAX_DAILY_DRAWDOWN_PERCENT", 3.0),
        max_concurrent_positions=_get_env_int("MAX_CONCURRENT_POSITIONS", 3),
        atr_sl_multiplier=_get_env_float("ATR_SL_MULTIPLIER", 1.5),
        risk_reward_ratio=_get_env_float("RISK_REWARD_RATIO", 2.0),
        breakeven_trigger_r=_get_env_float("BREAKEVEN_TRIGGER_R", 1.0),
        trailing_step_r=_get_env_float("TRAILING_STEP_R", 0.5),
        news_blackout_buffer_minutes=_get_env_int("NEWS_BLACKOUT_BUFFER_MINUTES", 15),
        max_gap_points=_get_env_float("MAX_GAP_POINTS", 500.0),
        enable_opposite_position_guard=_get_env_bool("ENABLE_OPPOSITE_POSITION_GUARD", True),
        enable_news_blackout=_get_env_bool("ENABLE_NEWS_BLACKOUT", True),
        enable_gap_guard=_get_env_bool("ENABLE_GAP_GUARD", True),
        audit_log_path=os.getenv("AUDIT_LOG_PATH", "logs/audit_trail.log"),
        sl_tp_mode=os.getenv("SL_TP_MODE", "ATR").strip().upper(),
        fixed_sl_points=_get_env_float("FIXED_SL_POINTS", 500.0),
        fixed_tp_points=_get_env_float("FIXED_TP_POINTS", 1000.0),
    )

    # --- Trading params ---
    trading = TradingConfig(
        symbol=os.getenv("TRADING_SYMBOL", "XAUUSD").strip(),
        timeframe=os.getenv("TRADING_TIMEFRAME", "M15").strip(),
        magic_number=_get_env_int("MAGIC_NUMBER", 990101),
    )

    # --- Sanity checks tambahan ---
    if risk.sl_tp_mode not in ("ATR", "FIXED"):
        raise ConfigError(
            f"SL_TP_MODE='{risk.sl_tp_mode}' tidak valid, harus 'ATR' atau 'FIXED'."
        )
    if not (0 < risk.risk_percent_per_trade <= 10):
        raise ConfigError(
            f"RISK_PERCENT_PER_TRADE={risk.risk_percent_per_trade} terlihat tidak wajar "
            f"(harus antara 0-10%). Cek kembali .env kamu."
        )
    if not (0 < risk.max_daily_drawdown_percent <= 20):
        raise ConfigError(
            f"MAX_DAILY_DRAWDOWN_PERCENT={risk.max_daily_drawdown_percent} terlihat tidak wajar."
        )
    if not Path(mt5_terminal.terminal_path).exists():
        raise ConfigError(
            f"MT5_TERMINAL_PATH tidak ditemukan di sistem: '{mt5_terminal.terminal_path}'. "
            f"Pastikan path ke terminal64.exe HFM sudah benar."
        )

    cfg = AppConfig(
        account_mode=account_mode,
        demo_credentials=demo_creds,
        real_credentials=real_creds,
        mt5_terminal=mt5_terminal,
        risk=risk,
        trading=trading,
    )

    cfg.log_dir.mkdir(parents=True, exist_ok=True)

    _cached_config = cfg
    return cfg


def get_config() -> AppConfig:
    """Shortcut: ambil config dari cache, load kalau belum pernah di-load."""
    if _cached_config is None:
        return load_config()
    return _cached_config


# --------------------------------------------------------------------------- #
# CLI check cepat: python config/config.py
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    try:
        cfg = load_config()
        print(f"Config loaded OK. Account mode aktif: {cfg.account_mode}")
        print(f"Active server: {cfg.get_active_credentials().server}")
        print(f"Symbol: {cfg.trading.symbol} | Timeframe: {cfg.trading.timeframe}")
        print(f"Risk per trade: {cfg.risk.risk_percent_per_trade}% | "
              f"Max daily DD: {cfg.risk.max_daily_drawdown_percent}%")
    except ConfigError as e:
        print(f"CONFIG ERROR: {e}")