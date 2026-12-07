# Architecture decision records

## ADR-001 Control plane: own a thin governance kernel, pilot Paperclip behind it

Status: accepted for Phases 1 and 2. Pilot needs founder approval.

Context. Paperclip (MIT, 120k stars, release v2026.1202.0) is the only product assessed that ships
org chart, goals, budgets, approvals, heartbeats and multi-company together. Its 2026 record shows
12 security advisories, 5 critical, including unauthenticated remote code execution
(CVE-2026-41679), two cross-tenant agent credential flaws and an agent-key-to-host-command flaw
(CVE-2026-41208). Each of its last five releases has breaking changes. Organizational memory is on
its roadmap. Its budget stops lag in-flight work.

Decision. The trust boundary (permissions, approvals, budgets, audit, tenant isolation) is a small
kernel in this repository. Org structure is a validated config object. Paperclip is a candidate for
the org, heartbeat and runtime-adapter layer in Phase 3, running in authenticated mode on a private
network with a pinned version, with this kernel still deciding every side effect.

Alternatives. Adopt Paperclip as the control plane now: fastest path to a UI and adapters, rejected
because a cross-tenant or RCE flaw in the control plane defeats every other control. LangGraph or
CrewAI as the base: good orchestration, no org model, budgets or approvals bound to actions.
Temporal: excellent durability, heavy to operate for one founder.

Trade-off. The kernel duplicates scheduling and a task queue that Paperclip or Temporal provide.
The duplicated part is about 300 lines and is replaceable. The retained part is the IP.

## ADR-002 Governance at the tool gateway, approvals bound to an action hash

Every side effect passes `ToolGateway.call`. An approval is a row holding the sha256 of agent, tool
and parameters, single use, with an expiry. A changed action has a different hash and needs a new
approval. Alternative rejected: approval flags on tasks, which let an approved task do something
other than what was shown.

## ADR-003 SQLite, one database per company

Zero infrastructure cost, physical tenant isolation, trivial backup. Revisit when a company needs
more than one worker, multi-host execution or workflows that run for days. The path is Postgres
with DBOS or Hatchet, or Temporal.

## ADR-004 Runtime port with model tiers

Agents call skills. A runtime turns a skill and inputs into validated structured output. Tiers map
to models in company.yaml: routine to Claude Haiku 5.5, standard to Claude Sonnet 5.5, complex to
Claude Opus 5.5. The scripted runtime serves evaluation only and refuses non-synthetic companies.
Next adapters by need: Claude Agent SDK for research tasks that need web tools, OpenAI Agents SDK.

## ADR-005 Risk gate as code, independent of agents

Phase 2 risk evaluation is deterministic rules run by the kernel. A Phase 3 reviewer agent may add
flags. It will not be able to remove a rule-based block.

## ADR-006 Model output is a proposal

Model output is schema-validated. Tool requests inside it are tainted and screened. Workflow steps
are fixed code, so external content cannot add steps.

## ADR-007 Databricks deferred, MLflow first

No current use case needs a lakehouse. Triggers: document volumes beyond one machine, a client
engagement on Databricks, or Unity Catalog governance as a deliverable. First step is self-hosted
MLflow tracing and LLM judges when live-model evaluation starts (Apache-2.0, no Databricks needed).

## ADR-008 MCP for business applications

Phase 3 integrations use MCP servers. Each MCP tool is registered in the kernel with a level and
granted per agent. Tool descriptions and annotations from servers are treated as untrusted.

## ADR-009 Standard-library web server and a single page

No framework, no build step. Token auth, localhost only. Replace with a framework and single
sign-on before hosting it anywhere.

## ADR-010 Synthetic tenant, no fabricated business data

Evaluation data lives in `synthetic-lab`, a separate company with its own database and a banner in
the interface. The real company starts empty. Revenue figures appear only when the founder has set
a rate card, and are labelled estimates.

# Founder decisions requested

Each uses the standard fields in brief. None is blocking the repository. All block going live.

| # | Decision | Recommendation | Financial | Risk if delayed | Reversible |
|---|---|---|---|---|---|
| 1 | Connect a model credential and authorize live runs | Yes, Anthropic API, within the $100 monthly ceiling | Estimated under $5 per month at 20 signals a day (COSTS.md) | Company stays idle | Yes |
| 2 | Authorize signal sources (which feeds, searches, connectors) | Start with public RFP portals and job boards in the focus areas | Search tool costs not yet estimated | No pipeline | Yes |
| 3 | Confirm the conflict-of-interest list against employment terms | Review before any live scan | None | A conflicted opportunity could be worked | Yes |
| 4 | Set rate card, weekly capacity and objective targets | Set all three | None | Revenue and capacity stay "not estimated" | Yes |
| 5 | Pilot Paperclip as the org and heartbeat layer | Defer until Phase 3 entry criteria are met | Hosting cost if not local | None | Yes |
| 6 | Validate the draft rubric and three solution patterns | Review and edit; they encode your judgment | None | Agents qualify on unvalidated weights | Yes |
