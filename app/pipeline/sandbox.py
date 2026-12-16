"""Launches the isolated runner process and collects its report."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from urllib.parse import urlparse

from .safety import scan

RUNNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "runtime", "runner.py")
MARKER = "__RESULT__"


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def run_connector(code: str, *, app_name: str, base_url: str, secrets: dict, config: dict,
                  mode: str = "sandbox", want_usage: bool = True, pagination_hint: dict | None = None,
                  max_records: int | None = None, timeout_s: int = 90) -> dict:
    allowed_hosts = [host_of(base_url)]
    static = scan(code, allowed_hosts, list(secrets.values()))
    static_check = {
        "id": "static", "name": "Static safety scan", "required": True,
        "status": "pass" if static["ok"] else "fail",
        "detail": "\n".join(f"line {f['line']}: [{f['rule']}] {f['message']}" for f in static["findings"]) or "No issues",
    }
    if not static["ok"]:
        return {"passed": False, "checks": [static_check], "logs": [], "sample": [], "users": [],
                "stats": {}, "static": static}

    job = {
        "code": code, "app_name": app_name, "base_url": base_url, "allowed_hosts": allowed_hosts,
        "secrets": secrets, "config": config, "mode": mode, "want_usage": want_usage,
        "pagination_hint": pagination_hint or {},
        "max_records": max_records or (200 if mode == "sandbox" else 100_000),
        "max_requests": 400 if mode == "sandbox" else 5000,
        "run_negative_auth": mode == "sandbox",
    }
    env = {"PATH": "/usr/bin:/bin", "PYTHONHASHSEED": "0", "LANG": "C.UTF-8"}
    if sys.platform == "win32":  # Windows needs SYSTEMROOT for sockets
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "C:\\Windows")
    try:
        proc = subprocess.run([sys.executable, "-I", RUNNER], input=json.dumps(job), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout_s, env=env, cwd=os.path.dirname(RUNNER))
    except subprocess.TimeoutExpired:
        return {"passed": False, "checks": [static_check, {"id": "timeout", "name": "Finishes within time limit",
                "status": "fail", "required": True, "detail": f"Killed after {timeout_s}s (possible infinite loop)"}],
                "logs": [], "sample": [], "users": [], "stats": {}, "static": static}

    out = proc.stdout
    idx = out.rfind(MARKER)
    if idx == -1:
        err = (proc.stderr or "")[-1500:]
        for v in secrets.values():
            if v:
                err = err.replace(v, "***REDACTED***")
        return {"passed": False, "checks": [static_check, {"id": "crash", "name": "Sandbox process completes",
                "status": "fail", "required": True, "detail": f"Runner crashed (exit {proc.returncode}). {err}"}],
                "logs": [], "sample": [], "users": [], "stats": {}, "static": static}
    result = json.loads(out[idx + len(MARKER):].strip().splitlines()[0])
    result["checks"] = [static_check] + result.get("checks", [])
    result["static"] = static
    if result.get("error"):
        result["passed"] = False
    return result
