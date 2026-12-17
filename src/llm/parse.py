"""Model output is untrusted input: find the JSON, then validate it against the schema."""
import json
import re

from pydantic import ValidationError

from .schema import ModelAnswer

FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class InvalidAnswer(Exception):
    """The model's text could not be turned into a valid ModelAnswer. str(e) is the reason we send back in a repair."""


def parse_answer(raw: str | None) -> ModelAnswer:
    if not raw or not raw.strip():
        raise InvalidAnswer("empty answer (the model returned no text; a refusal counts as this)")
    text = FENCE.sub("", raw.strip())
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise InvalidAnswer("no JSON object found in the answer")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise InvalidAnswer(f"the JSON does not parse: {e.msg} at position {e.pos}") from None
    try:
        return ModelAnswer.model_validate(data)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'object'}: {err['msg']}" for err in e.errors())
        raise InvalidAnswer(f"the JSON does not match the schema: {problems}") from None
