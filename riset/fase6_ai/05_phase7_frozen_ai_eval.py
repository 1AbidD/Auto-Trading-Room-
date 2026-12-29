"""FROZEN Phase 7 Single-Shot Clean Evaluation Script for hfm-trader:3b.

PURPOSE:
- Evaluates hfm-trader:3b ONLY on the single truly uncontaminated post-training window:
    true_utc > 2026-09-22T18:20:00+00:00  (2026-09-22T18:25Z .. 2026-12-07T00:40Z, 14,624 bars, 75.26 days)
- Disqualifies 2026-06-07 .. 2026-09-22T18:20Z (21,098 bars, 59.06% of holdout) because
  hfm-trader:3b was trained on XAUUSD_10Y_RL.csv.gz M5 through idx=84990 + 24-bar lookahead (idx=85014).

SAFETY LOCK:
- Refuses to evaluate any holdout prices/returns unless explicitly invoked in Phase 7 with:
    --unlock-phase7-single-run --confirm-clean-cutoff 2026-09-22T18:20:00+00:00
- Frozen in Phase 6 BEFORE any holdout returns or signals were ever viewed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
REPO = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(REPO / "hfm_trading_bot" / "agent_desk"))

import eval_utils as eu
from desk import agents, scorecard, tactics_rl

HFM_TZ = ZoneInfo("Europe/Athens")
CLEAN_CUTOFF_ISO = "2026-09-22T18:20:00+00:00"
CLEAN_CUTOFF_UTC = pd.Timestamp(CLEAN_CUTOFF_ISO)
LOCK_JSON = REPO / "riset" / "fase1_data" / "holdout_lock.json"
M5_CSV = REPO / "hfm_trading_bot" / "ml_pipeline" / "data" / "XAUUSD_M5.csv"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_lock_hashes() -> dict:
    lock = json.loads(LOCK_JSON.read_text(encoding="utf-8"))
    actual_m5 = sha256_file(M5_CSV)
    expected_m5 = lock["hashes"]["XAUUSD_M5_csv_sha256"]
    assert actual_m5 == expected_m5, f"XAUUSD_M5.csv SHA256 mismatch: {actual_m5} != {expected_m5}"
    return lock


def load_jsonl_checkpoint(path: Path) -> dict[int, dict]:
    done: dict[int, dict] = {}
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        done[int(rec["idx"])] = rec
    return done


def append_jsonl(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run_phase7_clean_eval(out_dir: Path, spacing_bars: int, max_moments: int) -> None:
    verify_lock_hashes()
    cost_cfg = eu.load_cost_scenarios()

    raw = pd.read_csv(M5_CSV).sort_values("time").iloc[:-1].reset_index(drop=True)  # drop unclosed forming bar
    naive = pd.to_datetime(raw["time"].astype("int64"), unit="s")
    raw["ts_utc"] = naive.dt.tz_localize(HFM_TZ, ambiguous="infer", nonexistent="shift_forward").dt.tz_convert("UTC")
    htf = eu.build_htf_cache(raw)

    clean_start_pos = int(raw.index[raw["ts_utc"] > CLEAN_CUTOFF_UTC][0])
    assert raw["ts_utc"].iloc[clean_start_pos] > CLEAN_CUTOFF_UTC

    # Collect non-overlapping quant signals STRICTLY inside clean window (> 2026-09-22T18:20Z)
    moments = []
    last_i = -999
    for i in range(clean_start_pos, len(raw) - scorecard.HORIZON_BARS - 2):
        if i - last_i < spacing_bars:
            continue
        if float(raw["spread"].iloc[i]) > 80.0:
            continue
        snap = eu.build_snapshot_at(raw, i, htf)
        as_of = raw["ts_utc"].iloc[i].strftime("%Y-%m-%d")
        q = agents.run_desk_quant("XAUUSD", as_of, snap)
        if q["action"] in ("BUY", "SELL"):
            moments.append((i, q["action"]))
            last_i = i
    if max_moments > 0 and len(moments) > max_moments:
        pick = np.linspace(0, len(moments) - 1, max_moments, dtype=int)
        moments = [moments[k] for k in pick]

    print(f"Phase 7 CLEAN window (> {CLEAN_CUTOFF_ISO}): {len(moments)} quant moments (spacing>={spacing_bars} bars)")
    ckpt = out_dir / "phase7_clean_ai_ablation.jsonl"
    done = load_jsonl_checkpoint(ckpt)
    client, st = eu.make_ollama_client(out_dir / "tmp_store")

    for k, (idx, q_act) in enumerate(moments):
        if idx in done:
            continue
        ts_utc = raw["ts_utc"].iloc[idx]
        assert ts_utc > CLEAN_CUTOFF_UTC
        as_of = ts_utc.strftime("%Y-%m-%d")
        snap = eu.build_snapshot_at(raw, idx, htf)

        t0 = time.perf_counter()
        try:
            s_res = eu.run_single_ai_desk(client, "XAUUSD", as_of, snap)
            s_err = None
        except Exception as e:
            s_res, s_err = None, f"{type(e).__name__}: {e}"
        dt_single = time.perf_counter() - t0

        t1 = time.perf_counter()
        try:
            c_res = agents.run_desk(client, "XAUUSD", as_of, snap, None, rounds=1, debate_mode="council")
            c_err = None
        except Exception as e:
            c_res, c_err = None, f"{type(e).__name__}: {e}"
        dt_council = time.perf_counter() - t1

        sl_dist = 1.5 * float(snap["atr14"])
        rr = 2.0
        fut = raw.iloc[idx + 1 : idx + 1 + scorecard.HORIZON_BARS]
        rb_sc, rs_sc = scorecard.side_results(fut, float(snap["close"]), sl_dist, rr, float(raw["spread"].iloc[idx]) * eu.POINT)

        sim = {}
        for scen in ("gross", "normal", "buruk", "sangat_buruk"):
            sim[scen] = {
                side: eu.simulate_trade_r(raw, idx, side, sl_dist, rr, cost_cfg, scenario=scen, delay_bars=0)
                for side in ("BUY", "SELL")
            }
            sim[f"{scen}_delay1"] = {
                side: eu.simulate_trade_r(raw, idx, side, sl_dist, rr, cost_cfg, scenario=scen, delay_bars=1)
                for side in ("BUY", "SELL")
            }

        sess = tactics_rl.classify_session(ts_utc.to_pydatetime())[0]
        reg = tactics_rl.classify_regime(snap, q_act, None, sess, 80.0)[0]
        rec = {
            "idx": int(idx),
            "ts_utc": ts_utc.isoformat(),
            "month": ts_utc.strftime("%Y-%m"),
            "contamination_tag": "CLEAN_POST_2026_09_22_1820Z",
            "quant_action": q_act,
            "session": sess,
            "regime": reg,
            "ctx": f"{sess}|{reg}|{q_act}",
            "atr14": float(snap["atr14"]),
            "spread_pts": int(raw["spread"].iloc[idx]),
            "scorecard_r_buy": float(rb_sc),
            "scorecard_r_sell": float(rs_sc),
            "single_ai": None if s_res is None else {
                "action": s_res["action"], "trader_action": s_res["trader_action"], "risk_verdict": s_res["risk_verdict"]
            },
            "single_ai_err": s_err,
            "single_ai_s": round(dt_single, 3),
            "council": None if c_res is None else {
                "action": c_res["action"],
                "trader_action": c_res["trader_action"],
                "risk_verdict": c_res["risk_verdict"],
                "votes": c_res["persona_debate"]["votes"],
                "legends": {c["id"]: c["action"] for c in c_res["persona_debate"]["council"]},
            },
            "council_err": c_err,
            "council_s": round(dt_council, 3),
            "sim": sim,
        }
        append_jsonl(ckpt, rec)
        done[idx] = rec
        print(f"[{k+1}/{len(moments)}] {ts_utc} Q={q_act} S={rec['single_ai']['action'] if rec['single_ai'] else 'ERR'} C={rec['council']['action'] if rec['council'] else 'ERR'} ({dt_single:.1f}s/{dt_council:.1f}s)")

    print(f"Finished Phase 7 clean AI checkpoints: {len(done)} records saved to {ckpt}")
    if len(done) < 200:
        print("NOTE (BRIEF.md Phase 7 Gate): n < 200 -> status MUST be reported as BELUM TERBUKTI even if mean > 0.")


def main() -> None:
    ap = argparse.ArgumentParser(description="FROZEN Phase 7 clean post-contamination evaluation for hfm-trader:3b")
    ap.add_argument("--dry-run-verify-lock", action="store_true", help="Verify lock SHA256 only without touching holdout data")
    ap.add_argument("--unlock-phase7-single-run", action="store_true", help="Required Phase 7 unlock flag")
    ap.add_argument("--confirm-clean-cutoff", type=str, default="", help=f"Must equal {CLEAN_CUTOFF_ISO}")
    ap.add_argument("--out-dir", type=Path, default=REPO / "riset" / "fase7_ujian" / "ai_clean")
    ap.add_argument("--spacing-bars", type=int, default=48, help="Min spacing between evaluated moments (48 = non-overlapping)")
    ap.add_argument("--max-moments", type=int, default=0, help="0 = evaluate all non-overlapping quant signals in clean window")
    args = ap.parse_args()

    if args.dry_run_verify_lock:
        lock = verify_lock_hashes()
        print("FROZEN PHASE 7 SCRIPT VERIFIED OK (zero holdout prices touched).")
        print("  holdout_cutoff_utc:", lock["holdout_policy"]["cutoff_utc"])
        print("  clean_ai_cutoff_utc:", CLEAN_CUTOFF_ISO)
        return

    if not args.unlock_phase7_single_run or args.confirm_clean_cutoff != CLEAN_CUTOFF_ISO:
        raise SystemExit(
            f"BLOCKED BY HOLDOUT LOCK! Refusing to touch holdout data.\n"
            f"To run ONCE in Phase 7, pass: --unlock-phase7-single-run --confirm-clean-cutoff {CLEAN_CUTOFF_ISO}"
        )
    run_phase7_clean_eval(args.out_dir, args.spacing_bars, args.max_moments)


if __name__ == "__main__":
    main()
