"""Unit tests for free-provider handling: model auto-selection, rate-limit waits, tolerant parsing."""
import os
import sys

import httpx
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.pipeline import llm as L  # noqa: E402
from app.pipeline.codegen import extract  # noqa: E402
from app.pipeline.profiler import normalize_profile, parse_json  # noqa: E402


def make(provider, models, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_API_KEY", "k" * 20)
    for v in ("PROFILE_MODEL", "CODEGEN_MODEL", "LLM_BASE_URL"):
        monkeypatch.delenv(v, raising=False)
    m = L.LLM()
    monkeypatch.setattr(m, "list_models", lambda: models)
    return m


def test_gemini_picks_flash_and_skips_image_models(monkeypatch):
    m = make("gemini", ["gemini-3.0-flash-image", "gemini-embedding-001", "gemini-3.0-flash", "gemini-flash-latest",
                        "gemini-flash-lite-latest", "gemini-3.0-pro-preview"], monkeypatch)
    assert m.resolve_models() == ("gemini-flash-lite-latest", "gemini-flash-latest")


def test_openrouter_only_free_models(monkeypatch):
    m = make("openrouter", ["anthropic/claude-sonnet", "qwen/qwen3-coder:free", "meta-llama/llama-3.3-70b-instruct:free"], monkeypatch)
    p, c = m.resolve_models()
    assert p.endswith(":free") and c == "qwen/qwen3-coder:free"


def test_groq_skips_whisper_and_guard(monkeypatch):
    m = make("groq", ["whisper-large-v3", "meta-llama/llama-guard-4-12b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"], monkeypatch)
    assert m.resolve_models() == ("openai/gpt-oss-20b", "openai/gpt-oss-120b")


def test_ollama_needs_no_key_and_prefers_coder(monkeypatch):
    m = make("ollama", ["nomic-embed-text:latest", "llama3.1:8b", "qwen2.5-coder:7b"], monkeypatch)
    assert m.resolve_models() == ("qwen2.5-coder:7b", "qwen2.5-coder:7b")
    assert m.budget["num_ctx"] >= 8192


def test_missing_key_gives_helpful_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    with pytest.raises(L.LLMError, match="aistudio.google.com"):
        L.LLM()


@pytest.mark.parametrize("status,headers,body,expected", [
    (429, {"retry-after": "7"}, "", 8),
    (429, {}, '{"details":[{"retryDelay": "21s"}]}', 22),
    (429, {}, "Rate limit reached. Please try again in 1m30.5s.", 91 if False else 90),
    (429, {}, "slow down", 5),
])
def test_retry_wait_parsing(status, headers, body, expected):
    r = httpx.Response(status, headers=headers, text=body)
    assert L.LLM._retry_wait(r, 0) == expected


def test_daily_quota_detection():
    assert L.LLM._daily_quota_exhausted("Quota exceeded for metric GenerateRequestsPerDayPerProjectPerModel-FreeTier")
    assert not L.LLM._daily_quota_exhausted("Quota exceeded for metric GenerateRequestsPerMinutePerProjectPerModel-FreeTier")


def test_reasoning_tags_and_missing_fences():
    assert L.strip_reasoning("<think>plan</think>answer") == "answer"
    code, _ = extract("<think>x</think>\nfrom runtime import BaseConnector\nclass Connector(BaseConnector):\n    pass\n")
    assert code.startswith("from runtime") and "class Connector" in code


def test_tolerant_json_and_profile_normalization():
    p = normalize_profile(parse_json('Sure! {"auth": {"confidence": "high",}, "endpoints": [{"path": "/users", "purpose": "List Users"}], "warnings": null}'))
    assert p["auth"]["confidence"] == 0.9 and p["endpoints"][0]["purpose"] == "list_users" and p["warnings"] == []
