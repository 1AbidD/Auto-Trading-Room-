"""
strategies/liquidity.py
=======================
Strategi Liquidity Sweep / Grab (Stop Hunt) -- konsep Smart Money Concepts.

Cara kerja:
    1. Identifikasi pool likuiditas penting:
       - Equal Highs (EQH) / Swing High penting (tempat Buy-Stop liquidity berkumpul).
       - Equal Lows (EQL) / Swing Low penting (tempat Sell-Stop liquidity berkumpul).
    2. Deteksi Liquidity Sweep (Fakeout / Turtle Soup):
       - Bullish Sweep (Sell-side Liquidity Grab): Ekor (wick) candle menembus
         level support/EQL ke bawah untuk memicu stop loss retail, namun
         close candle berbalik kuat dan ditutup kembali di atas level support (bullish rejection).
       - Bearish Sweep (Buy-side Liquidity Grab): Ekor (wick) candle menembus
         level resistance/EQH ke atas untuk memicu buy stop retail, namun
         close candle berbalik kuat dan ditutup kembali di bawah level resistance (bearish rejection).
    3. Sinyal reversal langsung dieksekusi searah pembalikan arah institusional.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


logger = logging.getLogger("strategy_liquidity")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


@dataclass
class LiquidityConfig:
    lookback_candles: int = 40          # periode mencari swing high/low likuiditas
    sweep_tolerance_atr_mult: float = 0.2  # kedalaman penetrasi minimal untuk validasi sweep
    equal_level_atr_mult: float = 0.3      # toleransi level yang dianggap equal high/low


class LiquidityStrategy:
    """Strategi Liquidity Sweep / Grab (Stop Hunt)."""

    name = "LIQUIDITY"

    def __init__(self, config: Optional[LiquidityConfig] = None):
        self.config = config or LiquidityConfig()

    # ------------------------------------------------------------------ #
    def _find_liquidity_pools(self, candles: List[Candle], atr: float) -> tuple[List[float], List[float]]:
        cfg = self.config
        highs = [c.high for c in candles]
        lows = [c.low for c in candles]

        eq_highs, eq_lows = [], []
        tolerance = atr * cfg.equal_level_atr_mult

        # Cari swing highs dan swing lows lokal
        for i in range(2, len(candles) - 2):
            if highs[i] > max(highs[i - 2:i] + highs[i + 1:i + 3]):
                eq_highs.append(highs[i])
            if lows[i] < min(lows[i - 2:i] + lows[i + 1:i + 3]):
                eq_lows.append(lows[i])

        return eq_highs, eq_lows

    # ------------------------------------------------------------------ #
    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        min_needed = 25
        if len(candles) < min_needed:
            return StrategySignal(self.name, None, f"Data kurang (butuh minimal {min_needed} candle)")

        atr = simple_atr(candles)
        if atr <= 0:
            return StrategySignal(self.name, None, "ATR terlalu kecil/nol, tidak bisa evaluasi likuiditas")

        analysis_candles = candles[:-1]
        bsh_pools, ssl_pools = self._find_liquidity_pools(analysis_candles, atr)

        last = candles[-1]
        min_sweep = atr * self.config.sweep_tolerance_atr_mult
        is_bullish_candle = last.close > last.open
        is_bearish_candle = last.close < last.open

        # 1. Cek Sell-side Liquidity (SSL) Sweep -> Reversal BUY
        for pool_low in ssl_pools[-5:]:  # fokus ke 5 pool likuiditas terbaru
            # Ekor tembus di bawah pool_low minimal min_sweep, tapi close di atas pool_low
            if last.low <= (pool_low - min_sweep) and last.close > pool_low and is_bullish_candle:
                sweep_distance = pool_low - last.low
                return StrategySignal(
                    self.name,
                    TradeDirection.BUY,
                    f"Sell-Side Liquidity Sweep di {pool_low:.2f} (wick {sweep_distance:.2f} pts di bawah support)",
                    confidence=0.80,
                    metadata={"pool_level": pool_low, "sweep_type": "SSL_SWEEP"},
                )

        # 2. Cek Buy-side Liquidity (BSH) Sweep -> Reversal SELL
        for pool_high in bsh_pools[-5:]:
            # Ekor tembus di atas pool_high minimal min_sweep, tapi close di bawah pool_high
            if last.high >= (pool_high + min_sweep) and last.close < pool_high and is_bearish_candle:
                sweep_distance = last.high - pool_high
                return StrategySignal(
                    self.name,
                    TradeDirection.SELL,
                    f"Buy-Side Liquidity Sweep di {pool_high:.2f} (wick {sweep_distance:.2f} pts di atas resistance)",
                    confidence=0.80,
                    metadata={"pool_level": pool_high, "sweep_type": "BSL_SWEEP"},
                )

        return StrategySignal(
            self.name,
            None,
            f"Tidak ada liquidity sweep terdeteksi ({len(bsh_pools)} BSL pools, {len(ssl_pools)} SSL pools)",
        )
