"""
ml_pipeline/retrain_pipeline.py
==================================
Menyambungkan TradeOutcomeTracker (hasil trading sungguhan) ke pipeline
training (ml_pipeline/train_export_onnx.py) supaya model bisa di-retrain
secara BERKALA dan TERKONTROL berdasarkan data baru -- bukan online-learning
otomatis real-time (lihat penjelasan di core/trade_tracker.py kenapa itu
sengaja dihindari).

PENTING soal desain label -- baca ini dulu:
    Hasil trade sungguhan (WIN/LOSS dari TradeOutcomeTracker) TIDAK langsung
    dipakai sebagai label training baru. Kenapa: satu trade WIN/LOSS cuma
    merefleksikan HASIL DARI SATU AKSI yang diambil (mis. BUY), bukan
    ground-truth lengkap 3-kelas (apa yang akan terjadi kalau SELL atau HOLD).
    Triple Barrier Method (labeling.py) tetap jadi sumber label utama karena
    dia menghasilkan label lengkap & simetris di SETIAP bar historis.

    Trade history dari TradeOutcomeTracker dipakai untuk 2 hal yang lebih
    tepat secara statistik:
        1. TRIGGER kapan retraining perlu dijalankan (jadwal + drift
           detection -- kalau win rate live turun jauh dari ekspektasi
           backtest, itu sinyal model mulai "usang" / kondisi market berubah).
        2. Retraining tetap menggunakan Triple Barrier Method di data
           historis TERBARU (termasuk periode saat live trading berjalan),
           supaya model otomatis "melihat" kondisi market baru itu tanpa
           mencampur skema label yang tidak konsisten.

Cara pakai (dijalankan terpisah dari run_bot.py, idealnya via scheduler
seperti Windows Task Scheduler / cron, BUKAN di dalam MainLoop -- training
itu CPU-intensive dan tidak boleh mem-blok loop trading real-time):

    python -m ml_pipeline.retrain_pipeline --check     # cek apakah perlu retrain
    python -m ml_pipeline.retrain_pipeline --auto       # cek, retrain kalau perlu
    python -m ml_pipeline.retrain_pipeline --force      # paksa retrain sekarang
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config.config import ConfigError, load_config
from core.account_manager import AccountManager, AccountManagerError
from core.mt5_connector import HFM_MT5_Connector
from core.trade_tracker import TradeOutcomeTracker
from ml_pipeline.data_acquisition import HistoricalDataFetcher
from ml_pipeline.train_export_onnx import (
    export_to_onnx,
    prepare_dataset,
    train_with_walk_forward_cv,
    verify_onnx_inference,
)
from ml_pipeline.labeling import TripleBarrierConfig
from ml_pipeline.validation import PurgedWalkForwardConfig
from ai_engine.local_ai_engine import FEATURE_COLUMNS

import numpy as np


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("retrain_pipeline")


class RetrainPipelineError(Exception):
    """Base exception untuk error di layer retraining."""


# --------------------------------------------------------------------------- #
# Config & state
# --------------------------------------------------------------------------- #
@dataclass
class RetrainConfig:
    symbol: str = "XAUUSD"
    timeframe: str = "M15"
    years_back: float = 2.0

    min_days_since_last_retrain: int = 30
    min_new_closed_trades: int = 50
    drift_window_trades: int = 30          # cek win rate dari N trade closed terakhir
    win_rate_drift_threshold: float = 0.35  # kalau win rate turun di bawah ini -> retrain

    model_output_path: str = "ai_engine/models/xauusd_m15.onnx"
    model_backup_dir: str = "ai_engine/models/backup"
    state_path: str = "ml_pipeline/data/retrain_state.json"

    tb_config: TripleBarrierConfig = None
    val_config: PurgedWalkForwardConfig = None

    def __post_init__(self):
        if self.tb_config is None:
            self.tb_config = TripleBarrierConfig()
        if self.val_config is None:
            self.val_config = PurgedWalkForwardConfig(
                purge_bars=self.tb_config.max_holding_bars,
                embargo_bars=self.tb_config.max_holding_bars,
            )


@dataclass
class RetrainState:
    last_retrain_time: Optional[str] = None  # ISO format UTC
    model_version: int = 0
    trades_closed_at_last_retrain: int = 0
    last_fold_metrics: Optional[list] = None


@dataclass
class RetrainDecision:
    should_retrain: bool
    reasons: list


@dataclass
class RetrainResult:
    success: bool
    onnx_path: str
    backup_path: Optional[str]
    fold_metrics: list
    new_model_version: int


# --------------------------------------------------------------------------- #
# RetrainPipeline
# --------------------------------------------------------------------------- #
class RetrainPipeline:
    def __init__(
        self,
        connector: HFM_MT5_Connector,
        tracker: TradeOutcomeTracker,
        config: Optional[RetrainConfig] = None,
    ):
        self.connector = connector
        self.tracker = tracker
        self.config = config or RetrainConfig()
        self.state_path = Path(self.config.state_path)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    def _load_state(self) -> RetrainState:
        if not self.state_path.exists():
            return RetrainState()
        with open(self.state_path, "r") as f:
            data = json.load(f)
        return RetrainState(**data)

    def _save_state(self, state: RetrainState) -> None:
        with open(self.state_path, "w") as f:
            json.dump(asdict(state), f, indent=2)

    # ------------------------------------------------------------------ #
    def should_retrain(self) -> RetrainDecision:
        """
        Cek apakah retraining perlu dijalankan, berdasarkan 3 kriteria
        (salah satu terpenuhi sudah cukup):
            1. Sudah lewat interval waktu minimum sejak retrain terakhir.
            2. Sudah cukup banyak trade baru closed sejak retrain terakhir.
            3. Win rate live (drift) turun jauh di bawah ekspektasi.
        """
        state = self._load_state()
        reasons = []
        cfg = self.config

        if state.last_retrain_time is None:
            reasons.append("Belum pernah retraining sama sekali.")
            return RetrainDecision(should_retrain=True, reasons=reasons)

        last_retrain_dt = datetime.fromisoformat(state.last_retrain_time)
        days_elapsed = (datetime.now(timezone.utc) - last_retrain_dt).days
        if days_elapsed >= cfg.min_days_since_last_retrain:
            reasons.append(
                f"Sudah {days_elapsed} hari sejak retrain terakhir (min={cfg.min_days_since_last_retrain})."
            )

        all_closed = self.tracker._load_df()
        all_closed = all_closed[all_closed["status"] == "CLOSED"]
        new_trades_count = len(all_closed) - state.trades_closed_at_last_retrain
        if new_trades_count >= cfg.min_new_closed_trades:
            reasons.append(
                f"Ada {new_trades_count} trade baru closed sejak retrain terakhir "
                f"(min={cfg.min_new_closed_trades})."
            )

        if len(all_closed) >= cfg.drift_window_trades:
            recent = all_closed.tail(cfg.drift_window_trades)
            recent_win_rate = (recent["outcome"] == "WIN").mean()
            if recent_win_rate < cfg.win_rate_drift_threshold:
                reasons.append(
                    f"Win rate {cfg.drift_window_trades} trade terakhir cuma {recent_win_rate:.2%} "
                    f"(di bawah threshold {cfg.win_rate_drift_threshold:.2%}) -- indikasi model drift, "
                    f"kondisi market mungkin berubah."
                )

        return RetrainDecision(should_retrain=len(reasons) > 0, reasons=reasons or ["Belum perlu retrain."])

    # ------------------------------------------------------------------ #
    def run_retrain(self) -> RetrainResult:
        """Jalankan retraining penuh: fetch data terbaru -> training -> export -> backup model lama."""
        cfg = self.config
        state = self._load_state()

        logger.info(f"=== Mulai retraining untuk {cfg.symbol} {cfg.timeframe} ===")

        fetcher = HistoricalDataFetcher(self.connector, output_dir="ml_pipeline/data")
        candles = fetcher.fetch_range(cfg.symbol, cfg.timeframe, years_back=cfg.years_back)
        fetcher.save_to_csv(candles, cfg.symbol, cfg.timeframe)

        df = prepare_dataset(candles, cfg.tb_config)
        logger.info(f"Dataset retraining siap: {len(df)} baris berlabel.")

        model, fold_metrics = train_with_walk_forward_cv(df, cfg.val_config)

        # --- Backup model lama sebelum di-overwrite ---
        output_path = Path(cfg.model_output_path)
        backup_path = None
        if output_path.exists():
            backup_dir = Path(cfg.model_backup_dir)
            backup_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            backup_path = backup_dir / f"{output_path.stem}_v{state.model_version}_{timestamp}.onnx"
            shutil.copy2(output_path, backup_path)
            logger.info(f"Model lama di-backup ke: {backup_path}")

        onnx_path = export_to_onnx(model, str(output_path))

        sample_row = df[list(FEATURE_COLUMNS)].iloc[-1].to_numpy(dtype=np.float32)
        verify_onnx_inference(model, onnx_path, sample_row)

        # --- Update state ---
        all_closed = self.tracker._load_df()
        all_closed_count = int((all_closed["status"] == "CLOSED").sum())

        new_state = RetrainState(
            last_retrain_time=datetime.now(timezone.utc).isoformat(),
            model_version=state.model_version + 1,
            trades_closed_at_last_retrain=all_closed_count,
            last_fold_metrics=fold_metrics,
        )
        self._save_state(new_state)

        logger.info(f"=== Retraining SELESAI. Model versi {new_state.model_version} siap: {onnx_path} ===")

        return RetrainResult(
            success=True,
            onnx_path=onnx_path,
            backup_path=str(backup_path) if backup_path else None,
            fold_metrics=fold_metrics,
            new_model_version=new_state.model_version,
        )


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main() -> None:
    parser = argparse.ArgumentParser(description="Retraining pipeline berdasarkan trade history")
    parser.add_argument("--check", action="store_true", help="Cek saja apakah perlu retrain, tidak dieksekusi.")
    parser.add_argument("--auto", action="store_true", help="Cek, retrain otomatis kalau memang perlu.")
    parser.add_argument("--force", action="store_true", help="Paksa retrain sekarang, abaikan kondisi should_retrain.")
    parser.add_argument("--symbol", default=None, help="Default: dari TRADING_SYMBOL di .env")
    parser.add_argument("--timeframe", default=None, help="Default: dari TRADING_TIMEFRAME di .env")
    parser.add_argument("--years-back", type=float, default=2.0)
    parser.add_argument("--trades-csv", default="ml_pipeline/data/trade_outcomes.csv",
                         help="Path CSV hasil TradeOutcomeTracker (harus SAMA dengan yang dipakai run_bot.py).")
    parser.add_argument("--output", default="ai_engine/models/xauusd_m15.onnx")
    args = parser.parse_args()

    if not (args.check or args.auto or args.force):
        parser.error("Pilih salah satu: --check, --auto, atau --force")

    try:
        cfg = load_config()
    except ConfigError as e:
        logger.critical(f"CONFIG ERROR: {e}")
        sys.exit(1)

    symbol = args.symbol or cfg.trading.symbol
    timeframe = args.timeframe or cfg.trading.timeframe

    # --- Retraining cuma butuh pull data historis (read-only) -- selalu pakai
    #     DEMO, tidak perlu (dan tidak boleh) pakai akun REAL untuk ini. ---
    account_manager = AccountManager(cfg)
    connector = HFM_MT5_Connector(account_manager)
    try:
        connector.connect(mode="DEMO", require_interactive_confirm=False)
    except AccountManagerError as e:
        logger.critical(f"Gagal connect ke MT5: {e}")
        sys.exit(1)

    try:
        tracker = TradeOutcomeTracker(connector, storage_path=args.trades_csv)

        retrain_config = RetrainConfig(
            symbol=symbol,
            timeframe=timeframe,
            years_back=args.years_back,
            model_output_path=args.output,
        )
        pipeline = RetrainPipeline(connector, tracker, retrain_config)

        decision = pipeline.should_retrain()
        logger.info(f"should_retrain={decision.should_retrain}")
        for reason in decision.reasons:
            logger.info(f"  - {reason}")

        if args.check:
            return

        if args.force or (args.auto and decision.should_retrain):
            result = pipeline.run_retrain()
            logger.info(
                f"Retraining SELESAI: model v{result.new_model_version} -> {result.onnx_path}"
                + (f" (backup lama: {result.backup_path})" if result.backup_path else "")
            )
            logger.info(f"Jalankan bot dengan model baru: python run_bot.py --onnx-model {result.onnx_path}")
        else:
            logger.info("Belum perlu retrain, tidak ada aksi diambil (pakai --force untuk paksa jalankan).")
    finally:
        connector.shutdown()


if __name__ == "__main__":
    main()