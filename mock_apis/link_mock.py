"""Test-only mock of a GitHub-style API: Bearer auth, Link-header pagination (full next URLs), no usage data.

Run: python -m mock_apis.link_mock   (port 8802). Used by tests/test_link_pagination.py."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, HTMLResponse
import os
PORT = int(os.environ.get("LINK_MOCK_PORT", "8802"))
app = FastAPI()
TOKEN = "ghp_testtoken1234567890abcdef"
MEMBERS = [{"login": f"user{i}", "id": 1000 + i, "type": "User", "site_admin": False, "html_url": f"https://github.example/user{i}"} for i in range(73)]
def auth(r):
    if r.headers.get("authorization") not in (f"Bearer {TOKEN}", f"token {TOKEN}"):
        return JSONResponse({"message": "Bad credentials"}, status_code=401)
@app.get("/user/orgs")
def orgs(request: Request):
    return auth(request) or [{"login": "acme-test-org", "id": 1}]
@app.get("/orgs/{org}/members")
def members(org: str, request: Request):
    if (e := auth(request)): return e
    per = min(int(request.query_params.get("per_page", 30)), 100); page = int(request.query_params.get("page", 1))
    items = MEMBERS[(page - 1) * per: page * per]
    headers = {}
    if page * per < len(MEMBERS):
        headers["Link"] = f'<http://localhost:{PORT}/orgs/{org}/members?per_page={per}&page={page + 1}>; rel="next"'
    return JSONResponse(items, headers=headers)
@app.get("/docs", response_class=HTMLResponse)
def docs():
    return "<html><body><div id=root></div><script src=app.js></script></body></html>"   # JS-rendered docs site


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
