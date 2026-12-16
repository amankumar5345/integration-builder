"""Fetch API documentation and condense it to what matters for a users/usage connector.

Handles three inputs: a docs web page, an OpenAPI/Swagger spec (JSON or YAML), or pasted text.
Long docs are reduced with keyword-scored retrieval so the model sees the relevant parts.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
from urllib.parse import urlparse

import httpx
import yaml
from bs4 import BeautifulSoup

MAX_CHARS = int(os.environ.get("DOCS_MAX_CHARS", "60000"))
KEYWORDS = {
    "auth": 5, "token": 4, "bearer": 5, "oauth": 4, "api key": 5, "api_key": 5, "authorization": 5, "scope": 3,
    "user": 4, "users": 4, "member": 4, "membership": 4, "seat": 4, "license": 4, "account": 2,
    "pagination": 5, "page": 3, "cursor": 4, "next": 2, "offset": 3, "limit": 2, "page_token": 5,
    "rate limit": 5, "429": 4, "retry-after": 4, "activity": 4, "last_login": 5, "login": 3, "usage": 4,
    "event": 2, "audit": 3, "error": 2, "base url": 5, "status": 1, "role": 2,
}


class DocsError(Exception):
    pass


def _check_url_safe(url: str) -> None:
    """SSRF guard: refuse internal addresses unless explicitly allowed (local demo)."""
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        raise DocsError("Only http(s) URLs are allowed")
    host = p.hostname or ""
    if os.environ.get("ALLOW_LOCAL_DOCS", "1") == "1" and host in ("localhost", "127.0.0.1"):
        return
    try:
        for info in socket.getaddrinfo(host, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise DocsError(f"Refusing to fetch internal address {ip} (SSRF protection)")
    except socket.gaierror:
        raise DocsError(f"Could not resolve host '{host}'")


def fetch(url: str) -> tuple[str, str]:
    _check_url_safe(url)
    try:
        r = httpx.get(url, timeout=25, follow_redirects=True,
                      headers={"User-Agent": "IntegrationBuilder/1.0 (docs reader)"})
    except httpx.HTTPError as e:
        raise DocsError(f"Could not fetch docs: {e}")
    if r.status_code >= 400:
        raise DocsError(f"Docs URL returned HTTP {r.status_code}")
    return r.text[:5_000_000], r.headers.get("content-type", "")


def _try_spec(raw: str) -> dict | None:
    s = raw.lstrip()
    try:
        data = json.loads(s) if s.startswith("{") else yaml.safe_load(s) if ("openapi:" in s[:300] or "swagger:" in s[:300]) else None
    except Exception:
        return None
    if isinstance(data, dict) and ("openapi" in data or "swagger" in data) and "paths" in data:
        return data
    return None


def _condense_spec(spec: dict) -> str:
    out = []
    info = spec.get("info", {})
    out.append(f"API: {info.get('title', '')} {info.get('version', '')}")
    servers = [s.get("url") for s in spec.get("servers", []) if isinstance(s, dict)]
    if spec.get("host"):
        servers.append(f"{(spec.get('schemes') or ['https'])[0]}://{spec['host']}{spec.get('basePath', '')}")
    out.append(f"Base URL(s): {', '.join(servers) or 'not specified'}")
    sec = (spec.get("components") or {}).get("securitySchemes") or spec.get("securityDefinitions") or {}
    for name, s in sec.items():
        out.append(f"Security scheme '{name}': {json.dumps(s)[:600]}")
    for path, ops in (spec.get("paths") or {}).items():
        if not isinstance(ops, dict):
            continue
        for method, op in ops.items():
            if method.lower() != "get" or not isinstance(op, dict):
                continue
            text = f"{path} {op.get('summary', '')} {op.get('description', '')} {' '.join(op.get('tags', []))}".lower()
            if not any(k in text for k in ("user", "member", "seat", "licen", "activ", "login", "audit", "event", "usage", "me", "account", "org")):
                continue
            params = [f"{p.get('name')}({p.get('in')}{', required' if p.get('required') else ''})"
                      for p in op.get("parameters", []) if isinstance(p, dict) and "name" in p]
            out.append(f"\nGET {path}\n  summary: {op.get('summary', '')}\n  description: {(op.get('description') or '')[:600]}\n"
                       f"  params: {', '.join(params)}")
            resp = (op.get("responses") or {}).get("200") or {}
            schema = json.dumps(resp)[:1200]
            out.append(f"  200 response: {schema}")
    return "\n".join(out)


def _html_to_text(raw: str) -> str:
    soup = BeautifulSoup(raw, "html.parser")
    for t in soup(["script", "style", "noscript", "svg", "footer"]):
        t.decompose()
    text = soup.get_text("\n")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def _select_relevant(text: str, budget: int) -> str:
    if len(text) <= budget:
        return text
    chunks = [c for c in re.split(r"\n\s*\n", text) if c.strip()]
    scored = []
    for i, c in enumerate(chunks):
        low = c.lower()
        score = sum(w * low.count(k) for k, w in KEYWORDS.items()) / (1 + len(c) / 1500)
        scored.append((score, i, c))
    keep, used = set(), 0
    for score, i, c in sorted(scored, reverse=True):
        if used + len(c) > budget:
            continue
        keep.add(i)
        used += len(c) + 2
    return "\n\n".join(chunks[i] for i in sorted(keep))


def ingest(source_url: str = "", pasted_text: str = "", max_chars: int | None = None) -> dict:
    warnings: list[str] = []
    kind = "text"
    if pasted_text.strip():
        raw, ctype = pasted_text, "text/plain"
    elif source_url.strip():
        raw, ctype = fetch(source_url.strip())
    else:
        raise DocsError("Provide a docs URL or paste the documentation text")

    spec = _try_spec(raw)
    if spec:
        kind, text = "openapi", _condense_spec(spec)
    elif "html" in ctype or raw.lstrip().lower().startswith(("<!doctype", "<html")):
        kind, text = "html", _html_to_text(raw)
    else:
        text = raw
    full_len = len(text)
    if kind == "html" and full_len < 800:
        warnings.append("Very little text was found on this page. It may be rendered with JavaScript. "
                        "Paste the documentation text, or give the URL of the OpenAPI spec instead.")
    condensed = _select_relevant(text, max_chars or MAX_CHARS)
    if len(condensed) < full_len:
        warnings.append(f"Docs were long ({full_len:,} chars); kept the {len(condensed):,} most relevant characters.")
    return {"kind": kind, "text": condensed, "full_chars": full_len, "used_chars": len(condensed), "warnings": warnings}
