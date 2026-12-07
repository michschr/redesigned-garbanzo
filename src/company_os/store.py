"""Persistent state. One SQLite database per company: tenant isolation is physical,
not a WHERE clause. A Store handle can only ever see its own company's file."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path

from .config import ROOT

DATA_DIR = Path(os.environ.get("COMPANY_OS_DATA", ROOT / "data"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, actor TEXT, event TEXT,
  detail TEXT, prev_hash TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS tasks(
  id TEXT PRIMARY KEY, kind TEXT, agent_id TEXT, status TEXT, payload TEXT, result TEXT,
  idem_key TEXT UNIQUE, attempts INTEGER DEFAULT 0, max_attempts INTEGER, parent_id TEXT,
  depth INTEGER DEFAULT 0, objective_id TEXT, error TEXT, created REAL, updated REAL,
  not_before REAL DEFAULT 0, lease_until REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS task_steps(
  task_id TEXT, step TEXT, output TEXT, ts REAL, PRIMARY KEY(task_id, step));
CREATE TABLE IF NOT EXISTS decisions(
  id TEXT PRIMARY KEY, status TEXT, priority INTEGER, title TEXT, record TEXT, action TEXT,
  action_hash TEXT, required_authority TEXT, created REAL, decided_at REAL, decided_by TEXT,
  note TEXT, defer_until REAL, delegate_to TEXT, task_id TEXT, dedupe_key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS approvals(
  id TEXT PRIMARY KEY, decision_id TEXT, action_hash TEXT, granted_by TEXT, granted_at REAL,
  expires_at REAL, consumed_at REAL);
CREATE TABLE IF NOT EXISTS memory(
  id TEXT PRIMARY KEY, kind TEXT, title TEXT, body TEXT, status TEXT, classification TEXT,
  source TEXT, source_url TEXT, author TEXT, created REAL, retain_until REAL, tags TEXT,
  tainted INTEGER DEFAULT 0, version INTEGER DEFAULT 1, supersedes TEXT, ref TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(id UNINDEXED, title, body, tags);
CREATE TABLE IF NOT EXISTS opportunities(
  id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE, org TEXT, industry TEXT, problem TEXT,
  stage TEXT, score INTEGER, record TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS spend(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, agent_id TEXT, task_id TEXT, model TEXT,
  tier TEXT, in_tok INTEGER, out_tok INTEGER, cost_usd REAL, skill TEXT);
CREATE TABLE IF NOT EXISTS control(key TEXT PRIMARY KEY, value TEXT, ts REAL, actor TEXT);
"""


def now() -> float:
    return time.time()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


class Store:
    def __init__(self, company_id: str, data_dir: Path | None = None):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,48}", company_id):
            raise ValueError(f"invalid company id {company_id!r}")
        self.company_id = company_id
        self.dir = (data_dir or DATA_DIR) / company_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.halt_file = (data_dir or DATA_DIR) / "HALT"  # global emergency stop
        self.db = sqlite3.connect(self.dir / "company.db", isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    # -- generic helpers -------------------------------------------------
    def q(self, sql: str, *args) -> list[dict]:
        return [self._row(r) for r in self.db.execute(sql, args).fetchall()]

    def one(self, sql: str, *args) -> dict | None:
        r = self.db.execute(sql, args).fetchone()
        return self._row(r) if r else None

    def x(self, sql: str, *args) -> int:
        return self.db.execute(sql, args).rowcount

    JSON_COLS = {"payload", "result", "record", "action", "detail", "output", "tags"}

    def _row(self, r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in self.JSON_COLS & d.keys():
            if isinstance(d[k], str):
                try:
                    d[k] = json.loads(d[k])
                except ValueError:
                    pass
        return d

    # -- audit: append-only, hash-chained ---------------------------------
    def audit(self, actor: str, event: str, **detail) -> None:
        prev = self.db.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = prev["hash"] if prev else "genesis"
        ts = now()
        body = canonical(detail)
        h = hashlib.sha256(f"{prev_hash}|{ts!r}|{actor}|{event}|{body}".encode()).hexdigest()
        self.x("INSERT INTO audit(ts,actor,event,detail,prev_hash,hash) VALUES(?,?,?,?,?,?)",
               ts, actor, event, body, prev_hash, h)

    def verify_audit(self) -> tuple[bool, int]:
        prev = "genesis"
        n = 0
        for r in self.db.execute("SELECT * FROM audit ORDER BY seq"):
            h = hashlib.sha256(
                f"{prev}|{r['ts']!r}|{r['actor']}|{r['event']}|{r['detail']}".encode()).hexdigest()
            if r["prev_hash"] != prev or r["hash"] != h:
                return False, r["seq"]
            prev, n = h, n + 1
        return True, n

    # -- emergency stop ----------------------------------------------------
    def halted(self) -> bool:
        if self.halt_file.exists():
            return True
        r = self.one("SELECT value FROM control WHERE key='halt'")
        return bool(r and r["value"] == "1")

    def set_halt(self, on: bool, actor: str) -> None:
        self.x("INSERT INTO control(key,value,ts,actor) VALUES('halt',?,?,?) "
               "ON CONFLICT(key) DO UPDATE SET value=excluded.value, ts=excluded.ts, actor=excluded.actor",
               "1" if on else "0", now(), actor)
        self.audit(actor, "control.halt" if on else "control.resume")

    # -- spend ---------------------------------------------------------------
    def month_start(self) -> float:
        t = time.gmtime()
        return time.mktime((t.tm_year, t.tm_mon, 1, 0, 0, 0, 0, 0, 0)) - time.timezone

    def spent(self, agent_id: str | None = None) -> float:
        if agent_id:
            r = self.one("SELECT COALESCE(SUM(cost_usd),0) s FROM spend WHERE ts>=? AND agent_id=?",
                         self.month_start(), agent_id)
        else:
            r = self.one("SELECT COALESCE(SUM(cost_usd),0) s FROM spend WHERE ts>=?", self.month_start())
        return float(r["s"])
