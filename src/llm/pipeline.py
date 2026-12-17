"""call -> parse -> validate -> repair once -> give up cleanly."""
from .client import complete
from .parse import InvalidAnswer, parse_answer
from .prompts import build_messages
from .quarantine import quarantine
from .schema import ModelAnswer

REPAIR_INSTRUCTION = (
    "Your previous answer was rejected for this reason: {error}. "
    "Return only corrected JSON matching the schema, with exactly the four fields and only the allowed values."
)


class Unrepairable(Exception):
    """Two answers in a row failed validation. Already quarantined."""


def classify(version: str, title: str, description: str, client=None) -> tuple[ModelAnswer, bool]:
    """Returns (answer, repaired). Raises Unrepairable after one failed repair."""
    messages = build_messages(version, title, description)
    attempts = []
    for attempt in range(2):  # the first answer, then exactly one repair
        res = complete(messages, client=client, repair=attempt > 0, prompt_version=version)
        raw = res.choices[0].message.content
        try:
            return parse_answer(raw), attempt > 0
        except InvalidAnswer as e:
            attempts.append({"raw": raw, "error": str(e)})
            messages = messages + [
                {"role": "assistant", "content": raw or ""},
                {"role": "user", "content": REPAIR_INSTRUCTION.format(error=e)},
            ]
    quarantine(title=title, description=description, prompt_version=version, attempts=attempts)
    raise Unrepairable(attempts[-1]["error"])
