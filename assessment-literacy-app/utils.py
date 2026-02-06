"""
Shared utilities: PII scrubbing, logging, config.
"""
import os

# Prevent __pycache__ in project folder (keeps workspace tidy)
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

import re
import hashlib
import json
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Model: all AI calls must use GPT-5.2 per spec
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.2")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")


def get_openai_client():
    """Return OpenAI client; key must be in env."""
    if not OPENAI_API_KEY:
        raise ValueError(
            "OPENAI_API_KEY not set. Add it to .env (see .env.example)."
        )
    from openai import OpenAI
    return OpenAI(api_key=OPENAI_API_KEY)


def scrub_pii(text: str) -> str:
    """
    Basic PII scrubber: reduce risk of storing student names.
    Removes common name-like patterns and replaces with placeholders.
    """
    if not text or not isinstance(text, str):
        return text
    # Simple: replace 2+ consecutive capitalized words (likely names)
    text = re.sub(
        r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b",
        "[Name]",
        text,
    )
    # Email
    text = re.sub(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        "[Email]",
        text,
    )
    return text


def prompt_hash(prompt: str) -> str:
    """Stable hash for caching/logging."""
    return hashlib.sha256(prompt.encode()).hexdigest()[:16]


def log_run(
    timestamp: str,
    rubric_version: str,
    model_version: str,
    prompt_hash_val: str,
    outputs: dict,
    log_path: str | None = None,
):
    """Append run log for reliability/audit."""
    path = log_path or Path("run_log.jsonl")
    entry = {
        "timestamp": timestamp or datetime.utcnow().isoformat() + "Z",
        "rubric_version": rubric_version,
        "model_version": model_version,
        "prompt_hash": prompt_hash_val,
        "outputs": outputs,
    }
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")
