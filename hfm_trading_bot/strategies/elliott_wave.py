"""
strategies/elliott_wave.py
==========================
Strategi Elliott Wave Method (ELMethod) + Fibonacci Retracement / Extension.

Cara kerja:
    1. Identifikasi struktur gelombang fraktal (Pivots/ZigZag):
       - Gelombang Motif (Impulsive 1-2-3-4-5)
       - Gelombang Korektif (Corrective A-B-C)
    2. Validasi Aturan Elliott Wave & Fibonacci:
       - Wave 2 tidak boleh tembus di bawah titik awal Wave 1.
       - Retracement Wave 2 biasanya di level 50.0% - 61.8% - 78.6% Fib dari Wave 1.
       - Wave 3 adalah gelombang impuls terpanjang (sering 1.618 Fib extension Wave 1).
       - Wave 4 tidak boleh overlap masuk ke teritori harga Wave 1.
       - Retracement Wave 4 biasanya 38.2% - 50.0% Fib dari Wave 3.
    3. Trigger Sinyal:
       - Entry BUY saat Wave 2 selesai (pantul di 50-61.8% Fib) atau Wave 4 selesai -> tangkap Wave 3 / Wave 5.
       - Entry SELL saat Bearish Wave 2 selesai atau Bearish Wave 4 selesai -> tangkap Bearish Wave 3 / Wave 5.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


logger = logging.getLogger("strategy_elliott_wave")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


@dataclass
class PivotPoint:
    index: int
    price: float
    pivot_type: str  # "HIGH" | "LOW"


class ElliottWaveStrategy:
    """Strategi Elliott Wave (ELMethod) dengan validasi Fibonacci."""

    name = "ELLIOTT_WAVE"

    def __init__(self, pivot_depth: int = 4):
        self.pivot_depth = pivot_depth

    # ------------------------------------------------------------------ #
    def _extract_pivots(self, candles: List[Candle]) -> List[PivotPoint]:
        depth = self.pivot_depth
        pivots: List[PivotPoint] = []
        highs = [c.high for c in candles]
        lows = [c.low for c in candles]

        for i in range(depth, len(candles) - depth):
            if highs[i] > max(highs[i - depth:i] + highs[i + 1:i + 1 + depth]):
                pivots.append(PivotPoint(index=i, price=highs[i], pivot_type="HIGH"))
            elif lows[i] < min(lows[i - depth:i] + lows[i + 1:i + 1 + depth]):
                pivots.append(PivotPoint(index=i, price=lows[i], pivot_type="LOW"))

        # Filter agar pivot bergantian HIGH dan LOW
        if not pivots:
            return []

        filtered = [pivots[0]]
        for p in pivots[1:]:
            if p.pivot_type != filtered[-1].pivot_type:
                filtered.append(p)
            else:
                # Ambil yang lebih ekstrem kalau tipe sama
                if p.pivot_type == "HIGH" and p.price > filtered[-1].price:
                    filtered[-1] = p
                elif p.pivot_type == "LOW" and p.price < filtered[-1].price:
                    filtered[-1] = p

        return filtered

    # ------------------------------------------------------------------ #
    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        min_needed = 35
        if len(candles) < min_needed:
            return StrategySignal(self.name, None, f"Data kurang (butuh minimal {min_needed} candle)")

        atr = simple_atr(candles)
        if atr <= 0:
            return StrategySignal(self.name, None, "ATR terlalu kecil/nol")

        pivots = self._extract_pivots(candles[:-1])
        if len(pivots) < 4:
            return StrategySignal(self.name, None, f"Struktur gelombang belum cukup ({len(pivots)} pivot terdeteksi)")

        last = candles[-1]
        is_bullish_candle = last.close > last.open
        is_bearish_candle = last.close < last.open

        # Ambil 4 pivot terakhir: p0 (titik 0), p1 (ujung Wave 1), p2 (ujung Wave 2), p3 (ujung Wave 3)
        p0, p1, p2, p3 = pivots[-4:]

        # Skenario 1: Bullish Setup - Wave 1 naik, Wave 2 retrace, Wave 3 naik kencang, Wave 4 retrace sekarang
        if p0.pivot_type == "LOW" and p1.pivot_type == "HIGH" and p2.pivot_type == "LOW" and p3.pivot_type == "HIGH":
            # Validasi Wave 1 & 2
            w1_len = p1.price - p0.price
            w2_retrace = (p1.price - p2.price) / w1_len if w1_len > 0 else 0
            w3_len = p3.price - p2.price

            # Bullish Wave 4 Pullback Entry (Menuju Wave 5)
            if w3_len > w1_len and 0.38 <= w2_retrace <= 0.88:
                # Cek apakah candle terakhir retrace Wave 3 sekitar 38.2% - 50% dan membentuk reversal
                current_retrace = (p3.price - last.low) / w3_len if w3_len > 0 else 0
                if 0.30 <= current_retrace <= 0.65 and last.low > p1.price and is_bullish_candle:
                    return StrategySignal(
                        self.name,
                        TradeDirection.BUY,
                        f"Elliott Wave 4 bullish pullback selesai ({current_retrace * 100:.1f}% Fib Wave 3) -> Wave 5 impulse target",
                        confidence=0.78,
                        metadata={"wave_pattern": "BULLISH_WAVE_4_PULLBACK", "fib_retrace": current_retrace},
                    )

        # Skenario 2: Bullish Wave 2 Pullback Entry (Menuju Wave 3 yang masif)
        p_start, p_top, p_bot = pivots[-3:]
        if p_start.pivot_type == "LOW" and p_top.pivot_type == "HIGH" and p_bot.pivot_type == "LOW":
            w1_len = p_top.price - p_start.price
            if w1_len > 0:
                retrace_pct = (p_top.price - last.low) / w1_len
                # Golden pocket 50% - 61.8% - 78.6%
                if 0.45 <= retrace_pct <= 0.80 and last.low > p_start.price and is_bullish_candle:
                    return StrategySignal(
                        self.name,
                        TradeDirection.BUY,
                        f"Elliott Wave 2 bullish pullback di golden ratio ({retrace_pct * 100:.1f}% Fib) -> Wave 3 breakout target",
                        confidence=0.82,
                        metadata={"wave_pattern": "BULLISH_WAVE_2_GOLDEN_POCKET", "fib_retrace": retrace_pct},
                    )

        # Skenario 3: Bearish Wave 2 Pullback Entry (Menuju Bearish Wave 3)
        if p_start.pivot_type == "HIGH" and p_top.pivot_type == "LOW" and p_bot.pivot_type == "HIGH":
            w1_len = p_start.price - p_top.price
            if w1_len > 0:
                retrace_pct = (last.high - p_top.price) / w1_len
                if 0.45 <= retrace_pct <= 0.80 and last.high < p_start.price and is_bearish_candle:
                    return StrategySignal(
                        self.name,
                        TradeDirection.SELL,
                        f"Elliott Wave 2 bearish pullback di golden ratio ({retrace_pct * 100:.1f}% Fib) -> Bearish Wave 3 target",
                        confidence=0.82,
                        metadata={"wave_pattern": "BEARISH_WAVE_2_GOLDEN_POCKET", "fib_retrace": retrace_pct},
                    )

        return StrategySignal(
            self.name,
            None,
            f"Struktur Elliott Wave belum membentuk konfirmasi Fib trigger ({len(pivots)} pivots)",
        )
