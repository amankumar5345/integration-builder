"""FastAPI app: AI Integration Builder."""
from __future__ import annotations

import os
import threading
import time
import traceback
import uuid
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import insights, store
from .settings import load_env, save_env

load_env()
from .pipeline import codegen, docs_ingest, profiler
from .pipeline.codegen import code_hash
from .pipeline.llm import LLM, PRESETS, LLMError
from .pipeline.sandbox import run_connector

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
app = FastAPI(title="AI Integration Builder")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
store.init()

JOBS: dict[str, dict] = {}


def llm() -> LLM:
    try:
        return LLM()
    except LLMError as e:
        raise HTTPException(400, str(e))


def start_job(fn, *args) -> str:
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "status": "running", "events": [], "result": None, "error": None, "started": time.time()}
    JOBS[jid] = job

    def emit(ev: dict) -> None:
        ev["t"] = round(time.time() - job["started"], 1)
        job["events"].append(ev)

    def run() -> None:
        try:
            job["result"] = fn(emit, *args)
            job["status"] = "done"
        except Exception as e:  # noqa: BLE001
            job["status"] = "error"
            job["error"] = str(e) if isinstance(e, (LLMError, docs_ingest.DocsError, ValueError)) else f"{type(e).__name__}: {e}"
            traceback.print_exc()

    threading.Thread(target=run, daemon=True).start()
    return jid


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))


@app.get("/api/config")
def config():
    try:
        return {"ok": True, **LLM().describe()}
    except LLMError as e:
        return {"ok": False, "error": str(e), "provider": os.environ.get("LLM_PROVIDER", "demo")}


# ------------------------------------------------------------------ AI provider setup (free options)
@app.get("/api/llm/providers")
def llm_providers():
    cur = os.environ.get("LLM_PROVIDER", "demo")
    key = os.environ.get("LLM_API_KEY", "")
    return {
        "current": {"provider": cur, "has_key": bool(key), "key_hint": ("…" + key[-4:]) if len(key) > 8 else "",
                    "profile_model": os.environ.get("PROFILE_MODEL", ""), "codegen_model": os.environ.get("CODEGEN_MODEL", ""),
                    "base_url": os.environ.get("LLM_BASE_URL", "")},
        "providers": [{"id": k, "label": v["label"], "free": v["free"], "key_url": v.get("key_url", ""),
                       "needs_key": v["api"] not in ("demo", "ollama"), "base_url": v["base_url"]}
                      for k, v in PRESETS.items()],
    }


class LLMConfigIn(BaseModel):
    provider: str
    api_key: str = ""
    profile_model: str = ""
    codegen_model: str = ""
    base_url: str = ""


@app.post("/api/llm/config")
def llm_config(body: LLMConfigIn):
    if body.provider not in PRESETS:
        raise HTTPException(400, "unknown provider")
    vals = {"LLM_PROVIDER": body.provider, "PROFILE_MODEL": body.profile_model.strip(),
            "CODEGEN_MODEL": body.codegen_model.strip(), "LLM_BASE_URL": body.base_url.strip()}
    if body.api_key.strip():
        vals["LLM_API_KEY"] = body.api_key.strip()
    elif body.provider != os.environ.get("LLM_PROVIDER") and PRESETS[body.provider]["api"] not in ("demo", "ollama"):
        raise HTTPException(400, "Paste an API key for this provider")
    save_env(vals)
    store.audit("ai_provider_changed", f"provider={body.provider} (key not logged)", "", "you")
    return llm_providers()


@app.post("/api/llm/check")
def llm_check():
    try:
        return LLM().check()
    except LLMError as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/jobs/{jid}")
def job(jid: str, since: int = 0):
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404, "job not found")
    return {**{k: v for k, v in j.items() if k != "events"}, "events": j["events"][since:], "next": len(j["events"])}


# ------------------------------------------------------------------ 1. analyse docs
class AnalyzeIn(BaseModel):
    source_url: str = ""
    docs_text: str = ""
    app_name: str = ""
    actor: str = "you"


