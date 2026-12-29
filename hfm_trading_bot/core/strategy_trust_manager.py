"""
core/strategy_trust_manager.py
==============================
Sistem Rewards & Punishment (Trust Rating & Jail Engine) + Obsidian Vault Sync.

Aturan Utama:
1. Setiap strategi mulai dengan Trust Score = 100.0.
2. REWARDS:
   - Menang (+WIN): +15 Poin, reset consecutive_losses ke 0, tambah consecutive_wins +1.
   - Menang Besar / Tangga Profit: +25 Poin.
   - Streak 2+ Wins: Bonus +10 Poin.
3. PUNISHMENT:
   - Kalah (-LOSS): -25 Poin, reset consecutive_wins ke 0, tambah consecutive_losses +1.
   - Peringatan: Kalah 3x beruntun -> Cooldown.
   - HUKUMAN MATI / FULL JAIL: Kalah 10x BERUNTUN (Consecutive Losses = 10) atau Skor < 50:
     -> Strategi masuk ke "PENJARA REHABILITASI (Shadow Mode)".
     -> DILARANG KERAS menyentuh uang nyata di MT5.
4. REHABILITASI & REINKARNASI (Shadow Mode):
   - Di penjara, strategi tetap mencatat sinyal virtual di latar belakang.
   - Jika berhasil mencetak 3 KEMENANGAN VIRTUAL BERUNTUN (Shadow Win Streak = 3):
     -> Hukuman dicabut! Strategi dihidupkan kembali (Reborn) dengan Trust Score = 100.0 dan diizinkan live trading!
5. OBSIDIAN VAULT SYNC:
   - Otomatis mencatat jurnal harian dan rapor strategi ke folder Markdown (bot_knowledge_vault/).
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


logger = logging.getLogger("trust_manager")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


VAULT_DIR = Path("bot_knowledge_vault")
STATE_FILE = Path("ml_pipeline/data/strategy_trust_scores.json")

ALL_STRATEGIES = [
    "AI_ML", "SNR", "FVG", "ORDER_BLOCK", "LIQUIDITY", "ELLIOTT_WAVE",
    "BOS_CHOCH", "DIVERGENCE", "SESSION_BREAKOUT", "DXY_CORRELATION",
    "BB_MEAN_REVERSION", "PREMIUM_DISCOUNT", "FIBONACCI_RETRACE",
    "ICT_KILLZONE", "CANDLE_PATTERN", "DONCHIAN_BREAKOUT", "ICHIMOKU_CLOUD"
]


@dataclass
class StrategyDossier:
    strategy_name: str
    trust_score: float = 100.0
    consecutive_losses: int = 0
    consecutive_wins: int = 0
    total_wins: int = 0
    total_losses: int = 0
    total_trades: int = 0
    net_profit: float = 0.0
    in_jail: bool = False
    jail_reason: str = ""
    shadow_wins_streak: int = 0
    status_label: str = "AKTIF"  # AKTIF / ELITE / COOLDOWN / DI_PENJARA
    bandit_alpha: float = 1.0     # Parameter Alpha Beta Distribution (Prior = 1.0)
    bandit_beta: float = 1.0      # Parameter Beta Beta Distribution (Prior = 1.0)
    expected_bandit_prob: float = 0.50  # E[theta] = alpha / (alpha + beta)
    sampled_bandit_theta: float = 0.50  # Nilai sampel Thompson Sampling terbaru
    last_updated: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class StrategyTrustManager:
    """Pengelola Sistem Kepercayaan, Hadiah, Hukuman, dan Sinkronisasi Obsidian."""

    def __init__(self, state_path: Path = STATE_FILE, vault_path: Path = VAULT_DIR):
        self.state_path = state_path
        self.vault_path = vault_path
        self.dossiers: Dict[str, StrategyDossier] = {}
        self.load_state()
        self.ensure_vault_structure()

    # ------------------------------------------------------------------ #
    # State Persistence
    # ------------------------------------------------------------------ #
    def load_state(self) -> None:
        """Muat skor trust dari file JSON lokal atau inisialisasi awal."""
        if self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                valid_keys = set(StrategyDossier.__dataclass_fields__.keys())
                for k, v in data.items():
                    filtered_v = {key: val for key, val in v.items() if key in valid_keys}
                    self.dossiers[k] = StrategyDossier(**filtered_v)
                logger.info(f"TrustManager: Memuat data rapor untuk {len(self.dossiers)} strategi.")
            except Exception as e:
                logger.warning(f"Gagal memuat {self.state_path}: {e}")
                self.dossiers = {}

        # Pastikan seluruh 17 strategi terdaftar
        for strat in ALL_STRATEGIES:
            if strat not in self.dossiers:
                self.dossiers[strat] = StrategyDossier(strategy_name=strat)

    def save_state(self) -> None:
        """Simpan status skor ke JSON dan sinkronkan ke Obsidian."""
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        dump_dict = {k: asdict(v) for k, v in self.dossiers.items()}
        self.state_path.write_text(json.dumps(dump_dict, indent=2), encoding="utf-8")
        self.sync_to_obsidian()

    # ------------------------------------------------------------------ #
    # Check Permission: Can Strategy Trade Live?
    # ------------------------------------------------------------------ #
    def can_trade_live(self, strategy_name: str) -> Tuple[bool, str]:
        """
        Memeriksa apakah strategi diizinkan buka posisi live di MT5.
        Returns (boleh_live, alasan)
        """
        dossier = self.dossiers.get(strategy_name)
        if not dossier:
            return True, "Strategi baru / default"

        if dossier.in_jail:
            return False, f"DI PENJARA REHABILITASI (Kalah {dossier.consecutive_losses}x beruntun). Butuh 3x menang di Shadow Mode untuk bebas."

        if dossier.consecutive_losses >= 10 or dossier.trust_score < 50.0:
            dossier.in_jail = True
            dossier.status_label = "DI_PENJARA"
            dossier.jail_reason = f"Mencapai batas 10x kalah beruntun ({dossier.consecutive_losses}x) atau skor di bawah 50 ({dossier.trust_score:.1f})."
            self.save_state()
            return False, dossier.jail_reason

        return True, "Izin diberikan (Status Aktif / Terpercaya)"

    # ------------------------------------------------------------------ #
    # Trade Result Event (Rewards & Punishment)
    # ------------------------------------------------------------------ #
    def record_trade_outcome(self, strategy_name: str, outcome: str, profit: float) -> StrategyDossier:
        """
        Panggil setiap kali sebuah posisi MT5 selesai (WIN / LOSS / BREAKEVEN).
        Menerapkan Rewards & Punishment matematis.
        """
        if strategy_name not in self.dossiers:
            self.dossiers[strategy_name] = StrategyDossier(strategy_name=strategy_name)

        dossier = self.dossiers[strategy_name]
        dossier.total_trades += 1
        dossier.net_profit += profit
        dossier.last_updated = datetime.now(timezone.utc).isoformat()

        win_rate = (dossier.total_wins / dossier.total_trades * 100) if dossier.total_trades > 0 else 0.0
        is_win = (outcome == "WIN" or profit > 10.0)
        is_loss = (outcome == "LOSS" or profit < -10.0)

        # 1. Update Multi-Armed Bandit Beta Parameters with Recency Decay (gamma = 0.98)
        dossier.bandit_alpha = 1.0 + (dossier.bandit_alpha - 1.0) * 0.98
        dossier.bandit_beta = 1.0 + (dossier.bandit_beta - 1.0) * 0.98

        if is_win:
            # --- REWARDS SYSTEM ---
            dossier.total_wins += 1
            dossier.consecutive_losses = 0
            dossier.consecutive_wins += 1
            dossier.bandit_alpha += 1.5 if (profit >= 70000) else 1.0

            reward = 15.0
            if profit >= 70000:
                reward = 25.0  # Big win reward
            if dossier.consecutive_wins >= 2:
                reward += 10.0  # Streak bonus

            # Jika strategi masih defisit / minus PnL, trust score dibatasi maksimal 110.0
            max_allowed = 110.0 if dossier.net_profit < 0 else 200.0
            dossier.trust_score = min(max_allowed, dossier.trust_score + reward)

            if dossier.trust_score >= 120.0 and dossier.net_profit > 0 and win_rate >= 50.0:
                dossier.status_label = "ELITE"
            elif dossier.net_profit < 0:
                dossier.status_label = "AKTIF (DRAWDOWN)"
            else:
                dossier.status_label = "AKTIF"

            logger.info(
                f"🎁 [REWARD DIBERIKAN] {strategy_name}: +{reward:.0f} Poin! "
                f"Trust Score: {dossier.trust_score:.1f} (Streak: {dossier.consecutive_wins}W, PnL: Rp {dossier.net_profit:,.0f}, "
                f"Bandit Alpha/Beta: {dossier.bandit_alpha:.2f}/{dossier.bandit_beta:.2f})"
            )

        elif is_loss:
            # --- PUNISHMENT SYSTEM ---
            dossier.total_losses += 1
            dossier.consecutive_wins = 0
            dossier.consecutive_losses += 1
            dossier.bandit_beta += 1.5 if (dossier.consecutive_losses >= 2) else 1.0

            penalty = 25.0
            if dossier.consecutive_losses >= 2:
                penalty = 35.0  # Repeat loss penalty

            dossier.trust_score = max(0.0, dossier.trust_score - penalty)

            # Cek Syarat Hukuman Penjara (3x Kalah Beruntun, Skor < 60, atau Defisit > Rp 500rb)
            if dossier.consecutive_losses >= 3 or dossier.trust_score < 60.0 or dossier.net_profit < -500000.0:
                dossier.in_jail = True
                dossier.status_label = "DI_PENJARA"
                dossier.jail_reason = f"Kalah {dossier.consecutive_losses}x beruntun / Defisit Rp {dossier.net_profit:,.0f} / Skor {dossier.trust_score:.1f}."
                logger.error(
                    f"🔒💥 [HUKUMAN PENJARA DIAKTIFKAN] {strategy_name} RESMI MASUK PENJARA! "
                    f"{dossier.jail_reason} Order live dibekukan, beralih ke Shadow Testing."
                )
            else:
                dossier.status_label = "AKTIF (DRAWDOWN)" if dossier.net_profit < 0 else "AKTIF"

        dossier.expected_bandit_prob = round(
            dossier.bandit_alpha / (dossier.bandit_alpha + dossier.bandit_beta), 4
        )
        self.save_state()
        return dossier

    # ------------------------------------------------------------------ #
    # Multi-Armed Bandit: Thompson Sampling
    # ------------------------------------------------------------------ #
    def sample_thompson_probability(self, strategy_name: str) -> float:
        """
        Draw sampel nilai probabilitas kemenangan dari distribusi Beta(alpha, beta).
        Theta ~ Beta(alpha, beta)
        Memberikan keseimbangan matematis antara Eksploitasi (strategi gacor)
        dan Eksplorasi (strategi yang baru pulih).
        """
        dossier = self.dossiers.get(strategy_name)
        if not dossier:
            return 0.50

        try:
            import random
            theta = random.betavariate(dossier.bandit_alpha, dossier.bandit_beta)
        except Exception:
            theta = dossier.bandit_alpha / (dossier.bandit_alpha + dossier.bandit_beta)

        dossier.sampled_bandit_theta = round(float(theta), 4)
        return dossier.sampled_bandit_theta

    # ------------------------------------------------------------------ #
    # Shadow Mode Rehabilitation (Testing di Balik Layar)
    # ------------------------------------------------------------------ #
    def record_shadow_outcome(self, strategy_name: str, is_win: bool) -> bool:
        """
        Mencatat hasil simulasi virtual untuk strategi yang sedang di penjara.
        Jika berhasil 3x menang beruntun -> Reinkarnasi / Bebas dari Penjara!
        Returns True jika berhasil bebas, False jika masih di penjara.
        """
        dossier = self.dossiers.get(strategy_name)
        if not dossier or not dossier.in_jail:
            return False

        if is_win:
            dossier.shadow_wins_streak += 1
            logger.info(
                f"🕊️ [SHADOW TESTING] {strategy_name} menang virtual ({dossier.shadow_wins_streak}/3). "
                f"Sisa {3 - dossier.shadow_wins_streak} kemenangan lagi untuk bebas dari penjara."
            )
            if dossier.shadow_wins_streak >= 3:
                # REINKARNASI / BEBAS PENJARA!
                dossier.in_jail = False
                dossier.trust_score = 100.0
                dossier.consecutive_losses = 0
                dossier.shadow_wins_streak = 0
                dossier.status_label = "REHABILITATED_REBORN"
                dossier.jail_reason = ""
                logger.info(
                    f"🎉🕊️ [REINKARNASI BERHASIL] {strategy_name} RESMI BEBAS DARI PENJARA! "
                    f"Berhasil membuktikan 3x menang di Shadow Mode. Diizinkan live trading kembali."
                )
                self.save_state()

                # Tulis sertifikat kelulusan ke Obsidian
                evo_path = self.vault_path / "04_Otak_AI_Memory" / "strategy_evolution_log.md"
                try:
                    evo_path.parent.mkdir(parents=True, exist_ok=True)
                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    cert = (
                        f"\n### 🎓 [{now_str}] KELULUSAN REHABILITASI: [[{strategy_name}]]\n"
                        f"- **Hasil:** Lulus Uji Coba Virtual (3/3 Kemenangan Beruntun)\n"
                        f"- **Status Baru:** `REHABILITATED_REBORN` (Trust Score direset ke 100.0)\n"
                        f"- **Otoritas:** Izin Live Trading Diberikan Kembali.\n"
                        f"---\n"
                    )
                    with open(evo_path, "a", encoding="utf-8") as f:
                        f.write(cert)
                except Exception as e:
                    logger.warning(f"Gagal menulis log evolusi: {e}")

                return True
        else:
            dossier.shadow_wins_streak = 0
            logger.warning(
                f"🔒 [SHADOW TESTING] {strategy_name} kalah virtual di masa penjara. Reset progres rehabilitasi."
            )

        self.save_state()
        return False

    # ------------------------------------------------------------------ #
    # Obsidian Vault Generator (.md files)
    # ------------------------------------------------------------------ #
    def ensure_vault_structure(self) -> None:
        """Buat struktur folder Obsidian Vault lengkap."""
        folders = [
            self.vault_path / "01_Jurnal_Harian",
            self.vault_path / "02_Rapor_Strategi",
            self.vault_path / "03_Pelajaran_Pasar",
            self.vault_path / "04_Otak_AI_Memory",
        ]
        for f in folders:
            f.mkdir(parents=True, exist_ok=True)

        readme_file = self.vault_path / "README_OBSIDIAN.md"
        if not readme_file.exists():
            readme_content = """# 🧠 HFM AI Trading Bot - Obsidian Knowledge Vault

