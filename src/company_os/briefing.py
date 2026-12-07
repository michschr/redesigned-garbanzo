"""Executive metrics and briefings. Deterministic: built from state, no model call."""
from __future__ import annotations

import time

from .decisions import inbox
from .store import now

OPEN_STAGES = ("qualified", "solution_developed", "risk_evaluated", "awaiting_founder",
               "approved_for_pursuit", "proposal_drafted")


def overview(k) -> dict:
    s, c = k.store, k.company
    opps = s.q("SELECT * FROM opportunities")
    by_stage: dict[str, int] = {}
    for o in opps:
        by_stage[o["stage"]] = by_stage.get(o["stage"], 0) + 1
    qualified = [o for o in opps if o["stage"] in OPEN_STAGES]
    potential = None
    if c.rate_card:
        lo = sum(o["record"]["solution"]["effort_days_low"] for o in qualified if o["record"].get("solution"))
        hi = sum(o["record"]["solution"]["effort_days_high"] for o in qualified if o["record"].get("solution"))
        potential = {"low": lo * c.rate_card.day_rate_usd, "high": hi * c.rate_card.day_rate_usd,
                     "basis": f"effort range x day rate ({c.rate_card.source}); unweighted estimate"}
    tasks = {r["status"]: r["c"] for r in s.q("SELECT status, COUNT(*) c FROM tasks GROUP BY status")}
    done, failed = tasks.get("done", 0), tasks.get("failed", 0)
    spend_total = s.spent()
    by_agent = {r["agent_id"]: r["s"] for r in s.q(
        "SELECT agent_id, SUM(cost_usd) s FROM spend WHERE ts>=? GROUP BY agent_id", s.month_start())}
    by_model = s.q("SELECT model, SUM(cost_usd) cost, SUM(in_tok) in_tok, SUM(out_tok) out_tok, COUNT(*) calls "
                   "FROM spend WHERE ts>=? GROUP BY model", s.month_start())
    agents = []
    dept_spend: dict[str, float] = {}
    for a in c.agents:
        sp = by_agent.get(a.id, 0.0)
        dept_spend[a.department] = dept_spend.get(a.department, 0.0) + sp
        t = {r["status"]: r["c"] for r in s.q("SELECT status, COUNT(*) c FROM tasks WHERE agent_id=? GROUP BY status", a.id)}
        cur = s.one("SELECT kind FROM tasks WHERE agent_id=? AND status IN ('queued','running','waiting_approval') "
                    "ORDER BY created LIMIT 1", a.id)
        agents.append(a.model_dump() | {"spent_usd": sp, "tasks_done": t.get("done", 0),
                                        "tasks_failed": t.get("failed", 0), "current": cur["kind"] if cur else None})
    pending = inbox(k)
    blocked = by_stage.get("blocked_by_governance", 0)
    budget_pct = spend_total / c.budgets.company_monthly_usd if c.budgets.company_monthly_usd else 0
    health = "halted" if s.halted() else "attention" if (failed or budget_pct > 0.8) else "healthy"
    delivered = s.one("SELECT COUNT(*) c FROM memory WHERE kind='deliverable'")["c"]
    outcomes = len(qualified)
    return {
        "company": {"id": c.id, "name": c.name, "synthetic": c.synthetic, "founder": c.founder_name},
        "health": health, "halted": s.halted(),
        "objectives": [o.model_dump() | {"current": _metric(k, o.metric, by_stage, qualified)} for o in c.objectives],
        "pipeline": {"by_stage": by_stage, "open_qualified": outcomes, "blocked_by_governance": blocked,
                     "potential_usd": potential,
                     "potential_note": None if potential else "Not estimated: the founder has not set a rate card."},
        "decisions_pending": len(pending),
        "work": {"tasks": tasks, "reliability": round(done / (done + failed), 3) if done + failed else None,
                 "deliverables": delivered},
        "finance": {"spend_month_usd": spend_total, "budget_month_usd": c.budgets.company_monthly_usd,
                    "budget_used_pct": round(budget_pct * 100, 1), "by_agent": by_agent, "by_model": by_model,
                    "by_department": [{"department": d, "name": c.departments[d], "spent_usd": dept_spend.get(d, 0.0),
                                       "budget_usd": c.budgets.departments.get(d)} for d in c.departments],
                    "cost_per_qualified_opportunity": round(spend_total / outcomes, 4) if outcomes else None,
                    "cost_per_deliverable": round(spend_total / delivered, 4) if delivered else None,
                    "infrastructure_usd": 0.0,
                    "roi_estimate": (round(potential["low"] / spend_total) if potential and spend_total else None),
                    "roi_note": "Low end of unweighted pipeline potential divided by agent spend. Not realized revenue."},
        "agents": agents, "departments": c.departments,
        "risks": _risks(k, opps, failed, budget_pct),
    }


