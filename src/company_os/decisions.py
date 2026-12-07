"""Standard decision framework and the founder's Decision Inbox operations."""
from __future__ import annotations

import json
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .governance import Action, PolicyDenied
from .store import new_id, now


class Evidence(BaseModel):
    claim: str
    source: str
    status: str  # epistemic status, same vocabulary as memory


class Confidence(BaseModel):
    level: Literal["low", "medium", "high"]
    basis: str = Field(min_length=10)


class DecisionRecord(BaseModel):
    """Every material decision carries all twelve fields. Empty ones are rejected."""
    decision: str = Field(min_length=10)
    context: str = Field(min_length=10)
    evidence: list[Evidence] = Field(min_length=1)
    options: list[str] = Field(min_length=2)
    recommendation: str = Field(min_length=5)
    expected_benefits: str = Field(min_length=5)
    financial_implications: str = Field(min_length=5)
    risks: list[str] = Field(min_length=1)
    confidence: Confidence
    delay_consequence: str = Field(min_length=5)
    reversibility: str = Field(min_length=5)
    required_authority: Literal["founder", "chief-of-staff"]
    addenda: list[dict] = []
    opportunity_id: Optional[str] = None


def submit(kernel, agent_id: str, *, title: str, record: dict, action: dict | None,
           priority: int = 2, dedupe: str, task_id: str | None = None) -> str:
    rec = DecisionRecord.model_validate(record)
    s = kernel.store
    existing = s.one("SELECT id FROM decisions WHERE dedupe_key=?", dedupe)
    if existing:
        return existing["id"]
    did = new_id("dec")
    act = Action(**action) if action else None
    s.x("INSERT INTO decisions(id,status,priority,title,record,action,action_hash,required_authority,"
        "created,task_id,dedupe_key) VALUES(?,?,?,?,?,?,?,?,?,?,?)", did, "pending", priority, title,
        rec.model_dump_json(), json.dumps(act.as_dict()) if act else None, act.hash() if act else None,
        rec.required_authority, now(), task_id, dedupe)
    s.audit(agent_id, "decision.submitted", decision=did, title=title)
    return did


def escalate_system(kernel, *, title: str, context: str, dedupe: str, task_id: str | None = None) -> str:
    """Operational exceptions raised by the kernel itself (failures, budget ceilings)."""
    record = dict(
        decision=title, context=context,
        evidence=[{"claim": context, "source": "kernel audit log", "status": "verified_fact"}],
        options=["Retry or raise the limit in company.yaml", "Leave stopped"],
        recommendation="Review the cause before changing any limit.",
        expected_benefits="Work resumes once the cause is addressed.",
        financial_implications="None until a limit is changed by the founder.",
        risks=["The affected work stays stopped until someone acts"],
        confidence={"level": "high", "basis": "Recorded directly by the kernel, not inferred by a model."},
        delay_consequence="The affected work does not progress.",
        reversibility="Fully reversible.", required_authority="chief-of-staff")
    return submit(kernel, "system:kernel", title=title, record=record, action=None, priority=1,
                  dedupe=dedupe, task_id=task_id)


def _get(kernel, did: str, statuses=("pending", "deferred", "delegated")) -> dict:
    d = kernel.store.one("SELECT * FROM decisions WHERE id=?", did)
    if not d:
        raise KeyError(did)
    if d["status"] not in statuses:
        raise PolicyDenied("decision_closed", f"decision is {d['status']}")
    return d


def _close(kernel, did: str, status: str, by: str, note: str = "", **cols) -> None:
    sets = "".join(f", {k}=?" for k in cols)
    kernel.store.x(f"UPDATE decisions SET status=?, decided_at=?, decided_by=?, note=?{sets} WHERE id=?",
                   status, now(), by, note, *cols.values(), did)
    kernel.store.audit(by, f"decision.{status}", decision=did, note=note)


def _authorized(kernel, d: dict, by: str) -> None:
    """Humans decide. An agent may decide only what was delegated to it and is within its authority."""
    if kernel.company.agent(by) is None:
        return
    if d["required_authority"] == "founder" or d["delegate_to"] != by or d["action"]:
        raise PolicyDenied("agent_cannot_approve", f"{by} has no authority over this decision")


