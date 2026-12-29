"""
core/trade_tracker.py
========================
TradeOutcomeTracker -- mencatat setiap trade yang dibuka bot, memantau sampai
posisi ditutup, dan menyimpan hasilnya (profit/loss, harga exit, fitur market
saat entry) ke CSV. Data ini yang jadi bahan RETRAINING model nanti -- bukan
online-learning otomatis, tapi mengumpulkan "rapor" hasil trading sungguhan
supaya kamu (atau ml_pipeline) bisa evaluasi & retrain model secara sadar.

Kenapa BUKAN online-learning otomatis (baca ini kalau bingung kenapa bot
tidak "belajar sendiri" real-time):
    1. Ground truth lambat muncul -- kita baru tahu suatu sinyal "benar atau
       salah" setelah posisi benar-benar closed, bisa berjam-jam kemudian.
    2. 1-2 trade tidak cukup untuk retraining yang valid secara statistik --
       kalau model "belajar" dari tiap kekalahan individual, dia gampang
       overfit ke noise jangka pendek, bukan pola asli.
    3. Retraining harus tetap lewat proses yang bisa diaudit (walk-forward
       validation di ml_pipeline), bukan update diam-diam yang tidak
       terkontrol.

Cara kerja:
    1. record_entry() dipanggil MainLoop setiap kali ExecutionEngine
       berhasil membuka posisi -- simpan snapshot fitur, confidence ML,
       alasan sinyal, dan status "OPEN".
    2. sync_closed_trades() dipanggil tiap iterasi MainLoop -- cek posisi
       yang tadinya OPEN, apakah sudah tidak ada lagi di positions_get()
       (artinya closed), lalu ambil detail close dari history_deals_get().
    3. export_for_retraining() -- ambil semua trade yang sudah CLOSED dalam
       format siap gabung ke dataset training (fitur + outcome realized).
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from core.feature_engine import FeatureSnapshot
from core.mt5_connector import HFM_MT5_Connector
from core.risk_manager import TradeDirection


logger = logging.getLogger("trade_tracker")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False  # cegah duplikasi log saat dipanggil dari entry point lain (mis. run_bot.py)


class TradeTrackerError(Exception):
    """Base exception untuk error di layer trade tracking."""


# --------------------------------------------------------------------------- #
# Data class
# --------------------------------------------------------------------------- #
@dataclass
class TradeRecord:
    ticket: int
    symbol: str
    direction: str  # "BUY" / "SELL"
    entry_time: int
    entry_price: float
    sl: float
    tp: float
    volume: float
    ml_confidence: Optional[float]
    signal_reason: str
    feature_snapshot: Dict[str, Any]  # fitur market persis saat entry
    strategy_name: str = "AI_ML"
    magic_number: Optional[int] = None
    status: str = "OPEN"  # OPEN | CLOSED
    exit_time: Optional[int] = None
    exit_price: Optional[float] = None
    profit: Optional[float] = None
    outcome: Optional[str] = None  # WIN | LOSS | BREAKEVEN
    holding_seconds: Optional[int] = None


# --------------------------------------------------------------------------- #
# TradeOutcomeTracker
# --------------------------------------------------------------------------- #
class TradeOutcomeTracker:
    """Catat entry trade, pantau sampai closed, simpan hasil untuk retraining."""

    CSV_COLUMNS = [
        "ticket", "symbol", "direction", "entry_time", "entry_price", "sl", "tp",
        "volume", "ml_confidence", "signal_reason", "strategy_name", "magic_number",
        "feature_snapshot_json", "status", "exit_time", "exit_price", "profit",
        "outcome", "holding_seconds",
    ]

    # Kolom-kolom ini HARUS tetap bertipe teks (object) walau CSV-nya kosong/NaN --
    # kalau tidak, pandas versi baru (2.x+) akan infer sebagai float64 saat kolom
    # kosong, dan menolak keras (TypeError) begitu nanti diisi string seperti "WIN".
    STRING_COLUMNS = [
        "symbol", "direction", "signal_reason", "strategy_name", "feature_snapshot_json", "status", "outcome",
    ]

    def __init__(self, connector: Optional[HFM_MT5_Connector] = None, storage_path: str = "ml_pipeline/data/trade_outcomes.csv"):
        self.connector = connector
        self.mt5 = connector.mt5 if connector is not None else None
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.storage_path.exists():
            pd.DataFrame(columns=self.CSV_COLUMNS).to_csv(self.storage_path, index=False)

    # ------------------------------------------------------------------ #
    def _load_df(self) -> pd.DataFrame:
        dtype_map = {col: "object" for col in self.STRING_COLUMNS}
        df = pd.read_csv(self.storage_path, dtype=dtype_map)
        # Migrasi kolom jika file CSV lama belum memiliki kolom baru
        if "strategy_name" not in df.columns:
            df["strategy_name"] = "AI_ML"
        if "magic_number" not in df.columns:
            df["magic_number"] = None
        # Bersihkan baris rusak jika ada (misal ticket bukan angka atau bernilai string strategi)
        if "ticket" in df.columns and not df.empty:
            df = df[pd.to_numeric(df["ticket"], errors="coerce").notna()].copy()
        return df

    def _save_df(self, df: pd.DataFrame) -> None:
        df.to_csv(self.storage_path, index=False)

    # ------------------------------------------------------------------ #
    def record_entry(
        self,
        ticket: int,
        symbol: str,
        direction: TradeDirection,
        entry_price: float,
        sl: float,
        tp: float,
        volume: float,
        snapshot: FeatureSnapshot,
        ml_confidence: Optional[float],
        signal_reason: str,
        strategy_name: str = "AI_ML",
        magic_number: Optional[int] = None,
    ) -> TradeRecord:
        """Simpan record trade baru dengan status OPEN, dipanggil setelah order sukses."""
        record = TradeRecord(
            ticket=ticket,
            symbol=symbol,
            direction=direction.value,
            entry_time=snapshot.time,
            entry_price=entry_price,
            sl=sl,
            tp=tp,
            volume=volume,
            ml_confidence=ml_confidence,
            signal_reason=signal_reason,
            strategy_name=strategy_name,
            magic_number=magic_number,
            feature_snapshot=asdict(snapshot),
            status="OPEN",
        )

        df = self._load_df()
        row = self._record_to_row(record)
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
        self._save_df(df)

        logger.info(f"Trade dicatat: ticket={ticket} [{strategy_name}] {direction.value} {symbol} @ {entry_price} (status=OPEN)")
        return record

    # ------------------------------------------------------------------ #
    def reconcile_open_positions(self, symbol: str) -> List[TradeRecord]:
        """
        Jaring pengaman terakhir: cek SEMUA posisi terbuka di MT5 untuk symbol
        ini, dan tambahkan ke tracker kalau ada yang BELUM tercatat (mis.
        karena record_entry() sempat gagal walau order-nya sendiri sukses --
        posisi beneran ada di MT5 tapi CSV kita belum tahu).

        Dipanggil MainLoop tiap candle close, jadi kalaupun ada trade yang
        "kelewat" dicatat, paling lama ketahuan & ter-reconcile di candle
        berikutnya -- tidak akan hilang permanen dari trade_outcomes.csv.
        """
        if not self.mt5 or not self.connector:
            return []
        resolution = self.connector.resolve_symbol(symbol)
        raw_positions = self.mt5.positions_get(symbol=resolution.resolved)
        if not raw_positions:
            return []

        df = self._load_df()
        known_tickets = set(int(t) for t in df["ticket"].tolist()) if len(df) > 0 else set()

        order_buy_value = getattr(self.mt5, "ORDER_TYPE_BUY", 0)
        new_records: List[TradeRecord] = []
        new_rows = []

        for p in raw_positions:
            if p.ticket in known_tickets:
                continue

            direction = TradeDirection.BUY if p.type == order_buy_value else TradeDirection.SELL
            record = TradeRecord(
                ticket=p.ticket,
                symbol=p.symbol,
                direction=direction.value,
                entry_time=int(getattr(p, "time", 0)),
                entry_price=p.price_open,
                sl=p.sl,
                tp=p.tp,
                volume=p.volume,
                ml_confidence=None,
                signal_reason="[RECONCILED] Ditemukan terbuka di MT5 tapi belum tercatat sebelumnya "
                              "(kemungkinan record_entry() sempat gagal walau order-nya sukses)",
                feature_snapshot={},
                status="OPEN",
            )
            new_rows.append(self._record_to_row(record))
            new_records.append(record)
            logger.warning(
                f"RECONCILIATION: ticket={p.ticket} ditemukan terbuka di MT5 tapi belum tercatat -- "
                f"ditambahkan sebagai OPEN sekarang."
            )

        if new_rows:
            df = pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
            self._save_df(df)

        return new_records

    # ------------------------------------------------------------------ #
    def sync_closed_trades(self) -> List[TradeRecord]:
        """
        Cek semua trade berstatus OPEN, apakah sudah closed di MT5. Kalau ya,
        ambil detail exit (harga, waktu, profit) dari history_deals_get()
        dan update record ke CSV secara real-time.

        Returns:
            List TradeRecord yang BARU SAJA terdeteksi closed di panggilan ini.
        """
        if not self.mt5:
            return []
        df = self._load_df()
        open_mask = df["status"] == "OPEN"
        if not open_mask.any():
            return []

        newly_closed: List[TradeRecord] = []

        for idx in df[open_mask].index:
            ticket = int(df.at[idx, "ticket"])

            still_open = self.mt5.positions_get(ticket=ticket)
            if still_open:
                continue  # posisi masih terbuka di MT5

            # Posisi sudah tidak ada di open positions -> cari detail deal penutupan
            deals = self.mt5.history_deals_get(position=ticket)
            if not deals:
                from datetime import datetime, timedelta, timezone
                now_dt = datetime.now(timezone.utc)
                from_dt = now_dt - timedelta(days=14)
                to_dt = now_dt + timedelta(days=1)
                all_deals = self.mt5.history_deals_get(from_dt, to_dt)
                if all_deals:
                    deals = [d for d in all_deals if getattr(d, "position_id", getattr(d, "order", 0)) == ticket]

            if not deals:
                # Fallback: jika history deals belum siap, coba history orders
                orders = self.mt5.history_orders_get(ticket=ticket)
                if orders:
                    # Posisi terkonfirmasi closed
                    df.at[idx, "status"] = "CLOSED"
                    df.at[idx, "outcome"] = "BREAKEVEN"
                    df.at[idx, "profit"] = 0.0
                    record = self._row_to_record(df.loc[idx])
                    newly_closed.append(record)
                continue

            # Deal keluar: entry tipe OUT (1), INOUT (2), OUT_BY (3), atau deal terakhir
            exit_deals = [d for d in deals if getattr(d, "entry", 0) in (1, 2, 3)]
            if not exit_deals:
                if len(deals) > 1:
                    exit_deals = list(deals)[1:]
                else:
                    exit_deals = list(deals)

            total_profit = sum(
                float(getattr(d, "profit", 0.0)) + float(getattr(d, "swap", 0.0)) + float(getattr(d, "fee", 0.0))
                for d in exit_deals
            )
            last_exit_deal = max(exit_deals, key=lambda d: getattr(d, "time", 0))

            entry_time = int(df.at[idx, "entry_time"]) if pd.notna(df.at[idx, "entry_time"]) else 0
            exit_time = int(getattr(last_exit_deal, "time", 0))
            holding_seconds = max(0, exit_time - entry_time) if exit_time and entry_time else 0
            exit_price = float(getattr(last_exit_deal, "price", df.at[idx, "entry_price"]))

            if total_profit > 0.0001:
                outcome = "WIN"
            elif total_profit < -0.0001:
                outcome = "LOSS"
            else:
                outcome = "BREAKEVEN"

            df.at[idx, "status"] = "CLOSED"
            df.at[idx, "exit_time"] = exit_time
            df.at[idx, "exit_price"] = exit_price
            df.at[idx, "profit"] = round(float(total_profit), 2)
            df.at[idx, "outcome"] = outcome
            df.at[idx, "holding_seconds"] = holding_seconds

            record = self._row_to_record(df.loc[idx])
            newly_closed.append(record)

            strat_name = df.at[idx, "strategy_name"] if "strategy_name" in df.columns else "AI_ML"
            logger.info(
                f"Trade CLOSED terdeteksi: ticket={ticket} [{strat_name}] outcome={outcome} "
                f"profit={total_profit:.2f} exit_price={exit_price} holding={holding_seconds}s"
            )

        if newly_closed:
            self._save_df(df)

        return newly_closed

    # ------------------------------------------------------------------ #
    def export_for_retraining(self) -> pd.DataFrame:
        """
        Ambil semua trade CLOSED dalam format siap dianalisis / digabung ke
        dataset retraining -- fitur market saat entry + outcome realized.
        """
        df = self._load_df()
        closed = df[df["status"] == "CLOSED"].copy()
        if closed.empty:
            return closed

        feature_rows = closed["feature_snapshot_json"].apply(json.loads).apply(pd.Series)
        result = pd.concat(
            [closed[["ticket", "symbol", "direction", "ml_confidence", "outcome", "profit", "holding_seconds"]],
             feature_rows],
            axis=1,
        )
        return result

    # ------------------------------------------------------------------ #
    def sync_all_from_mt5_history(self, days: int = 14) -> int:
        """Sinkronisasi komprehensif seluruh deal keluar (closed deals) dari MT5 history."""
        if not self.mt5:
            return 0
        try:
            from datetime import datetime, timedelta, timezone
            now_dt = datetime.now(timezone.utc)
            from_dt = now_dt - timedelta(days=days)
            to_dt = now_dt + timedelta(days=1)
            deals = self.mt5.history_deals_get(from_dt, to_dt)
        except Exception as e:
            logger.warning(f"history_deals_get error di sync_all_from_mt5_history: {e}")
            return 0

        if not deals:
            return 0

        df = self._load_df()
        existing_tickets = set(pd.to_numeric(df["ticket"], errors="coerce").dropna().astype(int)) if not df.empty else set()

        try:
            from strategies.multi_strategy_engine import STRATEGY_MAGIC_NUMBERS
        except Exception:
            STRATEGY_MAGIC_NUMBERS = {}
        magic_to_strat = {v: k for k, v in STRATEGY_MAGIC_NUMBERS.items()}

        updated_count = 0
        pos_deals: Dict[int, list] = {}
        for d in deals:
            pos_id = int(getattr(d, "position_id", getattr(d, "order", 0)))
            if pos_id > 0:
                pos_deals.setdefault(pos_id, []).append(d)

        for pos_id, d_list in pos_deals.items():
            exit_deals = [d for d in d_list if getattr(d, "entry", 0) in (1, 2, 3)]
            if not exit_deals:
                continue

            total_profit = sum(
                float(getattr(d, "profit", 0.0)) + float(getattr(d, "swap", 0.0)) + float(getattr(d, "fee", 0.0))
                for d in exit_deals
            )
            last_exit_deal = max(exit_deals, key=lambda d: getattr(d, "time", 0))
            exit_time = int(getattr(last_exit_deal, "time", 0))
            exit_price = float(getattr(last_exit_deal, "price", 0.0))
            symbol = getattr(last_exit_deal, "symbol", "")
            magic = getattr(last_exit_deal, "magic", 0)
            comment = str(getattr(last_exit_deal, "comment", ""))

            strat_name = magic_to_strat.get(magic, "AI_ML" if magic == 990101 else "MANUAL")
            if "[" in comment and "]" in comment:
                tag = comment.split("[")[1].split("]")[0]
                if tag:
                    strat_name = tag

            outcome = "WIN" if total_profit > 0.0001 else ("LOSS" if total_profit < -0.0001 else "BREAKEVEN")

            if pos_id in existing_tickets:
                idx_match = df[df["ticket"] == pos_id].index
                for idx in idx_match:
                    if df.at[idx, "status"] != "CLOSED":
                        df.at[idx, "status"] = "CLOSED"
                        df.at[idx, "exit_time"] = exit_time
                        df.at[idx, "exit_price"] = exit_price
                        df.at[idx, "profit"] = round(float(total_profit), 2)
                        df.at[idx, "outcome"] = outcome
                        updated_count += 1
            else:
                first_deal = min(d_list, key=lambda d: getattr(d, "time", 0))
                entry_time = int(getattr(first_deal, "time", exit_time))
                entry_price = float(getattr(first_deal, "price", exit_price))
                volume = float(getattr(first_deal, "volume", 0.01))
                direction = "BUY" if getattr(first_deal, "type", 0) == 0 else "SELL"

                new_row = {
                    "ticket": pos_id,
                    "symbol": symbol,
                    "direction": direction,
                    "entry_time": entry_time,
                    "entry_price": entry_price,
                    "sl": 0.0,
                    "tp": 0.0,
                    "volume": volume,
                    "ml_confidence": None,
                    "signal_reason": "MT5 History Deal",
                    "feature_snapshot_json": "{}",
                    "status": "CLOSED",
                    "exit_time": exit_time,
                    "exit_price": exit_price,
                    "profit": round(float(total_profit), 2),
                    "outcome": outcome,
                    "holding_seconds": max(0, exit_time - entry_time),
                    "strategy_name": strat_name,
                    "magic_number": magic,
                }
                df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
                existing_tickets.add(pos_id)
                updated_count += 1

        if updated_count > 0:
            self._save_df(df)
            logger.info(f"sync_all_from_mt5_history: {updated_count} riwayat trade disinkronkan ke CSV.")
        return updated_count

    def summary_stats(self) -> Dict[str, Any]:
        """Ringkasan performa cepat: win rate, avg profit, total trade closed."""
        df = self._load_df()
        closed = df[df["status"] == "CLOSED"]
        if closed.empty:
            return {"total_closed": 0, "win_rate": None, "avg_profit": None, "total_profit": 0.0}

        wins = (closed["outcome"] == "WIN").sum()
        total = len(closed)
        return {
            "total_closed": int(total),
            "win_rate": round(wins / total, 4) if total > 0 else None,
            "avg_profit": round(closed["profit"].mean(), 2),
            "total_profit": round(closed["profit"].sum(), 2),
        }

    # ------------------------------------------------------------------ #
    def get_strategy_performance(self) -> List[Dict[str, Any]]:
        """
        Hitung ringkasan performa terperinci per strategi (Win Rate, Total Profit, Profit Factor, dll).
        """
        df = self._load_df()
        if df.empty:
            return []

        results = []
        # Kelompokkan berdasarkan strategy_name
        for strat_name, group in df.groupby("strategy_name"):
            closed = group[group["status"] == "CLOSED"]
            total_closed = len(closed)
            total_open = len(group[group["status"] == "OPEN"])
            wins = int((closed["outcome"] == "WIN").sum()) if total_closed > 0 else 0
            losses = int((closed["outcome"] == "LOSS").sum()) if total_closed > 0 else 0
            breakevens = int((closed["outcome"] == "BREAKEVEN").sum()) if total_closed > 0 else 0

            win_rate = round(wins / total_closed, 4) if total_closed > 0 else None
            total_pnl = round(float(closed["profit"].sum()), 2) if total_closed > 0 else 0.0
            avg_pnl = round(float(closed["profit"].mean()), 2) if total_closed > 0 else 0.0

            gross_profit = float(closed[closed["profit"] > 0]["profit"].sum()) if total_closed > 0 else 0.0
            gross_loss = abs(float(closed[closed["profit"] < 0]["profit"].sum())) if total_closed > 0 else 0.0
            profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (round(gross_profit, 2) if gross_profit > 0 else None)

            results.append({
                "strategy_name": str(strat_name),
                "total_trades": int(len(group)),
                "total_open": total_open,
                "total_closed": total_closed,
                "wins": wins,
                "losses": losses,
                "breakevens": breakevens,
                "win_rate": win_rate,
                "total_profit": total_pnl,
                "avg_profit": avg_pnl,
                "profit_factor": profit_factor,
            })

        # Urutkan berdasarkan win rate tertinggi & total profit tertinggi
        results.sort(key=lambda x: (x["win_rate"] or 0, x["total_profit"]), reverse=True)
        return results

    # ------------------------------------------------------------------ #
    @staticmethod
    def _record_to_row(record: TradeRecord) -> Dict[str, Any]:
        row = asdict(record)
        row["feature_snapshot_json"] = json.dumps(row.pop("feature_snapshot"))
        return row

    @staticmethod
    def _row_to_record(row: pd.Series) -> TradeRecord:
        data = row.to_dict()
        data["feature_snapshot"] = json.loads(data.pop("feature_snapshot_json")) if "feature_snapshot_json" in data and pd.notna(data["feature_snapshot_json"]) else {}
        if "strategy_name" not in data or pd.isna(data["strategy_name"]):
            data["strategy_name"] = "AI_ML"
        if "magic_number" in data and pd.isna(data["magic_number"]):
            data["magic_number"] = None
        elif "magic_number" in data and data["magic_number"] is not None:
            data["magic_number"] = int(data["magic_number"])
        return TradeRecord(**data)


# --------------------------------------------------------------------------- #
# Simulasi manual (jalankan: python -m core.trade_tracker)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    mock_mt5 = MagicMock()
    mock_mt5.DEAL_ENTRY_OUT = 1
    mock_connector = SimpleNamespace(mt5=mock_mt5)

    tracker = TradeOutcomeTracker(mock_connector, storage_path="/tmp/trade_tracker_test.csv")

    snapshot = FeatureSnapshot(
        time=1710000000, close=2400.0, ema_fast=2401.0, ema_slow=2398.0,
        ema_trend=2395.0, rsi=60.0, atr=3.5,
        ema_fast_above_slow=True, price_above_trend_ema=True,
    )

    print("=== Record entry ===")
    tracker.record_entry(
        ticket=1001, symbol="XAUUSD.m", direction=TradeDirection.BUY,
        entry_price=2400.2, sl=2394.95, tp=2410.7, volume=0.02,
        snapshot=snapshot, ml_confidence=0.78, signal_reason="ML: BUY confidence=0.78",
    )
    df = tracker._load_df()
    print(df[["ticket", "symbol", "status"]])
    assert df.iloc[0]["status"] == "OPEN"

    print("\n=== Sync (masih open, tidak ada perubahan) ===")
    mock_mt5.positions_get.return_value = [SimpleNamespace(ticket=1001)]  # masih ada
    closed = tracker.sync_closed_trades()
    assert closed == []
    print("Tidak ada trade closed (sesuai ekspektasi).")

    print("\n=== Sync (posisi sudah closed, profit +15.5) ===")
    mock_mt5.positions_get.return_value = []  # sudah tidak ada lagi
    mock_mt5.history_deals_get.return_value = [
        SimpleNamespace(entry=1, time=1710000900, price=2410.7, profit=15.5),
    ]
    closed = tracker.sync_closed_trades()
    assert len(closed) == 1
    assert closed[0].outcome == "WIN"
    print(f"Trade closed terdeteksi: {closed[0]}")

    print("\n=== Summary stats ===")
    stats = tracker.summary_stats()
    print(stats)
    assert stats["total_closed"] == 1
    assert stats["win_rate"] == 1.0

    print("\n=== Export for retraining ===")
    export_df = tracker.export_for_retraining()
    print(export_df[["ticket", "outcome", "profit", "ema_fast", "rsi", "atr"]])
    assert "ema_fast" in export_df.columns  # fitur ter-flatten dari JSON

    print("\nSemua sanity check LULUS.")