"""A local mock of the Calendly API v2 (users + scheduled events), for offline demos and tests.

It behaves like a real SaaS API on purpose:
  * Bearer-token auth (401 on a bad token)
  * cursor pagination via `page_token` with a `pagination.next_page_token` field
  * rate limiting: occasional 429 responses with a Retry-After header
  * a transient 503 error
  * read-only tokens: write methods return 403

Run:  python -m mock_apis.calendly_mock     (serves on http://localhost:8801)
"""
from __future__ import annotations

import base64
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

SANDBOX_TOKEN = "cal_sandbox_8f2k4m9q1x7w"
PROD_TOKEN = "cal_prod_3h7n2v5b8z4c"
PORT = int(os.environ.get("MOCK_PORT", "8801"))
BASE = os.environ.get("MOCK_BASE", f"http://localhost:{PORT}")
CHAOS = os.environ.get("MOCK_CHAOS", "1") == "1"

app = FastAPI(title="Mock Calendly API", docs_url=None, redoc_url=None)
_state = {"n": 0}

# --------------------------------------------------------------------------- data
rng = random.Random(42)
NOW = datetime.now(timezone.utc).replace(microsecond=0)
FIRST = ["Aarav", "Priya", "Rohan", "Ananya", "Vikram", "Sneha", "Arjun", "Isha", "Kabir", "Meera", "Dev", "Tara",
         "Neil", "Riya", "Kunal", "Zoya", "Aditya", "Nisha", "Rahul", "Pooja", "Sam", "Emma", "Liam", "Olivia", "Noah"]
LAST = ["Sharma", "Patel", "Iyer", "Reddy", "Gupta", "Nair", "Khan", "Das", "Mehta", "Rao", "Singh", "Joshi",
        "Kapoor", "Bose", "Chen", "Smith", "Garcia", "Lee"]
ORG_URI = f"{BASE}/organizations/ORG7Q2K"
USERS: list[dict] = []
MEMBERSHIPS: list[dict] = []
EVENTS: list[dict] = []
for i in range(57):
    uid = uuid.UUID(int=rng.getrandbits(128)).hex[:16].upper()
    fn, ln = rng.choice(FIRST), rng.choice(LAST)
    created = NOW - timedelta(days=rng.randint(60, 900))
    user = {
        "uri": f"{BASE}/users/{uid}", "name": f"{fn} {ln}", "slug": f"{fn}-{ln}-{i}".lower(),
        "email": f"{fn}.{ln}{i}@acme-corp.com".lower(), "timezone": "Asia/Kolkata",
        "created_at": created.isoformat().replace("+00:00", "Z"),
        "updated_at": (created + timedelta(days=5)).isoformat().replace("+00:00", "Z"),
        "current_organization": ORG_URI,
    }
    role = "owner" if i == 0 else ("admin" if i < 5 else "user")
    USERS.append(user)
    MEMBERSHIPS.append({
        "uri": f"{BASE}/organization_memberships/M{uid}", "role": role, "user": user,
        "organization": ORG_URI, "created_at": user["created_at"], "updated_at": user["updated_at"],
    })
    # activity profile: ~35% inactive
    r = rng.random()
    if r < 0.20:
        n_recent, old = 0, None  # never used
    elif r < 0.35:
        n_recent, old = 0, NOW - timedelta(days=rng.randint(45, 200))  # used long ago
    else:
        n_recent, old = rng.randint(1, 18), None
    times = [NOW - timedelta(days=rng.uniform(0.5, 29.5)) for _ in range(n_recent)]
    if old:
        times.append(old)
    for t in times:
        EVENTS.append({
            "uri": f"{BASE}/scheduled_events/E{uuid.UUID(int=rng.getrandbits(128)).hex[:12].upper()}",
            "name": rng.choice(["30 Minute Meeting", "Intro Call", "Demo", "1:1"]), "status": "active",
            "start_time": t.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "end_time": (t + timedelta(minutes=30)).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "event_memberships": [{"user": user["uri"], "user_email": user["email"], "user_name": user["name"]}],
            "created_at": (t - timedelta(days=2)).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        })
EVENTS.sort(key=lambda e: e["start_time"], reverse=True)


