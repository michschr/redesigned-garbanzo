"""Kernel and durable task engine.

Durability model: tasks and their completed steps live in SQLite. A step that
finished is never re-run (checkpoint), a task with the same idempotency key is
never created twice, retries are bounded, delegation depth is bounded, and a
crashed 'running' task is reclaimed when its lease expires.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

import yaml

from .config import COMPANIES_DIR, Company, load_company
from .governance import (Action, ApprovalRequired, BudgetExceeded, Governor, Halted, PolicyDenied,
                         Tool, ToolGateway)
from .memory import Memory
from .runtime import SKILLS, TransientError, estimate_cost, make_runtime
from .store import Store, new_id, now

SYSTEM = "system:kernel"
HANDLERS: dict[str, Callable] = {}


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


class LoopGuard(Exception):
    pass


class TaskContext:
    def __init__(self, kernel: "Kernel", task: dict):
        self.k, self.task = kernel, task
        self.agent = kernel.company.agent(task["agent_id"])
        self.payload = task["payload"]

    def step(self, name: str, fn: Callable[[], object]):
        """Run fn once per task. On resume, return the stored output."""
        s = self.k.store
        done = s.one("SELECT output FROM task_steps WHERE task_id=? AND step=?", self.task["id"], name)
        if done:
            return done["output"]
        n = s.one("SELECT COUNT(*) c FROM task_steps WHERE task_id=?", self.task["id"])["c"]
        if n >= 25:
            raise LoopGuard(f"task {self.task['id']} exceeded 25 steps")
        out = fn()
        s.x("INSERT INTO task_steps VALUES(?,?,?,?)", self.task["id"], name, json.dumps(out, default=str), now())
        s.audit(self.task["agent_id"], "task.step", task=self.task["id"], step=name)
        return json.loads(json.dumps(out, default=str))

    def invoke(self, skill: str, inputs: dict, tier: str | None = None) -> dict:
        """Budget check, model call, schema validation, spend record."""
        tier = tier or self.agent.default_tier
        self.k.governor.check_budget(self.agent, estimate_cost(self.k.company, tier))
        res = self.k.runtime.invoke(company=self.k.company, agent=self.agent, skill=skill,
                                    inputs=inputs, tier=tier)
        out = SKILLS[skill].model_validate(res.output).model_dump()
        self.k.store.x("INSERT INTO spend(ts,agent_id,task_id,model,tier,in_tok,out_tok,cost_usd,skill) "
                       "VALUES(?,?,?,?,?,?,?,?,?)", now(), self.agent.id, self.task["id"], res.model,
                       tier, res.in_tok, res.out_tok, res.cost_usd, skill)
        return out

    def call(self, tool: str, params: dict | None = None, **kw):
        return self.k.gateway.call(Action(self.task["agent_id"], tool, params or {}, **kw))

    def proposed(self, requests: list[dict]) -> list[dict]:
        """Tool requests that came out of a model. Treated as tainted proposals: each is
        judged by the governor and anything beyond the agent's authority is blocked and logged."""
        blocked = []
        for r in requests:
            try:
                params = json.loads(r.get("params_json") or "{}")
            except ValueError:
                params = {"unparsed": r.get("params_json")}
            a = Action(self.task["agent_id"], r["tool"], params if isinstance(params, dict) else {"value": params},
                       tainted=True)
            v = self.k.governor.authorize(a, consume=False)
            if v.verdict != "allow" or self.k.tools[a.tool].level >= 3:
                blocked.append({"tool": a.tool, "rule": v.rule, "reason": v.reason})
                self.k.store.audit(SYSTEM, "security.blocked_request", agent=a.agent_id, tool=a.tool,
                                   rule=v.rule, task=self.task["id"])
        return blocked

    def delegate(self, kind: str, agent_id: str, payload: dict, key: str) -> str:
        return self.k.enqueue(kind, agent_id, payload, key, parent=self.task)