def approve(kernel, did: str, by: str, note: str = "") -> None:
    d = _get(kernel, did)
    _authorized(kernel, d, by)
    if d["action"]:
        kernel.governor.grant(did, d["action_hash"], by)
        kernel.enqueue("cos.execute_decision", "chief-of-staff", {"decision_id": did}, f"exec:{did}:{d['action_hash'][:12]}")
    _close(kernel, did, "approved", by, note)
    kernel.memory.write(kind="decision", title=f"Approved: {d['title']}", body=note or d["record"]["recommendation"],
                        status="human_decision" if kernel.company.agent(by) is None else "agent_conclusion",
                        author=f"human:{by}" if kernel.company.agent(by) is None else f"agent:{by}",
                        source="decision inbox", ref=did)


def reject(kernel, did: str, by: str, note: str = "") -> None:
    d = _get(kernel, did)
    _authorized(kernel, d, by)
    _close(kernel, did, "rejected", by, note)
    opp = d["record"].get("opportunity_id")
    if opp:
        kernel.store.x("UPDATE opportunities SET stage='declined', updated=? WHERE id=?", now(), opp)
    kernel.memory.write(kind="decision", title=f"Rejected: {d['title']}", body=note or "Rejected without note.",
                        status="human_decision" if kernel.company.agent(by) is None else "agent_conclusion",
                        author=f"human:{by}" if kernel.company.agent(by) is None else f"agent:{by}",
                        source="decision inbox", ref=did)


def modify(kernel, did: str, by: str, params: dict, note: str = "") -> None:
    """The founder changes the action, then approves that exact modified action."""
    d = _get(kernel, did)
    if kernel.company.agent(by) is not None:
        raise PolicyDenied("agent_cannot_approve", "only a human can modify a decision")
    if not d["action"]:
        raise PolicyDenied("no_action", "this decision carries no action to modify")
    act = Action(**(d["action"] | {"params": d["action"]["params"] | params}))
    kernel.store.x("UPDATE decisions SET action=?, action_hash=? WHERE id=?",
                   json.dumps(act.as_dict()), act.hash(), did)
    kernel.store.audit(by, "decision.modified", decision=did, new_hash=act.hash())
    approve(kernel, did, by, note or "Approved as modified")


def request_analysis(kernel, did: str, by: str, question: str) -> None:
    d = _get(kernel, did)
    kernel.store.x("UPDATE decisions SET status='analysis_requested', note=? WHERE id=?", question, did)
    kernel.store.audit(by, "decision.analysis_requested", decision=did, question=question)
    n = len(d["record"].get("addenda", []))
    kernel.enqueue("cos.additional_analysis", "chief-of-staff", {"decision_id": did, "question": question},
                   f"analysis:{did}:{n}")


def defer(kernel, did: str, by: str, days: float, note: str = "") -> None:
    _get(kernel, did)
    kernel.store.x("UPDATE decisions SET status='deferred', defer_until=?, note=? WHERE id=?",
                   now() + days * 86400, note, did)
    kernel.store.audit(by, "decision.deferred", decision=did, days=days)


def delegate(kernel, did: str, by: str, to: str) -> None:
    d = _get(kernel, did)
    if d["required_authority"] == "founder" or d["action"]:
        raise PolicyDenied("not_delegable", "this decision requires founder authority")
    agent = kernel.company.agent(to)
    if not agent or agent.status != "active":
        raise PolicyDenied("unknown_or_inactive_agent", to)
    kernel.store.x("UPDATE decisions SET status='delegated', delegate_to=? WHERE id=?", to, did)
    kernel.store.audit(by, "decision.delegated", decision=did, to=to)


def inbox(kernel) -> list[dict]:
    kernel.store.x("UPDATE decisions SET status='pending', defer_until=NULL "
                   "WHERE status='deferred' AND defer_until<?", now())
    return kernel.store.q("SELECT * FROM decisions WHERE status IN ('pending','delegated') "
                          "ORDER BY priority, created")