# --------------------------------------------------------------------------- helpers
def err(status: int, title: str, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse({"title": title, "message": message}, status_code=status, headers=headers)


def auth_error(request: Request):
    h = request.headers.get("authorization", "")
    if not h.startswith("Bearer "):
        return err(401, "Unauthenticated", "The access token is missing")
    if h[7:] not in (SANDBOX_TOKEN, PROD_TOKEN):
        return err(401, "Unauthenticated", "The access token is invalid")
    return None


def chaos(request: Request):
    if not CHAOS:
        return None
    _state["n"] += 1
    n = _state["n"]
    if n % 11 == 4:
        return err(503, "Service Unavailable", "Temporary error, please retry")
    if n % 9 == 0:
        return err(429, "Too Many Requests", "Rate limit exceeded", headers={"Retry-After": "1"})
    return None


def tok(i: int) -> str:
    return base64.urlsafe_b64encode(f"offset:{i}".encode()).decode().rstrip("=")


def untok(t: str | None) -> int:
    if not t:
        return 0
    try:
        return int(base64.urlsafe_b64decode(t + "=" * (-len(t) % 4)).decode().split(":")[1])
    except Exception:
        return -1


def paginate(request: Request, items: list, path: str) -> JSONResponse:
    try:
        count = int(request.query_params.get("count", "20"))
    except ValueError:
        return err(400, "Invalid Argument", "count must be an integer")
    if not 1 <= count <= 100:
        return err(400, "Invalid Argument", "count must be between 1 and 100")
    start = untok(request.query_params.get("page_token"))
    if start < 0:
        return err(400, "Invalid Argument", "page_token is invalid")
    page = items[start:start + count]
    nxt = start + count if start + count < len(items) else None
    params = {k: v for k, v in request.query_params.items() if k != "page_token"}
    q = "&".join(f"{k}={v}" for k, v in params.items())
    return JSONResponse({
        "collection": page,
        "pagination": {
            "count": len(page),
            "next_page": f"{BASE}{path}?{q}&page_token={tok(nxt)}" if nxt is not None else None,
            "previous_page": None,
            "next_page_token": tok(nxt) if nxt is not None else None,
            "previous_page_token": None,
        },
    })


# --------------------------------------------------------------------------- routes
@app.middleware("http")
async def readonly_guard(request: Request, call_next):
    if request.url.path.startswith(("/users", "/organization", "/scheduled_events")) and request.method not in ("GET", "HEAD"):
        return err(403, "Permission Denied", "This token only has read scopes")
    return await call_next(request)


@app.get("/users/me")
def users_me(request: Request):
    if (e := auth_error(request)) or (e := chaos(request)):
        return e
    return {"resource": USERS[0]}


@app.get("/organization_memberships")
def memberships(request: Request):
    if (e := auth_error(request)) or (e := chaos(request)):
        return e
    org = request.query_params.get("organization")
    if not org:
        return err(400, "Invalid Argument", "organization or user parameter is required")
    if org != ORG_URI:
        return err(403, "Permission Denied", "You do not have access to this organization")
    return paginate(request, MEMBERSHIPS, "/organization_memberships")


@app.get("/scheduled_events")
def scheduled_events(request: Request):
    if (e := auth_error(request)) or (e := chaos(request)):
        return e
    org = request.query_params.get("organization")
    user = request.query_params.get("user")
    if not org and not user:
        return err(400, "Invalid Argument", "organization or user parameter is required")
    items = EVENTS
    if user:
        items = [ev for ev in items if any(m["user"] == user for m in ev["event_memberships"])]
    mn = request.query_params.get("min_start_time")
    if mn:
        items = [ev for ev in items if ev["start_time"] >= mn.replace("+00:00", "Z")]
    return paginate(request, items, "/scheduled_events")


@app.get("/api-docs", response_class=HTMLResponse)
def api_docs():
    with open(os.path.join(os.path.dirname(__file__), "calendly_docs.html"), encoding="utf-8") as f:
        return f.read().replace("{{BASE}}", BASE)


@app.get("/_mock/truth")
def truth():
    """Ground truth for tests/benchmarks: number of members and inactive users."""
    cutoff = (NOW - timedelta(days=30)).isoformat().replace("+00:00", "Z")
    active = {m["user"] for e in EVENTS if e["start_time"] >= cutoff for m in e["event_memberships"]}
    return {"members": len(MEMBERSHIPS), "inactive_30d": len(MEMBERSHIPS) - len(active)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