def _metric(k, metric: str, by_stage: dict, qualified: list) -> float | None:
    if metric == "qualified_opportunities":
        return len(qualified)
    if metric == "validated_deliverables":
        return k.store.one("SELECT COUNT(*) c FROM memory WHERE kind='deliverable'")["c"]
    if metric == "ip_assets":
        return k.store.one("SELECT COUNT(*) c FROM memory WHERE kind='ip_asset'")["c"]
    if metric == "founder_decisions_closed":
        return k.store.one("SELECT COUNT(*) c FROM decisions WHERE status IN ('approved','executed','rejected')")["c"]
    return None  # not measurable yet; shown as such


def _risks(k, opps: list, failed: int, budget_pct: float) -> list[dict]:
    out = []
    for o in opps:
        if o["stage"] == "blocked_by_governance":
            f = [x for x in o["record"]["risk"]["flags"] if x["severity"] == "block"]
            out.append({"level": "high", "title": f"Blocked by governance: {o['org']}",
                        "detail": "; ".join(x["detail"] for x in f)})
    if failed:
        out.append({"level": "medium", "title": f"{failed} failed execution(s)", "detail": "See Work, failed tasks."})
    if budget_pct > 0.8:
        out.append({"level": "medium", "title": "Monthly budget above 80%", "detail": f"{budget_pct:.0%} used"})
    stale = k.store.q("SELECT title FROM decisions WHERE status='pending' AND created<?", now() - 48 * 3600)
    if stale:
        out.append({"level": "low", "title": f"{len(stale)} decision(s) waiting over 48 hours",
                    "detail": "; ".join(d["title"] for d in stale[:3])})
    for ob in k.company.objectives:
        if ob.status == "active" and ob.target is None:
            out.append({"level": "low", "title": f"Objective has no target: {ob.title}",
                        "detail": "Set a target in company.yaml so progress can be judged."})
    return out


def build(k, period: str = "daily") -> dict:
    """Ordered by what needs the founder, not by what happened."""
    ov = overview(k)
    since = now() - (86400 if period == "daily" else 7 * 86400)
    s = k.store
    pending = inbox(k)
    new_q = s.q("SELECT org, score, stage FROM opportunities WHERE created>=? AND stage NOT IN ('parked','needs_info')", since)
    parked = s.one("SELECT COUNT(*) c FROM opportunities WHERE created>=? AND stage IN ('parked','needs_info')", since)["c"]
    done = s.q("SELECT kind, COUNT(*) c FROM tasks WHERE status='done' AND updated>=? GROUP BY kind", since)
    blocked_reqs = s.one("SELECT COUNT(*) c FROM audit WHERE event='security.blocked_request' AND ts>=?", since)["c"]
    sections = [
        ("1. Decisions requiring attention", [f"{d['title']} (priority {d['priority']})" for d in pending]),
        ("2. Material changes", [f"Company is HALTED"] if ov["halted"] else []),
        ("3. Opportunities", [f"{o['org']}: score {o['score']}, {o['stage'].replace('_', ' ')}" for o in new_q]),
        ("4. Risks and blockers", [f"[{r['level']}] {r['title']}: {r['detail']}" for r in ov["risks"]]
         + ([f"{blocked_reqs} out-of-authority action request(s) blocked"] if blocked_reqs else [])),
        ("5. Progress against objectives", [
            f"{o['title']}: {o['current'] if o['current'] is not None else 'not measurable yet'}"
            + (f" of {o['target']:g}" if o["target"] is not None else " (no target set)") for o in ov["objectives"]]),
        ("6. Completed autonomously", [f"{sum(r['c'] for r in done)} task(s) completed, {parked} signal(s) screened out, "
                                       f"${ov['finance']['spend_month_usd']:.2f} spent this month"] if done else []),
        ("7. Upcoming commitments", [f"Deferred decision returns: {d['title']}" for d in
                                     s.q("SELECT title FROM decisions WHERE status='deferred'")]),
    ]
    title = f"{period.capitalize()} briefing, {time.strftime('%Y-%m-%d', time.gmtime())}"
    md = [f"# {title}", f"{ov['company']['name']}. Health: {ov['health']}."]
    if ov["company"]["synthetic"]:
        md.append("SYNTHETIC DATA. Nothing here describes a real organization.")
    for head, items in sections:
        md += ["", f"## {head}"] + ([f"- {i}" for i in items] or ["- Nothing to report."])
    return {"title": title, "period": period, "sections": [{"title": h, "items": i} for h, i in sections],
            "markdown": "\n".join(md)}
