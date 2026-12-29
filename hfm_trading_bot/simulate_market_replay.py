"""
simulate_market_replay.py
=========================
Simulasi Pasar XAUUSD Nyata (Market Replay Simulator) dengan:
1. 17 Strategi Terintegrasi (SMC + Price Action + Momentum + Trend)
2. Qwen 2.5 3B High-Stakes Survival Reasoning
3. Dedicated LLM Rewards & Punishment Scorecard
4. Multi-Dimensional Root Cause Failure Diagnosis (8 Kategori)
5. Dynamic Parameter Auto-Tuning & Confluence Synergy Matrix
6. Virtual Shadow Mode Rehabilitation untuk Strategi di Penjara
7. Tangga Kunci Profit Multi-Tier (+50rb -> +150rb)
"""

import sys
import time
import json
import random
import logging
import argparse
from pathlib import Path
import pandas as pd
import numpy as np

# Force UTF-8 on Windows Console
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from ai_engine.local_ai_engine import LocalAIEngine, AIEngineConfig, ONNXSignalModel, OllamaClient
from core.feature_engine import FeatureEngine, FeatureSnapshot
from core.strategy_trust_manager import StrategyTrustManager
from core.continuous_learning_brain import ContinuousLearningBrain
from core.risk_manager import RiskManager, RiskConfig, TradeDirection, OpenPosition
from core.mt5_connector import Candle
from config.strategy_presets import build_strategy_instance, load_strategy_presets

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("simulator")


