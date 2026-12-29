"""
core/main_loop.py
===================
MainLoop -- orkestrasi seluruh komponen bot (Connector, FeatureEngine,
signal provider AI, ExecutionEngine, RiskManager) dalam satu siklus
threaded/scheduled yang HANYA mengeksekusi logic saat candle baru close.

Kenapa "hanya saat candle close" penting:
    - Mencegah bot bereaksi ke noise intra-candle (harga masih bergerak).
    - Mengurangi jumlah polling ke MT5 (hemat resource & API call).
    - Sinyal dari indikator (EMA/RSI/ATR) baru valid & stabil setelah candle
      benar-benar closed -- indikator di candle yang masih forming akan
      "repaint" (berubah-ubah).

Deteksi candle baru:
    Ambil 2 candle terakhir tiap polling: candle[-2] = candle yang sudah
    PASTI closed, candle[-1] = candle yang masih forming. Bandingkan
    timestamp candle[-2] antar polling -- kalau berubah, berarti ada candle
    baru yang baru saja closed -> trigger proses penuh (fetch histori
    lengkap, hitung fitur, minta sinyal AI, eksekusi, update trailing stop).

AI Engine belum dibangun di titik roadmap ini (ai_engine/local_ai_engine.py
menyusul). MainLoop didesain menerima signal_provider apapun yang mengikuti
`SignalProvider` Protocol, jadi bisa langsung disambung nanti tanpa ubah
MainLoop. Untuk sekarang disertakan `EmaCrossoverSignalProvider` sebagai
CONTOH/PLACEHOLDER sederhana supaya loop bisa langsung dites end-to-end.
"""

from __future__ import annotations

import logging
import signal
import threading
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Protocol

from core.execution_engine import ExecutionEngine, OrderSendError
from core.feature_engine import FeatureEngine, FeatureSnapshot, InsufficientDataError
from core.mt5_connector import DataFetchError, HFM_MT5_Connector, ReconnectFailedError
from core.risk_manager import ComplianceGuard, NewsEvent, RiskManager, TradeBlockedError, TradeDirection
from core.trade_tracker import TradeOutcomeTracker
from strategies.multi_strategy_engine import MultiStrategyEngine
from strategies.observer import MultiStrategyObserver


logger = logging.getLogger("main_loop")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


# --------------------------------------------------------------------------- #
# Signal provider interface (dipenuhi oleh LocalAIEngine nantinya)
# --------------------------------------------------------------------------- #
@dataclass
class SignalDecision:
    direction: Optional[TradeDirection]  # None = HOLD, tidak ada aksi
    reason: str
    confidence: Optional[float] = None


class SignalProvider(Protocol):
    def generate_signal(self, snapshot: FeatureSnapshot, symbol: str) -> SignalDecision: ...


class EmaCrossoverSignalProvider:
    """
    CONTOH/PLACEHOLDER sederhana: sinyal berdasarkan EMA fast/slow crossover
    + filter RSI, supaya MainLoop bisa langsung dites end-to-end sebelum
    LocalAIEngine (ai_engine/local_ai_engine.py) selesai dibangun.

    GANTI dengan LocalAIEngine begitu modul itu siap -- cukup pastikan
    class barunya punya method generate_signal() dengan signature yang sama.
    """

    def __init__(self, rsi_overbought: float = 70.0, rsi_oversold: float = 30.0):
        self.rsi_overbought = rsi_overbought
        self.rsi_oversold = rsi_oversold

    def generate_signal(self, snapshot: FeatureSnapshot, symbol: str) -> SignalDecision:
        if snapshot.ema_fast_above_slow and snapshot.price_above_trend_ema and snapshot.rsi < self.rsi_overbought:
            return SignalDecision(
                direction=TradeDirection.BUY,
                reason=f"EMA fast>slow, price>trend_ema, RSI={snapshot.rsi:.1f} (belum overbought)",
                confidence=None,
            )
        if (not snapshot.ema_fast_above_slow) and (not snapshot.price_above_trend_ema) and snapshot.rsi > self.rsi_oversold:
            return SignalDecision(
                direction=TradeDirection.SELL,
                reason=f"EMA fast<slow, price<trend_ema, RSI={snapshot.rsi:.1f} (belum oversold)",
                confidence=None,
            )
        return SignalDecision(direction=None, reason="Tidak ada konfirmasi trend yang jelas", confidence=None)


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #
class MainLoopError(Exception):
    """Base exception untuk error fatal di layer orkestrasi."""


