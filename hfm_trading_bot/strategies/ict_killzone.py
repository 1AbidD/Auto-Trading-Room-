"""
strategies/ict_killzone.py
==========================
Strategi ICT Kill Zones (London Open, New York Open, London Close Liquidity Windows).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection
from strategies.base import StrategySignal, simple_atr


class ICTKillZoneStrategy:
    name = "ICT_KILLZONE"

    KILL_ZONES = {
        "LONDON_OPEN": (7, 10),
        "NEW_YORK_OPEN": (12, 15),
        "LONDON_CLOSE": (15, 17),
        "ASIAN_KILLZONE": (0, 4),
    }

    def __init__(self, min_candles: int = 20):
        self.min_candles = min_candles

    def _get_active_killzone(self, utc_hour: int) -> Optional[str]:
        for name, (start, end) in self.KILL_ZONES.items():
            if start <= utc_hour < end:
                return name
        return None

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

        last_candle = candles[-1]
        last_dt = datetime.fromtimestamp(last_candle.time, tz=timezone.utc)
        current_hour = last_dt.hour

        active_kz = self._get_active_killzone(current_hour)
        if active_kz is None:
            return StrategySignal(
                strategy_name=self.name,
                direction=None,
                reason=f"Di luar ICT Kill Zone ({current_hour:02d}:00 UTC). Menunggu London (07:00) atau NY (12:00 UTC)",
            )

        closes = [c.close for c in candles]
        ema_fast = self._calc_ema(closes, 9)
        ema_slow = self._calc_ema(closes, 21)
        atr = simple_atr(candles, 14)

        current = candles[-1]
        current_body = abs(current.close - current.open)
        is_displacement = current_body >= (atr * 0.5)

        # 1. Bullish Displacement di Kill Zone
        if current.close > current.open and is_displacement and current.close > ema_fast and ema_fast >= ema_slow:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.BUY,
                reason=(
                    f"ICT {active_kz} ({current_hour:02d}:00 UTC): Bullish displacement terdeteksi "
                    f"(Body {current_body:.2f} >= 0.5x ATR {atr:.2f}, EMA 9>21)"
                ),
                confidence=0.85,
                metadata={"killzone": active_kz, "hour_utc": current_hour, "atr": atr, "ema_fast": ema_fast},
            )

        # 2. Bearish Displacement di Kill Zone
        if current.close < current.open and is_displacement and current.close < ema_fast and ema_fast <= ema_slow:
            return StrategySignal(
                strategy_name=self.name,
                direction=TradeDirection.SELL,
                reason=(
                    f"ICT {active_kz} ({current_hour:02d}:00 UTC): Bearish displacement terdeteksi "
                    f"(Body {current_body:.2f} >= 0.5x ATR {atr:.2f}, EMA 9<21)"
                ),
                confidence=0.85,
                metadata={"killzone": active_kz, "hour_utc": current_hour, "atr": atr, "ema_fast": ema_fast},
            )

        return StrategySignal(
            strategy_name=self.name,
            direction=None,
            reason=f"Di dalam ICT {active_kz}, menunggu displacement momentum yang valid (Body={current_body:.2f}, ATR={atr:.2f})",
            metadata={"killzone": active_kz, "hour_utc": current_hour, "atr": atr},
        )
