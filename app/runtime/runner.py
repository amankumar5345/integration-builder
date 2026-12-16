"""Sandbox runner. Executed in a separate, isolated Python process:

    python -I runner.py   (job JSON on stdin, result JSON on stdout)

Defence in depth inside the process:
  1. resource limits (CPU seconds, memory, open files)
  2. a Python audit hook that blocks process spawning, file writes, file reads
     outside the Python install, and network connections to non-allowlisted hosts
  3. SafeHttpClient (GET-only, allowlisted hosts, request budget)
The parent also applies a wall-clock timeout and gives the process an empty
environment (no inherited secrets). In production you would add a container /
microVM boundary (gVisor, Firecracker) around this - see docs/SAFEGUARDS.md.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
import traceback
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # so "import runtime" works

# Pre-import everything the connector may need BEFORE locking down.
import datetime  # noqa: E402,F401
import itertools  # noqa: E402,F401
import math  # noqa: E402,F401
import re  # noqa: E402,F401
import typing  # noqa: E402,F401
import urllib.parse  # noqa: E402,F401
import dataclasses  # noqa: E402,F401
import collections  # noqa: E402,F401
import email.utils  # noqa: E402,F401
import ssl  # noqa: E402,F401

import httpx  # noqa: E402,F401

import runtime  # noqa: E402
from runtime import AuthError, ConnectorError, Logger, PolicyViolation, SafeHttpClient, UnifiedUser  # noqa: E402

RESULT_MARKER = "__RESULT__"
MAX_LOG_LINES = 400


def set_limits() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (40, 45))
        resource.setrlimit(resource.RLIMIT_AS, (2 * 1024 ** 3, 2 * 1024 ** 3))
        resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    except Exception:  # not available on Windows
        pass


class Guard:
    """Audit hook enforcing the sandbox policy once the connector starts running."""

    BLOCKED_PREFIXES = (
        "subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork",
        "os.forkpty", "os.kill", "os.killpg", "pty.", "ctypes.", "os.remove", "os.unlink",
        "os.rmdir", "os.rename", "shutil.", "os.chmod", "os.chown", "os.mkdir", "os.truncate",
        "os.putenv", "os.unsetenv", "socket.bind", "os.listdir", "os.scandir", "os.walk", "glob.glob",
    )

    def __init__(self, allowed_hosts: list[str], allowed_ips: set[str]):
        self.active = False
        self.allowed_hosts = {h.lower() for h in allowed_hosts}
        self.allowed_ips = allowed_ips
        self.read_roots = tuple({os.path.realpath(p) for p in (sys.prefix, sys.base_prefix, sys.exec_prefix,
                                                               os.path.dirname(os.__file__))} |
                                {os.path.realpath(p) for p in sys.path if p and os.path.isdir(p)
                                 and "site-packages" in p} | {"/etc/ssl", "/usr/lib/ssl", "/usr/share/ca-certificates"})
        self.violations: list[str] = []

    def _deny(self, msg: str) -> None:
        self.violations.append(msg)
        raise PermissionError(f"Sandbox policy: {msg}")

    def __call__(self, event: str, args: tuple) -> None:
        if not self.active:
            return
        if event.startswith(self.BLOCKED_PREFIXES):
            self._deny(f"blocked operation '{event}'")
        if event == "open":
            path, mode = args[0], args[1] if len(args) > 1 else "r"
            if isinstance(mode, str) and any(c in mode for c in "wax+"):
                self._deny(f"file write blocked ({path})")
            if isinstance(path, (str, bytes)):
                p = os.path.realpath(path if isinstance(path, str) else path.decode(errors="ignore"))
                if not p.startswith(self.read_roots):
                    self._deny(f"file read blocked ({p})")
        elif event == "socket.getaddrinfo":
            host = str(args[0]).lower() if args and args[0] is not None else ""
            if host and host not in self.allowed_hosts and host not in self.allowed_ips:
                self._deny(f"DNS lookup blocked for '{host}'")
        elif event == "socket.connect":
            addr = args[1] if len(args) > 1 else None
            ip = addr[0] if isinstance(addr, tuple) and addr else str(addr)
            if ip not in self.allowed_ips:
                self._deny(f"network connection blocked to {ip}")


def resolve_ips(hosts: list[str]) -> set[str]:
    ips: set[str] = set()
    for h in hosts:
        try:
            for info in socket.getaddrinfo(h, None):
                ips.add(info[4][0])
        except OSError:
            pass
    return ips


def get_path(obj, dotted: str):
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


def path_matches(actual: str, template: str) -> bool:
    import re as _re
    if not template:
        return False
    t = template.split("?")[0].rstrip("/")
    pattern = "^.*" + _re.sub(r"\\\{[^}]+\\\}", "[^/]+", _re.escape(t)) + "/?$"
    return _re.match(pattern, actual.rstrip("/") or "/") is not None


def main() -> None:
    job = json.loads(sys.stdin.read())
    started = time.monotonic()
    logs: list[dict] = []
    secrets: dict = job.get("secrets", {})
    redact_values = [v for v in secrets.values() if isinstance(v, str)]

    def sink(level: str, msg: str) -> None:
        for s in redact_values:
            if s and len(s) >= 4:
                msg = msg.replace(s, "***REDACTED***")
        if len(logs) < MAX_LOG_LINES:
            logs.append({"t": round(time.monotonic() - started, 3), "level": level, "msg": msg[:1000]})

    def redact(s: str) -> str:
        for v in redact_values:
            if v and len(v) >= 4:
                s = s.replace(v, "***REDACTED***")
        return s

    checks: list[dict] = []

    def check(cid: str, name: str, status: str, detail: str = "", required: bool = True) -> None:
        checks.append({"id": cid, "name": name, "status": status, "detail": redact(detail)[:1500], "required": required})

    result: dict = {"checks": checks, "logs": logs, "sample": [], "users": [], "stats": {}, "error": None}
    allowed_hosts = job["allowed_hosts"]
    set_limits()
    guard = Guard(allowed_hosts, resolve_ips(allowed_hosts))
    sys.addaudithook(guard)

    mode = job.get("mode", "sandbox")
    max_records = int(job.get("max_records", 200))
    app_name = job.get("app_name", "app")
    want_usage = bool(job.get("want_usage", True))

    def new_client(secret_values: list[str]) -> SafeHttpClient:
        return SafeHttpClient(job["base_url"], allowed_hosts, sink, redact=secret_values,
                              max_requests=int(job.get("max_requests", 400)))

    http = new_client(redact_values)
    log = Logger(sink)

    # ---- 1. load ----------------------------------------------------------
    module = types.ModuleType("connector")
    module.__dict__["__builtins__"] = __builtins__
    try:
        code_obj = compile(job["code"], "<connector>", "exec")
        guard.active = True
        exec(code_obj, module.__dict__)  # noqa: S102 - code already passed static safety scan
        Connector = module.__dict__.get("Connector")
        if Connector is None or not isinstance(Connector, type) or not issubclass(Connector, runtime.BaseConnector):
            raise TypeError("Generated code must define `class Connector(BaseConnector)`")
        check("loads", "Code loads and defines Connector", "pass")
    except Exception as e:  # noqa: BLE001
        check("loads", "Code loads and defines Connector", "fail", f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}")
        return finish(result, http, guard, started)

    conn = Connector(http, dict(secrets), dict(job.get("config", {})), log)

    # ---- 2. auth ------------------------------------------------------------
    try:
        conn.authenticate()
        check("auth", "Authentication works", "pass", "authenticate() completed")
    except Exception as e:  # noqa: BLE001
        check("auth", "Authentication works", "fail", f"{type(e).__name__}: {e}\n{connector_tb()}")
        return finish(result, http, guard, started)

    # ---- 3. fetch users with pagination ------------------------------------------
    raw_users: list[dict] = []
    capped = False
    try:
        for rec in conn.list_users():
            raw_users.append(rec)
            if len(raw_users) >= max_records:
                capped = True
                break
        if raw_users:
            check("fetch_users", "Fetches user records", "pass", f"{len(raw_users)} raw records")
        else:
            check("fetch_users", "Fetches user records", "fail", "list_users() returned no records")
    except Exception as e:  # noqa: BLE001
        check("fetch_users", "Fetches user records", "fail", f"{type(e).__name__}: {e}\n{connector_tb()}")
        return finish(result, http, guard, started)

    # ---- 4. pagination completeness -------------------------------------------
    hint = job.get("pagination_hint") or {}
    users_path = hint.get("users_path", "")
    next_fields = [f for f in hint.get("next_fields", []) if f]
    page_entries = [h for h in http.history if path_matches(h["path"], users_path)] if users_path else []
    if capped:
        check("pagination", "Follows all pages", "warn",
              f"Stopped at the sandbox cap of {max_records} records, so pagination was only partly exercised", required=False)
    elif users_path and hint.get("style") == "link_header":
        page_entries = [h for h in http.history if path_matches(h["path"], users_path)]
        if not page_entries:
            check("pagination", "Follows all pages", "fail", f"No requests matched the users endpoint {users_path}")
        elif 'rel="next"' in (page_entries[-1].get("link") or "").replace("'", '"'):
            check("pagination", "Follows all pages", "fail",
                  f"Stopped after {len(page_entries)} page(s) but the last response's Link header still has rel=\"next\". "
                  "Follow the URL in the Link header until there is no rel=\"next\".")
        else:
            check("pagination", "Follows all pages", "pass", f"{len(page_entries)} page(s) fetched until the Link header had no next page")
    elif not users_path or not next_fields:
        check("pagination", "Follows all pages", "warn", "No pagination hint in the API profile; could not verify", required=False)
    elif not page_entries:
        check("pagination", "Follows all pages", "fail", f"No requests matched the users endpoint {users_path}")
    else:
        last = page_entries[-1].get("json")
        leftover = [f for f in next_fields if get_path(last, f)]
        if leftover:
            check("pagination", "Follows all pages", "fail",
                  f"Stopped after {len(page_entries)} page(s) but the last response still had a next-page value in "
                  f"'{leftover[0]}'. The pagination loop is ending too early or reading the wrong field.")
        else:
            check("pagination", "Follows all pages", "pass", f"{len(page_entries)} page(s) fetched until no next page")

    # ---- 5. usage ---------------------------------------------------------------------
    usage: dict = {}
    if want_usage:
        try:
            usage = conn.get_usage(raw_users) or {}
            check("usage", "Collects usage / activity data", "pass" if usage else "fail",
                  f"usage data for {len(usage)} users" if usage else "get_usage() returned nothing")
        except Exception as e:  # noqa: BLE001
            check("usage", "Collects usage / activity data", "fail", f"{type(e).__name__}: {e}\n{connector_tb()}")

    # ---- 6. normalise & validate ---------------------------------------------------
    normalized: list[dict] = []
    errors: list[str] = []
    for raw in raw_users:
        try:
            u = conn.normalize_user(raw, None)  # first get id, then re-run with usage
            u = u if isinstance(u, UnifiedUser) else UnifiedUser.model_validate(u)
            uu = usage.get(u.external_id)
            if uu is not None:
                u2 = conn.normalize_user(raw, uu)
                u = u2 if isinstance(u2, UnifiedUser) else UnifiedUser.model_validate(u2)
            normalized.append(json.loads(u.model_dump_json()))
        except Exception as e:  # noqa: BLE001
            if len(errors) < 5:
                errors.append(f"{type(e).__name__}: {str(e)[:300]}")
    dup = len(normalized) - len({u["external_id"] for u in normalized})
    if errors:
        check("schema", "Records match the unified schema", "fail",
              f"{len(raw_users) - len(normalized)} of {len(raw_users)} records failed validation. First errors:\n" + "\n".join(errors))
    elif dup:
        check("schema", "Records match the unified schema", "fail", f"{dup} duplicate external_id values (possible pagination bug)")
    else:
        with_email = sum(1 for u in normalized if u.get("email"))
        check("schema", "Records match the unified schema", "pass", f"{len(normalized)} valid records, {with_email} with email")
    if want_usage and usage:
        with_activity = sum(1 for u in normalized if u.get("last_active_at") or u.get("usage_events_30d") is not None)
        if normalized and with_activity == 0:
            check("usage_mapped", "Usage data mapped onto users", "fail",
                  "get_usage() returned data but no normalized user has last_active_at or usage_events_30d. "
                  "Check that usage keys match UnifiedUser.external_id.")
        else:
            check("usage_mapped", "Usage data mapped onto users", "pass", f"{with_activity} users have activity data")

    result["sample"] = normalized[:15]
    if mode == "production":
        result["users"] = normalized

    # ---- 7. negative auth test: error handling ---------------------------------------
    if job.get("run_negative_auth", True):
        bad_secrets = {k: ("invalid-" + "x" * 12) for k in secrets}
        bad_http = new_client(list(bad_secrets.values()) + redact_values)
        try:
            bad = Connector(bad_http, bad_secrets, dict(job.get("config", {})), Logger(lambda lvl, m: None))
            bad.authenticate()
            next(iter(bad.list_users()), None)
            check("error_handling", "Clear error on invalid credentials", "fail",
                  "With an invalid token the connector did not raise an error. authenticate() should verify the "
                  "credentials and raise AuthError on 401/403.")
        except AuthError as e:
            check("error_handling", "Clear error on invalid credentials", "pass", f"AuthError: {e}")
        except ConnectorError as e:
            check("error_handling", "Clear error on invalid credentials", "warn",
                  f"Raised ConnectorError ({e}); AuthError would be clearer", required=False)
        except Exception as e:  # noqa: BLE001
            check("error_handling", "Clear error on invalid credentials", "fail",
                  f"Invalid credentials caused an unhandled {type(e).__name__}: {e}. Map 401/403 to AuthError "
                  f"with a helpful message.")
        finally:
            bad_http.close()

    finish(result, http, guard, started)


def connector_tb() -> str:
    tb = traceback.format_exc()
    lines = [ln for ln in tb.splitlines() if "<connector>" in ln or not ln.startswith("  File")]
    return "\n".join(lines[-12:])


def finish(result: dict, http: SafeHttpClient, guard: Guard, started: float) -> None:
    checks = result["checks"]
    all_violations = http.violations + guard.violations
    checks.append({"id": "read_only", "name": "Read-only (no write requests)",
                   "status": "fail" if any("read-only" in v for v in http.violations) else "pass",
                   "detail": "; ".join(v for v in http.violations if "read-only" in v) or "Only GET requests were made",
                   "required": True})
    net = [v for v in all_violations if "read-only" not in v]
    checks.append({"id": "policy", "name": "Network & sandbox policy respected",
                   "status": "fail" if net else "pass",
                   "detail": "; ".join(net[:5]) or "No blocked hosts, files or processes", "required": True})
    result["stats"] = {**http.stats, "duration_s": round(time.monotonic() - started, 2)}
    result["passed"] = all(c["status"] != "fail" for c in checks if c["required"])
    http.close()
    sys.stdout.write(RESULT_MARKER + json.dumps(result, default=str) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        sys.stdout.write(RESULT_MARKER + json.dumps({"checks": [], "logs": [], "passed": False,
                                                    "error": traceback.format_exc()[-2000:]}) + "\n")
