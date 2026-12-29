"""
strategies/fvg.py
====================
Strategi Fair Value Gap (FVG) -- konsep dari price-action trading (ICT).

Cara kerja:
    Pola 3-candle berurutan. FVG bullish terbentuk kalau low candle ke-3
    lebih tinggi dari high candle ke-1 (ada "gap"/imbalance karena candle
    ke-2 bergerak impulsif naik, tidak sempat "diisi" harga). FVG bearish
    sebaliknya. Zona gap ini sering "diisi ulang" (price balik ke situ)
    sebelum lanjut ke arah semula -- sinyal muncul saat price balik masuk
    ke zona FVG yang belum terisi penuh.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


logger = logging.getLogger("strategy_fvg")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


@dataclass
class FVGConfig:
    lookback_candles: int = 50       # cari FVG dalam berapa candle terakhir
    min_gap_atr_mult: float = 0.3    # gap minimal (kelipatan ATR) supaya dianggap valid, filter noise


@dataclass
class FVGZone:
    direction: str  # "bullish" | "bearish"
    top: float
    bottom: float
    formed_at_index: int
    filled: bool = False


class FVGStrategy:
    """Strategi Fair Value Gap: sinyal saat price kembali ke gap yang belum terisi."""

    name = "FVG"

    def __init__(self, config: Optional[FVGConfig] = None):
        self.config = config or FVGConfig()

    # ------------------------------------------------------------------ #
    def _detect_fvgs(self, candles: List[Candle], atr: float) -> List[FVGZone]:
        cfg = self.config
        zones: List[FVGZone] = []
        min_gap = atr * cfg.min_gap_atr_mult

        start = max(0, len(candles) - cfg.lookback_candles)
        for i in range(start + 2, len(candles)):
            c1, c3 = candles[i - 2], candles[i]

            if c3.low > c1.high and (c3.low - c1.high) >= min_gap:
                zones.append(FVGZone("bullish", top=c3.low, bottom=c1.high, formed_at_index=i))

            if c3.high < c1.low and (c1.low - c3.high) >= min_gap:
                zones.append(FVGZone("bearish", top=c1.low, bottom=c3.high, formed_at_index=i))

        return zones

    # ------------------------------------------------------------------ #
    def _mark_filled(self, zones: List[FVGZone], candles: List[Candle]) -> None:
        """Tandai FVG yang sudah 'terisi penuh' -- price sudah menembus seluruh zona."""
        for zone in zones:
            for c in candles[zone.formed_at_index + 1:]:
                if zone.direction == "bullish" and c.low <= zone.bottom:
                    zone.filled = True
                    break
                if zone.direction == "bearish" and c.high >= zone.top:
                    zone.filled = True
                    break

    # ------------------------------------------------------------------ #
    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        min_needed = 20
        if len(candles) < min_needed:
            return StrategySignal(self.name, None, f"Data kurang (butuh minimal {min_needed} candle)")

        atr = simple_atr(candles)
        if atr <= 0:
            return StrategySignal(self.name, None, "ATR terlalu kecil/nol, tidak bisa filter gap")

        analysis_candles = candles[:-1]
        zones = self._detect_fvgs(analysis_candles, atr)
        self._mark_filled(zones, analysis_candles)

        unfilled = [z for z in zones if not z.filled]
        last = candles[-1]

        for zone in unfilled:
            if zone.direction == "bullish" and zone.bottom <= last.low <= zone.top:
                return StrategySignal(
                    self.name, TradeDirection.BUY,
                    f"Price masuk zona FVG bullish [{zone.bottom:.2f}-{zone.top:.2f}] yang belum terisi",
                    confidence=0.6,
                    metadata={"zone_top": zone.top, "zone_bottom": zone.bottom, "zone_type": "bullish_fvg"},
                )
            if zone.direction == "bearish" and zone.bottom <= last.high <= zone.top:
                return StrategySignal(
                    self.name, TradeDirection.SELL,
                    f"Price masuk zona FVG bearish [{zone.bottom:.2f}-{zone.top:.2f}] yang belum terisi",
                    confidence=0.6,
                    metadata={"zone_top": zone.top, "zone_bottom": zone.bottom, "zone_type": "bearish_fvg"},
                )

        return StrategySignal(self.name, None, f"Tidak ada FVG unfilled yang tersentuh ({len(unfilled)} FVG aktif)")


# --------------------------------------------------------------------------- #
# Simulasi manual (jalankan: python -m strategies.fvg)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    import random

    random.seed(7)

    def make_candles_with_fvg(n: int, base_price: float = 2400.0) -> List[Candle]:
        candles = []
        price = base_price
        t = 1_710_000_000
        for i in range(n):
            if i == n - 15:
                # Paksa terbentuk FVG bullish: candle impulsif naik besar
                c1_close = price
                candles.append(Candle(time=t + i * 900, open=price, high=price + 0.5, low=price - 0.5,
                                       close=price, tick_volume=100, spread=2, real_volume=0))
                impulsive = price + 8.0
                candles.append(Candle(time=t + (i + 1) * 900, open=price, high=impulsive + 1,
                                       low=price - 0.2, close=impulsive, tick_volume=200, spread=2, real_volume=0))
                candles.append(Candle(time=t + (i + 2) * 900, open=impulsive, high=impulsive + 1,
                                       low=impulsive - 0.3, close=impulsive + 0.5, tick_volume=100, spread=2, real_volume=0))
                price = impulsive + 0.5
                continue
            drift = random.uniform(-0.3, 0.3)
            open_p = price
            close = price + drift
            high = max(open_p, close) + random.uniform(0, 0.4)
            low = min(open_p, close) - random.uniform(0, 0.4)
            candles.append(Candle(time=t + i * 900, open=open_p, high=high, low=low, close=close,
                                   tick_volume=100, spread=2, real_volume=0))
            price = close
        return candles

    strategy = FVGStrategy()

    print("=== Test 1: Data kurang ===")
    result = strategy.generate_signal(make_candles_with_fvg(5), "XAUUSD")
    print(result)
    assert result.direction is None

    print("\n=== Test 2: Data dengan FVG bullish terbentuk ===")
    candles = make_candles_with_fvg(60)
    result = strategy.generate_signal(candles, "XAUUSD")
    print(result)

    print("\n=== Test 3: Paksa candle terakhir masuk kembali ke zona FVG ===")
    # Cari zona FVG dari deteksi manual dulu
    atr = 1.0
    temp_strategy = FVGStrategy()
    zones = temp_strategy._detect_fvgs(candles[:-1], atr)
    if zones:
        zone = zones[0]
        print(f"Zona FVG terdeteksi: {zone}")
        forced_candle = Candle(
            time=candles[-1].time,
            open=(zone.top + zone.bottom) / 2, high=zone.top, low=zone.bottom,
            close=(zone.top + zone.bottom) / 2, tick_volume=100, spread=2, real_volume=0,
        )
        candles[-1] = forced_candle
        result = strategy.generate_signal(candles, "XAUUSD")
        print(result)

    print("\nSimulasi selesai.")