"""Static safety scan of AI-generated connector code (runs before any execution)."""
from __future__ import annotations

import ast
import math
import re
from collections import Counter
from urllib.parse import urlparse

ALLOWED_IMPORTS = {
    "runtime", "typing", "datetime", "re", "math", "itertools", "json", "urllib.parse",
    "dataclasses", "collections", "email.utils", "__future__",
}
FORBIDDEN_CALLS = {
    "eval", "exec", "compile", "open", "__import__", "globals", "locals", "vars", "breakpoint",
    "input", "exit", "quit", "memoryview", "setattr", "delattr",
}
WRITE_METHODS = {"post", "put", "patch", "delete"}
ALLOWED_DUNDERS = {"__init__", "__name__", "__future__"}
TOKEN_PATTERNS = [
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}"), "looks like a JWT access token"),
    (re.compile(r"\b(sk|pk|rk)[-_](live|test)?[-_]?[A-Za-z0-9]{16,}"), "looks like an API secret key"),
    (re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"), "looks like a Slack token"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "looks like a GitHub token"),
]
MAX_CODE_CHARS = 30_000


def _entropy(s: str) -> float:
    c = Counter(s)
    return -sum(n / len(s) * math.log2(n / len(s)) for n in c.values())


def scan(code: str, allowed_hosts: list[str], secret_values: list[str] | None = None) -> dict:
    findings: list[dict] = []

    def add(sev: str, rule: str, line: int, msg: str) -> None:
        findings.append({"severity": sev, "rule": rule, "line": line, "message": msg})

    if len(code) > MAX_CODE_CHARS:
        add("error", "size", 0, f"Code is {len(code)} characters; limit is {MAX_CODE_CHARS}")
    for s in secret_values or []:
        if s and len(s) >= 6 and s in code:
            add("error", "hardcoded-secret", 0, "A credential value is hard-coded in the code. Use self.secrets instead.")

    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        add("error", "syntax", e.lineno or 0, f"Syntax error: {e.msg}")
        return {"ok": False, "findings": findings}

    allowed = {h.lower() for h in allowed_hosts}
    has_connector = False
    for node in ast.walk(tree):
        ln = getattr(node, "lineno", 0)
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in ALLOWED_IMPORTS:
                    add("error", "import", ln, f"Import of '{a.name}' is not allowed (network/files/processes must go through the runtime)")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level or mod not in ALLOWED_IMPORTS:
                add("error", "import", ln, f"Import from '{mod}' is not allowed")
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in FORBIDDEN_CALLS:
                add("error", "forbidden-call", ln, f"Call to '{f.id}()' is not allowed")
            if isinstance(f, ast.Name) and f.id == "getattr" and len(node.args) > 1:
                a1 = node.args[1]
                if not (isinstance(a1, ast.Constant) and isinstance(a1.value, str) and not a1.value.startswith("_")):
                    add("error", "forbidden-call", ln, "getattr() is only allowed with a literal, non-private attribute name")
            if isinstance(f, ast.Attribute) and f.attr in WRITE_METHODS and _is_http(f.value):
                add("error", "write-request", ln, f"http.{f.attr}() is a write request; connectors must be read-only")
            if isinstance(f, ast.Attribute) and f.attr == "request" and _is_http(f.value) and node.args:
                m = node.args[0]
                if not (isinstance(m, ast.Constant) and str(m.value).upper() in ("GET", "HEAD")):
                    add("error", "write-request", ln, "http.request() must use a literal 'GET' method")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr not in ALLOWED_DUNDERS:
                add("error", "dunder", ln, f"Access to '{node.attr}' is not allowed")
            elif node.attr.startswith("_") and not (isinstance(node.value, ast.Name) and node.value.id in ("self", "cls")):
                add("error", "private-access", ln,
                    f"Access to private attribute '{node.attr}' of another object is not allowed (e.g. self.http internals)")
        elif isinstance(node, ast.Name) and node.id.startswith("__") and node.id not in ALLOWED_DUNDERS:
            add("error", "dunder", ln, f"Use of '{node.id}' is not allowed")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            v = node.value
            for m in re.finditer(r"https?://[^\s\"'<>]+", v):
                host = (urlparse(m.group(0)).hostname or "").lower()
                if host and host not in allowed:
                    add("error", "foreign-host", ln, f"URL to non-allowlisted host '{host}'")
            for pat, why in TOKEN_PATTERNS:
                if pat.search(v):
                    add("error", "hardcoded-secret", ln, f"String literal {why}; credentials must come from self.secrets")
            if len(v) >= 32 and " " not in v and "/" not in v and _entropy(v) > 4.2:
                add("warning", "possible-secret", ln, "High-entropy string literal; make sure this is not a credential")
        elif isinstance(node, ast.ClassDef) and node.name == "Connector":
            bases = [b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in node.bases]
            if "BaseConnector" in bases:
                has_connector = True
        elif isinstance(node, ast.While) and isinstance(node.test, ast.Constant) and node.test.value is True:
            if not any(isinstance(n, (ast.Break, ast.Return)) for n in ast.walk(node)):
                add("error", "infinite-loop", ln, "`while True` loop with no break/return")

    if not has_connector:
        add("error", "contract", 0, "Code must define `class Connector(BaseConnector)`")
    return {"ok": not any(f["severity"] == "error" for f in findings), "findings": findings}


def _is_http(node: ast.AST) -> bool:
    # matches self.http or http
    return (isinstance(node, ast.Attribute) and node.attr == "http") or (isinstance(node, ast.Name) and node.id == "http")
