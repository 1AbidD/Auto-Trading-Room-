"""
ai_engine/ollama_client.py
=============================
File ini ada untuk mengikuti struktur folder awal project (ollama_client.py
disebut sebagai wrapper terpisah untuk LLM lokal). Implementasi SEBENARNYA
dari OllamaClient ada di ai_engine/local_ai_engine.py -- supaya tidak ada
duplikasi logic dan tidak ada risiko import melingkar antara dua file.

Kenapa begini (bukan pindahin logic ke sini):
    OllamaClient dipakai langsung oleh LocalAIEngine di file yang sama
    (local_ai_engine.py) untuk konfirmasi sinyal ML. Kalau class-nya
    dipindah ke file terpisah, local_ai_engine.py harus import balik dari
    sini, dan sebaliknya kalau ollama_client.py butuh tipe dari
    local_ai_engine.py (mis. TradeDirection, FeatureSnapshot) -- rawan jadi
    circular import. Re-export di sini lebih aman & tetap memenuhi struktur
    folder yang direncanakan.

Cara pakai (sama saja mau import dari sini atau dari local_ai_engine):
    from ai_engine.ollama_client import OllamaClient
    # sama dengan:
    from ai_engine.local_ai_engine import OllamaClient
"""

from ai_engine.local_ai_engine import OllamaClient, OllamaUnavailableError

__all__ = ["OllamaClient", "OllamaUnavailableError"]