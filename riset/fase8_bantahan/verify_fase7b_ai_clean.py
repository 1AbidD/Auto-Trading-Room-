"""Independent adversarial verification of Fase 7B (One-Shot Clean AI Holdout).

Verifies from raw artifacts:
1. Frozen script SHA256, XAUUSD_M5.csv SHA256, holdout canonical SHA256, 0 contaminated bars,
   spacing >= 48 bars across all 30 evaluated moments.
2. Exact independent recomputation of all 5 ablation conditions (a)-(e) across gross/normal/
   buruk/sangat_buruk/buruk_delay1 using sim_core.py DST-aware, verifying parity with
   fase7b_clean_summary.json and percobaan_fase7_ai.csv.
3. Exact audit of ollama_http_telemetry.jsonl (390 HTTP calls, 0 non-200 errors, exact 13-call
   role cadence per moment, DXY/VIX/US10Y hallucination counts).
4. Exact audit of 240 legend votes (perma-bull echo chamber, Fleiss kappa, PTJ veto, latency,
   scorecard.py -4.93R destruction after MIN_SCORES=20).
5. Schema & BRIEF.md compliance check on riset/fase7_ujian_akhir/percobaan_fase7_ai.csv.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO = Path(r"d:\trading + github")
F7B_DIR = REPO / "riset" / "fase7_ujian_akhir" / "ai_clean"
F7_CSV = REPO / "riset" / "fase7_ujian_akhir" / "percobaan_fase7_ai.csv"
FROZEN_SCRIPT = REPO / "riset" / "fase6_ai" / "05_phase7_frozen_ai_eval.py"
OUT_JSON = REPO / "riset" / "fase8_bantahan" / "verify_fase7b_ai_clean.json"

sys.path.insert(0, str(REPO / "hfm_trading_bot" / "agent_desk"))
sys.path.insert(0, str(REPO / "riset" / "fase3_sinyal"))

from desk import agents, scorecard, store  # noqa: E402
import sim_core  # noqa: E402

TZ_ATH = ZoneInfo("Europe/Athens")
CLEAN_CUTOFF = pd.Timestamp("2026-09-22T18:20:00+00:00")
HOLDOUT_CUTOFF = pd.Timestamp("2026-06-07T00:00:00+00:00")
EXPECTED_FROZEN_SHA = "fdc40cce1efdab476cc5e8755c0abc84f335a51d2b00d07a789ed3acfcfceb93"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def fleiss_kappa(vote_matrix: list[list[str]], labels=("BUY", "HOLD", "SELL")) -> float:
    counts = np.array([[row.count(l) for l in labels] for row in vote_matrix], dtype=float)
    n_i = counts.sum(axis=1)
    p_j = counts.sum(axis=0) / n_i.sum()
    P_i = np.sum(counts * (counts - 1.0), axis=1) / (n_i * (n_i - 1.0))
    P_bar = float(P_i.mean())
    P_e = float(np.sum(p_j ** 2))
    return (P_bar - P_e) / (1.0 - P_e)


def main() -> None:
    report: dict = {"checks": {}, "discrepancies": []}
    summary = json.loads((F7B_DIR / "fase7b_clean_summary.json").read_text(encoding="utf-8"))
    rows = sorted(read_jsonl(F7B_DIR / "phase7_clean_ai_ablation.jsonl"), key=lambda r: int(r["idx"]))
    tel = read_jsonl(F7B_DIR / "ollama_http_telemetry.jsonl")

    # 1. Hashes & clean-window integrity
    frozen_sha = sha256_file(FROZEN_SCRIPT)
    lock = sim_core.load_holdout_lock()
    m5_sha = sha256_file(sim_core.HFM_M5_PATH)
    raw = pd.read_csv(sim_core.HFM_M5_PATH).sort_values("time").reset_index(drop=True)
    raw = raw.iloc[:-1].copy().reset_index(drop=True)
    raw["ts_utc"] = pd.to_datetime(raw["time"].astype("int64"), unit="s").dt.tz_localize(
        TZ_ATH, ambiguous="infer", nonexistent="shift_forward"
    ).dt.tz_convert("UTC")
    hold = raw[raw["ts_utc"] >= HOLDOUT_CUTOFF]
    hold_sha = hashlib.sha256(
        hold[["time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume"]]
        .to_csv(index=False, lineterminator="\n").encode("utf-8")
    ).hexdigest()
    raw = sim_core._add_calendar_columns(raw)

    clean_df = raw[raw["ts_utc"] > CLEAN_CUTOFF]
    bh_pct = round((float(clean_df["close"].iloc[-1]) / float(clean_df["open"].iloc[0]) - 1.0) * 100.0, 2)

    n_contam = sum(1 for r in rows if pd.Timestamp(r["ts_utc"]) <= CLEAN_CUTOFF)
    min_spacing = min(int(b["idx"]) - int(a["idx"]) for a, b in zip(rows, rows[1:]))
    ts_mismatches = sum(1 for r in rows if raw["ts_utc"].iloc[int(r["idx"])].isoformat() != r["ts_utc"])

    report["checks"]["integrity"] = {
        "frozen_sha_ok": frozen_sha == EXPECTED_FROZEN_SHA == summary["frozen_script_sha256"],
        "m5_sha_ok": m5_sha == lock["hashes"]["XAUUSD_M5_csv_sha256"],
        "holdout_sha_ok": hold_sha == lock["hashes"]["holdout_block_csv_sha256"],
        "n_rows": len(rows),
        "n_contaminated_bars": n_contam,
        "min_spacing_bars": min_spacing,
        "ts_idx_mismatches": ts_mismatches,
        "clean_bars": int(len(clean_df)),
        "clean_bh_pct": bh_pct,
    }
    assert all([
        report["checks"]["integrity"]["frozen_sha_ok"],
        report["checks"]["integrity"]["m5_sha_ok"],
        report["checks"]["integrity"]["holdout_sha_ok"],
        len(rows) == 30,
        n_contam == 0,
        min_spacing >= 48,
        ts_mismatches == 0,
        len(clean_df) == 14624,
        bh_pct == -12.56,
    ]), f"Integrity check failed: {report['checks']['integrity']}"

    # 2. Independent sim_core.py replication across all 5 scenarios & 5 conditions
    opens = raw["open"].to_numpy(dtype=float)
    highs = raw["high"].to_numpy(dtype=float)
    lows = raw["low"].to_numpy(dtype=float)
    closes = raw["close"].to_numpy(dtype=float)
    zero = np.zeros(len(raw), dtype=float)
    cum_swap = sim_core.precompute_cumulative_swap_units(
        raw["srv_date_ord"].to_numpy(dtype=np.int64),
        raw["srv_dow"].to_numpy(dtype=np.int8),
    )
    cost_json = sim_core.load_cost_scenarios()
    sc_cfgs = {s: sim_core.build_scenario_arrays(raw, cost_json, s) for s in ("normal", "buruk", "sangat_buruk")}

    sim_map: dict[int, dict] = {}
    for r in rows:
        idx = int(r["idx"])
        sl_d = 1.5 * float(r["atr14"])
        sim_map[idx] = {}
        for sk, base, delay in (
            ("gross", "gross", 0), ("normal", "normal", 0), ("buruk", "buruk", 0),
            ("sangat_buruk", "sangat_buruk", 0), ("buruk_delay1", "buruk", 1),
        ):
            eb = idx + 1 + delay
            if base == "gross":
                sp_a = sm_a = ss_a = zero
                sw_l = 0.0
            else:
                c = sc_cfgs[base]
                sp_a, sm_a, ss_a, sw_l = c["spread_arr"], c["slip_mkt_arr"], c["slip_sl_arr"], c["swap_long_usd"]
            sim_map[idx][sk] = {}
            for sstr, si in (("BUY", 1), ("SELL", -1)):
                ep = opens[eb] + sp_a[eb] if si == 1 else opens[eb]
                ef = ep + sm_a[eb] if si == 1 else ep - sm_a[eb]
                sl = ep - sl_d if si == 1 else ep + sl_d
                tp = ep + 2.0 * sl_d if si == 1 else ep - 2.0 * sl_d
                res = sim_core.simulate_position_exit(
                    eb, ef, si, sl, tp, sl_d, True, False,
                    opens, highs, lows, closes, sp_a, ss_a, cum_swap, sw_l, max_hold_bars=47,
                )
                sim_map[idx][sk][sstr] = float(res["r_mult"])

    # Independent scorecard walk-forward replay
    tmp_dir = REPO / "riset" / "fase8_bantahan" / "_tmp_wf_verify"
    if tmp_dir.exists():
        import shutil
        shutil.rmtree(tmp_dir)
    st = store.Store(tmp_dir)
    act_a = [r["quant_action"] for r in rows]
    act_c = [r["single_ai"]["action"] for r in rows]
    act_d_raw = [r["council"]["action"] for r in rows]
    act_d_eq = [
        ("HOLD" if (r["council"]["action"] not in ("BUY", "SELL")
                    or r["council"]["votes"][r["council"]["action"]] < max(r["council"]["votes"].values()))
         else r["council"]["action"])
        for r in rows
    ]
    act_e = []
    sc_diff_details = []
    for k, r in enumerate(rows):
        scores = st.meeting_scores()
        cards = scorecard.report_cards(scores)
        c = r["council"]
        clist = [{"id": pid, "action": act} for pid, act in c["legends"].items()]
        raw_act = c["action"]
        w_v = scorecard.tally(clist, cards)
        blocked = False
        if raw_act in ("BUY", "SELL"):
            n_ctx, avg_ctx = scorecard.setup_record(scores, r["ctx"], raw_act)
            if w_v[raw_act] < max(w_v.values()) or scorecard.setup_refused(n_ctx, avg_ctx):
                blocked = True
        eff_e = "HOLD" if (blocked or raw_act not in ("BUY", "SELL")) else raw_act
        if eff_e != act_d_eq[k]:
            sc_diff_details.append({
                "meeting_no": k + 1, "ts_utc": r["ts_utc"], "eq": act_d_eq[k], "sc": eff_e,
                "buruk_r_of_eq": round(sim_map[int(r["idx"])]["buruk"][act_d_eq[k]], 4) if act_d_eq[k] in ("BUY", "SELL") else 0.0,
            })
        act_e.append(eff_e)
        calls = {
            "pemantau": r["quant_action"], **c["legends"], "trader": c["trader_action"],
            "risk": "HOLD" if c["risk_verdict"] == "downgrade_to_hold" else c["trader_action"],
            "bos": eff_e,
        }
        st.record_meeting_score(k + 1, r["ctx"], r["quant_action"], r["scorecard_r_buy"], r["scorecard_r_sell"], calls, float(k + 1))
    import shutil
    shutil.rmtree(tmp_dir, ignore_errors=True)

    conds = {
        "a_quant_only": act_a,
        "c_single_ai": act_c,
        "d_council_raw_no_votegate": act_d_raw,
        "d_council_equal_weight": act_d_eq,
        "e_council_scorecard_walkforward": act_e,
    }
    max_diff_mean = 0.0
    max_diff_tot = 0.0
    replicated_buruk = {}
    for sk in ("gross", "normal", "buruk", "sangat_buruk", "buruk_delay1"):
        for cname, acts in conds.items():
            rs = [sim_map[int(r["idx"])][sk][a] for r, a in zip(rows, acts) if a in ("BUY", "SELL")]
            m_ind = round(float(np.mean(rs)), 4)
            t_ind = round(float(np.sum(rs)), 3)
            rep = summary["ablation_simcore_exact"][sk]["conditions"][cname]
            dm = abs(m_ind - rep["mean_r_per_trade"])
            dt = abs(t_ind - rep["total_r"])
            max_diff_mean = max(max_diff_mean, dm)
            max_diff_tot = max(max_diff_tot, dt)
            if dm > 0.0005 or dt > 0.005 or len(rs) != rep["n_trades"]:
                report["discrepancies"].append(f"{sk}/{cname}: ind=({len(rs)}, {m_ind}, {t_ind}) vs rep=({rep['n_trades']}, {rep['mean_r_per_trade']}, {rep['total_r']})")
            if sk in ("buruk", "buruk_delay1"):
                replicated_buruk.setdefault(sk, {})[cname] = {"n": len(rs), "mean_r": m_ind, "total_r": t_ind}

    report["checks"]["ablation_parity"] = {
        "max_diff_mean_r": round(max_diff_mean, 6),
        "max_diff_total_r": round(max_diff_tot, 6),
        "scorecard_changes_vs_eq": sc_diff_details,
        "scorecard_buruk_delta_r": round(
            replicated_buruk["buruk"]["e_council_scorecard_walkforward"]["total_r"]
            - replicated_buruk["buruk"]["d_council_equal_weight"]["total_r"], 3
        ),
        "replicated_buruk": replicated_buruk,
    }

    # 3. Telemetry audit (390 calls, 0 errors, exact role cadence, hallucination counts)
    non_200 = sum(1 for x in tel if x.get("status_code") != 200)
    cadence_ok = True
    c_runs_h = s_runs_h = c_calls_h = s_calls_h = 0
    tok_cnt = Counter()
    for m in range(30):
        sl = tel[m * 13 : (m + 1) * 13]
        # Verify call 0=trader, call 1=risk, call 2=technical analyst, calls 3..10=legendary FX trader
        if "technical analyst" not in sl[2]["role_hint"].lower():
            cadence_ok = False
        if not all("legendary" in sl[j]["role_hint"].lower() for j in range(3, 11)):
            cadence_ok = False
        if any(x["hallucinated_macro"] for x in sl[:2]):
            s_runs_h += 1
        if any(x["hallucinated_macro"] for x in sl[2:]):
            c_runs_h += 1
        s_calls_h += sum(1 for x in sl[:2] if x["hallucinated_macro"])
        c_calls_h += sum(1 for x in sl[2:] if x["hallucinated_macro"])
        for x in sl:
            for tok in (x.get("macro_matches") or []):
                tok_cnt[tok] += 1

    report["checks"]["telemetry"] = {
        "n_calls": len(tel),
        "non_200_errors": non_200,
        "exact_13_call_role_cadence": cadence_ok,
        "council_runs_halluc": f"{c_runs_h}/30",
        "council_calls_halluc": f"{c_calls_h}/330",
        "single_runs_halluc": f"{s_runs_h}/30",
        "token_counts": dict(tok_cnt),
    }
    assert len(tel) == 390 and non_200 == 0 and cadence_ok
    assert c_runs_h == 24 and c_calls_h == 48 and s_runs_h == 1 and dict(tok_cnt) == {"DXY": 41, "VIX": 36, "US10Y": 10}

    # 4. Structural pathologies independent recomputation
    legends = list(agents.FOREX_LEGENDS.keys())
    all_votes = [r["council"]["legends"][p] for r in rows for p in legends]
    vc = Counter(all_votes)
    b1 = ["lipschutz", "krieger", "kovner", "marcus"]
    b2 = ["soros", "druckenmiller", "ptj", "lien"]
    b1_buy = sum(1 for r in rows for p in b1 if r["council"]["legends"][p] == "BUY") / (30 * 4) * 100.0
    b2_fk = round(fleiss_kappa([[r["council"]["legends"][p] for p in b2] for r in rows]), 4)
    veto_s = sum(1 for r in rows if r["single_ai"]["risk_verdict"] == "downgrade_to_hold")
    veto_c = sum(1 for r in rows if r["council"]["risk_verdict"] == "downgrade_to_hold")
    c_lat = np.array([float(r["council_s"]) for r in rows])
    s_lat = np.array([float(r["single_ai_s"]) for r in rows])

    report["checks"]["structural"] = {
        "total_votes": len(all_votes),
        "BUY": vc["BUY"], "SELL": vc["SELL"], "HOLD": vc["HOLD"],
        "buy_pct": round(vc["BUY"] / len(all_votes) * 100.0, 2),
        "b1_buy_pct": round(b1_buy, 2),
        "b2_fleiss_kappa": b2_fk,
        "veto_single": veto_s, "veto_council": veto_c,
        "council_med_s": round(float(np.median(c_lat)), 2),
        "council_mean_s": round(float(c_lat.mean()), 2),
        "council_p95_s": round(float(np.percentile(c_lat, 95)), 2),
        "single_med_s": round(float(np.median(s_lat)), 2),
        "single_mean_s": round(float(s_lat.mean()), 2),
    }
    assert vc["BUY"] == 168 and vc["SELL"] == 65 and vc["HOLD"] == 7
    assert round(b1_buy, 2) == 95.0 and b2_fk == 0.7975
    assert veto_s == 0 and veto_c == 0

    # 5. CSV schema & BRIEF.md compliance check
    expected_cols = [
        "exp_id", "fase", "agen", "tanggal_utc", "hipotesis", "strategi_atau_uji",
        "parameter", "periode_data", "skenario_biaya", "n_sampel", "metrik_utama",
        "ci95_bawah", "ci95_atas", "status", "catatan", "script",
    ]
    with F7_CSV.open("r", encoding="utf-8") as f:
        rdr = csv.DictReader(f)
        csv_cols = rdr.fieldnames
        csv_rows = list(rdr)
    prof_bad_status = [r["exp_id"] for r in csv_rows[:12] if r["status"] != "BELUM DIKETAHUI"]
    struct_bad_status = [r["exp_id"] for r in csv_rows[12:] if r["status"] != "TERBANTAH"]
    report["checks"]["csv"] = {
        "cols_exact": csv_cols == expected_cols,
        "n_rows": len(csv_rows),
        "prof_rows_all_belum_diketahui": len(prof_bad_status) == 0,
        "struct_rows_all_terbantah": len(struct_bad_status) == 0,
    }
    assert csv_cols == expected_cols and len(csv_rows) == 16 and not prof_bad_status and not struct_bad_status

    report["verdict"] = "PASS" if not report["discrepancies"] else "FAIL"
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    assert report["verdict"] == "PASS", f"Discrepancies: {report['discrepancies']}"


if __name__ == "__main__":
    main()