Selamat datang di Vault Catatan Otak & Trading Journal AI Bot Anda!

## 📁 Struktur Navigasi Vault:
- **[[01_Jurnal_Harian]]**: Catatan harian trading, P/L, dan evaluasi pergerakan market.
- **[[02_Rapor_Strategi]]**: Rapor Trust Score, Status Penjara (Jail), dan Rekor Kemenangan 17 Strategi.
- **[[03_Pelajaran_Pasar]]**: Teori dan ilmu SMC / Technical Analysis untuk meningkatkan skill trading Anda.
- **[[04_Otak_AI_Memory]]**: Memori episodik AI (support/resistance penting dan pola anomali harga).

## 💡 Tips Penggunaan di Obsidian:
1. Buka aplikasi Obsidian -> **Open folder as vault** -> Pilih folder `bot_knowledge_vault`.
2. Tekan **`Ctrl + G`** untuk membuka **Graph View** dan melihat visual jaringan otak AI secara interaktif!
"""
            readme_file.write_text(readme_content, encoding="utf-8")

    def sync_to_obsidian(self) -> None:
        """Tulis rapor strategi & jurnal harian ke format Markdown Obsidian."""
        try:
            self.ensure_vault_structure()

            # 1. Tulis Rapor Masing-masing Strategi (.md)
            strat_dir = self.vault_path / "02_Rapor_Strategi"
            for name, d in self.dossiers.items():
                file_path = strat_dir / f"{name}.md"
                win_rate = (d.total_wins / d.total_trades * 100) if d.total_trades > 0 else 0.0
                status_emoji = "👑 ELITE" if d.status_label == "ELITE" else ("🔒 DI PENJARA" if d.in_jail else ("⚠️ DRAWDOWN" if d.net_profit < 0 else "🟢 AKTIF"))

                bandit_prob_pct = d.expected_bandit_prob * 100

                md_content = f"""# 📊 Rapor Strategi: {name}