# --------------------------------------------------------------------------- #
# MainLoop
# --------------------------------------------------------------------------- #
@dataclass
class MainLoopConfig:
    symbol: str = "XAUUSD"
    timeframe: str = "M15"
    poll_interval_seconds: float = 10.0
    ohlcv_count: int = 200
    max_consecutive_errors: int = 5  # circuit breaker: auto-pause kalau error beruntun


class MainLoop:
    """
    Loop utama bot: poll -> deteksi candle close -> feature -> sinyal AI ->
    eksekusi -> trailing stop. Bisa dijalankan blocking (run_forever) atau
    di background thread (start/stop).
    """

    def __init__(
        self,
        connector: HFM_MT5_Connector,
        feature_engine: FeatureEngine,
        execution_engine: ExecutionEngine,
        risk_manager: RiskManager,
        compliance_guard: ComplianceGuard,
        signal_provider: SignalProvider,
        config: Optional[MainLoopConfig] = None,
        news_events_provider: Optional[Callable[[], List[NewsEvent]]] = None,
        trade_tracker: Optional[TradeOutcomeTracker] = None,
        strategy_observer: Optional[MultiStrategyObserver] = None,
        multi_strategy_engine: Optional[MultiStrategyEngine] = None,
    ):
        self.connector = connector
        self.feature_engine = feature_engine
        self.execution_engine = execution_engine
        self.risk_manager = risk_manager
        self.compliance_guard = compliance_guard
        self.signal_provider = signal_provider
        self.config = config or MainLoopConfig()
        self.news_events_provider = news_events_provider or (lambda: [])
        self.trade_tracker = trade_tracker
        self.strategy_observer = strategy_observer
        self.multi_strategy_engine = multi_strategy_engine

        self._last_closed_candle_time: Optional[int] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._consecutive_errors = 0

    # ------------------------------------------------------------------ #
    def _get_current_equity(self) -> float:
        account_info = self.connector.mt5.account_info()
        if account_info is None:
            raise MainLoopError(f"account_info() gagal: {self.connector.mt5.last_error()}")
        return float(account_info.equity)

    # ------------------------------------------------------------------ #
    def _check_new_candle(self) -> tuple[bool, Optional[int]]:
        """
        Bandingkan timestamp candle terakhir yang sudah PASTI closed dengan
        polling sebelumnya. Return (is_new, closed_candle_time).
        """
        try:
            candles = self.connector.fetch_ohlcv(self.config.symbol, self.config.timeframe, count=2)
        except DataFetchError as e:
            logger.warning(f"Gagal fetch candle untuk deteksi candle-close: {e}")
            return False, None

        if len(candles) < 2:
            return False, None

        last_closed = candles[-2].time  # candle[-1] masih forming, candle[-2] sudah closed

        if self._last_closed_candle_time is None:
            # Polling pertama kali -- catat baseline, jangan langsung trigger proses.
            self._last_closed_candle_time = last_closed
            logger.info(f"Baseline candle closed time diset: {last_closed}")
            return False, None

        if last_closed != self._last_closed_candle_time:
            self._last_closed_candle_time = last_closed
            return True, last_closed

        return False, None

    # ------------------------------------------------------------------ #
    def _process_new_candle(self) -> None:
        symbol = self.config.symbol
        timeframe = self.config.timeframe

        equity = self._get_current_equity()
        self.risk_manager.set_daily_equity_baseline(equity)

        candles = self.connector.fetch_ohlcv(symbol, timeframe, count=self.config.ohlcv_count)
        df = self.feature_engine.compute_features(candles)
        snapshot = self.feature_engine.get_latest_snapshot(df)

        logger.info(
            f"Candle baru closed [{symbol} {timeframe}]: close={snapshot.close:.5f} "
            f"EMA_fast={snapshot.ema_fast:.5f} EMA_slow={snapshot.ema_slow:.5f} "
            f"RSI={snapshot.rsi:.1f} ATR={snapshot.atr:.5f}"
        )

        previous_close = float(df["close"].iloc[-2]) if len(df) >= 2 else None

        # Multi-strategy live execution (AI_ML, SNR, FVG, Order Block, Liquidity, Elliott Wave)
        if self.multi_strategy_engine is not None:
            try:
                self.multi_strategy_engine.evaluate_and_execute_all(
                    candles=candles,
                    symbol=symbol,
                    snapshot=snapshot,
                    equity=equity,
                    previous_close=previous_close,
                )
            except Exception as e:
                logger.error(f"Gagal evaluasi multi-strategy engine: {e}")
        else:
            # Standalone mode: hanya jalankan signal_provider utama
            decision = self.signal_provider.generate_signal(snapshot, symbol)
            logger.info(f"Signal decision (Main): {decision.direction} | reason: {decision.reason}")

            if decision.direction is not None:
                result = None
                try:
                    result = self.execution_engine.execute_signal(
                        symbol=symbol,
                        direction=decision.direction,
                        equity=equity,
                        atr_value=snapshot.atr,
                        news_events=self.news_events_provider(),
                        previous_close=previous_close,
                        magic_number=990101,
                        comment="[AI_ML]",
                    )
                except TradeBlockedError:
                    pass
                except OrderSendError as e:
                    logger.error(f"Order gagal dikirim: {e}")

                if result is not None and self.trade_tracker is not None:
                    try:
                        resolved_symbol = self.connector.resolve_symbol(symbol).resolved
                        self.trade_tracker.record_entry(
                            ticket=result.ticket,
                            symbol=resolved_symbol,
                            direction=decision.direction,
                            entry_price=result.price,
                            sl=result.sl,
                            tp=result.tp,
                            volume=result.volume,
                            snapshot=snapshot,
                            ml_confidence=decision.confidence,
                            signal_reason=decision.reason,
                            strategy_name="AI_ML",
                            magic_number=990101,
                        )
                    except Exception as e:
                        logger.critical(f"Gagal mencatat trade ke tracker: {e}")

        # Multi-strategy observer -- JALAN PARALEL, OBSERVE-ONLY (jika aktif)
        if self.strategy_observer is not None:
            try:
                atr_history = df["atr"].dropna().tail(50).tolist()
                self.strategy_observer.observe(candles, symbol, snapshot, atr_history)
            except Exception as e:
                logger.warning(f"Gagal jalankan strategy observer: {e}")

        # Trailing stop tetap dijalankan setiap candle close, terlepas dari ada sinyal baru atau tidak.
        try:
            self.execution_engine.update_trailing_stops(symbol)
        except Exception as e:
            logger.warning(f"Gagal update trailing stop: {e}")

        # Jaring pengaman: cek ada posisi terbuka di MT5 yang belum tercatat sama
        # sekali (mis. record_entry() sempat gagal), tambahkan sebagai OPEN.
        if self.trade_tracker is not None:
            try:
                reconciled = self.trade_tracker.reconcile_open_positions(symbol)
                if reconciled:
                    logger.warning(f"{len(reconciled)} posisi ter-reconcile (sebelumnya belum tercatat).")
            except Exception as e:
                logger.warning(f"Gagal reconcile open positions: {e}")

        # Cek posisi yang sudah CLOSED (kena SL/TP/manual) sejak candle terakhir --
        # ini yang bikin trade_outcomes.csv ke-update dengan hasil akhir tiap trade.
        if self.trade_tracker is not None:
            try:
                newly_closed = self.trade_tracker.sync_closed_trades()
                for record in newly_closed:
                    logger.info(
                        f"Trade CLOSED terdeteksi: ticket={record.ticket} outcome={record.outcome} "
                        f"profit={record.profit:.2f} exit_price={record.exit_price}"
                    )
            except Exception as e:
                logger.warning(f"Gagal sync closed trades: {e}")

    # ------------------------------------------------------------------ #
    def _poll_once(self) -> None:
        # 1. Cek trade yang baru saja closed secara real-time setiap polling interval
        if self.trade_tracker is not None:
            try:
                newly_closed = self.trade_tracker.sync_closed_trades()
                for record in newly_closed:
                    logger.info(
                        f"Trade CLOSED terdeteksi: ticket={record.ticket} [{record.strategy_name}] "
                        f"outcome={record.outcome} profit={record.profit:.2f} exit_price={record.exit_price}"
                    )
            except Exception as e:
                logger.warning(f"Gagal sync closed trades: {e}")

        # 2. Update multi-tier trailing stop secara real-time setiap polling interval
        try:
            self.execution_engine.update_trailing_stops(self.config.symbol)
        except Exception as e:
            logger.warning(f"Gagal update trailing stops: {e}")

        is_new, closed_time = self._check_new_candle()
        if not is_new:
            return

        logger.info(f"Candle close terdeteksi (time={closed_time}), memproses...")
        self._process_new_candle()

    # ------------------------------------------------------------------ #
    def run_forever(self) -> None:
        """Jalankan loop secara blocking (dipanggil langsung, bukan di thread terpisah)."""
        self._running = True
        logger.info(
            f"MainLoop dimulai: symbol={self.config.symbol}, timeframe={self.config.timeframe}, "
            f"poll_interval={self.config.poll_interval_seconds}s"
        )

        while self._running:
            try:
                self._poll_once()
                self._consecutive_errors = 0
            except ReconnectFailedError as e:
                logger.critical(
                    f"Auto-reconnect gagal total: {e}. Menghentikan MainLoop demi keamanan "
                    f"(bot tidak boleh jalan tanpa koneksi MT5 yang valid)."
                )
                self._running = False
                break
            except InsufficientDataError as e:
                logger.warning(f"Data candle belum cukup: {e}")
            except Exception as e:
                self._consecutive_errors += 1
                logger.error(
                    f"Error tak terduga di loop (consecutive={self._consecutive_errors}): {e}",
                    exc_info=True,
                )
                if self._consecutive_errors >= self.config.max_consecutive_errors:
                    logger.critical(
                        f"Circuit breaker aktif: {self._consecutive_errors} error beruntun. "
                        f"Menghentikan MainLoop -- cek log & perbaiki sebelum restart manual."
                    )
                    self._running = False
                    break

            time.sleep(self.config.poll_interval_seconds)

        logger.info("MainLoop berhenti.")

    # ------------------------------------------------------------------ #
    def start(self) -> None:
        """Jalankan loop di background thread (non-blocking)."""
        if self._thread is not None and self._thread.is_alive():
            logger.warning("MainLoop sudah berjalan, start() diabaikan.")
            return
        self._thread = threading.Thread(target=self.run_forever, name="MainLoopThread", daemon=True)
        self._thread.start()

    def stop(self, join_timeout: float = 15.0) -> None:
        """Hentikan loop dengan aman (graceful shutdown)."""
        logger.info("Menghentikan MainLoop...")
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=join_timeout)
            if self._thread.is_alive():
                logger.warning("MainLoop thread tidak berhenti dalam batas waktu join_timeout.")
        logger.info("MainLoop dihentikan.")

    # ------------------------------------------------------------------ #
    def register_signal_handlers(self) -> None:
        """
        Daftarkan handler SIGINT/SIGTERM supaya Ctrl+C atau kill signal
        mematikan bot dengan aman (stop loop -> shutdown koneksi MT5),
        bukan mati mendadak di tengah proses order.

        SIGBREAK (Windows-only) juga didaftarkan supaya sinyal stop yang
        dikirim dashboard.py (via CTRL_BREAK_EVENT ke subprocess) memicu
        graceful shutdown yang sama, bukan mati mendadak.
        """
        def _handler(signum, frame):
            logger.warning(f"Menerima signal {signum}, memulai graceful shutdown...")
            self.stop()
            self.connector.shutdown()

        signal.signal(signal.SIGINT, _handler)
        signal.signal(signal.SIGTERM, _handler)
        if hasattr(signal, "SIGBREAK"):  # Windows-only
            signal.signal(signal.SIGBREAK, _handler)


