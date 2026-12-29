"""
tests/conftest.py
===================
Shared pytest fixtures untuk seluruh test suite HFM trading bot.

Semua test di sini pakai MOCK mt5 module (unittest.mock.MagicMock), jadi
bisa jalan di CI/environment manapun tanpa perlu Windows + MT5 terminal
sungguhan terinstall. Ini penting karena package `MetaTrader5` resmi cuma
berfungsi penuh di Windows.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from config.config import (
    AccountCredentials,
    AppConfig,
    MT5TerminalConfig,
    RiskConfig as AppRiskConfig,
    TradingConfig,
)


CANDLE_DTYPE = [
    ("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
    ("close", "f8"), ("tick_volume", "i8"), ("spread", "i4"), ("real_volume", "i8"),
]


@pytest.fixture
def mock_app_config(tmp_path) -> AppConfig:
    """AppConfig lengkap dengan path terminal palsu (tapi ada di disk, lolos validasi)."""
    fake_terminal = tmp_path / "fake_terminal64.exe"
    fake_terminal.touch()

    return AppConfig(
        account_mode="DEMO",
        demo_credentials=AccountCredentials(login=111, password="demo_pass", server="HFMarkets-Demo", label="DEMO"),
        real_credentials=AccountCredentials(login=222, password="real_pass", server="HFMarkets-Live", label="REAL"),
        mt5_terminal=MT5TerminalConfig(terminal_path=str(fake_terminal)),
        risk=AppRiskConfig(),
        trading=TradingConfig(),
    )


@pytest.fixture
def mock_mt5() -> MagicMock:
    """Mock lengkap package MetaTrader5, dengan semua konstanta yang dipakai kode kita."""
    m = MagicMock()

    # --- Konstanta ---
    m.ACCOUNT_TRADE_MODE_DEMO = 0
    m.ACCOUNT_TRADE_MODE_CONTEST = 1
    m.ACCOUNT_TRADE_MODE_REAL = 2

    m.SYMBOL_FILLING_FOK = 1
    m.SYMBOL_FILLING_IOC = 2
    m.ORDER_FILLING_FOK = 0
    m.ORDER_FILLING_IOC = 1
    m.ORDER_FILLING_RETURN = 2

    m.ORDER_TYPE_BUY = 0
    m.ORDER_TYPE_SELL = 1
    m.TRADE_ACTION_DEAL = 1
    m.TRADE_ACTION_SLTP = 6
    m.ORDER_TIME_GTC = 0

    m.TRADE_RETCODE_DONE = 10009
    m.TRADE_RETCODE_REQUOTE = 10004
    m.TRADE_RETCODE_TRADE_CONTEXT_BUSY = 10024
    m.TRADE_RETCODE_INVALID_FILL = 10030

    m.TIMEFRAME_M1 = 1
    m.TIMEFRAME_M5 = 5
    m.TIMEFRAME_M15 = 15
    m.TIMEFRAME_M30 = 30
    m.TIMEFRAME_H1 = 60
    m.TIMEFRAME_H4 = 240
    m.TIMEFRAME_D1 = 1440

    # --- Default return values ---
    m.initialize.return_value = True
    m.last_error.return_value = (0, "no error")
    m.terminal_info.return_value = SimpleNamespace(connected=True)
    m.account_info.return_value = SimpleNamespace(
        login=111, server="HFMarkets-Demo", balance=1000.0, equity=1000.0,
        currency="USD", trade_mode=0,
    )
    m.symbol_info.return_value = SimpleNamespace(
        name="XAUUSD.m", visible=True, point=0.01,
        trade_tick_value=1.0, trade_contract_size=100.0,
        volume_min=0.01, volume_max=50.0, volume_step=0.01, filling_mode=2,
    )
    m.symbol_select.return_value = True
    m.symbol_info_tick.return_value = SimpleNamespace(bid=2400.0, ask=2400.2)
    m.positions_get.return_value = []
    m.order_send.return_value = SimpleNamespace(retcode=10009, order=1, price=2400.2, comment="OK")

    return m


def make_synthetic_rates(n: int, base_price: float = 2400.0, start_time: int = 1_710_000_000) -> np.ndarray:
    """Helper: generate array rates sintetis (trending pelan) untuk tes indikator/fetch."""
    return np.array(
        [
            (start_time + i * 900, base_price + i * 0.1, base_price + 5 + i * 0.1,
             base_price - 2 + i * 0.1, base_price + 2 + i * 0.1, 100, 2, 0)
            for i in range(n)
        ],
        dtype=CANDLE_DTYPE,
    )


@pytest.fixture
def connected_account_manager(mock_app_config, mock_mt5):
    """AccountManager yang sudah connect ke DEMO (siap dipakai test lain)."""
    from core.account_manager import AccountManager

    am = AccountManager(mock_app_config, mt5_module=mock_mt5)
    am.connect(mode="DEMO", require_interactive_confirm=False)
    yield am
    am.shutdown()


@pytest.fixture
def connected_connector(connected_account_manager, mock_mt5):
    """HFM_MT5_Connector yang sudah connect, dengan symbol_info mock default (XAUUSD.m)."""
    from core.mt5_connector import HFM_MT5_Connector

    connector = HFM_MT5_Connector(connected_account_manager)
    connector.connect(mode="DEMO", require_interactive_confirm=False)
    return connector