"""
scripts/tune_strategies_optuna.py
==================================
Bayesian Parameter Optimization untuk 16 Strategi Trading menggunakan Optuna.
Mengevaluasi ribuan kombinasi parameter pada data historis XAUUSD M15 (47.000 candle)
untuk menemukan konfigurasi parameter optimal dengan Sharpe Ratio, Win Rate, & Net PnL tertinggi.

Fitur:
1. Optuna TPESampler (Bayesian Optimization via Tree-structured Parzen Estimators).
2. Fast Backtest Engine dengan Trailing Stop Ladder (+50rb -> +150rb) & 1:3 Risk Reward Ratio.
3. Multi-Metric Objective Function (Net PnL + Win Rate + Profit Factor - Max Drawdown Penalty).
4. Auto-export parameter terbaik ke config/strategy_presets.json.
5. Auto-generate laporan lengkap ke Obsidian Vault:
   bot_knowledge_vault/04_Otak_AI_Memory/optuna_optimized_params.md.
"""

import argparse
import json
import logging
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import optuna
import pandas as pd

# Force UTF-8 encoding on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Project root path setup
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

optuna.logging.set_verbosity(optuna.logging.WARNING)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("tune_optuna")

from config.strategy_presets import DEFAULT_PRESETS, build_strategy_instance, save_strategy_presets
from core.mt5_connector import Candle


class FastBacktester:
    """Mesin backtest cepat untuk evaluasi objektif Optuna."""

    def __init__(self, candles: List[Candle], point: float = 0.01, sl_points: float = 500.0, tp_points: float = 1500.0):
        self.candles = candles
        self.n = len(candles)
        self.point = point
        self.sl_points = sl_points
        self.tp_points = tp_points

    def backtest(self, strategy_name: str, params: Dict[str, Any], max_hold: int = 50) -> Dict[str, Any]:
        strat = build_strategy_instance(strategy_name, params)
        trades: List[float] = []
        i = 60
        point = self.point
        sl_pts = self.sl_points
        tp_pts = self.tp_points
        n = self.n
        candles = self.candles

        while i < n - 1:
            # Sinyal dievaluasi dari lookback window
            window = candles[max(0, i - 120):i + 1]
            try:
                sig = strat.generate_signal(window, "XAUUSD")
            except Exception:
                i += 1
                continue

            if sig.direction is None:
                i += 1
                continue

            entry = candles[i].close
            is_buy = (sig.direction.value == "BUY")
            sl = entry - (sl_pts * point) if is_buy else entry + (sl_pts * point)
            tp = entry + (tp_pts * point) if is_buy else entry - (tp_pts * point)

            closed = False
            trade_pnl = 0.0

            # Simulasi per candle selama posisi terbuka
            for j in range(i + 1, min(n, i + max_hold)):
                c = candles[j]
                if is_buy:
                    profit_pts = (c.high - entry) / point
                    # Trailing stop ladder
                    if profit_pts >= 1500:
                        sl = max(sl, entry + (1100 * point))
                    elif profit_pts >= 1000:
                        sl = max(sl, entry + (600 * point))
                    elif profit_pts >= 500:
                        sl = max(sl, entry + (100 * point))

                    if c.high >= tp:
                        trade_pnl = tp_pts * 10.0
                        closed = True
                        i = j
                        break
                    elif c.low <= sl:
                        trade_pnl = ((sl - entry) / point) * 10.0
                        closed = True
                        i = j
                        break
                else:
                    profit_pts = (entry - c.low) / point
                    # Trailing stop ladder
                    if profit_pts >= 1500:
                        sl = min(sl, entry - (1100 * point))
                    elif profit_pts >= 1000:
                        sl = min(sl, entry - (600 * point))
                    elif profit_pts >= 500:
                        sl = min(sl, entry - (100 * point))

                    if c.low <= tp:
                        trade_pnl = tp_pts * 10.0
                        closed = True
                        i = j
                        break
                    elif c.high >= sl:
                        trade_pnl = ((entry - sl) / point) * 10.0
                        closed = True
                        i = j
                        break

            if not closed:
                exit_c = candles[min(n - 1, i + max_hold)]
                pts = (exit_c.close - entry) / point if is_buy else (entry - exit_c.close) / point
                trade_pnl = pts * 10.0
                i += max_hold

            trades.append(trade_pnl)
            i += 1

        total_trades = len(trades)
        if total_trades == 0:
            return {
                "total_trades": 0,
                "win_trades": 0,
                "loss_trades": 0,
                "win_rate": 0.0,
                "net_pnl": 0.0,
                "profit_factor": 0.0,
                "max_drawdown": 0.0,
                "sharpe_ratio": 0.0,
                "score": -99999.0,
            }

        wins = [t for t in trades if t > 0]
        losses = [t for t in trades if t <= 0]
        win_count = len(wins)
        loss_count = len(losses)
        win_rate = (win_count / total_trades) * 100.0
        net_pnl = float(sum(trades))
        gross_profit = sum(wins) if wins else 0.0
        gross_loss = abs(sum(losses)) if losses else 0.0
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (gross_profit if gross_profit > 0 else 0.0)

        # Max Drawdown Calculation
        cum_equity = np.cumsum([10_000_000.0] + trades)
        peak = np.maximum.accumulate(cum_equity)
        drawdowns = (peak - cum_equity) / (peak + 1e-6) * 100.0
        max_dd = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0

        # Sharpe Ratio approximation per trade
        arr = np.array(trades)
        mean_r = np.mean(arr)
        std_r = np.std(arr) + 1e-6
        sharpe = float((mean_r / std_r) * math.sqrt(min(total_trades, 100)))

        # Fitness Objective: Net PnL + Win Rate bonus + Profit Factor - Drawdown Penalty
        trade_penalty = min(1.0, total_trades / 15.0)
        score = (
            (net_pnl / 50_000.0) * trade_penalty
            + (win_rate * 0.4)
            + (min(profit_factor, 5.0) * 8.0)
            - (max_dd * 1.5)
        )

        return {
            "total_trades": total_trades,
            "win_trades": win_count,
            "loss_trades": loss_count,
            "win_rate": round(win_rate, 2),
            "net_pnl": round(net_pnl, 2),
            "profit_factor": round(profit_factor, 2),
            "max_drawdown": round(max_dd, 2),
            "sharpe_ratio": round(sharpe, 2),
            "score": round(score, 4),
        }


