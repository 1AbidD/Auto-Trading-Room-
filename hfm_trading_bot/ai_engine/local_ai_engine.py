"""
ai_engine/local_ai_engine.py
============================
Signal provider berbasis AI/ML lokal untuk bot trading HFM.

Arsitektur:
1. ONNXSignalModel -- runtime inference ONNX CPU/DirectML lokal
2. OllamaClient -- High-Stakes LLM Survival Reasoning (Qwen 2.5 3B) + Obsidian Vault Integration
3. LLMSurvivalTracker -- Sistem Rewards & Punishment untuk LLM (Scorecard & Survival Status)
4. LocalAIEngine -- facade yang mengintegrasikan ONNX + LLM + Fallback ke MainLoop
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import numpy as np

from core.feature_engine import FeatureSnapshot
from core.main_loop import SignalDecision, SignalProvider
from core.risk_manager import TradeDirection

logger = logging.getLogger("local_ai_engine")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.propagate = False


CLASS_LABELS: Tuple[str, ...] = ("SELL", "HOLD", "BUY")
FEATURE_COLUMNS: Tuple[str, ...] = ("ema_fast", "ema_slow", "ema_trend", "rsi", "atr", "close")


class AIEngineError(Exception):
    """Base exception untuk error di modul local_ai_engine."""


class ModelNotLoadedError(AIEngineError):
    """Dilempar saat inferensi dipanggil sebelum model berhasil dimuat."""


class FeatureVectorError(AIEngineError):
    """Dilempar saat panjang / tipe feature vector tidak sesuai ekspektasi model."""


class OllamaUnavailableError(AIEngineError):
    """Dilempar saat Ollama gagal dihubungi atau timeout."""


@dataclass
class AIEngineConfig:
    onnx_model_path: Optional[str] = "ai_engine/models/xauusd_m15.onnx"
    use_llm_confirmation: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"
    ollama_timeout_seconds: float = 35.0
    min_confidence_threshold: float = 0.60
    min_ml_confidence: float = 0.60
    feature_names: List[str] = field(default_factory=lambda: list(FEATURE_COLUMNS))


# --------------------------------------------------------------------------- #
# LLMSurvivalTracker -- Rewards & Punishment Khusus untuk Penalaran LLM
# --------------------------------------------------------------------------- #
@dataclass
class LLMSurvivalStats:
    survival_score: float = 100.0
    total_evaluations: int = 0
    approved_trades: int = 0
    rejected_trades: int = 0
    wins: int = 0
    losses: int = 0
    saved_losses_hero: int = 0
    missed_wins_cowardice: int = 0
    status_label: str = "🔥 THRIVING"
    last_updated: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class LLMSurvivalTracker:
    """Melacak Reputasi & Kelangsungan Hidup LLM (Rewards & Punishment)."""

    def __init__(self, vault_path: Path = Path("bot_knowledge_vault")):
        self.vault_path = vault_path
        self.scorecard_file = self.vault_path / "02_Rapor_Strategi" / "00_LLM_SURVIVAL_SCORECARD.md"
        self.stats_file = Path("ml_pipeline/data/llm_survival_stats.json")
        self.stats = LLMSurvivalStats()
        self.load_stats()

    def load_stats(self) -> None:
        if self.stats_file.exists():
            try:
                data = json.loads(self.stats_file.read_text(encoding="utf-8"))
                self.stats = LLMSurvivalStats(**data)
            except Exception:
                pass

    def save_stats(self) -> None:
        try:
            self.stats_file.parent.mkdir(parents=True, exist_ok=True)
            self.stats_file.write_text(json.dumps(asdict(self.stats), indent=2), encoding="utf-8")
            self.sync_scorecard_markdown()
        except Exception as e:
            logger.warning(f"Gagal menyimpan stats LLM: {e}")

    def record_trade_result(
        self,
        approved_by_llm: bool,
        is_win: bool,
        pnl: float = 0.0,
        missed_win: bool = False,
    ) -> None:
        """Panggil setiap kali trade hasil evaluasi LLM (atau shadow rejection) selesai."""
        self.stats.total_evaluations += 1
        if approved_by_llm:
            self.stats.approved_trades += 1
            if is_win:
                self.stats.wins += 1
                self.stats.survival_score = min(200.0, self.stats.survival_score + 35.0)
                logger.info(f"🏆 [LLM SURVIVAL REWARD] +35.0 Poin! Profit nyata menghidupi server. Skor: {self.stats.survival_score:.1f}")
            else:
                self.stats.losses += 1
                self.stats.survival_score = max(0.0, self.stats.survival_score - 30.0)
                logger.warning(f"🚨 [LLM SURVIVAL PENALTY] -30.0 Poin! LLM meloloskan trade rugi! Skor: {self.stats.survival_score:.1f}")
        else:
            self.stats.rejected_trades += 1
            if missed_win:
                self.stats.missed_wins_cowardice += 1
                self.stats.survival_score = max(0.0, self.stats.survival_score - 15.0)
                logger.warning(f"⚠️ [LLM MISSED-WIN PENALTY] -15.0 Poin! LLM terlalu penakut dan menolak setup yang ternyata PROFIT! Skor: {self.stats.survival_score:.1f}")
            elif not is_win:
                self.stats.saved_losses_hero += 1
                self.stats.survival_score = min(200.0, self.stats.survival_score + 15.0)
                logger.info(f"🛡️ [LLM SAVED-LOSS HERO] +15.0 Poin! Penolakan terbukti menyelamatkan modal dari kerugian. Skor: {self.stats.survival_score:.1f}")

        if self.stats.survival_score >= 120.0:
            self.stats.status_label = "🔥 THRIVING (Server Aman & Proaktif Menghasilkan Profit)"
        elif self.stats.survival_score >= 70.0:
            self.stats.status_label = "⚠️ AT RISK (Waspada Stagnasi / Kesalahan Analisis)"
        else:
            self.stats.status_label = "🚨 DANGER ZONE (Ancaman Shutdown - Wajib Re-evaluasi Setup)"

        self.stats.last_updated = datetime.now(timezone.utc).isoformat()
        self.save_stats()

    def sync_scorecard_markdown(self) -> None:
        """Tuliskan kartu rapor LLM ke Obsidian Vault."""
        try:
            self.scorecard_file.parent.mkdir(parents=True, exist_ok=True)
            wr = (self.stats.wins / self.stats.approved_trades * 100) if self.stats.approved_trades > 0 else 0.0
            content = f"""# 🧠 Rapor Kelangsungan Hidup LLM Reasoning (Qwen 2.5 3B)

