"""
strategies/market_structure.py
==============================
Strategi BOS / CHoCH (Market Structure Shift & Trend Continuation).

Logika Strategi:
    1. Mengidentifikasi Pivot Swings (Swing Highs & Swing Lows) menggunakan algoritma fractal.
    2. Melacak struktur tren market:
       - Uptrend: Rangkaian Higher Highs (HH) dan Higher Lows (HL).
       - Downtrend: Rangkaian Lower Lows (LL) dan Lower Highs (LH).
    3. CHoCH (Change of Character / Pembalikan Arah Tren):
       - Bullish CHoCH: Di kondisi Downtrend (atau setelah LL), candle close break di atas Lower High (LH) terakhir -> Sinyal BUY (Reversal).
       - Bearish CHoCH: Di kondisi Uptrend (atau setelah HH), candle close break di bawah Higher Low (HL) terakhir -> Sinyal SELL (Reversal).
    4. BOS (Break of Structure / Kelanjutan Tren):
       - Bullish BOS: Di kondisi Uptrend, candle close break di atas Higher High (HH) sebelumnya -> Sinyal BUY (Continuation).
       - Bearish BOS: Di kondisi Downtrend, candle close break di bawah Lower Low (LL) sebelumnya -> Sinyal SELL (Continuation).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


@dataclass
class PivotPoint:
    index: int
    price: float
    time: int
    is_high: bool


class MarketStructureStrategy:
    """Strategi Break of Structure (BOS) dan Change of Character (CHoCH)."""

    name = "BOS_CHOCH"

    def __init__(self, swing_window: int = 3, min_candles: int = 30):
        self.swing_window = swing_window
        self.min_candles = min_candles

    def _find_pivots(self, candles: List[Candle]) -> List[PivotPoint]:
        pivots: List[PivotPoint] = []
        n = len(candles)
        w = self.swing_window

        for i in range(w, n - w):
            c = candles[i]
            # Cek Swing High
            is_high = True
            for j in range(i - w, i + w + 1):
                if j != i and candles[j].high >= c.high:
                    is_high = False
                    break
            if is_high:
                pivots.append(PivotPoint(index=i, price=c.high, time=c.time, is_high=True))

            # Cek Swing Low
            is_low = True
            for j in range(i - w, i + w + 1):
                if j != i and candles[j].low <= c.low:
                    is_low = False
                    break
            if is_low:
                pivots.append(PivotPoint(index=i, price=c.low, time=c.time, is_high=False))

        pivots.sort(key=lambda p: p.index)
        return pivots

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        pivots = self._find_pivots(candles)
        if len(pivots) < 4:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Pivot tidak cukup ({len(pivots)} pivot ditemukan, butuh >= 4)",
            )

        high_pivots = [p for p in pivots if p.is_high]
        low_pivots = [p for p in pivots if not p.is_high]

        if len(high_pivots) < 2 or len(low_pivots) < 2:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason="Pivot High / Low belum cukup untuk analisa struktur",
            )

        last_candle = candles[-1]
        prev_candle = candles[-2] if len(candles) >= 2 else candles[-1]
        current_close = last_candle.close

        last_high = high_pivots[-1]
        prev_high = high_pivots[-2]
        last_low = low_pivots[-1]
        prev_low = low_pivots[-2]

        atr = simple_atr(candles, period=14)

        # 1. Deteksi CHoCH (Change of Character - Reversal)
        is_prior_downtrend = last_high.price < prev_high.price and last_low.price <= prev_low.price
        if is_prior_downtrend and current_close > last_high.price and prev_candle.close <= last_high.price:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=f"Bullish CHoCH (Market Structure Shift): Close {current_close:.2f} tembus di atas LH {last_high.price:.2f}",
                confidence=0.88,
                metadata={
                    "pattern": "BULLISH_CHOCH",
                    "break_level": last_high.price,
                    "prior_trend": "downtrend",
                    "atr": atr,
                },
            )

        is_prior_uptrend = last_high.price >= prev_high.price and last_low.price > prev_low.price
        if is_prior_uptrend and current_close < last_low.price and prev_candle.close >= last_low.price:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=f"Bearish CHoCH (Market Structure Shift): Close {current_close:.2f} tembus di bawah HL {last_low.price:.2f}",
                confidence=0.88,
                metadata={
                    "pattern": "BEARISH_CHOCH",
                    "break_level": last_low.price,
                    "prior_trend": "uptrend",
                    "atr": atr,
                },
            )

        # 2. Deteksi BOS (Break of Structure - Trend Continuation)
        if is_prior_uptrend and current_close > last_high.price and prev_candle.close <= last_high.price:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=f"Bullish BOS (Trend Continuation): Close {current_close:.2f} tembus di atas HH {last_high.price:.2f}",
                confidence=0.78,
                metadata={
                    "pattern": "BULLISH_BOS",
                    "break_level": last_high.price,
                    "prior_trend": "uptrend",
                    "atr": atr,
                },
            )

        if is_prior_downtrend and current_close < last_low.price and prev_candle.close >= last_low.price:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=f"Bearish BOS (Trend Continuation): Close {current_close:.2f} tembus di bawah LL {last_low.price:.2f}",
                confidence=0.78,
                metadata={
                    "pattern": "BEARISH_BOS",
                    "break_level": last_low.price,
                    "prior_trend": "downtrend",
                    "atr": atr,
                },
            )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Tidak ada BOS / CHoCH valid (Struktur: H={last_high.price:.2f}, L={last_low.price:.2f}, Close={current_close:.2f})",
            metadata={"pivots_count": len(pivots), "atr": atr},
        )
