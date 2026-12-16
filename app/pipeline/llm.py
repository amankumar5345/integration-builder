"""Model-agnostic LLM client with FREE providers built in.

Providers (LLM_PROVIDER):
  gemini      Google Gemini API free tier (key from Google AI Studio, no card)      <- recommended free option
  groq        Groq free tier (key from console.groq.com, no card), very fast
  openrouter  OpenRouter ':free' models (key from openrouter.ai, no card)
  ollama      local open models on your own computer: free, offline, no account
  anthropic   Claude (paid)
  openai      any OpenAI-compatible endpoint (set LLM_BASE_URL)
  demo        scripted responses for the bundled mock API (no key, no internet)

If PROFILE_MODEL / CODEGEN_MODEL are empty, the client asks the provider which models
your key can use and picks the best free one automatically.

Free tiers have small limits, so the client also:
  * waits and retries automatically on 429 rate limits (reads Retry-After / retryDelay)
  * spaces out calls (min interval per provider)
  * sizes prompts to the provider's budget (see `budget`)
"""
from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import httpx


@dataclass
class LLMResult:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    cost_usd: float = 0.0
    meta: dict = field(default_factory=dict)


class LLMError(Exception):
    pass


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, "").strip() or default


# ----------------------------------------------------------------------------- presets
# budget: docs chars sent for profiling / doc chars included in code generation / max output tokens
PRESETS: dict[str, dict] = {
    "gemini": {
        "label": "Google Gemini (free tier)", "free": True, "api": "openai",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "key_url": "https://aistudio.google.com/apikey",
        "prefer_profile": [r"flash-lite-latest$", r"flash-latest$", r"gemini-[\d.]+-flash-lite$", r"gemini-[\d.]+-flash$", r"flash"],
        "prefer_codegen": [r"flash-latest$", r"gemini-[\d.]+-flash$", r"flash(?!-lite)", r"flash"],
        "exclude": r"image|tts|audio|live|embedding|vision|aqa|learnlm|thinking-exp|preview-tts|robotics|native",
        "budget": {"docs": 60000, "codegen_docs": 20000, "max_out": 8192},
        "min_interval": 4.0,
    },
    "groq": {
        "label": "Groq (free tier)", "free": True, "api": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "key_url": "https://console.groq.com/keys",
        "prefer_profile": [r"gpt-oss-20b", r"llama-3\.3-70b", r"gpt-oss", r"llama-3\.1-8b-instant", r"instant"],
        "prefer_codegen": [r"gpt-oss-120b", r"llama-3\.3-70b", r"qwen.*coder", r"qwen3", r"kimi", r"gpt-oss", r"70b"],
        "exclude": r"whisper|tts|guard|playai|distil|compound|orpheus|prompt-guard|safeguard",
        # free tier has low tokens-per-minute limits, so keep prompts small
        "budget": {"docs": 14000, "codegen_docs": 0, "max_out": 4096},
        "min_interval": 2.0,
    },
    "openrouter": {
        "label": "OpenRouter (free models)", "free": True, "api": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "key_url": "https://openrouter.ai/keys",
        "only": r":free$",
        "prefer_profile": [r"gemini.*flash.*:free", r"llama-3\.3-70b.*:free", r"gpt-oss.*:free", r"qwen.*:free", r":free"],
        "prefer_codegen": [r"qwen.*coder.*:free", r"deepseek.*:free", r"gpt-oss-120b:free", r"llama-3\.3-70b.*:free", r"qwen.*:free", r":free"],
        "exclude": r"vision|vl-|image|audio",
        "budget": {"docs": 40000, "codegen_docs": 10000, "max_out": 6000},
        "min_interval": 3.5,
    },
    "ollama": {
        "label": "Ollama (local, offline)", "free": True, "api": "ollama",
        "base_url": "http://localhost:11434",
        "key_url": "https://ollama.com/download",
        "prefer_profile": [r"qwen2\.5-coder", r"qwen3", r"qwen2\.5", r"llama3\.1", r"llama3", r"gemma", r"mistral"],
        "prefer_codegen": [r"qwen2\.5-coder", r"qwen3-coder", r"deepseek-coder", r"qwen3", r"codellama", r"llama3\.1", r"llama3"],
        "exclude": r"embed|bge|nomic|minilm",
        # num_ctx is sent with every request (Ollama's default context is small)
        "budget": {"docs": 24000, "codegen_docs": 6000, "max_out": 4096, "num_ctx": 16384},
        "min_interval": 0.0,
    },
    "anthropic": {
        "label": "Anthropic Claude (paid)", "free": False, "api": "anthropic",
        "base_url": "https://api.anthropic.com", "key_url": "https://console.anthropic.com",
        "default_profile": "claude-haiku-5-5", "default_codegen": "claude-sonnet-5-5",
        "budget": {"docs": 60000, "codegen_docs": 25000, "max_out": 8000}, "min_interval": 0.0,
    },
    "openai": {
        "label": "OpenAI-compatible", "free": False, "api": "openai",
        "base_url": "https://api.openai.com/v1", "key_url": "",
        "prefer_profile": [r"mini", r"."], "prefer_codegen": [r"."],
        "exclude": r"embedding|whisper|tts|dall|image|audio|realtime|moderation|transcribe|search",
        "budget": {"docs": 60000, "codegen_docs": 25000, "max_out": 8000}, "min_interval": 0.0,
    },
    "demo": {
        "label": "Demo (scripted, offline)", "free": True, "api": "demo", "base_url": "", "key_url": "",
        "budget": {"docs": 60000, "codegen_docs": 25000, "max_out": 8000}, "min_interval": 0.0,
    },
}