@app.post("/api/connectors")
def analyze(body: AnalyzeIn):
    model = llm()

    def work(emit):
        model.notify = lambda m: emit({"type": "status", "msg": m})
        emit({"type": "status", "msg": "Reading the documentation..."})
        docs = docs_ingest.ingest(body.source_url, body.docs_text, max_chars=model.budget["docs"])
        emit({"type": "status", "msg": f"Read {docs['full_chars']:,} characters ({docs['kind']}). Extracting the API profile..."})
        profile, usage = profiler.build_profile(model, docs["text"], body.app_name)
        profile["warnings"] = docs["warnings"] + profile.get("warnings", [])
        name = body.app_name or profile.get("app_name") or "Untitled app"
        cid = store.create_connector(name, body.source_url, docs["kind"], docs["text"])
        store.update_connector(cid, profile=profile, profile_usage=usage, status="profiled",
                               selections={"users": True, "usage": True})
        store.audit("docs_analyzed", f"{docs['kind']} docs, {docs['full_chars']} chars; confidence "
                    f"{profile.get('overall_confidence')}; needs review: {', '.join(profile.get('needs_review', [])) or 'none'}",
                    cid, body.actor)
        emit({"type": "status", "msg": "Profile ready"})
        return {"connector_id": cid}

    return {"job_id": start_job(work)}


@app.get("/api/connectors")
def connectors():
    return store.list_connectors()


@app.get("/api/connectors/{cid}")
def connector(cid: str):
    c = store.get_connector(cid)
    if not c:
        raise HTTPException(404, "connector not found")
    c["docs_chars"] = len(c.pop("docs_text") or "")
    c["versions"] = store.list_versions(cid)
    c["runs"] = store.list_runs(cid)
    c["credentials"] = store.secret_info(cid)
    latest = c["versions"][0]["n"] if c["versions"] else None
    c["latest"] = _public_version(store.get_version(cid, latest)) if latest else None
    return c


def _public_version(v: dict | None) -> dict | None:
    if not v:
        return None
    v["attempts"] = [codegen._public_attempt(a) for a in (v.get("attempts") or [])]
    return v


@app.delete("/api/connectors/{cid}")
def delete(cid: str, actor: str = "you"):
    store.audit("connector_deleted", "", cid, actor)
    store.delete_connector(cid)
    return {"ok": True}


# ------------------------------------------------------------------ 2. human confirms profile
class ProfileIn(BaseModel):
    profile: dict
    selections: dict = {"users": True, "usage": True}
    actor: str = "you"


@app.put("/api/connectors/{cid}/profile")
def confirm_profile(cid: str, body: ProfileIn):
    c = store.get_connector(cid)
    if not c:
        raise HTTPException(404)
    profile = profiler.apply_grounding(body.profile, _docs(cid))
    profile["confirmed_by_human"] = True
    store.update_connector(cid, profile=profile, selections=body.selections, status="confirmed",
                           app_name=profile.get("app_name") or c["app_name"])
    store.audit("profile_confirmed", f"selections={body.selections}", cid, body.actor)
    return {"ok": True, "profile": profile}


def _docs(cid: str) -> str:
    with store.db() as conn:
        r = conn.execute("SELECT docs_text FROM connectors WHERE id = ?", (cid,)).fetchone()
    return r[0] if r else ""


# ------------------------------------------------------------------ 3. credentials
class CredIn(BaseModel):
    env: str
    base_url: str
    secrets: dict[str, str]
    actor: str = "you"


