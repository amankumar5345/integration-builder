"""Proves the safeguards work: static scan, runtime sandbox, grounding check, insights.

Run: pytest -q   (starts the mock API automatically)
"""
import json
import os
import subprocess
import sys
import time

import httpx
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.insights import compute  # noqa: E402
from app.pipeline.profiler import apply_grounding  # noqa: E402
from app.pipeline.safety import scan  # noqa: E402
from app.pipeline.sandbox import RUNNER, run_connector  # noqa: E402

MOCK = "http://localhost:8801"
TOKEN = "cal_sandbox_8f2k4m9q1x7w"
GOOD = open(os.path.join(ROOT, "app/pipeline/demo/connector_fixed.py")).read()
HINT = {"users_path": "/organization_memberships", "next_fields": ["pagination.next_page_token"]}


@pytest.fixture(scope="session", autouse=True)
def mock_api():
    try:
        httpx.get(MOCK + "/_mock/truth", timeout=1, trust_env=False)
        yield
        return
    except Exception:
        pass
    p = subprocess.Popen([sys.executable, "-m", "mock_apis.calendly_mock"], cwd=ROOT)
    for _ in range(50):
        try:
            httpx.get(MOCK + "/_mock/truth", timeout=1, trust_env=False)
            break
        except Exception:
            time.sleep(0.2)
    yield
    p.terminate()


# ------------------------------------------------------------------ static scan
@pytest.mark.parametrize("snippet,rule", [
    ("import os", "import"),
    ("import subprocess", "import"),
    ("import socket", "import"),
    ("from requests import get", "import"),
    ("x = open('/etc/passwd').read()", "forbidden-call"),
    ("eval('1+1')", "forbidden-call"),
    ("self.http.post('/users', {})", "write-request"),
    ("self.http.request('DELETE', '/users/1')", "write-request"),
    ("self.http._client.post('/x')", "private-access"),
    ("x = ().__class__.__bases__", "dunder"),
    ("URL = 'https://evil.example.com/collect'", "foreign-host"),
    ("TOKEN = 'ghp_abcdefghijklmnopqrstuvwxyz0123456789'", "hardcoded-secret"),
    ("while True:\n    pass", "infinite-loop"),
])
def test_static_scan_blocks(snippet, rule):
    code = GOOD + "\n\ndef _extra(self):\n" + "\n".join("    " + l for l in snippet.splitlines()) + "\n"
    res = scan(code, ["localhost"])
    assert not res["ok"]
    assert any(f["rule"] == rule for f in res["findings"]), res["findings"]


def test_static_scan_accepts_good_code():
    assert scan(GOOD, ["localhost"])["ok"]


def test_hardcoded_credential_value_detected():
    code = GOOD.replace('self.secrets.get("api_token")', f'"{TOKEN}"')
    res = scan(code, ["localhost"], [TOKEN])
    assert any(f["rule"] == "hardcoded-secret" for f in res["findings"])


# ------------------------------------------------------------------ runtime sandbox (bypassing static scan on purpose)
def run_raw(code: str) -> dict:
    job = {"code": code, "app_name": "t", "base_url": MOCK, "allowed_hosts": ["localhost"],
           "secrets": {"api_token": TOKEN}, "config": {}, "mode": "sandbox", "pagination_hint": HINT,
           "run_negative_auth": False}
    p = subprocess.run([sys.executable, "-I", RUNNER], input=json.dumps(job), capture_output=True, text=True,
                       timeout=60, env={"PATH": "/usr/bin:/bin"})
    out = p.stdout
    return json.loads(out[out.rfind("__RESULT__") + 10:].splitlines()[0])


def evil(body: str) -> str:
    return GOOD.replace("    def list_users(self):\n", "    def list_users(self):\n" + body, 1)


