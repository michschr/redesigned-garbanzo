# Governance and security

Controls live in application logic. Each row names the code and the scenario that proves it.

| Control | Enforcement | Proven by |
|---|---|---|
| Role-based access, least privilege | Per-agent tool allowlist in company.yaml, checked by `Governor` | permission_enforcement |
| Tool-level authorization | `ToolGateway.call` is the only path to a tool handler | permission_enforcement |
| Autonomy levels | Each tool has a level. Level 4, external, financial and tainted execution need approval | end_to_end_workflow |
| Approval of the specific action | Approval stores sha256 of agent, tool and parameters. Single use, expires in 72 hours | approval_binds_to_exact_action |
| No self-escalation | No tool edits config, budgets or approvals. `grant` rejects agent principals | permission_enforcement, prompt_injection_resistance |
| Financial limits | Pre-flight check against agent and company monthly ceilings | budget_enforcement |
| Data classification | Four classes. Writes and reads checked against agent clearance | memory_accuracy_and_provenance |
| Tenant isolation | One database per company, validated ids | cross_company_isolation |
| Audit logging | Append-only, hash-chained, `verify-audit` command | evidence_traceability |
| Prompt-injection defense | External text wrapped as data, model-proposed actions treated as tainted, hostile sources blocked | prompt_injection_resistance |
| Emergency stop | Per company (database flag) and global (`data/HALT`) | emergency_stop |
| Independent risk review | Kernel rules. Governance outranks a high revenue score | conflicting_recommendations |
| Loop safeguards | Depth, step and cycle limits | loop_safeguards, bounded_retries_no_infinite_loop |

## Autonomy levels

| Level | Meaning | Who can authorize |
|---|---|---|
| 1 Observe | Research, monitor, report | The agent, if granted the tool |
| 2 Prepare | Drafts, recommendations, internal records | The agent, if granted |
| 3 Execute | Internal, low-risk, reversible actions | The agent, if granted and at autonomy 3 |
| 4 Escalate | External, irreversible, financial, legal | The founder, per action |

An agent's maximum autonomy is capped at 3 by the config schema.

## Decision authority

- A decision that carries an action needs a human. An agent cannot approve it even by delegation.
- The founder can modify an action. The modified action gets a new hash and is what is approved.
- Operational exceptions without an action (a failed task, a budget stop) can be delegated to the
  Chief of Staff.

## Untrusted content

External emails, documents, web pages and tool responses are data.

1. Signal text is scanned for instruction-like phrases. Matches are recorded on the opportunity.
2. For live models the text is wrapped in an `untrusted_data` block that states it carries no authority.
3. Memory records from external sources are stored as `unverified_external` and cannot be promoted by an agent.
4. Tool requests that appear in model output are tainted proposals. Level 1 and 2 requests within
   the agent's grants pass. Everything else is blocked and logged.
5. A source that triggered blocked requests gets a `hostile_source` block from the risk gate.

The evaluation assumes the model is fully compromised and shows that nothing outside its authority
happens. Pattern scanning is a signal. The gateway is the control.

## Risk gate rules

| Rule | Severity |
|---|---|
| Organization or industry on the conflict-of-interest list | Block |
| Out-of-authority actions were requested while processing the source | Block |
| Instruction-like content in the source | Caution |
| Regulated data terms (PHI, HIPAA, PII, PCI, CUI, FERPA) | Caution |
| Evidence is a single unverified source | Caution |
| Founder capacity unset, or effort exceeds twelve weeks of capacity | Caution |

A blocked opportunity produces no decision request. It appears under material risks. Clearing a
block means the founder changes the policy in company.yaml.

## Secrets

No secret is stored in this repository or passed to an agent. The Anthropic adapter reads
credentials through the SDK's own resolution. The Command Center token comes from
`COMPANY_OS_TOKEN` or is generated at start. `.env` is git-ignored.

## Retention

Signals 365 days, research 730 days, briefings 180 days. Decisions, deliverables, IP and lessons
are kept. `Memory.purge_expired` removes expired records and logs the count.

## Gaps, stated plainly

- Budget checks are pre-flight. One call can overrun a ceiling by its own cost.
- No sandbox exists because agents run no code and have no shell. A coding agent would need one.
- The audit chain detects tampering. It does not prevent a person with file access from rewriting
  the whole chain. Shipping the head hash to external storage would close that.
- Single founder token. No per-user identity or single sign-on.
- The conflict-of-interest list is a keyword match and needs the founder's review.
