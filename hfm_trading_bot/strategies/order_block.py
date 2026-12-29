"""
strategies/order_block.py
=========================
Strategi Order Block (OB) -- konsep Smart Money Concepts (SMC) / ICT.

Cara kerja:
    1. Deteksi pergerakan impulsif (displacement): pergerakan harga tajam
       dengan rentang besar (>= displacement_atr_mult * ATR) yang menembus
       struktur harga lokal.
    2. Identifikasi Order Block (OB):
       - Bullish OB: Candle bearish (merah) terakhir sebelum terjadinya
         displacement naik yang kuat.
       - Bearish OB: Candle bullish (hijau) terakhir sebelum terjadinya
         displacement turun yang kuat.
    3. Mitigasi & Re-test:
       - Ketika harga bergerak kembali (pullback/mitigate) menyentuh zona OB
         yang belum termitigasi (unmitigated), dan candle saat ini
         menunjukkan rejection (rejection candle searah order block),
         sinyal BUY/SELL dieksekusi.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


logger = logging.getLogger("strategy_order_block")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


@dataclass
class OrderBlockConfig:
    lookback_candles: int = 50          # rentang candle untuk mendeteksi OB
    displacement_atr_mult: float = 1.5   # kelipatan ATR untuk mendeteksi candle displacement kuat
    max_mitigations: int = 1            # maksimal berapa kali OB boleh disentuh sebelum kadaluarsa


@dataclass
class OrderBlockZone:
    direction: str  # "bullish" | "bearish"
    top: float
    bottom: float
    formed_at_index: int
    mitigated_count: int = 0


class OrderBlockStrategy:
    """Strategi Order Block berbasis Smart Money Concepts (SMC)."""

    name = "ORDER_BLOCK"

    def __init__(self, config: Optional[OrderBlockConfig] = None):
        self.config = config or OrderBlockConfig()

    # ------------------------------------------------------------------ #
    def _detect_order_blocks(self, candles: List[Candle], atr: float) -> List[OrderBlockZone]:
        cfg = self.config
        zones: List[OrderBlockZone] = []
        min_displacement = atr * cfg.displacement_atr_mult

        start = max(1, len(candles) - cfg.lookback_candles)
        for i in range(start, len(candles) - 1):
            curr = candles[i]
            prev = candles[i - 1]

            # Cek Bullish Displacement: candle i bergerak naik kuat
            candle_body = curr.close - curr.open
            if candle_body >= min_displacement and curr.close > curr.open:
                if prev.close <= prev.open:
                    ob_top = max(prev.open, prev.high)
                    ob_bottom = prev.low
                    zones.append(OrderBlockZone("bullish", top=ob_top, bottom=ob_bottom, formed_at_index=i - 1))

            # Cek Bearish Displacement: candle i bergerak turun kuat
            candle_body_down = curr.open - curr.close
            if candle_body_down >= min_displacement and curr.close < curr.open:
                if prev.close >= prev.open:
                    ob_top = prev.high
                    ob_bottom = min(prev.open, prev.low)
                    zones.append(OrderBlockZone("bearish", top=ob_top, bottom=ob_bottom, formed_at_index=i - 1))

        return zones

    # ------------------------------------------------------------------ #
    def _track_mitigations(self, zones: List[OrderBlockZone], candles: List[Candle]) -> None:
        """Hitung berapa kali harga sudah pernah masuk/mitigasi ke zona OB."""
        for zone in zones:
            for c in candles[zone.formed_at_index + 2:]:
                if zone.direction == "bullish":
                    if c.low <= zone.top and c.high >= zone.bottom:
                        zone.mitigated_count += 1
                elif zone.direction == "bearish":
                    if c.high >= zone.bottom and c.low <= zone.top:
                        zone.mitigated_count += 1

    # ------------------------------------------------------------------ #
    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        min_needed = 25
        if len(candles) < min_needed:
            return StrategySignal(self.name, None, f"Data kurang (butuh minimal {min_needed} candle)")

        atr = simple_atr(candles)
        if atr <= 0:
            return StrategySignal(self.name, None, "ATR terlalu kecil/nol, tidak bisa filter OB")

        analysis_candles = candles[:-1]
        zones = self._detect_order_blocks(analysis_candles, atr)
        self._track_mitigations(zones, analysis_candles)

        unmitigated = [z for z in zones if z.mitigated_count < self.config.max_mitigations]
        last = candles[-1]
        is_bullish_candle = last.close > last.open
        is_bearish_candle = last.close < last.open

        for zone in reversed(unmitigated):
            # Bullish OB Retest: Ekor candle terakhir masuk ke zona OB bullish dan close memantul naik
            if zone.direction == "bullish":
                if last.low <= zone.top and last.close >= zone.bottom and is_bullish_candle:
                    return StrategySignal(
                        self.name,
                        TradeDirection.BUY,
                        f"Price retest & reject di Bullish OB [{zone.bottom:.2f}-{zone.top:.2f}]",
                        confidence=0.75,
                        metadata={"zone_top": zone.top, "zone_bottom": zone.bottom, "zone_type": "bullish_ob"},
                    )

            # Bearish OB Retest: Ekor candle terakhir masuk ke zona OB bearish dan close memantul turun
            if zone.direction == "bearish":
                if last.high >= zone.bottom and last.close <= zone.top and is_bearish_candle:
                    return StrategySignal(
                        self.name,
                        TradeDirection.SELL,
                        f"Price retest & reject di Bearish OB [{zone.bottom:.2f}-{zone.top:.2f}]",
                        confidence=0.75,
                        metadata={"zone_top": zone.top, "zone_bottom": zone.bottom, "zone_type": "bearish_ob"},
                    )

        return StrategySignal(
            self.name,
            None,
            f"Tidak ada retest pada Order Block unmitigated ({len(unmitigated)} OB aktif)",
        )
