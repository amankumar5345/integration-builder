"""SafeHttpClient: the only way generated code is allowed to talk to the network.

Platform guarantees (enforced here, not trusted to the AI):
  * read-only: only GET (and HEAD) requests; anything else is blocked and recorded
  * domain allowlist: requests to any other host are blocked
  * timeouts, request budget, response-size cap
  * automatic retry with backoff on 429 (honours Retry-After) and 5xx
  * structured request log with secrets redacted
"""
from __future__ import annotations

import json
import time
from typing import Any, Callable, Optional
from urllib.parse import urljoin, urlparse

import httpx


class PolicyViolation(Exception):
    """Raised when code tries to do something the sandbox policy forbids."""


class HttpError(Exception):
    def __init__(self, status: int, url: str, body: str = ""):
        self.status = status
        self.url = url
        self.body = body[:500]
        super().__init__(f"HTTP {status} for {url}: {self.body[:200]}")


class HttpResponse:
    def __init__(self, status: int, headers: dict, content: bytes, url: str):
        self.status = status
        self.status_code = status
        self.headers = headers
        self.content = content
        self.url = url

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.content or b"null")

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def raise_for_status(self) -> None:
        if not self.ok:
            raise HttpError(self.status, self.url, self.text)


class SafeHttpClient:
    MAX_BODY = 10 * 1024 * 1024

    def __init__(
        self,
        base_url: str,
        allowed_hosts: list[str],
        log: Callable[[str, str], None],
        redact: list[str] | None = None,
        timeout: float = 15.0,
        max_requests: int = 500,
        max_retries: int = 3,
        max_retry_wait: float = 10.0,
    ):
        self.base_url = base_url.rstrip("/") + "/"
        self.allowed_hosts = {h.lower() for h in allowed_hosts}
        self.default_headers: dict[str, str] = {}
        self.default_params: dict[str, str] = {}
        self._log = log
        self._redact = [r for r in (redact or []) if r and len(r) >= 4]
        self.timeout = timeout
        self.max_requests = max_requests
        self.max_retries = max_retries
        self.max_retry_wait = max_retry_wait
        self._client = httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False)
        self.stats = {"requests": 0, "retries": 0, "blocked": 0, "bytes": 0, "status_counts": {}}
        self.violations: list[str] = []
        self.history: list[dict] = []  # url, status, json (for pagination checks)

    # -- helpers -----------------------------------------------------------
    def redact(self, s: str) -> str:
        for secret in self._redact:
            s = s.replace(secret, "***REDACTED***")
        return s

    def _resolve(self, path_or_url: str) -> str:
        if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
            return path_or_url
        return urljoin(self.base_url, path_or_url.lstrip("/"))

    def _check_host(self, url: str) -> None:
        host = (urlparse(url).hostname or "").lower()
        if host not in self.allowed_hosts:
            self.stats["blocked"] += 1
            msg = f"Blocked request to non-allowlisted host '{host}'"
            self.violations.append(msg)
            raise PolicyViolation(msg)

    # -- public API ----------------------------------------------------------
    def request(self, method: str, path_or_url: str, **kwargs: Any) -> HttpResponse:
        method = method.upper()
        if method not in ("GET", "HEAD"):
            self.stats["blocked"] += 1
            msg = f"Blocked {method} {path_or_url}: connectors are read-only (GET only)"
            self.violations.append(msg)
            self._log("error", msg)
            raise PolicyViolation(msg)
        return self._send(method, path_or_url, **kwargs)

    def get(self, path_or_url: str, params: Optional[dict] = None, headers: Optional[dict] = None) -> HttpResponse:
        return self._send("GET", path_or_url, params=params, headers=headers)

    def post(self, *a: Any, **k: Any) -> HttpResponse:  # noqa: D401 - explicit block
        return self.request("POST", *a, **k)

    def put(self, *a: Any, **k: Any) -> HttpResponse:
        return self.request("PUT", *a, **k)

    def patch(self, *a: Any, **k: Any) -> HttpResponse:
        return self.request("PATCH", *a, **k)

    def delete(self, *a: Any, **k: Any) -> HttpResponse:
        return self.request("DELETE", *a, **k)

    def _send(self, method: str, path_or_url: str, params: Optional[dict] = None,
              headers: Optional[dict] = None) -> HttpResponse:
        url = self._resolve(path_or_url)
        self._check_host(url)
        merged_params = {**self.default_params, **(params or {})}
        merged_params = {k: v for k, v in merged_params.items() if v is not None}
        if merged_params:  # keep any query already in the URL (e.g. a full "next page" link) and add ours
            url = str(httpx.URL(url).copy_merge_params(merged_params))
        merged_headers = {**self.default_headers, **(headers or {})}

        attempt = 0
        while True:
            if self.stats["requests"] >= self.max_requests:
                raise PolicyViolation(f"Request budget exceeded ({self.max_requests} requests)")
            self.stats["requests"] += 1
            t0 = time.monotonic()
            try:
                r = self._client.request(method, url, headers=merged_headers)
            except httpx.TimeoutException:
                if attempt < self.max_retries:
                    attempt += 1
                    self.stats["retries"] += 1
                    self._log("warn", f"Timeout on {method} {self.redact(url)}; retry {attempt}/{self.max_retries}")
                    time.sleep(min(2 ** attempt, self.max_retry_wait))
                    continue
                raise HttpError(0, self.redact(url), "timeout")
            except httpx.HTTPError as e:
                raise HttpError(0, self.redact(url), f"network error: {type(e).__name__}")
            ms = int((time.monotonic() - t0) * 1000)
            content = r.content[: self.MAX_BODY]
            self.stats["bytes"] += len(content)
            sc = self.stats["status_counts"]
            sc[str(r.status_code)] = sc.get(str(r.status_code), 0) + 1
            shown = self.redact(str(r.request.url))
            self._log("info", f"{method} {shown} -> {r.status_code} ({ms} ms)")

            retryable = r.status_code == 429 or 500 <= r.status_code < 600
            if retryable and attempt < self.max_retries:
                attempt += 1
                self.stats["retries"] += 1
                wait = self._retry_after(r.headers.get("retry-after"), attempt)
                self._log("warn", f"Got {r.status_code}; waiting {wait:.1f}s then retry {attempt}/{self.max_retries}")
                time.sleep(wait)
                continue

            resp = HttpResponse(r.status_code, {k.lower(): v for k, v in r.headers.items()}, content, shown)
            entry: dict[str, Any] = {"url": shown, "path": urlparse(url).path, "status": r.status_code,
                                     "link": r.headers.get("link", "")}
            try:
                entry["json"] = resp.json()
            except Exception:
                entry["json"] = None
            self.history.append(entry)
            return resp

    def _retry_after(self, header: Optional[str], attempt: int) -> float:
        if header:
            try:
                return max(0.0, min(float(header), self.max_retry_wait))
            except ValueError:
                pass
        return min(0.5 * (2 ** attempt), self.max_retry_wait)

    def close(self) -> None:
        self._client.close()
