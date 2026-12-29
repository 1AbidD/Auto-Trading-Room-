"""
core/m5_sniper.py
=================
Multi-Timeframe M5 Sniping Engine, Spread/ATR Guard, VWAP & Psychological Round Numbers.

Fungsi utama:
  1. SpreadAtrGuard: Mencegah eksekusi jika rasio Spread / ATR M5 > 0.40 (proteksi biaya broker HFM).
  2. VWAPEngine: Menghitung Volume-Weighted Average Price Intraday (reset tiap 00:00 UTC).
  3. RoundNumberLevels: Mendeteksi pantulan di level psikologis bulat ($2400, $2450, $2500).
  4. M5ConfluenceTrigger: Konfirmasi timing entry & micro-rejection pada timeframe M5.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from core.mt5_connector import Candle
from core.risk_manager import TradeDirection

logger = logging.getLogger("m5_sniper")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


# --------------------------------------------------------------------------- #
# 1. Spread to ATR Ratio Guard
# --------------------------------------------------------------------------- #
class SpreadAtrGuard:
    """
    Pelindung Biaya Broker: Menolak entry jika spread saat ini terlalu lebar
    dibandingkan pergerakan rata-rata candle M5.
    """

    @staticmethod
    def evaluate(
        current_spread_points: float,
        atr_m5: float,
        point_value: float = 0.01,
        max_spread_atr_ratio: float = 0.40,
    ) -> Tuple[bool, str, float]:
        """
        Returns:
            (is_safe, reason, spread_atr_ratio)
        """
        if atr_m5 <= 0:
            return True, "ATR M5 0 (bypass spread guard)", 0.0

        spread_in_price = current_spread_points * point_value
        ratio = spread_in_price / atr_m5 if atr_m5 > 0 else 0.0

        if ratio > max_spread_atr_ratio:
            msg = (
                f"🚨 SPREAD MELEBAR: Spread {spread_in_price:.2f} ({current_spread_points:.0f} pts) "
                f"mencapai {ratio*100:.1f}% dari ATR M5 ({atr_m5:.2f}). Max diizinkan: {max_spread_atr_ratio*100:.0f}%."
            )
            return False, msg, ratio

        return True, f"Spread OK ({ratio*100:.1f}% ATR)", ratio


# --------------------------------------------------------------------------- #
# 2. Intraday VWAP Engine
# --------------------------------------------------------------------------- #
class VWAPEngine:
    """
    Menghitung Volume Weighted Average Price (VWAP) Intraday.
    Reset otomatis setiap awal hari (00:00 UTC).
    """

    @staticmethod
    def compute_intraday_vwap(candles_m5: List[Candle]) -> Tuple[float, float]:
        """
        Menghitung VWAP dan standar deviasi dari candle M5 hari ini.

        Returns:
            (vwap_price, std_dev)
        """
        if not candles_m5:
            return 0.0, 0.0

        # Filter candle hanya untuk hari UTC yang sama dengan candle terakhir
        last_dt = datetime.fromtimestamp(candles_m5[-1].time, tz=timezone.utc)
        start_of_day_ts = datetime(last_dt.year, last_dt.month, last_dt.day, tzinfo=timezone.utc).timestamp()

        day_candles = [c for c in candles_m5 if c.time >= start_of_day_ts]
        if not day_candles:
            day_candles = candles_m5[-20:]  # fallback last 20 bars

        typical_prices = np.array([(c.high + c.low + c.close) / 3.0 for c in day_candles], dtype=float)
        volumes = np.array([max(1, c.tick_volume) for c in day_candles], dtype=float)

        cum_pv = np.sum(typical_prices * volumes)
        cum_vol = np.sum(volumes)

        if cum_vol == 0:
            return float(typical_prices[-1]), 0.0

        vwap = float(cum_pv / cum_vol)
        variance = np.sum(volumes * ((typical_prices - vwap) ** 2)) / cum_vol
        std_dev = float(np.sqrt(variance))

        return vwap, std_dev

    @classmethod
    def get_vwap_confluence(
        cls,
        candles_m5: List[Candle],
        current_price: float,
        proposed_direction: TradeDirection,
    ) -> Tuple[bool, str, float]:
        """
        Mengecek keselarasan arah dengan VWAP Intraday:
        - BUY disukai jika harga di atas VWAP (trend) atau bounce tepat di garis VWAP.
        - SELL disukai jika harga di bawah VWAP atau rejection tepat di garis VWAP.
        """
        vwap, std_dev = cls.compute_intraday_vwap(candles_m5)
        if vwap <= 0:
            return True, "VWAP Netral (data tidak cukup)", 0.0

        diff = current_price - vwap
        dist_pct = (diff / vwap) * 100.0

        # Toleransi zona dekat VWAP (+- 0.5 std dev)
        is_near_vwap = abs(diff) <= (std_dev * 0.5 if std_dev > 0 else 1.5)

        if proposed_direction == TradeDirection.BUY:
            if current_price >= vwap:
                return True, f"Harga {current_price:.2f} di atas VWAP {vwap:.2f} (+{dist_pct:.2f}%) -> Bullish Confluence", vwap
            elif is_near_vwap:
                return True, f"Harga {current_price:.2f} dekat VWAP Support {vwap:.2f} -> Value Buy", vwap
            else:
                return False, f"Harga {current_price:.2f} masih di bawah VWAP {vwap:.2f} (Bearish Territory)", vwap
        else:  # SELL
            if current_price <= vwap:
                return True, f"Harga {current_price:.2f} di bawah VWAP {vwap:.2f} ({dist_pct:.2f}%) -> Bearish Confluence", vwap
            elif is_near_vwap:
                return True, f"Harga {current_price:.2f} dekat VWAP Resistance {vwap:.2f} -> Value Sell", vwap
            else:
                return False, f"Harga {current_price:.2f} masih di atas VWAP {vwap:.2f} (Bullish Territory)", vwap


# --------------------------------------------------------------------------- #
# 3. Round Number / Psychological Level Detector
# --------------------------------------------------------------------------- #
class RoundNumberLevels:
    """
    Mendeteksi level angka bulat psikologis emas ($10 dan $50 round numbers).
    Contoh: $2400.00, $2450.00, $2500.00.
    """

    @staticmethod
    def get_nearest_levels(price: float, step: float = 10.0) -> Dict[str, float]:
        lower_level = np.floor(price / step) * step
        upper_level = np.ceil(price / step) * step
        if lower_level == upper_level:
            upper_level += step
        return {
            "lower": float(lower_level),
            "upper": float(upper_level),
            "nearest": float(lower_level if (price - lower_level) < (upper_level - price) else upper_level),
        }

    @classmethod
    def is_near_round_number(
        cls,
        price: float,
        tolerance: float = 2.0,
        step: float = 10.0,
    ) -> Tuple[bool, float, str]:
        """
        Mengecek apakah harga saat ini berada di zona level psikologis ($2.0 toleransi).
        """
        levels = cls.get_nearest_levels(price, step=step)
        nearest = levels["nearest"]
        dist = abs(price - nearest)
        is_near = dist <= tolerance

        # Tandai level major ($50 kelipatan)
        is_major = (nearest % 50.0 == 0)
        desc = f"Level {'Mayor ' if is_major else ''}${nearest:.0f} (Jarak: {dist:.2f})"
        return is_near, nearest, desc


# --------------------------------------------------------------------------- #
# 4. M5 Confluence & Sniping Trigger
# --------------------------------------------------------------------------- #
@dataclass
class M5ConfluenceResult:
    is_triggered: bool
    spread_ok: bool
    spread_atr_ratio: float
    vwap_aligned: bool
    vwap_price: float
    near_round_number: bool
    round_number_desc: str
    rejection_detected: bool
    score_boost: float  # -0.30 s/d +0.35
    summary: str


class M5ConfluenceTrigger:
    """
    Evaluasi terpadu M5 untuk mengonfirmasi timing eksekusi sinyal M15.
    """

    @staticmethod
    def evaluate_confluence(
        candles_m5: List[Candle],
        proposed_direction: TradeDirection,
        current_spread_points: float = 20.0,
        point_value: float = 0.01,
    ) -> M5ConfluenceResult:
        if not candles_m5 or len(candles_m5) < 10:
            # Fallback jika data M5 belum cukup
            return M5ConfluenceResult(
                is_triggered=True,
                spread_ok=True,
                spread_atr_ratio=0.15,
                vwap_aligned=True,
                vwap_price=0.0,
                near_round_number=False,
                round_number_desc="N/A",
                rejection_detected=False,
                score_boost=0.0,
                summary="M5 data belum cukup (<10 candle), bypass confluence.",
            )

        last_candle = candles_m5[-1]
        close_price = float(last_candle.close)

        # 1. Hitung ATR M5
        highs = np.array([c.high for c in candles_m5[-15:]], dtype=float)
        lows = np.array([c.low for c in candles_m5[-15:]], dtype=float)
        prev_closes = np.array([c.close for c in candles_m5[-16:-1]], dtype=float)

        tr = np.maximum(highs - lows, np.maximum(np.abs(highs - prev_closes), np.abs(lows - prev_closes)))
        atr_m5 = float(np.mean(tr)) if len(tr) > 0 else 2.5

        # 2. Cek Spread / ATR
        spread_ok, spread_msg, spread_ratio = SpreadAtrGuard.evaluate(
            current_spread_points=current_spread_points,
            atr_m5=atr_m5,
            point_value=point_value,
            max_spread_atr_ratio=0.40,
        )

        # 3. Cek VWAP Intraday
        vwap_ok, vwap_msg, vwap_val = VWAPEngine.get_vwap_confluence(
            candles_m5=candles_m5,
            current_price=close_price,
            proposed_direction=proposed_direction,
        )

        # 4. Cek Level Psikologis
        near_rn, rn_val, rn_desc = RoundNumberLevels.is_near_round_number(close_price, tolerance=2.0)

        # 5. Cek Micro Rejection Candle M5 (Pinbar / Rejection Wick)
        body = abs(last_candle.close - last_candle.open)
        upper_wick = last_candle.high - max(last_candle.close, last_candle.open)
        lower_wick = min(last_candle.close, last_candle.open) - last_candle.low
        candle_range = last_candle.high - last_candle.low

        rejection_detected = False
        if candle_range > 0:
            if proposed_direction == TradeDirection.BUY:
                # Lower wick panjang (rejection ke bawah)
                if lower_wick >= (1.5 * max(body, 0.1)) or (last_candle.close > last_candle.open and lower_wick > upper_wick):
                    rejection_detected = True
            else:
                # Upper wick panjang (rejection ke atas)
                if upper_wick >= (1.5 * max(body, 0.1)) or (last_candle.close < last_candle.open and upper_wick > lower_wick):
                    rejection_detected = True

        # Kalkulasi Score Boost
        boost = 0.0
        if spread_ok:
            boost += 0.10
        else:
            boost -= 0.35  # Penalti besar kalau spread bahaya

        if vwap_ok:
            boost += 0.15
        if near_rn:
            boost += 0.05
        if rejection_detected:
            boost += 0.10

        # Keputusan Trigger: Wajib Spread OK
        is_triggered = spread_ok

        summary = f"M5 Confluence: Spread={'OK' if spread_ok else 'WARN'} ({spread_ratio*100:.1f}%) | VWAP={'OK' if vwap_ok else 'NO'} | RN={rn_desc} | Rejection={'YES' if rejection_detected else 'NO'}"

        return M5ConfluenceResult(
            is_triggered=is_triggered,
            spread_ok=spread_ok,
            spread_atr_ratio=round(spread_ratio, 3),
            vwap_aligned=vwap_ok,
            vwap_price=round(vwap_val, 2),
            near_round_number=near_rn,
            round_number_desc=rn_desc,
            rejection_detected=rejection_detected,
            score_boost=round(boost, 2),
            summary=summary,
        )
