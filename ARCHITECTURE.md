# Architecture

## Shape

```
Founder ── Command Center (server.py, ui/) ── token auth, localhost
              │
        ┌─────┴──────────────────────────────────────────────┐
        │ Kernel (engine.py)                                 │
        │  Organizational control plane: company.yaml        │
        │  Task engine: queue, checkpoints, retries, leases  │
        │  Governor + ToolGateway (governance.py)  ◄── every side effect
        │  Decisions (decisions.py)                          │
        │  Memory (memory.py)                                │
        └─────┬──────────────────────┬───────────────────────┘
              │ Runtime port         │ Store (one SQLite file per company)
     Scripted │ Anthropic │ next: Agent SDK, OpenAI, local
```

## Layers and where they live

| Layer | Implementation | Adopted or built |
|---|---|---|
| Organizational control plane | `companies/<id>/company.yaml`, validated by `config.py` | Built thin. Paperclip pilot gated (ADR-001) |
| Agent execution | `runtime.py` port. Scripted and Anthropic adapters | Adopt model SDKs behind the port |
| Shared intelligence | `memory.py`, SQLite FTS5 | Built. Proprietary |
| Governance | `governance.py`, enforced at the tool gateway | Built. Proprietary |
| Data and analytics | `briefing.py` over SQLite | Databricks and MLflow deferred (ADR-007) |
| Command Center | `server.py`, `ui/index.html` | Built, standard library only |

## How work flows

1. `Kernel.tick()` creates the tasks that schedules say are due. The idempotency key is the
   schedule id plus the period, so a schedule fires once per period.
2. `Kernel.run_pending()` claims a queued task with a lease and calls its handler.
3. A handler runs named steps through `ctx.step()`. A finished step is stored and never re-run.
4. Model calls go through `ctx.invoke()`: budget check, runtime call, schema validation, spend record.
5. Side effects go through `ctx.call()` to the `ToolGateway`, which asks the `Governor`.
6. Tool requests that come out of a model go through `ctx.proposed()` as tainted proposals.
7. Delegation is `ctx.delegate()`: a governed action that enqueues a child task with a depth limit.

## Durability and failure handling

| Concern | Mechanism |
|---|---|
| Durable state | Tasks, steps, decisions, approvals, memory and spend in SQLite (WAL) |
| Resume without repeating | Step checkpoints keyed by task and step name |
| Idempotency | Unique idempotency key per task, unique fingerprint per signal, dedupe key per decision |
| Bounded retries | `max_task_attempts` with exponential backoff, then failure plus an escalation |
| Crash recovery | A running task whose lease expired is requeued |
| Loop guards | Delegation depth limit, 25 steps per task, task limit per cycle |

Known limit: one worker process per company. Two concurrent workers are safe for claiming tasks
but untested under load. The upgrade path is DBOS, Hatchet or Temporal behind the same handlers.

## Tenant isolation

Each company has its own directory and database under `data/<company-id>/`. A `Store` is built
from a validated company id and holds one connection. No query crosses companies because no handle
does. The emergency stop exists per company (a database flag) and globally (`data/HALT`).

## Interchangeability

- Models: `model_tiers` in company.yaml maps routine, standard and complex to model ids.
- Runtimes: anything with `invoke(company, agent, skill, inputs, tier)` returning a `RuntimeResult`.
- Control plane: the kernel reads org structure from one validated object. A Paperclip adapter
  would populate that object and mirror tasks. The governor stays in this codebase either way.

## Security posture of the Command Center

Bearer token on every API call, constant-time comparison, localhost binding, JSON-only POST (which
blocks cross-site form posts), content security policy, all rendered text escaped. Hosting it
beyond localhost needs TLS and single sign-on in front. That is not built.
