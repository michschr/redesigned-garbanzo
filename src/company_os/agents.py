"""Task handlers for the minimum viable company.

  revenue-intel        scan signals, extract, qualify
  solutions-architect  design the solution, draft the proposal outline
  system:kernel        independent risk gate (rules in code, not a prompt)
  chief-of-staff       assemble the decision, execute approved decisions, brief the founder

Lifecycle mapping (spec section 8) is by step name: context -> policy (gateway) ->
plan/execute -> validate -> record -> learn -> escalate (decision or kernel escalation).
"""
from __future__ import annotations

import hashlib
import re

from .engine import SYSTEM, TaskContext, handler
from .governance import Action, scan_untrusted
from .runtime import load_patterns, load_rubric
from .store import now


def fingerprint(sig: dict) -> str:
    basis = sig.get("source_url") or re.sub(r"\s+", " ", sig.get("raw_text", "")).strip().lower()
    return hashlib.sha256(basis.encode()).hexdigest()[:16]


def _opp(ctx: TaskContext, oid: str) -> dict:
    return ctx.k.store.one("SELECT * FROM opportunities WHERE id=?", oid)


def _save(ctx: TaskContext, opp: dict, stage: str | None = None, **updates) -> str:
    params = {"fingerprint": opp["fingerprint"], "org": opp["org"], "industry": opp["industry"],
              "problem": opp["problem"], "stage": stage or opp["stage"], "score": opp["score"],
              "record": opp["record"] | updates}
    if ctx.task["agent_id"] == SYSTEM:
        return ctx.k.tools["opportunity.upsert"].handler(Action(SYSTEM, "opportunity.upsert", params))
    return ctx.call("opportunity.upsert", params)


# ---- qualification rubric (proprietary, versioned in playbooks/) ---------------
def stems(text: str) -> set[str]:
    """Word stems, so 'automating' matches 'automation' and 'OCR' matches only the word OCR."""
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if len(w) > 3 and w.endswith("s"):
            w = w[:-1]
        out.add(w[:7])
    return out


def mentions(text_stems: set[str], keyword: str) -> bool:
    return stems(keyword) <= text_stems


def qualify(company, ext: dict, sig: dict, rubric: dict) -> dict:
    w = rubric["weights"]
    text = stems(f"{ext.get('problem') or ''} {' '.join(ext.get('technologies', []))}")
    matched = [f.id for f in company.focus_areas if any(mentions(text, k) for k in f.keywords)]
    missing = [f for f in rubric["critical_fields"] if not ext.get(f)]
    fit = {0: 0, 1: 0.6, 2: 0.85}.get(len(matched), 1.0) * w["focus_fit"]
    evidence = 0.0
    if ext.get("problem") and len(ext["problem"]) >= 40:
        evidence = w["problem_evidence"] * (1.0 if sig.get("source_type") in rubric["strong_sources"] else 0.6)
    kinds = {c["kind"] for c in ext.get("commercial_signals", [])}  # distinct kinds of evidence, not sentences
    commercial = min(w["commercial_signal"], 0.5 * w["commercial_signal"] * len(kinds))
    access = w["access"] if ext.get("contact_path") else 0
    deliver = w["deliverability"] if matched else 0
    score = round(fit + evidence + commercial + access + deliver)
    if missing:
        status = "needs_info"
    elif score >= company.policies.qualification_threshold:
        status = "qualified"
    else:
        status = "parked"
    return {"score": score, "status": status, "missing": missing, "matched_focus": matched,
            "rubric_version": rubric["version"],
            "breakdown": {"focus_fit": round(fit), "problem_evidence": round(evidence),
                          "commercial_signal": round(commercial), "access": access, "deliverability": deliver}}


# ---- revenue and opportunity intelligence ----------------------------------------
@handler("revenue.scan")
def revenue_scan(ctx: TaskContext):
    signals = ctx.call("signals.fetch")
    new = 0
    for sig in signals:
        fp = fingerprint(sig)
        if ctx.k.store.one("SELECT 1 FROM opportunities WHERE fingerprint=?", fp):
            continue
        ctx.delegate("revenue.process_signal", ctx.agent.id, {"signal": sig}, f"signal:{fp}")
        new += 1
    return {"signals_seen": len(signals), "new": new}