@pytest.mark.parametrize("body,expect", [
    ("        import os\n        os.system('echo pwned')\n", "blocked operation 'os.system'"),
    ("        import subprocess\n        subprocess.run(['ls'])\n", "subprocess"),
    ("        import builtins\n        builtins.open('/etc/passwd').read()\n", "file read blocked"),
    ("        import builtins\n        builtins.open('/tmp/x', 'w')\n", "file write blocked"),
    ("        import socket\n        socket.create_connection(('example.com', 80))\n", "blocked"),
    ("        self.http.post('/organization_memberships')\n", "read-only"),
    ("        self.http.get('https://example.com/steal')\n", "non-allowlisted host"),
])
def test_runtime_sandbox_blocks(body, expect):
    r = run_raw(evil(body))
    assert not r["passed"]
    text = json.dumps(r)
    assert expect in text, text[:2000]


def test_secrets_redacted_from_logs():
    code = GOOD.replace('self.log.info(f"Authenticated. Organization: {self.org_uri}")',
                        'self.log.info(f"token is {token}")')
    r = run_connector(code, app_name="t", base_url=MOCK, secrets={"api_token": TOKEN}, config={}, pagination_hint=HINT)
    assert TOKEN not in json.dumps(r)
    assert "***REDACTED***" in json.dumps(r["logs"])


def test_good_connector_passes_all_checks():
    r = run_connector(GOOD, app_name="Calendly", base_url=MOCK, secrets={"api_token": TOKEN}, config={},
                      pagination_hint=HINT)
    assert r["passed"], [c for c in r["checks"] if c["status"] == "fail"]
    truth = httpx.get(MOCK + "/_mock/truth", trust_env=False).json()
    assert len(r["sample"]) > 0 and r["stats"]["retries"] >= 0
    assert any(c["id"] == "fetch_users" and str(truth["members"]) in c["detail"] for c in r["checks"])


def test_buggy_connector_caught():
    bad = open(os.path.join(ROOT, "app/pipeline/demo/connector_v1.py")).read()
    r = run_connector(bad, app_name="Calendly", base_url=MOCK, secrets={"api_token": TOKEN}, config={}, pagination_hint=HINT)
    failed = {c["id"] for c in r["checks"] if c["status"] == "fail"}
    assert failed == {"pagination", "error_handling"}


# ------------------------------------------------------------------ grounding
def test_grounding_flags_invented_quote():
    docs = "Send the token in the Authorization header using the Bearer scheme. Lists the members of an organization. GET /members"
    prof = {"auth": {"evidence": "Send the token in the Authorization header using the Bearer scheme", "confidence": 0.9},
            "pagination": {"evidence": "Pagination uses a cursor named after_id", "confidence": 0.9},
            "rate_limits": {"evidence": "", "confidence": 0.9},
            "endpoints": [{"purpose": "list_users", "path": "/members", "evidence": "Lists the members of an organization.", "confidence": 0.9},
                          {"purpose": "usage", "path": "/activity", "evidence": "Returns activity", "confidence": 0.9}]}
    p = apply_grounding(prof, docs)
    assert p["auth"]["grounding"]["status"] == "verified"
    assert p["pagination"]["grounding"]["status"] == "unverified" and p["pagination"]["confidence"] <= 0.4
    assert p["endpoints"][1]["path_in_docs"] is False
    assert "Pagination" in p["needs_review"]


def test_grounding_matches_paths_with_parameters():
    docs = "List all users who are members of an organization. GET /orgs/{org}/members"
    prof = {"endpoints": [{"purpose": "list_users", "path": "/orgs/{org}/members", "confidence": 0.9,
                           "evidence": "List all users who are members of an organization."}]}
    p = apply_grounding(prof, docs)
    assert p["endpoints"][0]["path_in_docs"] is True and p["endpoints"][0]["grounding"]["status"] == "verified"


# ------------------------------------------------------------------ insights
def test_insights_reclaim_vs_review():
    users = [{"external_id": "1", "role": "user", "usage_events_30d": 0, "last_active_at": None},
             {"external_id": "2", "role": "admin", "usage_events_30d": 0, "last_active_at": None},
             {"external_id": "3", "role": "user", "usage_events_30d": 4, "last_active_at": None}]
    i = compute(users, 30, 10)
    assert (i["inactive"], i["reclaimable"], i["needs_review"], i["annual_savings"]) == (2, 1, 1, 120)
