"""Durable local state (SQLite, stdlib): LLM budget, analysis cache, order intents, halt latch."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS llm_usage(day TEXT PRIMARY KEY, calls INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS analyses(
  key TEXT PRIMARY KEY, ticker TEXT NOT NULL, date TEXT NOT NULL,
  payload TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS intents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ukey TEXT UNIQUE NOT NULL,
  account TEXT NOT NULL, symbol TEXT NOT NULL, day TEXT NOT NULL, action TEXT NOT NULL,
  state TEXT NOT NULL, ticket INTEGER, detail TEXT, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS baselines(
  account TEXT NOT NULL, day TEXT NOT NULL, equity REAL NOT NULL, currency TEXT,
  PRIMARY KEY(account, day));
CREATE TABLE IF NOT EXISTS oco_groups(
  grp TEXT NOT NULL, ticket INTEGER NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
  tactic TEXT NOT NULL, ctx TEXT NOT NULL, risk_amt REAL NOT NULL,
  expires_ts REAL NOT NULL, state TEXT NOT NULL, PRIMARY KEY(grp, ticket));
CREATE TABLE IF NOT EXISTS rl_tactics(
  ctx TEXT NOT NULL, tactic TEXT NOT NULL, alpha REAL NOT NULL, beta REAL NOT NULL,
  trades INTEGER NOT NULL, wins INTEGER NOT NULL, sum_r REAL NOT NULL, ewma_r REAL NOT NULL,
  PRIMARY KEY(ctx, tactic));
CREATE TABLE IF NOT EXISTS rl_deals_seen(
  deal_ticket INTEGER PRIMARY KEY, ctx TEXT NOT NULL, tactic TEXT NOT NULL,
  r_mult REAL NOT NULL, net_pnl REAL NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS office_meetings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  symbol TEXT NOT NULL,
  bar_ts TEXT NOT NULL,
  started_at REAL NOT NULL,
  finished_at REAL,
  stage TEXT NOT NULL,
  quant_action TEXT,
  final_action TEXT,
  mode TEXT NOT NULL,
  order_outcome TEXT,
  blocked_reason TEXT,
  detail_json TEXT,
  UNIQUE(symbol, bar_ts));
CREATE TABLE IF NOT EXISTS office_lessons(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  deal_ticket INTEGER UNIQUE NOT NULL,
  symbol TEXT NOT NULL,
  closed_at REAL NOT NULL,
  net_pnl REAL NOT NULL,
  pips REAL NOT NULL,
  entry_reason TEXT NOT NULL,
  what_happened TEXT NOT NULL,
  verdict TEXT NOT NULL,
  lesson TEXT NOT NULL,
  boss_mood TEXT NOT NULL,
  team_defense TEXT NOT NULL,
  boss_reply TEXT NOT NULL,
  created_at REAL NOT NULL,
  ctx TEXT);
CREATE TABLE IF NOT EXISTS meeting_scores(
  meeting_id INTEGER PRIMARY KEY, ctx TEXT NOT NULL, proposed TEXT NOT NULL,
  r_buy REAL NOT NULL, r_sell REAL NOT NULL, calls TEXT NOT NULL, scored_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS news_log(
  uid TEXT PRIMARY KEY, source TEXT NOT NULL, published REAL NOT NULL, seen REAL NOT NULL,
  title TEXT NOT NULL, detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS news_log_published ON news_log(published);
"""


