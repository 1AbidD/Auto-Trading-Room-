"""
core/signal_prioritizer.py
==========================
SignalConsensusPrioritizer -- Modul Konsensus Arah Pasar & Perankingan Kualitas Sinyal.

Mencegah masalah "siapa cepat dia dapat" pada loop berurutan dengan cara:
1. Batch Collection: Mengumpulkan seluruh sinyal dari 17 strategi pada candle yang sama.
2. Directional Consensus Voting: Memilih arah mayoritas (BUY vs SELL) berdasarkan bobot Trust Score & Confidence.
3. Conflict Resolution: Membatalkan sinyal minoritas yang berlawanan arah sebelum eksekusi broker HFM.
4. Weighted Priority Ranking: Mengurutkan sinyal dari skor tertinggi (Trust Score, Trend Alignment, Regime Fit, Real Profit History).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from core.feature_engine import FeatureSnapshot
from core.macro_filter import MacroBiasResult
from core.m5_sniper import M5ConfluenceResult
from core.regime_classifier import MarketRegimeType
from core.risk_manager import TradeDirection
from core.strategy_trust_manager import StrategyTrustManager
from strategies.base import StrategySignal


logger = logging.getLogger("signal_prioritizer")


@dataclass
class CandidateSignal:
    strategy_name: str
    signal: StrategySignal
    trust_score: float
    confidence: float
    bandit_theta: float
    is_trend_aligned: bool
    is_regime_aligned: bool
    has_positive_pnl: bool
    priority_score: float
    is_macro_aligned: bool = False
    m5_confluence_summary: Optional[str] = None
    rejection_reason: Optional[str] = None


class SignalConsensusPrioritizer:
    """Modul Konsensus Arah Mayoritas dan Perankingan Prioritas Sinyal."""

    @staticmethod
    def prioritize_signals(
        detected_signals: List[Tuple[str, StrategySignal]],
        trust_manager: StrategyTrustManager,
        snapshot: FeatureSnapshot,
        current_regime: Optional[MarketRegimeType] = None,
        recommended_strategies: Optional[List[str]] = None,
        macro_bias: Optional[MacroBiasResult] = None,
        m5_confluence: Optional[M5ConfluenceResult] = None,
    ) -> Tuple[Optional[TradeDirection], List[CandidateSignal], List[CandidateSignal]]:
        """
        Menganalisis seluruh sinyal dalam satu candle, menentukan konsensus arah,
        dan mengurutkan kandidat sinyal terbaik.

        Returns:
            - consensus_direction: TradeDirection.BUY, TradeDirection.SELL, atau None
            - prioritized_candidates: List[CandidateSignal] terurut dari skor tertinggi (searah konsensus)
            - conflict_rejected: List[CandidateSignal] yang dibatalkan karena melawan konsensus
        """
        if not detected_signals:
            return None, [], []

        recommended_set = set(recommended_strategies or [])
        buy_candidates: List[CandidateSignal] = []
        sell_candidates: List[CandidateSignal] = []
        buy_weight_total = 0.0
        sell_weight_total = 0.0

        ema_fast = getattr(snapshot, "ema_fast", 0.0)
        ema_slow = getattr(snapshot, "ema_slow", 0.0)
        ema_trend = getattr(snapshot, "ema_trend", 0.0)
        close_p = getattr(snapshot, "close", 0.0)

        is_bullish_htf = (ema_fast > ema_slow) and (close_p > ema_trend)
        is_bearish_htf = (ema_fast < ema_slow) and (close_p < ema_trend)

        for strat_name, sig in detected_signals:
            if sig.direction is None:
                continue

            dossier = trust_manager.dossiers.get(strat_name)
            trust_score = dossier.trust_score if dossier else 100.0
            net_profit = dossier.net_profit if dossier else 0.0
            confidence = sig.confidence if sig.confidence is not None else 0.70

            # Multi-Armed Bandit: Draw Sampel Probabilitas Kemenangan dari Distribusi Beta(alpha, beta)
            sampled_theta = trust_manager.sample_thompson_probability(strat_name)

            # 1. Cek Keselarasan Tren Mayoritas M15
            is_trend_aligned = False
            if sig.direction == TradeDirection.BUY and is_bullish_htf:
                is_trend_aligned = True
            elif sig.direction == TradeDirection.SELL and is_bearish_htf:
                is_trend_aligned = True

            # 2. Cek Keselarasan Rezim AI
            is_regime_aligned = strat_name in recommended_set

            # 3. Cek Keselarasan Tren Makro Daily (D1)
            is_macro_aligned = False
            macro_multiplier = 1.0
            if macro_bias is not None:
                if sig.direction == TradeDirection.BUY:
                    if macro_bias.is_bullish_favored:
                        is_macro_aligned = True
                        macro_multiplier = 1.0 + max(0.0, macro_bias.direction_score * 0.35)
                    elif macro_bias.is_bearish_favored:
                        macro_multiplier = max(0.50, 1.0 - abs(macro_bias.direction_score) * 0.40)
                elif sig.direction == TradeDirection.SELL:
                    if macro_bias.is_bearish_favored:
                        is_macro_aligned = True
                        macro_multiplier = 1.0 + max(0.0, abs(macro_bias.direction_score) * 0.35)
                    elif macro_bias.is_bullish_favored:
                        macro_multiplier = max(0.50, 1.0 - macro_bias.direction_score * 0.40)

            # 4. Multiplier M5 Confluence
            m5_multiplier = 1.0
            if m5_confluence is not None:
                m5_multiplier = max(0.50, 1.0 + m5_confluence.score_boost)

            # 5. Hitung Skor Prioritas Kualitas (Multi-Armed Bandit Weighted Score)
            # Basis: (Trust Factor 35% + Thompson Sampling 65%) * Confidence
            bandit_factor = (0.35 * (trust_score / 100.0)) + (0.65 * (sampled_theta * 2.0))
            base_score = bandit_factor * confidence

            # Terapkan Multiplier
            if is_trend_aligned:
                base_score *= 1.30
            if is_regime_aligned:
                base_score *= 1.20
            if net_profit > 0:
                base_score *= 1.15

            base_score *= macro_multiplier
            base_score *= m5_multiplier

            candidate = CandidateSignal(
                strategy_name=strat_name,
                signal=sig,
                trust_score=trust_score,
                confidence=confidence,
                bandit_theta=sampled_theta,
                is_trend_aligned=is_trend_aligned,
                is_regime_aligned=is_regime_aligned,
                has_positive_pnl=(net_profit > 0),
                is_macro_aligned=is_macro_aligned,
                m5_confluence_summary=m5_confluence.summary if m5_confluence else None,
                priority_score=round(base_score, 3),
            )

            if sig.direction == TradeDirection.BUY:
                buy_candidates.append(candidate)
                buy_weight_total += base_score
            elif sig.direction == TradeDirection.SELL:
                sell_candidates.append(candidate)
                sell_weight_total += base_score

        # 4. Tentukan Arah Konsensus Pasar (Directional Consensus)
        consensus_direction: Optional[TradeDirection] = None
        prioritized_candidates: List[CandidateSignal] = []
        conflict_rejected: List[CandidateSignal] = []

        if buy_candidates and not sell_candidates:
            consensus_direction = TradeDirection.BUY
            prioritized_candidates = buy_candidates
        elif sell_candidates and not buy_candidates:
            consensus_direction = TradeDirection.SELL
            prioritized_candidates = sell_candidates
        elif buy_candidates and sell_candidates:
            # Terjadi Konflik Sinyal BUY vs SELL di Candle yang Sama!
            logger.warning(
                f"⚖️ [KONSENSUS SINYAL] Konflik Terdeteksi! BUY (Total Bobot: {buy_weight_total:.2f}, {len(buy_candidates)} strat) "
                f"vs SELL (Total Bobot: {sell_weight_total:.2f}, {len(sell_candidates)} strat)"
            )

            if buy_weight_total >= sell_weight_total:
                consensus_direction = TradeDirection.BUY
                prioritized_candidates = buy_candidates
                for sc in sell_candidates:
                    sc.rejection_reason = (
                        f"Kalah Konsensus: Bobot BUY ({buy_weight_total:.2f}) lebih dominan dibanding SELL ({sell_weight_total:.2f})"
                    )
                    conflict_rejected.append(sc)
            else:
                consensus_direction = TradeDirection.SELL
                prioritized_candidates = sell_candidates
                for bc in buy_candidates:
                    bc.rejection_reason = (
                        f"Kalah Konsensus: Bobot SELL ({sell_weight_total:.2f}) lebih dominan dibanding BUY ({buy_weight_total:.2f})"
                    )
                    conflict_rejected.append(bc)

        # 5. Urutkan Kandidat Pemenang Konsensus dari Skor Tertinggi ke Terendah
        prioritized_candidates.sort(key=lambda c: c.priority_score, reverse=True)

        return consensus_direction, prioritized_candidates, conflict_rejected
