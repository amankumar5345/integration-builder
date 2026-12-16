"""End-to-end smoke test of the full flow against the running app (port 8800) and mock API (port 8801).

    python -m mock_apis.calendly_mock &      # terminal 1
    uvicorn app.main:app --port 8800 &       # terminal 2 (LLM_PROVIDER=demo works)
    python tests/e2e_flow.py
"""
import time

import httpx

c = httpx.Client(base_url="http://localhost:8800", trust_env=False, timeout=60)


def wait(j):
    while True:
        r = c.get(f"/api/jobs/{j}").json()
        if r["status"] != "running":
            return r
        time.sleep(0.5)


print(c.get("/api/config").json())
r = wait(c.post("/api/connectors", json={"source_url": "http://localhost:8801/api-docs"}).json()["job_id"])
print("analyze:", r["status"], r["error"], r["result"])
cid = r["result"]["connector_id"]
prof = c.get(f"/api/connectors/{cid}").json()["profile"]
print("needs review before:", prof["needs_review"])
prof["rate_limits"]["human_confirmed"] = True
res = c.put(f"/api/connectors/{cid}/profile", json={"profile": prof, "selections": {"users": True, "usage": True}}).json()
print("needs review after:", res["profile"]["needs_review"])
print(c.post(f"/api/connectors/{cid}/credentials", json={"env": "sandbox", "base_url": "http://localhost:8801",
                                                         "secrets": {"api_token": "cal_sandbox_8f2k4m9q1x7w"}}).json())
r = wait(c.post(f"/api/connectors/{cid}/generate", json={}).json()["job_id"])
print("generate:", r["status"], r["error"], r["result"])
v = c.get(f"/api/connectors/{cid}/versions/1").json()
for a in v["attempts"]:
    print("  attempt", a["n"], "passed" if a["passed"] else "failed",
          [(ch["id"], ch["status"]) for ch in a["checks"] if ch["status"] != "pass"])
print(c.post(f"/api/connectors/{cid}/approve", json={"version": 1, "approver": "Asha", "reviewed_code": True}).json())
print(c.post(f"/api/connectors/{cid}/credentials", json={"env": "production", "base_url": "http://localhost:8801",
                                                         "secrets": {"api_token": "cal_prod_3h7n2v5b8z4c"}}).json())
r = wait(c.post(f"/api/connectors/{cid}/sync", json={}).json()["job_id"])
print("sync:", r["status"], r["error"], {k: r["result"][k] for k in ("ok", "records", "alerts")})
ins = c.get(f"/api/connectors/{cid}/insights").json()
print({k: ins[k] for k in ("source", "total_seats", "active", "inactive", "reclaimable", "needs_review",
                           "utilization_pct", "annual_savings")})
truth = httpx.get("http://localhost:8801/_mock/truth", trust_env=False).json()
print("ground truth:", truth)
assert ins["total_seats"] == truth["members"], "seat count mismatch"
assert ins["inactive"] == truth["inactive_30d"], "inactive count mismatch"
print(c.get("/api/metrics").json())
print([a["action"] for a in c.get("/api/audit").json()])
print("E2E OK")
