"""Local ONNX AI inference + scale-invariant feature builder (shared contract with Colab GPU notebook).

Supports both:
- Deep Sequence ONNX models (PyTorch TCN/BiGRU/Attention: shape [1, seq_len, F])
- Tabular ONNX models (XGBoost GPU / LightGBM: shape [1, F])
- Legacy 6-feature xauusd_m15.onnx (fallback if no Colab .meta.json is present)
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import market
from .config import ROOT

MODELS_DIR = ROOT.parent / "ai_engine" / "models"
CLASS_LABELS = ("SELL", "HOLD", "BUY")

# 28 strictly causal, scale-invariant features (identical to Colab training notebook)
COLAB_FEATURE_COLS: tuple[str, ...] = (
    "ret_1", "ret_3", "ret_5", "ret_10", "ret_20",
    "ema9_dist", "ema21_dist", "ema50_dist", "ema200_dist",
    "ema9_21_spread", "ema21_50_spread", "ema50_200_spread",
    "rsi_14", "rsi_7", "rsi_slope",
    "macd_hist_norm", "macd_slope",
    "atr_pct", "atr_ratio_50",
    "bb_pct_b", "bb_width",
    "body_atr", "upper_wick_atr", "lower_wick_atr", "range_atr",
    "vol_zscore", "hour_sin", "hour_cos",
)


def compute_colab_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute the 28 stationary features strictly causally from OHLCV DataFrame."""
    o = df["open"].astype(float)
    h = df["high"].astype(float)
    l = df["low"].astype(float)
    c = df["close"].astype(float)
    v = df["volume"].astype(float) if "volume" in df.columns else pd.Series(0.0, index=df.index)

    atr14 = market.atr(df, 14).replace(0.0, np.nan)
    ema9 = market.ema(c, 9)
    ema21 = market.ema(c, 21)
    ema50 = market.ema(c, 50)
    ema200 = market.ema(c, 200)
    rsi14 = market.rsi(c, 14)
    rsi7 = market.rsi(c, 7)
    _, _, macd_h = market.macd(c)

    mid20 = market.sma(c, 20)
    sd20 = c.rolling(20, min_periods=20).std().replace(0.0, np.nan)
    atr50 = atr14.rolling(50, min_periods=20).mean().replace(0.0, np.nan)

    v_mean = v.rolling(20, min_periods=10).mean()
    v_std = v.rolling(20, min_periods=10).std().replace(0.0, np.nan)
    vol_z = ((v - v_mean) / v_std).fillna(0.0).clip(-5.0, 5.0)

    if isinstance(df.index, pd.DatetimeIndex):
        hours = df.index.hour + df.index.minute / 60.0
    else:
        hours = pd.Series(0.0, index=df.index)

    out = pd.DataFrame(index=df.index)
    out["ret_1"] = c.pct_change(1) * 100.0
    out["ret_3"] = c.pct_change(3) * 100.0
    out["ret_5"] = c.pct_change(5) * 100.0
    out["ret_10"] = c.pct_change(10) * 100.0
    out["ret_20"] = c.pct_change(20) * 100.0

    out["ema9_dist"] = (c - ema9) / atr14
    out["ema21_dist"] = (c - ema21) / atr14
    out["ema50_dist"] = (c - ema50) / atr14
    out["ema200_dist"] = (c - ema200) / atr14
    out["ema9_21_spread"] = (ema9 - ema21) / atr14
    out["ema21_50_spread"] = (ema21 - ema50) / atr14
    out["ema50_200_spread"] = (ema50 - ema200) / atr14

    out["rsi_14"] = (rsi14 - 50.0) / 50.0
    out["rsi_7"] = (rsi7 - 50.0) / 50.0
    out["rsi_slope"] = (rsi14 - rsi14.shift(3)) / 50.0

    out["macd_hist_norm"] = macd_h / atr14
    out["macd_slope"] = (macd_h - macd_h.shift(2)) / atr14

    out["atr_pct"] = (atr14 / c) * 100.0
    out["atr_ratio_50"] = atr14 / atr50

    out["bb_pct_b"] = (c - (mid20 - 2.0 * sd20)) / (4.0 * sd20)
    out["bb_width"] = (4.0 * sd20) / mid20 * 100.0

    out["body_atr"] = (c - o) / atr14
    out["upper_wick_atr"] = (h - np.maximum(o, c)) / atr14
    out["lower_wick_atr"] = (np.minimum(o, c) - l) / atr14
    out["range_atr"] = (h - l) / atr14

    out["vol_zscore"] = vol_z
    out["hour_sin"] = np.sin(2.0 * math.pi * hours / 24.0)
    out["hour_cos"] = np.cos(2.0 * math.pi * hours / 24.0)

    return out[list(COLAB_FEATURE_COLS)].replace([np.inf, -np.inf], np.nan)