def define_optuna_search_space(trial: optuna.Trial, strategy_name: str) -> Dict[str, Any]:
    """Mendefinisikan ruang pencarian parameter Bayesian untuk tiap strategi."""
    if strategy_name == "SNR":
        return {
            "fractal_lookback": trial.suggest_int("fractal_lookback", 2, 6),
            "zone_tolerance_atr_mult": trial.suggest_float("zone_tolerance_atr_mult", 0.2, 1.0, step=0.1),
            "min_touches": trial.suggest_int("min_touches", 2, 4),
        }
    elif strategy_name == "FVG":
        return {
            "lookback_candles": trial.suggest_int("lookback_candles", 20, 80, step=5),
            "min_gap_atr_mult": trial.suggest_float("min_gap_atr_mult", 0.15, 0.75, step=0.05),
        }
    elif strategy_name == "ORDER_BLOCK":
        return {
            "lookback_candles": trial.suggest_int("lookback_candles", 20, 75, step=5),
            "displacement_atr_mult": trial.suggest_float("displacement_atr_mult", 1.0, 2.8, step=0.2),
            "max_mitigations": trial.suggest_int("max_mitigations", 1, 3),
        }
    elif strategy_name == "LIQUIDITY":
        return {
            "lookback_candles": trial.suggest_int("lookback_candles", 20, 60, step=5),
            "sweep_tolerance_atr_mult": trial.suggest_float("sweep_tolerance_atr_mult", 0.1, 0.5, step=0.05),
            "equal_level_atr_mult": trial.suggest_float("equal_level_atr_mult", 0.15, 0.5, step=0.05),
        }
    elif strategy_name == "ELLIOTT_WAVE":
        return {
            "pivot_depth": trial.suggest_int("pivot_depth", 2, 7),
        }
    elif strategy_name == "BOS_CHOCH":
        return {
            "swing_window": trial.suggest_int("swing_window", 2, 6),
            "min_candles": trial.suggest_int("min_candles", 20, 45, step=5),
        }
    elif strategy_name == "DIVERGENCE":
        return {
            "rsi_period": trial.suggest_int("rsi_period", 8, 22),
            "min_candles": trial.suggest_int("min_candles", 25, 45, step=5),
        }
    elif strategy_name == "SESSION_BREAKOUT":
        return {
            "asian_start_utc": trial.suggest_int("asian_start_utc", 0, 2),
            "asian_end_utc": trial.suggest_int("asian_end_utc", 6, 9),
            "trade_end_utc": trial.suggest_int("trade_end_utc", 15, 20),
        }
    elif strategy_name == "DXY_CORRELATION":
        return {
            "fast_ema": trial.suggest_int("fast_ema", 5, 14),
            "slow_ema": trial.suggest_int("slow_ema", 18, 35),
        }
    elif strategy_name == "BB_MEAN_REVERSION":
        return {
            "period": trial.suggest_int("period", 12, 32),
            "num_std": trial.suggest_float("num_std", 1.5, 2.8, step=0.1),
        }
    elif strategy_name == "PREMIUM_DISCOUNT":
        return {
            "lookback": trial.suggest_int("lookback", 20, 65, step=5),
        }
    elif strategy_name == "FIBONACCI_RETRACE":
        return {
            "swing_window": trial.suggest_int("swing_window", 2, 6),
        }
    elif strategy_name == "ICT_KILLZONE":
        return {
            "min_candles": trial.suggest_int("min_candles", 15, 35, step=5),
        }
    elif strategy_name == "CANDLE_PATTERN":
        return {
            "min_candles": trial.suggest_int("min_candles", 15, 35, step=5),
        }
    elif strategy_name == "DONCHIAN_BREAKOUT":
        return {
            "period": trial.suggest_int("period", 10, 45),
        }
    elif strategy_name == "ICHIMOKU_CLOUD":
        return {
            "tenkan_period": trial.suggest_int("tenkan_period", 7, 15),
            "kijun_period": trial.suggest_int("kijun_period", 20, 35),
            "span_b_period": trial.suggest_int("span_b_period", 42, 65),
        }
    else:
        return {}


