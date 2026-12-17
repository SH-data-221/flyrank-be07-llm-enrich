"""Prompts are files with versions, not strings in a route."""
import json
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


@lru_cache
def load_prompt(version: str) -> str:
    path = PROMPTS_DIR / f"enrich-{version}.md"
    if not path.exists():
        raise FileNotFoundError(f"no prompt file {path.name}")
    return path.read_text(encoding="utf-8")


def build_messages(version: str, title: str, description: str) -> list[dict]:
    """System = our spec. User = the untrusted book, JSON-encoded so it cannot break out of its quotes."""
    return [
        {"role": "system", "content": load_prompt(version)},
        {"role": "user", "content": json.dumps({"title": title, "description": description}, ensure_ascii=False)},
    ]