def list_onnx_models() -> list[dict[str, Any]]:
    """List available .onnx models in ai_engine/models/ with optional Colab metadata."""
    if not MODELS_DIR.exists():
        return []
    models = []
    for p in sorted(MODELS_DIR.glob("*.onnx")):
        meta_path = p.with_suffix(".meta.json")
        meta = {}
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        models.append({
            "name": p.name,
            "path": str(p),
            "arch": meta.get("arch", "legacy_xgb_6f"),
            "symbol": meta.get("symbol", p.stem.split("_")[0].upper()),
            "timeframe": meta.get("timeframe", (p.stem.split("_")[1].upper() if "_" in p.stem else "M15")),
            "seq_len": int(meta.get("seq_len", 1)),
            "trained_at": meta.get("trained_at"),
            "oos_metrics": meta.get("oos_metrics"),
            "has_meta": bool(meta),
        })
    return models


def find_best_model(ticker: str, timeframe: str) -> Path | None:
    """Resolve the best matching .onnx file in ai_engine/models/ for (ticker, timeframe)."""
    if not MODELS_DIR.exists():
        return None
    sym = ticker.lower().lstrip("#")
    tf = timeframe.lower()
    candidates = [
        MODELS_DIR / f"{sym}_{tf}_colab.onnx",
        MODELS_DIR / f"{sym}_{tf}.onnx",
        MODELS_DIR / f"{sym}_colab.onnx",
        MODELS_DIR / f"{sym}_m15.onnx",
    ]
    for c in candidates:
        if c.exists():
            return c
    all_onnx = sorted(MODELS_DIR.glob("*.onnx"))
    return all_onnx[0] if all_onnx else None


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - np.max(x))
    return e / np.sum(e)


def _extract_probs(raw_outputs: list[Any]) -> np.ndarray:
    """Handle both PyTorch logits [1,3] and skl2onnx/onnxmltools probability outputs."""
    if len(raw_outputs) >= 2:
        p = raw_outputs[1]
        if isinstance(p, list) and p and isinstance(p[0], dict):
            return np.array([float(p[0].get(i, 0.0)) for i in range(3)], dtype=np.float32)
        arr = np.asarray(p, dtype=np.float32).reshape(-1)
        if arr.size == 3:
            return arr
    arr = np.asarray(raw_outputs[0], dtype=np.float32).reshape(-1)
    if arr.size == 3:
        if np.all(arr >= 0) and abs(float(np.sum(arr)) - 1.0) < 1e-2:
            return arr
        return _softmax(arr)
    # Single integer class fallback
    idx = int(arr[0]) if arr.size >= 1 else 1
    out = np.zeros(3, dtype=np.float32)
    out[min(max(idx, 0), 2)] = 1.0
    return out


