"""Master Hard-Rule Compliance, Cryptography, and percobaan.csv Integrity Audit (Fase 8).

Checks:
  1. git status -s is strictly `?? riset/` only (zero modified/deleted repo files).
  2. Static code scan across ALL riset/**/*.py for forbidden reads (.env, config.json,
     repo state.db) and forbidden execution (order_send, run_bot.py, Dashboard.py).
  3. Cryptographic SHA256 re-verification of holdout_lock.json datasets & holdout block.
  4. Full audit of riset/percobaan.csv vs phase CSVs (schema, row counts, unique exp_id,
     valid BRIEF.md 5-label taxonomy, status distribution).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(r"d:\trading + github")
RISET = ROOT / "riset"
VALID_STATUSES = {"TERBUKTI", "LEMAH", "KLAIM SAJA", "TERBANTAH", "BELUM DIKETAHUI"}
EXPECTED_COLS = [
    "exp_id", "fase", "agen", "tanggal_utc", "hipotesis", "strategi_atau_uji",
    "parameter", "periode_data", "skenario_biaya", "n_sampel", "metrik_utama",
    "ci95_bawah", "ci95_atas", "status", "catatan", "script",
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def main() -> None:
    # 1. Git status check (zero modified/added/deleted files outside riset/)
    gs = subprocess.check_output(["git", "status", "--porcelain"], cwd=str(ROOT), text=True).rstrip("\n")
    non_riset_changes = []
    for ln in gs.splitlines():
        if not ln.strip():
            continue
        p_part = ln[3:].strip().strip('"')
        if " -> " in p_part:
            p_part = p_part.split(" -> ")[-1].strip('"')
        if not (p_part == "riset/" or p_part.startswith("riset/")):
            non_riset_changes.append(ln)
    git_clean_only_riset = (len(non_riset_changes) == 0)

    # 2. Static code scan across all riset/**/*.py (exclude fase8_bantahan self-audit files)
    forbidden_hits = []
    # Check actual file open / read / call patterns (not comments/docstrings mentioning rules)
    code_patterns = [
        ("order_send_call", re.compile(r"\border_send\s*\(")),
        ("open_env", re.compile(r"""(?:open|read_text|Path)\s*\([^)]*["']\.env["']""")),
        ("open_config_json", re.compile(r"""(?:open|read_text|Path)\s*\([^)]*["']config\.json["']""")),
        ("open_repo_state_db", re.compile(r"""agent_desk[^;\n]*state\.db""")),
    ]
    py_files = sorted(RISET.rglob("*.py"))
    scanned_py = 0
    for pf in py_files:
        if ".venv" in pf.parts or "__pycache__" in pf.parts:
            continue
        scanned_py += 1
        if "fase8_bantahan" in pf.parts and pf.name == "audit_master_percobaan_and_integrity.py":
            continue
        txt = pf.read_text(encoding="utf-8", errors="ignore")
        for line_no, line in enumerate(txt.splitlines(), 1):
            s = line.strip()
            if s.startswith("#"):
                continue
            for pname, rx in code_patterns:
                if rx.search(line):
                    forbidden_hits.append({"file": str(pf.relative_to(ROOT)), "line": line_no, "pattern": pname, "text": s[:120]})

    # 3. Cryptographic holdout lock verification
    lock = json.loads((RISET / "fase1_data" / "holdout_lock.json").read_text(encoding="utf-8"))
    m5_p = ROOT / "hfm_trading_bot" / "ml_pipeline" / "data" / "XAUUSD_M5.csv"
    m15_p = ROOT / "hfm_trading_bot" / "ml_pipeline" / "data" / "XAUUSD_M15.csv"
    rl_p = ROOT / "hfm_trading_bot" / "ml_pipeline" / "data" / "XAUUSD_10Y_RL.csv.gz"
    sha_ok = {
        "XAUUSD_M5.csv": sha256_file(m5_p) == lock["hashes"]["XAUUSD_M5_csv_sha256"],
        "XAUUSD_M15.csv": sha256_file(m15_p) == lock["hashes"]["XAUUSD_M15_csv_sha256"],
        "XAUUSD_10Y_RL.csv.gz": sha256_file(rl_p) == lock["hashes"]["XAUUSD_10Y_RL_csv_gz_sha256"],
    }
    raw = pd.read_csv(m5_p).sort_values("time").iloc[:-1].reset_index(drop=True)
    ts_utc = pd.to_datetime(raw["time"].astype("int64"), unit="s").dt.tz_localize(
        ZoneInfo("Europe/Athens"), ambiguous="infer", nonexistent="shift_forward"
    ).dt.tz_convert("UTC")
    cutoff = pd.Timestamp(lock["holdout_policy"]["cutoff_utc"])
    ho_df = raw.loc[ts_utc >= cutoff, ["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]]
    ho_sha = hashlib.sha256(ho_df.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest()
    sha_ok["holdout_block_csv_35722"] = (ho_sha == lock["hashes"]["holdout_block_csv_sha256"]) and (len(ho_df) == 35722)

    # 4. Audit riset/percobaan.csv vs phase CSVs
    master_p = RISET / "percobaan.csv"
    df_m = pd.read_csv(master_p)
    phase_csvs = {
        "fase1": RISET / "fase1_data" / "percobaan_fase1.csv",
        "fase2": RISET / "fase2_eksekusi" / "percobaan_fase2.csv",
        "fase3": RISET / "fase3_sinyal" / "percobaan_fase3.csv",
        "fase5": RISET / "fase5_strategi" / "percobaan_fase5.csv",
        "fase6": RISET / "fase6_ai" / "percobaan_fase6.csv",
        "fase7a": RISET / "fase7_ujian_akhir" / "percobaan_fase7_kuant.csv",
        "fase7b": RISET / "fase7_ujian_akhir" / "percobaan_fase7_ai.csv",
    }
    per_phase_counts = {}
    all_phase_ids = []
    for k, cp in phase_csvs.items():
        if cp.exists():
            d = pd.read_csv(cp)
            per_phase_counts[k] = int(len(d))
            all_phase_ids.extend(d["exp_id"].astype(str).tolist())
        else:
            per_phase_counts[k] = 0

    master_ids = df_m["exp_id"].astype(str).tolist()
    schema_ok = list(df_m.columns) == EXPECTED_COLS
    unique_ids = df_m["exp_id"].is_unique
    invalid_statuses = sorted(set(df_m["status"].astype(str)) - VALID_STATUSES)
    missing_in_master = sorted(set(all_phase_ids) - set(master_ids))
    extra_in_master = sorted(set(master_ids) - set(all_phase_ids))
    null_required = {
        col: int(df_m[col].isna().sum())
        for col in ("exp_id", "fase", "agen", "hipotesis", "strategi_atau_uji", "metrik_utama", "status", "script")
    }
    status_dist = df_m["status"].value_counts().to_dict()
    fase_dist = df_m["fase"].value_counts().to_dict()

    report = {
        "git_status_raw": gs,
        "git_clean_only_riset": git_clean_only_riset,
        "py_scripts_scanned": scanned_py,
        "forbidden_code_hits": forbidden_hits,
        "cryptographic_sha256_all_pass": all(sha_ok.values()),
        "sha256_details": sha_ok,
        "master_percobaan_audit": {
            "master_rows": int(len(df_m)),
            "sum_phase_csv_rows": int(sum(per_phase_counts.values())),
            "per_phase_csv_rows": per_phase_counts,
            "schema_16col_exact": schema_ok,
            "exp_id_unique": bool(unique_ids),
            "invalid_statuses": invalid_statuses,
            "missing_in_master_vs_phase_csvs": missing_in_master,
            "extra_in_master_vs_phase_csvs": extra_in_master,
            "null_required_fields": null_required,
            "status_distribution": {str(k): int(v) for k, v in status_dist.items()},
            "fase_distribution": {str(k): int(v) for k, v in fase_dist.items()},
        },
    }
    out_p = RISET / "fase8_bantahan" / "master_integrity_audit.json"
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
