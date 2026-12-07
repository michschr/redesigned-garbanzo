# Status

Updated 2026-12-07.

## State

| Phase | State |
|---|---|
| 1 Foundation | Complete |
| 2 Minimum viable company | Working and validated on synthetic data. Not live |
| 3 Autonomous operations | Not started. Command Center and briefings already built |
| 4 Expansion | Not started |

## Verified

- 21 of 21 evaluation scenarios pass. Five controls mutation-checked.
- Live-model scoring harness built and dry-run on 11 fixtures. Seven harness tests pass.
- Command Center exercised in a browser at desktop and phone widths, including an approval.
- Schrotenboer Consulting loads, runs an empty cycle and holds no fabricated data.

## Not verified

- Any live model call. The Anthropic adapter passes an offline check against SDK 2.17.0 with a stub
  client and has never reached the API.
- Real signal intake. No connector exists.

## Blocked on the founder

See "Founder decisions requested" in DECISIONS.md: model credential, signal sources,
conflict-of-interest review, rate card and capacity and targets, Paperclip pilot, validation of
the draft rubric and patterns.

## Assumptions made by the build

- Budget ceilings: $100 company, $25, $35, $40 per agent.
- Conflict-of-interest list: cruise industry and the founder's employer brands.
- Qualification threshold 60, rubric weights and three solution patterns, all marked draft.
- Retention periods in GOVERNANCE.md.
- Model tier mapping in ADR-004.

## Known limits

Listed under "Gaps" in GOVERNANCE.md and "Not yet evaluated" in EVALUATION.md.
