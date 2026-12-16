# AI Integration Builder

**Point to any SaaS app's API documentation, and AI builds a safe, tested, read-only connector that pulls the app's users and usage data, so you can see which software licenses nobody is using.**

Built for CloudEagle's *"Using AI to generate the integration code"* assignment. It runs **100% free** on your own computer.

```mermaid
flowchart LR
    A["API docs<br/>(URL, OpenAPI or text)"] --> B["AI reads the docs<br/>and quotes evidence"]
    B --> C["You confirm<br/>what it understood"]
    C --> D["AI writes the<br/>connector code"]
    D --> E["Sandbox runs<br/>11 safety & quality checks"]
    E -- "a check fails" --> F["AI reads the errors<br/>and fixes its code"]
    F --> E
    E -- "all checks pass" --> G["You approve<br/>this exact code"]
    G --> H["Production sync<br/>+ monitoring"]
    H --> I["License insights:<br/>unused seats & savings"]
```

---

## Contents

1. [What this is, in plain words](#1-what-this-is-in-plain-words)
2. [What's included (assignment deliverables)](#2-whats-included-assignment-deliverables)
3. [Quick start](#3-quick-start)
4. [Workflow A: Try the demo (no account needed)](#4-workflow-a-try-the-demo-no-account-needed)
5. [Workflow B: Connect a free AI model](#5-workflow-b-connect-a-free-ai-model)
6. [Workflow C: Build a connector for a real app](#6-workflow-c-build-a-connector-for-a-real-app)
7. [Workflow D: Go live, monitor and roll back](#7-workflow-d-go-live-monitor-and-roll-back)
8. [Workflow E: Find unused licenses](#8-workflow-e-find-unused-licenses)
9. [How it works](#9-how-it-works)
10. [The 11 sandbox checks](#10-the-11-sandbox-checks)
11. [Safeguards](#11-safeguards)
12. [Configuration (`.env`)](#12-configuration-env)
13. [Project structure](#13-project-structure)
14. [API reference (for developers)](#14-api-reference-for-developers)
15. [Tests and benchmark](#15-tests-and-benchmark)
16. [Troubleshooting](#16-troubleshooting)
17. [FAQ](#17-faq)
18. [Limitations and roadmap](#18-limitations-and-roadmap)
19. [Credits](#19-credits)

---

## 1. What this is, in plain words

Companies use hundreds of SaaS apps (Slack, Zoom, Calendly…). Each one charges per seat, and many seats are paid for but never used. To find those seats, a platform like CloudEagle needs an **integration** with each app: code that logs in to the app's API and downloads the list of users and how active they are.

Writing each integration by hand takes engineers days or weeks, so smaller apps never get one. **This tool lets AI write the integration instead, safely:**

- **The AI must show its evidence.** Every fact it extracts from the docs comes with a quote, and the app checks that the quote really exists.
- **A person stays in control.** You confirm what the AI understood before any code is written, and approve the final code before it touches real data.
- **The code is tested before it's trusted.** It runs in a locked-down sandbox where it **can only read**: it can't change data, reach other servers, touch your files or leak your password.
- **It fixes its own mistakes.** If a test fails, the AI gets the exact error and repairs the code.
- **It ends in money saved.** The synced data shows which seats are inactive and how much reclaiming them would save.

---

## 2. What's included (assignment deliverables)

| The assignment asked for | Where to find it |
|---|---|
| **1. Figma**: how it will look | [`docs/FIGMA_GUIDE.md`](docs/FIGMA_GUIDE.md) (flow, every screen, error states, visual system) and [`docs/screens/`](docs/screens/) (screenshots of every screen) |
| **2. Safeguards**: should customers run it in a sandbox first? | [`docs/SAFEGUARDS.md`](docs/SAFEGUARDS.md). Yes, plus four more layers, all built and tested in code |
| **3. Prototype** + which AI model | This app + [`docs/MODEL_CHOICE.md`](docs/MODEL_CHOICE.md) |
| Running it for free | [`docs/FREE_SETUP.md`](docs/FREE_SETUP.md) |
| Product thinking | [`docs/PRODUCT_BRIEF.md`](docs/PRODUCT_BRIEF.md): problem, users, success metrics, risks, roadmap |
| Demo video script | [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md): a 3-minute walkthrough |
| Evidence | [`benchmark/`](benchmark/): measures pass rates, time and cost across real APIs |

---

## 3. Quick start

**You need:** Python **3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/); on Windows, tick **"Add python.exe to PATH"** when installing). No Node, no database, no paid accounts.

### Windows (PowerShell, or the terminal in VS Code / Antigravity)

Open a terminal **in the folder that contains `run_demo.bat`**, then:

```powershell
python -m venv .venv                 # one time: create a private Python environment
.venv\Scripts\Activate.ps1           # every time: switch it on; the line starts with (.venv)
pip install -r requirements.txt      # one time: install the libraries
.\run_demo.bat                       # every time: start the app
```

> If you see *"running scripts is disabled on this system"*, run this once and try again:
> `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
./run_demo.sh
```

### Then

1. Wait for `Uvicorn running on http://127.0.0.1:8800`.
2. Open **http://localhost:8800** in Chrome or Edge.
3. To stop: click the terminal and press **Ctrl + C**. On Windows, also close the small minimised *"Mock Calendly API"* window.

The start script runs two things:

| Address | What it is |
|---|---|
| http://localhost:8800 | **The app** |
| http://localhost:8801/api-docs | A **mock Calendly API** with docs, used by the demo. It behaves like a real API: login tokens, multiple pages, rate limits and occasional server errors. |

**Next time,** you only need two commands: activate (`.venv\Scripts\Activate.ps1` or `source .venv/bin/activate`), then start (`.\run_demo.bat` or `./run_demo.sh`).

---

## 4. Workflow A: Try the demo (no account needed)

Out of the box the app runs in **demo mode**. The AI's answers are **scripted** (clearly labelled in the app) and work only with the bundled mock Calendly API. It's the quickest way to see the whole flow in about 5 minutes.

```mermaid
flowchart LR
    S1["1. Docs"] --> S2["2. Review"] --> S3["3. Sandbox access"] --> S4["4. Generate & test"] --> S5["5. Approve"] --> S6["6. Go live"] --> S7["Insights"]
```

| Step | What to do | What you should see |
|---|---|---|
| **1. Docs** | The URL box already contains `http://localhost:8801/api-docs`. Click **Analyse docs**. | After a few seconds you're on *Review AI understanding*. |
| **2. Review** | Read the cards. **Rate limits** says **"Not found in docs"**. Click **Mark "Rate limits" as checked**, then **Confirm & continue**. | This is deliberate: the AI made a claim the docs don't support, and the app caught it. |
| **3. Sandbox access** | Click **Use the demo sandbox token**, then **Save & continue**. | The token is stored encrypted. |
| **4. Generate & test** | Click **Generate connector**. | **Attempt 1** fails 2 checks (it stopped after page 1, and it crashed on a bad token). The AI reads the errors, and **attempt 2 passes every check**. Open the **Code**, **What it does**, **Sample data** and **Run logs** tabs. |
| **5. Approve** | Click **Review & approve**, type your name, tick *"I have reviewed the code…"*, and click **Approve v1 for production**. | The approval is tied to this exact code. |
| **6. Go live** | Click **Use the demo production token**, then **Run production sync**. | **"Synced 57 users."** |
| **Insights** | Click **See insights**. | 57 seats, about 19 inactive, seats to reclaim, admins to review, and yearly savings. |

Demo tokens, if you type them by hand: sandbox `cal_sandbox_8f2k4m9q1x7w`, production `cal_prod_3h7n2v5b8z4c`.

---

## 5. Workflow B: Connect a free AI model

To analyse **real** APIs you need a real AI model. Four free options are built in.

| Provider | Cost | What you need | Best for |
|---|---|---|---|
| **Google Gemini** (recommended) | Free tier | A Google account: get a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | Best free quality, reads long docs |
| **Groq** | Free tier | Sign-up, no card: [console.groq.com/keys](https://console.groq.com/keys) | Speed (prompts are trimmed to fit its small limits) |
| **OpenRouter** `:free` models | Free (about 50 requests a day) | Sign-up, no card: [openrouter.ai/keys](https://openrouter.ai/keys) | Trying different models |
| **Ollama** | Free forever, offline | Install [ollama.com/download](https://ollama.com/download), then `ollama pull qwen2.5-coder:7b` (about 8 GB RAM) | Privacy, no account |

**Steps (Gemini example):**
1. Open [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and click **Create API key**. Copy it (it starts with `AIza…`).
2. In the app, click **AI setup** in the left sidebar.
3. Click **Google Gemini**, paste the key and click **Save & test**.
4. You should see **"Working"** and the model names. The sidebar badge now shows **FREE**.

You never type model names: the app asks the provider which models your key can use and **picks suitable ones automatically**. Free-tier rate limits are handled for you; you'll see *"waiting 20s and retrying…"* instead of an error. The key is saved only in a `.env` file on your computer.

*Terminal alternative:* `python -m app.setup_llm`. *Paid option:* Claude, see [Configuration](#12-configuration-env).

---

## 6. Workflow C: Build a connector for a real app

**Example: GitHub organisation members.** It's free, and anyone can do it.

**1. Get a read-only token**
1. On GitHub, create a free organisation: profile picture → **Your organizations** → **New organization** → **Free**. Note its name.
2. Go to **Settings** → **Developer settings** → **Personal access tokens** → **Tokens (classic)** → **Generate new token**.
3. Tick **only** `read:org`. Generate the token and copy it (`ghp_…`).

**2. Give the AI the docs.** Click **New integration**, **clear the URL box**, open *"…or paste the documentation text"*, and paste the relevant docs. Many docs sites are built with JavaScript and can't be read from a URL, so pasting is the most reliable option. For GitHub, this is enough (put your organisation name on the first line):

```text
Organization name to use: YOUR-ORG-NAME. Base URL: https://api.github.com
GitHub REST API - Organization members
Authentication: Send the token in the Authorization header as a Bearer token. Classic tokens need the read:org scope.
List organizations for the authenticated user. GET /user/orgs
List all users who are members of an organization. GET /orgs/{org}/members  Parameters: per_page (max 100), page.
Pagination: Use the Link header with rel="next" to get the next page of results.
Errors: 401 Bad credentials. 403 Forbidden.
```

**3. Review.** Check each card.
- **Verified in docs** means the quote was found word for word.
- **Not found in docs** means check it, then click **Mark as checked**, or correct it under *Edit the profile as JSON*.
- GitHub's member list has no activity data, so **untick "Usage & activity"**.

**4. Sandbox access.** Base URL `https://api.github.com`, plus your token.

**5. Generate & test.** This takes 30 seconds to 3 minutes with free models. If all 3 attempts fail, click **Regenerate** once; free models vary from run to run. Still failing? The failed checks and **Run logs** tab show exactly why.

**Other apps work the same way.** Paste the docs sections on **authentication**, **pagination**, **listing users or members**, and, if available, **activity, events or last login**. You can also give a URL to an **OpenAPI/Swagger spec** (JSON or YAML), which the app reads directly.

---

## 7. Workflow D: Go live, monitor and roll back

1. **Approve:** only versions that passed every check can be approved. Enter your name and confirm you reviewed the code.
2. **Production credentials:** on **Go live**, add the production token, which is stored separately from the sandbox one. Then click **Run production sync**.
3. **Every sync:**
   - re-checks that the code is exactly what was approved (SHA-256 hash), and refuses to run if not
   - runs in the sandbox with production limits
   - **if anything fails, keeps the previous good data**, so nothing is half-updated
4. **Alerts** appear in *Sync history* and on the **Connectors** page:
   - *Authentication failed*: the token expired or was revoked
   - *Check failed*: the vendor's API probably changed, so regenerate
   - *User count changed by more than 30%*: possible permission or pagination change
   - *No usage data*: the usage endpoint may have changed
5. **Regenerate** at any time to create a new version, which must be approved again.
6. **Roll back:** under *Versions*, click **Roll back to vN** and approve that version.
7. **Audit log:** every action (who analysed, confirmed, approved, synced) is recorded. Token values are never logged.

---

## 8. Workflow E: Find unused licenses

Open **Insights** from any connector.

| You see | Meaning |
|---|---|
| **Seat utilization** ring | % of seats active in the chosen window |
| **Potential savings / year** | Seats to reclaim × cost per seat × 12 |
| **Reclaim seat** | A regular user with no activity: safe to remove |
| **Review** | An admin or owner with no activity: check before removing |
| **By role** bars | Where the inactive seats are |

Adjust **"Inactive if no activity for N days"**, the **cost per seat** and the **currency**, then click **Apply**. **Export CSV** downloads the list. Before the first production sync, insights use the sandbox sample.

---

## 9. How it works

### The pipeline

```mermaid
sequenceDiagram
    actor U as You
    participant App as App (FastAPI)
    participant AI as AI model
    participant SB as Sandbox process
    participant API as SaaS API
    U->>App: Docs URL / spec / pasted text
    App->>App: Fetch & trim to relevant parts (SSRF guard)
    App->>AI: "Extract auth, pagination, endpoints… quote the docs"
    AI-->>App: API profile (JSON + quotes)
    App->>App: Check every quote exists in the docs
    App->>U: Show facts, flags, confidence
    U->>App: Confirm (or edit)
    App->>AI: Write the connector (strict contract)
    AI-->>App: Python code
    loop up to 3 attempts
        App->>App: Static safety scan
        App->>SB: Run the code (isolated, read-only)
        SB->>API: GET requests only
        API-->>SB: Users, pages, errors
        SB-->>App: 11 check results + logs + sample
        App->>AI: If failed: errors + logs → fix the code
    end
    U->>App: Approve (bound to code hash)
    App->>SB: Production sync
    SB-->>App: All users → stored → insights
```

### Who does what

The key design decision: **the AI writes only the app-specific logic. Everything safety-critical is enforced by the platform**, so even wrong or malicious AI code can't do harm.

| Written by the AI (per app) | Guaranteed by the platform (always) |
|---|---|
| Auth headers | **Read-only**: only GET requests are possible |
| Pagination loop | **One allowed host**: no other servers reachable |
| Mapping API errors to clear messages | Automatic retry on rate limits (429) and server errors (5xx) |
| How to measure usage | Secrets injected at run time and **redacted from all logs** |
| Field mapping to the unified user schema | Time, memory, request and size limits |

Every connector produces the same **unified user** record: `external_id, email, name, role, status, created_at, last_active_at, license_type, usage_events_30d, source_app`. That's what lets usage from hundreds of different apps be compared in one place.

### Architecture

```text
Browser UI (app/static: index.html, app.js, fx.js, app.css)
        │  JSON API
        ▼
FastAPI server (app/main.py)
  ├─ pipeline/docs_ingest   URL / OpenAPI / text → relevant text, SSRF guard
  ├─ pipeline/profiler      AI → API profile → grounding check (quotes + paths)
  ├─ pipeline/codegen       AI → code → sandbox → repair loop
  ├─ pipeline/safety        static scan of generated code
  ├─ pipeline/sandbox       starts the isolated runner process
  ├─ pipeline/llm           Gemini · Groq · OpenRouter · Ollama · Claude · demo
  ├─ store.py               SQLite: connectors, versions, runs, users, encrypted secrets, audit
  └─ insights.py            inactive seats → reclaim / review → savings
        │  separate process: python -I, empty environment, resource limits, timeout
        ▼
runtime/runner.py    audit hook: blocks files, processes, other hosts
runtime/safe_http.py GET-only client, host allowlist, retries, redaction
runtime/base.py      the Connector contract;  runtime/schema.py  UnifiedUser
```

---

## 10. The 11 sandbox checks

| # | Check | What it catches |
|---|---|---|
| 1 | Static safety scan | Forbidden imports, `eval`/`open`, write requests, other hosts, hard-coded secrets, endless loops |
| 2 | Code loads | Syntax errors, missing `Connector` class |
| 3 | Authentication works | Wrong header, wrong token format |
| 4 | Fetches user records | Wrong endpoint, empty results |
| 5 | Follows all pages | Stopping after page 1 (cursor fields and Link headers both checked) |
| 6 | Collects usage | Missing or broken activity collection *(only if usage is selected)* |
| 7 | Usage mapped onto users | Activity that doesn't match user IDs *(only if usage is selected)* |
| 8 | Records match the unified schema | Bad emails, wrong types, **duplicate users** (a common pagination bug) |
| 9 | Clear error on invalid credentials | Crashing instead of a helpful "token rejected" message |
| 10 | Read-only | Any attempt to POST, PUT, PATCH or DELETE |
| 11 | Network & sandbox policy | Attempts to reach other hosts, read files or run programs |

---

## 11. Safeguards

The full write-up is in [`docs/SAFEGUARDS.md`](docs/SAFEGUARDS.md). In short:

1. **Before code:** evidence quotes checked against the docs; a person confirms the facts; least-privilege scopes are suggested; docs are treated as untrusted input.
2. **Before running:** a static scan rejects dangerous code.
3. **While running:** a separate process with resource limits, a Python audit hook (no files, processes or other hosts), and a GET-only HTTP client.
4. **Correctness:** pagination completeness, schema, duplicates, and error handling are all tested.
5. **Production:** approval bound to the code hash, separate encrypted credentials, keep-last-good-data, drift alerts, rollback, and an audit log.

`tests/test_safeguards.py` runs **deliberately malicious connectors** (shell commands, reading `/etc/passwd`, raw sockets, POST requests, calls to other hosts) and checks that each one is blocked.

---

## 12. Configuration (`.env`)

The easiest way to configure the app is the **AI setup** page, which writes `.env` for you. To edit it by hand, copy `.env.example` to `.env`.

| Setting | What it does | Example |
|---|---|---|
| `LLM_PROVIDER` | `gemini`, `groq`, `openrouter`, `ollama` (free) · `anthropic`, `openai` (paid) · `demo` | `gemini` |
| `LLM_API_KEY` | The provider's key (not needed for `ollama`/`demo`) | `AIza…` |
| `PROFILE_MODEL` / `CODEGEN_MODEL` | Leave **empty** to auto-pick; or name models | `claude-haiku-5-5` / `claude-sonnet-5-5` |
| `LLM_BASE_URL` | Override the provider's endpoint | `http://localhost:11434` |
| `DOCS_MAX_CHARS` | How much docs text is sent to the AI | `60000` |
| `CODEGEN_DOCS_CHARS` | Docs excerpt included when writing code (`0` = profile only) | `20000` |
| `OLLAMA_NUM_CTX` | Context size for local models | `16384` |
| `LLM_MIN_INTERVAL_S` | Pause between AI calls (free tiers) | `4` |
| `PRICE_PER_MTOK_IN/OUT` | Cost estimate for paid models (USD per million tokens) | `3` / `15` |
| `APP_SECRET_KEY` | Key for encrypting stored tokens (auto-generated in `data/` if empty) | |
| `ALLOW_LOCAL_DOCS` | Allow docs from `localhost` (needed for the mock; set `0` in production) | `1` |

`.env` and `data/` are in `.gitignore`, so your keys and tokens are never uploaded to GitHub.

---

## 13. Project structure

```text
integration-builder/
├─ run_demo.bat / run_demo.sh     Start the mock API + the app
├─ requirements.txt               Python libraries
├─ .env.example                   Settings template
├─ app/
│  ├─ main.py                     Web server and API endpoints
│  ├─ store.py                    Database, encrypted secrets, audit log
│  ├─ insights.py                 Unused-license calculations
│  ├─ settings.py                 Reads/writes .env
│  ├─ setup_llm.py                Terminal setup wizard for the AI provider
│  ├─ pipeline/
│  │  ├─ docs_ingest.py           Reads docs (HTML, OpenAPI, text)
│  │  ├─ profiler.py              AI → API profile + evidence check
│  │  ├─ codegen.py               AI → code + test-and-repair loop
│  │  ├─ safety.py                Static code scan
│  │  ├─ sandbox.py               Runs code in an isolated process
│  │  ├─ llm.py                   AI providers (free + paid), retries, model choice
│  │  ├─ demo_llm.py + demo/      Scripted demo responses
│  ├─ runtime/                    What generated code runs on (inside the sandbox)
│  │  ├─ runner.py                Sandbox process + checks
│  │  ├─ safe_http.py             Read-only, allowlisted HTTP client
│  │  ├─ base.py, schema.py       Connector contract + unified user schema
│  └─ static/                     The web interface
│     ├─ index.html, app.js       Screens and logic
│     ├─ fx.js, app.css           Visual design and animation
│     └─ vendor/                  Bundled libraries + fonts (works offline)
├─ mock_apis/                     Mock Calendly API (demo) + GitHub-style mock (tests)
├─ tests/                         Automated tests + end-to-end script
├─ benchmark/                     Multi-app benchmark (targets.yaml)
├─ frontend/                      Optional: Tailwind source to rebuild app.css
└─ docs/                          Safeguards, model choice, product brief, Figma guide, screenshots
```

---

## 14. API reference (for developers)

The UI uses these JSON endpoints. Long tasks return a `job_id`; poll `GET /api/jobs/{job_id}`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/config` | Current AI provider and models |
| GET / POST | `/api/llm/providers` · `/api/llm/config` | List providers · save provider, key and models |
| POST | `/api/llm/check` | Test the AI connection |
| POST | `/api/connectors` | Analyse docs → new connector (job) |
| GET / DELETE | `/api/connectors` · `/api/connectors/{id}` | List · details · delete |
| PUT | `/api/connectors/{id}/profile` | Confirm or edit the AI's profile |
| POST | `/api/connectors/{id}/credentials` | Save sandbox or production token (encrypted) |
| POST | `/api/connectors/{id}/generate` | Generate + test + repair (job) |
| GET | `/api/connectors/{id}/versions/{n}` · `…/download` | Version details · download code |
| POST | `/api/connectors/{id}/approve` | Approve a passing version |
| POST | `/api/connectors/{id}/sync` | Production sync (job) |
| GET | `/api/connectors/{id}/insights` | Unused-license insights |
| GET | `/api/audit` · `/api/metrics` | Audit log · pass-rate, time and cost metrics |

---

## 15. Tests and benchmark

```bash
pytest -q                     # 42 automated tests
python tests/e2e_flow.py      # full flow through the API (start the app first)
```

The tests cover:
- the static scan and sandbox escapes (malicious code)
- secret redaction
- the evidence check
- pagination (cursor and Link header)
- insights
- free-provider handling: model auto-pick, rate-limit waits, messy model output

**Benchmark on real APIs:** add apps to `benchmark/targets.yaml`, set their tokens as environment variables, then run:

```bash
python -m benchmark.run_benchmark      # writes benchmark/results.md and results.csv
```

It reports, per app:
- pass rate on the first try
- pass rate after self-healing
- attempts
- time
- tokens
- cost

---

## 16. Troubleshooting

| Problem | Fix |
|---|---|
| `run_demo.bat is not recognized` | In PowerShell, type `.\run_demo.bat`. Also run `dir`: `run_demo.bat` must be in the current folder. |
| `running scripts is disabled on this system` | `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, then activate again. |
| `python is not recognized` | Reinstall Python with **"Add to PATH"** ticked, or use `py` instead of `python`. |
| `No module named …` | The `(.venv)` prefix is missing: activate it, then `pip install -r requirements.txt`. |
| `Address already in use` | An old copy is running. Close old terminals and the "Mock Calendly API" window. |
| Page looks old after an update | Press **Ctrl + Shift + R** in the browser. |
| "Very little text was found on this page" | The docs site uses JavaScript. Paste the docs text, or use an OpenAPI spec URL. |
| "Demo mode only works with the bundled mock" | Set up a free AI provider in **AI setup**. |
| "rejected the API key" | Copy the key again with no spaces, then **Save & test**. |
| "rate limit" or "quota" messages | Free-tier limits: the app waits and retries. For daily limits, switch provider in **AI setup**. |
| All 3 attempts fail | Click **Regenerate**; check the flagged facts on the Review step; read the failed checks and **Run logs**. |
| Animations feel slow | The app switches to a lighter mode automatically. Turning on your OS's "reduce motion" setting also turns animations off. |

---

## 17. FAQ

**Is demo mode real AI?** No. Demo mode uses scripted responses to show the flow without an account, and it's clearly labelled in the app. With a provider set in **AI setup**, every analysis and every line of code comes from the real model.

**Can the generated code damage my account?** It can only make **GET** (read) requests, only to the app's own host, inside a sandbox with no file or process access. On top of that, use a read-only token with the minimum scopes shown on the Review step.

**Where are my tokens stored?** Encrypted (Fernet) in `data/builder.db` on your computer. They're never put into prompts sent to the AI, never written into code, and redacted from logs.

**Does it cost anything?** No. Gemini, Groq and OpenRouter have free tiers, and Ollama runs locally. Paid models (Claude) are optional.

**Which apps work?** Any REST/JSON API that uses an API key or Bearer token, with cursor, page, offset or Link-header pagination.

**What does the AI see?** The API documentation, the confirmed profile, and test errors and logs. It never sees your tokens.

---

## 18. Limitations and roadmap

**Current limitations:**
- The sandbox is a separate process with an audit hook and limits. Production should add a container or microVM boundary (gVisor or Firecracker) with a network egress proxy.
- No OAuth sign-in flow; tokens are pasted.
- Syncs run on demand; no scheduler or Slack/email alert routing yet.
- Docs sites rendered only with JavaScript need pasted text or an OpenAPI spec.
- Free models make more mistakes than paid ones; the test-and-repair loop catches them, but may need a regenerate.

**Roadmap** (details in [`docs/PRODUCT_BRIEF.md`](docs/PRODUCT_BRIEF.md)):
1. OAuth.
2. Scheduled syncs and alerts.
3. MicroVM sandbox.
4. A shared library of approved connectors, reusable across customers.
5. Auto-regenerate when an API changes.
6. Later, write actions such as removing seats, with stronger approvals.

---

## 19. Credits

Built with FastAPI, httpx, Pydantic, SQLite and cryptography (Python), and GSAP + ScrollTrigger, Lenis, Tailwind CSS and Lucide icons (UI). Fonts: Inter, Space Grotesk and JetBrains Mono. All UI libraries and fonts are bundled in `app/static/vendor`, so the app works offline. To change the styles: `cd frontend && npm install && npm run build:css`.