# --------------------------------------------------------------------------- #
# Simulasi manual dengan mock mt5 (jalankan: python -m core.main_loop)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    import numpy as np

    from config.config import (
        AccountCredentials as _Creds,
        AppConfig as _AppConfig,
        MT5TerminalConfig as _MT5Cfg,
        TradingConfig as _TradingCfg,
    )
    from core.account_manager import AccountManager
    from core.risk_manager import RiskConfig as _RiskCfg

    mock_config = _AppConfig(
        account_mode="DEMO",
        demo_credentials=_Creds(login=111, password="x", server="HFMarkets-Demo", label="DEMO"),
        real_credentials=_Creds(login=222, password="y", server="HFMarkets-Live", label="REAL"),
        mt5_terminal=_MT5Cfg(terminal_path="/fake/terminal64.exe"),
        risk=_RiskCfg(),
        trading=_TradingCfg(),
    )

    mock_mt5 = MagicMock()
    mock_mt5.ACCOUNT_TRADE_MODE_DEMO = 0
    mock_mt5.SYMBOL_FILLING_IOC = 2
    mock_mt5.ORDER_FILLING_IOC = 1
    mock_mt5.ORDER_TYPE_BUY = 0
    mock_mt5.ORDER_TYPE_SELL = 1
    mock_mt5.TRADE_ACTION_DEAL = 1
    mock_mt5.TRADE_ACTION_SLTP = 6
    mock_mt5.ORDER_TIME_GTC = 0
    mock_mt5.TRADE_RETCODE_DONE = 10009
    mock_mt5.TIMEFRAME_M15 = 15
    mock_mt5.initialize.return_value = True
    mock_mt5.last_error.return_value = (0, "no error")
    mock_mt5.account_info.return_value = SimpleNamespace(
        login=111, server="HFMarkets-Demo", balance=1000.0, equity=1000.0,
        currency="USD", trade_mode=0,
    )
    mock_mt5.terminal_info.return_value = SimpleNamespace(connected=True)
    mock_mt5.symbol_info.return_value = SimpleNamespace(
        name="XAUUSD.m", visible=True, point=0.01,
        trade_tick_value=1.0, trade_contract_size=100.0,
        volume_min=0.01, volume_max=50.0, volume_step=0.01, filling_mode=2,
    )
    mock_mt5.symbol_select.return_value = True
    mock_mt5.symbol_info_tick.return_value = SimpleNamespace(bid=2400.0, ask=2400.2)
    mock_mt5.positions_get.return_value = []
    mock_mt5.order_send.return_value = SimpleNamespace(retcode=10009, order=1, price=2400.2, comment="OK")

    dtype = [("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
             ("close", "f8"), ("tick_volume", "i8"), ("spread", "i4"), ("real_volume", "i8")]

    # Simulasi 2x fetch_ohlcv(count=2) dengan closed-candle time BERBEDA supaya
    # _check_new_candle() mendeteksi candle baru pada polling ke-2.
    call_state = {"poll_count2": 0}

    def fake_copy_rates(symbol, tf, start_pos, count):
        if count == 2:
            call_state["poll_count2"] += 1
            base_time = 1_710_000_000 + call_state["poll_count2"] * 900
            return np.array(
                [
                    (base_time, 2400, 2405, 2398, 2402, 100, 2, 0),        # closed
                    (base_time + 900, 2402, 2406, 2400, 2404, 50, 2, 0),   # forming
                ],
                dtype=dtype,
            )
        # count besar (histori penuh untuk compute_features)
        n = count
        return np.array(
            [(1_710_000_000 + i * 900, 2400 + i * 0.1, 2405 + i * 0.1, 2398 + i * 0.1,
              2402 + i * 0.1, 100, 2, 0) for i in range(n)],
            dtype=dtype,
        )

    mock_mt5.copy_rates_from_pos.side_effect = fake_copy_rates

    account_manager = AccountManager(mock_config, mt5_module=mock_mt5)
    account_manager.connect(mode="DEMO", require_interactive_confirm=False)
    connector = HFM_MT5_Connector(account_manager)
    connector.connect(mode="DEMO", require_interactive_confirm=False)

    feature_engine = FeatureEngine()
    risk_config = _RiskCfg(audit_log_path="/tmp/audit_trail_mainloop_test.log")
    risk_manager = RiskManager(risk_config)
    compliance_guard = ComplianceGuard(risk_config)

    from core.execution_engine import ExecutionEngine
    execution_engine = ExecutionEngine(connector, account_manager, risk_manager, compliance_guard)

    signal_provider = EmaCrossoverSignalProvider()
    loop_config = MainLoopConfig(symbol="XAUUSD", timeframe="M15", poll_interval_seconds=0.1, ohlcv_count=100)
    main_loop = MainLoop(
        connector, feature_engine, execution_engine, risk_manager, compliance_guard,
        signal_provider, config=loop_config,
    )

    print("=== Polling 1 (baseline, tidak boleh trigger proses) ===")
    main_loop._poll_once()
    print(f"last_closed_candle_time setelah poll 1: {main_loop._last_closed_candle_time}")

    print("\n=== Polling 2 (candle baru closed, HARUS trigger proses penuh) ===")
    main_loop._poll_once()

    print("\n=== Polling 3 (belum ada candle baru lagi, TIDAK boleh trigger) - override waktu sama ===")
    # Paksa polling ke-3 mengembalikan closed time SAMA dengan poll ke-2 (tidak ada candle baru)
    frozen_time = main_loop._last_closed_candle_time

    def fake_copy_rates_frozen(symbol, tf, start_pos, count):
        if count == 2:
            return np.array(
                [
                    (frozen_time, 2400, 2405, 2398, 2402, 100, 2, 0),
                    (frozen_time + 900, 2402, 2406, 2400, 2404, 50, 2, 0),
                ],
                dtype=dtype,
            )
        return fake_copy_rates(symbol, tf, start_pos, count)

    mock_mt5.copy_rates_from_pos.side_effect = fake_copy_rates_frozen
    before = main_loop._last_closed_candle_time
    main_loop._poll_once()
    after = main_loop._last_closed_candle_time
    print(f"Tidak ada candle baru -> last_closed_candle_time tidak berubah: {before == after}")

    print("\n=== Test threaded start()/stop() ===")
    mock_mt5.copy_rates_from_pos.side_effect = fake_copy_rates
    main_loop2 = MainLoop(
        connector, feature_engine, execution_engine, risk_manager, compliance_guard,
        signal_provider, config=MainLoopConfig(symbol="XAUUSD", timeframe="M15", poll_interval_seconds=0.05),
    )
    main_loop2.start()
    time.sleep(0.3)
    main_loop2.stop(join_timeout=2.0)
    print("Thread start/stop OK.")

    connector.shutdown()
    print("\nSimulasi selesai.")