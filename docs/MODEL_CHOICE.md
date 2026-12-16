# Which AI model, and why

## Short answer
**Use two models, routed by task, behind a provider-agnostic interface:**

| Task | What it needs | Default |
|---|---|---|
| **Read docs → API profile** (`PROFILE_MODEL`) | long context, accurate extraction, structured JSON, cheap (runs on large docs) | a fast, low-cost model, e.g. **Claude Haiku** (`claude-haiku-5-5`) |
| **Write and repair code** (`CODEGEN_MODEL`) | strongest coding and debugging, follows a strict contract, reasons over error logs | a top coding model, e.g. **Claude Sonnet** (`claude-sonnet-5-5`) |

The app also supports any **OpenAI-compatible** API (OpenAI, Google Gemini's OpenAI-compatible endpoint, Groq, OpenRouter, or a **local model via Ollama**) by changing `.env`. The final choice should be made with the benchmark, not by opinion.

## Free options (what the prototype uses by default)
For a zero-cost setup, the same two-role design works with free providers (see `docs/FREE_SETUP.md`):

| Provider | Docs model (auto-picked) | Code model (auto-picked) | Trade-off |
|---|---|---|---|
| Google Gemini free tier | Flash-Lite | Flash | best free quality and long context; few requests per minute (the app waits and retries) |
| Groq free tier | smaller open model | largest available open model (e.g. gpt-oss-120b) | very fast; small tokens-per-minute, so prompts are trimmed |
| OpenRouter `:free` | general free model | free coder model | flexible; ~50 requests/day |
| Ollama (local) | qwen2.5-coder | qwen2.5-coder | offline and private; weaker, needs more repair attempts |

This shows the design is **model-agnostic**: safety and correctness come from the platform (grounding, sandbox, tests), so even free or small models produce connectors that are safe; they just need more repair attempts.

## Why this split
- **Cost:** most tokens go to reading docs, a pure extraction job. A cheaper model does it well, and the grounding check catches its mistakes.
- **Quality where it matters:** code generation and especially **repair** (reading a failing check and logs and finding the root cause) is where stronger models clearly beat cheaper ones. Better repair means fewer attempts and less engineer time.
- **Safety doesn't depend on the model.** Read-only access, allowed hosts and secret handling are enforced by the platform. A weaker or cheaper model can only produce code that fails tests, never code that does damage.

## Why Claude as the default
- Strong at code and at following a fixed interface (`Connector(BaseConnector)`), with long context for big API docs.
- Good at following "quote the source" instructions, which the grounding check relies on.
- **Enterprise fit:** CloudEagle's customers are IT and security teams; data-handling terms and regional hosting options matter. Claude is also available through AWS Bedrock and Google Vertex AI, which helps with customers' procurement and data-residency needs.

## Alternatives considered
| Option | When it's the better choice |
|---|---|
| OpenAI / Gemini models | if the benchmark shows a better pass rate or lower cost for this task, or the company already has a contract |
| Open-weight models (via Ollama or vLLM) | customers who don't allow API docs or code to leave their environment (on-prem or VPC); expect more repair attempts |
| Fine-tuning | **not now.** Prompting with a strict contract plus test-driven repair works without training data. Revisit after collecting hundreds of approved connectors (a natural fine-tuning dataset). |

## Techniques used (matter more than the model)
1. **Two-stage pipeline:** docs → structured profile (checked by a human) → code. This is more reliable than "docs → code" in one prompt.
2. **Grounded extraction:** every claim must carry a quote, and quotes are checked against the docs.
3. **Fixed contract plus runtime:** the model fills in a small, well-defined class; the platform supplies the HTTP client, retries and limits.
4. **Test-driven self-repair:** real sandbox checks become precise feedback ("stopped after 1 page but the last response still had `pagination.next_page_token`").
5. **Relevance filtering:** long docs are scored by keywords (auth, pagination, users, rate limit) so the most useful parts fit the context.
6. **Low temperature (0.1)** for consistent output.

## How to decide with data
Run `python -m benchmark.run_benchmark` with each candidate model on 3–5 real APIs (Calendly, GitHub org members, Slack users, Zoom, HubSpot) and compare:
- pass rate on the first try
- pass rate after self-healing
- average attempts
- time to a working connector
- cost per connector (set `PRICE_PER_MTOK_IN` / `PRICE_PER_MTOK_OUT` from the provider's current pricing page)

Pick the cheapest model pair that reaches the target pass rate (e.g. ≥90% after self-healing).
