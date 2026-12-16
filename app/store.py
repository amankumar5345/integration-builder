"""SQLite persistence: connectors, code versions, runs, synced users, encrypted secrets, audit log."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

from cryptography.fernet import Fernet

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))
DB_PATH = os.path.join(DATA_DIR, "builder.db")
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS connectors (
  id TEXT PRIMARY KEY, app_name TEXT, source_url TEXT, docs_kind TEXT, docs_text TEXT,
  profile_json TEXT, profile_usage_json TEXT, selections_json TEXT, status TEXT,
  approved_version INTEGER, approved_hash TEXT, approved_by TEXT, approved_at REAL,
  created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, connector_id TEXT, n INTEGER, code TEXT, code_hash TEXT,
  explanation TEXT, attempts_json TEXT, passed INTEGER, tokens_json TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, connector_id TEXT, version_n INTEGER, env TEXT, started_at REAL,
  finished_at REAL, ok INTEGER, records INTEGER, report_json TEXT, alerts_json TEXT);
CREATE TABLE IF NOT EXISTS users_synced (
  connector_id TEXT, external_id TEXT, data_json TEXT, synced_at REAL, PRIMARY KEY (connector_id, external_id));
CREATE TABLE IF NOT EXISTS secrets (
  connector_id TEXT, env TEXT, base_url TEXT, ciphertext BLOB, key_names TEXT, updated_at REAL,
  PRIMARY KEY (connector_id, env));
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, actor TEXT, connector_id TEXT, action TEXT, detail TEXT);
"""


def _fernet() -> Fernet:
    key = os.environ.get("APP_SECRET_KEY")
    if not key:
        path = os.path.join(DATA_DIR, ".secret_key")
        if not os.path.exists(path):
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(path, "wb") as f:
                f.write(Fernet.generate_key())
            os.chmod(path, 0o600)
        with open(path, "rb") as f:
            key = f.read().decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


