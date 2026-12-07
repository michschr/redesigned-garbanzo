# Organization

Defined in `companies/<id>/company.yaml` and validated on load. This file describes
Schrotenboer Consulting.

## Hierarchy

```
Founder and CEO (Michael Schrotenboer)
├── Chief of Staff                          active
│   ├── Revenue and Opportunity Intelligence   active
│   ├── Solutions Architect                    active
│   │   ├── AI Engineer                        planned
│   │   └── Quality Assurance Engineer         planned
│   ├── Chief Revenue Officer                  planned
│   ├── Proposal Specialist                    planned
│   ├── Marketing Specialist                   planned
│   └── Financial Analyst                      planned
└── Governance and Risk (reports to the founder only)
    ├── Risk gate (kernel rules)               active, code
    ├── Chief Risk Officer                     planned
    └── Security Reviewer                      planned
```

## Founder authority

Vision and strategy, capital allocation, business relationships, material financial commitments,
legal and contractual obligations, risk tolerance, priorities, agent permissions and autonomy.
Every level 4 action needs the founder's approval of that exact action.

## Operating model

- The founder works through the Decision Inbox and the briefings.
- The Chief of Staff is the interface: it assembles decisions, executes approved ones and briefs.
- Departments coordinate through delegated tasks that carry the opportunity they serve.
- Governance is independent. Config validation rejects a governance agent that reports to anyone
  but the founder. The risk gate runs as the kernel, and no agent tool can edit its verdict.

## Operating cycle

`python -m company_os -c <company> cycle`, from cron or a scheduler:

| Schedule | Work | Agent |
|---|---|---|
| Daily | Scan signals, process new ones | Revenue Intelligence |
| Daily | Briefing | Chief of Staff |
| Weekly | Briefing | Chief of Staff |

## Activating a planned role

A role moves to active when evidence shows a bottleneck it would remove: a queue that waits on one
agent, a deliverable type returned for rework, or a responsibility nobody owns. The change is an
edit to company.yaml by the founder, with tools, budget and KPIs stated.

## Adding a company

Copy `companies/_template`, set the id and name, edit focus areas, objectives, budgets and
policies. The company gets its own database on first run.