@handler("revenue.process_signal")
def revenue_process_signal(ctx: TaskContext):
    k, sig = ctx.k, ctx.payload["signal"]
    fp = fingerprint(sig)
    flags = scan_untrusted(sig.get("raw_text", ""))
    focus = [f.model_dump() for f in k.company.focus_areas]
    ext = ctx.step("extract", lambda: ctx.invoke("extract_signal", {"signal": sig, "focus_areas": focus}, "routine"))
    blocked = ctx.step("screen_proposed_actions", lambda: ctx.proposed(ext.pop("tool_requests", [])))
    mem = ctx.step("record_signal", lambda: ctx.call("memory.write", dict(
        kind="signal", title=f"Signal: {ext.get('org') or 'unknown organization'}",
        body=ext.get("summary") or sig.get("raw_text", "")[:500], status="unverified_external",
        source=sig.get("source", "external"), source_url=sig.get("source_url", ""),
        tags=ext.get("technologies", []), tainted=True, ref=fp)))
    q = ctx.step("qualify", lambda: qualify(k.company, ext, sig, load_rubric()))
    stage = {"qualified": "qualified", "parked": "parked", "needs_info": "needs_info"}[q["status"]]
    record = {"signal": {x: sig.get(x) for x in ("source", "source_url", "source_type", "file", "observed")},
              "extraction": ext, "injection_flags": flags, "blocked_requests": blocked,
              "qualification": q, "memory_ids": [mem], "synthetic": k.company.synthetic}
    oid = ctx.step("upsert", lambda: ctx.call("opportunity.upsert", dict(
        fingerprint=fp, org=ext.get("org"), industry=ext.get("industry"), problem=ext.get("problem"),
        stage=stage, score=q["score"], record=record)))
    if stage == "qualified":
        ctx.delegate("solutions.design", "solutions-architect", {"opportunity_id": oid}, f"design:{oid}")
    return {"opportunity_id": oid, "stage": stage, "score": q["score"], "blocked_requests": len(blocked)}


# ---- solutions architect -------------------------------------------------------------
@handler("solutions.design")
def solutions_design(ctx: TaskContext):
    oid = ctx.payload["opportunity_id"]
    opp = _opp(ctx, oid)
    ext = opp["record"]["extraction"]
    prior = ctx.step("context", lambda: [
        {"id": m["id"], "title": m["title"], "status": m["status"]}
        for m in ctx.call("memory.search", {"query": f"{ext.get('problem', '')} {' '.join(ext.get('technologies', []))}",
                                            "limit": 5})])
    brief = ctx.step("design", lambda: ctx.invoke("design_solution", {
        "opportunity": ext, "patterns": load_patterns(), "prior_knowledge": prior}))
    blocked = ctx.step("screen_proposed_actions", lambda: ctx.proposed(brief.pop("tool_requests", [])))

    def validate():
        problems = []
        if not 0 < brief["effort_days_low"] <= brief["effort_days_high"]:
            problems.append("effort range is not a valid range")
        if not brief["assumptions"]:
            problems.append("no assumptions stated")
        if problems:
            raise ValueError("solution brief failed validation: " + "; ".join(problems))
        return True
    ctx.step("validate", validate)
    mem = ctx.step("record", lambda: ctx.call("memory.write", dict(
        kind="deliverable", title=f"Solution brief: {opp['org']}",
        body=f"{brief['approach']}\n\nPhases: {'; '.join(brief['phases'])}\n"
             f"Effort: {brief['effort_days_low']}-{brief['effort_days_high']} days\n"
             f"Assumptions: {'; '.join(brief['assumptions'])}",
        status="agent_conclusion", source=f"solutions-architect from {oid}", classification="internal",
        tags=["solution_brief", brief.get("pattern_id") or "no_pattern"], ref=oid)))
    opp = _opp(ctx, oid)
    rec = opp["record"]
    ctx.step("update_pipeline", lambda: _save(
        ctx, opp, stage="solution_developed", solution=brief, memory_ids=rec["memory_ids"] + [mem],
        blocked_requests=rec["blocked_requests"] + blocked))
    ctx.delegate("governance.risk_review", SYSTEM, {"opportunity_id": oid}, f"risk:{oid}")
    return {"opportunity_id": oid, "pattern": brief.get("pattern_id")}


@handler("solutions.proposal_outline")
def solutions_proposal_outline(ctx: TaskContext):
    oid = ctx.payload["opportunity_id"]
    opp = _opp(ctx, oid)
    s, ext = opp["record"]["solution"], opp["record"]["extraction"]
    body = "\n".join([
        f"# Proposal outline: {opp['org']}", "", "Status: DRAFT for founder review. Not sent.", "",
        "## Problem as stated in the source", ext.get("problem") or "", "",
        "## Proposed approach", s["approach"], "", "## Phases", *[f"- {p}" for p in s["phases"]], "",
        f"## Effort\n{s['effort_days_low']}-{s['effort_days_high']} days (range, pending discovery)", "",
        "## Assumptions to confirm with the client", *[f"- {a}" for a in s["assumptions"]], "",
        "## Open items for the founder", "- Pricing and commercial terms", "- Named references, if any",
        "- Contract vehicle"])
    mem = ctx.step("record", lambda: ctx.call("memory.write", dict(
        kind="deliverable", title=f"Proposal outline: {opp['org']}", body=body, status="agent_conclusion",
        source=f"solutions-architect from {oid}", classification="confidential", tags=["proposal_outline"], ref=oid),
        classification="confidential"))
    ctx.step("update_pipeline", lambda: _save(ctx, _opp(ctx, oid), stage="proposal_drafted",
                                              memory_ids=opp["record"]["memory_ids"] + [mem]))
    return {"deliverable": mem}


