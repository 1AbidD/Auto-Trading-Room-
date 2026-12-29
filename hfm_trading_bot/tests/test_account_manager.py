"""
tests/test_account_manager.py
================================
Test suite untuk core/account_manager.py -- fokus ke safety guard yang
paling kritikal: mismatch mode akun, konfirmasi live trading.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.account_manager import (
    AccountManager,
    AccountModeMismatchError,
    LiveConfirmationAbortedError,
)


class TestAccountModeConnection:
    def test_demo_connect_success(self, mock_app_config, mock_mt5):
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        result = am.connect(mode="DEMO", require_interactive_confirm=False)
        assert result.mode == "DEMO"
        assert result.login == 111

    def test_demo_mismatch_aborts_and_shuts_down(self, mock_app_config, mock_mt5):
        # Akun yang benar-benar connect ternyata REAL, padahal user minta DEMO
        mock_mt5.account_info.return_value = SimpleNamespace(
            login=222, server="HFMarkets-Live", balance=500.0, equity=500.0,
            currency="USD", trade_mode=2,  # REAL
        )
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        with pytest.raises(AccountModeMismatchError):
            am.connect(mode="DEMO", require_interactive_confirm=False)
        mock_mt5.shutdown.assert_called_once()

    def test_real_mismatch_aborts(self, mock_app_config, mock_mt5):
        # User minta REAL, tapi akun yang connect ternyata DEMO
        mock_mt5.account_info.return_value = SimpleNamespace(
            login=111, server="HFMarkets-Demo", balance=1000.0, equity=1000.0,
            currency="USD", trade_mode=0,  # DEMO
        )
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        with pytest.raises(AccountModeMismatchError):
            am.connect(mode="REAL", require_interactive_confirm=False)


class TestLiveConfirmation:
    def test_real_without_input_aborts(self, mock_app_config, mock_mt5, monkeypatch):
        # Simulasikan tidak ada input interaktif (EOFError, mis. non-interactive CI)
        monkeypatch.setattr("builtins.input", lambda *_: (_ for _ in ()).throw(EOFError()))
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        with pytest.raises(LiveConfirmationAbortedError):
            am.connect(mode="REAL", require_interactive_confirm=True)

    def test_real_wrong_phrase_aborts(self, mock_app_config, mock_mt5, monkeypatch):
        monkeypatch.setattr("builtins.input", lambda *_: "yakin banget")
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        with pytest.raises(LiveConfirmationAbortedError):
            am.connect(mode="REAL", require_interactive_confirm=True)

    def test_real_correct_phrase_succeeds(self, mock_app_config, mock_mt5, monkeypatch):
        monkeypatch.setattr("builtins.input", lambda *_: "SAYA YAKIN LIVE")
        mock_mt5.account_info.return_value = SimpleNamespace(
            login=222, server="HFMarkets-Live", balance=500.0, equity=500.0,
            currency="USD", trade_mode=2,  # REAL, sesuai yang diminta
        )
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        result = am.connect(mode="REAL", require_interactive_confirm=True)
        assert result.mode == "REAL"


class TestLogPrefix:
    def test_demo_prefix(self, mock_app_config, mock_mt5):
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        am.connect(mode="DEMO", require_interactive_confirm=False)
        assert "DEMO MODE" in am.get_log_prefix()

    def test_real_prefix(self, mock_app_config, mock_mt5, monkeypatch):
        monkeypatch.setattr("builtins.input", lambda *_: "SAYA YAKIN LIVE")
        mock_mt5.account_info.return_value = SimpleNamespace(
            login=222, server="HFMarkets-Live", balance=500.0, equity=500.0,
            currency="USD", trade_mode=2,
        )
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        am.connect(mode="REAL", require_interactive_confirm=True)
        assert "LIVE REAL MODE" in am.get_log_prefix()