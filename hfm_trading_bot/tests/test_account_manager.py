"""
tests/test_account_manager.py
================================
Test suite untuk core/account_manager.py -- fokus ke safety guard yang
paling kritikal: hanya akun DEMO yang boleh connect.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import Dashboard
import run_bot
from config.config import ConfigError, load_config
from core.account_manager import AccountManager, AccountManagerError, AccountModeMismatchError


class TestAccountModeConnection:
    def test_demo_connect_success(self, mock_app_config, mock_mt5):
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        result = am.connect(mode="DEMO")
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
            am.connect(mode="DEMO")
        mock_mt5.shutdown.assert_called_once()

    def test_real_mode_is_refused_before_connecting(self, mock_app_config, mock_mt5):
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        with pytest.raises(AccountManagerError, match="REAL"):
            am.connect(mode="REAL")
        mock_mt5.initialize.assert_not_called()


class TestRealModeEntryPoints:
    def test_cli_rejects_real(self, monkeypatch):
        monkeypatch.setattr("sys.argv", ["run_bot.py", "--mode", "REAL"])
        with pytest.raises(SystemExit):
            run_bot.parse_args()

    def test_dashboard_rejects_real_even_with_the_old_phrase(self, monkeypatch):
        popen = MagicMock()
        monkeypatch.setattr(Dashboard.subprocess, "Popen", popen)
        res = Dashboard.app.test_client().post(
            "/api/bot/start", json={"mode": "REAL", "confirm_live": "SAYA YAKIN LIVE"})
        assert res.status_code == 400
        popen.assert_not_called()

    def test_config_rejects_real(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ACCOUNT_MODE", "REAL")
        env = tmp_path / ".env"
        env.write_text("ACCOUNT_MODE=REAL\n", encoding="utf-8")
        with pytest.raises(ConfigError, match="ACCOUNT_MODE"):
            load_config(str(env))


class TestLogPrefix:
    def test_demo_prefix(self, mock_app_config, mock_mt5):
        am = AccountManager(mock_app_config, mt5_module=mock_mt5)
        am.connect(mode="DEMO")
        assert "DEMO MODE" in am.get_log_prefix()