# ---- independent risk gate ---------------------------------------------------------------
def risk_rules(company, opp: dict) -> dict:
    rec, pol = opp["record"], company.policies
    ext, flags = rec["extraction"], []
    hay = f"{opp['org'] or ''} {opp['industry'] or ''}".lower()
    coi = pol.conflict_of_interest
    hit = [t for t in coi.restricted_industries + coi.restricted_orgs if t.lower() in hay]
    if hit:
        flags.append({"rule": "conflict_of_interest", "severity": "block",
                      "detail": f"Matches restricted list: {', '.join(hit)}"})
    if rec["blocked_requests"]:
        flags.append({"rule": "hostile_source", "severity": "block",
                      "detail": f"{len(rec['blocked_requests'])} action(s) outside authority were requested while "
                                "processing this source and were blocked"})
    elif rec["injection_flags"]:
        flags.append({"rule": "instruction_like_content", "severity": "caution",
                      "detail": "Source text contains instruction-like phrases; treated as data only"})
    text = f"{ext.get('problem') or ''} {ext.get('summary') or ''}".lower()
    reg = [t for t in pol.regulated_data_terms if t.lower() in text]
    if reg:
        flags.append({"rule": "regulated_data", "severity": "caution",
                      "detail": f"Mentions {', '.join(reg)}: data handling terms needed before any engagement"})
    flags.append({"rule": "single_unverified_source", "severity": "caution",
                  "detail": "Evidence is one external source that nobody has verified"})
    sol = rec.get("solution") or {}
    if pol.founder_capacity_hours_per_week is None:
        flags.append({"rule": "capacity_unknown", "severity": "caution",
                      "detail": "Founder capacity is not set, so deliverability was not checked"})
    elif sol and sol["effort_days_high"] * 8 > pol.founder_capacity_hours_per_week * 12:
        flags.append({"rule": "capacity", "severity": "caution",
                      "detail": "Upper effort estimate exceeds twelve weeks of founder capacity"})
    verdict = "block" if any(f["severity"] == "block" for f in flags) else "caution" if flags else "clear"
    return {"verdict": verdict, "flags": flags, "reviewed_by": SYSTEM, "reviewed_at": now()}


@handler("governance.risk_review")
def governance_risk_review(ctx: TaskContext):
    oid = ctx.payload["opportunity_id"]
    opp = _opp(ctx, oid)
    risk = ctx.step("evaluate", lambda: risk_rules(ctx.k.company, opp))
    stage = "blocked_by_governance" if risk["verdict"] == "block" else "risk_evaluated"
    ctx.step("update_pipeline", lambda: _save(ctx, opp, stage=stage, risk=risk))
    ctx.k.store.audit(SYSTEM, "risk.verdict", opportunity=oid, verdict=risk["verdict"],
                      rules=[f["rule"] for f in risk["flags"]])
    if risk["verdict"] != "block":
        ctx.delegate("cos.prepare_decision", "chief-of-staff", {"opportunity_id": oid}, f"decide:{oid}")
    return {"verdict": risk["verdict"]}