def run_simulation(bars_count: int = 50, start_idx: int = -1, delay_seconds: float = 0.15, reset_trust: bool = False):
    print("=" * 75)
    print(">>> MEMULAI SIMULASI PASAR XAUUSD (17 STRATEGI + HIGH-STAKES LLM SURVIVAL) <<<")
    print("=" * 75)

    csv_path = Path("ml_pipeline/data/XAUUSD_M15.csv")
    if not csv_path.exists():
        print(f"Error: {csv_path} tidak ditemukan!")
        return

    df_raw = pd.read_csv(csv_path)
    total_candles = len(df_raw)

    warmup = 60
    if start_idx < 0:
        max_start = total_candles - (bars_count + warmup) - 1
        start_idx = random.randint(warmup, max(warmup, max_start))

    end_idx = min(total_candles, start_idx + bars_count + warmup)
    df_slice = df_raw.iloc[start_idx:end_idx].reset_index(drop=True)

    print(f"Memilih era pasar XAUUSD: Bar #{start_idx:,} s/d #{end_idx:,} dari total {total_candles:,} candle.")
    print(f"Menguji {bars_count} candle aktif dengan 17 strategi & nalar Qwen 2.5 3B (Survival Mode)...\n")

    fe = FeatureEngine()
    trust_mgr = StrategyTrustManager()
    if reset_trust:
        from core.strategy_trust_manager import ALL_STRATEGIES, StrategyDossier
        for strat in ALL_STRATEGIES:
            trust_mgr.dossiers[strat] = StrategyDossier(strategy_name=strat, trust_score=100.0, in_jail=False)
        trust_mgr.save_state()
        print("⚡ [RESET TRUST] Seluruh 17 strategi direset ke Skor 100.0 dan dibebaskan dari karantina!")
    
    brain = ContinuousLearningBrain()
    risk_mgr = RiskManager(RiskConfig(risk_reward_ratio=3.0, fixed_sl_points=500.0, fixed_tp_points=1500.0))
    ollama_client = OllamaClient(model="qwen2.5:3b", timeout_seconds=30.0)

    presets = load_strategy_presets()
    strategy_names = [
        "ORDER_BLOCK", "LIQUIDITY", "BOS_CHOCH", "FVG", "PREMIUM_DISCOUNT",
        "FIBONACCI_RETRACE", "ICT_KILLZONE", "SNR", "CANDLE_PATTERN",
        "DONCHIAN_BREAKOUT", "DIVERGENCE", "SESSION_BREAKOUT",
        "BB_MEAN_REVERSION", "ICHIMOKU_CLOUD", "ELLIOTT_WAVE", "DXY_CORRELATION"
    ]
    active_strategies = {
        name: build_strategy_instance(name, presets.get(name)) for name in strategy_names
    }

    simulated_balance = 10_000_000.0
    open_positions: list[tuple[OpenPosition, str]] = []
    rejected_shadow_positions: list[dict] = []
    closed_trades = []

    for i in range(warmup, len(df_slice)):
        current_window = df_slice.iloc[:i+1]
        latest_row = current_window.iloc[-1]
        
        candles = []
        for _, r in current_window.iterrows():
            candles.append(Candle(
                time=int(r.get("time", 0)),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                tick_volume=int(r.get("tick_volume", 100)),
                spread=int(r.get("spread", 10)),
                real_volume=int(r.get("real_volume", 0)),
            ))

        features_df = fe.compute_features(candles)
        snapshot = fe.get_latest_snapshot(features_df)
        curr_price = snapshot.close
        bar_time = latest_row.get("time", f"Bar-{start_idx + i}")

        print(f"[{bar_time}] Candle: {curr_price:.2f} | RSI: {snapshot.rsi:.1f} | ATR: {snapshot.atr:.2f}")

        bar_high = float(latest_row.get("high", curr_price))
        bar_low = float(latest_row.get("low", curr_price))

        # A1. Trailing Stop / TP / SL untuk Posisi Terbuka Nyata
        remaining_positions = []
        for pos, strat_name in open_positions:
            eval_trailing_price = bar_high if pos.direction == TradeDirection.BUY else bar_low
            new_sl = risk_mgr.compute_trailing_stop(pos, eval_trailing_price, point=0.01, digits=2)
            if new_sl is not None:
                pos.sl = new_sl
                print(f"  [TANGGA PROFIT TERKUNCI] #{pos.ticket} [{strat_name}] {pos.direction.value}: SL naik ke {new_sl:.2f}!")

            hit_tp = (pos.direction == TradeDirection.BUY and bar_high >= pos.tp) or \
                     (pos.direction == TradeDirection.SELL and bar_low <= pos.tp)
            hit_sl = (pos.direction == TradeDirection.BUY and bar_low <= pos.sl) or \
                     (pos.direction == TradeDirection.SELL and bar_high >= pos.sl)

            if hit_tp or hit_sl:
                if hit_tp:
                    exit_price = pos.tp
                    is_win = True
                else:
                    exit_price = pos.sl
                    is_win = (exit_price > pos.price_open) if pos.direction == TradeDirection.BUY else (exit_price < pos.price_open)

                outcome = "WIN" if is_win else "LOSS"
                pnl = (exit_price - pos.price_open)*10000 if pos.direction == TradeDirection.BUY else (pos.price_open - exit_price)*10000
                simulated_balance += pnl
                print(f"  [TRADE CLOSED] #{pos.ticket} [{strat_name}] -> {outcome} | Exit: {exit_price:.2f} | PnL: Rp {pnl:,.0f} | Saldo: Rp {simulated_balance:,.0f}")
                
                # 1. Update Strategy Rewards / Punishment
                trust_mgr.record_trade_outcome(strat_name, outcome, pnl)
                
                # 2. Update LLM Survival Rewards / Punishment (+35 Poin Win / -30 Poin Loss)
                ollama_client.survival_tracker.record_trade_result(approved_by_llm=True, is_win=is_win, pnl=pnl)

                # 3. Diagnosa Kegagalan 8-Dimensi jika Rugi
                if not is_win:
                    trend_dir = "BULLISH_STRONG" if (snapshot.ema_fast > snapshot.ema_slow and curr_price > snapshot.ema_trend) else \
                                ("BEARISH_STRONG" if (snapshot.ema_fast < snapshot.ema_slow and curr_price < snapshot.ema_trend) else "SIDEWAYS")
                    brain.analyze_trade_loss(
                        strategy_name=strat_name,
                        trade_id=str(pos.ticket),
                        direction=pos.direction.value,
                        entry_price=pos.price_open,
                        exit_price=exit_price,
                        loss_amount=pnl,
                        atr_at_entry=snapshot.atr,
                        rsi_at_entry=snapshot.rsi,
                        trend_direction=trend_dir,
                    )
                closed_trades.append({"strat": strat_name, "outcome": outcome, "pnl": pnl})
            else:
                remaining_positions.append((pos, strat_name))
        open_positions = remaining_positions

        # A2. Shadow Verification untuk Sinyal yang Ditolak LLM (Evaluasi Penyelamat Modal vs Pengecut Melewatkan Peluang)
        remaining_shadow = []
        for rej in rejected_shadow_positions:
            is_buy = (rej["direction"] == TradeDirection.BUY)
            hit_tp = (is_buy and bar_high >= rej["tp"]) or (not is_buy and bar_low <= rej["tp"])
            hit_sl = (is_buy and bar_low <= rej["sl"]) or (not is_buy and bar_high >= rej["sl"])
            if hit_tp:
                print(f"  ⚠️ [LLM MISSED PROFIT DETECTED] Sinyal [{rej['strat']}] yang ditolak LLM ternyata HIT TP! LLM dihukum -15 Poin!")
                ollama_client.survival_tracker.record_trade_result(approved_by_llm=False, is_win=True, pnl=0.0, missed_win=True)
            elif hit_sl:
                print(f"  🛡️ [LLM SAVED LOSS CONFIRMED] Sinyal [{rej['strat']}] yang ditolak LLM terbukti HIT SL! LLM diberi reward +15 Poin!")
                ollama_client.survival_tracker.record_trade_result(approved_by_llm=False, is_win=False, pnl=0.0, missed_win=False)
            else:
                remaining_shadow.append(rej)
        rejected_shadow_positions = remaining_shadow

        # B. Check Strategy Signals
        if len(open_positions) < 2:
            detected_signals = []
            for strat_name, strat_obj in active_strategies.items():
                can_live, jail_reason = trust_mgr.can_trade_live(strat_name)
                if not can_live:
                    # Virtual Shadow Mode Testing untuk strategi di penjara
                    shadow_sig = strat_obj.generate_signal(candles, "XAUUSD")
                    if shadow_sig and shadow_sig.direction is not None:
                        is_shadow_win = (shadow_sig.direction == TradeDirection.BUY and bar_high > curr_price) or \
                                        (shadow_sig.direction == TradeDirection.SELL and bar_low < curr_price)
                        graduated = trust_mgr.record_shadow_outcome(strat_name, is_shadow_win)
                        if graduated:
                            print(f"  🕊️ [KELULUSAN REHABILITASI] {strat_name} lulus Shadow Mode dan kembali aktif!")
                    continue

                sig = strat_obj.generate_signal(candles, "XAUUSD")
                if sig and sig.direction is not None:
                    detected_signals.append((strat_name, sig))

            # Evaluasi Konsensus Arah & Perankingan Prioritas Sinyal
            from core.signal_prioritizer import SignalConsensusPrioritizer
            consensus_dir, prioritized_candidates, conflict_rejected = SignalConsensusPrioritizer.prioritize_signals(
                detected_signals=detected_signals,
                trust_manager=trust_mgr,
                snapshot=snapshot,
            )

            for cr in conflict_rejected:
                print(f"  ⚖️ [CONFLICT REJECTED] [{cr.strategy_name}] {cr.signal.direction.value} -> {cr.rejection_reason}")

            # Evaluasi Sinergi & Konfluensi jika ada 2+ sinyal searah
            if len(prioritized_candidates) >= 2:
                s1 = prioritized_candidates[0]
                s2 = prioritized_candidates[1]
                print(f"  🌟 [CONFLUENCE DETECTED] Sinergi Ganda: [{s1.strategy_name}] (Skor: {s1.priority_score}) + [{s2.strategy_name}] (Skor: {s2.priority_score}) searah {s1.signal.direction.value}!")
                brain.record_synergy_outcome(s1.strategy_name, s2.strategy_name, "PENDING", 0.0)

            for cand in prioritized_candidates:
                strat_name = cand.strategy_name
                sig = cand.signal
                # 1. Proteksi Aktif Otak AI (Continuous Learning Brain Guardrails)
                is_valid, guard_reason, adaptive_params = brain.validate_and_filter_signal(
                    strat_name, sig.direction.value, snapshot
                )
                if not is_valid:
                    print(f"  [BRAIN GUARD REJECTED] [{strat_name}] {sig.direction.value} -> {guard_reason}")
                    continue

                print(f"  [SIGNAL DETECTED] [{strat_name}] (Skor Prioritas: {cand.priority_score}) -> {sig.direction.value} ({sig.reason})")
                
                # 2. Konfirmasi Penalaran LLM Lokal (Proactive Alpha Trader Qwen 2.5 3B)
                sl, tp = risk_mgr.calculate_dynamic_sl_tp(
                    curr_price, snapshot.atr, sig.direction, atr_multiplier=adaptive_params["atr_multiplier"]
                )
                try:
                    llm_eval = ollama_client.confirm_signal(
                        symbol="XAUUSD",
                        direction=sig.direction,
                        snapshot=snapshot,
                        ml_confidence=sig.confidence or 0.75,
                        strategy_name=strat_name,
                    )
                    if not llm_eval["confirm"]:
                        print(f"  [LLM REJECTED] Qwen 2.5 3B Menolak: {llm_eval['reasoning']}")
                        rejected_shadow_positions.append({
                            "strat": strat_name,
                            "direction": sig.direction,
                            "entry": curr_price,
                            "sl": sl,
                            "tp": tp,
                            "ticket": 9000 + i,
                        })
                        continue
                    else:
                        print(f"  [LLM APPROVED] Qwen 2.5 3B Menyetujui: {llm_eval['reasoning']}")
                except Exception as e:
                    print(f"  [LLM FALLBACK]: {e}")

                # 3. Eksekusi Order dengan SL Adaptif Terkalibrasi
                risk_dist = abs(curr_price - sl)
                new_pos = OpenPosition(
                    ticket=1000 + i,
                    symbol="XAUUSD",
                    direction=sig.direction,
                    volume=0.01,
                    price_open=curr_price,
                    sl=sl,
                    tp=tp,
                    r_multiple_risk=risk_dist,
                )
                open_positions.append((new_pos, strat_name))
                print(f"  [ORDER EXECUTED] #{new_pos.ticket} [{strat_name}] {sig.direction.value} @ {curr_price:.2f} | SL: {sl:.2f} ({adaptive_params['atr_multiplier']}x ATR) | TP: {tp:.2f} (1:3 RR)")
                break

        time.sleep(delay_seconds)

    print("\n" + "=" * 75)
    print(">>> HASIL SIMULASI PASAR REPLAY SELESAI <<<")
    print(f"Total Trade Dieksekusi: {len(closed_trades)}")
    win_count = sum(1 for t in closed_trades if t['outcome'] == 'WIN')
    wr = (win_count / len(closed_trades) * 100) if closed_trades else 0.0
    print(f"Win Rate: {wr:.1f}% ({win_count} Win / {len(closed_trades) - win_count} Loss)")
    print(f"Saldo Akhir: Rp {simulated_balance:,.0f}")
    print(f"Skor Kelangsungan Hidup LLM: {ollama_client.survival_tracker.stats.survival_score:.1f}/200.0 ({ollama_client.survival_tracker.stats.status_label})")
    print("Catatan pembelajaran, rapor strategi, dan LLM survival scorecard telah diperbarui di Obsidian Vault!")
    print("=" * 75)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulasi Pasar Replay XAUUSD dengan Qwen 2.5 3B Survival")
    parser.add_argument("bars", type=int, nargs="?", default=50, help="Jumlah candle (default 50)")
    parser.add_argument("--start", type=int, default=-1, help="Index bar awal (-1 untuk acak)")
    parser.add_argument("--delay", type=float, default=0.1, help="Jeda antar bar dalam detik")
    parser.add_argument("--reset-trust", action="store_true", help="Reset skor trust semua strategi ke 100.0")
    args = parser.parse_args()

    run_simulation(bars_count=args.bars, start_idx=args.start, delay_seconds=args.delay, reset_trust=args.reset_trust)
