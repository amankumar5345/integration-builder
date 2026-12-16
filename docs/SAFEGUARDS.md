# Safeguards: letting customers "be developers" safely

**The question in the brief:** *"We are asking customers to be developers. Should we ask them to run it on a sandbox first and then run on prod?"*

**Answer: yes, but a sandbox alone isn't enough.** A customer running AI-written code against their own SaaS tenant faces four risks. Each needs its own controls, and the most important ones must be enforced by the platform, not left to the AI or the customer.

| Risk | What could go wrong |
|---|---|
| **1. Wrong understanding** | AI misreads the docs (hallucinated endpoint, wrong pagination) → wrong or partial data |
| **2. Harmful code** | Code writes or deletes data, calls another server, leaks the token, runs forever |
| **3. Bad data** | Code "works" but misses pages, duplicates users or maps fields wrongly → wrong license decisions |
| **4. Drift over time** | Vendor changes the API, or the token expires or is revoked → silent breakage |

## The lifecycle: draft → sandbox → approved → production

```
Docs ─► AI profile ─► HUMAN CONFIRMS ─► Generate ─► SANDBOX TESTS ─► (AI self-repair ≤3x) ─► HUMAN APPROVES (hash-bound) ─► PRODUCTION ─► MONITOR
```

1. **Sandbox is mandatory.** Code can't reach production until it has passed every required check in the sandbox.
2. **Sandbox means isolated execution with real data in read-only mode.**
   - It uses the vendor's sandbox or test tenant where one exists; otherwise a read-only token.
   - Records are capped (200) and a request budget applies.
   - Nothing is stored.
3. **Production needs a named human approval of the exact code** (SHA-256). Any change, including a regenerated version, needs a new approval. Every run re-checks the hash.

## Controls, by layer (all implemented in this prototype)

### A. Before code is written: grounding and human review
| Control | Where |
|---|---|
| The AI must quote the docs for every fact; each quote is checked word-for-word against the docs | `pipeline/profiler.py` → `apply_grounding` |
| Unverifiable claims get lower confidence and are flagged "Not found in docs"; endpoints not mentioned in the docs are flagged | same |
| Human confirms or edits the profile before generation; edits are logged | UI step 2, `PUT /profile` |
| **Least-privilege advisor:** shows the minimum scopes (e.g. `users:read`) to request | UI step 2 |
| Docs are treated as untrusted data (prompt-injection guard in the system prompt) | `PROFILE_SYSTEM`, `CODEGEN_SYSTEM` |
| SSRF guard: the docs fetcher refuses internal IP addresses | `docs_ingest._check_url_safe` |

### B. Static scan, before anything runs
`pipeline/safety.py` rejects code that:
- imports anything except `runtime` and a small list of safe standard modules (no `os`, `subprocess`, `socket`, `requests`)
- calls `eval`, `exec`, `open`, `__import__`, `setattr` and similar
- touches dunder attributes or private internals of other objects (e.g. `self.http._client`)
- makes write requests (`post`/`put`/`patch`/`delete`)
- contains URLs to hosts other than the app's API
- hard-codes credentials (known token formats, high-entropy strings, or the actual secret value)
- has a `while True` loop with no exit, or exceeds the size limit

### C. Runtime sandbox (defence in depth, even if the static scan were bypassed)
`pipeline/sandbox.py` + `runtime/runner.py`:
- separate Python process in isolated mode (`-I`), with an **empty environment** so no inherited secrets
- CPU, memory and open-file limits; a wall-clock timeout kills runaway code
- **Audit hook** blocks process spawning, shell commands, file writes, file reads outside the Python install, directory listing, and DNS lookups or connections to any host except the app's
- **SafeHttpClient** is the only network path:
  - GET only
  - host allowlist
  - request budget and response-size cap
  - automatic retries for 429 (honours Retry-After) and 5xx
- credentials are injected at run time and **redacted from every log line and error**

`tests/test_safeguards.py` proves this. It runs deliberately malicious connectors that try `os.system`, `subprocess`, reading `/etc/passwd`, writing files, raw sockets to example.com, POST requests and calls to other hosts. Each one is blocked.

### D. Correctness checks on the output (the "bad data" risk)
- authentication works, **and** a deliberately invalid token produces a clear `AuthError` (tests the error handling)
- pagination is complete: after the loop ends, the last response must have no next-page cursor
- no duplicate IDs; every record validates against the unified schema; usage data actually maps onto users
- on failure, the AI gets the exact failing check and logs and repairs the code; every attempt and diff is kept

### E. Production
- approval is hash-bound; a hash mismatch blocks the run and is logged as an integrity failure
- production credentials are stored separately from sandbox ones, encrypted at rest (Fernet), and never sent to the AI
- **fail safe:** if a sync fails, the last good data is kept, not replaced with partial data
- **drift alerts:** auth failure (token expired or revoked), failed checks (API changed), user count change over 30%, and usage data disappearing
- **rollback:** approve any earlier passing version
- full **audit log:** who analysed, confirmed, saved credentials (names only), approved and synced

## What I'd add for real production
1. **Stronger isolation:** run each connector in a gVisor or Firecracker microVM with an egress proxy that enforces the host allowlist at the network level.
2. **OAuth with refresh tokens** and scope verification (read the token's actual scopes and refuse write scopes).
3. **Second-model code review:** a separate model or rules engine reviews the code for logic and privacy issues before human approval.
4. **PII minimisation:** collect only the fields the unified schema needs, and set retention policies.
5. **Connector library:** once a connector is approved and works for several customers, it can be published for others after CloudEagle review (shared trust).
6. **Scheduled syncs, alert routing** (Slack or email), and an SLA dashboard.
7. **Approval roles:** require a second approver for apps that hold sensitive data (HR, finance).

## Why this matters for CloudEagle
CloudEagle makes license decisions from this data. A connector that silently stops after page one would report 50 users instead of 500 and recommend cutting seats people are using. That's why the checks focus on **completeness and correctness**, not just "the code ran".