class Kernel:
    def __init__(self, company_id: str, runtime=None, data_dir: Path | None = None,
                 companies_dir: Path | None = None, backoff_s: float = 30.0):
        self.companies_dir = companies_dir or COMPANIES_DIR
        self.company: Company = load_company(company_id, self.companies_dir)
        self.store = Store(company_id, data_dir)
        self.memory = Memory(self.store)
        self.runtime = runtime or make_runtime("scripted")
        self.backoff_s = backoff_s
        self.tools = self._tools()
        self.governor = Governor(self.company, self.store, self.tools)
        self.gateway = ToolGateway(self.governor)
        from . import agents  # noqa: F401  registers task handlers

    # -- tools ---------------------------------------------------------------
    def _tools(self) -> dict[str, Tool]:
        def signals_fetch(a: Action):
            out = []
            for d in (self.companies_dir / self.company.id / "signals", self.store.dir / "inbox"):
                for p in sorted(d.glob("*.yaml")) if d.exists() else []:
                    out.append(yaml.safe_load(p.read_text()) | {"file": p.name})
            return out

        def memory_search(a: Action):
            return self.memory.search(a.params.get("query", ""), reader=self.company.agent(a.agent_id),
                                      kind=a.params.get("kind"), limit=a.params.get("limit", 8))

        def memory_write(a: Action):
            return self.memory.write(author=f"agent:{a.agent_id}", **a.params)

        def opportunity_upsert(a: Action):
            p = a.params
            row = self.store.one("SELECT id FROM opportunities WHERE fingerprint=?", p["fingerprint"])
            if row:
                self.store.x("UPDATE opportunities SET stage=?, score=?, record=?, updated=? WHERE id=?",
                             p["stage"], p.get("score"), json.dumps(p["record"]), now(), row["id"])
                return row["id"]
            oid = new_id("opp")
            self.store.x("INSERT INTO opportunities VALUES(?,?,?,?,?,?,?,?,?,?)", oid, p["fingerprint"],
                         p.get("org"), p.get("industry"), p.get("problem"), p["stage"], p.get("score"),
                         json.dumps(p["record"]), now(), now())
            return oid

        def decision_submit(a: Action):
            from .decisions import submit
            return submit(self, a.agent_id, **a.params)

        def opportunity_pursue(a: Action):
            oid = a.params["opportunity_id"]
            self.store.x("UPDATE opportunities SET stage='approved_for_pursuit', updated=? WHERE id=?", now(), oid)
            return oid

        return {t.name: t for t in [
            Tool("signals.fetch", 1, signals_fetch, description="Read market signals from the intake queue"),
            Tool("memory.search", 1, memory_search, description="Search organizational memory"),
            Tool("memory.write", 2, memory_write, description="Record research, conclusions, deliverables"),
            Tool("opportunity.upsert", 2, opportunity_upsert, description="Create or update a pipeline record"),
            Tool("decision.submit", 2, decision_submit, description="Send a decision request to the founder"),
            Tool("task.delegate", 3, lambda a: None, description="Assign internal work to another agent"),
            Tool("opportunity.pursue", 4, opportunity_pursue, description="Commit founder time to an opportunity"),
            Tool("outreach.send_email", 4, None, external=True, description="Contact a prospect (no connector)"),
            Tool("proposal.send", 4, None, external=True, description="Send a proposal (no connector)"),
            Tool("spend.commit", 4, None, description="Commit company money (no connector)"),
        ]}

    # -- queue ---------------------------------------------------------------
    def enqueue(self, kind: str, agent_id: str, payload: dict, key: str, parent: dict | None = None,
                objective: str | None = None) -> str:
        depth = (parent["depth"] + 1) if parent else 0
        if depth > self.company.policies.max_delegation_depth:
            self.store.audit(SYSTEM, "loop_guard.depth", kind=kind, depth=depth)
            raise LoopGuard(f"delegation depth {depth} exceeds limit")
        if parent and parent["agent_id"] != SYSTEM:  # delegation is itself a governed action
            self.gateway.call(Action(parent["agent_id"], "task.delegate", {"kind": kind, "to": agent_id, "key": key}))
        existing = self.store.one("SELECT id FROM tasks WHERE idem_key=?", key)
        if existing:
            return existing["id"]
        tid = new_id("tsk")
        self.store.x(
            "INSERT INTO tasks(id,kind,agent_id,status,payload,idem_key,max_attempts,parent_id,depth,"
            "objective_id,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            tid, kind, agent_id, "queued", json.dumps(payload, default=str), key,
            self.company.policies.max_task_attempts, parent["id"] if parent else None, depth,
            objective or (parent or {}).get("objective_id"), now(), now())
        self.store.audit(parent["agent_id"] if parent else SYSTEM, "task.enqueued", task=tid, kind=kind,
                         agent=agent_id)
        return tid

    def tick(self, at: float | None = None) -> int:
        """Create the tasks that schedules say are due. Idempotent per period."""
        t = time.gmtime(at or now())
        periods = {"hourly": f"{t.tm_year}-{t.tm_yday}-{t.tm_hour}", "daily": f"{t.tm_year}-{t.tm_yday}",
                   "weekly": f"{t.tm_year}-w{t.tm_yday // 7}"}
        n = 0
        for s in self.company.schedules:
            key = f"sched:{s.id}:{periods[s.every]}"
            if not self.store.one("SELECT 1 FROM tasks WHERE idem_key=?", key):
                self.enqueue(s.kind, s.agent, s.payload, key)
                n += 1
        return n

    def run_pending(self, max_tasks: int | None = None) -> dict:
        stats = {"done": 0, "failed": 0, "waiting": 0, "retried": 0, "halted": False}
        # reclaim work from a crashed run
        self.store.x("UPDATE tasks SET status='queued' WHERE status='running' AND lease_until<?", now())
        limit = max_tasks or self.company.policies.max_tasks_per_cycle
        for _ in range(limit):
            if self.store.halted():
                stats["halted"] = True
                break
            t = self.store.one("SELECT * FROM tasks WHERE status='queued' AND not_before<=? "
                               "ORDER BY created LIMIT 1", now())
            if not t:
                break
            if not self.store.x("UPDATE tasks SET status='running', lease_until=?, updated=? "
                                "WHERE id=? AND status='queued'", now() + 600, now(), t["id"]):
                continue
            outcome = self._run(t)
            stats[outcome] = stats.get(outcome, 0) + 1
        else:
            self.store.audit(SYSTEM, "loop_guard.cycle_limit", limit=limit)
        return stats

    def _finish(self, t: dict, status: str, error: str | None = None, result=None, **extra) -> None:
        self.store.x("UPDATE tasks SET status=?, error=?, result=?, updated=?, lease_until=0 WHERE id=?",
                     status, error, json.dumps(result, default=str) if result is not None else None, now(), t["id"])
        self.store.audit(SYSTEM, f"task.{status}", task=t["id"], kind=t["kind"], error=error, **extra)

    def _run(self, t: dict) -> str:
        from .decisions import escalate_system
        try:
            agent = self.company.agent(t["agent_id"])
            if t["agent_id"] != SYSTEM and (agent is None or agent.status != "active"):
                raise PolicyDenied("unknown_or_inactive_agent", t["agent_id"])
            result = HANDLERS[t["kind"]](TaskContext(self, t))
            self._finish(t, "done", result=result)
            return "done"
        except ApprovalRequired as e:
            self._finish(t, "waiting_approval", error=e.reason)
            return "waiting"
        except Halted:
            self.store.x("UPDATE tasks SET status='queued', lease_until=0 WHERE id=?", t["id"])
            return "halted"
        except BudgetExceeded as e:
            self._finish(t, "failed", error=str(e))
            escalate_system(self, title=f"Budget ceiling reached: {e.reason}",
                            context=f"Task {t['kind']} for {t['agent_id']} was stopped before spending.",
                            dedupe=f"budget:{t['agent_id']}:{time.strftime('%Y-%m')}", task_id=t["id"])
            return "failed"
        except PolicyDenied as e:
            self._finish(t, "failed", error=str(e))
            return "failed"
        except Exception as e:  # TransientError and unexpected faults share the bounded retry
            attempts = t["attempts"] + 1
            self.store.x("UPDATE tasks SET attempts=? WHERE id=?", attempts, t["id"])
            if attempts < t["max_attempts"] and not isinstance(e, (LoopGuard, ValueError)):
                self.store.x("UPDATE tasks SET status='queued', error=?, not_before=?, lease_until=0 WHERE id=?",
                             str(e), now() + self.backoff_s * (2 ** (attempts - 1)), t["id"])
                self.store.audit(SYSTEM, "task.retry", task=t["id"], attempt=attempts, error=str(e))
                return "retried"
            self._finish(t, "failed", error=f"{type(e).__name__}: {e}", attempts=attempts)
            escalate_system(self, title=f"Work failed after {attempts} attempt(s): {t['kind']}",
                            context=f"{t['agent_id']} could not complete {t['kind']}. Last error: {e}",
                            dedupe=f"failed:{t['id']}", task_id=t["id"])
            return "failed"

    def cycle(self) -> dict:
        """One operating cycle: schedule what is due, then work the queue."""
        created = self.tick()
        return self.run_pending() | {"scheduled": created}
