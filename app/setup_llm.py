"""Interactive setup for a FREE AI provider.

    python -m app.setup_llm

Writes your choice to .env and runs a quick connection test.
"""
from __future__ import annotations

import getpass
import sys

from .pipeline.llm import LLM, PRESETS, LLMError
from .settings import load_env, save_env

CHOICES = [
    ("gemini", "Google Gemini - free tier, best quality of the free options, long context (recommended)"),
    ("groq", "Groq - free tier, very fast, smaller limits"),
    ("openrouter", "OpenRouter - free ':free' models, ~50 requests/day without credits"),
    ("ollama", "Ollama - runs on your own computer, fully offline, no account (needs ~8 GB RAM)"),
    ("demo", "Demo mode - scripted responses for the bundled mock API only"),
]

HOWTO = {
    "gemini": "1. Open https://aistudio.google.com/apikey and sign in with a Google account\n"
              "2. Click 'Create API key' (no credit card needed)\n3. Paste the key below",
    "groq": "1. Open https://console.groq.com/keys and sign up (no credit card)\n2. Click 'Create API Key'\n3. Paste it below",
    "openrouter": "1. Open https://openrouter.ai/keys and sign up (no credit card)\n2. Create a key\n3. Paste it below",
    "ollama": "1. Install Ollama from https://ollama.com/download\n2. In a terminal run:  ollama pull qwen2.5-coder:7b\n"
              "   (smaller PCs: qwen2.5-coder:3b; strong GPU: qwen2.5-coder:14b)\n3. Keep Ollama running",
}


def main() -> None:
    load_env()
    print("\nAI Integration Builder - free AI setup\n")
    for i, (k, desc) in enumerate(CHOICES, 1):
        print(f"  {i}. {desc}")
    raw = input("\nChoose 1-5 [1]: ").strip() or "1"
    try:
        provider = CHOICES[int(raw) - 1][0]
    except (ValueError, IndexError):
        sys.exit("Invalid choice")
    values = {"LLM_PROVIDER": provider, "LLM_BASE_URL": "", "PROFILE_MODEL": "", "CODEGEN_MODEL": ""}
    if provider in HOWTO:
        print("\n" + HOWTO[provider] + "\n")
    if provider in ("gemini", "groq", "openrouter"):
        key = getpass.getpass(f"Paste your {PRESETS[provider]['label']} API key (input hidden): ").strip()
        if not key:
            sys.exit("No key entered")
        values["LLM_API_KEY"] = key
    elif provider == "ollama":
        values["LLM_API_KEY"] = ""
        input("Press Enter once Ollama is installed and a model is pulled... ")
    save_env(values)
    if provider == "demo":
        print("\nSaved. Demo mode needs no key. Start with ./run_demo.sh (or .\\run_demo.bat)\n")
        return
    print("\nTesting connection (this may take a few seconds)...")
    try:
        r = LLM(notify=print).check()
    except LLMError as e:
        print(f"\nSaved to .env, but the test failed:\n  {e}\n")
        sys.exit(1)
    print(f"\nWorking!\n  Model for reading docs:  {r['profile_model']}\n  Model for writing code:  {r['codegen_model']}\n"
          f"  Response time:           {r['latency_s']}s\n\nSaved to .env. Start the app with ./run_demo.sh (or .\\run_demo.bat)\n")


if __name__ == "__main__":
    main()
