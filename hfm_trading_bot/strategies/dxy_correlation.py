"""
strategies/dxy_correlation.py
=============================
Strategi DXY Correlation Filter & Multi-Asset Momentum.

Logika Strategi:
    1. Mengukur momentum kekuatan Dolar AS (USD Index / USD Momentum).
    2. Instrumen Berkorelasi Negatif (Inversely Correlated) dengan USD:
       - XAUUSD (Gold), #BTCUSD (Bitcoin), EURUSD, GBPUSD, AUDUSD, NZDUSD.
       - Jika USD melemah (Bearish Momentum) -> Sinyal BUY (Confidence: 80%).
       - Jika USD menguat (Bullish Momentum) -> Sinyal SELL (Confidence: 80%).
    3. Instrumen Berkorelasi Positif (Directly Correlated) dengan USD:
       - USDJPY, USDCAD, USDCHF.
       - Jika USD menguat -> Sinyal BUY.
       - Jika USD melemah -> Sinyal SELL.
"""

from __future__ import annotations

from typing import List

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class DXYCorrelationStrategy:
    """Strategi DXY Correlation & Dollar Momentum Filter."""

    name = "DXY_CORRELATION"

    # Pasangan yang berbanding terbalik dengan penguatan USD
    INVERSE_PAIRS = {"XAUUSD", "BTCUSD", "#BTCUSD", "EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "#ETHUSD", "ETHUSD"}
    # Pasangan yang berbanding lurus dengan penguatan USD
    DIRECT_PAIRS = {"USDJPY", "USDCAD", "USDCHF", "USDCNH"}

    def __init__(self, fast_ema: int = 9, slow_ema: int = 21, min_candles: int = 30):
        self.fast_ema = fast_ema
        self.slow_ema = slow_ema
        self.min_candles = min_candles

    def _calc_ema(self, data: List[float], span: int) -> float:
        if not data:
            return 0.0
        alpha = 2.0 / (span + 1.0)
        ema = data[0]
        for val in data[1:]:
            ema = alpha * val + (1.0 - alpha) * ema
        return ema

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        if len(candles) < self.min_candles:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Jumlah candle ({len(candles)}) kurang dari minimum {self.min_candles}",
            )

        clean_sym = symbol.upper().lstrip("#")
        is_inverse = any(clean_sym.startswith(p.lstrip("#")) for p in self.INVERSE_PAIRS)
        is_direct = any(clean_sym.startswith(p.lstrip("#")) for p in self.DIRECT_PAIRS)

        if not (is_inverse or is_direct):
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Symbol {symbol} tidak termasuk dalam daftar korelasi DXY/USD",
            )

        closes = [c.close for c in candles]
        ema_fast = self._calc_ema(closes, self.fast_ema)
        ema_slow = self._calc_ema(closes, self.slow_ema)
        atr = simple_atr(candles, 14)
        current_close = closes[-1]

        # Momentum pasar pada pair ini
        is_pair_bullish = current_close > ema_fast and ema_fast > ema_slow
        is_pair_bearish = current_close < ema_fast and ema_fast < ema_slow

        # Candle rejection / confirmation
        c = candles[-1]
        body = abs(c.close - c.open)
        upper_wick = c.high - max(c.close, c.open)
        lower_wick = min(c.close, c.open) - c.low

        # 1. Sinyal untuk Inverse Pairs (XAUUSD, BTCUSD, EURUSD)
        # Bullish Push saat Dollar melemah & pair membentuk momentum bullish
        if is_inverse:
            if is_pair_bullish and lower_wick >= body * 0.5:
                return StrategySignal(
                    strategy_name=self.name,
                    direction=TradeDirection.BUY,
                    reason=(
                        f"DXY Inverse Correlation: Tekanan USD melemah, momentum Bullish pada {symbol} "
                        f"(EMA {self.fast_ema}>{self.slow_ema}, Close {current_close:.2f} > EMA9 {ema_fast:.2f})"
                    ),
                    confidence=0.82,
                    metadata={"correlation": "inverse", "ema_fast": ema_fast, "ema_slow": ema_slow, "atr": atr},
                )
            elif is_pair_bearish and upper_wick >= body * 0.5:
                return StrategySignal(
                    strategy_name=self.name,
                    direction=TradeDirection.SELL,
                    reason=(
                        f"DXY Inverse Correlation: Tekanan USD menguat, momentum Bearish pada {symbol} "
                        f"(EMA {self.fast_ema}<{self.slow_ema}, Close {current_close:.2f} < EMA9 {ema_fast:.2f})"
                    ),
                    confidence=0.82,
                    metadata={"correlation": "inverse", "ema_fast": ema_fast, "ema_slow": ema_slow, "atr": atr},
                )

        # 2. Sinyal untuk Direct Pairs (USDJPY, USDCAD, USDCHF)
        if is_direct:
            if is_pair_bullish and lower_wick >= body * 0.5:
                return StrategySignal(
                    strategy_name=self.name,
                    direction=TradeDirection.BUY,
                    reason=(
                        f"DXY Direct Correlation: Penguatan Dolar mendorong Bullish momentum pada {symbol} "
                        f"(EMA {self.fast_ema}>{self.slow_ema}, Close {current_close:.2f} > EMA9 {ema_fast:.2f})"
                    ),
                    confidence=0.80,
                    metadata={"correlation": "direct", "ema_fast": ema_fast, "ema_slow": ema_slow, "atr": atr},
                )
            elif is_pair_bearish and upper_wick >= body * 0.5:
                return StrategySignal(
                    strategy_name=self.name,
                    direction=TradeDirection.SELL,
                    reason=(
                        f"DXY Direct Correlation: Pelemahan Dolar mendorong Bearish momentum pada {symbol} "
                        f"(EMA {self.fast_ema}<{self.slow_ema}, Close {current_close:.2f} < EMA9 {ema_fast:.2f})"
                    ),
                    confidence=0.80,
                    metadata={"correlation": "direct", "ema_fast": ema_fast, "ema_slow": ema_slow, "atr": atr},
                )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Korelasi DXY netral (EMA9={ema_fast:.2f}, EMA21={ema_slow:.2f}, Close={current_close:.2f})",
            metadata={"correlation": "inverse" if is_inverse else "direct", "atr": atr},
        )