@contextmanager
def db():
    with _lock:
        os.makedirs(DATA_DIR, exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


def init() -> None:
    with db() as c:
        c.executescript(SCHEMA)


def _row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in list(d):
        if k.endswith("_json"):
            d[k[:-5]] = json.loads(d.pop(k) or "null")
    return d


# ---------------------------------------------------------------- audit
def audit(action: str, detail: str = "", connector_id: str = "", actor: str = "system") -> None:
    with db() as c:
        c.execute("INSERT INTO audit (ts, actor, connector_id, action, detail) VALUES (?,?,?,?,?)",
                  (time.time(), actor, connector_id, action, detail[:2000]))


def list_audit(limit: int = 300) -> list[dict]:
    with db() as c:
        rows = c.execute("SELECT a.*, c.app_name FROM audit a LEFT JOIN connectors c ON c.id = a.connector_id "
                         "ORDER BY a.id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- connectors
def create_connector(app_name: str, source_url: str, docs_kind: str, docs_text: str) -> str:
    cid = uuid.uuid4().hex[:10]
    now = time.time()
    with db() as c:
        c.execute("INSERT INTO connectors (id, app_name, source_url, docs_kind, docs_text, status, created_at, updated_at) "
                  "VALUES (?,?,?,?,?,?,?,?)", (cid, app_name, source_url, docs_kind, docs_text, "draft", now, now))
    return cid


def update_connector(cid: str, **fields) -> None:
    sets, vals = [], []
    for k, v in fields.items():
        if k in ("profile", "profile_usage", "selections"):
            k, v = k + "_json", json.dumps(v)
        sets.append(f"{k} = ?")
        vals.append(v)
    sets.append("updated_at = ?")
    vals.append(time.time())
    with db() as c:
        c.execute(f"UPDATE connectors SET {', '.join(sets)} WHERE id = ?", (*vals, cid))


def get_connector(cid: str) -> dict | None:
    with db() as c:
        return _row(c.execute("SELECT * FROM connectors WHERE id = ?", (cid,)).fetchone())


def list_connectors() -> list[dict]:
    with db() as c:
        rows = c.execute("SELECT id, app_name, source_url, status, approved_version, approved_by, approved_at, created_at, "
                         "updated_at, profile_json FROM connectors ORDER BY created_at DESC").fetchall()
        out = []
        for r in rows:
            d = _row(r)
            p = d.pop("profile") or {}
            d["overall_confidence"] = p.get("overall_confidence")
            last = c.execute("SELECT env, ok, records, finished_at, alerts_json FROM runs WHERE connector_id = ? "
                             "ORDER BY id DESC LIMIT 1", (d["id"],)).fetchone()
            d["last_run"] = _row(last)
            d["versions"] = c.execute("SELECT COUNT(*) FROM versions WHERE connector_id = ?", (d["id"],)).fetchone()[0]
            out.append(d)
    return out


def delete_connector(cid: str) -> None:
    with db() as c:
        for t in ("versions", "runs", "users_synced", "secrets"):
            c.execute(f"DELETE FROM {t} WHERE connector_id = ?", (cid,))
        c.execute("DELETE FROM connectors WHERE id = ?", (cid,))


# ---------------------------------------------------------------- versions
def add_version(cid: str, code: str, code_hash: str, explanation: str, attempts: list, passed: bool, tokens: dict) -> int:
    with db() as c:
        n = (c.execute("SELECT MAX(n) FROM versions WHERE connector_id = ?", (cid,)).fetchone()[0] or 0) + 1
        c.execute("INSERT INTO versions (connector_id, n, code, code_hash, explanation, attempts_json, passed, tokens_json, created_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?)", (cid, n, code, code_hash, explanation, json.dumps(attempts), int(passed),
                                                 json.dumps(tokens), time.time()))
    return n


def get_version(cid: str, n: int) -> dict | None:
    with db() as c:
        return _row(c.execute("SELECT * FROM versions WHERE connector_id = ? AND n = ?", (cid, n)).fetchone())


def list_versions(cid: str) -> list[dict]:
    with db() as c:
        rows = c.execute("SELECT id, n, code_hash, passed, tokens_json, created_at, explanation FROM versions "
                         "WHERE connector_id = ? ORDER BY n DESC", (cid,)).fetchall()
    return [_row(r) for r in rows]


# ---------------------------------------------------------------- secrets
def save_secret(cid: str, env: str, base_url: str, secrets: dict) -> None:
    token = _fernet().encrypt(json.dumps(secrets).encode())
    with db() as c:
        c.execute("INSERT OR REPLACE INTO secrets (connector_id, env, base_url, ciphertext, key_names, updated_at) "
                  "VALUES (?,?,?,?,?,?)", (cid, env, base_url, token, ",".join(secrets), time.time()))


def load_secret(cid: str, env: str) -> tuple[str, dict] | None:
    with db() as c:
        r = c.execute("SELECT base_url, ciphertext FROM secrets WHERE connector_id = ? AND env = ?", (cid, env)).fetchone()
    if not r:
        return None
    return r["base_url"], json.loads(_fernet().decrypt(r["ciphertext"]).decode())


def secret_info(cid: str) -> dict:
    with db() as c:
        rows = c.execute("SELECT env, base_url, key_names, updated_at FROM secrets WHERE connector_id = ?", (cid,)).fetchall()
    return {r["env"]: {"base_url": r["base_url"], "keys": r["key_names"].split(","), "updated_at": r["updated_at"]} for r in rows}


# ---------------------------------------------------------------- runs + users
def add_run(cid: str, version_n: int, env: str, started: float, ok: bool, records: int, report: dict, alerts: list) -> int:
    with db() as c:
        cur = c.execute("INSERT INTO runs (connector_id, version_n, env, started_at, finished_at, ok, records, report_json, alerts_json) "
                        "VALUES (?,?,?,?,?,?,?,?,?)", (cid, version_n, env, started, time.time(), int(ok), records,
                                                       json.dumps(report), json.dumps(alerts)))
        return cur.lastrowid


def list_runs(cid: str, limit: int = 20) -> list[dict]:
    with db() as c:
        rows = c.execute("SELECT id, version_n, env, started_at, finished_at, ok, records, alerts_json FROM runs "
                         "WHERE connector_id = ? ORDER BY id DESC LIMIT ?", (cid, limit)).fetchall()
    return [_row(r) for r in rows]


def last_ok_run(cid: str, env: str = "production") -> dict | None:
    with db() as c:
        return _row(c.execute("SELECT id, records, finished_at FROM runs WHERE connector_id = ? AND env = ? AND ok = 1 "
                              "ORDER BY id DESC LIMIT 1", (cid, env)).fetchone())


def replace_users(cid: str, users: list[dict]) -> None:
    now = time.time()
    with db() as c:
        c.execute("DELETE FROM users_synced WHERE connector_id = ?", (cid,))
        c.executemany("INSERT INTO users_synced (connector_id, external_id, data_json, synced_at) VALUES (?,?,?,?)",
                      [(cid, u["external_id"], json.dumps(u), now) for u in users])


def get_users(cid: str) -> list[dict]:
    with db() as c:
        rows = c.execute("SELECT data_json FROM users_synced WHERE connector_id = ?", (cid,)).fetchall()
    return [json.loads(r[0]) for r in rows]
