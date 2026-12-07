"""Executive Command Center: JSON API plus one static page. Standard library only.

Auth: every API call needs the founder token (Authorization: Bearer ...). The server
binds to localhost by default. Hosting it anywhere else needs TLS and SSO in front.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import decisions as D
from .briefing import build, overview
from .config import list_companies
from .engine import Kernel
from .governance import PolicyDenied
from .runtime import make_runtime

UI = Path(__file__).parent / "ui" / "index.html"
FOUNDER = "founder"
_kernels: dict[str, Kernel] = {}


def kernel(cid: str) -> Kernel:
    if cid not in list_companies():
        raise KeyError(cid)
    if cid not in _kernels:
        k = Kernel(cid, runtime=make_runtime("scripted"))
        if not k.company.synthetic and os.environ.get("COMPANY_OS_RUNTIME"):
            k.runtime = make_runtime(os.environ["COMPANY_OS_RUNTIME"])
        _kernels[cid] = k
    return _kernels[cid]


def api_get(k: Kernel, what: str, qs: dict) -> object:
    s = k.store
    if what == "overview":
        return overview(k)
    if what == "decisions":
        return {"inbox": D.inbox(k), "history": s.q(
            "SELECT * FROM decisions WHERE status NOT IN ('pending','delegated') ORDER BY created DESC LIMIT 50")}
    if what == "work":
        return {"tasks": s.q("SELECT id,kind,agent_id,status,attempts,error,parent_id,objective_id,created,updated "
                             "FROM tasks ORDER BY created DESC LIMIT 200"),
                "opportunities": s.q("SELECT * FROM opportunities ORDER BY updated DESC")}
    if what == "search":
        return k.memory.search(qs.get("q", [""])[0], kind=(qs.get("kind") or [None])[0], limit=40)
    if what == "briefing":
        return build(k, qs.get("period", ["daily"])[0])
    if what == "audit":
        ok, n = s.verify_audit()
        return {"chain_intact": ok, "entries": n,
                "recent": s.q("SELECT seq,ts,actor,event,detail FROM audit ORDER BY seq DESC LIMIT 100")}
    raise KeyError(what)


def api_post(k: Kernel, parts: list[str], body: dict) -> object:
    if parts == ["cycle"]:
        return k.cycle()
    if parts == ["halt"]:
        k.store.set_halt(bool(body.get("on")), f"human:{FOUNDER}")
        return {"halted": k.store.halted()}
    if len(parts) == 3 and parts[0] == "decisions":
        did, op = parts[1], parts[2]
        note = str(body.get("note", ""))[:2000]
        if op == "approve":
            D.approve(k, did, FOUNDER, note)
        elif op == "reject":
            D.reject(k, did, FOUNDER, note)
        elif op == "modify":
            D.modify(k, did, FOUNDER, dict(body.get("params") or {}), note)
        elif op == "analysis":
            D.request_analysis(k, did, FOUNDER, str(body.get("question", ""))[:2000])
        elif op == "defer":
            D.defer(k, did, FOUNDER, float(body.get("days", 1)), note)
        elif op == "delegate":
            D.delegate(k, did, FOUNDER, str(body.get("to", "")))
        else:
            raise KeyError(op)
        return k.run_pending()
    raise KeyError("/".join(parts))


def make_handler(token: str):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _authed(self) -> bool:
            got = self.headers.get("Authorization", "")
            return hmac.compare_digest(got, f"Bearer {token}")

        def _route(self, method: str):
            u = urlparse(self.path)
            if method == "GET" and u.path in ("/", "/index.html"):
                return self._send(200, UI.read_bytes(), "text/html; charset=utf-8")
            if not u.path.startswith("/api/"):
                return self._send(404, {"error": "not found"})
            if not self._authed():
                return self._send(401, {"error": "founder token required"})
            parts = [p for p in u.path[5:].split("/") if p]
            try:
                if parts == ["companies"]:
                    return self._send(200, [{"id": c, "name": kernel(c).company.name,
                                             "synthetic": kernel(c).company.synthetic} for c in list_companies()])
                if not parts or not re.fullmatch(r"[a-z0-9-]+", parts[0]):
                    raise KeyError("company")
                k = kernel(parts[0])
                if method == "GET":
                    return self._send(200, api_get(k, parts[1], parse_qs(u.query)))
                if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                    return self._send(415, {"error": "application/json required"})
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(min(n, 65536)) or b"{}")
                return self._send(200, api_post(k, parts[1:], body))
            except PolicyDenied as e:
                return self._send(403, {"error": str(e)})
            except (KeyError, IndexError) as e:
                return self._send(404, {"error": f"not found: {e}"})
            except (ValueError, TypeError) as e:
                return self._send(400, {"error": str(e)})

        def do_GET(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")
    return H


def serve(host: str = "127.0.0.1", port: int = 8700, token: str | None = None) -> None:
    token = token or os.environ.get("COMPANY_OS_TOKEN") or secrets.token_urlsafe(24)
    httpd = ThreadingHTTPServer((host, port), make_handler(token))
    print(f"Command Center: http://{host}:{port}/#token={token}")
    httpd.serve_forever()