@app.post("/api/connectors/{cid}/credentials")
def credentials(cid: str, body: CredIn):
    c = store.get_connector(cid)
    if not c:
        raise HTTPException(404)
    if body.env not in ("sandbox", "production"):
        raise HTTPException(400, "env must be sandbox or production")
    p = urlparse(body.base_url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise HTTPException(400, "base_url must be a full http(s) URL")
    if body.env == "production" and p.scheme != "https" and p.hostname not in ("localhost", "127.0.0.1"):
        raise HTTPException(400, "Production must use https")
    secrets = {k: v.strip() for k, v in body.secrets.items() if v and v.strip()}
    if not secrets:
        raise HTTPException(400, "Provide at least one credential")
    store.save_secret(cid, body.env, body.base_url.rstrip("/"), secrets)
    store.audit("credentials_saved", f"{body.env}: keys={list(secrets)} host={p.hostname} (values encrypted, never logged)",
                cid, body.actor)
    return {"ok": True}


# ------------------------------------------------------------------ 4. generate + sandbox test + self-heal
class GenIn(BaseModel):
    max_attempts: int = 3
    actor: str = "you"


@app.post("/api/connectors/{cid}/generate")
def generate(cid: str, body: GenIn):
    c = store.get_connector(cid)
    if not c:
        raise HTTPException(404)
    if c["status"] in ("draft", "profiled"):
        raise HTTPException(400, "Confirm the API profile first")
    sb = store.load_secret(cid, "sandbox")
    if not sb:
        raise HTTPException(400, "Add sandbox credentials first")
    model = llm()
    docs_text = _docs(cid)

    def work(emit):
        t0 = time.time()
        model.notify = lambda m: emit({"type": "status", "msg": m})
        store.audit("generation_started", f"model={model.codegen_model}", cid, body.actor)
        out = codegen.generate_and_test(model, profile=c["profile"], docs_text=docs_text, selections=c["selections"] or {},
                                        base_url=sb[0], secrets=sb[1], on_event=emit,
                                        max_attempts=max(1, min(body.max_attempts, 5)))
        out["tokens"]["profile"] = c.get("profile_usage") or {}
        out["tokens"]["seconds"] = round(time.time() - t0, 1)
        n = store.add_version(cid, out["code"], out["code_hash"], out["explanation"], out["attempts"], out["passed"], out["tokens"])
        store.update_connector(cid, status="tests_passed" if out["passed"] else "tests_failed")
        store.audit("sandbox_tested", f"version {n}: {'PASSED' if out['passed'] else 'FAILED'} after "
                    f"{len(out['attempts'])} attempt(s)", cid, "system")
        return {"version": n, "passed": out["passed"]}

    return {"job_id": start_job(work)}


@app.get("/api/connectors/{cid}/versions/{n}")
def version(cid: str, n: int):
    v = store.get_version(cid, n)
    if not v:
        raise HTTPException(404)
    return _public_version(v)


@app.get("/api/connectors/{cid}/versions/{n}/download", response_class=PlainTextResponse)
def download(cid: str, n: int):
    v = store.get_version(cid, n)
    if not v:
        raise HTTPException(404)
    c = store.get_connector(cid)
    name = f"{(c['app_name'] or 'connector').lower().replace(' ', '_')}_connector_v{n}.py"
    return PlainTextResponse(v["code"], headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ------------------------------------------------------------------ 5. human approval (bound to code hash)
class ApproveIn(BaseModel):
    version: int
    approver: str
    reviewed_code: bool
    note: str = ""


@app.post("/api/connectors/{cid}/approve")
def approve(cid: str, body: ApproveIn):
    v = store.get_version(cid, body.version)
    if not v:
        raise HTTPException(404, "version not found")
    if not v["passed"]:
        raise HTTPException(400, "Only versions that passed every sandbox check can be approved")
    if not body.reviewed_code or not body.approver.strip():
        raise HTTPException(400, "Approver name and code-review confirmation are required")
    store.update_connector(cid, approved_version=body.version, approved_hash=v["code_hash"], approved_by=body.approver.strip(),
                           approved_at=time.time(), status="approved")
    store.audit("version_approved", f"version {body.version} sha256={v['code_hash'][:12]} note={body.note!r}", cid,
                body.approver.strip())
    return {"ok": True}


# ------------------------------------------------------------------ 6. production sync + monitoring
class SyncIn(BaseModel):
    actor: str = "you"


@app.post("/api/connectors/{cid}/sync")
def sync(cid: str, body: SyncIn):
    c = store.get_connector(cid)
    if not c:
        raise HTTPException(404)
    if not c.get("approved_version"):
        raise HTTPException(400, "A version must be approved before running in production")
    prod = store.load_secret(cid, "production")
    if not prod:
        raise HTTPException(400, "Add production credentials first")
    v = store.get_version(cid, c["approved_version"])
    if code_hash(v["code"]) != c["approved_hash"]:
        store.audit("integrity_failure", "approved code hash mismatch; run blocked", cid, "system")
        raise HTTPException(409, "Code does not match the approved version (integrity check failed)")

    def work(emit):
        started = time.time()
        emit({"type": "status", "msg": f"Running approved version {v['n']} in production..."})
        report = run_connector(v["code"], app_name=c["app_name"], base_url=prod[0], secrets=prod[1], config={},
                               mode="production", want_usage=(c["selections"] or {}).get("usage", True),
                               pagination_hint=profiler.pagination_hint(c["profile"]), timeout_s=600)
        users = report.pop("users", [])
        alerts = []
        failed = [ch for ch in report["checks"] if ch["status"] == "fail"]
        if failed:
            first = failed[0]
            if first["id"] == "auth":
                alerts.append({"level": "critical", "msg": "Authentication failed: the production credential may be expired or revoked."})
            else:
                alerts.append({"level": "critical", "msg": f"Check failed: {first['name']}. The vendor API may have changed. "
                               "Previous data was kept; regenerate the connector to repair it."})
        prev = store.last_ok_run(cid)
        if report["passed"] and prev and prev["records"]:
            change = (len(users) - prev["records"]) / prev["records"]
            if abs(change) > 0.3:
                alerts.append({"level": "warning", "msg": f"User count changed {change:+.0%} since the last sync "
                               f"({prev['records']} -> {len(users)}). Check for a pagination or permission change."})
        if report["passed"] and (c["selections"] or {}).get("usage", True):
            if users and not any(u.get("last_active_at") or u.get("usage_events_30d") for u in users):
                alerts.append({"level": "warning", "msg": "No usage data in this sync; the usage endpoint may have changed."})
        if report["passed"]:
            store.replace_users(cid, users)
            store.update_connector(cid, status="live")
        run_id = store.add_run(cid, v["n"], "production", started, report["passed"], len(users),
                               {k: report[k] for k in ("checks", "stats", "logs") if k in report}, alerts)
        store.audit("production_sync", f"run {run_id}: {'OK' if report['passed'] else 'FAILED'}, {len(users)} users, "
                    f"{len(alerts)} alert(s)", cid, body.actor)
        return {"ok": report["passed"], "records": len(users), "alerts": alerts, "checks": report["checks"],
                "stats": report.get("stats", {})}

    return {"job_id": start_job(work)}


@app.get("/api/connectors/{cid}/insights")
def connector_insights(cid: str, inactive_days: int = 30, seat_cost: float = 12.0):
    users = store.get_users(cid)
    source = "production"
    if not users:
        source = "sandbox sample"
        c = connector(cid)
        if c["latest"] and c["latest"]["attempts"]:
            users = c["latest"]["attempts"][-1].get("sample", [])
    return {"source": source, **insights.compute(users, inactive_days, seat_cost)}


@app.get("/api/audit")
def audit_log():
    return store.list_audit()


@app.get("/api/metrics")
def metrics():
    with store.db() as conn:
        rows = conn.execute("SELECT attempts_json, passed, tokens_json FROM versions").fetchall()
    import json as _j
    total = len(rows)
    first_try = sum(1 for r in rows if r["passed"] and len(_j.loads(r["attempts_json"])) == 1)
    eventually = sum(1 for r in rows if r["passed"])
    attempts = [len(_j.loads(r["attempts_json"])) for r in rows]
    secs = [(_j.loads(r["tokens_json"]) or {}).get("seconds", 0) for r in rows]
    cost = [(_j.loads(r["tokens_json"]) or {}).get("cost_usd", 0) for r in rows]
    return {
        "generations": total,
        "first_try_pass_rate": round(first_try / total, 2) if total else None,
        "pass_rate_after_self_healing": round(eventually / total, 2) if total else None,
        "avg_attempts": round(sum(attempts) / total, 2) if total else None,
        "avg_seconds_to_connector": round(sum(secs) / total, 1) if total else None,
        "avg_llm_cost_usd": round(sum(cost) / total, 4) if total else None,
    }
