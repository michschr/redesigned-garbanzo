# Company OS

A governance kernel and executive command center for an agent-operated company. The first
operating company is Schrotenboer Consulting. The architecture is tenant-neutral: a new company is
a new directory under `companies/`.

The founder sets objectives and decides by exception. Agents do the routine work inside authority
that is enforced in code.

## What works today

- Three active agents: Chief of Staff, Revenue and Opportunity Intelligence, Solutions Architect.
- One end-to-end workflow: signal identified, qualified, solution developed, risk evaluated,
  founder approval requested, approved action executed, proposal outline drafted.
- Governance in application logic: tool grants, four autonomy levels, approvals bound to the exact
  action, budget ceilings, data classification, emergency stop, hash-chained audit log.
- Organizational memory with epistemic status, provenance, classification and retention.
- Command Center: overview, decision inbox, organization, work, intelligence, financial controls,
  briefings. Mobile responsive.
- 21 evaluation scenarios, all passing on a deterministic runtime.

What is not live: Schrotenboer Consulting has an empty pipeline. No model credential, signal source
or business application is connected. Those are founder decisions listed in STATUS.md.

## Run it

```bash
pip install -e ".[dev]"          # pydantic and pyyaml are the only runtime dependencies
pytest                           # 21 scenarios plus harness tests
python -m company_os eval        # same scenarios, writes evals/results/latest.json
python -m company_os -c synthetic-lab cycle     # run the synthetic company once
python -m company_os serve       # prints the Command Center link with the founder token
python -m company_os live-eval   # dry run of the live-model scoring harness, free
```

Other commands: `status`, `briefing`, `inbox`, `decide <id> approve|reject|defer|analysis`,
`halt on|off`, `verify-audit`. Put `-c <company>` before the command.

![Overview](docs/screenshots/overview.png)
![Decision inbox](docs/screenshots/decision-inbox.png)

## Layout

```
companies/<id>/company.yaml     org, authority, budgets, policies, schedules (founder-owned)
companies/synthetic-lab/        evaluation tenant with synthetic signals
companies/_template/            starting point for a new company
playbooks/                      company IP: qualification rubric, solution patterns
src/company_os/
  config.py      company model and validation
  store.py       one SQLite database per company, audit chain, emergency stop
  governance.py  governor, tool gateway, approvals, budgets, untrusted-content handling
  memory.py      shared intelligence layer
  runtime.py     runtime port, scripted and Anthropic adapters, price table
  engine.py      kernel, durable task engine, tools, scheduler
  agents.py      task handlers for the three agents and the risk gate
  decisions.py   twelve-field decision record and inbox operations
  briefing.py    executive metrics and briefings
  server.py      JSON API and Command Center
  evals.py       evaluation scenarios
  live_eval.py   live-model scoring harness
docs/research/   technology assessment with sources
data/            runtime state, git-ignored
```

## Documents

ARCHITECTURE, STRATEGY, ORGANIZATION, AGENTS, GOVERNANCE, DECISIONS (architecture decision
records), ROADMAP, EVALUATION, COSTS, STATUS.