_last_call: dict[str, float] = {}
_call_lock = threading.Lock()
_model_cache: dict[str, tuple[float, list[str]]] = {}


def strip_reasoning(text: str) -> str:
    """Remove <think>...</think> blocks that some open models (Qwen3, DeepSeek-R1) emit."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I)
    return re.sub(r"^.*?</think>", "", text, flags=re.S | re.I).strip()


class LLM:
    def __init__(self, notify: Optional[Callable[[str], None]] = None) -> None:
        self.provider = _env("LLM_PROVIDER", "demo").lower()
        if self.provider not in PRESETS:
            raise LLMError(f"Unknown LLM_PROVIDER '{self.provider}'. Use one of: {', '.join(PRESETS)}.")
        self.preset = PRESETS[self.provider]
        self.api = self.preset["api"]
        self.api_key = _env("LLM_API_KEY")
        self.base_url = _env("LLM_BASE_URL", self.preset["base_url"]).rstrip("/")
        self.notify = notify or (lambda msg: None)
        b = dict(self.preset["budget"])
        b["docs"] = int(_env("DOCS_MAX_CHARS", str(b["docs"])))
        b["codegen_docs"] = int(_env("CODEGEN_DOCS_CHARS", str(b["codegen_docs"])))
        if self.provider == "ollama":
            b["num_ctx"] = int(_env("OLLAMA_NUM_CTX", str(b["num_ctx"])))
        self.budget = b
        self.min_interval = float(_env("LLM_MIN_INTERVAL_S", str(self.preset["min_interval"])))
        self.price_in = float(_env("PRICE_PER_MTOK_IN", "0") or 0)
        self.price_out = float(_env("PRICE_PER_MTOK_OUT", "0") or 0)
        if self.api not in ("demo", "ollama") and not self.api_key:
            hint = f" Get a free key at {self.preset['key_url']}" if self.preset.get("key_url") else ""
            raise LLMError(f"LLM_API_KEY is not set for provider '{self.provider}'.{hint} "
                           f"Run `python -m app.setup_llm` to configure, or use LLM_PROVIDER=demo.")
        self.profile_model = _env("PROFILE_MODEL", self.preset.get("default_profile", ""))
        self.codegen_model = _env("CODEGEN_MODEL", self.preset.get("default_codegen", ""))
        if self.api == "demo":
            self.profile_model = self.codegen_model = "demo-scripted"

    # ------------------------------------------------------------------ info
    @property
    def is_demo(self) -> bool:
        return self.api == "demo"

    @property
    def is_free(self) -> bool:
        return bool(self.preset.get("free"))

    def describe(self) -> dict:
        key = f"{self.provider}|{self.base_url}|{self.api_key[-6:]}"
        if (not self.profile_model or not self.codegen_model) and key in _model_cache:
            try:
                self.resolve_models()  # uses cached model list, no network call
            except LLMError:
                pass
        return {"provider": self.provider, "label": self.preset["label"], "free": self.is_free,
                "profile_model": self.profile_model or "(auto)", "codegen_model": self.codegen_model or "(auto)",
                "demo": self.is_demo, "budget": self.budget}

    # ------------------------------------------------------------------ model discovery
    def list_models(self) -> list[str]:
        if self.api == "demo":
            return ["demo-scripted"]
        key = f"{self.provider}|{self.base_url}|{self.api_key[-6:]}"
        hit = _model_cache.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        try:
            if self.api == "ollama":
                r = httpx.get(f"{self.base_url}/api/tags", timeout=10)
                r.raise_for_status()
                names = [m["name"] for m in r.json().get("models", [])]
            elif self.api == "anthropic":
                r = httpx.get(f"{self.base_url}/v1/models", timeout=15,
                              headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"})
                r.raise_for_status()
                names = [m["id"] for m in r.json().get("data", [])]
            else:
                r = httpx.get(f"{self.base_url}/models", timeout=20, headers={"Authorization": f"Bearer {self.api_key}"})
                r.raise_for_status()
                data = r.json()
                items = data.get("data", data.get("models", []))
                names = [(m.get("id") or m.get("name") or "") for m in items]
        except httpx.ConnectError:
            if self.api == "ollama":
                raise LLMError("Cannot reach Ollama at " + self.base_url + ". Install it from https://ollama.com/download "
                               "and make sure it is running (`ollama serve`).")
            raise LLMError(f"Cannot reach {self.preset['label']} at {self.base_url}.")
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 403):
                raise LLMError(f"{self.preset['label']} rejected the API key ({e.response.status_code}). Check LLM_API_KEY.")
            raise LLMError(f"Could not list models: HTTP {e.response.status_code} {e.response.text[:200]}")
        names = [n.replace("models/", "") for n in names if n]
        _model_cache[key] = (time.time(), names)
        return names

    def _pick(self, role: str) -> str:
        names = self.list_models()
        if not names:
            if self.api == "ollama":
                raise LLMError("No models installed in Ollama. Run: ollama pull qwen2.5-coder:7b")
            raise LLMError("The provider returned no models for this key.")
        only = self.preset.get("only")
        excl = self.preset.get("exclude")
        cands = [n for n in names if (not only or re.search(only, n)) and not (excl and re.search(excl, n, re.I))]
        if not cands:
            raise LLMError(f"No suitable free models found. Available: {', '.join(names[:15])}")
        for pat in self.preset.get(f"prefer_{role}", [r"."]):
            matches = [n for n in cands if re.search(pat, n, re.I)]
            if matches:
                return sorted(matches, key=lambda n: (("latest" not in n), ("preview" in n or "exp" in n), -len(re.findall(r"\d", n)), n))[0] \
                    if self.provider == "gemini" else matches[0]
        return cands[0]

    def resolve_models(self) -> tuple[str, str]:
        if not self.profile_model:
            self.profile_model = self._pick("profile")
        if not self.codegen_model:
            self.codegen_model = self._pick("codegen")
        return self.profile_model, self.codegen_model

    def check(self) -> dict:
        """Connectivity test used by the setup wizard and the UI."""
        models = self.list_models()
        p, c = self.resolve_models()
        t0 = time.monotonic()
        res = self.complete(role="profile", system="Reply with exactly: OK", user="Say OK.", max_tokens=1500)
        return {"ok": True, "profile_model": p, "codegen_model": c, "reply": res.text[:50],
                "latency_s": round(time.monotonic() - t0, 2), "models_available": len(models),
                "sample_models": models[:12]}

    # ------------------------------------------------------------------ completion
    def complete(self, *, role: str, system: str, user: str, max_tokens: Optional[int] = None,
                 temperature: float = 0.1) -> LLMResult:
        max_tokens = min(max_tokens or self.budget["max_out"], self.budget["max_out"])
        t0 = time.monotonic()
        if self.api == "demo":
            from . import demo_llm
            res = demo_llm.respond(system=system, user=user)
            res.latency_s = time.monotonic() - t0
            return res
        self.resolve_models()
        model = self.profile_model if role == "profile" else self.codegen_model
        self._pace()
        if self.api == "anthropic":
            res = self._anthropic(model, system, user, max_tokens, temperature)
        elif self.api == "ollama":
            res = self._ollama(model, system, user, max_tokens, temperature)
        else:
            res = self._openai(model, system, user, max_tokens, temperature)
        res.text = strip_reasoning(res.text)
        if not res.text.strip():
            raise LLMError(f"Model {model} returned an empty answer (it may have used all tokens on reasoning). "
                           "Try another model via CODEGEN_MODEL/PROFILE_MODEL.")
        res.latency_s = round(time.monotonic() - t0, 2)
        res.cost_usd = 0.0 if self.is_free else round(res.input_tokens / 1e6 * self.price_in + res.output_tokens / 1e6 * self.price_out, 5)
        return res

    def _pace(self) -> None:
        if self.min_interval <= 0:
            return
        with _call_lock:
            wait = _last_call.get(self.provider, 0) + self.min_interval - time.time()
            if wait > 0:
                time.sleep(wait)
            _last_call[self.provider] = time.time()

    # ------------------------------------------------------------------ providers
    def _anthropic(self, model: str, system: str, user: str, max_tokens: int, temperature: float) -> LLMResult:
        body = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "system": system,
                "messages": [{"role": "user", "content": user}]}
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        data = self._post(self.base_url + "/v1/messages", body, headers)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        u = data.get("usage", {})
        return LLMResult(text=text, model=data.get("model", model), input_tokens=u.get("input_tokens", 0),
                         output_tokens=u.get("output_tokens", 0))

    def _openai(self, model: str, system: str, user: str, max_tokens: int, temperature: float) -> LLMResult:
        body = {"model": model, "temperature": temperature, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        headers = {"Authorization": f"Bearer {self.api_key}", "content-type": "application/json"}
        if self.provider == "openrouter":
            headers.update({"HTTP-Referer": "http://localhost:8800", "X-Title": "AI Integration Builder"})
        data = self._post(self.base_url + "/chat/completions", body, headers)
        if data.get("error"):
            raise LLMError(f"{self.preset['label']} error: {str(data['error'])[:300]}")
        choice = (data.get("choices") or [{}])[0]
        text = (choice.get("message") or {}).get("content") or ""
        u = data.get("usage") or {}
        return LLMResult(text=text, model=data.get("model", model), input_tokens=u.get("prompt_tokens", 0),
                         output_tokens=u.get("completion_tokens", 0))

    def _ollama(self, model: str, system: str, user: str, max_tokens: int, temperature: float) -> LLMResult:
        body = {"model": model, "stream": False,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": {"temperature": temperature, "num_ctx": self.budget["num_ctx"], "num_predict": max_tokens}}
        data = self._post(self.base_url + "/api/chat", body, {"content-type": "application/json"}, timeout=900)
        return LLMResult(text=(data.get("message") or {}).get("content", ""), model=data.get("model", model),
                         input_tokens=data.get("prompt_eval_count", 0), output_tokens=data.get("eval_count", 0))

    def _post(self, url: str, body: dict, headers: dict, timeout: float = 240) -> dict:
        max_attempts = int(_env("LLM_MAX_RETRIES", "6"))
        last = ""
        for attempt in range(max_attempts):
            try:
                r = httpx.post(url, json=body, headers=headers, timeout=timeout)
            except httpx.ConnectError:
                raise LLMError(f"Cannot connect to {self.preset['label']} at {self.base_url}"
                               + (" - is Ollama running?" if self.api == "ollama" else ""))
            except httpx.HTTPError as e:
                last = f"network error: {e}"
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 429 or r.status_code in (500, 502, 503, 504, 529):
                if r.status_code != 429 and attempt >= 2:
                    break  # server errors: give up quickly instead of waiting minutes
                wait = self._retry_wait(r, attempt) if r.status_code == 429 else 3.0 * (attempt + 1)
                last = f"{r.status_code}: {r.text[:300]}"
                if r.status_code == 429 and self._daily_quota_exhausted(r.text):
                    raise LLMError(f"{self.preset['label']}: free daily quota reached ({r.text[:160]}). "
                                   "Try again later, or switch provider (e.g. LLM_PROVIDER=groq or ollama) to continue now.")
                if attempt < max_attempts - 1:
                    self.notify(f"{'Free-tier rate limit' if r.status_code == 429 else 'Provider busy'} "
                                f"({r.status_code}); waiting {wait:.0f}s and retrying ({attempt + 1}/{max_attempts - 1})...")
                    time.sleep(wait)
                    continue
                break
            if r.status_code == 413 or (r.status_code == 400 and re.search(r"context|too long|token", r.text, re.I)):
                raise LLMError(f"Prompt too large for this model/free tier ({r.status_code}). Lower DOCS_MAX_CHARS "
                               f"(now {self.budget['docs']}) or pick a model with a bigger context. {r.text[:200]}")
            if r.status_code in (401, 403):
                raise LLMError(f"{self.preset['label']} rejected the API key ({r.status_code}). Check LLM_API_KEY.")
            if r.status_code == 404:
                raise LLMError(f"Model or endpoint not found (404): {r.text[:300]}. "
                               "Leave PROFILE_MODEL/CODEGEN_MODEL empty to auto-select an available model.")
            if r.status_code >= 400:
                raise LLMError(f"LLM API error {r.status_code}: {r.text[:500]}")
            return r.json()
        raise LLMError(f"{self.preset['label']} is unavailable or rate-limited after retries ({last[:200]}). "
                       "Wait a minute and try again, or switch provider.")

    @staticmethod
    def _daily_quota_exhausted(body: str) -> bool:
        return bool(re.search(r"per ?day|daily|PerDay|RPD|requests per day|free-models-per-day", body, re.I)) and \
            not re.search(r"per ?minute|PerMinute|RPM|TPM", body, re.I)

    @staticmethod
    def _retry_wait(r: httpx.Response, attempt: int) -> float:
        h = r.headers.get("retry-after")
        if h:
            try:
                return min(float(h) + 1, 90)
            except ValueError:
                pass
        m = re.search(r'retryDelay"?\s*:\s*"?(\d+(?:\.\d+)?)s', r.text) or \
            re.search(r"try again in (?:(\d+)m)?(\d+(?:\.\d+)?)s", r.text)
        if m:
            if m.re.pattern.startswith("try again") and m.lastindex == 2:
                return min(float(m.group(1) or 0) * 60 + float(m.group(2)) + 1, 90)
            return min(float(m.group(1)) + 1, 90)
        return min(5 * (2 ** attempt), 60)
