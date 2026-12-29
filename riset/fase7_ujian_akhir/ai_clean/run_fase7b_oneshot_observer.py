"""Read-only non-mutating telemetry launcher for the FROZEN Phase 7B script.

Executes `riset/fase6_ai/05_phase7_frozen_ai_eval.py` byte-for-byte unchanged via runpy,
passing the exact CLI flags mandated in board message #35, while passively recording
per-HTTP-call Ollama token usage and raw unsupplied macro hallucinations (DXY/VIX/US10Y)
into `ollama_http_telemetry.jsonl` without altering any prompt, request, or response.
"""
from __future__ import annotations

import hashlib
import json
import re
import runpy
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

REPO = Path(r"d:\trading + github")
FROZEN_SCRIPT = REPO / "riset" / "fase6_ai" / "05_phase7_frozen_ai_eval.py"
OUT_DIR = REPO / "riset" / "fase7_ujian_akhir" / "ai_clean"
OUT_DIR.mkdir(parents=True, exist_ok=True)
TELEMETRY_PATH = OUT_DIR / "ollama_http_telemetry.jsonl"
MACRO_RE = re.compile(r"\b(?:DXY|VIX|US10Y)\b", re.I)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    sha_before = sha256_file(FROZEN_SCRIPT)
    print(f"FROZEN_SCRIPT_SHA256={sha_before}", flush=True)

    orig_post = requests.post
    call_seq = [0]

    def observed_post(url, *args, **kwargs):
        t0 = time.perf_counter()
        resp = orig_post(url, *args, **kwargs)
        dt = time.perf_counter() - t0
        if "11434" in str(url):
            call_seq[0] += 1
            body = kwargs.get("json") or {}
            msgs = body.get("messages") or []
            sys_txt = msgs[0].get("content", "") if len(msgs) > 0 else ""
            usr_txt = msgs[1].get("content", "") if len(msgs) > 1 else ""
            prompt_has_macro = bool(MACRO_RE.search(usr_txt))
            raw_content = ""
            usage = None
            try:
                j = resp.json()
                usage = j.get("usage")
                ch = (j.get("choices") or [{}])[0]
                raw_content = str((ch.get("message") or {}).get("content") or "")
            except Exception:
                pass
            matches = sorted(set(m.upper() for m in MACRO_RE.findall(raw_content)))
            rec = {
                "seq": call_seq[0],
                "ts_utc": datetime.now(timezone.utc).isoformat(),
                "status_code": getattr(resp, "status_code", None),
                "dt_s": round(dt, 3),
                "role_hint": sys_txt[:90],
                "prompt_has_macro": prompt_has_macro,
                "hallucinated_macro": (not prompt_has_macro) and bool(matches),
                "macro_matches": matches if not prompt_has_macro else [],
                "usage": usage,
            }
            with TELEMETRY_PATH.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return resp

    requests.post = observed_post
    try:
        sys.argv = [
            str(FROZEN_SCRIPT),
            "--unlock-phase7-single-run",
            "--confirm-clean-cutoff", "2026-09-22T18:20:00+00:00",
            "--out-dir", str(OUT_DIR),
            "--spacing-bars", "48",
            "--max-moments", "30",
        ]
        runpy.run_path(str(FROZEN_SCRIPT), run_name="__main__")
    finally:
        requests.post = orig_post

    sha_after = sha256_file(FROZEN_SCRIPT)
    assert sha_before == sha_after, "Frozen script mutated!"
    print(f"ONE_SHOT_COMPLETE: frozen_sha256_verified={sha_after} total_ollama_calls={call_seq[0]}", flush=True)


if __name__ == "__main__":
    main()