def tune_strategy(
    strategy_name: str,
    backtester: FastBacktester,
    n_trials: int = 30,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """Menjalankan studi Optuna untuk satu strategi."""
    default_param = DEFAULT_PRESETS.get(strategy_name, {})
    default_stats = backtester.backtest(strategy_name, default_param)

    sampler = optuna.samplers.TPESampler(seed=42)
    study = optuna.create_study(direction="maximize", sampler=sampler)

    def objective(trial: optuna.Trial) -> float:
        params = define_optuna_search_space(trial, strategy_name)
        res = backtester.backtest(strategy_name, params)
        return res["score"]

    study.optimize(objective, n_trials=n_trials, show_progress_bar=False)

    best_params = study.best_params
    # Bersihkan best_params jika ada tipe float numpy
    clean_best_params = {}
    for k, v in best_params.items():
        clean_best_params[k] = round(float(v), 4) if isinstance(v, float) else int(v)

    best_stats = backtester.backtest(strategy_name, clean_best_params)

    # Pastikan jika default ternyata lebih bagus daripada best trial (safety fallback)
    if default_stats["score"] > best_stats["score"]:
        clean_best_params = default_param
        best_stats = default_stats

    return clean_best_params, default_stats, best_stats


def generate_obsidian_report(
    tuning_results: Dict[str, Dict[str, Any]],
    total_candles_used: int,
    output_path: Path = Path("bot_knowledge_vault/04_Otak_AI_Memory/optuna_optimized_params.md"),
) -> None:
    """Menulis laporan Markdown komprehensif ke dalam Obsidian Vault."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        "# 🧬 Laporan Bayesian Parameter Optimization (Optuna) -- 16 Strategi XAUUSD",
        f"**Waktu Eksekusi**: `{now_str}`  ",
        f"**Dataset**: `ml_pipeline/data/XAUUSD_M15.csv` ({total_candles_used:,} candle M15)  ",
        f"**Metode Sampling**: `TPESampler (Tree-structured Parzen Estimator)`  ",
        "**Trailing Stop**: Multi-tier Ladder (+50rb -> +150rb) | **Risk-Reward**: 1:3  ",
        "",
        "---",
        "",
        "## 📊 Tabel Perbandingan Sebelum vs Sesudah Optimasi",
        "",
        "| Strategi | Parameter Baseline | Parameter Optimal (Optuna) | Baseline Win Rate | Optimal Win Rate | Baseline PnL | Optimal PnL | Profit Factor |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]

    for strat_name, data in tuning_results.items():
        base_p = json.dumps(data["default_params"])
        opt_p = json.dumps(data["best_params"])
        b_wr = f"{data['default_stats']['win_rate']:.1f}%"
        o_wr = f"**{data['best_stats']['win_rate']:.1f}%**"
        b_pnl = f"Rp {data['default_stats']['net_pnl']:,.0f}"
        o_pnl = f"**Rp {data['best_stats']['net_pnl']:,.0f}**"
        pf = f"{data['best_stats']['profit_factor']:.2f}"
        lines.append(f"| **{strat_name}** | `{base_p}` | `{opt_p}` | {b_wr} | {o_wr} | {b_pnl} | {o_pnl} | {pf} |")

    lines.extend([
        "",
        "---",
        "",
        "## 🔍 Analisis & Rincian Strategis per Modul",
        "",
    ])

    for strat_name, data in tuning_results.items():
        b_st = data["default_stats"]
        o_st = data["best_stats"]
        pnl_diff = o_st["net_pnl"] - b_st["net_pnl"]
        wr_diff = o_st["win_rate"] - b_st["win_rate"]

        lines.extend([
            f"### 🎯 [{strat_name}](file:///d:/hfm_trading_bot/strategies/{strat_name.lower()}.py)",
            f"- **Parameter Optimal**: `{json.dumps(data['best_params'], indent=2)}`",
            f"- **Kenaikan Win Rate**: `{b_st['win_rate']:.1f}%` ➡️ `{o_st['win_rate']:.1f}%` ({'+' if wr_diff >= 0 else ''}{wr_diff:.1f}%)",
            f"- **Perubahan Net PnL**: `Rp {b_st['net_pnl']:,.0f}` ➡️ `Rp {o_st['net_pnl']:,.0f}` ({'+' if pnl_diff >= 0 else ''}Rp {pnl_diff:,.0f})",
            f"- **Total Trades / Max DD**: `{o_st['total_trades']}` trades | Max Drawdown: `{o_st['max_drawdown']:.1f}%` | Sharpe: `{o_st['sharpe_ratio']:.2f}`",
            "",
        ])

    lines.extend([
        "---",
        "",
        "## 🚀 Langkah Integrasi & Penerapan",
        "1. Parameter di atas telah otomatis tersimpan ke `config/strategy_presets.json`.",
        "2. `MultiStrategyEngine` dan `simulate_market_replay.py` otomatis memuat parameter ini saat start.",
        "3. Multi-Armed Bandit (Thompson Sampling) akan terus menyempurnakan bobot eksekusi secara realtime berdasarkan win/loss aktual di pasar.",
        "",
        "_Dokumen ini di-generate secara otomatis oleh `scripts/tune_strategies_optuna.py`._",
    ])

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    logger.info(f"Laporan Obsidian berhasil ditulis ke: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Tune 16 Trading Strategies using Optuna")
    parser.add_argument("--candles", type=int, default=15000, help="Jumlah candle historis untuk backtest")
    parser.add_argument("--trials", type=int, default=30, help="Jumlah trial Optuna per strategi")
    parser.add_argument("--strategies", nargs="+", default=list(DEFAULT_PRESETS.keys()), help="Daftar strategi")
    parser.add_argument("--save-presets", type=str, default="config/strategy_presets.json", help="Path simpan presets")
    args = parser.parse_args()

    csv_path = Path("ml_pipeline/data/XAUUSD_M15.csv")
    if not csv_path.exists():
        logger.error(f"File dataset tidak ditemukan: {csv_path}")
        return

    logger.info(f"Membaca dataset {csv_path}...")
    df = pd.read_csv(csv_path)
    total_rows = len(df)
    candles_count = min(args.candles, total_rows)
    df_slice = df.iloc[-candles_count:].reset_index(drop=True)

    candles = [
        Candle(
            time=int(r.time),
            open=float(r.open),
            high=float(r.high),
            low=float(r.low),
            close=float(r.close),
            tick_volume=int(r.tick_volume),
            spread=int(r.spread),
            real_volume=int(r.real_volume),
        )
        for r in df_slice.itertuples()
    ]

    logger.info(f"Memulai Bayesian Optimization pada {len(candles):,} candle XAUUSD M15 ({args.trials} trial/strategi)...")

    backtester = FastBacktester(candles=candles)
    all_best_presets = {}
    tuning_results = {}

    start_time = time.time()

    for idx, strat_name in enumerate(args.strategies, 1):
        logger.info(f"[{idx}/{len(args.strategies)}] Mengoptimasi strategi: {strat_name}...")
        t0 = time.time()
        best_params, default_stats, best_stats = tune_strategy(
            strategy_name=strat_name,
            backtester=backtester,
            n_trials=args.trials,
        )
        t_elapsed = time.time() - t0

        all_best_presets[strat_name] = best_params
        tuning_results[strat_name] = {
            "default_params": DEFAULT_PRESETS.get(strat_name, {}),
            "best_params": best_params,
            "default_stats": default_stats,
            "best_stats": best_stats,
        }

        logger.info(
            f"  -> Selesai {strat_name} ({t_elapsed:.1f}s): WinRate {default_stats['win_rate']:.1f}% -> {best_stats['win_rate']:.1f}% | "
            f"PnL Rp {default_stats['net_pnl']:,.0f} -> Rp {best_stats['net_pnl']:,.0f} | Param: {best_params}"
        )

    total_time = time.time() - start_time
    logger.info(f"Optimasi selesai untuk {len(args.strategies)} strategi dalam {total_time:.1f} detik.")

    # 1. Simpan presets ke JSON
    save_strategy_presets(all_best_presets, Path(args.save_presets))

    # 2. Tulis laporan ke Obsidian Vault
    generate_obsidian_report(tuning_results, len(candles))

    print("\n" + "=" * 80)
    print(">>> OPTUNA BAYESIAN OPTIMIZATION SELESAI BERHASIL <<<")
    print(f"File Presets : {args.save_presets}")
    print("Laporan Vault: bot_knowledge_vault/04_Otak_AI_Memory/optuna_optimized_params.md")
    print("=" * 80)


if __name__ == "__main__":
    main()
