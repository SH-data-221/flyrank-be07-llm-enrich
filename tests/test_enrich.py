"""Offline tests: a fake OpenAI-compatible provider, so no quota is spent."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import src.llm.client as client_mod
import src.llm.pipeline as pipeline_mod
from src.llm.flags import quality_flags
from src.llm.parse import InvalidAnswer, parse_answer
from src.main import app

GOOD = {"category": "poetry", "audience": "all_ages", "summary": "A collection of humorous poems.", "confidence": 0.9}
BOOK = {"title": "A Light in the Attic", "description": "Poems and drawings by Shel Silverstein."}


def completion(content: str) -> dict:
    return {"id": "x", "object": "chat.completion", "created": 0, "model": "fake-model",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}}


@pytest.fixture
def fake(monkeypatch):
    """Queue up provider responses; returns the list of requests the endpoint made."""
    monkeypatch.setenv("LLM_BASE_URL", "http://fake.local/v1")
    monkeypatch.setenv("LLM_MODEL", "fake-model")
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.delenv("LLM_STUB", raising=False)
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("PROMPT_VERSION", "v2")
    monkeypatch.setattr(client_mod, "SLEEP", lambda s: sleeps.append(s))
    queue, seen, sleeps = [], [], []

    def handler(request: httpx.Request):
        seen.append(json.loads(request.content))
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    http = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(pipeline_mod, "complete",
                        lambda messages, client=None, **kw: client_mod.complete(messages, client_mod.make_client(http), **kw))
    return queue, seen, sleeps


api = TestClient(app)


def test_happy_path(fake):
    queue, seen, _ = fake
    queue.append(httpx.Response(200, json=completion("```json\n" + json.dumps(GOOD) + "\n```")))
    r = api.post("/enrich", json=BOOK)
    assert r.status_code == 200 and r.json()["category"] == "poetry" and r.json()["source"] == "model"
    assert len(seen) == 1
    sys_msg, user_msg = seen[0]["messages"]
    assert sys_msg["role"] == "system" and user_msg["role"] == "user"
    assert json.loads(user_msg["content"]) == BOOK  # untrusted data only in the user message, JSON-encoded
    assert seen[0]["temperature"] == 0


def test_repair_once_then_ok(fake):
    queue, seen, _ = fake
    queue.append(httpx.Response(200, json=completion(json.dumps({**GOOD, "category": "lyrical"}))))
    queue.append(httpx.Response(200, json=completion(json.dumps(GOOD))))
    r = api.post("/enrich", json=BOOK)
    assert r.status_code == 200 and r.json()["repaired"] is True
    assert "rejected for this reason" in seen[1]["messages"][-1]["content"]


def test_two_bad_answers_give_422_and_quarantine(fake, tmp_path, monkeypatch):
    queue, seen, _ = fake
    monkeypatch.setattr("src.llm.quarantine.QUARANTINE", tmp_path / "q.jsonl")
    queue.append(httpx.Response(200, json=completion("Sure! It is poetry.")))
    queue.append(httpx.Response(200, json=completion(json.dumps({**GOOD, "category": "lyrical"}))))
    r = api.post("/enrich", json=BOOK)
    assert r.status_code == 422 and "lyrical" not in r.text.split("reason")[0]
    assert len(seen) == 2  # exactly one repair
    line = json.loads((tmp_path / "q.jsonl").read_text(encoding="utf-8"))
    assert line["prompt_version"] == "v2" and len(line["attempts"]) == 2


def test_401_is_never_retried(fake):
    queue, seen, sleeps = fake
    queue.append(httpx.Response(401, json={"error": {"message": "bad key"}}))
    r = api.post("/enrich", json=BOOK)
    assert r.status_code == 502 and "LLM_API_KEY" in r.json()["error"]
    assert len(seen) == 1 and sleeps == []


def test_gemini_style_bad_key_400_not_retried(fake):
    queue, seen, sleeps = fake
    queue.append(httpx.Response(400, json=[{"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.",
                                                      "status": "INVALID_ARGUMENT"}}]))
    r = api.post("/enrich", json=BOOK)
    assert r.status_code == 502 and "LLM_API_KEY" in r.json()["error"]
    assert len(seen) == 1 and sleeps == []


def test_429_retried_obeying_retry_after(fake):
    queue, seen, sleeps = fake
    queue.append(httpx.Response(429, headers={"retry-after": "3"}, json={"error": {"message": "slow down"}}))
    queue.append(httpx.Response(200, json=completion(json.dumps(GOOD))))
    r = api.post("/enrich", json=BOOK)
    assert r.status_code == 200 and len(seen) == 2 and sleeps == [3.0]


def test_timeouts_retried_then_504(fake):
    queue, seen, sleeps = fake
    queue.extend([httpx.ReadTimeout("slow")] * 3)
    r = api.post("/enrich", json=BOOK)
    assert r.status_code == 504
    assert len(seen) == 3 and len(sleeps) == 2 and 1 <= sleeps[0] < 1.5 and 2 <= sleeps[1] < 2.5


def test_kill_switch_makes_no_calls(fake, monkeypatch):
    queue, seen, _ = fake
    monkeypatch.setenv("LLM_ENABLED", "false")
    r = api.post("/enrich", json=BOOK)
    assert r.status_code == 200 and r.json()["source"] == "fallback" and seen == []


def test_bad_input_400_before_any_call(fake):
    queue, seen, _ = fake
    r = api.post("/enrich", json={"title": "", "description": "x"})
    assert r.status_code == 400 and r.json()["details"][0]["field"] == "title" and seen == []


def test_parse_rejects_extra_fields():
    with pytest.raises(InvalidAnswer):
        parse_answer(json.dumps({**GOOD, "note": "hi"}))


def test_quality_flags():
    assert quality_flags("") == ["empty_description"]
    text = "x" * 90 + " ...more"
    assert "truncated_description" in quality_flags(text)
