"""CLI. `python -m company_os --help`"""
from __future__ import annotations

import argparse
import json
import sys

from . import decisions as D
from .briefing import build, overview
from .config import list_companies
from .engine import Kernel
from .runtime import make_runtime


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="company_os", description="Agent-operated company kernel")
    ap.add_argument("-c", "--company", default="synthetic-lab")
    ap.add_argument("--runtime", default="scripted", choices=["scripted", "anthropic"])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("companies")
    sub.add_parser("cycle", help="run one operating cycle (cron-friendly)")
    sub.add_parser("status")
    b = sub.add_parser("briefing"); b.add_argument("--period", default="daily", choices=["daily", "weekly"])
    sub.add_parser("inbox")
    d = sub.add_parser("decide")
    d.add_argument("id"); d.add_argument("op", choices=["approve", "reject", "defer", "analysis"])
    d.add_argument("--note", default="")
    h = sub.add_parser("halt"); h.add_argument("state", choices=["on", "off"])
    sub.add_parser("verify-audit")
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8700); s.add_argument("--host", default="127.0.0.1")
    sub.add_parser("eval", help="run the evaluation suite on an isolated synthetic tenant")
    le = sub.add_parser("live-eval", help="score a runtime against the synthetic fixtures (isolated tenant)")
    le.add_argument("--set", default="all", choices=["core", "hard", "all"], dest="fixture_set")
    le.add_argument("--max-usd", type=float, default=1.0, help="hard spend cap for this run")
    a = ap.parse_args(argv)

    if a.cmd == "companies":
        print("\n".join(list_companies())); return 0
    if a.cmd == "serve":
        from .server import serve
        serve(a.host, a.port); return 0
    if a.cmd == "eval":
        from .evals import main as eval_main
        return eval_main()
    if a.cmd == "live-eval":
        from .live_eval import main as live_main
        return live_main(a.runtime, a.fixture_set, a.max_usd)
    k = Kernel(a.company, runtime=make_runtime(a.runtime))
    if a.cmd == "cycle":
        print(json.dumps(k.cycle()))
    elif a.cmd == "status":
        ov = overview(k)
        print(json.dumps({x: ov[x] for x in ("health", "pipeline", "decisions_pending", "work")}, indent=2))
    elif a.cmd == "briefing":
        print(build(k, a.period)["markdown"])
    elif a.cmd == "inbox":
        for x in D.inbox(k):
            print(f"{x['id']}  p{x['priority']}  {x['title']}")
    elif a.cmd == "decide":
        {"approve": lambda: D.approve(k, a.id, "founder", a.note), "reject": lambda: D.reject(k, a.id, "founder", a.note),
         "defer": lambda: D.defer(k, a.id, "founder", 1, a.note),
         "analysis": lambda: D.request_analysis(k, a.id, "founder", a.note)}[a.op]()
        print(json.dumps(k.run_pending()))
    elif a.cmd == "halt":
        k.store.set_halt(a.state == "on", "human:founder"); print("halted" if a.state == "on" else "resumed")
    elif a.cmd == "verify-audit":
        ok, n = k.store.verify_audit(); print(f"audit chain {'intact' if ok else 'BROKEN at ' + str(n)} ({n} entries)")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
