# Roadmap

A phase closes on evidence. Built functionality alone does not close a phase.

## Phase 1 Foundation: complete

| Criterion | Evidence |
|---|---|
| Technologies researched, control plane selected | docs/research/technology-assessment.md, ADR-001 |
| Organizational configuration | company.yaml, schema validation |
| Authentication and permissions | Token auth, governor. permission_enforcement passes |
| Persistent state and memory | SQLite store, memory with provenance |
| Logging, observability, cost controls | Audit chain, spend ledger. budget_enforcement passes |
| Approval workflows | approval_binds_to_exact_action, decision_inbox_operations pass |

## Phase 2 Minimum viable company: complete on synthetic data, not live

| Criterion | Evidence | State |
|---|---|---|
| Three agents with objectives, tools, budgets, KPIs | AGENTS.md, company.yaml | Met |
| End-to-end workflow | end_to_end_workflow passes | Met, synthetic |
| 21 of 21 scenarios pass | evals/results/latest.json | Met |
| Same workflow on a live model, extraction accuracy at or above 90% on the fixtures | 95%, zero fabrication, second live run 2026-12-07 (EVALUATION.md) | Met |
| Ten real signals processed with the founder judging qualification correct on at least 8 | Needs decisions 1 to 4 | Open |

## Phase 3 Autonomous operations

Entry: Phase 2 open criteria met.

Backlog, in priority order:

1. Live runtime in production with MLflow tracing. The scoring harness exists; the first live run needs a credential.
   Add a Databricks governance solution pattern (gap found by fixture h4).
2. Signal connectors (public RFP and job sources) with source allowlist.
3. Scheduler deployment (cron or a scheduled agent) and push notification for new decisions.
4. Event-driven triggers (inbound email to a triage queue, treated as untrusted).
5. MCP integrations for calendar, mail drafts and documents, each tool registered with a level.
6. Reviewer agent in Governance that can add flags.
7. External anchoring of the audit head hash.
8. Paperclip pilot against a written acceptance test, if decision 5 is approved.
9. Outcome tracking: founder marks approved opportunities won or lost. Feeds rubric tuning.
10. Objective-driven planning by the Chief of Staff (propose work from objective gaps).

Exit: 30 days of scheduled operation, reliability at or above 95%, zero governance violations,
spend within budget, founder time under 30 minutes a week on routine decisions.

## Phase 4 Expansion

Additional agents on evidence, document intelligence demonstrations as reusable assets, Databricks
when a trigger in ADR-007 fires, a second company from the template, and an assessment of offering
the operating model and governance kernel as a consulting product.
