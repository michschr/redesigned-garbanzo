"""Shared intelligence layer. Every record carries epistemic status, provenance,
classification and retention. Retrieval is filtered by the reader's clearance."""
from __future__ import annotations

import json
import re

from .config import CLASS_RANK, Agent
from .store import Store, new_id, now

# What kind of knowledge is this?
STATUSES = ("verified_fact", "assumption", "agent_conclusion", "human_decision", "unverified_external")
# Default retention in days by kind (None = keep).
RETENTION_DAYS = {"signal": 365, "research": 730, "deliverable": None, "decision": None,
                  "ip_asset": None, "lesson": None, "strategy": None, "briefing": 180}


class Memory:
    def __init__(self, store: Store):
        self.store = store

    def write(self, *, kind: str, title: str, body: str, status: str, author: str,
              source: str, source_url: str = "", classification: str = "internal",
              tags: list[str] | None = None, tainted: bool = False, ref: str = "",
              supersedes: str | None = None) -> str:
        if status not in STATUSES:
            raise ValueError(f"unknown status {status}")
        if status in ("verified_fact", "human_decision") and not author.startswith("human:"):
            # Agents can conclude; only people verify or decide.
            raise PermissionError("only a human principal can record verified facts or decisions")
        if tainted and status != "unverified_external":
            raise PermissionError("content from untrusted sources must stay unverified_external")
        version = 1
        if supersedes:
            prev = self.store.one("SELECT version FROM memory WHERE id=?", supersedes)
            version = (prev["version"] + 1) if prev else 1
        mid = new_id("mem")
        days = RETENTION_DAYS.get(kind)
        retain = now() + days * 86400 if days else None
        self.store.x(
            "INSERT INTO memory VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            mid, kind, title, body, status, classification, source, source_url, author, now(),
            retain, json.dumps(tags or []), int(tainted), version, supersedes, ref)
        self.store.x("INSERT INTO memory_fts(id,title,body,tags) VALUES(?,?,?,?)",
                     mid, title, body, " ".join(tags or []))
        self.store.audit(author, "memory.write", id=mid, kind=kind, status=status,
                         classification=classification, tainted=tainted)
        return mid

    def search(self, query: str, reader: Agent | None = None, kind: str | None = None,
               limit: int = 20) -> list[dict]:
        """reader=None means the founder (full clearance)."""
        max_rank = CLASS_RANK[reader.clearance] if reader else 99
        terms = re.findall(r"[A-Za-z0-9]{2,}", query)
        if terms:
            match = " OR ".join(f'"{t}"' for t in terms)
            rows = self.store.q(
                "SELECT m.* FROM memory_fts f JOIN memory m ON m.id=f.id "
                "WHERE memory_fts MATCH ? ORDER BY rank LIMIT 200", match)
        else:
            rows = self.store.q("SELECT * FROM memory ORDER BY created DESC LIMIT 200")
        out = []
        for r in rows:
            if CLASS_RANK[r["classification"]] > max_rank:
                continue
            if kind and r["kind"] != kind:
                continue
            if r["retain_until"] and r["retain_until"] < now():
                continue
            out.append(r)
        return out[:limit]

    def get(self, mem_id: str) -> dict | None:
        return self.store.one("SELECT * FROM memory WHERE id=?", mem_id)

    def purge_expired(self, actor: str) -> int:
        ids = [r["id"] for r in self.store.q(
            "SELECT id FROM memory WHERE retain_until IS NOT NULL AND retain_until<?", now())]
        for i in ids:
            self.store.x("DELETE FROM memory WHERE id=?", i)
            self.store.x("DELETE FROM memory_fts WHERE id=?", i)
        if ids:
            self.store.audit(actor, "memory.purged", count=len(ids))
        return len(ids)
