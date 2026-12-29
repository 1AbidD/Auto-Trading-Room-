"""
tests/test_mt5_connector.py
==============================
Test suite untuk core/mt5_connector.py -- auto-detect symbol suffix,
auto-detect filling mode, fetch OHLCV, dan error handling.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.mt5_connector import DataFetchError, SymbolNotFoundError
from tests.conftest import make_synthetic_rates


class TestSymbolResolution:
    def test_resolves_symbol_with_suffix(self, connected_connector, mock_mt5):
        resolution = connected_connector.resolve_symbol("XAUUSD")
        assert resolution.resolved == "XAUUSD.m"
        assert resolution.requested == "XAUUSD"
        assert resolution.name == "XAUUSD.m"  # alias property

    def test_symbol_not_found_raises(self, connected_connector, mock_mt5):
        mock_mt5.symbol_info.return_value = None
        with pytest.raises(SymbolNotFoundError):
            connected_connector.resolve_symbol("NOTREAL")

    def test_symbol_resolution_cached(self, connected_connector, mock_mt5):
        connected_connector.resolve_symbol("XAUUSD")
        call_count_before = mock_mt5.symbol_info.call_count
        connected_connector.resolve_symbol("XAUUSD")  # kedua kali, harus dari cache
        assert mock_mt5.symbol_info.call_count == call_count_before

    def test_force_resolve_bypasses_cache(self, connected_connector, mock_mt5):
        connected_connector.resolve_symbol("XAUUSD")
        call_count_before = mock_mt5.symbol_info.call_count
        connected_connector.resolve_symbol("XAUUSD", force=True)
        assert mock_mt5.symbol_info.call_count > call_count_before


class TestFillingModeDetection:
    def test_ioc_selected_when_supported(self, connected_connector, mock_mt5):
        mock_mt5.symbol_info.return_value = SimpleNamespace(
            name="XAUUSD.m", visible=True, point=0.01, trade_tick_value=1.0, trade_tick_size=0.01,
            trade_contract_size=100.0, volume_min=0.01, volume_max=50.0,
            volume_step=0.01, filling_mode=2,  # bit IOC
        )
        resolution = connected_connector.resolve_symbol("XAUUSD", force=True)
        assert resolution.supported_filling_mode == mock_mt5.ORDER_FILLING_IOC

    def test_fok_selected_when_only_fok_supported(self, connected_connector, mock_mt5):
        mock_mt5.symbol_info.return_value = SimpleNamespace(
            name="XAUUSD.m", visible=True, point=0.01, trade_tick_value=1.0, trade_tick_size=0.01,
            trade_contract_size=100.0, volume_min=0.01, volume_max=50.0,
            volume_step=0.01, filling_mode=1,  # bit FOK saja
        )
        resolution = connected_connector.resolve_symbol("XAUUSD", force=True)
        assert resolution.supported_filling_mode == mock_mt5.ORDER_FILLING_FOK

    def test_fallback_to_return_when_no_bits_set(self, connected_connector, mock_mt5):
        mock_mt5.symbol_info.return_value = SimpleNamespace(
            name="XAUUSD.m", visible=True, point=0.01, trade_tick_value=1.0, trade_tick_size=0.01,
            trade_contract_size=100.0, volume_min=0.01, volume_max=50.0,
            volume_step=0.01, filling_mode=0,  # tidak ada bit
        )
        resolution = connected_connector.resolve_symbol("XAUUSD", force=True)
        assert resolution.supported_filling_mode == mock_mt5.ORDER_FILLING_RETURN


class TestFetchOHLCV:
    def test_fetch_returns_candles_in_order(self, connected_connector, mock_mt5):
        mock_mt5.copy_rates_from_pos.return_value = make_synthetic_rates(10)
        candles = connected_connector.fetch_ohlcv("XAUUSD", "M15", count=10)
        assert len(candles) == 10
        assert candles[0].time < candles[-1].time  # kronologis

    def test_fetch_invalid_timeframe_raises(self, connected_connector):
        with pytest.raises(DataFetchError):
            connected_connector.fetch_ohlcv("XAUUSD", "M99", count=10)

    def test_fetch_empty_result_raises(self, connected_connector, mock_mt5):
        mock_mt5.copy_rates_from_pos.return_value = None
        with pytest.raises(DataFetchError):
            connected_connector.fetch_ohlcv("XAUUSD", "M15", count=10)


class TestCurrentTick:
    def test_get_current_tick_success(self, connected_connector, mock_mt5):
        tick = connected_connector.get_current_tick("XAUUSD")
        assert tick.bid == 2400.0
        assert tick.ask == 2400.2

    def test_get_current_tick_failure_raises(self, connected_connector, mock_mt5):
        mock_mt5.symbol_info_tick.return_value = None
        with pytest.raises(DataFetchError):
            connected_connector.get_current_tick("XAUUSD")