> Status Saat Ini: **{status_emoji}**  
> Trust Score: **{d.trust_score:.1f} / 200.0**  
> Probabilitas Kemenangan Bandit $\\mathbb{{E}}[\\theta]$: **{bandit_prob_pct:.1f}%**  
> Parameter Distribusi Beta: **$\\alpha={d.bandit_alpha:.2f}, \\beta={d.bandit_beta:.2f}$**  
> Terakhir Diperbarui: `{d.last_updated}`

---

## 📈 Statistik Performa Nyata:
- **Total Transaksi:** `{d.total_trades}`
- **Menang (Wins):** `{d.total_wins}`
- **Kalah (Losses):** `{d.total_losses}`
- **Win Rate:** `{win_rate:.1f}%`
- **Net Realized P/L:** `Rp {d.net_profit:,.2f}`

---

## ⚖️ Status Rewards & Punishment:
- **Kekalahan Beruntun Saat Ini:** `{d.consecutive_losses} / 3` *(Kalah 3x beruntun / Defisit = Masuk Penjara)*
- **Kemenangan Beruntun Saat Ini:** `{d.consecutive_wins}`
- **Status Penjara (Jail):** `{'YA (Hukuman Aktif)' if d.in_jail else 'TIDAK (Bebas Trading)'}`
- **Progres Rehabilitasi Shadow Mode:** `{d.shadow_wins_streak} / 3 Menang Virtual`
- **Alasan Hukuman:** *{d.jail_reason or 'Tidak ada hukuman, performa baik.'}*