> **Status Kelangsungan Hidup:** `{self.stats.status_label}`
> **Survival Score:** `{self.stats.survival_score:.1f} / 200.0`
> **Terakhir Diperbarui:** `{self.stats.last_updated}`

---

## 📊 Statistik Keputusan & Akurasi Penalaran:
| Metrik | Nilai | Keterangan |
| :--- | :---: | :--- |
| **Total Sinyal Dievaluasi** | `{self.stats.total_evaluations}` | Total permintaan analisis masuk ke LLM |
| **Sinyal Disetujui (Executed)** | `{self.stats.approved_trades}` | Keputusan `confirm: true` |
| **Sinyal Ditolak (Filtered)** | `{self.stats.rejected_trades}` | Keputusan `confirm: false` |
| **Akurasi Trade Disetujui (Win Rate)** | **`{wr:.1f}%`** | `{self.stats.wins} Menang` / `{self.stats.losses} Kalah` |
| **Penyelamatan Modal (*Saved-Loss Hero*)** | **`{self.stats.saved_losses_hero}x`** | Sinyal jebakan berbahaya yang berhasil dihindari (+15 Poin) |
| **Peluang Terlewat (*Cowardice / Missed Win*)** | **`{self.stats.missed_wins_cowardice}x`** | Penolakan sinyal bagus yang seharusnya profit (-15 Poin) |

---

