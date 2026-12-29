"""
strategies/observer.py
=========================
MultiStrategyObserver -- jalankan SEMUA strategi terdaftar tiap candle
close, catat hasilnya ke CSV. OBSERVE-ONLY -- TIDAK PERNAH mengirim order.

Ini dipanggil MainLoop secara TAMBAHAN, paralel dengan sinyal live trading
yang sudah ada (LocalAIEngine/EmaCrossoverSignalProvider tetap jalan
seperti biasa dan tetap satu-satunya yang bisa mengeksekusi order asli).

Setelah data terkumpul cukup lama (rencana: ~1 bulan), baru dianalisis
offline untuk menghitung win rate tiap strategi per kondisi market
(trend/volatility/session) -- itu Tahap 4 di roadmap, menyusul setelah
data ini benar-benar terkumpul.
"""

from __future__ import annotations

import csv
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from core.feature_engine import FeatureSnapshot
from core.mt5_connector import Candle
from strategies.base import StrategyProvider, compute_market_regime


logger = logging.getLogger("strategy_observer")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


CSV_COLUMNS = [
    "time", "symbol", "strategy_name", "direction", "confidence", "reason",
    "trend_regime", "volatility_regime", "session_regime", "close", "atr",
]


class MultiStrategyObserver:
    """Jalankan banyak strategi tiap candle close, log SEMUA hasilnya (observe-only)."""

    def __init__(
        self,
        strategies: List[StrategyProvider],
        output_path: str = "ml_pipeline/data/strategy_signals.csv",
    ):
        self.strategies = strategies
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.output_path.exists():
            with open(self.output_path, "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(CSV_COLUMNS)

    # ------------------------------------------------------------------ #
    def observe(
        self,
        candles: List[Candle],
        symbol: str,
        snapshot: FeatureSnapshot,
        atr_history: List[float],
    ) -> None:
        """
        Jalankan semua strategi terdaftar untuk candle yang baru closed,
        log hasil masing-masing (termasuk yang HOLD) ke CSV.
        """
        regime = compute_market_regime(
            candles, snapshot.ema_fast, snapshot.ema_slow, snapshot.ema_trend,
            snapshot.close, snapshot.atr, atr_history,
        )

        rows = []
        for strategy in self.strategies:
            try:
                signal = strategy.generate_signal(candles, symbol)
            except Exception as e:
                logger.warning(f"Strategi '{getattr(strategy, 'name', '?')}' error, dilewati: {e}")
                continue

            rows.append([
                datetime.now(timezone.utc).isoformat(),
                symbol,
                signal.strategy_name,
                signal.direction.value if signal.direction else "HOLD",
                signal.confidence if signal.confidence is not None else "",
                signal.reason,
                regime.trend,
                regime.volatility,
                regime.session,
                snapshot.close,
                snapshot.atr,
            ])

            if signal.direction is not None:
                logger.info(
                    f"[OBSERVE-ONLY, TIDAK DIEKSEKUSI] {signal.strategy_name}: "
                    f"{signal.direction.value} -- {signal.reason}"
                )

        if rows:
            with open(self.output_path, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows(rows)


# --------------------------------------------------------------------------- #
# Simulasi manual (jalankan: python -m strategies.observer)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    import random

    random.seed(1)

    from strategies.fvg import FVGStrategy
    from strategies.snr import SNRStrategy

    def make_candles(n: int, base_price: float = 2400.0) -> List[Candle]:
        candles = []
        price = base_price
        t = 1_710_000_000
        for i in range(n):
            drift = random.uniform(-0.4, 0.5)
            open_p = price
            close = price + drift
            high = max(open_p, close) + random.uniform(0, 0.5)
            low = min(open_p, close) - random.uniform(0, 0.5)
            candles.append(Candle(time=t + i * 900, open=open_p, high=high, low=low, close=close,
                                   tick_volume=100, spread=2, real_volume=0))
            price = close
        return candles

    candles = make_candles(80)
    snapshot = FeatureSnapshot(
        time=candles[-1].time, close=candles[-1].close, ema_fast=2401.0, ema_slow=2398.0,
        ema_trend=2395.0, rsi=55.0, atr=3.5, ema_fast_above_slow=True, price_above_trend_ema=True,
    )
    atr_history = [3.0 + random.uniform(-0.5, 0.5) for _ in range(30)]

    observer = MultiStrategyObserver(
        strategies=[SNRStrategy(), FVGStrategy()],
        output_path="/tmp/test_strategy_signals.csv",
    )

    print("=== Jalankan observer untuk 5 candle close berturut-turut ===")
    for i in range(5):
        sub_candles = candles[: 60 + i]
        observer.observe(sub_candles, "XAUUSD", snapshot, atr_history)

    import pandas as pd
    df = pd.read_csv("/tmp/test_strategy_signals.csv")
    print(f"\nTotal baris tercatat: {len(df)}")
    print(df[["strategy_name", "direction", "trend_regime", "volatility_regime", "session_regime"]])

    assert len(df) == 10  # 2 strategi x 5 candle
    print("\nSanity check LULUS: semua strategi ke-log tiap candle, tidak ada order dieksekusi.")