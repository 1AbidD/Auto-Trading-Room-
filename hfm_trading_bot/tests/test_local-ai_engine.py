"""
tests/test_local_ai_engine.py
================================
Test suite untuk ai_engine/local_ai_engine.py -- ONNX inference, fallback
heuristik, dan LLM confirmation (fail-open behavior).
"""

from __future__ import annotations

import json as json_module
from unittest.mock import MagicMock

import numpy as np
import pytest

from ai_engine.local_ai_engine import (
    AIEngineConfig,
    LocalAIEngine,
    OllamaClient,
    ONNXSignalModel,
)
from core.feature_engine import FeatureSnapshot
from core.main_loop import EmaCrossoverSignalProvider
from core.risk_manager import TradeDirection


def make_snapshot(**overrides) -> FeatureSnapshot:
    base = dict(
        time=1710000000, close=2400.0, ema_fast=2401.0, ema_slow=2398.0,
        ema_trend=2395.0, rsi=60.0, atr=3.5,
        ema_fast_above_slow=True, price_above_trend_ema=True,
    )
    base.update(overrides)
    return FeatureSnapshot(**base)


def make_mock_onnx_model(proba: list[float]) -> ONNXSignalModel:
    session = MagicMock()
    session.get_inputs.return_value = [MagicMock()]
    session.get_inputs.return_value[0].name = "float_input"
    label_pred = int(np.argmax(proba))
    session.run.return_value = [np.array([label_pred]), np.array([proba])]
    return ONNXSignalModel(model_path="/fake/model.onnx", session=session)


class TestFallbackBehavior:
    def test_no_model_falls_back(self):
        config = AIEngineConfig(onnx_model_path=None)
        engine = LocalAIEngine(config, fallback_provider=EmaCrossoverSignalProvider())
        assert not engine.is_model_loaded
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        assert "[FALLBACK HEURISTIK" in decision.reason

    def test_no_model_no_fallback_forces_hold(self):
        config = AIEngineConfig(onnx_model_path=None)
        engine = LocalAIEngine(config, fallback_provider=None)
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        assert decision.direction is None


class TestONNXInference:
    def test_high_confidence_buy_signal(self):
        model = make_mock_onnx_model([0.05, 0.15, 0.80])  # SELL, HOLD, BUY
        config = AIEngineConfig(min_confidence_threshold=0.55, use_llm_confirmation=False)
        engine = LocalAIEngine(config, onnx_model=model)
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        assert decision.direction == TradeDirection.BUY
        assert decision.confidence == pytest.approx(0.80)

    def test_high_confidence_sell_signal(self):
        model = make_mock_onnx_model([0.75, 0.15, 0.10])
        config = AIEngineConfig(min_confidence_threshold=0.55, use_llm_confirmation=False)
        engine = LocalAIEngine(config, onnx_model=model)
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        assert decision.direction == TradeDirection.SELL

    def test_low_confidence_holds(self):
        model = make_mock_onnx_model([0.30, 0.35, 0.35])  # BUY cuma 0.35, di bawah threshold
        config = AIEngineConfig(min_confidence_threshold=0.55)
        engine = LocalAIEngine(config, onnx_model=model)
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        assert decision.direction is None

    def test_hold_class_predicted_holds(self):
        model = make_mock_onnx_model([0.10, 0.80, 0.10])
        config = AIEngineConfig(min_confidence_threshold=0.55)
        engine = LocalAIEngine(config, onnx_model=model)
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        assert decision.direction is None


class TestLLMConfirmation:
    def test_llm_rejects_signal(self):
        model = make_mock_onnx_model([0.05, 0.15, 0.80])

        def fake_post_reject(url, json, timeout):
            resp = MagicMock()
            resp.raise_for_status.return_value = None
            resp.json.return_value = {
                "response": json_module.dumps({"confirm": False, "reasoning": "RSI ekstrem berlawanan"})
            }
            return resp

        ollama = OllamaClient(http_post=fake_post_reject)
        config = AIEngineConfig(min_confidence_threshold=0.55, use_llm_confirmation=True)
        engine = LocalAIEngine(config, onnx_model=model, ollama_client=ollama)
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        assert decision.direction is None
        assert "DITOLAK LLM" in decision.reason

    def test_llm_confirms_signal(self):
        model = make_mock_onnx_model([0.05, 0.15, 0.80])

        def fake_post_confirm(url, json, timeout):
            resp = MagicMock()
            resp.raise_for_status.return_value = None
            resp.json.return_value = {
                "response": json_module.dumps({"confirm": True, "reasoning": "Trend jelas mendukung"})
            }
            return resp

        ollama = OllamaClient(http_post=fake_post_confirm)
        config = AIEngineConfig(min_confidence_threshold=0.55, use_llm_confirmation=True)
        engine = LocalAIEngine(config, onnx_model=model, ollama_client=ollama)
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        assert decision.direction == TradeDirection.BUY

    def test_ollama_down_fails_open(self):
        model = make_mock_onnx_model([0.05, 0.15, 0.80])

        def fake_post_down(url, json, timeout):
            raise ConnectionError("Connection refused")

        ollama = OllamaClient(http_post=fake_post_down)
        config = AIEngineConfig(min_confidence_threshold=0.55, use_llm_confirmation=True)
        engine = LocalAIEngine(config, onnx_model=model, ollama_client=ollama)
        decision = engine.generate_signal(make_snapshot(), "XAUUSD")
        # Fail-open: tetap pakai sinyal ML walau LLM down
        assert decision.direction == TradeDirection.BUY
        assert "SKIPPED" in decision.reason