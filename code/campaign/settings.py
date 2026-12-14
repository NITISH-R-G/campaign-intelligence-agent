"""Secure configuration loading.

The OpenAI key comes from the OPENAI_API_KEY environment variable or, if that is unset, from
code/.env (git-excluded and excluded from code.zip by tools/orchestrate/package.py). The key value is
placed only in os.environ and the OpenAI client; it is never returned, printed, logged or traced.
`key_status()` reports only whether a key is configured and where it came from.
"""
from __future__ import annotations

import os
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = CODE_DIR / ".env"
KEY = "OPENAI_API_KEY"


def load_env(path: Path = ENV_FILE) -> str | None:
    """Load KEY=VALUE lines into os.environ without overriding variables already set.
    Returns the source of OPENAI_API_KEY ("environment", ".env") or None. Never returns a value."""
    if os.environ.get(KEY, "").strip():
        return "environment"
    if not Path(path).is_file():
        return None
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name, value = name.strip(), value.strip().strip('"').strip("'")
        if name and value and not os.environ.get(name):
            os.environ[name] = value
    return ".env" if os.environ.get(KEY, "").strip() else None


def key_status() -> dict:
    src = load_env()
    return {"configured": src is not None, "source": src}


def openai_client(timeout_s: float = 180.0):
    """OpenAI client for costguard: SDK retries off (every retry must be a ledger reservation)."""
    if load_env() is None:
        raise RuntimeError(f"{KEY} is not configured: set it in the environment or in code/.env (see code/.env.example)")
    import openai
    return openai.OpenAI(max_retries=0, timeout=timeout_s)


if __name__ == "__main__":
    s = key_status()
    print(f"{KEY} configured: {'yes' if s['configured'] else 'no'}" + (f" (source: {s['source']})" if s["configured"] else ""))
