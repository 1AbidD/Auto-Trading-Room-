"""
strategies/multi_strategy_engine.py
===================================
MultiStrategyEngine -- Orkestrator multi-strategi real-time yang mengelola
evaluasi berurutan dan eksekusi langsung ke broker MT5 dengan isolasi Magic Number
dan pelacakan performa terpisah per strategi.

Daftar 17 Strategi Terintegrasi:
    [1/17]  AI_ML              (ML Tabular / Fallback Heuristik)           [Magic: 990101]
    [2/17]  SNR                (Support & Resistance Rejection)            [Magic: 990102]
    [3/17]  FVG                (Fair Value Gap / Imbalance)                [Magic: 990103]
    [4/17]  ORDER_BLOCK        (Institutional Supply/Demand OB)           [Magic: 990104]
    [5/17]  LIQUIDITY          (Liquidity Sweep / Stop Hunt)               [Magic: 990105]
    [6/17]  ELLIOTT_WAVE       (Elliott Wave & Fibonacci Retracement)      [Magic: 990106]
    [7/17]  BOS_CHOCH          (Market Structure Shift & BOS)              [Magic: 990107]
    [8/17]  DIVERGENCE         (RSI & MACD Multi-Indicator Divergence)     [Magic: 990108]
    [9/17]  SESSION_BREAKOUT   (Asian Range Breakout London/NY)            [Magic: 990109]
    [10/17] DXY_CORRELATION    (US Dollar Strength Inverse/Direct Filter)  [Magic: 990110]
    [11/17] BB_MEAN_REVERSION  (Bollinger Bands Overextension Reversal)    [Magic: 990111]
    [12/17] PREMIUM_DISCOUNT   (SMC Premium/Discount 50% Equilibrium)      [Magic: 990112]
    [13/17] FIBONACCI_RETRACE  (Golden Pocket 61.8%-78.6% Retracement)     [Magic: 990113]
    [14/17] ICT_KILLZONE       (London & NY Open Liquidity Windows)        [Magic: 990114]
    [15/17] CANDLE_PATTERN     (Pin Bar, Engulfing, Morning/Evening Star)  [Magic: 990115]
    [16/17] DONCHIAN_BREAKOUT  (Turtle Trading 20-Period High/Low Break)   [Magic: 990116]
    [17/17] ICHIMOKU_CLOUD     (Kumo Cloud Breakout & TK Crossover)        [Magic: 990117]
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol

from core.execution_engine import ExecutionEngine, OrderResult, OrderSendError
from core.strategy_trust_manager import StrategyTrustManager
from core.feature_engine import FeatureSnapshot
from core.macro_filter import MacroTrendFilter, MacroBiasResult
from core.m5_sniper import M5ConfluenceTrigger, M5ConfluenceResult
from core.mt5_connector import Candle
from core.risk_manager import ComplianceGuard, NewsEvent, RiskManager, TradeBlockedError, TradeDirection
from core.trade_tracker import TradeOutcomeTracker
from core.dynamic_router import DynamicStrategyRouter
from config.strategy_presets import build_strategy_instance, load_strategy_presets
from strategies.base import StrategyProvider, StrategySignal


logger = logging.getLogger("multi_strategy_engine")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


STRATEGY_MAGIC_NUMBERS = {
    "AI_ML": 990101,
    "SNR": 990102,
    "FVG": 990103,
    "ORDER_BLOCK": 990104,
    "LIQUIDITY": 990105,
    "ELLIOTT_WAVE": 990106,
    "BOS_CHOCH": 990107,
    "DIVERGENCE": 990108,
    "SESSION_BREAKOUT": 990109,
    "DXY_CORRELATION": 990110,
    "BB_MEAN_REVERSION": 990111,
    "PREMIUM_DISCOUNT": 990112,
    "FIBONACCI_RETRACE": 990113,
    "ICT_KILLZONE": 990114,
    "CANDLE_PATTERN": 990115,
    "DONCHIAN_BREAKOUT": 990116,
    "ICHIMOKU_CLOUD": 990117,
}


class SignalProvider(Protocol):
    def generate_signal(self, snapshot: FeatureSnapshot, symbol: str) -> Any: ...


class MultiStrategyEngine:
    """Orkestrator eksekusi real-time 17 multi-strategi."""

    def __init__(
        self,
        execution_engine: ExecutionEngine,
        risk_manager: RiskManager,
        compliance_guard: ComplianceGuard,
        signal_provider: Optional[SignalProvider] = None,
        trade_tracker: Optional[TradeOutcomeTracker] = None,
        news_events_provider: Optional[Callable[[], List[NewsEvent]]] = None,
        max_positions_per_strategy: int = 1,
        strategy_params: Optional[Dict[str, Dict[str, Any]]] = None,
    ):
        self.execution_engine = execution_engine
        self.risk_manager = risk_manager
        self.compliance_guard = compliance_guard
        self.signal_provider = signal_provider
        self.trade_tracker = trade_tracker
        self.news_events_provider = news_events_provider or (lambda: [])
        self.max_positions_per_strategy = max_positions_per_strategy
        self.enable_ai_router: bool = False
        self.dynamic_router = DynamicStrategyRouter()
        self.trust_manager = StrategyTrustManager()
        self.macro_filter = MacroTrendFilter()
        self.m5_trigger = M5ConfluenceTrigger()

        # Daftar 16 strategi modul teknikal (dimuat dengan parameter preset/default)
        presets = strategy_params if strategy_params is not None else load_strategy_presets()
        self.strategy_params = presets
        self.strategies: Dict[str, StrategyProvider] = {
            strat_name: build_strategy_instance(strat_name, presets.get(strat_name))
            for strat_name in [
                "SNR", "FVG", "ORDER_BLOCK", "LIQUIDITY", "ELLIOTT_WAVE",
                "BOS_CHOCH", "DIVERGENCE", "SESSION_BREAKOUT", "DXY_CORRELATION",
                "BB_MEAN_REVERSION", "PREMIUM_DISCOUNT", "FIBONACCI_RETRACE",
                "ICT_KILLZONE", "CANDLE_PATTERN", "DONCHIAN_BREAKOUT", "ICHIMOKU_CLOUD"
            ]
        }

        # Status aktif tiap strategi (17 total)
        self.strategy_states: Dict[str, bool] = {
            "AI_ML": True,
            "SNR": True,
            "FVG": True,
            "ORDER_BLOCK": True,
            "LIQUIDITY": True,
            "ELLIOTT_WAVE": True,
            "BOS_CHOCH": True,
            "DIVERGENCE": True,
            "SESSION_BREAKOUT": True,
            "DXY_CORRELATION": True,
            "BB_MEAN_REVERSION": True,
            "PREMIUM_DISCOUNT": True,
            "FIBONACCI_RETRACE": True,
            "ICT_KILLZONE": True,
            "CANDLE_PATTERN": True,
            "DONCHIAN_BREAKOUT": True,
            "ICHIMOKU_CLOUD": True,
        }

    def set_strategy_enabled(self, strategy_name: str, enabled: bool) -> None:
        if strategy_name in self.strategy_states:
            self.strategy_states[strategy_name] = enabled
            logger.info(f"Strategi '{strategy_name}' status diubah menjadi: {'ENABLED' if enabled else 'DISABLED'}")

    def evaluate_and_execute_all(
        self,
        candles: List[Candle],
        symbol: str,
        snapshot: FeatureSnapshot,
        equity: float,
        previous_close: float,
        candles_m5: Optional[List[Candle]] = None,
        candles_d1: Optional[List[Candle]] = None,
        current_spread_points: float = 20.0,
    ) -> List[OrderResult]:
        """
        Evaluasi berurutan ke-17 strategi pada setiap candle close dengan
        integrasi 3-Dimensional (D1 Macro Bias, M15 Zone Setup, M5 Sniping Confluence).
        """
        executed_orders: List[OrderResult] = []
        open_positions = self.execution_engine.get_open_positions(symbol)

        current_symbol_direction: Optional[TradeDirection] = None
        if open_positions:
            current_symbol_direction = open_positions[0].direction

        magic_counts: Dict[int, int] = {}
        for pos in open_positions:
            raw_pos = self.execution_engine.mt5.positions_get(ticket=pos.ticket)
            if raw_pos:
                m = getattr(raw_pos[0], "magic", 0)
                if m:
                    magic_counts[m] = magic_counts.get(m, 0) + 1

        # 1. Evaluasi Makro D1
        macro_bias: Optional[MacroBiasResult] = None
        if candles_d1:
            macro_bias = self.macro_filter.evaluate_daily_bias(candles_d1)

        pipeline = [
            "AI_ML", "SNR", "FVG", "ORDER_BLOCK", "LIQUIDITY", "ELLIOTT_WAVE",
            "BOS_CHOCH", "DIVERGENCE", "SESSION_BREAKOUT", "DXY_CORRELATION", "BB_MEAN_REVERSION",
            "PREMIUM_DISCOUNT", "FIBONACCI_RETRACE", "ICT_KILLZONE", "CANDLE_PATTERN",
            "DONCHIAN_BREAKOUT", "ICHIMOKU_CLOUD"
        ]
        total_strats = len(pipeline)

        active_pipeline = pipeline
        detection = None
        if self.enable_ai_router:
            detection, routed_active, filtered_out = self.dynamic_router.route_strategies(
                snapshot=snapshot,
                close_price=previous_close,
                manual_enabled=self.strategy_states,
                enable_ai_autopilot=True,
            )
            active_pipeline = [s for s in pipeline if s in routed_active]
            logger.info(
                f"🤖 [AI ROUTER FASE 2: {detection.regime.value}] {detection.description} | "
                f"Aktif ({len(active_pipeline)}): {active_pipeline} | Difilter ({len(filtered_out)}): {filtered_out}"
            )

        logger.info(
            f"=== [CANDLE CLOSE: {symbol}] Memulai Pemindaian Multistrategi ({total_strats} Strategi) ==="
        )

        detected_signals: List[Tuple[str, StrategySignal]] = []

        for idx, strat_name in enumerate(pipeline, start=1):
            is_enabled = self.strategy_states.get(strat_name, True)
            magic = STRATEGY_MAGIC_NUMBERS.get(strat_name, 990100)

            if not is_enabled:
                logger.info(f"[{idx:2d}/{total_strats}] {strat_name:<18}: [DISABLED] Dilewati oleh user")
                continue

            # --- Check Trust & Jail Status (Rewards & Punishment System) ---
            can_live, jail_msg = self.trust_manager.can_trade_live(strat_name)
            if not can_live:
                logger.warning(
                    f"[{idx:2d}/{total_strats}] {strat_name:<18}: [🔒 DI PENJARA / SHADOW MODE] {jail_msg}"
                )
                continue

            if self.enable_ai_router and strat_name not in active_pipeline:
                logger.info(f"[{idx:2d}/{total_strats}] {strat_name:<18}: [AI FILTERED] Tidak direkomendasikan untuk rezim saat ini")
                continue

            signal: Optional[StrategySignal] = None
            try:
                if strat_name == "AI_ML":
                    if self.signal_provider is not None:
                        ai_dec = self.signal_provider.generate_signal(snapshot, symbol)
                        signal = StrategySignal(
                            strategy_name="AI_ML",
                            direction=ai_dec.direction,
                            reason=ai_dec.reason,
                            confidence=ai_dec.confidence,
                        )
                    else:
                        signal = StrategySignal("AI_ML", None, "Signal provider belum diinisialisasi")
                else:
                    strategy_obj = self.strategies.get(strat_name)
                    if strategy_obj is not None:
                        signal = strategy_obj.generate_signal(candles, symbol)
                    else:
                        signal = StrategySignal(strat_name, None, "Modul strategi tidak ditemukan")
            except Exception as e:
                logger.error(f"[{idx:2d}/{total_strats}] {strat_name:<18}: ERROR evaluasi -> {e}")
                continue

            if signal is None or signal.direction is None:
                if signal:
                    logger.info(f"[{idx:2d}/{total_strats}] {strat_name:<18}: HOLD | {signal.reason}")
                continue

            conf_txt = f" (Conf: {signal.confidence * 100:.0f}%)" if signal.confidence is not None else ""
            logger.info(
                f"[{idx:2d}/{total_strats}] {strat_name:<18}: >>> {signal.direction.value}{conf_txt} <<< | {signal.reason}"
            )
            detected_signals.append((strat_name, signal))

        # 2. Evaluasi M5 Confluence untuk Sinyal Awal (jika data M5 tersedia)
        m5_initial_confluence: Optional[M5ConfluenceResult] = None
        if candles_m5 and detected_signals:
            first_dir = detected_signals[0][1].direction
            if first_dir:
                m5_initial_confluence = self.m5_trigger.evaluate_confluence(
                    candles_m5=candles_m5,
                    proposed_direction=first_dir,
                    current_spread_points=current_spread_points,
                )

        # --- Directional Consensus & Weighted Priority Ranking ---
        from core.signal_prioritizer import SignalConsensusPrioritizer
        consensus_dir, prioritized_candidates, conflict_rejected = SignalConsensusPrioritizer.prioritize_signals(
            detected_signals=detected_signals,
            trust_manager=self.trust_manager,
            snapshot=snapshot,
            current_regime=detection.regime if (self.enable_ai_router and detection) else None,
            recommended_strategies=active_pipeline if self.enable_ai_router else None,
            macro_bias=macro_bias,
            m5_confluence=m5_initial_confluence,
        )

        for cr in conflict_rejected:
            logger.warning(
                f"  ⚖️ [CONFLICT REJECTED] [{cr.strategy_name}] {cr.signal.direction.value} DIBATALKAN: {cr.rejection_reason}"
            )

        for cand in prioritized_candidates:
            strat_name = cand.strategy_name
            signal = cand.signal
            magic = STRATEGY_MAGIC_NUMBERS.get(strat_name, 990100)

            current_strat_count = magic_counts.get(magic, 0)
            if current_strat_count >= self.max_positions_per_strategy:
                logger.info(
                    f"  -> [{strat_name}] Sudah mencapai batas maksimal {self.max_positions_per_strategy} posisi aktif "
                    f"di MT5 ({current_strat_count}/{self.max_positions_per_strategy} order). Menunggu sebagian posisi selesai."
                )
                continue

            if current_symbol_direction is not None and signal.direction != current_symbol_direction:
                logger.warning(
                    f"  -> [{strat_name}] Sinyal {signal.direction.value} DIBLOKIR: Sudah ada posisi terbuka searah "
                    f"{current_symbol_direction.value}. Sesuai regulasi Clause 26 HFM, hedging berlawanan dicegah."
                )
                continue

            # --- M5 Spread & Sniping Guard Check ---
            if candles_m5:
                cand_m5_res = self.m5_trigger.evaluate_confluence(
                    candles_m5=candles_m5,
                    proposed_direction=signal.direction,
                    current_spread_points=current_spread_points,
                )
                if not cand_m5_res.spread_ok:
                    logger.warning(
                        f"  -> 🚨 [M5 SPREAD GUARD BLOCKED] Sinyal {signal.direction.value} [{strat_name}] DITAHAN: "
                        f"Spread terlalu lebar ({cand_m5_res.spread_atr_ratio*100:.1f}% dari ATR M5). "
                        f"Menghindari kerugian akibat pelebaran spread broker."
                    )
                    continue

            # --- Universal AI Master Gate Verification (47.000 Candle Intelligence) ---
            ai_approved = True
            ai_conf_score: Optional[float] = signal.confidence
            if self.signal_provider is not None:
                try:
                    ai_eval = self.signal_provider.generate_signal(snapshot, symbol)
                    if ai_eval is not None and ai_eval.confidence is not None:
                        ai_conf_score = ai_eval.confidence
                        # Jika AI memprediksi arah berlawanan atau HOLD dengan kepastian tinggi:
                        if ai_eval.direction is not None and ai_eval.direction != signal.direction and ai_eval.confidence >= 0.58:
                            logger.warning(
                                f"  -> 🚫 [AI MASTER GATE BLOCKED] Sinyal {signal.direction.value} [{strat_name}] DITOLAK: "
                                f"Otak AI mendeteksi momentum berlawanan ({ai_eval.direction.value} Conf: {ai_eval.confidence * 100:.1f}%). "
                                f"Menyelamatkan saldo dari potensi false breakout."
                            )
                            ai_approved = False
                except Exception as e:
                    logger.debug(f"AI Gate verification exception: {e}")

            if not ai_approved:
                continue

            comment_tag = f"[{strat_name[:7]}]"
            try:
                order_res = self.execution_engine.execute_signal(
                    symbol=symbol,
                    direction=signal.direction,
                    equity=equity,
                    atr_value=snapshot.atr,
                    news_events=self.news_events_provider(),
                    previous_close=previous_close,
                    magic_number=magic,
                    comment=comment_tag,
                )

                if order_res.success:
                    executed_orders.append(order_res)
                    magic_counts[magic] = magic_counts.get(magic, 0) + 1
                    current_symbol_direction = signal.direction

                    if self.trade_tracker is not None:
                        try:
                            self.trade_tracker.record_entry(
                                ticket=order_res.ticket,
                                symbol=symbol,
                                direction=signal.direction,
                                entry_price=order_res.price,
                                sl=order_res.sl,
                                tp=order_res.tp,
                                volume=order_res.volume,
                                snapshot=snapshot,
                                ml_confidence=signal.confidence,
                                signal_reason=f"[{strat_name}] {signal.reason}",
                                strategy_name=strat_name,
                                magic_number=magic,
                            )
                        except Exception as e:
                            logger.warning(f"Gagal mencatat trade tracker untuk {strat_name}: {e}")

                    logger.info(
                        f"  -> [{strat_name}] LIVE ORDER BERHASIL DIEKSEKUSI! Ticket: {order_res.ticket}, "
                        f"{signal.direction.value} {order_res.volume} lot @ {order_res.price:.5f}, "
                        f"SL={order_res.sl:.5f}, TP={order_res.tp:.5f}"
                    )
                else:
                    logger.warning(
                        f"  -> [{strat_name}] Order GAGAL dikirim: {order_res.retcode_description}"
                    )

            except TradeBlockedError as e:
                logger.warning(f"  -> [{strat_name}] Eksekusi DIBLOKIR Risk/Compliance: {e}")
            except OrderSendError as e:
                logger.error(f"  -> [{strat_name}] OrderSendError: {e}")
            except Exception as e:
                logger.error(f"  -> [{strat_name}] Error tak terduga saat eksekusi order: {e}")

        logger.info(
            f"=== [EVALUASI SELESAI] {len(executed_orders)} Order Baru Dieksekusi | "
            f"Total Posisi Terbuka: {len(open_positions) + len(executed_orders)} ==="
        )
        return executed_orders
