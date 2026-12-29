"""
strategies/snr.py
====================
Strategi Support & Resistance (SNR) berbasis swing high/low.

Cara kerja:
    1. Deteksi swing point pakai metode fractal: candle i adalah swing high
       kalau high[i] lebih tinggi dari `fractal_lookback` candle di kiri
       DAN kanannya (swing low sebaliknya, cari titik terendah).
    2. Cluster swing point yang berdekatan (dalam toleransi ATR) jadi satu
       "zona" support/resistance -- makin sering disentuh, makin valid.
    3. Sinyal BUY muncul kalau candle TERAKHIR wick-nya masuk ke zona
       support tapi close-nya menolak (rejection candle bullish). Sinyal
       SELL sebaliknya di zona resistance.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


logger = logging.getLogger("strategy_snr")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


@dataclass
class SNRConfig:
    fractal_lookback: int = 3               # jumlah candle kiri/kanan buat validasi swing point
    zone_tolerance_atr_mult: float = 0.5    # toleransi cluster swing point jadi 1 zona (kelipatan ATR)
    min_touches: int = 2                    # minimal berapa kali level disentuh biar dianggap valid


class SNRStrategy:
    """Strategi Support & Resistance berbasis swing point + rejection candle."""

    name = "SNR"

    def __init__(self, config: Optional[SNRConfig] = None):
        self.config = config or SNRConfig()

    # ------------------------------------------------------------------ #
    def _find_swing_points(self, candles: List[Candle]) -> tuple[List[float], List[float]]:
        lb = self.config.fractal_lookback
        highs = [c.high for c in candles]
        lows = [c.low for c in candles]
        swing_highs, swing_lows = [], []

        for i in range(lb, len(candles) - lb):
            window_highs = highs[i - lb:i] + highs[i + 1:i + 1 + lb]
            if window_highs and highs[i] > max(window_highs):
                swing_highs.append(highs[i])

            window_lows = lows[i - lb:i] + lows[i + 1:i + 1 + lb]
            if window_lows and lows[i] < min(window_lows):
                swing_lows.append(lows[i])

        return swing_highs, swing_lows

    # ------------------------------------------------------------------ #
    def _cluster_levels(self, points: List[float], tolerance: float) -> List[Dict]:
        """Cluster titik harga berdekatan jadi 'zona', hitung jumlah sentuhan tiap zona."""
        if not points:
            return []
        sorted_points = sorted(points)
        clusters = [[sorted_points[0]]]
        for p in sorted_points[1:]:
            if p - clusters[-1][-1] <= tolerance:
                clusters[-1].append(p)
            else:
                clusters.append([p])
        return [{"level": sum(c) / len(c), "touches": len(c)} for c in clusters]

    # ------------------------------------------------------------------ #
    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal:
        cfg = self.config
        min_needed = cfg.fractal_lookback * 2 + 10
        if len(candles) < min_needed:
            return StrategySignal(self.name, None, f"Data kurang (butuh minimal {min_needed} candle)")

        atr = simple_atr(candles)
        tolerance = atr * cfg.zone_tolerance_atr_mult
        if tolerance <= 0:
            return StrategySignal(self.name, None, "ATR terlalu kecil/nol, tidak bisa hitung toleransi zona")

        # Analisis pakai candle SEBELUM candle terakhir (hindari lookahead saat deteksi swing point)
        analysis_candles = candles[:-1]
        swing_highs, swing_lows = self._find_swing_points(analysis_candles)

        resistance_zones = [z for z in self._cluster_levels(swing_highs, tolerance) if z["touches"] >= cfg.min_touches]
        support_zones = [z for z in self._cluster_levels(swing_lows, tolerance) if z["touches"] >= cfg.min_touches]

        last = candles[-1]
        is_bullish_candle = last.close > last.open
        is_bearish_candle = last.close < last.open

        for zone in support_zones:
            level = zone["level"]
            if last.low <= level + tolerance and last.close > level and is_bullish_candle:
                return StrategySignal(
                    self.name, TradeDirection.BUY,
                    f"Rejection candle bullish di support {level:.2f} ({zone['touches']}x disentuh sebelumnya)",
                    confidence=min(0.5 + 0.1 * zone["touches"], 0.9),
                    metadata={"level": level, "touches": zone["touches"], "zone_type": "support"},
                )

        for zone in resistance_zones:
            level = zone["level"]
            if last.high >= level - tolerance and last.close < level and is_bearish_candle:
                return StrategySignal(
                    self.name, TradeDirection.SELL,
                    f"Rejection candle bearish di resistance {level:.2f} ({zone['touches']}x disentuh sebelumnya)",
                    confidence=min(0.5 + 0.1 * zone["touches"], 0.9),
                    metadata={"level": level, "touches": zone["touches"], "zone_type": "resistance"},
                )

        return StrategySignal(
            self.name, None,
            f"Tidak ada rejection candle di zona S/R manapun "
            f"({len(support_zones)} support, {len(resistance_zones)} resistance terdeteksi)",
        )


# --------------------------------------------------------------------------- #
# Simulasi manual (jalankan: python -m strategies.snr)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    import random

    random.seed(42)

    def make_candles_with_support(n: int, support_level: float = 2400.0) -> List[Candle]:
        """Generate candle sintetis yang berulang kali memantul dari support_level."""
        candles = []
        price = support_level + 10
        t = 1_710_000_000
        for i in range(n):
            if i % 12 == 0:
                # Paksa harga turun mendekati support lalu pantul
                low = support_level - random.uniform(0, 0.3)
                close = support_level + random.uniform(1.5, 3.0)
                open_p = support_level + random.uniform(0.2, 0.8)
                high = close + random.uniform(0, 0.5)
            else:
                drift = random.uniform(-0.5, 0.8)
                open_p = price
                close = price + drift
                high = max(open_p, close) + random.uniform(0, 0.5)
                low = min(open_p, close) - random.uniform(0, 0.5)
            candles.append(Candle(time=t + i * 900, open=open_p, high=high, low=low, close=close,
                                   tick_volume=100, spread=2, real_volume=0))
            price = close
        return candles

    strategy = SNRStrategy()

    print("=== Test 1: Data kurang ===")
    short_candles = make_candles_with_support(5)
    result = strategy.generate_signal(short_candles, "XAUUSD")
    print(result)
    assert result.direction is None

    print("\n=== Test 2: Data dengan support berulang, candle terakhir rejection di support ===")
    candles = make_candles_with_support(80)
    # Paksa candle terakhir jadi rejection candle tepat di support level
    candles[-1] = Candle(
        time=candles[-1].time, open=2400.5, high=2402.0, low=2399.8, close=2401.8,
        tick_volume=100, spread=2, real_volume=0,
    )
    result = strategy.generate_signal(candles, "XAUUSD")
    print(result)

    print("\nSimulasi selesai.")