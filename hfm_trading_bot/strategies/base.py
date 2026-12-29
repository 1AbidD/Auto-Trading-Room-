"""
strategies/base.py
=====================
Interface umum untuk strategi trading price-action (SNR, FVG, dan nanti
Liquidity/Order Block/Elliott Wave) + helper klasifikasi kondisi market
(regime) yang dipakai buat tag tiap sinyal saat observe-only logging.

Kenapa strategi butuh raw candle (bukan cuma FeatureSnapshot):
    Pola price-action (swing high/low, fair value gap, dst) butuh analisis
    struktur harga penuh (OHLC berurutan), bukan cuma nilai indikator
    tunggal seperti EMA/RSI/ATR. Makanya StrategyProvider terima List[Candle]
    langsung, beda dari SignalProvider (main_loop.py) yang cuma butuh
    FeatureSnapshot.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Protocol

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection


# --------------------------------------------------------------------------- #
# Signal & Strategy interface
# --------------------------------------------------------------------------- #
@dataclass
class StrategySignal:
    strategy_name: str
    direction: Optional[TradeDirection]  # None = strategi ini tidak lihat peluang
    reason: str
    confidence: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class StrategyProvider(Protocol):
    name: str

    def generate_signal(self, candles: List[Candle], symbol: str) -> StrategySignal: ...


# --------------------------------------------------------------------------- #
# Market regime classifier
# --------------------------------------------------------------------------- #
@dataclass
class MarketRegime:
    trend: str        # "trending_up" | "trending_down" | "ranging"
    volatility: str    # "low" | "medium" | "high" | "unknown"
    session: str       # "tokyo" | "london" | "new_york" | "overlap" | "off_hours"

    def as_dict(self) -> Dict[str, str]:
        return {"trend": self.trend, "volatility": self.volatility, "session": self.session}


SESSION_HOURS_UTC = {
    "tokyo": (0, 9),
    "london": (7, 16),
    "new_york": (12, 21),
}


def classify_session(utc_hour: int) -> str:
    matches = [name for name, (start, end) in SESSION_HOURS_UTC.items() if start <= utc_hour < end]
    if len(matches) >= 2:
        return "overlap"
    if len(matches) == 1:
        return matches[0]
    return "off_hours"


def compute_market_regime(
    candles: List[Candle],
    ema_fast: float,
    ema_slow: float,
    ema_trend: float,
    close: float,
    atr: float,
    atr_history: List[float],
) -> MarketRegime:
    """
    Klasifikasi kondisi market saat ini, dipakai buat tag tiap sinyal di
    strategy_signals.csv -- ini yang nanti dianalisis ("kondisi X paling
    cocok pakai strategi Y").
    """
    # --- Trend: searah kalau EMA fast/slow DAN close sama-sama konsisten ---
    if close > ema_trend and ema_fast > ema_slow:
        trend = "trending_up"
    elif close < ema_trend and ema_fast < ema_slow:
        trend = "trending_down"
    else:
        trend = "ranging"

    # --- Volatility: percentile ATR sekarang vs histori ATR baru-baru ini ---
    if len(atr_history) >= 10:
        sorted_hist = sorted(atr_history)
        rank = sum(1 for x in sorted_hist if x <= atr) / len(sorted_hist)
        if rank < 0.33:
            volatility = "low"
        elif rank < 0.66:
            volatility = "medium"
        else:
            volatility = "high"
    else:
        volatility = "unknown"

    # --- Session dari waktu candle terakhir ---
    last_time = candles[-1].time
    hour = datetime.fromtimestamp(last_time, tz=timezone.utc).hour
    session = classify_session(hour)

    return MarketRegime(trend=trend, volatility=volatility, session=session)


# --------------------------------------------------------------------------- #
# Helper: True Range / ATR sederhana (dipakai strategi buat toleransi zona)
# --------------------------------------------------------------------------- #
def simple_atr(candles: List[Candle], period: int = 14) -> float:
    """ATR sederhana (simple moving average dari True Range, bukan Wilder) --
    cukup buat toleransi internal strategi, TIDAK menggantikan ATR resmi
    dari FeatureEngine yang dipakai RiskManager."""
    if len(candles) < 2:
        return 0.0

    trs = []
    for i in range(1, len(candles)):
        tr = max(
            candles[i].high - candles[i].low,
            abs(candles[i].high - candles[i - 1].close),
            abs(candles[i].low - candles[i - 1].close),
        )
        trs.append(tr)

    window = trs[-period:] if len(trs) >= period else trs
    return sum(window) / len(window) if window else 0.0