"""Demo mode: scripted model responses for the bundled mock Calendly API.

This lets anyone run the full flow with no API key. The responses are written by
hand to show realistic behaviour, including:
  * one claim the docs do NOT support (rate limit number) -> caught by the grounding check
  * a first code attempt with two real-world bugs -> caught by sandbox tests -> repaired
The UI labels demo mode clearly. Set LLM_PROVIDER to anthropic/openai for real generation.
"""
from __future__ import annotations

import json
import os
import re
import time

from .llm import LLMError, LLMResult

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo")


def _read(name: str) -> str:
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


def _profile(base_url: str) -> dict:
    return {
        "app_name": "Calendly",
        "base_url": base_url,
        "auth": {"type": "bearer", "header_name": "Authorization", "query_param": None, "prefix": "Bearer",
                 "notes": "Personal access token or OAuth 2.0 access token sent as a Bearer token.",
                 "confidence": 0.95, "evidence": "Send the token in the Authorization header using the Bearer scheme"},
        "required_scopes": [
            {"scope": "users:read", "why": "List organization members",
             "evidence": "For read-only integrations, request only the users:read and scheduled_events:read scopes."},
            {"scope": "scheduled_events:read", "why": "Read meetings to measure seat usage",
             "evidence": "For read-only integrations, request only the users:read and scheduled_events:read scopes."},
        ],
        "pagination": {"style": "cursor", "items_field": "collection", "page_size_param": "count", "max_page_size": 100,
                       "cursor_param": "page_token", "next_field": "pagination.next_page_token",
                       "notes": "Pass pagination.next_page_token as page_token until it is null.", "confidence": 0.95,
                       "evidence": "To get the next page, pass the value of pagination.next_page_token as the page_token query parameter."},
        "rate_limits": {"description": "100 requests per minute per token; 429 with Retry-After when exceeded.",
                        "retry_after_header": True, "confidence": 0.85,
                        "evidence": "The rate limit is 100 requests per minute per token."},
        "endpoints": [
            {"purpose": "current_user", "method": "GET", "path": "/users/me", "required_params": [],
             "description": "Current user; resource.current_organization gives the organization URI.",
             "confidence": 0.95, "evidence": "Returns basic information about the current user."},
            {"purpose": "list_users", "method": "GET", "path": "/organization_memberships",
             "required_params": ["organization"], "description": "All members of the organization with role and nested user.",
             "confidence": 0.95, "evidence": "Lists the members of an organization."},
            {"purpose": "usage", "method": "GET", "path": "/scheduled_events",
             "required_params": ["organization", "min_start_time"],
             "description": "Organization-wide meetings; each has event_memberships[].user (the host).",
             "confidence": 0.9,
             "evidence": "Scheduled events are the best signal of whether a seat is being used: a member with no events in the last 30 days is likely inactive."},
        ],
        "field_mapping": {"external_id": "user.uri", "email": "user.email", "name": "user.name", "role": "role",
                          "status": "constant 'active' (memberships are active members)", "created_at": "user.created_at",
                          "last_active_at": "latest scheduled_events.start_time where the user is a host",
                          "usage_events_30d": "count of scheduled_events in last 30 days per host"},
        "usage_strategy": "Fetch all organization events from the last 30 days in one paginated call and count them per host. "
                          "Members with zero events are candidates for license reclamation.",
        "warnings": ["Organization-wide scheduled_events requires an admin token."],
        "open_questions": ["Should invited-but-not-joined members (organization_invitations) also be counted as seats?"],
    }


def respond(system: str, user: str) -> LLMResult:
    if "TASK:" not in system:
        return LLMResult(text="OK", model="demo-scripted")
    time.sleep(1.2)  # feels like a model call
    if "TASK:PROFILE" in system:
        if "Calendly API v2 (mock" not in user:
            raise LLMError("Demo mode only works with the bundled mock Calendly docs "
                           "(http://localhost:8801/api-docs). To analyse other APIs, open AI setup and choose a free provider such as Google Gemini.")
        m = re.search(r"base URL\s+(https?://[^\s.]+(?::\d+)?)", user)
        base = m.group(1) if m else "http://localhost:8801"
        return LLMResult(text=json.dumps(_profile(base)), model="demo-scripted", input_tokens=len(user) // 4,
                         output_tokens=1400)
    if "TASK:REPAIR" in system:
        text = ("```python\n" + _read("connector_fixed.py") + "```\n## What changed\n"
                "- Pagination read `next_page_token` from the top level of the response; it lives in "
                "`pagination.next_page_token`, so only the first page was fetched. Fixed.\n"
                "- 401/403 responses escaped as raw HttpError. The `_get` helper now maps them to AuthError "
                "(and 429/404/other errors to RateLimitError/ConnectorError) with the API's error message.")
        return LLMResult(text=text, model="demo-scripted", input_tokens=len(user) // 4, output_tokens=1900)
    if "TASK:CODEGEN" in system:
        text = ("```python\n" + _read("connector_v1.py") + "```\n## Explanation\n"
                "- Auth: Bearer token from `self.secrets['api_token']`, verified with `GET /users/me`, which also "
                "gives the organization URI.\n"
                "- Users: `GET /organization_memberships?organization=<uri>` with cursor pagination (`page_token`).\n"
                "- Usage: one org-wide `GET /scheduled_events` call for the last 30 days, counted per host. This is "
                "far cheaper than one call per user.\n"
                "- Each member maps to UnifiedUser with `external_id = user.uri`.\n"
                "- Retries for 429/5xx are handled by the platform client.")
        return LLMResult(text=text, model="demo-scripted", input_tokens=len(user) // 4, output_tokens=1800)
    return LLMResult(text="OK", model="demo-scripted")  # connection test