---

## 🔗 Tautan Terkait:
- [[README_OBSIDIAN]]
- Jurnal Harian: [[01_Jurnal_Harian]]
"""
                file_path.write_text(md_content, encoding="utf-8")

            # 2. Tulis Rangkuman Indeks Rapor (INDEX_RAPOR.md)
            index_path = strat_dir / "00_INDEX_RAPOR.md"
            idx_content = "# 🏆 Papan Peringkat Trust Score & Multi-Armed Bandit (Thompson Sampling)\n\n"
            idx_content += "| Strategi | Trust Score | Status | Win Rate | Bandit Prob $\\mathbb{E}[\\theta]$ | Beta $\\alpha / \\beta$ | Net P/L |\n"
            idx_content += "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |\n"

            sorted_dossiers = sorted(self.dossiers.values(), key=lambda x: (x.trust_score, x.expected_bandit_prob), reverse=True)
            for d in sorted_dossiers:
                wr = (d.total_wins / d.total_trades * 100) if d.total_trades > 0 else 0.0
                tag = "👑 ELITE" if d.status_label == "ELITE" else ("🔒 PENJARA" if d.in_jail else ("⚠️ DRAWDOWN" if d.net_profit < 0 else "🟢 AKTIF"))
                b_prob = f"{d.expected_bandit_prob * 100:.1f}%"
                b_param = f"{d.bandit_alpha:.1f} / {d.bandit_beta:.1f}"
                idx_content += f"| [[{d.strategy_name}]] | **{d.trust_score:.1f}** | {tag} | {wr:.1f}% | **{b_prob}** | `{b_param}` | Rp {d.net_profit:,.0f} |\n"

            index_path.write_text(idx_content, encoding="utf-8")

        except Exception as e:
            logger.warning(f"Gagal sync ke Obsidian: {e}")