def predict_onnx(df: pd.DataFrame, ticker: str, timeframe: str = "M5") -> dict[str, Any]:
    """Run local ONNX inference on live OHLCV bars and return probabilities + signal."""
    model_path = find_best_model(ticker, timeframe)
    if model_path is None:
        raise RuntimeError(f"Tidak ada model .onnx di {MODELS_DIR}. Jalankan notebook Google Colab lalu simpan hasilnya ke folder tersebut.")

    try:
        import onnxruntime as ort
    except ImportError as e:
        raise RuntimeError("onnxruntime belum terinstall di Python ini (pip install onnxruntime).") from e

    meta_path = model_path.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    sess = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    inp_name = inp.name

    if meta and meta.get("feature_cols"):
        feat_df = compute_colab_features(df).dropna()
        cols = list(meta["feature_cols"])
        seq_len = int(meta.get("seq_len", 1))
        if len(feat_df) < seq_len:
            raise RuntimeError(f"Bar tidak cukup untuk sequence length {seq_len} (tersedia {len(feat_df)}).")
        X = feat_df[cols].tail(seq_len).to_numpy(dtype=np.float32)
        mean = meta.get("scaler_mean")
        std = meta.get("scaler_std")
        if mean is not None and std is not None:
            m_arr = np.asarray(mean, dtype=np.float32)
            s_arr = np.where(np.asarray(std, dtype=np.float32) == 0, 1.0, np.asarray(std, dtype=np.float32))
            X = np.clip((X - m_arr) / s_arr, -8.0, 8.0)
        tensor = X.reshape(1, seq_len, len(cols)) if seq_len > 1 else X[-1:].reshape(1, len(cols))
    else:
        # Backward-compatible legacy 6-feature xauusd_m15.onnx: (ema_fast, ema_slow, ema_trend, rsi, atr, close)
        c = df["close"].astype(float)
        vec = np.array([[
            float(market.ema(c, 9).iloc[-1]),
            float(market.ema(c, 21).iloc[-1]),
            float(market.ema(c, 200).iloc[-1]),
            float(market.rsi(c, 14).iloc[-1]),
            float(market.atr(df, 14).iloc[-1]),
            float(c.iloc[-1]),
        ]], dtype=np.float32)
        tensor = vec

    probs = _extract_probs(sess.run(None, {inp_name: tensor}))
    labels = tuple(meta.get("class_labels") or CLASS_LABELS)
    best_idx = int(np.argmax(probs))
    raw_action = labels[best_idx]
    confidence = float(probs[best_idx])
    min_conf = float(meta.get("min_confidence", 0.55))
    final_action = raw_action if confidence >= min_conf else "HOLD"

    return {
        "model_file": model_path.name,
        "arch": meta.get("arch", "legacy_xgb_6f"),
        "trained_at": meta.get("trained_at", "legacy"),
        "oos_metrics": meta.get("oos_metrics"),
        "raw_action": raw_action,
        "action": final_action,
        "confidence": round(confidence, 4),
        "min_confidence": min_conf,
        "tp_atr_mult": float(meta.get("tp_atr_mult", 3.0)),
        "sl_atr_mult": float(meta.get("sl_atr_mult", 1.0)),
        "probs": {labels[i]: round(float(probs[i]), 4) for i in range(len(labels))},
    }


