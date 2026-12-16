"""Regression tests: full next-page URLs keep their query, and Link-header pagination is verified."""
import os
import re
import subprocess
import sys
import time

import httpx
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app.pipeline.sandbox import run_connector  # noqa: E402

BASE = "http://localhost:8802"
TOKEN = "ghp_testtoken1234567890abcdef"
HINT = {"users_path": "/orgs/{org}/members", "next_fields": [], "style": "link_header"}
GOOD = open(os.path.join(ROOT, "tests", "fixtures_github_connector.py")).read()


@pytest.fixture(scope="module", autouse=True)
def link_mock():
    p = subprocess.Popen([sys.executable, "-m", "mock_apis.link_mock"], cwd=ROOT)
    for _ in range(50):
        try:
            httpx.get(BASE + "/user/orgs", timeout=1, trust_env=False)
            break
        except Exception:
            time.sleep(0.2)
    yield
    p.terminate()


def run(code):
    return run_connector(code, app_name="GitHub", base_url=BASE, secrets={"api_token": TOKEN}, config={},
                         want_usage=False, pagination_hint=HINT)


def test_link_header_pagination_fetches_every_page():
    r = run(GOOD)
    assert r["passed"], [c for c in r["checks"] if c["status"] == "fail"]
    pag = next(c for c in r["checks"] if c["id"] == "pagination")
    assert pag["status"] == "pass" and "3 page(s)" in pag["detail"]
    assert any("73 raw records" in c["detail"] for c in r["checks"] if c["id"] == "fetch_users")


def test_stopping_after_first_page_is_caught():
    first_page_only = GOOD.replace("url, params = self._next(r.headers.get(\"link\", \"\")), None", "url = None")
    assert first_page_only != GOOD
    r = run(first_page_only)
    pag = next(c for c in r["checks"] if c["id"] == "pagination")
    assert not r["passed"] and pag["status"] == "fail" and "rel=" in pag["detail"]
