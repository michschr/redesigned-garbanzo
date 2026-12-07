# Open-source technology assessment

Checked 2026-12-07 from GitHub pages, PyPI and official docs. The GitHub API was blocked in the
research session, so star counts are as rendered on the web pages. Items marked UNVERIFIED were not
confirmed from a primary source. Sources are listed at the end.

## Decision matrix

Scale: ● native, ◐ partial or build-it-yourself, ○ absent. "Fit" is fit for this project's control plane.

| Criterion | Paperclip | LangGraph | CrewAI | OpenAI Agents SDK | MS Agent Framework | Temporal | Company OS kernel (this repo) |
|---|---|---|---|---|---|---|---|
| Organizational hierarchy | ● org chart, reporting lines | ○ | ◐ manager agent | ○ | ○ | ○ | ● config-defined, validated |
| Multi-agent coordination | ● tasks, projects, goals | ● graphs | ● crews, flows | ◐ handoffs | ● workflows | ◐ yours to build | ● task delegation |
| Persistent execution, memory | ◐ Postgres; memory on roadmap | ● checkpointers | ◐ `@persist` | ◐ sessions, no durable engine | ● checkpointing | ● durable execution | ● SQLite checkpoints, provenance memory |
| Scheduled, event-driven | ● heartbeats, cron, webhooks | ○ in OSS | ○ in OSS | ○ | UNVERIFIED | ● (schedules UNVERIFIED this session) | ◐ schedules; events planned |
| Human approvals | ● approval stages | ● `interrupt()` | ● `@human_feedback` | ◐ not exactly-once per docs | ● | ◐ signals | ● bound to action hash |
| Model interoperability | ● 10+ runtimes | ● | ● | ● via LiteLLM | ● | n/a | ◐ port; Claude adapter built |
| Cost controls | ◐ budgets lag in-flight work | ○ | ○ | ○ | ○ | ○ | ● pre-flight ceilings |
| Permissions, security | ◐ 12 advisories, 5 critical in 2026 | ◐ | ◐ RBAC in paid tier | ◐ guardrails | ◐ | ● mature | ● deny by default, tested |
| Observability, audit | ◐ activity log, immutability UNVERIFIED | ◐ via LangSmith | ◐ via AMP | ● tracing | ● OpenTelemetry | ● | ● hash-chained log |
| Failure recovery | ◐ "self-healing runs", mechanics UNVERIFIED | ● | ◐ | ○ | ● | ● | ● bounded retries, lease reclaim |
| Deployment | Node 24, Postgres | library | library | library | library | DB + 4 services | Python stdlib + SQLite |
| License | MIT | MIT | MIT | MIT | MIT | MIT | company-owned |
| Maturity | 120k stars, v2026.1202.0, breaking changes in each of last 5 releases | 45.9k, v1.2.25 | 61.6k, v1.15.50 | 31.1k, v0.26.2 | GA 1.0 Apr 2026 | 24.9k, server v1.32.2 | new, 21 scenarios |

## Findings by project

**Paperclip** (paperclipai/paperclip, MIT). The only product checked that ships org chart, goals,
budgets, approvals, heartbeats and multi-company together. Adapters for Claude Code, Codex,
OpenClaw, Cursor, Gemini CLI and HTTP. REST API with OpenAPI. Concerns: 12 published security
advisories, 5 critical, including unauthenticated RCE (CVE-2026-41679, CVSS 10), two cross-tenant
agent-key flaws and an agent-key-to-host-command flaw (CVE-2026-41208). Every one of the last five
releases carries breaking changes. Memory is still on the roadmap. Budget enforcement uses recorded
spend, so in-flight work can overrun. Verdict: strong candidate for the org and heartbeat layer,
unsuitable today as the trust boundary. See ADR-001.

**OpenClaw** (MIT, 395.7k stars). A personal agent and chat gateway, a worker runtime at most.
Reported incidents include a one-click RCE (CVE-2026-25253) and a skill supply-chain attack with
hundreds of malicious skills. Verdict: not adopted. Revisit only sandboxed, behind an adapter.

