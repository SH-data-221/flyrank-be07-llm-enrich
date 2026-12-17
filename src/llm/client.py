"""The only module that knows a provider exists. Three env vars pick it."""
import os

from openai import OpenAI


def make_client(http_client=None) -> OpenAI:
    return OpenAI(
        base_url=os.environ["LLM_BASE_URL"],
        api_key=os.environ.get("LLM_API_KEY") or "missing",
        timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "20")),
        max_retries=0,
        http_client=http_client,
    )


def complete(messages: list[dict], client: OpenAI | None = None, **_):
    client = client or make_client()
    return client.chat.completions.create(model=os.environ["LLM_MODEL"], messages=messages, temperature=0)
