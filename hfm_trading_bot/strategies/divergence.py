"""
strategies/divergence.py
========================
Strategi RSI & MACD Divergence.

Logika Strategi:
    1. Menghitung RSI (14 period) dan MACD (12, 26, 9) pada serangkaian candle.
    2. Mendeteksi Pivot Low dan Pivot High pada harga serta nilai indikator di titik pivot tersebut.
    3. Regular Bullish Divergence (Reversal BUY):
       - Harga membuat Lower Low (LL).
       - RSI atau MACD Histogram membuat Higher Low (HL).
       - Konfirmasi reversal oversold -> Sinyal BUY (Confidence: 85%).
    4. Regular Bearish Divergence (Reversal SELL):
       - Harga membuat Higher High (HH).
       - RSI atau MACD Histogram membuat Lower High (LH).
       - Konfirmasi reversal overbought -> Sinyal SELL (Confidence: 85%).
    5. Hidden Divergence (Trend Continuation):
       - Hidden Bullish (Price HL tapi RSI LL) -> Sinyal BUY (Confidence: 75%).
       - Hidden Bearish (Price LH tapi RSI HH) -> Sinyal SELL (Confidence: 75%).
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class DivergenceStrategy:
    """Strategi RSI & MACD Multi-Indicator Divergence."""

    name = "DIVERGENCE"

    def __init__(self, rsi_period: int = 14, min_candles: int = 35):
        self.rsi_period = rsi_period
        self.min_candles = min_candles

    def _compute_rsi_series(self, closes: List[float], period: int = 14) -> List[float]:
        if len(closes) < period + 1:
            return [50.0] * len(closes)

        deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
        gains = [max(0.0, d) for d in deltas]
        losses = [max(0.0, -d) for d in deltas]

        avg_gain = sum(gains[:period]) / period
        avg_loss = sum(losses[:period]) / period

        rsi_series = [50.0] * period
        first_rs = avg_gain / avg_loss if avg_loss > 0 else 100.0
        first_rsi = 100.0 - (100.0 / (1.0 + first_rs))
        rsi_series.append(first_rsi)

        for i in range(period, len(deltas)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
            rs = avg_gain / avg_loss if avg_loss > 0 else 100.0
            rsi = 100.0 - (100.0 / (1.0 + rs))
            rsi_series.append(rsi)

        return rsi_series

    def _compute_macd_hist(self, closes: List[float]) -> List[float]:
        # EMA helper
        def calc_ema(data: List[float], span: int) -> List[float]:
            alpha = 2.0 / (span + 1.0)
            ema = [data[0]]
            for val in data[1:]:
                ema.append(alpha * val + (1.0 - alpha) * ema[-1])
            return ema

        if len(closes) < 35:
            return [0.0] * len(closes)

        ema12 = calc_ema(closes, 12)
        ema26 = calc_ema(closes, 26)
        macd_line = [e12 - e26 for e12, e26 in zip(ema12, ema26)]
        signal_line = calc_ema(macd_line, 9)
        hist = [m - s for m, s in zip(macd_line, signal_line)]
        return hist

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        closes = [c.close for c in candles]
        lows = [c.low for c in candles]
        highs = [c.high for c in candles]

        rsi_series = self._compute_rsi_series(closes, self.rsi_period)
        macd_hist = self._compute_macd_hist(closes)

        # Cari pivot swing low & swing high dengan margin window w yang aman
        w = 2
        n = len(candles)
        pivot_lows: List[Tuple[int, float, float, float]] = []  # (index, price_low, rsi, macd_hist)
        pivot_highs: List[Tuple[int, float, float, float]] = []  # (index, price_high, rsi, macd_hist)

        for i in range(w, n - w):
            # Swing Low
            if all(lows[j] >= lows[i] for j in range(i - w, i + w + 1) if j != i):
                pivot_lows.append((i, lows[i], rsi_series[i], macd_hist[i]))
            # Swing High
            if all(highs[j] <= highs[i] for j in range(i - w, i + w + 1) if j != i):
                pivot_highs.append((i, highs[i], rsi_series[i], macd_hist[i]))

        current_rsi = rsi_series[-1]
        atr = simple_atr(candles, 14)

        # ------------------------------------------------------------- #
        # 1. Deteksi Regular Bullish Divergence (Reversal BUY)
        # ------------------------------------------------------------- #
        if len(pivot_lows) >= 2:
            p2_idx, p2_price, p2_rsi, p2_macd = pivot_lows[-1]
            p1_idx, p1_price, p1_rsi, p1_macd = pivot_lows[-2]

            # Price Lower Low, but RSI Higher Low OR MACD Hist Higher Low
            if p2_idx >= n - 10:  # Pivot terbaru harus dalam 10 candle terakhir
                if p2_price < p1_price and (p2_rsi > p1_rsi or p2_macd > p1_macd) and p2_rsi < 45.0:
                    return StrategySignal(
                        strategy_name=self.name,
                        direction=TradeDirection.BUY,
                        reason=(
                            f"Regular Bullish Divergence: Harga Lower Low ({p2_price:.2f} < {p1_price:.2f}) "
                            f"tapi RSI/MACD Higher Low (RSI {p2_rsi:.1f} > {p1_rsi:.1f})"
                        ),
                        confidence=0.86,
                        metadata={
                            "type": "REGULAR_BULLISH",
                            "p1_price": p1_price, "p2_price": p2_price,
                            "p1_rsi": p1_rsi, "p2_rsi": p2_rsi,
                            "current_rsi": current_rsi,
                        },
                    )

        # ------------------------------------------------------------- #
        # 2. Deteksi Regular Bearish Divergence (Reversal SELL)
        # ------------------------------------------------------------- #
        if len(pivot_highs) >= 2:
            p2_idx, p2_price, p2_rsi, p2_macd = pivot_highs[-1]
            p1_idx, p1_price, p1_rsi, p1_macd = pivot_highs[-2]

            # Price Higher High, but RSI Lower High OR MACD Hist Lower High
            if p2_idx >= n - 10:
                if p2_price > p1_price and (p2_rsi < p1_rsi or p2_macd < p1_macd) and p2_rsi > 55.0:
                    return StrategySignal(
                        strategy_name=self.name,
                        direction=TradeDirection.SELL,
                        reason=(
                            f"Regular Bearish Divergence: Harga Higher High ({p2_price:.2f} > {p1_price:.2f}) "
                            f"tapi RSI/MACD Lower High (RSI {p2_rsi:.1f} < {p1_rsi:.1f})"
                        ),
                        confidence=0.86,
                        metadata={
                            "type": "REGULAR_BEARISH",
                            "p1_price": p1_price, "p2_price": p2_price,
                            "p1_rsi": p1_rsi, "p2_rsi": p2_rsi,
                            "current_rsi": current_rsi,
                        },
                    )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Tidak ada Divergence aktif (RSI={current_rsi:.1f}, Pivot Lows={len(pivot_lows)}, Pivot Highs={len(pivot_highs)})",
            metadata={"current_rsi": current_rsi, "atr": atr},
        )