**LangGraph** (MIT). Best-in-class graph orchestration with checkpointing and `interrupt()`. No org
model, budgets or scheduler in the OSS library. The hosted platform is commercial ($39 per seat per
month on Plus). Verdict: a good fit inside an agent if one needs multi-step reasoning graphs later.

**CrewAI** (MIT). Role-based crews and event flows, a manager-agent hierarchy, human feedback since
1.8.0. No scheduler. Tracing, RBAC and the control plane sit in the paid AMP tier. Verdict: overlaps
with the kernel's delegation without adding governance.

**OpenAI Agents SDK** (MIT, still 0.x). Handoffs, guardrails, serializable run state. Its docs state
approvals are not exactly-once and recommend idempotency keys. Verdict: candidate runtime adapter
when an OpenAI model is the right tool.

**Microsoft Agent Framework** (MIT, 1.0 GA April 2026). Successor to AutoGen and Semantic Kernel.
Workflows, checkpointing, OpenTelemetry, declarative agents. Verdict: relevant for client delivery
on Azure and Microsoft 365, which is a focus area. Not needed for the control plane.

**Temporal** (MIT). The reference durable execution engine. Self-hosting needs a database and four
services. Temporal Cloud has a $0 minimum at $50 per million actions. Verdict: the upgrade path when
work outgrows a single SQLite worker. Overkill for one founder and three agents.

**Model Context Protocol** (Apache-2.0, spec 2026-07-28, Agentic AI Foundation). The integration
standard for business applications. OAuth 2.1 with audience-bound tokens. The spec says tool
annotations are untrusted and the protocol cannot enforce consent, so the kernel's gateway stays
the enforcement point. Verdict: adopt for Phase 3 integrations, every MCP tool registered with a level.

**Databricks, Unity Catalog, MLflow.** Agent Bricks is now the umbrella agent platform, with Unity
Gateway for model access control and MLflow tracing governed in Unity Catalog. Pay-as-you-go from
$0.07 per DBU with no stated minimum (per-SKU multipliers UNVERIFIED). MLflow 3.18 is Apache-2.0 and
self-hosts without Databricks, with OpenTelemetry-compatible tracing and LLM judges. Verdict:
deferred. MLflow standalone is the first step when live-model evaluation starts. See ADR-007.

**Also considered.** DBOS Transact and Hatchet (MIT, Postgres-backed durable execution, lighter than
Temporal), Langfuse (MIT core, tracing and spend), Google ADK (Apache-2.0), Mastra (Apache-2.0 core,
enterprise directories need a license), Claude Managed Agents (beta, hosted, Claude only, scheduled
deployments), A2A protocol (Apache-2.0, Linux Foundation).

## Sources

- https://github.com/paperclipai/paperclip, /releases, /security; https://docs.paperclip.ing/api/overview
- https://nvd.nist.gov/vuln/detail/cve-2026-41679; https://www.rapid7.com/db/vulnerabilities/cve-2026-41208/
- https://github.com/openclaw/openclaw
- https://github.com/langchain-ai/langgraph; https://docs.langchain.com/oss/python/langgraph/interrupts; https://www.langchain.com/pricing
- https://github.com/crewAIInc/crewAI; https://docs.crewai.com/en/concepts/flows; https://www.crewai.com/pricing
- https://github.com/openai/openai-agents-python; https://openai.github.io/openai-agents-python/human_in_the_loop/
- https://github.com/microsoft/agent-framework; https://learn.microsoft.com/en-us/agent-framework/overview/
- https://github.com/temporalio/temporal; https://docs.temporal.io/self-hosted-guide/deployment; https://temporal.io/pricing
- https://modelcontextprotocol.io/specification/2026-07-28/changelog and /basic/authorization
- https://docs.databricks.com/aws/en/generative-ai/agent-bricks/; https://www.databricks.com/product/pricing
- https://github.com/mlflow/mlflow; https://github.com/unitycatalog/unitycatalog
- https://github.com/dbos-inc/dbos-transact-ts; https://github.com/hatchet-dev/hatchet; https://github.com/langfuse/langfuse
- https://platform.claude.com/docs/en/managed-agents/overview
