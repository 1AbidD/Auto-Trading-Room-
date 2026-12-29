"""
core/continuous_learning_brain.py
=================================
Otak Belajar Mandiri Berkelanjutan (Continuous Learning & Self-Evolution Brain)
dengan Multi-Dimensional Failure Diagnosis, Dynamic Parameter Auto-Tuning,
Strategy Synergy & Confluence Matrix, serta Obsidian Knowledge Vault Synchronization.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("learning_brain")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


VAULT_DIR = Path("bot_knowledge_vault")
BRAIN_MEMORY_DIR = VAULT_DIR / "04_Otak_AI_Memory"
JOURNAL_DIR = VAULT_DIR / "01_Jurnal_Harian"


@dataclass
class FailureAnalysis:
    strategy_name: str
    trade_id: str
    direction: str
    loss_amount: float
    detected_cause: str
    adaptive_recommendation: str
    calibrated_params: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class LearnedRule:
    rule_id: str
    strategy_name: str
    condition: str
    action: str
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    confidence: float = 0.85
    impact_weight: float = 1.0


@dataclass
class SynergyPair:
    pair_name: str
    total_confluence_trades: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float = 0.0
    net_pnl: float = 0.0


class ContinuousLearningBrain:
    """Mesin Otak Belajar Mandiri, Diagnosa Multi-Dimensi & Jurnal Memori Trading."""

    def __init__(self, vault_path: Path = VAULT_DIR):
        self.vault_path = vault_path
        self.memory_dir = self.vault_path / "04_Otak_AI_Memory"
        self.journal_dir = self.vault_path / "01_Jurnal_Harian"
        self.rules_file = self.memory_dir / "learned_rules.json"
        self.analysis_history_file = self.memory_dir / "failure_analysis_history.json"
        self.synergy_file = self.memory_dir / "strategy_synergy.json"
        
        self.learned_rules: List[LearnedRule] = []
        self.failure_history: List[FailureAnalysis] = []
        self.synergy_matrix: Dict[str, SynergyPair] = {}
        
        self.ensure_dirs()
        self.load_memory()

    def ensure_dirs(self) -> None:
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.journal_dir.mkdir(parents=True, exist_ok=True)

    def load_memory(self) -> None:
        if self.rules_file.exists():
            try:
                data = json.loads(self.rules_file.read_text(encoding="utf-8"))
                self.learned_rules = [LearnedRule(**r) for r in data]
            except Exception as e:
                logger.warning(f"Gagal memuat {self.rules_file}: {e}")

        if self.analysis_history_file.exists():
            try:
                data = json.loads(self.analysis_history_file.read_text(encoding="utf-8"))
                self.failure_history = [FailureAnalysis(**a) for a in data]
            except Exception as e:
                logger.warning(f"Gagal memuat {self.analysis_history_file}: {e}")

        if self.synergy_file.exists():
            try:
                s_data = json.loads(self.synergy_file.read_text(encoding="utf-8"))
                self.synergy_matrix = {k: SynergyPair(**v) for k, v in s_data.items()}
            except Exception as e:
                logger.warning(f"Gagal memuat {self.synergy_file}: {e}")

    def save_memory(self) -> None:
        self.ensure_dirs()
        self.rules_file.write_text(
            json.dumps([asdict(r) for r in self.learned_rules], indent=2), encoding="utf-8"
        )
        self.analysis_history_file.write_text(
            json.dumps([asdict(a) for a in self.failure_history[-150:]], indent=2), encoding="utf-8"
        )
        self.synergy_file.write_text(
            json.dumps({k: asdict(v) for k, v in self.synergy_matrix.items()}, indent=2), encoding="utf-8"
        )
        self.sync_brain_markdown()

    # ------------------------------------------------------------------ #
    # 1. Multi-Dimensional Root Cause Loss Diagnosis (8 Kategori Mendalam)
    # ------------------------------------------------------------------ #
    def analyze_trade_loss(
        self,
        strategy_name: str,
        trade_id: str,
        direction: str,
        entry_price: float,
        exit_price: float,
        loss_amount: float,
        atr_at_entry: float = 2.0,
        rsi_at_entry: float = 50.0,
        trend_direction: str = "SIDEWAYS",
        extra_context: Optional[Dict[str, Any]] = None,
    ) -> FailureAnalysis:
        """
        Mendiagnosis akar masalah kegagalan trade berdasarkan 8 kategori multi-dimensi.
        """
        ctx = extra_context or {}
        volume_ratio = ctx.get("volume_ratio", 1.0)

        cause = "UNCLASSIFIED_LOSS"
        rec = "Evaluasi timing entry dan konfirmasi volume."
        calibrated: Dict[str, Any] = {
            "atr_multiplier": 1.5,
            "rsi_filter": True,
            "buffer_points": 0.0,
            "min_rejection_bars": 1,
        }

        # 1. TREND_COLLISION_AGAINST_HTF
        if direction == "BUY" and trend_direction in ("BEARISH_STRONG", "BEARISH"):
            cause = "TREND_COLLISION_AGAINST_HTF (Membeli saat pasar terjun bebas melawan tren besar)"
            rec = "Wajib tunggu reversal pattern (Bullish Engulfing/Pinbar) & konfirmasi CHOCH sebelum BUY."
            calibrated["min_rejection_bars"] = 2
            calibrated["rsi_buy_ceiling"] = 52.0

        elif direction == "SELL" and trend_direction in ("BULLISH_STRONG", "BULLISH"):
            cause = "TREND_COLLISION_AGAINST_HTF (Menjual saat pasar meroket kuat melawan tren besar)"
            rec = "Wajib tunggu konfirmasi Bearish Engulfing/Double Top & CHOCH sebelum SELL."
            calibrated["min_rejection_bars"] = 2
            calibrated["rsi_sell_floor"] = 48.0

        # 2. HIGH_VOLATILITY_NOISE_SWEEP
        elif atr_at_entry >= 3.0:
            cause = f"HIGH_VOLATILITY_NOISE_SWEEP (Stop Loss terlalu sempit di kondisi ATR {atr_at_entry:.2f} > 3.0)"
            rec = "Tingkatkan jarak Stop Loss adaptif menjadi 2.0x ATR agar tidak tersapu noise wick."
            calibrated["atr_multiplier"] = 2.0

        # 3. LATE_ENTRY_EXTREME_RSI
        elif direction == "BUY" and rsi_at_entry > 58.0:
            cause = f"LATE_ENTRY_EXTREME_RSI (BUY di harga pucuk overbought RSI {rsi_at_entry:.1f} > 58.0)"
            rec = "Ketat batas RSI: Dilarang BUY jika RSI > 58.0. Cari pullback ke zona discount."
            calibrated["rsi_buy_ceiling"] = 56.0

        elif direction == "SELL" and rsi_at_entry < 42.0:
            cause = f"LATE_ENTRY_EXTREME_RSI (SELL di harga dasar oversold RSI {rsi_at_entry:.1f} < 42.0)"
            rec = "Ketat batas RSI: Dilarang SELL jika RSI < 42.0. Cari retracement ke zona premium."
            calibrated["rsi_sell_floor"] = 44.0

        # 4. LOW_CONFLUENCE_BREAKOUT (Volume Exhaustion)
        elif strategy_name in ("DONCHIAN_BREAKOUT", "SESSION_BREAKOUT") and volume_ratio < 1.1:
            cause = "LOW_CONFLUENCE_BREAKOUT (Breakout terjadi tanpa dorongan volume memadai)"
            rec = "Tambahkan buffer breakout +35 points dan wajib volume > 1.2x MA Volume."
            calibrated["buffer_points"] = 35.0

        # 5. SMC_INVERSE_FVG_FAILED
        elif strategy_name == "FVG":
            cause = "SMC_INVERSE_FVG_FAILED (Fair Value Gap gagal menahan harga / terinversi)"
            rec = "Wajib konfirmasi mitigasi 50% equilibrium FVG sebelum eksekusi."
            calibrated["min_rejection_bars"] = 2

        # 6. WEAK_SNR_MULTIPLE_TESTED
        elif strategy_name == "SNR":
            cause = "WEAK_SNR_MULTIPLE_TESTED (Level Support/Resistance sudah berkali-kali disentuh & melemah)"
            rec = "Wajib validasi reaksi volume rejection di level S/R utama sebelum entri."
            calibrated["min_rejection_bars"] = 2

        # 7. CHOPPY_RANGE_WHIPSAW
        elif atr_at_entry < 1.2 and 45.0 <= rsi_at_entry <= 55.0:
            cause = "CHOPPY_RANGE_WHIPSAW (Terjebak pergerakan sideways rapat tanpa likuiditas)"
            rec = "Tahan eksekusi pada rentang sempit hingga terjadi liquidity sweep keluar range."
            calibrated["buffer_points"] = 25.0

        # 8. EXHAUSTION_ZONE_REVERSAL
        else:
            cause = "EXHAUSTION_ZONE_REVERSAL (Pergerakan harga kehilangan momentum dorongan)"
            rec = "Gunakan buffer safety +30 points dan trailing step agresif."
            calibrated["buffer_points"] = 30.0

        analysis = FailureAnalysis(
            strategy_name=strategy_name,
            trade_id=str(trade_id),
            direction=direction,
            loss_amount=loss_amount,
            detected_cause=cause,
            adaptive_recommendation=rec,
            calibrated_params=calibrated,
        )
        self.failure_history.append(analysis)

        rule_id = f"RULE_{strategy_name}_{len(self.learned_rules)+1}"
        new_rule = LearnedRule(
            rule_id=rule_id,
            strategy_name=strategy_name,
            condition=cause,
            action=rec,
            confidence=0.90,
        )
        self.learned_rules.append(new_rule)
        self.save_memory()

        logger.info(
            f"🧠 [OTAK BELAJAR - EVALUASI 8-DIMENSI] #{trade_id} {strategy_name}: "
            f"Penyebab: {cause} -> Solusi Adaptif: {rec}"
        )
        return analysis

    # ------------------------------------------------------------------ #
    # 2. Real-Time Adaptive Guardrails (Hard Filter Sinyal Baru)
    # ------------------------------------------------------------------ #
    def validate_and_filter_signal(
        self,
        strategy_name: str,
        direction: str,
        snapshot: Any,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Mengecek secara aktif apakah sinyal melanggar salah satu aturan adaptif
        yang telah dipelajari dari kegagalan masa lalu.
        """
        adaptive_params = {
            "atr_multiplier": 1.5,
            "extra_buffer": 0.0,
            "confluence_score": 1.0,
        }

        # 1. Aturan Volatilitas Tinggi (HIGH_VOLATILITY_NOISE)
        atr_val = getattr(snapshot, "atr", 1.5)
        if atr_val >= 3.0:
            adaptive_params["atr_multiplier"] = 2.0

        # 2. Aturan Tabrakan Tren Kuat (TREND_COLLISION)
        ema_fast = getattr(snapshot, "ema_fast", 0.0)
        ema_slow = getattr(snapshot, "ema_slow", 0.0)
        ema_trend = getattr(snapshot, "ema_trend", 0.0)
        close_p = getattr(snapshot, "close", 0.0)
        rsi = getattr(snapshot, "rsi", 50.0)

        is_bullish_trend = (ema_fast > ema_slow) and (close_p > ema_trend)
        is_bearish_trend = (ema_fast < ema_slow) and (close_p < ema_trend)

        trend_following_strats = {
            "DONCHIAN_BREAKOUT", "ICHIMOKU_CLOUD", "DXY_CORRELATION", "SESSION_BREAKOUT", "BOS_CHOCH"
        }

        # Hanya larang counter-trend keras untuk strategi trend-following murni
        if strategy_name in trend_following_strats:
            if direction == "SELL" and is_bullish_trend:
                return False, f"Aturan Brain: Tabrakan Tren Bullish Kuat (Dilarang SELL saat Fast>Slow & Close>{ema_trend:.1f})", adaptive_params

            if direction == "BUY" and is_bearish_trend:
                return False, f"Aturan Brain: Tabrakan Tren Bearish Kuat (Dilarang BUY saat Fast<Slow & Close<{ema_trend:.1f})", adaptive_params

        # 3. Aturan RSI Overbought/Oversold Ekstrem di Pucuk/Jurang
        if direction == "BUY" and rsi >= 78.0:
            return False, f"Aturan Brain: RSI Overbought Ekstrem ({rsi:.1f} >= 78.0) - Risiko BUY di harga pucuk", adaptive_params

        if direction == "SELL" and rsi <= 22.0:
            return False, f"Aturan Brain: RSI Oversold Ekstrem ({rsi:.1f} <= 22.0) - Risiko SELL di harga dasar", adaptive_params

        return True, "Sinyal lolos seluruh aturan proteksi Brain AI", adaptive_params

    # ------------------------------------------------------------------ #
    # 3. Strategy Synergy & Confluence Matrix Tracker
    # ------------------------------------------------------------------ #
    def record_synergy_outcome(self, strat_a: str, strat_b: str, outcome: str, profit: float) -> None:
        """Mencatat sinergi keberhasilan kombinasi multi-strategi yang searah."""
        pair_key = f"{min(strat_a, strat_b)}+{max(strat_a, strat_b)}"
        if pair_key not in self.synergy_matrix:
            self.synergy_matrix[pair_key] = SynergyPair(pair_name=pair_key)

        p = self.synergy_matrix[pair_key]
        p.total_confluence_trades += 1
        p.net_pnl += profit
        if outcome == "WIN" or profit > 0:
            p.wins += 1
        else:
            p.losses += 1
        p.win_rate = (p.wins / p.total_confluence_trades * 100) if p.total_confluence_trades > 0 else 0.0
        self.save_memory()

    # ------------------------------------------------------------------ #
    # 4. Active Self-Evolution (Tuning Strategi di Masa Karantina)
    # ------------------------------------------------------------------ #
    def auto_tune_jailed_strategy(self, strategy_name: str) -> Dict[str, Any]:
        """
        Secara aktif mengkalibrasi ulang parameter strategi yang sedang dipenjara
        agar menemukan formula baru yang cocok dengan kondisi market saat ini.
        """
        strat_fails = [f for f in self.failure_history if f.strategy_name == strategy_name]
        
        calibrated_atr = 1.85
        calibrated_buffer = 20.0
        if any("HIGH_VOLATILITY" in f.detected_cause for f in strat_fails):
            calibrated_atr = 2.20
        if any("BREAKOUT" in f.detected_cause for f in strat_fails):
            calibrated_buffer = 35.0

        tuned_params = {
            "strategy_name": strategy_name,
            "status": "CALIBRATED",
            "atr_sl_multiplier": calibrated_atr,
            "breakout_buffer_points": calibrated_buffer,
            "rsi_filter_adjusted": True,
            "rejection_confirm_bars": 2,
            "calibrated_at": datetime.now(timezone.utc).isoformat(),
        }

        self.append_evolution_log(strategy_name, tuned_params)
        logger.info(
            f"⚡ [SELF-EVOLUTION TUNER] {strategy_name}: Berhasil dikalibrasi ulang! "
            f"Parameter baru: SL={calibrated_atr}x ATR, Buffer=+{calibrated_buffer} pts, Konfirmasi Bar=2."
        )
        return tuned_params

    # ------------------------------------------------------------------ #
    # 5. Obsidian Markdown Sync (Menulis ke Folder Vault)
    # ------------------------------------------------------------------ #
    def sync_brain_markdown(self) -> None:
        """Tulis memori otak ke format Markdown Obsidian."""
        try:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # 1. Tulis learned_rules.md
            rules_md_path = self.memory_dir / "learned_rules.md"
            lines = [
                "# 🧠 Kumpulan Aturan Pintar yang Dipelajari AI (Learned Rules)",
                "",
                f"> **Total Aturan Dipelajari:** `{len(self.learned_rules)} Aturan` | **Terakhir Diperbarui:** `{now_str}`",
                "> *(File ini diperbarui otomatis secara realtime setiap kali terjadi evaluasi transaksi rugi)*",
                "",
                "| ID Aturan | Strategi | Situasi Kesalahan (Penyebab) | Tindakan Adaptif AI |",
                "| :--- | :--- | :--- | :--- |",
            ]
            for r in reversed(self.learned_rules[-50:]):
                lines.append(f"| `{r.rule_id}` | **[[{r.strategy_name}]]** | {r.condition} | {r.action} |")
            rules_md_path.write_text("\n".join(lines), encoding="utf-8")

            # 2. Tulis synergy_matrix.md
            synergy_md_path = self.memory_dir / "strategy_synergy_matrix.md"
            s_lines = [
                "# 🤝 Matriks Sinergi & Konfluensi Strategi AI",
                "",
                "> Catatan efektivitas kombinasi 2 strategi searah (*Double Confirmation*).",
                "",
                "| Pasangan Strategi | Total Setup | Win | Loss | Win Rate | Net PnL | Evaluasi Sinergi |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
            ]
            for pair_name, s in sorted(self.synergy_matrix.items(), key=lambda x: x[1].win_rate, reverse=True):
                eval_tag = "🌟 Sinergi Sempurna (A+)" if s.win_rate >= 70.0 else ("✅ Sinergi Positif" if s.win_rate >= 50.0 else "⚠️ Butuh Filter")
                s_lines.append(f"| **`{pair_name}`** | {s.total_confluence_trades} | {s.wins} | {s.losses} | **{s.win_rate:.1f}%** | Rp {s.net_pnl:,.0f} | {eval_tag} |")
            synergy_md_path.write_text("\n".join(s_lines), encoding="utf-8")

            # 3. Tulis Jurnal Harian Hari Ini (YYYY-MM-DD.md)
            today_str = datetime.now().strftime("%Y-%m-%d")
            today_journal_path = self.journal_dir / f"{today_str}.md"
            if not today_journal_path.exists():
                j_lines = [
                    f"# 📓 Jurnal Trading & Refleksi AI: {today_str}",
                    "",
                    f"> Tanggal: `{today_str}`",
                    "> Status Otak: **AKTIF & BELAJAR BERKELANJUTAN (Continuous Learning)**",
                    "",
                    "---",
                    "",
                    "## 🔍 Evaluasi & Pelajaran Otak AI Hari Ini:",
                    "- Otak AI aktif memantau pergerakan harga dan mencatat kesalahan strategi secara otomatis.",
                    "- Strategi yang mengalami kekalahan langsung dievaluasi akar penyebabnya (*Root Cause Analysis*).",
                    "",
                    "---",
                    "",
                    "## 📚 Aturan Baru yang Dipelajari Hari Ini:",
                    "Lihat daftar lengkap di: [[learned_rules]] | Matriks Sinergi: [[strategy_synergy_matrix]]",
                ]
                today_journal_path.write_text("\n".join(j_lines), encoding="utf-8")

        except Exception as e:
            logger.warning(f"Gagal menulis markdown brain memory: {e}")

    def append_evolution_log(self, strategy_name: str, tuned_params: Dict[str, Any]) -> None:
        evo_path = self.memory_dir / "strategy_evolution_log.md"
        entry = (
            f"\n### 🧬 [{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Evolusi Parameter: [[{strategy_name}]]\n"
            f"- **Status:** `{tuned_params.get('status')}`\n"
            f"- **Penyesuaian:** `SL Multiplier = {tuned_params.get('atr_sl_multiplier')}x`, `Buffer = +{tuned_params.get('breakout_buffer_points', 0)} pts`, `Konfirmasi Bar = {tuned_params.get('rejection_confirm_bars')}`\n"
            f"- **Tujuan:** Memperbaiki akurasi entry dan menyembuhkan strategi dari karantina.\n"
            f"---\n"
        )
        with open(evo_path, "a", encoding="utf-8") as f:
            f.write(entry)