class Store:
    def __init__(self, runtime_dir: str | os.PathLike):
        self.dir = Path(runtime_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db = self.dir / "state.db"
        self.halt_file = self.dir / "HALT"
        with self._c() as c:
            c.executescript(SCHEMA)
            if "ctx" not in {r["name"] for r in c.execute("PRAGMA table_info(office_lessons)")}:
                c.execute("ALTER TABLE office_lessons ADD COLUMN ctx TEXT")

    @contextmanager
    def _c(self):
        conn = sqlite3.connect(self.db, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            yield conn
        finally:
            conn.close()

    def get_kv(self, key: str) -> str | None:
        with self._c() as c:
            r = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return r["value"] if r else None

    def set_kv(self, key: str, value: str) -> None:
        with self._c() as c:
            c.execute("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)", (key, value))

    # ---- LLM budget -------------------------------------------------------------------
    def reserve_llm_call(self, day: str, max_per_day: int) -> bool:
        """Atomically count one call against today's cap. False = cap reached (no call allowed)."""
        with self._c() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT calls FROM llm_usage WHERE day=?", (day,)).fetchone()
            n = row["calls"] if row else 0
            if n >= max_per_day:
                c.execute("ROLLBACK")
                return False
            c.execute("INSERT INTO llm_usage(day,calls) VALUES(?,1) "
                      "ON CONFLICT(day) DO UPDATE SET calls=calls+1", (day,))
            c.execute("COMMIT")
            return True

    def llm_calls(self, day: str) -> int:
        with self._c() as c:
            r = c.execute("SELECT calls FROM llm_usage WHERE day=?", (day,)).fetchone()
            return r["calls"] if r else 0

    # ---- analysis cache ---------------------------------------------------------------
    def get_analysis(self, key: str) -> dict | None:
        with self._c() as c:
            r = c.execute("SELECT payload FROM analyses WHERE key=?", (key,)).fetchone()
        return json.loads(r["payload"]) if r else None

    def put_analysis(self, key: str, ticker: str, date: str, payload: dict) -> None:
        with self._c() as c:
            c.execute("INSERT OR REPLACE INTO analyses(key,ticker,date,payload,created) "
                      "VALUES(?,?,?,?,?)", (key, ticker, date, json.dumps(payload), time.time()))

    def latest_analysis(self, ticker: str) -> dict | None:
        with self._c() as c:
            r = c.execute("SELECT payload FROM analyses WHERE ticker=? "
                          "ORDER BY date DESC, created DESC LIMIT 1", (ticker,)).fetchone()
        return json.loads(r["payload"]) if r else None

    # ---- halt latch (file flag OR db latch; unreadable => halted) ---------------------------
    def halt_reason(self) -> str | None:
        try:
            if self.halt_file.exists():
                return "HALT file present"
            with self._c() as c:
                r = c.execute("SELECT value FROM kv WHERE key='halt'").fetchone()
            return r["value"] if r else None
        except Exception as e:  # fail closed
            return f"halt state unreadable: {type(e).__name__}"

    def halt_set(self, reason: str) -> None:
        with self._c() as c:
            c.execute("INSERT OR REPLACE INTO kv(key,value) VALUES('halt',?)", (reason,))
        try:
            self.halt_file.write_text(reason, encoding="utf-8")
        except OSError:
            pass  # db latch is already set

    def halt_clear(self) -> None:
        with self._c() as c:
            c.execute("DELETE FROM kv WHERE key='halt'")
        self.halt_file.unlink(missing_ok=True)

    # ---- order intents ----------------------------------------------------------------
    def create_intent(self, ukey: str, account: str, symbol: str, day: str, action: str,
                      state: str = "CREATED") -> int | None:
        """None means the same (account, symbol, day, action) intent already exists: never resend."""
        now = time.time()
        try:
            with self._c() as c:
                cur = c.execute(
                    "INSERT INTO intents(ukey,account,symbol,day,action,state,created,updated) "
                    "VALUES(?,?,?,?,?,?,?,?)", (ukey, account, symbol, day, action, state, now, now))
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def set_intent(self, iid: int, state: str, ticket: int | None = None, detail: str | None = None):
        with self._c() as c:
            c.execute("UPDATE intents SET state=?, ticket=COALESCE(?,ticket), "
                      "detail=COALESCE(?,detail), updated=? WHERE id=?",
                      (state, ticket, detail, time.time(), iid))

    def entries_today(self, account: str, day: str) -> int:
        with self._c() as c:
            r = c.execute("SELECT COUNT(*) n FROM intents WHERE account=? AND day=? AND action IN ('BUY','SELL','OCO') "
                          "AND state IN ('SUBMITTING','CONFIRMED','UNKNOWN')", (account, day)).fetchone()
        return r["n"]

    def unresolved_intents(self) -> list[dict]:
        with self._c() as c:
            rows = c.execute("SELECT * FROM intents WHERE state IN ('SUBMITTING','UNKNOWN')").fetchall()
        return [dict(r) for r in rows]

    def intents(self, limit: int = 20) -> list[dict]:
        with self._c() as c:
            rows = c.execute("SELECT * FROM intents ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ---- daily equity baseline --------------------------------------------------------
    def baseline(self, account: str, day: str, equity: float, currency: str | None) -> float:
        """First equity seen for (account, day) is the baseline; persists across restarts."""
        with self._c() as c:
            c.execute("INSERT OR IGNORE INTO baselines(account,day,equity,currency) VALUES(?,?,?,?)",
                      (account, day, equity, currency))
            r = c.execute("SELECT equity FROM baselines WHERE account=? AND day=?",
                          (account, day)).fetchone()
        return r["equity"]

    # ---- pending / OCO order tracking & tactical bandit RL ----------------------------
    def add_oco_leg(self, grp: str, ticket: int, symbol: str, side: str, tactic: str,
                    ctx: str, risk_amt: float, expires_ts: float) -> None:
        with self._c() as c:
            c.execute("INSERT OR REPLACE INTO oco_groups(grp,ticket,symbol,side,tactic,ctx,risk_amt,expires_ts,state) "
                      "VALUES(?,?,?,?,?,?,?,?,'ACTIVE')",
                      (grp, int(ticket), symbol, side, tactic, ctx, float(risk_amt), float(expires_ts)))

    def active_oco_legs(self) -> list[dict]:
        with self._c() as c:
            rows = c.execute("SELECT * FROM oco_groups WHERE state='ACTIVE'").fetchall()
        return [dict(r) for r in rows]

    def set_oco_leg_state(self, grp: str, ticket: int, state: str) -> None:
        with self._c() as c:
            c.execute("UPDATE oco_groups SET state=? WHERE grp=? AND ticket=?", (state, grp, int(ticket)))

    def cancel_oco_by_ticket(self, ticket: int) -> None:
        with self._c() as c:
            c.execute("UPDATE oco_groups SET state='CANCELLED' WHERE ticket=? AND state='ACTIVE'", (int(ticket),))

    def lookup_oco_by_comment_or_ticket(self, ticket: int, comment: str) -> dict | None:
        with self._c() as c:
            r = c.execute("SELECT * FROM oco_groups WHERE ticket=?", (int(ticket),)).fetchone()
            if r:
                return dict(r)
            toks = str(comment or "").split()
            for token in toks:
                if token.startswith(("oco", "mkt")) and len(token) >= 6:
                    r2 = c.execute("SELECT * FROM oco_groups WHERE grp=? LIMIT 1", (token,)).fetchone()
                    if r2:
                        return dict(r2)
            if len(toks) >= 3 and toks[0] == "dsk":
                r3 = c.execute("SELECT * FROM oco_groups WHERE grp=? LIMIT 1", (f"mkt{toks[2]}",)).fetchone()
                if r3:
                    return dict(r3)
        return None

    def rl_arms(self, ctx: str | None = None) -> list[dict]:
        with self._c() as c:
            if ctx:
                rows = c.execute("SELECT * FROM rl_tactics WHERE ctx=?", (ctx,)).fetchall()
            else:
                rows = c.execute("SELECT * FROM rl_tactics ORDER BY trades DESC, ewma_r DESC").fetchall()
        return [dict(r) for r in rows]

    def record_rl_outcome(self, deal_ticket: int, ctx: str, tactic: str,
                          r_mult: float, net_pnl: float, ts: float | None = None) -> bool:
        """Idempotently update Contextual Thompson-Sampling Bandit from a real closed MT5 deal."""
        now = ts if ts is not None else time.time()
        r_clamped = max(-2.5, min(4.0, float(r_mult)))
        win = 1 if net_pnl > 0 else 0
        d_alpha = max(0.15, min(2.5, 0.5 + 0.5 * max(0.0, r_clamped))) if win else 0.0
        d_beta = 0.0 if win else max(0.15, min(2.5, 0.5 + 0.5 * abs(min(0.0, r_clamped))))
        with self._c() as c:
            c.execute("BEGIN IMMEDIATE")
            seen = c.execute("SELECT 1 FROM rl_deals_seen WHERE deal_ticket=?", (int(deal_ticket),)).fetchone()
            if seen:
                c.execute("ROLLBACK")
                return False
            c.execute("INSERT INTO rl_deals_seen(deal_ticket,ctx,tactic,r_mult,net_pnl,ts) VALUES(?,?,?,?,?,?)",
                      (int(deal_ticket), ctx, tactic, r_clamped, float(net_pnl), now))
            cur = c.execute("SELECT * FROM rl_tactics WHERE ctx=? AND tactic=?", (ctx, tactic)).fetchone()
            if cur is None:
                c.execute("INSERT INTO rl_tactics(ctx,tactic,alpha,beta,trades,wins,sum_r,ewma_r) VALUES(?,?,?,?,?,?,?,?)",
                          (ctx, tactic, 2.0 + d_alpha, 2.0 + d_beta, 1, win, r_clamped, r_clamped))
            else:
                new_ewma = 0.75 * float(cur["ewma_r"]) + 0.25 * r_clamped
                c.execute("UPDATE rl_tactics SET alpha=alpha+?, beta=beta+?, trades=trades+1, wins=wins+?, "
                          "sum_r=sum_r+?, ewma_r=? WHERE ctx=? AND tactic=?",
                          (d_alpha, d_beta, win, r_clamped, new_ewma, ctx, tactic))
            c.execute("COMMIT")
            return True

    def rl_summary(self) -> dict:
        with self._c() as c:
            tot = c.execute("SELECT COUNT(*) n, COALESCE(SUM(net_pnl),0) pnl, COALESCE(AVG(r_mult),0) avg_r FROM rl_deals_seen").fetchone()
            arms = c.execute("SELECT * FROM rl_tactics ORDER BY ewma_r DESC, trades DESC LIMIT 12").fetchall()
        return {
            "learned_trades": int(tot["n"] or 0),
            "learned_net_pnl": round(float(tot["pnl"] or 0.0), 2),
            "avg_r": round(float(tot["avg_r"] or 0.0), 3),
            "top_arms": [dict(a) for a in arms],
        }

    # ---- HFM Desk office workflow (meetings, lessons & sanitized live state) -----------
    def claim_office_meeting(self, symbol: str, bar_ts: str, mode: str, now_ts: float) -> int | None:
        """Atomically claim one meeting per (symbol, closed_bar_ts); None = duplicate."""
        try:
            with self._c() as c:
                cur = c.execute(
                    "INSERT INTO office_meetings(symbol,bar_ts,started_at,stage,mode) VALUES(?,?,?,'RAPAT',?)",
                    (symbol, bar_ts, float(now_ts), mode),
                )
                return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def update_office_meeting(self, mid: int, **fields) -> None:
        allowed = {"finished_at", "stage", "quant_action", "final_action",
                   "order_outcome", "blocked_reason", "detail_json"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return
        cols = ", ".join(f"{k}=?" for k in updates)
        with self._c() as c:
            c.execute(f"UPDATE office_meetings SET {cols} WHERE id=?", (*updates.values(), int(mid)))

    def last_office_meeting_ts(self, symbol: str) -> float | None:
        with self._c() as c:
            r = c.execute("SELECT MAX(started_at) ts FROM office_meetings WHERE symbol=?", (symbol,)).fetchone()
        return float(r["ts"]) if (r and r["ts"] is not None) else None

    def office_meetings(self, limit: int = 20) -> list[dict]:
        with self._c() as c:
            rows = c.execute("SELECT * FROM office_meetings ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    def record_office_lesson(self, deal_ticket: int, symbol: str, closed_at: float,
                             net_pnl: float, pips: float, entry_reason: str,
                             what_happened: str, verdict: str, lesson: str,
                             boss_mood: str, team_defense: str, boss_reply: str,
                             created_at: float | None = None, ctx: str | None = None) -> bool:
        """Atomically record exactly one loss evaluation per deal_ticket."""
        now_ts = created_at if created_at is not None else time.time()
        with self._c() as c:
            c.execute("BEGIN IMMEDIATE")
            seen = c.execute("SELECT 1 FROM office_lessons WHERE deal_ticket=?", (int(deal_ticket),)).fetchone()
            if seen:
                c.execute("ROLLBACK")
                return False
            c.execute(
                "INSERT INTO office_lessons(deal_ticket,symbol,closed_at,net_pnl,pips,"
                "entry_reason,what_happened,verdict,lesson,boss_mood,team_defense,boss_reply,created_at,ctx) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (int(deal_ticket), symbol, float(closed_at), float(net_pnl), float(pips),
                 entry_reason, what_happened, verdict, lesson, boss_mood, team_defense, boss_reply, float(now_ts), ctx),
            )
            c.execute("COMMIT")
            return True

    def recent_office_lessons(self, limit: int = 5, ctx: str | None = None) -> list[dict]:
        """Newest first; lessons from the same situation as `ctx` come before the rest."""
        with self._c() as c:
            rows = c.execute("SELECT * FROM office_lessons ORDER BY (ctx = ?) DESC, id DESC LIMIT ?",
                             (ctx, int(limit))).fetchall()
        return [dict(r) for r in rows]

    def office_lesson_count(self) -> int:
        with self._c() as c:
            return c.execute("SELECT COUNT(*) FROM office_lessons").fetchone()[0]

    def meeting_for_ticket(self, ticket: int) -> dict | None:
        """The meeting whose order opened this position."""
        with self._c() as c:
            r = c.execute("SELECT detail_json FROM office_meetings WHERE EXISTS "
                          "(SELECT 1 FROM json_each(detail_json, '$.tickets') WHERE value = ?) ORDER BY id DESC LIMIT 1",
                          (int(ticket),)).fetchone()
        return json.loads(r["detail_json"]) if r else None

    def unscored_meetings(self, symbol: str, since_ts: float) -> list[dict]:
        with self._c() as c:
            rows = c.execute("SELECT id, bar_ts, detail_json FROM office_meetings WHERE symbol=? AND started_at>=? "
                             "AND json_extract(detail_json, '$.score_plan') IS NOT NULL "
                             "AND id NOT IN (SELECT meeting_id FROM meeting_scores) ORDER BY id",
                             (symbol, float(since_ts))).fetchall()
        return [dict(r) for r in rows]

    # ---- news log ---------------------------------------------------------------------
    def add_news(self, rows: list[dict], seen: float) -> int:
        """Keep the first version of each row; returns how many were new."""
        with self._c() as c:
            before = c.total_changes
            c.execute("BEGIN IMMEDIATE")
            c.executemany("INSERT OR IGNORE INTO news_log VALUES(?,?,?,?,?,?)",
                          [(r["uid"], r["source"], r["published"], seen, r["title"], json.dumps(r["detail"])) for r in rows])
            c.execute("COMMIT")
            return c.total_changes - before

    def news_status(self) -> dict:
        with self._c() as c:
            return dict(c.execute("SELECT COUNT(*) AS rows, MAX(seen) AS last_seen FROM news_log").fetchone())

    def news_board(self, now: float) -> dict:
        """Three newest gold headlines and the next high-impact USD release, for the news room screen."""
        with self._c() as c:
            gold = c.execute("SELECT title, published FROM news_log WHERE source LIKE 'gold+price%' AND published<=? "
                             "ORDER BY published DESC LIMIT 3", (now,)).fetchall()
            nxt = c.execute("SELECT title, published FROM news_log WHERE published>? AND source='calendar' "
                            "AND json_extract(detail,'$.impact')='High' AND json_extract(detail,'$.country')='USD' "
                            "ORDER BY published LIMIT 1", (now,)).fetchone()
        return {"headlines": [dict(r) for r in gold], "next_event": dict(nxt) if nxt else None}

    def record_meeting_score(self, meeting_id: int, ctx: str, proposed: str, r_buy: float, r_sell: float,
                             calls: dict, scored_at: float) -> None:
        with self._c() as c:
            c.execute("INSERT OR IGNORE INTO meeting_scores VALUES(?,?,?,?,?,?,?)",
                      (int(meeting_id), ctx, proposed, float(r_buy), float(r_sell), json.dumps(calls), float(scored_at)))

    def meeting_scores(self, limit: int = 2000) -> list[dict]:
        """Latest scores, oldest first; the window lets records follow a changing market."""
        with self._c() as c:
            rows = c.execute("SELECT * FROM meeting_scores ORDER BY meeting_id DESC LIMIT ?", (int(limit),)).fetchall()
        return [{**dict(r), "calls": json.loads(r["calls"])} for r in reversed(rows)]

    def set_office_state(self, payload: dict) -> None:
        self.set_kv("office:live_state", json.dumps(payload, default=str))

    def get_office_state(self) -> dict | None:
        raw = self.get_kv("office:live_state")
        return json.loads(raw) if raw else None