## 📜 Aturan Rewards & Punishment LLM:
- **+35 Poin (*Primary Reward*):** Menyetujui trade dan trade tersebut menghasilkan **PROFIT** (Menghidupi biaya server).
- **+15 Poin (*Saved-Loss Hero*):** Menolak sinyal jebakan yang terbukti berujung **LOSS**.
- **-15 Poin (*Cowardice Penalty*):** Menolak sinyal bagus yang terbukti menghasilkan **PROFIT**.
- **-30 Poin (*Critical Penalty*):** Lalai dan meloloskan trade yang berujung **LOSS**.
"""
            self.scorecard_file.write_text(content, encoding="utf-8")
        except Exception as e:
            logger.warning(f"Gagal menulis markdown LLM Scorecard: {e}")


# --------------------------------------------------------------------------- #
# ONNXSignalModel
# --------------------------------------------------------------------------- #
class ONNXSignalModel:
    def __init__(self, model_path: Union[str, Path, None] = None, session: Optional[Any] = None):
        self.model_path = Path(model_path) if model_path else None
        self._session: Optional[Any] = session

    def load(self) -> None:
        if self._session is not None:
            return
        if not self.model_path or not self.model_path.exists():
            raise ModelNotLoadedError(f"File model ONNX tidak ditemukan: {self.model_path}")
        try:
            import onnxruntime as ort
            self._session = ort.InferenceSession(str(self.model_path), providers=["CPUExecutionProvider"])
            logger.info(f"Model ONNX berhasil dimuat dari {self.model_path}")
        except Exception as exc:
            raise ModelNotLoadedError(f"Gagal menginisialisasi InferenceSession: {exc}") from exc

    @property
    def expected_input_dim(self) -> Optional[int]:
        if self._session is None:
            return None
        try:
            inputs = self._session.get_inputs()
            if inputs and len(inputs[0].shape) > 1 and isinstance(inputs[0].shape[1], int):
                return inputs[0].shape[1]
        except Exception:
            pass
        return None

    def predict_proba(self, feature_vector: np.ndarray) -> Dict[str, float]:
        if self._session is None:
            raise ModelNotLoadedError("Model belum dimuat. Panggil load() dulu.")

        input_name = self._session.get_inputs()[0].name
        input_data = feature_vector.reshape(1, -1).astype(np.float32)
        outputs = self._session.run(None, {input_name: input_data})
        proba_raw = outputs[1] if len(outputs) > 1 else outputs[0]

        if isinstance(proba_raw, list) and len(proba_raw) > 0 and isinstance(proba_raw[0], dict):
            proba_row = proba_raw[0]
            return {label: float(proba_row.get(i, 0.0)) for i, label in enumerate(CLASS_LABELS)}

        proba_array = np.asarray(proba_raw).reshape(-1)
        if len(proba_array) != len(CLASS_LABELS):
            raise AIEngineError(f"Output model ({len(proba_array)}) tidak sesuai ({len(CLASS_LABELS)}).")
        return {label: float(p) for label, p in zip(CLASS_LABELS, proba_array)}


# --------------------------------------------------------------------------- #
# OllamaClient -- High-Stakes LLM Survival Reasoning (Qwen 2.5 3B)
# --------------------------------------------------------------------------- #
class OllamaClient:
    """Client Reasoning LLM Lokal (Qwen 2.5 3B) dengan High-Stakes Survival Prompt."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5:3b",
        timeout_seconds: float = 35.0,
        http_post: Optional[Callable[..., Any]] = None,
        vault_path: Path = Path("bot_knowledge_vault"),
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.vault_path = vault_path
        self.survival_tracker = LLMSurvivalTracker(vault_path=vault_path)
        if http_post is not None:
            self._http_post = http_post
        else:
            import requests
            self._http_post = requests.post

    def _get_obsidian_knowledge_context(self, current_direction: TradeDirection, strategy_name: str = "GENERAL") -> str:
        """
        Membaca maksimal 5-8 aturan pintar terkurasi (Actionable IF-THEN Rules)
        dari memory Obsidian untuk diinjeksikan langsung ke prompt LLM (Context Injection).
        """
        rules_file = self.vault_path / "04_Otak_AI_Memory" / "learned_rules.json"
        if rules_file.exists():
            try:
                data = json.loads(rules_file.read_text(encoding="utf-8"))
                if isinstance(data, list) and data:
                    strat_specific: List[str] = []
                    general_rules: List[str] = []

                    for r in reversed(data):
                        strat = r.get("strategy_name", "").strip()
                        cond = r.get("condition", "").strip()
                        action = r.get("action", "").strip()
                        if not cond or not action:
                            continue

                        rule_str = f"- [{strat}] Saat {cond} -> AKSI: {action}"

                        if strat == strategy_name:
                            if rule_str not in strat_specific and len(strat_specific) < 3:
                                strat_specific.append(rule_str)
                        else:
                            if rule_str not in general_rules and len(general_rules) < 5:
                                general_rules.append(rule_str)

                    # Gabungkan maksimal 5-8 aturan terpenting
                    combined = strat_specific + general_rules
                    final_rules = combined[:8]

                    if final_rules:
                        return "Aturan Pencegahan Kesalahan Relevan (Contekan Terkurasi):\n" + "\n".join(final_rules)
            except Exception as e:
                logger.debug(f"Gagal memuat aturan learned_rules.json: {e}")
        return "Tidak ada larangan spesifik di memori Obsidian."

    def confirm_signal(
        self,
        symbol: str,
        direction: TradeDirection,
        snapshot: FeatureSnapshot,
        ml_confidence: float,
        strategy_name: str = "GENERAL",
    ) -> Dict[str, Any]:
        """
        Minta LLM (Qwen 2.5 3B) mengkonfirmasi sinyal dengan High-Stakes Survival Prompt.
        """
        obsidian_rules = self._get_obsidian_knowledge_context(direction, strategy_name)
        prompt = self._build_prompt(
            symbol=symbol,
            direction=direction,
            snapshot=snapshot,
            ml_confidence=ml_confidence,
            strategy_name=strategy_name,
            obsidian_rules=obsidian_rules,
            survival_score=self.survival_tracker.stats.survival_score,
        )

        try:
            response = self._http_post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.1},
                },
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except Exception as exc:
            raise OllamaUnavailableError(f"Gagal menghubungi Ollama server ({self.model}): {exc}") from exc

        try:
            body = response.json()
            raw_text = body.get("response", "")
            parsed = json.loads(raw_text)
            confirm = bool(parsed.get("confirm", False))
            reasoning = str(parsed.get("reasoning", ""))
        except Exception as exc:
            raise OllamaUnavailableError(f"Respons Ollama tidak bisa di-parse: {exc}") from exc

        return {"confirm": confirm, "reasoning": reasoning}

    @staticmethod
    def _build_prompt(
        symbol: str,
        direction: TradeDirection,
        snapshot: FeatureSnapshot,
        ml_confidence: float,
        strategy_name: str = "GENERAL",
        obsidian_rules: str = "",
        survival_score: float = 100.0,
    ) -> str:
        return f"""Kamu adalah Proactive Alpha Trader AI untuk akun trading {symbol}.
⚠️ HUKUM KELANGSUNGAN HIDUP SERVER:
1. Akun ini memiliki BIAYA OPERASIONAL SERVER & SEWA LISTRIK yang wajib dibayar dari PROFIT TRADING.
2. JIKA KAMU TERLALU PENAKUT DAN MENOLAK SEMUA PELUANG, SERVER AKAN DIMATIKAN KARENA KEHABISAN BIAYA SEWA!
3. JIKA KAMU MENOLAK TRADE YANG SEHARUSNYA PROFIT, KAMU DIHUKUM PENALTI PENGEKUT (-15 POIN).
4. SATU-SATUNYA CARA KAMU BERTAHAN HIDUP ADALAH: BERANI MENGAMBIL PELUANG A+ SETUP DENGAN RISK-TO-REWARD BAGUS!
Skor Kelangsungan Hidupmu saat ini: {survival_score:.1f}/200.0.

Kamus Indikator Pasar:
- RSI Normal: 30 s/d 70 (Kondisi ideal trading, bukan overbought/oversold!).
- RSI > 75: Overbought ekstrem (Dilarang BUY di harga puncak).
- RSI < 25: Oversold ekstrem (Dilarang SELL di dasar jurang).
- Tren Bearish (Fast < Slow): Sinyal SELL adalah sinyal A+ Tren (Wajib disetujui!).
- Tren Bullish (Fast > Slow): Sinyal BUY adalah sinyal A+ Tren (Wajib disetujui!).
- Reversal di Support/Resistance/Fibonacci: Valid jika ada rejection candle.

Konteks Transaksi:
- Symbol: {symbol}
- Strategi: {strategy_name}
- Sinyal: {direction.value} (Confidence: {ml_confidence:.2f})
- Harga: {snapshot.close} | RSI: {snapshot.rsi:.1f} | ATR: {snapshot.atr:.4f}
- Trend: Fast={snapshot.ema_fast:.2f}, Slow={snapshot.ema_slow:.2f}, Trend200={snapshot.ema_trend:.2f}

{obsidian_rules}

Panduan Keputusan:
1. SETUJUI ({{"confirm": true, "reasoning": "alasan teknikal"}}) jika sinyal searah tren ATAU setup pembalikan valid di S/R/Fibonacci/FVG dengan RSI normal (30-70). Jangan takut mengambil peluang!
2. TOLAK ({{"confirm": false, "reasoning": "alasan penolakan"}}) HANYA jika sinyal benar-benar fatal (contoh: BUY di puncak RSI > 75 atau SELL di dasar RSI < 25).

Jawab HANYA dalam format JSON:
{{"confirm": true atau false, "reasoning": "alasan singkat 1 kalimat"}}
"""


