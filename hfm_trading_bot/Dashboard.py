"""
dashboard.py
=============
Dashboard web lokal untuk monitoring & kontrol penuh HFM trading bot.
Jalan terpisah dari run_bot.py, buka lewat browser di http://localhost:5000

Fitur:
    1. Multi-Currency / Symbol Support (XAUUSD, BTCUSD, ETHUSD, EURUSD, GBPUSD, dll)
    2. Multi-Timeframe Support (M1, M5, M15, M30, H1, H4, D1)
    3. Info akun (balance, equity, floating P/L, mode DEMO/REAL) -- live dari MT5.
    4. Posisi terbuka saat ini lengkap dengan tag strategi, symbol, dan tombol CLOSE manual.
    5. Histori trade closed & performa per strategi (Win Rate %, Total P/L, Profit Factor).
    6. Kontrol bot lengkap: Start (DEMO / REAL dengan pilihan symbol/timeframe), Stop, dan Restart.
    7. Toggle strategi aktif secara dinamis (SNR, FVG, OB, Liquidity, Elliott Wave, AI_ML).
    8. Kalender berita, banner blackout guard, dan tombol sync berita langsung dari web.
    9. Streaming live terminal log.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import Flask, jsonify, render_template, request
import pandas as pd

from ai_engine.local_ai_engine import LLMSurvivalTracker
from config.config import ConfigError, load_config
from config.strategy_presets import load_strategy_presets
from core.account_manager import AccountManager, AccountManagerError
from core.execution_engine import ExecutionConfig, ExecutionEngine
from core.dynamic_router import DynamicStrategyRouter
from core.feature_engine import FeatureEngine, InsufficientDataError
from core.macro_filter import MacroTrendFilter
from core.m5_sniper import M5ConfluenceTrigger, SpreadAtrGuard, VWAPEngine, RoundNumberLevels
from core.regime_classifier import MarketRegimeClassifier
from core.risk_manager import TradeDirection
from core.mt5_connector import HFM_MT5_Connector, SymbolNotFoundError
from core.news_calendar import DEFAULT_CALENDAR_PATH, NewsCalendarError, load_news_calendar
from core.risk_manager import ComplianceGuard, RiskManager
from core.strategy_trust_manager import StrategyTrustManager
from core.trade_tracker import TradeOutcomeTracker
from strategies.multi_strategy_engine import STRATEGY_MAGIC_NUMBERS


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("dashboard")

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True

# --------------------------------------------------------------------------- #
# Global state -- di-init sekali saat startup, dipakai ulang tiap request
# --------------------------------------------------------------------------- #
_connector: Optional[HFM_MT5_Connector] = None
_tracker: Optional[TradeOutcomeTracker] = None
_execution_engine: Optional[ExecutionEngine] = None
_audit_log_path: Optional[Path] = None
_symbol: str = "XAUUSD"
_timeframe: str = "M15"
STRATEGY_SIGNALS_PATH = "ml_pipeline/data/strategy_signals.csv"
_feature_engine: Optional[FeatureEngine] = None
_risk_config_summary: Dict[str, Any] = {}

DEFAULT_SYMBOLS = [
    "#BTCUSD",
    "XAUUSD",
    "EURUSD",
    "GBPUSD",
    "USDJPY",
    "AUDUSD",
    "USDCAD",
    "USDCHF",
    "NZDUSD",
    "USDCNH",
    "#ETHUSD",
]

AVAILABLE_TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]

# Status AI Auto-Pilot (Fase 2)
_enable_ai_router: bool = True
_dynamic_router: Optional[DynamicStrategyRouter] = None

# Status strategi yang diaktifkan di dashboard (17 strategi)
_enabled_strategies: Dict[str, bool] = {
    "SNR": True,
    "FVG": True,
    "ORDER_BLOCK": True,
    "LIQUIDITY": True,
    "ELLIOTT_WAVE": True,
    "AI_ML": True,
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

# --- Kontrol bot (subprocess run_bot.py) ---
_bot_process: Optional[subprocess.Popen] = None
_bot_started_at: Optional[float] = None
_bot_mode: str = "DEMO"
_bot_symbol: str = "XAUUSD"
_bot_timeframe: str = "M15"
_bot_log_buffer: "deque[str]" = deque(maxlen=400)
_bot_log_lock = threading.Lock()


def _init_connection() -> None:
    """Connect ke MT5 sekali saat startup dashboard."""
    global _connector, _tracker, _execution_engine, _audit_log_path, _symbol, _timeframe, _feature_engine, _risk_config_summary, _bot_symbol, _bot_timeframe

    cfg = load_config()
    _symbol = cfg.trading.symbol
    _timeframe = cfg.trading.timeframe
    _bot_symbol = _symbol
    _bot_timeframe = _timeframe
    _audit_log_path = Path(cfg.risk.audit_log_path)
    _feature_engine = FeatureEngine()

    if cfg.risk.sl_tp_mode == "FIXED":
        sl_tp_desc = f"Fixed {cfg.risk.fixed_sl_points:.0f} / {cfg.risk.fixed_tp_points:.0f} points"
    else:
        sl_tp_desc = f"ATR x{cfg.risk.atr_sl_multiplier} (SL), RR 1:{cfg.risk.risk_reward_ratio}"

    _risk_config_summary = {
        "risk_percent_per_trade": cfg.risk.risk_percent_per_trade,
        "max_daily_drawdown_percent": cfg.risk.max_daily_drawdown_percent,
        "max_concurrent_positions": cfg.risk.max_concurrent_positions,
        "sl_tp_mode": cfg.risk.sl_tp_mode,
        "fixed_sl_points": cfg.risk.fixed_sl_points,
        "fixed_tp_points": cfg.risk.fixed_tp_points,
        "sl_tp_description": sl_tp_desc,
        "news_blackout_buffer_minutes": cfg.risk.news_blackout_buffer_minutes,
        "enable_news_blackout": cfg.risk.enable_news_blackout,
    }

    account_manager = AccountManager(cfg)
    _connector = HFM_MT5_Connector(account_manager)
    _connector.connect(mode="DEMO", require_interactive_confirm=False)

    risk_manager = RiskManager(cfg.risk)
    compliance_guard = ComplianceGuard(cfg.risk)
    _execution_engine = ExecutionEngine(
        _connector,
        account_manager,
        risk_manager,
        compliance_guard,
        magic_number=cfg.trading.magic_number,
        exec_config=ExecutionConfig(),
    )

    _tracker = TradeOutcomeTracker(_connector, storage_path="ml_pipeline/data/trade_outcomes.csv")
    logger.info(f"Dashboard connected ke MT5, default monitoring symbol={_symbol} {_timeframe}")


# --------------------------------------------------------------------------- #
# Routes & API Endpoints
# --------------------------------------------------------------------------- #
def _get_calendar_data_dict() -> Dict[str, Any]:
    """Helper untuk mengambil data rekap kalender trading journal."""
    global _tracker, _connector
    try:
        if _connector is None or _tracker is None:
            try:
                _init_connection()
            except Exception as e:
                logger.warning(f"Gagal _init_connection di _get_calendar_data_dict: {e}")

        tracker = _tracker
        if tracker is None:
            tracker = TradeOutcomeTracker(connector=None)
        else:
            try:
                tracker.sync_closed_trades()
                tracker.sync_all_from_mt5_history(days=14)
            except Exception as e:
                logger.warning(f"Gagal sync closed trades: {e}")

        df = tracker._load_df()
        if df.empty:
            return {
                "daily_summary": {},
                "month_summary": {},
                "all_time_stats": {"total_profit": 0.0, "total_trades": 0, "win_rate": None},
            }

        def _safe_float(val, default=0.0):
            if pd.isna(val):
                return default
            try:
                return float(val)
            except (ValueError, TypeError):
                return default

        def _safe_int(val, default=0):
            if pd.isna(val):
                return default
            try:
                return int(float(val))
            except (ValueError, TypeError):
                return default

        daily_summary: Dict[str, Any] = {}
        month_summary: Dict[str, Any] = {}

        for _, row in df.iterrows():
            raw_ts = row.get("exit_time") if row.get("status") == "CLOSED" and not pd.isna(row.get("exit_time")) else row.get("entry_time")
            if pd.isna(raw_ts):
                continue

            try:
                # MT5 timestamp adalah epoch server MT5 (HFM = UTC+3 / EEST)
                dt_server = datetime.fromtimestamp(float(raw_ts), tz=timezone.utc)
                # Konversi ke Waktu Lokal Indonesia (WIB = UTC+7, selisih +4 Jam dari server HFM)
                dt_local = dt_server + timedelta(hours=4)
                date_str = dt_local.strftime("%Y-%m-%d")
                month_str = dt_local.strftime("%Y-%m")
                time_str = dt_local.strftime("%H:%M:%S")
                server_time_str = dt_server.strftime("%H:%M:%S")
            except Exception:
                continue

            profit = _safe_float(row.get("profit"), 0.0) if row.get("status") == "CLOSED" else 0.0
            outcome = str(row.get("outcome")) if row.get("status") == "CLOSED" and not pd.isna(row.get("outcome")) else "OPEN"
            is_win = (outcome == "WIN")
            is_loss = (outcome == "LOSS")
            is_be = (outcome == "BREAKEVEN")

            if date_str not in daily_summary:
                daily_summary[date_str] = {
                    "date": date_str,
                    "day_name": dt_local.strftime("%A"),
                    "total_profit": 0.0,
                    "total_trades": 0,
                    "wins": 0,
                    "losses": 0,
                    "breakevens": 0,
                    "trades": [],
                }

            daily_summary[date_str]["total_profit"] += profit
            daily_summary[date_str]["total_trades"] += 1
            if is_win:
                daily_summary[date_str]["wins"] += 1
            elif is_loss:
                daily_summary[date_str]["losses"] += 1
            elif is_be:
                daily_summary[date_str]["breakevens"] += 1

            ticket_num = _safe_int(row.get("ticket"), 0)
            if ticket_num > 0:
                daily_summary[date_str]["trades"].append({
                    "ticket": ticket_num,
                    "time": time_str,
                    "server_time": server_time_str,
                    "symbol": str(row.get("symbol") or ""),
                    "strategy_name": str(row.get("strategy_name") or "AI_ML"),
                    "direction": str(row.get("direction") or ""),
                    "entry_price": _safe_float(row.get("entry_price")),
                    "exit_price": _safe_float(row.get("exit_price")) if row.get("status") == "CLOSED" else None,
                    "status": str(row.get("status") or "OPEN"),
                    "outcome": outcome,
                    "profit": profit if row.get("status") == "CLOSED" else None,
                    "holding_seconds": _safe_int(row.get("holding_seconds"), 0),
                })

            if month_str not in month_summary:
                month_summary[month_str] = {
                    "month": month_str,
                    "total_profit": 0.0,
                    "total_trades": 0,
                    "wins": 0,
                    "losses": 0,
                    "breakevens": 0,
                }
            month_summary[month_str]["total_profit"] += profit
            month_summary[month_str]["total_trades"] += 1
            if is_win:
                month_summary[month_str]["wins"] += 1
            elif is_loss:
                month_summary[month_str]["losses"] += 1
            elif is_be:
                month_summary[month_str]["breakevens"] += 1

        for d_key, d_val in daily_summary.items():
            tot_decided = d_val["wins"] + d_val["losses"]
            d_val["win_rate"] = round((d_val["wins"] / tot_decided) * 100.0, 1) if tot_decided > 0 else None
            d_val["total_profit"] = round(d_val["total_profit"], 2)
            d_val["trades"].sort(key=lambda t: t["time"], reverse=True)

        for m_key, m_val in month_summary.items():
            tot_decided = m_val["wins"] + m_val["losses"]
            m_val["win_rate"] = round((m_val["wins"] / tot_decided) * 100.0, 1) if tot_decided > 0 else None
            m_val["total_profit"] = round(m_val["total_profit"], 2)

        stats = tracker.summary_stats()
        all_time_stats = {
            "total_closed": _safe_int(stats.get("total_closed"), 0),
            "win_rate": round(float(stats.get("win_rate")) * 100.0, 1) if stats.get("win_rate") is not None else None,
            "total_profit": round(_safe_float(stats.get("total_profit")), 2),
        }

        return {
            "daily_summary": daily_summary,
            "month_summary": month_summary,
            "all_time_stats": all_time_stats,
        }
    except Exception as e:
        logger.error(f"_get_calendar_data_dict error: {e}")
        return {
            "daily_summary": {},
            "month_summary": {},
            "all_time_stats": {"total_profit": 0.0, "total_trades": 0, "win_rate": None},
        }


@app.route("/")
def index():
    initial_cal = _get_calendar_data_dict()
    return render_template("dashboard.html", initial_calendar=initial_cal)


@app.route("/office")
def office():
    return render_template("office.html")


@app.route("/api/account")
def api_account():
    try:
        info = _connector.mt5.account_info()
        if info is None:
            return jsonify({"error": "account_info() gagal, cek koneksi MT5"}), 503
        return jsonify({
            "login": info.login,
            "server": info.server,
            "balance": round(info.balance, 2),
            "equity": round(info.equity, 2),
            "currency": info.currency,
            "floating_pnl": round(info.equity - info.balance, 2),
            "trade_mode": "DEMO" if getattr(info, "trade_mode", 0) == 0 else "REAL",
        })
    except Exception as e:
        logger.error(f"api_account error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/symbols/available")
def api_symbols_available():
    """Mengembalikan daftar currency/simbol yang didukung dan timeframe yang tersedia."""
    return jsonify({
        "current_symbol": _symbol,
        "current_timeframe": _timeframe,
        "symbols": DEFAULT_SYMBOLS,
        "timeframes": AVAILABLE_TIMEFRAMES,
    })


@app.route("/api/symbol/set", methods=["POST"])
def api_symbol_set():
    """Ganti currency/simbol dan timeframe yang sedang dipantau di dashboard."""
    global _symbol, _timeframe
    data = request.get_json(silent=True) or {}
    new_sym = data.get("symbol", "").strip().upper()
    new_tf = data.get("timeframe", "").strip().upper()

    if new_sym:
        try:
            res = _connector.resolve_symbol(new_sym)
            _symbol = new_sym
            logger.info(f"Dashboard monitoring symbol diubah ke: {new_sym} (resolved: {res.resolved})")
        except Exception as e:
            return jsonify({"error": f"Symbol '{new_sym}' tidak ditemukan di broker: {e}"}), 400

    if new_tf and new_tf in AVAILABLE_TIMEFRAMES:
        _timeframe = new_tf
        logger.info(f"Dashboard monitoring timeframe diubah ke: {new_tf}")

    return jsonify({
        "status": "updated",
        "symbol": _symbol,
        "timeframe": _timeframe,
    })


@app.route("/api/positions")
def api_positions():
    """Ambil semua posisi terbuka di MT5 (semua currency/symbol)."""
    try:
        if _tracker is not None:
            try:
                _tracker.sync_closed_trades()
            except Exception:
                pass
        raw_positions = _connector.mt5.positions_get()
        if raw_positions is None:
            raw_positions = []

        order_buy_value = getattr(_connector.mt5, "ORDER_TYPE_BUY", 0)

        # Mapping magic number ke nama strategi
        magic_to_strat = {v: k for k, v in STRATEGY_MAGIC_NUMBERS.items()}

        positions = []
        for p in raw_positions:
            direction = "BUY" if p.type == order_buy_value else "SELL"
            
            # Coba ambil tick untuk simbol posisi terkait
            current_price = p.price_current
            try:
                tick = _connector.get_current_tick(p.symbol)
                current_price = tick.bid if direction == "BUY" else tick.ask
            except Exception:
                pass

            floating_pnl = getattr(p, "profit", None)
            magic = getattr(p, "magic", 0)
            strat_name = magic_to_strat.get(magic, "AI_ML" if magic == 990101 else "MANUAL")

            comment = str(getattr(p, "comment", ""))
            if "[" in comment and "]" in comment:
                tag = comment.split("[")[1].split("]")[0]
                if tag:
                    strat_name = tag

            positions.append({
                "ticket": p.ticket,
                "symbol": p.symbol,
                "direction": direction,
                "strategy_name": strat_name,
                "magic": magic,
                "volume": p.volume,
                "price_open": p.price_open,
                "current_price": current_price,
                "sl": p.sl,
                "tp": p.tp,
                "profit": round(floating_pnl, 2) if floating_pnl is not None else None,
            })
        return jsonify(positions)
    except Exception as e:
        logger.error(f"api_positions error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/positions/close", methods=["POST"])
def api_positions_close():
    """Manual close posisi terbuka tertentu berdasarkan nomor tiket."""
    data = request.get_json(silent=True) or {}
    ticket = data.get("ticket")
    if not ticket:
        return jsonify({"error": "Ticket wajib diisi"}), 400

    try:
        res = _execution_engine.close_position(int(ticket))
        if res.success:
            if _tracker is not None:
                try:
                    _tracker.sync_all_from_mt5_history(days=2)
                except Exception:
                    pass
            return jsonify({"status": "success", "ticket": ticket, "message": "Posisi berhasil ditutup"})
        else:
            return jsonify({"status": "failed", "ticket": ticket, "error": res.retcode_description}), 400
    except Exception as e:
        logger.error(f"Gagal menutup posisi ticket {ticket}: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/positions/close-all", methods=["POST"])
def api_positions_close_all():
    """Emergency close semua posisi terbuka."""
    try:
        results = _execution_engine.close_all_positions(None)  # None = semua symbol
        success_count = sum(1 for r in results if r.success)
        if _tracker is not None:
            try:
                _tracker.sync_all_from_mt5_history(days=2)
            except Exception:
                pass
        return jsonify({
            "status": "completed",
            "total": len(results),
            "closed": success_count,
            "failed": len(results) - success_count,
        })
    except Exception as e:
        logger.error(f"Gagal menutup semua posisi: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/trades")
def api_trades():
    try:
        tracker = _tracker
        if tracker is None:
            tracker = TradeOutcomeTracker(connector=None)
        else:
            try:
                tracker.sync_closed_trades()
            except Exception as e:
                logger.warning(f"Gagal sync closed trades di api_trades: {e}")
        df = tracker._load_df()
        stats = tracker.summary_stats()

        def _safe_float(val):
            if pd.isna(val):
                return None
            try:
                return float(val)
            except (ValueError, TypeError):
                return None

        def _safe_int(val, default=0):
            if pd.isna(val):
                return default
            try:
                return int(float(val))
            except (ValueError, TypeError):
                return default

        recent = df.sort_values("entry_time", ascending=False).head(50) if not df.empty else df
        trades = []
        for _, row in recent.iterrows():
            def _clean(v, default=None):
                if pd.isna(v):
                    return default
                return v

            ticket_num = _safe_int(row.get("ticket"), 0)
            if ticket_num <= 0:
                continue

            trades.append({
                "ticket": ticket_num,
                "symbol": str(_clean(row.get("symbol"), "")),
                "strategy_name": str(_clean(row.get("strategy_name"), "AI_ML")),
                "direction": str(_clean(row.get("direction"), "")),
                "entry_price": _safe_float(row.get("entry_price")),
                "exit_price": _safe_float(row.get("exit_price")) if row.get("status") == "CLOSED" else None,
                "status": str(_clean(row.get("status"), "OPEN")),
                "outcome": str(row.get("outcome")) if row.get("status") == "CLOSED" and not pd.isna(row.get("outcome")) else None,
                "profit": _safe_float(row.get("profit")) if row.get("status") == "CLOSED" else None,
                "ml_confidence": _safe_float(row.get("ml_confidence")),
                "signal_reason": str(_clean(row.get("signal_reason"), "")),
            })

        cleaned_stats = {
            "total_closed": _safe_int(stats.get("total_closed"), 0),
            "win_rate": _safe_float(stats.get("win_rate")),
            "avg_profit": _safe_float(stats.get("avg_profit")),
            "total_profit": _safe_float(stats.get("total_profit")) or 0.0,
        }

        return jsonify({"stats": cleaned_stats, "trades": trades})
    except Exception as e:
        logger.error(f"api_trades error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/strategies/performance")
def api_strategies_performance():
    """Mengembalikan metrik performa & win rate per strategi."""
    try:
        if _tracker is not None:
            try:
                _tracker.sync_closed_trades()
            except Exception as e:
                logger.warning(f"Gagal sync closed trades di api_strategies_performance: {e}")
        perf = _tracker.get_strategy_performance()
        all_strat_names = [
            "SNR", "AI_ML", "FVG", "ORDER_BLOCK", "LIQUIDITY", "ELLIOTT_WAVE",
            "BOS_CHOCH", "DIVERGENCE", "SESSION_BREAKOUT", "DXY_CORRELATION", "BB_MEAN_REVERSION",
            "PREMIUM_DISCOUNT", "FIBONACCI_RETRACE", "ICT_KILLZONE", "CANDLE_PATTERN",
            "DONCHIAN_BREAKOUT", "ICHIMOKU_CLOUD"
        ]

        existing_names = {p["strategy_name"] for p in perf}
        for name in all_strat_names:
            if name not in existing_names:
                perf.append({
                    "strategy_name": name,
                    "total_trades": 0,
                    "total_open": 0,
                    "total_closed": 0,
                    "wins": 0,
                    "losses": 0,
                    "breakevens": 0,
                    "win_rate": None,
                    "total_profit": 0.0,
                    "avg_profit": 0.0,
                    "profit_factor": None,
                })

        # Filter HANYA 17 strategi resmi (kecualikan 'MANUAL' dari kartu strategi bot)
        perf = [p for p in perf if p.get("strategy_name") in set(all_strat_names)]

        # Masukkan status enabled/disabled
        for p in perf:
            p["enabled"] = _enabled_strategies.get(p["strategy_name"], True)

        return jsonify({"strategies": perf})
    except Exception as e:
        logger.error(f"api_strategies_performance error: {e}")
        return jsonify({"error": str(e)}), 500



# --------------------------------------------------------------------------- #
# Strategy Presets & Batch Toggle (Fase 2 Enhanced)
# --------------------------------------------------------------------------- #
BUILTIN_PRESETS = {
    "ALL": {
        "name": "🔥 Semua Aktif (17 Strategi)",
        "description": "Menjalankan seluruh 17 strategi teknikal & AI",
        "strategies": [
            "SNR", "AI_ML", "FVG", "ORDER_BLOCK", "LIQUIDITY", "ELLIOTT_WAVE",
            "BOS_CHOCH", "DIVERGENCE", "SESSION_BREAKOUT", "DXY_CORRELATION",
            "BB_MEAN_REVERSION", "PREMIUM_DISCOUNT", "FIBONACCI_RETRACE",
            "ICT_KILLZONE", "CANDLE_PATTERN", "DONCHIAN_BREAKOUT", "ICHIMOKU_CLOUD"
        ],
        "is_custom": False,
    },
    "TREND_FOLLOWING": {
        "name": "📈 Trend Following & Momentum",
        "description": "Fokus pada breakout dan konfirmasi kelanjutan tren",
        "strategies": ["DONCHIAN_BREAKOUT", "BOS_CHOCH", "ICHIMOKU_CLOUD", "ELLIOTT_WAVE", "AI_ML"],
        "is_custom": False,
    },
    "SMC_PRICE_ACTION": {
        "name": "🏦 Smart Money Concepts (SMC)",
        "description": "Order Block, Fair Value Gap, Liquidity Sweep, dan Premium/Discount",
        "strategies": ["ORDER_BLOCK", "FVG", "LIQUIDITY", "BOS_CHOCH", "PREMIUM_DISCOUNT"],
        "is_custom": False,
    },
    "SCALPING_MEAN_REVERSION": {
        "name": "⚡ Scalping & Mean Reversion",
        "description": "Reversal di level jenuh & killzone session",
        "strategies": ["SNR", "BB_MEAN_REVERSION", "ICT_KILLZONE", "SESSION_BREAKOUT", "CANDLE_PATTERN", "DIVERGENCE"],
        "is_custom": False,
    },
    "AI_QUANT": {
        "name": "🧠 AI ML & Quant Correlation",
        "description": "Model machine learning & multi-market correlation",
        "strategies": ["AI_ML", "DXY_CORRELATION", "DIVERGENCE", "ELLIOTT_WAVE"],
        "is_custom": False,
    },
    "TOP_WIN_RATE": {
        "name": "🛡️ Konservatif / High Win-Rate",
        "description": "Strategi dengan win rate empiris tertinggi di backtest",
        "strategies": ["SNR", "DONCHIAN_BREAKOUT", "ICHIMOKU_CLOUD", "SESSION_BREAKOUT", "AI_ML"],
        "is_custom": False,
    },
}

PRESETS_FILE_PATH = Path("ml_pipeline/data/strategy_presets.json")


def _get_all_presets() -> Dict[str, Any]:
    presets = dict(BUILTIN_PRESETS)
    if PRESETS_FILE_PATH.exists():
        try:
            custom = json.loads(PRESETS_FILE_PATH.read_text(encoding="utf-8"))
            for k, v in custom.items():
                v["is_custom"] = True
                presets[k] = v
        except Exception as e:
            logger.warning(f"Gagal membaca strategy_presets.json: {e}")
    return presets


def _save_custom_presets(custom_presets: Dict[str, Any]) -> None:
    PRESETS_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PRESETS_FILE_PATH.write_text(json.dumps(custom_presets, indent=2), encoding="utf-8")


@app.route("/api/strategies/toggle-all", methods=["POST"])
def api_strategies_toggle_all():
    """Aktifkan atau nonaktifkan semua strategi sekaligus."""
    global _enabled_strategies
    data = request.get_json(silent=True) or {}
    enable_all = data.get("enabled", True)
    for k in _enabled_strategies:
        _enabled_strategies[k] = bool(enable_all)
    logger.info(f"Semua strategi diubah menjadi: {'ENABLED' if enable_all else 'DISABLED'}")
    return jsonify({"status": "updated", "enabled": enable_all, "strategies": _enabled_strategies})


@app.route("/api/strategies/presets", methods=["GET"])
def api_strategies_presets_list():
    """Mengembalikan daftar semua preset strategi (built-in + custom)."""
    presets = _get_all_presets()
    result = []
    for k, v in presets.items():
        result.append({
            "key": k,
            "name": v.get("name", k),
            "description": v.get("description", ""),
            "strategies": v.get("strategies", []),
            "is_custom": bool(v.get("is_custom", False)),
        })
    return jsonify({"presets": result, "active_strategies": [s for s, on in _enabled_strategies.items() if on]})


@app.route("/api/strategies/presets/apply", methods=["POST"])
def api_strategies_presets_apply():
    """Menerapkan preset tertentu atau custom list strategi."""
    global _enabled_strategies
    data = request.get_json(silent=True) or {}
    preset_key = data.get("preset_key")
    custom_list = data.get("strategies")

    selected_set = set()
    if custom_list is not None and isinstance(custom_list, list):
        selected_set = set(custom_list)
    elif preset_key:
        presets = _get_all_presets()
        if preset_key not in presets:
            return jsonify({"error": f"Preset '{preset_key}' tidak ditemukan"}), 404
        selected_set = set(presets[preset_key].get("strategies", []))
    else:
        return jsonify({"error": "Wajib sertakan preset_key atau list strategies"}), 400

    for k in _enabled_strategies:
        _enabled_strategies[k] = (k in selected_set)

    logger.info(f"Preset '{preset_key}' diterapkan: {len(selected_set)} strategi aktif.")
    return jsonify({
        "status": "applied",
        "preset_key": preset_key,
        "enabled_count": sum(1 for on in _enabled_strategies.values() if on),
        "strategies": _enabled_strategies,
    })


@app.route("/api/strategies/presets/save", methods=["POST"])
def api_strategies_presets_save():
    """Simpan konfigurasi strategi saat ini sebagai preset custom baru."""
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    description = str(data.get("description", "Custom user preset")).strip()
    strategies = data.get("strategies")

    if not name:
        return jsonify({"error": "Nama preset wajib diisi"}), 400

    if strategies is None or not isinstance(strategies, list):
        strategies = [s for s, on in _enabled_strategies.items() if on]

    key = "CUSTOM_" + "".join(c if c.isalnum() else "_" for c in name).upper()

    custom_dict = {}
    if PRESETS_FILE_PATH.exists():
        try:
            custom_dict = json.loads(PRESETS_FILE_PATH.read_text(encoding="utf-8"))
        except Exception:
            custom_dict = {}

    custom_dict[key] = {
        "name": f"⭐ {name}",
        "description": description,
        "strategies": strategies,
        "is_custom": True,
    }
    _save_custom_presets(custom_dict)
    logger.info(f"Preset custom '{name}' ({key}) berhasil disimpan dengan {len(strategies)} strategi.")
    return jsonify({"status": "saved", "preset_key": key, "name": name, "strategies": strategies})


@app.route("/api/strategies/presets/delete", methods=["POST"])
def api_strategies_presets_delete():
    """Hapus preset custom."""
    data = request.get_json(silent=True) or {}
    preset_key = data.get("preset_key")

    if not preset_key:
        return jsonify({"error": "preset_key wajib diisi"}), 400

    if not PRESETS_FILE_PATH.exists():
        return jsonify({"error": "Belum ada preset custom tersimpan"}), 404

    try:
        custom_dict = json.loads(PRESETS_FILE_PATH.read_text(encoding="utf-8"))
        if preset_key in custom_dict:
            del custom_dict[preset_key]
            _save_custom_presets(custom_dict)
            return jsonify({"status": "deleted", "preset_key": preset_key})
        else:
            return jsonify({"error": f"Preset '{preset_key}' tidak ditemukan"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/strategies/toggle", methods=["POST"])
def api_strategies_toggle():
    """Toggle enable/disable status suatu strategi."""
    data = request.get_json(silent=True) or {}
    strategy_name = data.get("strategy_name")
    enabled = data.get("enabled", True)

    if not strategy_name or strategy_name not in _enabled_strategies:
        return jsonify({"error": f"Strategi '{strategy_name}' tidak dikenal"}), 400

    _enabled_strategies[strategy_name] = bool(enabled)
    logger.info(f"Strategi '{strategy_name}' ditoggle menjadi: {enabled}")
    return jsonify({"status": "updated", "strategy_name": strategy_name, "enabled": enabled})


@app.route("/api/strategy")
def api_strategy():
    """Info live indikator (EMA/RSI/ATR) + bias tren market untuk symbol dan timeframe aktif."""
    req_symbol = request.args.get("symbol", _symbol).strip().upper()
    req_timeframe = request.args.get("timeframe", _timeframe).strip().upper()

    try:
        candles = _connector.fetch_ohlcv(req_symbol, req_timeframe, count=100)
        df = _feature_engine.compute_features(candles)
        snapshot = _feature_engine.get_latest_snapshot(df)

        is_fx = "JPY" in req_symbol or ("USD" in req_symbol and "XAU" not in req_symbol and "BTC" not in req_symbol and "ETH" not in req_symbol)
        indicators = {
            "close": round(snapshot.close, 4 if is_fx else 2),
            "ema_fast": round(snapshot.ema_fast, 4 if is_fx else 2),
            "ema_slow": round(snapshot.ema_slow, 4 if is_fx else 2),
            "ema_trend": round(snapshot.ema_trend, 4 if is_fx else 2),
            "rsi": round(snapshot.rsi, 1),
            "atr": round(snapshot.atr, 4 if is_fx else 3),
            "trend_bias": "bullish" if snapshot.price_above_trend_ema else "bearish",
        }
    except (InsufficientDataError, Exception) as e:
        indicators = {"error": str(e)}

    return jsonify({
        "indicators": indicators,
        "risk_config": _risk_config_summary,
        "symbol": req_symbol,
        "timeframe": req_timeframe,
    })


@app.route("/api/news/sync", methods=["POST"])
def api_news_sync():
    """Sync ForexFactory news feed di background."""
    try:
        project_root = Path(__file__).resolve().parent
        script_path = project_root / "scripts" / "sync_news_calendar.py"
        res = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            timeout=20,
        )
        return jsonify({
            "status": "success",
            "returncode": res.returncode,
            "stdout": res.stdout,
            "stderr": res.stderr,
        })
    except Exception as e:
        logger.error(f"Gagal sync kalender berita: {e}")
        return jsonify({"error": str(e)}), 500


# --------------------------------------------------------------------------- #
# Kontrol Subprocess Bot
# --------------------------------------------------------------------------- #
def _drain_subprocess_output(proc: subprocess.Popen) -> None:
    """Baca stdout subprocess baris per baris di background thread, simpan ke buffer."""
    try:
        for line in iter(proc.stdout.readline, ""):
            if not line:
                break
            with _bot_log_lock:
                _bot_log_buffer.append(line.rstrip("\n"))
    except Exception as e:
        logger.warning(f"Gagal baca output subprocess bot: {e}")


@app.route("/api/bot/start", methods=["POST"])
def api_bot_start():
    """Jalankan run_bot.py sebagai subprocess dengan konfigurasi symbol, timeframe, mode, dan strategi terpilih."""
    global _bot_process, _bot_started_at, _bot_mode, _bot_symbol, _bot_timeframe

    if _bot_process is not None and _bot_process.poll() is None:
        return jsonify({"error": "Bot sudah berjalan (PID sudah aktif)."}), 409

    body = request.get_json(silent=True) or {}
    mode = body.get("mode", "DEMO").upper()
    sym = body.get("symbol", _symbol).strip().upper()
    tf = body.get("timeframe", _timeframe).strip().upper()

    # Safety check mode REAL
    if mode == "REAL":
        confirm_live = body.get("confirm_live", "")
        if confirm_live != "SAYA YAKIN LIVE":
            return jsonify({
                "error": "Konfirmasi mode REAL wajib: masukkan teks 'SAYA YAKIN LIVE' untuk melanjutkan."
            }), 400

    max_per_strat = int(body.get("max_positions_per_strategy", 1))
    max_total = int(body.get("max_concurrent_positions", 10))

    project_root = Path(__file__).resolve().parent
    cmd = [
        sys.executable,
        str(project_root / "run_bot.py"),
        "--mode", mode,
        "--symbol", sym,
        "--timeframe", tf,
        "--max-positions-per-strategy", str(max_per_strat),
        "--max-concurrent-positions", str(max_total),
        "--use-llm-confirmation",
        "--ollama-model", "qwen2.5:3b",
    ]

    if mode == "REAL":
        cmd += ["--no-interactive-confirm"]

    # Filter strategi aktif
    enabled_strats = [name for name, act in _enabled_strategies.items() if act]
    if enabled_strats:
        cmd += ["--enabled-strategies", ",".join(enabled_strats)]
    else:
        cmd += ["--disable-multi-strategy"]

    if body.get("enable_strategy_observer"):
        cmd += ["--enable-strategy-observer"]
    if _enable_ai_router:
        cmd += ["--enable-ai-router"]

    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(project_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            creationflags=creationflags,
        )
    except Exception as e:
        logger.error(f"Gagal start bot subprocess: {e}")
        return jsonify({"error": f"Gagal start bot: {e}"}), 500

    _bot_process = proc
    _bot_started_at = time.time()
    _bot_mode = mode
    _bot_symbol = sym
    _bot_timeframe = tf

    with _bot_log_lock:
        _bot_log_buffer.clear()
        _bot_log_buffer.append(f"=== Bot dimulai (PID {proc.pid}), mode {mode} | Symbol: {sym} {tf} ===")

    threading.Thread(target=_drain_subprocess_output, args=(proc,), daemon=True).start()

    logger.info(f"Bot subprocess dimulai: PID={proc.pid} mode={mode} symbol={sym} timeframe={tf}")
    return jsonify({"status": "started", "pid": proc.pid, "mode": mode, "symbol": sym, "timeframe": tf})


@app.route("/api/bot/stop", methods=["POST"])
def api_bot_stop():
    """Hentikan bot subprocess dengan graceful shutdown."""
    global _bot_process

    if _bot_process is None or _bot_process.poll() is not None:
        return jsonify({"error": "Bot tidak sedang berjalan."}), 409

    try:
        if os.name == "nt":
            import signal as _signal
            _bot_process.send_signal(_signal.CTRL_BREAK_EVENT)
        else:
            _bot_process.terminate()
        logger.info(f"Sinyal stop dikirim ke bot subprocess PID={_bot_process.pid}")
    except Exception as e:
        logger.error(f"Gagal kirim sinyal stop: {e}")
        return jsonify({"error": f"Gagal stop bot: {e}"}), 500

    return jsonify({"status": "stopping"})


@app.route("/api/bot/status")
def api_bot_status():
    running = _bot_process is not None and _bot_process.poll() is None
    with _bot_log_lock:
        recent_log = list(_bot_log_buffer)[-100:]

    return jsonify({
        "running": running,
        "pid": _bot_process.pid if (_bot_process is not None and running) else None,
        "mode": _bot_mode,
        "symbol": _bot_symbol,
        "timeframe": _bot_timeframe,
        "started_at": _bot_started_at,
        "recent_log": recent_log,
    })


@app.route("/api/news")
def api_news():
    """Jadwal berita & status blackout aktif."""
    try:
        events = load_news_calendar(DEFAULT_CALENDAR_PATH)
    except NewsCalendarError as e:
        return jsonify({"error": str(e)}), 500

    now = datetime.now(timezone.utc)
    window_start = now - timedelta(hours=24)
    window_end = now + timedelta(hours=48)

    upcoming = [e for e in events if window_start <= e.time_utc <= window_end]
    upcoming.sort(key=lambda e: e.time_utc)

    buffer_minutes = _risk_config_summary.get("news_blackout_buffer_minutes", 15)
    blackout_active = False
    blackout_event_name = None

    for e in upcoming:
        if e.impact != "high":
            continue
        if e.symbols and _symbol not in e.symbols:
            continue
        guard_start = e.time_utc - timedelta(minutes=buffer_minutes)
        guard_end = e.time_utc + timedelta(minutes=buffer_minutes)
        if guard_start <= now <= guard_end:
            blackout_active = True
            blackout_event_name = e.name
            break

    return jsonify({
        "events": [
            {
                "name": e.name,
                "time_utc": e.time_utc.isoformat(),
                "impact": e.impact,
                "symbols": e.symbols,
                "minutes_until": int((e.time_utc - now).total_seconds() / 60),
            }
            for e in upcoming
        ],
        "blackout_active": blackout_active,
        "blackout_event_name": blackout_event_name,
        "buffer_minutes": buffer_minutes,
        "calendar_path": DEFAULT_CALENDAR_PATH,
        "guard_enabled": _risk_config_summary.get("enable_news_blackout", True),
    })


@app.route("/api/strategy-signals")
def api_strategy_signals():
    """Data dari MultiStrategyObserver."""
    path = Path(STRATEGY_SIGNALS_PATH)
    if not path.exists():
        return jsonify({"available": False, "summary": [], "recent_signals": []})

    try:
        df = pd.read_csv(path, dtype={
            "strategy_name": "object", "direction": "object", "reason": "object",
            "trend_regime": "object", "volatility_regime": "object", "session_regime": "object",
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if df.empty:
        return jsonify({"available": True, "summary": [], "recent_signals": []})

    summary = []
    for name, group in df.groupby("strategy_name"):
        signals = group[group["direction"] != "HOLD"]
        summary.append({
            "strategy_name": name,
            "total_observed": int(len(group)),
            "signal_count": int(len(signals)),
            "buy_count": int((signals["direction"] == "BUY").sum()),
            "sell_count": int((signals["direction"] == "SELL").sum()),
        })

    non_hold = df[df["direction"] != "HOLD"].tail(30).iloc[::-1]
    recent_signals = []
    for _, row in non_hold.iterrows():
        recent_signals.append({
            "time": row["time"],
            "strategy_name": row["strategy_name"],
            "direction": row["direction"],
            "confidence": None if pd.isna(row["confidence"]) else float(row["confidence"]),
            "reason": row["reason"],
            "trend_regime": row["trend_regime"],
            "volatility_regime": row["volatility_regime"],
            "session_regime": row["session_regime"],
        })

    return jsonify({"available": True, "summary": summary, "recent_signals": recent_signals})


@app.route("/api/decisions")
def api_decisions():
    """Ambil baris terakhir dari audit_trail.log."""
    try:
        if _audit_log_path is None or not _audit_log_path.exists():
            return jsonify([])

        lines = _audit_log_path.read_text(encoding="utf-8").strip().splitlines()
        recent_lines = lines[-50:][::-1]

        decisions: List[Dict[str, Any]] = []
        for line in recent_lines:
            try:
                decisions.append(json.loads(line))
            except json.JSONDecodeError:
                continue

        return jsonify(decisions)
    except Exception as e:
        logger.error(f"api_decisions error: {e}")
        return jsonify({"error": str(e)}), 500


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def main() -> None:
    try:
        _init_connection()
    except ConfigError as e:
        logger.critical(f"CONFIG ERROR: {e}")
        return
    except AccountManagerError as e:
        logger.critical(f"Gagal connect ke MT5: {e}")
        return

    logger.info("Dashboard siap. Buka http://localhost:5000 di browser.")
    app.run(host="127.0.0.1", port=5000, debug=False)


@app.route("/api/regime/current", methods=["GET"])
def api_regime_current():
    """Mengembalikan status rezim pasar real-time dan rekomendasi strategi AI."""
    global _feature_engine, _symbol, _timeframe, _dynamic_router, _enable_ai_router, _connector
    if _dynamic_router is None:
        _dynamic_router = DynamicStrategyRouter()

    sym = request.args.get("symbol") or _symbol or "XAUUSD"
    sym = sym.strip()
    tf = request.args.get("timeframe") or _timeframe or "M15"
    tf = tf.strip().upper()

    try:
        if _connector is None:
            _init_connection()

        candles = _connector.fetch_ohlcv(sym, tf, count=100) if _connector else []
        if not candles:
            return jsonify({
                "regime": "CHOPPY_SIDEWAYS",
                "description": "Menunggu data candle MT5...",
                "confidence": 0.5,
                "ai_autopilot_enabled": _enable_ai_router,
                "recommended_strategies": [s for s, on in _enabled_strategies.items() if on],
                "filtered_strategies": [],
            })

        if _feature_engine is None:
            _feature_engine = FeatureEngine()

        df = _feature_engine.compute_features(candles)
        snapshot = _feature_engine.get_latest_snapshot(df)
        detection, active_strats, filtered_strats = _dynamic_router.route_strategies(
            snapshot=snapshot,
            close_price=snapshot.close,
            manual_enabled=_enabled_strategies,
            enable_ai_autopilot=_enable_ai_router,
        )

        return jsonify({
            "regime": detection.regime.value,
            "description": detection.description,
            "confidence": detection.confidence,
            "ai_autopilot_enabled": _enable_ai_router,
            "recommended_strategies": active_strats,
            "filtered_strategies": filtered_strats,
            "features": detection.features,
        })
    except Exception as e:
        logger.warning(f"api_regime_current warning: {e}")
        return jsonify({
            "regime": "CHOPPY_SIDEWAYS",
            "description": f"Kondisi Netral",
            "confidence": 0.5,
            "ai_autopilot_enabled": _enable_ai_router,
            "recommended_strategies": [s for s, on in _enabled_strategies.items() if on],
            "filtered_strategies": [],
        })


@app.route("/api/router/toggle", methods=["POST"])
def api_router_toggle():
    """Mengaktifkan / menonaktifkan mode AI Auto-Pilot (Fase 2)."""
    global _enable_ai_router
    body = request.get_json(silent=True) or {}
    enabled = body.get("enabled", not _enable_ai_router)
    _enable_ai_router = bool(enabled)
    logger.info(f"AI Dynamic Router Auto-Pilot diubah menjadi: {'ENABLED' if _enable_ai_router else 'DISABLED'}")
    return jsonify({"ai_autopilot_enabled": _enable_ai_router})


@app.route("/api/trades/sync", methods=["POST", "GET"])
def api_trades_sync():
    """Manual trigger sinkronisasi penuh riwayat trade dari MT5 ke kalender."""
    global _tracker, _connector
    try:
        if _connector is None or _tracker is None:
            try:
                _init_connection()
            except Exception as e:
                logger.warning(f"Gagal _init_connection di api_trades_sync: {e}")

        if _tracker is not None:
            _tracker.sync_all_from_mt5_history(days=14)
        cal_data = _get_calendar_data_dict()
        return jsonify({
            "status": "success",
            "message": "Histori transaksi berhasil disinkronkan dari MT5",
            "calendar": cal_data,
        })
    except Exception as e:
        logger.error(f"api_trades_sync error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/trades/calendar", methods=["GET"])
def api_trades_calendar():
    """Mengembalikan rekap harian P/L dan histori trade per tanggal untuk Trading Journal Calendar."""
    return jsonify(_get_calendar_data_dict())


@app.route("/api/ai/llm-status", methods=["GET"])
def api_ai_llm_status():
    """
    Mengembalikan status akurat koneksi Ollama:
    - OFFLINE: Server Ollama mati / port 11434 tidak merespon.
    - STANDBY: Server Ollama aktif di background, tapi model qwen2.5:3b belum dimuat ke RAM/VRAM.
    - ONLINE: Model qwen2.5:3b aktif running di memory dan siap inferensi seketika.
    """
    import urllib.request
    target_model = "qwen2.5:3b"
    server_online = False
    model_running = False
    running_models = []
    available_models = []
    vram_used_bytes = 0

    try:
        req = urllib.request.urlopen("http://localhost:11434/api/ps", timeout=1.0)
        ps_data = json.loads(req.read().decode("utf-8"))
        server_online = True
        for m in ps_data.get("models", []):
            m_name = m.get("name", "")
            running_models.append(m_name)
            if target_model in m_name:
                model_running = True
                vram_used_bytes = m.get("size_vram", 0)
    except Exception:
        server_online = False

    if server_online:
        try:
            req2 = urllib.request.urlopen("http://localhost:11434/api/tags", timeout=1.0)
            tags_data = json.loads(req2.read().decode("utf-8"))
            available_models = [m.get("name", "") for m in tags_data.get("models", [])]
        except Exception:
            pass

    if not server_online:
        state_code = "OFFLINE"
        state_msg = "Server Ollama mati / belum dinyalakan"
    elif not model_running:
        state_code = "STANDBY"
        state_msg = f"Server aktif, tapi model {target_model} belum dimuat di memory"
    else:
        state_code = "ONLINE"
        state_msg = f"Model {target_model} aktif di memory ({vram_used_bytes / (1024*1024):.0f} MB VRAM) & siap"

    tracker = LLMSurvivalTracker()
    st = tracker.stats
    total_decided = st.wins + st.losses
    win_rate = round((st.wins / total_decided) * 100.0, 1) if total_decided > 0 else 0.0

    return jsonify({
        "status": state_code,
        "online": model_running,
        "server_online": server_online,
        "message": state_msg,
        "target_model": target_model,
        "running_models": running_models,
        "available_models": available_models,
        "vram_mb": round(vram_used_bytes / (1024 * 1024), 1),
        "survival_score": round(st.survival_score, 1),
        "survival_label": st.status_label,
        "total_evaluations": st.total_evaluations,
        "approved_trades": st.approved_trades,
        "rejected_trades": st.rejected_trades,
        "wins": st.wins,
        "losses": st.losses,
        "win_rate": win_rate,
        "saved_losses_hero": st.saved_losses_hero,
        "missed_wins_cowardice": st.missed_wins_cowardice,
    })


@app.route("/api/ai/llm-preload", methods=["POST"])
def api_ai_llm_preload():
    """Manual trigger untuk memuat (warm up) model Qwen ke RAM/VRAM."""
    import urllib.request
    try:
        req = urllib.request.Request(
            "http://localhost:11434/api/generate",
            data=json.dumps({"model": "qwen2.5:3b", "prompt": "ping", "stream": False, "keep_alive": "15m"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return jsonify({"status": "success", "message": "Model Qwen 2.5 3B berhasil dimuat ke VRAM!"})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500


@app.route("/api/trust-manager/dossiers", methods=["GET"])
def api_trust_manager_dossiers():
    """Mengembalikan data Trust Score, probabilitas kemenangan Multi-Armed Bandit (Thompson Sampling), dan status karantina."""
    tm = StrategyTrustManager()
    dossiers = []
    for name, d in tm.dossiers.items():
        wr = round((d.total_wins / d.total_trades) * 100.0, 1) if d.total_trades > 0 else 0.0
        dossiers.append({
            "strategy_name": name,
            "trust_score": round(d.trust_score, 1),
            "status_label": d.status_label,
            "in_jail": d.in_jail,
            "jail_reason": d.jail_reason,
            "consecutive_losses": d.consecutive_losses,
            "shadow_wins_streak": d.shadow_wins_streak,
            "bandit_alpha": round(d.bandit_alpha, 2),
            "bandit_beta": round(d.bandit_beta, 2),
            "expected_bandit_prob": round(d.expected_bandit_prob * 100.0, 1),
            "net_profit": round(d.net_profit, 2),
            "win_rate": wr,
            "total_trades": d.total_trades,
        })
    return jsonify({"dossiers": dossiers})


@app.route("/api/strategy-presets/optuna", methods=["GET"])
def api_strategy_presets_optuna():
    """Mengembalikan parameter optimal hasil Bayesian Optimization (Optuna)."""
    presets = load_strategy_presets()
    return jsonify({"presets": presets})


@app.route("/api/obsidian/sync", methods=["POST"])
def api_obsidian_sync():
    """Manual sync seluruh rapor strategi & LLM scorecard ke Obsidian Vault."""
    try:
        tm = StrategyTrustManager()
        tm.sync_to_obsidian()
        return jsonify({"status": "success", "message": "Obsidian Vault berhasil disinkronkan!"})
    except Exception as e:
        logger.error(f"Gagal sync ke Obsidian: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/macro/status", methods=["GET"])
def api_macro_status():
    """Mengembalikan status Macro Bias D1 (EMA 200) dan Gold Seasonality."""
    global _connector, _symbol
    mf = MacroTrendFilter()
    candles_d1 = []
    if _connector is not None:
        try:
            candles_d1 = _connector.fetch_ohlcv(_symbol, "D1", count=250)
        except Exception:
            pass
    res = mf.evaluate_daily_bias(candles_d1)
    return jsonify({
        "bias": res.bias.value,
        "direction_score": res.direction_score,
        "ema_50": res.ema_50,
        "ema_200": res.ema_200,
        "current_close": res.current_close,
        "seasonality": res.seasonality.value,
        "seasonality_desc": res.seasonality_desc,
        "summary": res.summary_reason,
        "is_bullish_favored": res.is_bullish_favored,
        "is_bearish_favored": res.is_bearish_favored,
    })


@app.route("/api/m5/health", methods=["GET"])
def api_m5_health():
    """Mengembalikan status M5 Sniping Health, Spread/ATR ratio, VWAP, dan Level Psikologis."""
    global _connector, _symbol
    trigger = M5ConfluenceTrigger()
    candles_m5 = []
    current_spread = 20.0
    current_price = 2400.0

    if _connector is not None:
        try:
            candles_m5 = _connector.fetch_ohlcv(_symbol, "M5", count=100)
            quote = _connector.fetch_quote(_symbol)
            if quote:
                current_spread = quote.spread
                current_price = quote.bid
        except Exception:
            pass

    res_buy = trigger.evaluate_confluence(candles_m5, proposed_direction=TradeDirection.BUY, current_spread_points=current_spread)
    near_rn, nearest_rn, rn_desc = RoundNumberLevels.is_near_round_number(current_price, tolerance=2.0)
    vwap_val, _ = VWAPEngine.compute_intraday_vwap(candles_m5)

    return jsonify({
        "spread_points": current_spread,
        "spread_ok": res_buy.spread_ok,
        "spread_atr_ratio": res_buy.spread_atr_ratio,
        "vwap_price": round(vwap_val, 2),
        "nearest_round_number": nearest_rn,
        "round_number_desc": rn_desc,
        "m5_summary": res_buy.summary,
    })


@app.route("/api/desk/<path:subpath>", methods=["GET", "POST"])
def api_desk_bridge(subpath: str):
    """Bridge ke TradingAgents + Vibe-Trading Desk Engine (agent_desk/desk/web.py)."""
    desk_root = str(Path(__file__).resolve().parent / "agent_desk")
    if desk_root not in sys.path:
        sys.path.insert(0, desk_root)
    from desk import web as desk_web

    body = (request.get_json(silent=True) or {}) if request.method == "POST" else dict(request.args)
    code, payload = desk_web.dispatch(request.method, f"/api/desk/{subpath}", body)
    return jsonify(payload), code


def main():
    try:
        _init_connection()
    except Exception as e:
        logger.warning(f"MT5 belum terhubung saat startup (mode riset/SIGNAL tetap berjalan): {e}")
    logger.info("Starting TradingAgents + Vibe-Trading HTML Dashboard on http://127.0.0.1:5000 ...")
    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()
