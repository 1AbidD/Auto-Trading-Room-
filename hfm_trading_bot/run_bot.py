"""
run_bot.py
===========
Entry point utama HFM Trading Bot.

Urutan startup:
    1. Load & validasi config dari .env (config/config.py).
    2. Prompt pemilihan mode akun (Demo/Real) via CLI, kecuali sudah
       ditentukan lewat argumen --mode.
    3. Bangun semua komponen: AccountManager -> HFM_MT5_Connector ->
       FeatureEngine -> RiskManager + ComplianceGuard -> ExecutionEngine ->
       LocalAIEngine (dengan fallback EmaCrossoverSignalProvider kalau model
       ONNX belum ada) -> MainLoop.
    4. Daftarkan signal handler (Ctrl+C / SIGTERM) untuk graceful shutdown.
    5. Jalankan MainLoop secara blocking.

Cara pakai:
    python run_bot.py                  # prompt interaktif Demo/Real
    python run_bot.py --mode DEMO      # langsung DEMO, tanpa prompt
    python run_bot.py --mode REAL      # langsung ke alur konfirmasi REAL
    python run_bot.py --symbol EURUSD --timeframe M5
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

import psutil

from ai_engine.local_ai_engine import AIEngineConfig, LocalAIEngine, ONNXSignalModel
from config.config import ConfigError, load_config
from core.account_manager import AccountManager, AccountManagerError, prompt_account_mode_cli
from core.execution_engine import ExecutionConfig, ExecutionEngine
from core.feature_engine import FeatureEngine
from core.main_loop import EmaCrossoverSignalProvider, MainLoop, MainLoopConfig
from core.mt5_connector import HFM_MT5_Connector, MT5ConnectorError
from core.news_calendar import DEFAULT_CALENDAR_PATH, load_news_calendar
from core.risk_manager import ComplianceGuard, RiskManager
from core.trade_tracker import TradeOutcomeTracker
from strategies.elliott_wave import ElliottWaveStrategy
from strategies.fvg import FVGStrategy
from strategies.liquidity import LiquidityStrategy
from strategies.multi_strategy_engine import MultiStrategyEngine
from strategies.observer import MultiStrategyObserver
from strategies.order_block import OrderBlockStrategy
from strategies.snr import SNRStrategy


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run_bot")


# --------------------------------------------------------------------------- #
# CLI arguments
# --------------------------------------------------------------------------- #
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="HFM MT5 Algorithmic Trading Bot")
    parser.add_argument(
        "--mode", choices=["DEMO", "REAL"], default=None,
        help="Mode akun. Kalau tidak diisi, akan prompt interaktif (default: DEMO).",
    )
    parser.add_argument(
        "--symbol", default=None,
        help="Symbol yang ditradingkan (default: dari TRADING_SYMBOL di .env).",
    )
    parser.add_argument(
        "--timeframe", default=None,
        help="Timeframe (M1/M5/M15/M30/H1/H4/D1), default: dari TRADING_TIMEFRAME di .env.",
    )
    parser.add_argument(
        "--onnx-model", default=None,
        help="Path ke model .onnx hasil ml_pipeline. Kalau kosong & tidak ada di config, "
             "bot fallback ke heuristik EMA crossover (BUKAN sinyal AI sungguhan).",
    )
    parser.add_argument(
        "--use-llm-confirmation", action="store_true",
        help="Aktifkan lapisan konfirmasi LLM lokal (Ollama) sebelum sinyal ML dieksekusi. "
             "Butuh Ollama server jalan (ollama serve) dan model sudah di-pull. "
             "Kalau Ollama down, bot fail-open (tetap pakai sinyal ML tanpa konfirmasi).",
    )
    parser.add_argument(
        "--ollama-model", default="qwen2.5:3b",
        help="Nama model Ollama yang dipakai untuk konfirmasi (default: qwen2.5:1.5b-instruct-q4_K_M).",
    )
    parser.add_argument(
        "--ollama-url", default="http://localhost:11434",
        help="Base URL Ollama server (default: http://localhost:11434).",
    )
    parser.add_argument(
        "--trades-csv", default="ml_pipeline/data/trade_outcomes.csv",
        help="Path CSV hasil TradeOutcomeTracker (dipakai juga oleh retrain_pipeline.py, "
             "harus SAMA di kedua tempat).",
    )
    parser.add_argument(
        "--news-calendar", default=DEFAULT_CALENDAR_PATH,
        help="Path file JSON kalender berita (default: config/news_calendar.json). "
             "Dipakai ComplianceGuard untuk news blackout guard.",
    )
    parser.add_argument(
        "--disable-multi-strategy", action="store_true",
        help="Nonaktifkan eksekusi live multi-strategi (hanya jalankan sinyal AI/fallback utama).",
    )
    parser.add_argument(
        "--enabled-strategies",
        default="AI_ML,SNR,FVG,ORDER_BLOCK,LIQUIDITY,ELLIOTT_WAVE,BOS_CHOCH,DIVERGENCE,SESSION_BREAKOUT,DXY_CORRELATION,BB_MEAN_REVERSION,PREMIUM_DISCOUNT,FIBONACCI_RETRACE,ICT_KILLZONE,CANDLE_PATTERN,DONCHIAN_BREAKOUT,ICHIMOKU_CLOUD",
        help="Daftar strategi yang diaktifkan untuk live trading, dipisahkan koma.",
    )
    parser.add_argument(
        "--max-positions-per-strategy", type=int, default=1,
        help="Batas maksimal posisi aktif terbuka per strategi (misal: 1, 2, 5, 10, 50, 100, 200). Default: 1.",
    )
    parser.add_argument(
        "--max-concurrent-positions", type=int, default=10,
        help="Batas maksimal total posisi terbuka seluruh strategi (misal: 10, 50, 100, 200). Default: 10.",
    )
    parser.add_argument(
        "--enable-strategy-observer", action="store_true",
        help="Jalankan multi-strategy observer (SNR + FVG) di background, OBSERVE-ONLY "
             "(log ke ml_pipeline/data/strategy_signals.csv, TIDAK PERNAH eksekusi order). "
             "Buat kumpulin data performa tiap strategi per kondisi market.",
    )
    parser.add_argument(
        "--enable-ai-router", action="store_true",
        help="Aktifkan AI Dynamic Strategy Router (Fase 2) untuk memilih strategi otomatis sesuai rezim pasar.",
    )
    parser.add_argument(
        "--strategy-signals-csv", default="ml_pipeline/data/strategy_signals.csv",
        help="Path CSV output multi-strategy observer.",
    )
    parser.add_argument(
        "--poll-interval", type=float, default=10.0,
        help="Interval polling candle-close dalam detik (default: 10).",
    )
    parser.add_argument(
        "--no-interactive-confirm", action="store_true",
        help="Lewati konfirmasi manual 'SAYA YAKIN LIVE' untuk mode REAL. "
             "HANYA untuk automated testing -- JANGAN dipakai untuk live trading sungguhan.",
    )
    return parser.parse_args()


# --------------------------------------------------------------------------- #
# Bootstrap
# --------------------------------------------------------------------------- #
def build_bot(args: argparse.Namespace):
    """Rakit semua komponen bot. Return (main_loop, account_manager, connector)."""
    try:
        cfg = load_config()
    except ConfigError as e:
        logger.critical(f"CONFIG ERROR: {e}")
        sys.exit(1)

    symbol = args.symbol or cfg.trading.symbol
    timeframe = args.timeframe or cfg.trading.timeframe

    # --- Tentukan mode akun ---
    mode = args.mode
    if mode is None:
        mode = prompt_account_mode_cli(default_mode=cfg.account_mode)

    # --- Account Manager & Connector ---
    account_manager = AccountManager(cfg)
    connector = HFM_MT5_Connector(
        account_manager,
        symbol_suffix_candidates=cfg.trading.symbol_suffix_candidates,
    )

    try:
        connector.connect(
            mode=mode,
            require_interactive_confirm=not args.no_interactive_confirm,
        )
    except AccountManagerError as e:
        logger.critical(f"Gagal connect ke MT5: {e}")
        sys.exit(1)

    # --- Validasi symbol tersedia sebelum lanjut ---
    try:
        resolution = connector.resolve_symbol(symbol)
        logger.info(f"Symbol siap dipakai: {resolution.resolved}")
    except MT5ConnectorError as e:
        logger.critical(f"Symbol tidak valid: {e}")
        connector.shutdown()
        sys.exit(1)

    # --- Feature Engine ---
    feature_engine = FeatureEngine()

    # --- Risk Manager & Compliance Guard ---
    from dataclasses import replace
    risk_cfg = cfg.risk
    if getattr(args, "max_concurrent_positions", None):
        risk_cfg = replace(risk_cfg, max_concurrent_positions=args.max_concurrent_positions)

    risk_manager = RiskManager(risk_cfg)
    compliance_guard = ComplianceGuard(risk_cfg)

    # --- Execution Engine ---
    execution_engine = ExecutionEngine(
        connector,
        account_manager,
        risk_manager,
        compliance_guard,
        magic_number=cfg.trading.magic_number,
        exec_config=ExecutionConfig(),
    )

    # --- AI Engine (dengan fallback heuristik kalau model ONNX belum ada) ---
    onnx_path = args.onnx_model
    if onnx_path is None:
        default_model = Path("ai_engine/models/xauusd_m15.onnx")
        if default_model.exists():
            onnx_path = str(default_model)
            logger.info(f"🧠 [AI INITIALIZED] Berhasil memuat model AI terlatih: {onnx_path}")

    ai_config = AIEngineConfig(
        onnx_model_path=onnx_path,
        use_llm_confirmation=args.use_llm_confirmation,
        ollama_model=args.ollama_model,
        ollama_base_url=args.ollama_url,
    )
    onnx_model = ONNXSignalModel(onnx_path) if onnx_path else None

    if args.use_llm_confirmation:
        logger.info(
            f"LLM confirmation AKTIF: model={args.ollama_model}, server={args.ollama_url}. "
            f"Kalau Ollama tidak jalan, bot fail-open (tetap pakai sinyal ML tanpa konfirmasi)."
        )

    if onnx_path is None:
        logger.warning(
            "Tidak ada model .onnx ditemukan. Bot akan pakai FALLBACK HEURISTIK "
            "(EMA crossover sederhana), BUKAN sinyal AI sungguhan."
        )

    ai_engine = LocalAIEngine(
        ai_config,
        onnx_model=onnx_model,
        fallback_provider=EmaCrossoverSignalProvider(),
    )

    if not ai_engine.is_model_loaded:
        logger.warning(
            "KONFIRMASI: bot berjalan dengan sinyal FALLBACK HEURISTIK, bukan model AI terlatih."
        )

    # --- Trade Outcome Tracker -- catat entry & pantau sampai closed (SL/TP/manual) ---
    trade_tracker = TradeOutcomeTracker(connector, storage_path=args.trades_csv)

    # --- Multi-Strategy Live Engine ---
    multi_strategy_engine = None
    if not args.disable_multi_strategy:
        max_per_strat = getattr(args, "max_positions_per_strategy", 1)
        multi_strategy_engine = MultiStrategyEngine(
            execution_engine=execution_engine,
            risk_manager=risk_manager,
            compliance_guard=compliance_guard,
            signal_provider=ai_engine,
            trade_tracker=trade_tracker,
            news_events_provider=lambda: load_news_calendar(args.news_calendar),
            max_positions_per_strategy=max_per_strat,
        )
        # Terapkan pilihan strategi aktif dari argumen CLI
        if args.enabled_strategies:
            enabled_list = [s.strip().upper() for s in args.enabled_strategies.split(",") if s.strip()]
            for s_name in list(multi_strategy_engine.strategy_states.keys()):
                multi_strategy_engine.set_strategy_enabled(s_name, s_name in enabled_list)
        if getattr(args, "enable_ai_router", False):
            multi_strategy_engine.enable_ai_router = True
            logger.info("🤖 AI Dynamic Strategy Router (Fase 2) AKTIF: Bot akan memilih strategi otomatis sesuai rezim!")
        logger.info(
            f"Multi-Strategy Live Engine AKTIF: "
            f"{[s for s, act in multi_strategy_engine.strategy_states.items() if act]} (Real-time Order Execution)"
        )

    # --- Multi-strategy observer (opsional) -- OBSERVE-ONLY ---
    strategy_observer = None
    if args.enable_strategy_observer:
        registered_strategies = [
            SNRStrategy(),
            FVGStrategy(),
            OrderBlockStrategy(),
            LiquidityStrategy(),
            ElliottWaveStrategy(),
        ]
        strategy_observer = MultiStrategyObserver(
            registered_strategies, output_path=args.strategy_signals_csv
        )
        logger.info(
            f"Multi-strategy observer AKTIF: {[s.name for s in registered_strategies]} "
            f"(observe-only, log ke {args.strategy_signals_csv})"
        )

    # --- Main Loop ---
    loop_config = MainLoopConfig(
        symbol=symbol,
        timeframe=timeframe,
        poll_interval_seconds=args.poll_interval,
        ohlcv_count=200,
    )
    main_loop = MainLoop(
        connector,
        feature_engine,
        execution_engine,
        risk_manager,
        compliance_guard,
        signal_provider=ai_engine,
        config=loop_config,
        trade_tracker=trade_tracker,
        news_events_provider=lambda: load_news_calendar(args.news_calendar),
        strategy_observer=strategy_observer,
        multi_strategy_engine=multi_strategy_engine,
    )

    return main_loop, account_manager, connector


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
LOCK_FILE_PATH = Path("run_bot.lock")


def _acquire_lock() -> None:
    """
    Cegah 2 instance run_bot.py jalan bersamaan ke akun yang sama -- ini
    penyebab paling umum "double order" (race condition: 2 proses sama-sama
    lihat 0 posisi terbuka, sama-sama kirim order, sebelum salah satu
    ke-refleksi di MT5).

    Kalau lock file ada DAN proses pemiliknya masih hidup -> abort.
    Kalau lock file ada tapi proses pemiliknya sudah mati (stale lock,
    mis. bekas crash) -> hapus otomatis dan lanjut.
    """
    if LOCK_FILE_PATH.exists():
        try:
            old_pid = int(LOCK_FILE_PATH.read_text().strip())
        except (ValueError, OSError):
            old_pid = None

        if old_pid is not None and psutil.pid_exists(old_pid):
            logger.critical(
                f"BOT SUDAH BERJALAN (PID {old_pid}). TIDAK BOLEH jalankan 2 instance "
                f"bersamaan -- ini penyebab DOUBLE ORDER (2 proses sama-sama trading ke "
                f"akun yang sama). Stop instance yang lama dulu (lewat dashboard atau "
                f"Ctrl+C di terminalnya), baru jalankan lagi."
            )
            sys.exit(1)
        else:
            logger.warning(
                f"Ditemukan lock file basi (PID {old_pid} sudah tidak berjalan, "
                f"kemungkinan bekas crash). Menghapus dan melanjutkan."
            )
            LOCK_FILE_PATH.unlink(missing_ok=True)

    LOCK_FILE_PATH.write_text(str(os.getpid()))


def _release_lock() -> None:
    """Hapus lock file HANYA kalau memang milik proses ini (bukan punya instance lain)."""
    try:
        if LOCK_FILE_PATH.exists() and int(LOCK_FILE_PATH.read_text().strip()) == os.getpid():
            LOCK_FILE_PATH.unlink()
    except (ValueError, OSError):
        pass


def main() -> None:
    _acquire_lock()
    try:
        args = parse_args()
        main_loop, account_manager, connector = build_bot(args)

        main_loop.register_signal_handlers()

        try:
            main_loop.run_forever()
        finally:
            connector.shutdown()
            logger.info("Bot berhenti, koneksi MT5 ditutup dengan aman.")
    finally:
        _release_lock()


if __name__ == "__main__":
    main()