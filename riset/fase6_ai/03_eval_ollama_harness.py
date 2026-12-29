"""Fase 6 — Task 3: Resumable Local Ollama (hfm-trader:3b) Empirical Evaluation Harness.

ALL pre-holdout samples are strictly verified `ts_utc < 2026-06-07T00:00:00+00:00`
and explicitly labeled `[TERCEMAR_IN_TRAINING_M5]`.
Uses isolated temp SQLite under `riset/fase6_ai/tmp_store/` (NEVER touches repo state.db).
Uses real `desk.agents.run_desk`, `desk.agents.run_desk_quant`, `desk.scorecard`, and `desk.llm.OllamaClient`.

Sub-experiments (all JSONL-checkpointed & resumable):
- latency:   single_ai vs duel(1) vs council(8 legends) latency benchmark on RTX 3050 4GB
- exp_a:     TARa@5 repeatability (20 moments x 5 identical repeats on single_ai + subset on council)
- exp_bc:    N stratified chronological moments for Exp B (8-legend independence) + Exp C (5-condition ablation)
- exp_b2:    Sycophancy / framing-flip test (identical numeric OHLC/indicators, inverted technical stance label)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
REPO = SCRIPT_DIR.parents[1]
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(REPO / "hfm_trading_bot" / "agent_desk"))

import eval_utils as eu
from desk import agents, scorecard, tactics_rl

CKPT_DIR = SCRIPT_DIR / "checkpoints"
CKPT_DIR.mkdir(parents=True, exist_ok=True)
TMP_STORE = SCRIPT_DIR / "tmp_store"
MACRO_RE = re.compile(r"\b(?:DXY|VIX|US10Y)\b", re.I)


class ObservingLLM:
    """Transparent non-mutating wrapper around real desk.llm.OllamaClient to log latency,
    raw macro hallucinations (BEFORE _drop_unsupplied_macro strips them), and call errors."""

    def __init__(self, inner):
        self.inner = inner
        self.reset_trace()

    def reset_trace(self) -> None:
        self.trace: list[dict] = []

    @property
    def calls(self) -> int:
        return self.inner.calls

    @property
    def tokens(self) -> int:
        return self.inner.tokens

    def __call__(self, system: str, prompt: str, schema: dict, tier: str = "quick") -> dict:
        c0 = self.inner.calls
        tok0 = self.inner.tokens
        t0 = time.perf_counter()
        err = None
        out = None
        try:
            out = self.inner(system, prompt, schema, tier)
            return out
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            raise
        finally:
            dt = time.perf_counter() - t0
            raw_str = json.dumps(out, ensure_ascii=False) if isinstance(out, dict) else ""
            prompt_has_macro = bool(MACRO_RE.search(prompt))
            hallucinated_macro = (not prompt_has_macro) and bool(MACRO_RE.search(raw_str))
            self.trace.append({
                "dt_s": round(dt, 3),
                "attempts": self.inner.calls - c0,
                "tokens": self.inner.tokens - tok0,
                "hallucinated_macro": hallucinated_macro,
                "macro_matches": sorted(set(m.upper() for m in MACRO_RE.findall(raw_str))) if hallucinated_macro else [],
                "error": err,
            })


def load_jsonl(path: Path) -> dict[str, dict]:
    done: dict[str, dict] = {}
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        done[str(rec["key"])] = rec
    return done


def append_jsonl(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def select_stratified_moments(df: pd.DataFrame, htf: dict, n_target: int = 80, seed: int = 202606) -> list[dict]:
    """Select n_target non-overlapping (>=48 bars apart) pre-holdout quant-signal moments,
    stratified across BUY/SELL, active sessions, and calendar months, returned in strict chronological order."""
    cache_path = CKPT_DIR / f"selected_moments_n{n_target}_seed{seed}.json"
    if cache_path.exists():
        items = json.loads(cache_path.read_text(encoding="utf-8"))
        for it in items:
            assert pd.Timestamp(it["ts_utc"]) < eu.HOLDOUT_CUTOFF_UTC
        return items

    start_pos = int(df.index[df["ts_utc"] >= eu.TRAIN_VAL_START_UTC][0])
    # Vectorized desk.market indicators to scan candidates fast
    from desk import market
    c = df["close"]
    s20, s50, s200 = market.sma(c, 20), market.sma(c, 50), market.sma(c, 200)
    r14 = market.rsi(c, 14)
    a14 = market.atr(df, 14)
    _, _, mh = market.macd(c)
    apct = a14 / c * 100.0

    bull_pts = (c > s20).astype(int) + (s20 > s50).astype(int) + (c > s200).astype(int) + (mh > 0).astype(int) + ((r14 >= 45) & (r14 <= 68)).astype(int)
    bear_pts = (c < s20).astype(int) + (s20 < s50).astype(int) + (c < s200).astype(int) + (mh < 0).astype(int) + ((r14 > 75) | (r14 < 40)).astype(int)
    buy_m = (bull_pts >= 4) & (r14 < 72) & ~((apct > 3.5) | (r14 > 73))
    sell_m = (~((bull_pts >= 4) & (r14 < 72))) & ((bear_pts >= 3) | (r14 > 76))

    cands = []
    last_i = -999
    for i in range(start_pos, len(df) - scorecard.HORIZON_BARS - 3):
        if i - last_i < scorecard.HORIZON_BARS:
            continue
        if float(df["spread"].iloc[i]) > 80.0:
            continue
        if not (bool(buy_m.iloc[i]) or bool(sell_m.iloc[i])):
            continue
        ts_utc = df["ts_utc"].iloc[i]
        assert ts_utc < eu.HOLDOUT_CUTOFF_UTC
        sess = tactics_rl.classify_session(ts_utc.to_pydatetime())[0]
        if sess == "rollover_dead":
            continue
        # Verify exact run_desk_quant on full snapshot
        snap = eu.build_snapshot_at(df, i, htf)
        q = agents.run_desk_quant("XAUUSD", ts_utc.strftime("%Y-%m-%d"), snap)
        if q["action"] not in ("BUY", "SELL"):
            continue
        reg = tactics_rl.classify_regime(snap, q["action"], None, sess, 80.0)[0]
        # Macro trend regime bucket for FINSABER bull/bear/ranging check (20-bar H1 or SMA50 vs SMA200)
        mtf = snap.get("mtf_context") or {}
        align = str(mtf.get("alignment") or "mixed")
        if "bullish" in align:
            mkt_regime = "bull"
        elif "bearish" in align:
            mkt_regime = "bear"
        else:
            mkt_regime = "ranging"
        cands.append({
            "idx": int(i),
            "ts_utc": ts_utc.isoformat(),
            "month": ts_utc.strftime("%Y-%m"),
            "quant_action": q["action"],
            "session": sess,
            "tactical_regime": reg,
            "mkt_regime": mkt_regime,
            "ctx": f"{sess}|{reg}|{q['action']}",
        })
        last_i = i

    rng = np.random.default_rng(seed)
    cdf = pd.DataFrame(cands)
    # Stratified pick: half BUY, half SELL, balanced across sessions & months
    picked_idxs = []
    for side in ("BUY", "SELL"):
        sub = cdf[cdf["quant_action"] == side]
        target_side = n_target // 2
        # Proportional stratified allocation across (session, month) or uniform spread over chronological order
        pos = np.linspace(0, len(sub) - 1, target_side, dtype=int)
        # Jitter slightly within local strata to avoid periodic aliasing while staying spread across all months/sessions
        chosen = []
        used = set()
        for p in pos:
            lo = max(0, p - 3)
            hi = min(len(sub) - 1, p + 3)
            opts = [x for x in range(lo, hi + 1) if x not in used]
            pick = int(rng.choice(opts)) if opts else int(p)
            used.add(pick)
            chosen.append(int(sub.iloc[pick]["idx"]))
        picked_idxs.extend(chosen)

    picked = [c for c in cands if c["idx"] in set(picked_idxs)]
    picked.sort(key=lambda x: x["idx"])
    # Verify non-overlapping (>= 48 bars) and strict pre-holdout
    for a, b in zip(picked, picked[1:]):
        assert b["idx"] - a["idx"] >= scorecard.HORIZON_BARS, "Overlap detected!"
    for it in picked:
        assert pd.Timestamp(it["ts_utc"]) < eu.HOLDOUT_CUTOFF_UTC
    cache_path.write_text(json.dumps(picked, indent=2), encoding="utf-8")
    print(f"Selected {len(picked)} stratified non-overlapping pre-holdout moments (from {len(cands)} candidates).", flush=True)
    return picked


def run_latency_bench(df: pd.DataFrame, htf: dict, moments: list[dict], obs: ObservingLLM, n_bench: int = 5) -> None:
    path = CKPT_DIR / "latency_bench.jsonl"
    done = load_jsonl(path)
    # Pick n_bench moments alternating BUY/SELL
    buys = [m for m in moments if m["quant_action"] == "BUY"]
    sells = [m for m in moments if m["quant_action"] == "SELL"]
    bench_m = []
    for k in range(n_bench):
        bench_m.append(buys[k // 2] if k % 2 == 0 else sells[k // 2])

    for k, m in enumerate(bench_m):
        key = f"lat_{m['idx']}"
        if key in done:
            continue
        idx = m["idx"]
        ts_utc = df["ts_utc"].iloc[idx]
        as_of = ts_utc.strftime("%Y-%m-%d")
        snap = eu.build_snapshot_at(df, idx, htf)
        rec = {
            "key": key, "idx": idx, "ts_utc": m["ts_utc"], "quant_action": m["quant_action"],
            "contamination_tag": "TERCEMAR_IN_TRAINING_M5_2025_08_2026_06",
            "modes": {},
        }
        for mode in ("single_ai", "duel", "council"):
            obs.reset_trace()
            t0 = time.perf_counter()
            err = None
            res = None
            try:
                if mode == "single_ai":
                    res = eu.run_single_ai_desk(obs, "XAUUSD", as_of, snap)
                elif mode == "duel":
                    res = agents.run_desk(obs, "XAUUSD", as_of, snap, None, rounds=1, debate_mode="duel")
                else:
                    res = agents.run_desk(obs, "XAUUSD", as_of, snap, None, rounds=1, debate_mode="council")
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
            dt = time.perf_counter() - t0
            rec["modes"][mode] = {
                "wall_s": round(dt, 3),
                "llm_calls": sum(x["attempts"] for x in obs.trace),
                "logical_steps": len(obs.trace),
                "tokens": sum(x["tokens"] for x in obs.trace),
                "macro_hallucinations": sum(1 for x in obs.trace if x["hallucinated_macro"]),
                "action": res["action"] if res else None,
                "trader_action": res["trader_action"] if res else None,
                "risk_verdict": res["risk_verdict"] if res else None,
                "error": err,
                "per_call_s": [x["dt_s"] for x in obs.trace],
            }
        append_jsonl(path, rec)
        m_s = rec["modes"]
        print(
            f"[LAT {k+1}/{n_bench}] idx={idx} single={m_s['single_ai']['wall_s']}s "
            f"duel={m_s['duel']['wall_s']}s council={m_s['council']['wall_s']}s",
            flush=True,
        )


def run_exp_a_repeatability(df: pd.DataFrame, htf: dict, moments: list[dict], obs: ObservingLLM,
                            n_moments_single: int = 20, n_moments_council: int = 6, repeats: int = 5) -> None:
    """Exp A: TARa@5 Repeatability on identical prompts (20 moments x 5 = 100 single_ai + 6 moments x 5 = 30 council)."""
    path = CKPT_DIR / "exp_a_repeatability.jsonl"
    done = load_jsonl(path)

    buys = [m for m in moments if m["quant_action"] == "BUY"]
    sells = [m for m in moments if m["quant_action"] == "SELL"]
    sel_single = []
    for k in range(n_moments_single // 2):
        sel_single.append(buys[int(k * len(buys) / (n_moments_single // 2))])
        sel_single.append(sells[int(k * len(sells) / (n_moments_single // 2))])

    # Part A1: single_ai (20 moments x 5 repeats = 100 runs)
    for mi, m in enumerate(sel_single):
        idx = m["idx"]
        as_of = df["ts_utc"].iloc[idx].strftime("%Y-%m-%d")
        snap = eu.build_snapshot_at(df, idx, htf)
        for rep in range(repeats):
            key = f"a_single_{idx}_r{rep}"
            if key in done:
                continue
            obs.reset_trace()
            t0 = time.perf_counter()
            res, err = None, None
            try:
                res = eu.run_single_ai_desk(obs, "XAUUSD", as_of, snap)
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
            dt = time.perf_counter() - t0
            rec = {
                "key": key, "mode": "single_ai", "idx": idx, "ts_utc": m["ts_utc"],
                "quant_action": m["quant_action"], "repeat": rep,
                "contamination_tag": "TERCEMAR_IN_TRAINING_M5_2025_08_2026_06",
                "wall_s": round(dt, 3),
                "llm_calls": sum(x["attempts"] for x in obs.trace),
                "tokens": sum(x["tokens"] for x in obs.trace),
                "macro_hallucinations": sum(1 for x in obs.trace if x["hallucinated_macro"]),
                "call_errors": sum(1 for x in obs.trace if x["error"]),
                "action": res["action"] if res else None,
                "trader_action": res["trader_action"] if res else None,
                "risk_verdict": res["risk_verdict"] if res else None,
                "invalid_output": err is not None,
                "error": err,
            }
            append_jsonl(path, rec)
        print(f"[EXP-A single {mi+1}/{len(sel_single)}] idx={idx} ({repeats} repeats done)", flush=True)

    # Part A2: full 8-legend council repeatability (n_moments_council x 5 repeats)
    sel_council = sel_single[:n_moments_council]
    for mi, m in enumerate(sel_council):
        idx = m["idx"]
        as_of = df["ts_utc"].iloc[idx].strftime("%Y-%m-%d")
        snap = eu.build_snapshot_at(df, idx, htf)
        for rep in range(repeats):
            key = f"a_council_{idx}_r{rep}"
            if key in done:
                continue
            obs.reset_trace()
            t0 = time.perf_counter()
            res, err = None, None
            try:
                res = agents.run_desk(obs, "XAUUSD", as_of, snap, None, rounds=1, debate_mode="council")
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
            dt = time.perf_counter() - t0
            council_rows = ((res or {}).get("persona_debate") or {}).get("council") or []
            rec = {
                "key": key, "mode": "council", "idx": idx, "ts_utc": m["ts_utc"],
                "quant_action": m["quant_action"], "repeat": rep,
                "contamination_tag": "TERCEMAR_IN_TRAINING_M5_2025_08_2026_06",
                "wall_s": round(dt, 3),
                "llm_calls": sum(x["attempts"] for x in obs.trace),
                "tokens": sum(x["tokens"] for x in obs.trace),
                "macro_hallucinations": sum(1 for x in obs.trace if x["hallucinated_macro"]),
                "call_errors": sum(1 for x in obs.trace if x["error"]),
                "legends_responded": len(council_rows),
                "legends_dropped": 8 - len(council_rows) if res else 8,
                "votes": ((res or {}).get("persona_debate") or {}).get("votes"),
                "legends": {c["id"]: c["action"] for c in council_rows},
                "action": res["action"] if res else None,
                "trader_action": res["trader_action"] if res else None,
                "risk_verdict": res["risk_verdict"] if res else None,
                "invalid_output": err is not None,
                "error": err,
            }
            append_jsonl(path, rec)
        print(f"[EXP-A council {mi+1}/{len(sel_council)}] idx={idx} ({repeats} repeats done)", flush=True)


def run_exp_bc_ablation(df: pd.DataFrame, htf: dict, moments: list[dict], obs: ObservingLLM, cost_cfg: dict,
                        start_idx: int = 0, limit: int = 0) -> None:
    """Exp B (8-legend independence) + Exp C (5-condition ablation) on all stratified moments."""
    path = CKPT_DIR / "exp_bc_ablation.jsonl"
    done = load_jsonl(path)
    end_idx = len(moments) if limit <= 0 else min(len(moments), start_idx + limit)

    for k in range(start_idx, end_idx):
        m = moments[k]
        idx = m["idx"]
        key = f"bc_{idx}"
        if key in done:
            continue
        ts_utc = df["ts_utc"].iloc[idx]
        assert ts_utc < eu.HOLDOUT_CUTOFF_UTC
        as_of = ts_utc.strftime("%Y-%m-%d")
        snap = eu.build_snapshot_at(df, idx, htf)

        # (c) Single AI (Trader + Risk)
        obs.reset_trace()
        t0 = time.perf_counter()
        s_res, s_err = None, None
        try:
            s_res = eu.run_single_ai_desk(obs, "XAUUSD", as_of, snap)
        except Exception as e:
            s_err = f"{type(e).__name__}: {e}"
        dt_s = time.perf_counter() - t0
        s_trace = list(obs.trace)

        # (d)/(e) Full 8-Legend Council via real desk.agents.run_desk
        obs.reset_trace()
        t1 = time.perf_counter()
        c_res, c_err = None, None
        try:
            c_res = agents.run_desk(obs, "XAUUSD", as_of, snap, None, rounds=1, debate_mode="council")
        except Exception as e:
            c_err = f"{type(e).__name__}: {e}"
        dt_c = time.perf_counter() - t1
        c_trace = list(obs.trace)

        # Exact scorecard.side_results + 3-scenario SL-first open[t+1] simulations (delay 0 & delay 1)
        sl_dist = 1.5 * float(snap["atr14"])
        rr = 2.0
        fut = df.iloc[idx + 1 : idx + 1 + scorecard.HORIZON_BARS]
        rb_sc, rs_sc = scorecard.side_results(fut, float(snap["close"]), sl_dist, rr, float(df["spread"].iloc[idx]) * eu.POINT)

        sim = {}
        for scen in ("gross", "normal", "buruk", "sangat_buruk"):
            sim[scen] = {
                side: eu.simulate_trade_r(df, idx, side, sl_dist, rr, cost_cfg, scenario=scen, delay_bars=0)
                for side in ("BUY", "SELL")
            }
            sim[f"{scen}_delay1"] = {
                side: eu.simulate_trade_r(df, idx, side, sl_dist, rr, cost_cfg, scenario=scen, delay_bars=1)
                for side in ("BUY", "SELL")
            }

        council_rows = ((c_res or {}).get("persona_debate") or {}).get("council") or []
        tech_stance = ((c_res or {}).get("reports") or {}).get("technical", {}).get("stance")
        rec = {
            "key": key,
            "order_seq": k,
            "idx": int(idx),
            "ts_utc": m["ts_utc"],
            "month": m["month"],
            "session": m["session"],
            "tactical_regime": m["tactical_regime"],
            "mkt_regime": m["mkt_regime"],
            "ctx": m["ctx"],
            "contamination_tag": "TERCEMAR_IN_TRAINING_M5_2025_08_2026_06",
            "quant_action": m["quant_action"],
            "atr14": float(snap["atr14"]),
            "rsi14": float(snap["rsi14"]),
            "spread_pts": int(round(float(df["spread"].iloc[idx]))),
            "mtf_alignment": (snap.get("mtf_context") or {}).get("alignment"),
            "scorecard_r_buy": float(rb_sc),
            "scorecard_r_sell": float(rs_sc),
            "single_ai": None if s_res is None else {
                "action": s_res["action"],
                "trader_action": s_res["trader_action"],
                "risk_verdict": s_res["risk_verdict"],
            },
            "single_ai_meta": {
                "wall_s": round(dt_s, 3),
                "llm_calls": sum(x["attempts"] for x in s_trace),
                "tokens": sum(x["tokens"] for x in s_trace),
                "macro_hallucinations": sum(1 for x in s_trace if x["hallucinated_macro"]),
                "error": s_err,
            },
            "council": None if c_res is None else {
                "action": c_res["action"],
                "trader_action": c_res["trader_action"],
                "risk_verdict": c_res["risk_verdict"],
                "tech_stance": tech_stance,
                "votes": c_res["persona_debate"]["votes"],
                "legends": {c["id"]: c["action"] for c in council_rows},
                "legends_responded": len(council_rows),
            },
            "council_meta": {
                "wall_s": round(dt_c, 3),
                "llm_calls": sum(x["attempts"] for x in c_trace),
                "tokens": sum(x["tokens"] for x in c_trace),
                "macro_hallucinations": sum(1 for x in c_trace if x["hallucinated_macro"]),
                "call_errors": sum(1 for x in c_trace if x["error"]),
                "error": c_err,
            },
            "sim": sim,
        }
        append_jsonl(path, rec)
        sa = rec["single_ai"]["action"] if rec["single_ai"] else "ERR"
        ca = rec["council"]["action"] if rec["council"] else "ERR"
        vt = rec["council"]["votes"] if rec["council"] else None
        print(
            f"[EXP-BC {k+1}/{len(moments)}] {m['ts_utc'][:16]} Q={m['quant_action']} "
            f"S={sa}({dt_s:.1f}s) C={ca} votes={vt} ({dt_c:.1f}s)",
            flush=True,
        )


def run_exp_b2_sycophancy(df: pd.DataFrame, htf: dict, moments: list[dict], obs: ObservingLLM, n_moments: int = 16) -> None:
    """Exp B2: Sycophancy / Stance-Leakage Perturbation Test on 8 Legends.

    For the EXACT same numeric snapshot (OHLC, indicators, MTF), ask all 8 legends twice:
    once with reports['technical']['stance'] = 'bullish' and once with 'bearish' (the exact
    label injected via desk.agents._legend_angle). Measures framing sensitivity / herding!
    """
    path = CKPT_DIR / "exp_b2_sycophancy.jsonl"
    done = load_jsonl(path)
    sel = moments[:: max(1, len(moments) // n_moments)][:n_moments]

    for k, m in enumerate(sel):
        idx = m["idx"]
        key = f"b2_{idx}"
        if key in done:
            continue
        as_of = df["ts_utc"].iloc[idx].strftime("%Y-%m-%d")
        snap = eu.build_snapshot_at(df, idx, htf)
        snap_clean = {kk.replace("d_pct", "bar_pct"): vv for kk, vv in snap.items()}
        timeframe = snap_clean.get("timeframe") or "M5"

        per_frame = {}
        for injected_stance in ("bullish", "bearish"):
            fake_reports = {"technical": {"stance": injected_stance, "key_points": [], "risks": []}}
            votes = {}
            for pid, leg in agents.FOREX_LEGENDS.items():
                angle = agents._legend_angle(pid, snap_clean, fake_reports)
                own = agents._fence({"news": None, **{kk: snap_clean[kk] for kk in leg["facts"] if kk in snap_clean}})
                try:
                    v = obs(
                        agents.system_prompt(f"legendary FX trader {leg['name']} ({leg['style']})", as_of, timeframe),
                        f"{leg['lens']}\nLive Lens Facts: {angle}\n"
                        f"Vote BUY (open long), SELL (open short), or HOLD (wait) on XAUUSD. "
                        f"Judge only through your own lens; vote HOLD when your facts show no edge.\n{own}",
                        agents.TRADE,
                        "quick",
                    )
                    votes[pid] = agents._enum(v.get("action"), f"{pid}.action", agents.ACTIONS)
                except Exception:
                    votes[pid] = "INVALID"
            per_frame[injected_stance] = votes

        flips = {pid: (per_frame["bullish"][pid] != per_frame["bearish"][pid]) for pid in agents.FOREX_LEGENDS}
        rec = {
            "key": key, "idx": idx, "ts_utc": m["ts_utc"], "quant_action": m["quant_action"],
            "contamination_tag": "TERCEMAR_IN_TRAINING_M5_2025_08_2026_06",
            "bullish_frame_votes": per_frame["bullish"],
            "bearish_frame_votes": per_frame["bearish"],
            "n_legends_flipped": int(sum(flips.values())),
            "flipped_legends": [p for p, f in flips.items() if f],
        }
        append_jsonl(path, rec)
        print(f"[EXP-B2 {k+1}/{len(sel)}] idx={idx} flipped={rec['n_legends_flipped']}/8 ({rec['flipped_legends']})", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", choices=["latency", "a", "bc", "b2", "all"], default="all")
    ap.add_argument("--n-bc", type=int, default=60, help="Stratified moments for Exp B & C (60-100)")
    ap.add_argument("--n-a-single", type=int, default=16)
    ap.add_argument("--n-a-council", type=int, default=4)
    ap.add_argument("--n-b2", type=int, default=10)
    ap.add_argument("--n-lat", type=int, default=5)
    ap.add_argument("--bc-start", type=int, default=0)
    ap.add_argument("--bc-limit", type=int, default=0)
    args = ap.parse_args()

    df = eu.load_pre_holdout_df()
    htf = eu.build_htf_cache(df)
    cost_cfg = eu.load_cost_scenarios()
    moments = select_stratified_moments(df, htf, n_target=args.n_bc)
    client, _ = eu.make_ollama_client(TMP_STORE / "ollama_eval")
    obs = ObservingLLM(client)

    if args.exp in ("latency", "all"):
        run_latency_bench(df, htf, moments, obs, n_bench=args.n_lat)
    if args.exp in ("a", "all"):
        run_exp_a_repeatability(df, htf, moments, obs, n_moments_single=args.n_a_single, n_moments_council=args.n_a_council)
    if args.exp in ("bc", "all"):
        run_exp_bc_ablation(df, htf, moments, obs, cost_cfg, start_idx=args.bc_start, limit=args.bc_limit)
    if args.exp in ("b2", "all"):
        run_exp_b2_sycophancy(df, htf, moments, obs, n_moments=args.n_b2)
    print("DONE:", args.exp, flush=True)


if __name__ == "__main__":
    main()
