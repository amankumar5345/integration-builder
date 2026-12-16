"""Tiny .env loader/saver (no extra dependency)."""
from __future__ import annotations

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(ROOT, ".env")
LLM_KEYS = ("LLM_PROVIDER", "LLM_API_KEY", "LLM_BASE_URL", "PROFILE_MODEL", "CODEGEN_MODEL")


def load_env(override: bool = False) -> None:
    if not os.path.exists(ENV_PATH):
        return
    with open(ENV_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = re.sub(r"(^|\s)#.*$", "", v)  # inline comments (also after an empty value)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if override or k not in os.environ:
                os.environ[k] = v


def save_env(values: dict[str, str]) -> None:
    """Update keys in .env (creating it if needed) and in the current process."""
    lines: list[str] = []
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, encoding="utf-8") as f:
            lines = f.read().splitlines()
    seen = set()
    for i, line in enumerate(lines):
        m = re.match(r"\s*#?\s*([A-Z_][A-Z0-9_]*)\s*=", line)
        if m and m.group(1) in values and m.group(1) not in seen:
            lines[i] = f"{m.group(1)}={values[m.group(1)]}"
            seen.add(m.group(1))
    for k, v in values.items():
        if k not in seen:
            lines.append(f"{k}={v}")
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    try:
        os.chmod(ENV_PATH, 0o600)
    except OSError:
        pass
    for k, v in values.items():
        if v == "":
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
