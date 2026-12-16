# Run everything for free

Everything in this project is free and open-source (Python, FastAPI, SQLite, the mock API). It runs on your own laptop, so there's no hosting cost. The only part that could cost money is the AI model, and there are four **free** options built in.

| Option | Cost | Account | Quality for this task | Limits (check your own dashboard; they change) | Best for |
|---|---|---|---|---|---|
| **Google Gemini** (recommended) | free tier | Google account, no card | good; long context reads big docs | a few requests per minute and a daily cap per model | best free results |
| **Groq** | free tier | sign-up, no card | good on larger open models | low tokens-per-minute; daily caps per model | speed |
| **OpenRouter `:free` models** | free | sign-up, no card | varies by model | ~20/minute, ~50 requests/day (one connector uses ~3–5) | trying different models |
| **Ollama** (local) | free forever | none | OK with 7B coder models; better with 14B+ | only your computer's speed and RAM | offline, private, unlimited |
| Demo mode | free | none | scripted | works only with the bundled mock API | showing the flow with no setup |

## Quickest path (5 minutes)
1. Get a free Gemini key: <https://aistudio.google.com/apikey> → **Create API key**.
2. Start the app: `./run_demo.sh` (Windows: `.\run_demo.bat`) and open <http://localhost:8800>.
3. Open **⚙ AI setup** in the sidebar → choose **Google Gemini** → paste the key → **Save & test**.
4. Build an integration. The app picks the models automatically.

Or do it in the terminal: `python -m app.setup_llm`.

## Ollama (no account, fully offline)
```bash
# install from https://ollama.com/download, then:
ollama pull qwen2.5-coder:7b        # ~5 GB; on a weak laptop try qwen2.5-coder:3b, on a good GPU qwen2.5-coder:14b
```
In **AI setup**, choose **Ollama** → **Save & test**. The app sends a 16k-token context size with each request (Ollama's default is small, which would cut off the docs). Change it with `OLLAMA_NUM_CTX` in `.env`. Small local models need more repair attempts; the self-healing loop is what makes them usable.

## How the app copes with free-tier limits (built in)
- **Automatic model choice:** it asks the provider which models your key can use and picks a suitable free one. No model names to look up; names change often.
- **Rate limits:** on a 429 it reads the provider's wait time (Retry-After or Gemini's `retryDelay`), shows *"Free-tier rate limit; waiting 20s…"* in the UI and retries. It also spaces calls out.
- **Daily quota used up:** a clear message suggesting another free provider, instead of retrying forever.
- **Small token limits (Groq):** docs and prompts are trimmed to fit (`DOCS_MAX_CHARS`, `CODEGEN_DOCS_CHARS` in `.env` to tune).
- **Weaker models:** answers wrapped in `<think>` tags, missing code fences, or slightly broken JSON are cleaned up automatically. Anything still wrong is caught by the grounding check and sandbox tests, and fixed by the repair loop.
- **Cost shown as $0** for free providers.

## Good to know
- On free tiers, providers may use your prompts to improve their products. The app only sends **API documentation and generated code** to the AI. Your API tokens are never included in prompts.
- If one provider hits its daily cap, switch to another in **AI setup**; your connectors and data are kept.
- A typical connector needs 3–5 AI calls: 1 to read docs, 1 to write code, and 1–3 repairs.