def run_desk_local_onnx(ticker: str, day: str, snap: dict, df: pd.DataFrame, timeframe: str = "M5") -> dict:
    """Wrap Local ONNX prediction into the 5-stage TradingAgents response contract."""
    pred = predict_onnx(df, ticker, timeframe)
    action = pred["action"]
    conf_pct = round(pred["confidence"] * 100.0, 1)
    p_buy = round(pred["probs"].get("BUY", 0.0) * 100.0, 1)
    p_hold = round(pred["probs"].get("HOLD", 0.0) * 100.0, 1)
    p_sell = round(pred["probs"].get("SELL", 0.0) * 100.0, 1)

    close = snap.get("close") or 0.0
    atr = snap.get("atr14") or 0.0
    sl_m = pred.get("sl_atr_mult", 1.0)
    tp_m = pred.get("tp_atr_mult", 3.0)
    if action == "BUY" and atr > 0:
        sl = round(close - sl_m * atr, 4)
        tp = round(close + tp_m * atr, 4)
    elif action == "SELL" and atr > 0:
        sl = round(close + sl_m * atr, 4)
        tp = round(close - tp_m * atr, 4)
    else:
        sl, tp = None, None

    rating = "Strong Buy" if (action == "BUY" and conf_pct >= 70) else (
        "Buy" if action == "BUY" else ("Strong Sell" if (action == "SELL" and conf_pct >= 70) else (
            "Sell" if action == "SELL" else "Hold"
        ))
    )
    sent_score = round(5.0 + (p_buy - p_sell) / 20.0, 1)
    sent_band = "Bullish" if sent_score >= 6.0 else ("Bearish" if sent_score <= 4.0 else "Neutral")

    risk_flags = []
    risk_verdict = "approve"
    if pred["confidence"] < pred["min_confidence"]:
        risk_flags.append(f"confidence_below_{int(pred['min_confidence']*100)}pct")
    if (snap.get("atr_pct") or 0) > 2.5:
        risk_flags.append("high_volatility_atr")
    if action == "SELL":
        # Guarded executor is currently long-only MVP; flag clearly without hiding model's SELL view
        risk_flags.append("sell_signal_manual_or_short_needed")

    oos = pred.get("oos_metrics") or {}
    oos_str = (
        f" | OOS Walk-Forward Acc={oos.get('oos_acc', '-')}, F1={oos.get('oos_f1', '-')}, "
        f"ProfitFactor={oos.get('oos_pf', '-')}"
        if oos else ""
    )

    summary = (
        f"[Local Colab ONNX: {pred['model_file']} ({pred['arch']})] "
        f"Prediksi {action} untuk {ticker} ({timeframe}) dengan confidence {conf_pct}% "
        f"(BUY {p_buy}% | HOLD {p_hold}% | SELL {p_sell}%){oos_str}."
    )

    return {
        "action": action,
        "trader_action": pred["raw_action"],
        "risk_verdict": risk_verdict,
        "risk_flags": risk_flags,
        "local_onnx": pred,
        "reports": {
            "technical": {
                "stance": "bullish" if action == "BUY" else ("bearish" if action == "SELL" else "neutral"),
                "key_points": [
                    f"Model lokal: {pred['model_file']} (arsitektur: {pred['arch']}, trained: {pred['trained_at']})",
                    f"Probabilitas kelas: BUY {p_buy}%, HOLD {p_hold}%, SELL {p_sell}% (threshold {int(pred['min_confidence']*100)}%)",
                    f"Live HFM {timeframe}: Close={close}, RSI(14)={snap.get('rsi14')}, ATR(14)={atr}, MACD Hist={snap.get('macd_hist')}",
                ],
                "risks": [
                    "Model belajar dari pola historis; performa bisa turun saat berita makro besar (NFP/CPI/FOMC).",
                    "Lakukan retrain berkala di Google Colab jika regime volatilitas HFM berubah.",
                ],
            },
            "news": {
                "key_points": [
                    "Mode Local ONNX berjalan 100% lokal (0 API call, latensi < 5ms) menggunakan fitur harga & volatilitas HFM.",
                ],
            },
        },
        "sentiment": {"overall_score": sent_score, "overall_band": sent_band},
        "bull_summary": f"Probabilitas BUY dari model terlatih Colab sebesar {p_buy}% berdasarkan 28 fitur stasioner & struktur candle {timeframe}.",
        "bear_summary": f"Probabilitas SELL dari model terlatih Colab sebesar {p_sell}% (HOLD {p_hold}%). Waspadai invalidasi jika confidence turun di bawah {int(pred['min_confidence']*100)}%.",
        "debate_summary": summary,
        "trader_proposal": {
            "action": action,
            "entry_price": close,
            "stop_loss": sl,
            "take_profit": tp,
            "rationale": summary,
        },
        "risk_debate": {
            "aggressive": f"Model terlatih memberikan {pred['raw_action']} ({conf_pct}%). Asymmetric R:R {sl_m:.1f}x ATR SL / {tp_m:.1f}x ATR TP (cut loss cepat, biarkan profit lari).",
            "neutral": f"Threshold confidence minimum aktif di {int(pred['min_confidence']*100)}%. Di bawah itu otomatis HOLD.",
        },
        "risk_notes": f"Verdict: {risk_verdict}. Flags: {', '.join(risk_flags) if risk_flags else 'none'}.",
        "portfolio_decision": {
            "rating": rating,
            "executive_summary": summary,
        },
    }
