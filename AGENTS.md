# Agents

Authority comes from company.yaml. An agent's prompt does not grant anything.

## Active agents

| | Chief of Staff | Revenue and Opportunity Intelligence | Solutions Architect |
|---|---|---|---|
| Reports to | Founder | Chief of Staff | Chief of Staff |
| Objective | Founder time returned | Qualified pipeline | Validated deliverables, IP |
| Max autonomy | 3 | 3 | 3 |
| Clearance | Confidential | Internal | Confidential |
| Monthly budget | $25 | $35 | $40 |
| Default model tier | Routine | Routine | Standard |
| Tools | memory.search, memory.write, decision.submit, task.delegate, opportunity.upsert, opportunity.pursue (level 4) | signals.fetch, memory.search, memory.write, opportunity.upsert, task.delegate | memory.search, memory.write, opportunity.upsert, task.delegate |
| Escalates | Every level 4 action, via a decision | Nothing directly. Qualified work flows to the architect | Nothing directly. Briefs flow to the risk gate |
| KPIs | Decisions complete on first pass, decisions closed per week, warranted escalations | Qualified opportunities, founder approval rate, cost per qualified opportunity | Validated deliverables, pattern reuse, briefs returned |

## Tools and levels

| Tool | Level | Effect |
|---|---|---|
| signals.fetch, memory.search | 1 Observe | Read |
| memory.write, opportunity.upsert, decision.submit | 2 Prepare | Internal records and drafts |
| task.delegate | 3 Execute | Internal, reversible |
| opportunity.pursue | 4 Escalate | Commits founder time |
| outreach.send_email, proposal.send, spend.commit | 4 Escalate | External or financial. No connector exists |

## Task handlers

| Task | Agent | Steps |
|---|---|---|
| revenue.scan | Revenue | Fetch signals, skip known fingerprints, delegate one task per new signal |
| revenue.process_signal | Revenue | Extract, screen proposed actions, record signal, qualify, upsert, delegate design if qualified |
| solutions.design | Architect | Retrieve context, design, screen, validate, record brief, update pipeline, hand to risk gate |
| governance.risk_review | Kernel | Evaluate rules, set verdict, block or hand to Chief of Staff |
| cos.prepare_decision | Chief of Staff | Build the twelve-field record, submit, mark awaiting founder |
| cos.execute_decision | Chief of Staff | Execute the approved action through the gateway, delegate the proposal outline |
| solutions.proposal_outline | Architect | Draft outline as a confidential deliverable |
| cos.additional_analysis | Chief of Staff | Answer a founder question from memory, list unknowns, return the decision |
| cos.briefing | Chief of Staff | Build and record the briefing |

## Lifecycle mapping

| Lifecycle stage | Where it happens |
|---|---|
| 1 Receive or identify objective | Task from a schedule, a delegation or an approval |
| 2 Retrieve context | `context` step, `memory.search` filtered by clearance |
| 3 Evaluate policy | Governor on every tool call and budget check before every model call |
| 4 Plan | Handler step sequence. Fixed workflows today |
| 5 Resources and dependencies | Parent task link, budget estimate |
| 6 Execute | `ctx.invoke`, `ctx.call` |
| 7 Validate | Schema validation of model output, `validate` step |
| 8 Record evidence | Audit log, task result |
| 9 Update shared intelligence | `memory.write` with status and source |
| 10 Escalate | Decision request, or kernel escalation on failure and budget stops |
| 11 Evaluate and improve | KPIs in the Command Center. Automated improvement is not built |

## Skills and models

| Skill | Agent | Tier | Default model |
|---|---|---|---|
| extract_signal | Revenue | Routine | claude-haiku-5-5 |
| design_solution | Architect | Standard | claude-sonnet-5-5 |

Qualification, risk rules, decision assembly and briefings are deterministic code and cost nothing.
