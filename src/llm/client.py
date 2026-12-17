"""The only module that knows a provider exists. Three env vars pick it.

Retry policy (my own, the SDK's built-in retries are switched OFF with max_retries=0 so nothing retries silently):
  retry   : timeouts, connection errors, 429, 5xx  -> up to 2 retries, backoff 1s, 2s (+ jitter), Retry-After obeyed
  no retry: 400, 401, 403, 404 and every other 4xx -> a bad key is still a bad key in four seconds
"""
import json
import os
import random
import time
from email.utils import parsedate_to_datetime

import openai
from openai import OpenAI

MAX_RETRIES = 2
SLEEP = time.sleep  # swapped out in tests


class ProviderError(Exception):
    """A provider failure we turn into a clean HTTP error. status = what our API returns."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def make_client(http_client=None) -> OpenAI:
    return OpenAI(
        base_url=os.environ["LLM_BASE_URL"],
        api_key=os.environ.get("LLM_API_KEY") or "missing",
        timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "20")),  # SDK default is 10 minutes
        max_retries=0,  # SDK default is 2 silent retries; we use our own policy below
        http_client=http_client,
    )


def log_call(**fields) -> None:
    """One structured line per model call, to stdout (12-factor): the cost log."""
    print(json.dumps({"event": "llm_call", **fields}), flush=True)


def retry_after_seconds(err: openai.APIStatusError) -> float | None:
    value = err.response.headers.get("retry-after") if err.response is not None else None
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:  # the HTTP-date form
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError):
            return None


def _retryable(err: Exception) -> bool:
    if isinstance(err, (openai.APITimeoutError, openai.APIConnectionError)):
        return True
    if isinstance(err, openai.APIStatusError):
        return err.status_code == 429 or err.status_code >= 500
    return False


def _error_text(err: openai.APIStatusError) -> str:
    try:
        body = err.response.text if err.response is not None else ""
    except Exception:  # noqa: BLE001 - a streamed body may be unreadable
        body = ""
    return f"{err} {err.body} {body}".lower()


def _to_provider_error(err: Exception) -> ProviderError:
    if isinstance(err, openai.APITimeoutError):
        return ProviderError(504, "the model did not answer in time")
    if isinstance(err, openai.APIConnectionError):
        return ProviderError(502, "could not reach the model provider")
    if isinstance(err, openai.APIStatusError):
        # Gemini answers a bad key with 400 API_KEY_INVALID instead of 401, so look at the message too.
        if err.status_code in (401, 403) or (err.status_code == 400 and "api key" in _error_text(err)):
            return ProviderError(502, f"the model provider rejected our credentials ({err.status_code}); check LLM_API_KEY")
        if err.status_code == 429:
            return ProviderError(503, "the model provider is rate limiting us; try again later")
        if err.status_code >= 500:
            return ProviderError(502, f"the model provider failed ({err.status_code})")
        return ProviderError(502, f"the model provider refused the request ({err.status_code})")
    return ProviderError(502, "unexpected error talking to the model provider")


def complete(messages: list[dict], client: OpenAI | None = None, *, repair: bool = False, prompt_version: str = "?"):
    client = client or make_client()
    model = os.environ["LLM_MODEL"]
    for attempt in range(MAX_RETRIES + 1):
        started = time.perf_counter()
        try:
            res = client.chat.completions.create(model=model, messages=messages, temperature=0)
        except Exception as err:  # noqa: BLE001 - classified below
            status = getattr(err, "status_code", None) or type(err).__name__
            log_call(prompt_version=prompt_version, model=model, input_tokens=0, output_tokens=0,
                     duration_ms=round((time.perf_counter() - started) * 1000), repair=repair,
                     attempt=attempt + 1, outcome=f"error:{status}")
            if not _retryable(err) or attempt == MAX_RETRIES:
                raise _to_provider_error(err) from None
            wait = retry_after_seconds(err) if isinstance(err, openai.APIStatusError) else None
            SLEEP(wait if wait is not None else 2 ** attempt + random.uniform(0, 0.5))
            continue
        usage = res.usage
        log_call(prompt_version=prompt_version, model=res.model or model,
                 input_tokens=getattr(usage, "prompt_tokens", None), output_tokens=getattr(usage, "completion_tokens", None),
                 duration_ms=round((time.perf_counter() - started) * 1000), repair=repair,
                 attempt=attempt + 1, outcome="ok")
        return res