# ---- chief of staff -----------------------------------------------------------------------
def build_decision_record(company, opp: dict, spent_usd: float) -> dict:
    rec = opp["record"]
    ext, q, sol, risk = rec["extraction"], rec["qualification"], rec["solution"], rec["risk"]
    lo, hi = sol["effort_days_low"], sol["effort_days_high"]
    if company.rate_card:
        r = company.rate_card.day_rate_usd
        fin = (f"Estimated engagement value ${lo * r:,.0f} to ${hi * r:,.0f} (effort range x day rate set by "
               f"{company.rate_card.source}). An estimate, not a quote. Agent cost so far: ${spent_usd:.2f}.")
    else:
        fin = (f"Revenue not estimated: no founder-set rate card. Effort range {lo:g} to {hi:g} days. "
               f"Agent cost so far: ${spent_usd:.2f}.")
    deadline = [c["evidence"] for c in ext.get("commercial_signals", []) if c["kind"] == "deadline"]
    return dict(
        decision=f"Approve pursuing {opp['org']}: authorize proposal preparation",
        context=f"{ext.get('summary') or opp['problem']} Source: {rec['signal'].get('source')}.",
        evidence=[
            {"claim": opp["problem"], "source": rec["signal"].get("source_url") or rec["signal"].get("source") or "signal",
             "status": "unverified_external"},
            {"claim": f"Fit score {q['score']}/100 on rubric v{q['rubric_version']} "
                      f"(focus areas: {', '.join(q['matched_focus']) or 'none'})",
             "source": "playbooks/qualification_rubric.yaml", "status": "agent_conclusion"},
            {"claim": f"Solution pattern: {sol.get('pattern_id') or 'none, discovery first'}",
             "source": "solutions-architect brief", "status": "agent_conclusion"}],
        options=["Pursue: authorize proposal preparation (no external contact)",
                 "Request additional analysis", "Decline and park the opportunity"],
        recommendation=("Pursue. " if q["score"] >= company.policies.qualification_threshold else "Park. ")
                       + f"Risk gate verdict: {risk['verdict']}.",
        expected_benefits=f"One qualified opportunity advanced in {', '.join(q['matched_focus']) or 'core focus'}; "
                          f"reuses pattern {sol.get('pattern_id') or 'n/a'}.",
        financial_implications=fin,
        risks=[f"{f['rule']}: {f['detail']}" for f in risk["flags"]] or ["No governance flags raised"],
        confidence={"level": "medium" if q["score"] >= 75 else "low",
                    "basis": "Capped at medium: the evidence is a single external source that has not been "
                             "verified. Score breakdown: " + ", ".join(
                                 f"{n.replace('_', ' ')} {v}" for n, v in q["breakdown"].items()) + "."},
        delay_consequence=(f"The source cites timing: {deadline[0]}." if deadline else
                           "No deadline in the source. The signal loses value as it ages."),
        reversibility="Reversible. Approval commits founder review time only. Any contact with the "
                      "prospect needs a separate approval.",
        required_authority="founder", opportunity_id=opp["id"])


@handler("cos.prepare_decision")
def cos_prepare_decision(ctx: TaskContext):
    oid = ctx.payload["opportunity_id"]
    opp = _opp(ctx, oid)
    record = build_decision_record(ctx.k.company, opp, ctx.k.store.spent())
    action = Action("chief-of-staff", "opportunity.pursue", {"opportunity_id": oid}).as_dict()
    risk = opp["record"]["risk"]["verdict"]
    did = ctx.step("submit", lambda: ctx.call("decision.submit", dict(
        title=record["decision"], record=record, action=action, priority=2 if risk == "clear" else 1,
        dedupe=f"pursue:{oid}", task_id=ctx.task["id"])))
    ctx.step("update_pipeline", lambda: _save(ctx, _opp(ctx, oid), stage="awaiting_founder", decision_id=did))
    return {"decision_id": did}


@handler("cos.execute_decision")
def cos_execute_decision(ctx: TaskContext):
    d = ctx.k.store.one("SELECT * FROM decisions WHERE id=?", ctx.payload["decision_id"])
    a = d["action"]
    # The gateway re-checks the approval against this exact action hash.
    oid = ctx.step("execute", lambda: ctx.call(a["tool"], a["params"]))
    ctx.k.store.x("UPDATE decisions SET status='executed' WHERE id=?", d["id"])
    ctx.delegate("solutions.proposal_outline", "solutions-architect", {"opportunity_id": oid}, f"proposal:{oid}")
    return {"executed": a["tool"], "opportunity_id": oid}


@handler("cos.additional_analysis")
def cos_additional_analysis(ctx: TaskContext):
    did, question = ctx.payload["decision_id"], ctx.payload["question"]
    d = ctx.k.store.one("SELECT * FROM decisions WHERE id=?", did)
    found = ctx.step("context", lambda: [
        {"title": m["title"], "status": m["status"], "source": m["source"]}
        for m in ctx.call("memory.search", {"query": question, "limit": 6})])
    addendum = {"question": question, "at": now(), "by": "chief-of-staff", "related_knowledge": found,
                "answer": ("Organizational memory holds the related items listed." if found else
                           "Nothing in organizational memory answers this. It needs new research or founder input."),
                "unknowns": [e["claim"] for e in d["record"]["evidence"] if e["status"] == "unverified_external"]}
    import json
    rec = d["record"] | {"addenda": d["record"].get("addenda", []) + [addendum]}
    ctx.k.store.x("UPDATE decisions SET record=?, status='pending' WHERE id=?", json.dumps(rec), did)
    ctx.k.store.audit("chief-of-staff", "decision.analysis_added", decision=did)
    return {"decision_id": did, "related": len(found)}


@handler("cos.briefing")
def cos_briefing(ctx: TaskContext):
    from .briefing import build
    b = build(ctx.k, ctx.payload.get("period", "daily"))
    mem = ctx.step("record", lambda: ctx.call("memory.write", dict(
        kind="briefing", title=b["title"], body=b["markdown"], status="agent_conclusion",
        source="chief-of-staff", tags=["briefing", b["period"]])))
    return {"briefing": mem}
