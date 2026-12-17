"""Answers that failed validation twice are set aside with the reason, never returned."""
import json
from datetime import datetime, timezone
from pathlib import Path

QUARANTINE = Path(__file__).resolve().parents[2] / "logs" / "quarantine.jsonl"


def quarantine(*, title: str, description: str, prompt_version: str, attempts: list[dict]) -> None:
    QUARANTINE.parent.mkdir(parents=True, exist_ok=True)
    line = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prompt_version": prompt_version,
        "input": {"title": title, "description": description},
        "attempts": attempts,  # each: {"raw": model text, "error": why it was rejected}
    }
    with QUARANTINE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
