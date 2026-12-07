# Costs

## Current

| Item | Monthly |
|---|---|
| Infrastructure (local Python, SQLite) | $0 |
| Model spend | $0, no live runtime connected |
| Licenses | $0 |

## Model prices used by the kernel

USD per million tokens, Anthropic list prices as cached in the Claude API reference on 2026-11-03.
The table lives in `runtime.py` and should be re-checked before go-live.

| Tier | Model | Input | Output |
|---|---|---|---|
| Routine | claude-haiku-5-5 | $0.10 | $0.50 |
| Standard | claude-sonnet-5-5 | $2.00 | $10.00 |
| Complex | claude-opus-5-5 | $4.00 | $20.00 |

## Estimate for live operation

ASSUMPTIONS, to be replaced with measured values after the first live week: 20 signals a day, 10%
qualify, 2,000 input and 500 output tokens per extraction, 6,000 input and 2,000 output tokens per
solution brief. Thinking tokens bill as output and could raise these figures.

| Work | Volume per month | Unit cost | Monthly |
|---|---|---|---|
| Signal extraction, routine tier | 600 | $0.00045 | $0.27 |
| Solution brief, standard tier | 60 | $0.032 | $1.92 |
| Qualification, risk gate, decisions, briefings | all | $0, deterministic code | $0 |
| Total model spend | | | about $2.20 |

Cost per qualified opportunity at these assumptions: about $0.04. Web search or fetch tools for
signal discovery are not included and are not yet estimated.

Measured on the first live run (2026-12-07): $0.1462 for 10 extractions on Claude Haiku 5.5 and 6
solution briefs on Claude Sonnet 5.5, about $0.024 per brief if extraction is treated as negligible.
That is in line with the $0.032 assumed above. One run, so treat it as an early reading.

## Controls

- Ceilings: $100 per month for the company. $25, $35 and $40 for the three agents (ASSUMPTION).
- A model call is refused when the estimate would cross a ceiling. Overrun is bounded by one call.
- A stop creates a decision for the founder. Only an edit to company.yaml raises a ceiling.
- The Command Center shows spend by agent, department and model, cost per qualified opportunity
  and cost per deliverable.

## Deferred options and their published cost floors

| Option | Floor | When |
|---|---|---|
| Small always-on host for the scheduler | Not priced | Phase 3 |
| Temporal Cloud | $0 minimum, $50 per million actions | If SQLite durability is outgrown |
| LangSmith Deployment | $39 per seat per month on Plus | Only if LangGraph is adopted |
| Databricks | Pay as you go from $0.07 per DBU, no stated minimum | ADR-007 triggers |
| MLflow self-hosted | $0 license | With live-model evaluation |

## Return

The Command Center shows the low end of unweighted pipeline potential divided by agent spend, only
when a founder-set rate card exists. It is an estimate of potential. Realized return needs outcome
tracking (ROADMAP item 9).