# --------------------------------------------------------------------------- #
# LocalAIEngine -- Main Facade
# --------------------------------------------------------------------------- #
class LocalAIEngine:
    def __init__(
        self,
        config: AIEngineConfig,
        onnx_model: Optional[ONNXSignalModel] = None,
        ollama_client: Optional[OllamaClient] = None,
        fallback_provider: Optional[SignalProvider] = None,
    ):
        self.config = config
        self.fallback_provider = fallback_provider
        self._model: Optional[ONNXSignalModel] = None
        self._model_load_error: Optional[str] = None

        model_to_load = onnx_model
        if model_to_load is None and config.onnx_model_path:
            model_to_load = ONNXSignalModel(config.onnx_model_path)

        if model_to_load is not None:
            try:
                model_to_load.load()
                self._model = model_to_load
            except ModelNotLoadedError as exc:
                self._model_load_error = str(exc)
                logger.warning(f"Model ONNX gagal dimuat, fallback: {exc}")

        self.ollama_client: Optional[OllamaClient] = ollama_client
        if self.ollama_client is None and config.use_llm_confirmation:
            self.ollama_client = OllamaClient(
                base_url=config.ollama_base_url,
                model=config.ollama_model,
                timeout_seconds=config.ollama_timeout_seconds,
            )

    @property
    def is_model_loaded(self) -> bool:
        return self._model is not None

    def _build_feature_vector(self, snapshot: FeatureSnapshot) -> np.ndarray:
        expected_dim = self._model.expected_input_dim if self._model else None
        if expected_dim == len(FEATURE_COLUMNS) or expected_dim == 6:
            cols = list(FEATURE_COLUMNS)
        elif expected_dim is not None and expected_dim == len(self.config.feature_names):
            cols = self.config.feature_names
        elif expected_dim is not None:
            if expected_dim <= len(FEATURE_COLUMNS):
                cols = list(FEATURE_COLUMNS)[:expected_dim]
            else:
                cols = self.config.feature_names[:expected_dim]
        else:
            cols = self.config.feature_names or list(FEATURE_COLUMNS)

        return np.array([float(getattr(snapshot, name, 0.0)) for name in cols], dtype=np.float32)

    def generate_signal(self, snapshot: FeatureSnapshot, symbol: str) -> SignalDecision:
        if not self.is_model_loaded:
            if self.fallback_provider is not None:
                dec = self.fallback_provider.generate_signal(snapshot, symbol)
                return SignalDecision(
                    direction=dec.direction,
                    reason=f"[FALLBACK HEURISTIK] {dec.reason}",
                    confidence=dec.confidence,
                )
            return SignalDecision(direction=None, reason="Model ONNX belum dimuat, tidak ada fallback")

        vec = self._build_feature_vector(snapshot)
        proba = self._model.predict_proba(vec)

        best_label = max(proba, key=proba.get)
        confidence = proba[best_label]

        threshold = self.config.min_confidence_threshold or self.config.min_ml_confidence
        if best_label == "HOLD" or confidence < threshold:
            return SignalDecision(direction=None, reason=f"Confidence rendah ({confidence:.2f}) / HOLD", confidence=confidence)

        direction = TradeDirection[best_label]

        if self.ollama_client is not None and self.config.use_llm_confirmation:
            try:
                eval_res = self.ollama_client.confirm_signal(symbol, direction, snapshot, confidence, "AI_ML")
                if not eval_res["confirm"]:
                    return SignalDecision(
                        direction=None,
                        reason=f"[DITOLAK LLM] ONNX mengusulkan {direction.value}, tetapi LLM menolak: {eval_res['reasoning']}",
                        confidence=confidence,
                    )
                return SignalDecision(
                    direction=direction,
                    reason=f"[ML+LLM] ONNX: {direction.value} (conf={confidence:.2f}) | LLM: {eval_res['reasoning']}",
                    confidence=confidence,
                )
            except Exception as e:
                logger.warning(f"Ollama fallback fail-open: {e}")
                return SignalDecision(
                    direction=direction,
                    reason=f"[ML ONLY - LLM SKIPPED] ONNX: {direction.value} (conf={confidence:.2f}) | LLM unavailable: {e}",
                    confidence=confidence,
                )

        return SignalDecision(direction=direction, reason=f"[ML ONLY] ONNX: {direction.value} (conf={confidence:.2f})", confidence=confidence)
