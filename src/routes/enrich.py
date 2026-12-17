"""POST /enrich - one scraped book in, one validated shelf label out. Never raw model text."""
import json
import os

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ..llm.client import ProviderError
from ..llm.flags import quality_flags
from ..llm.pipeline import Unrepairable, classify
from ..llm.schema import EnrichRequest, EnrichResponse, Source

router = APIRouter()

STUB_ANSWER = {
    "category": "other",
    "audience": "all_ages",
    "summary": "Stub answer: no model was called.",
    "confidence": 0.0,
}

# Kill switch answer: deterministic, schema-valid, and honest about what happened.
FALLBACK_ANSWER = {
    "category": "other",
    "audience": "all_ages",
    "summary": "Automatic shelving is switched off; a person needs to shelve this book.",
    "confidence": 0.0,
}


def llm_enabled() -> bool:
    return os.getenv("LLM_ENABLED", "true").strip().lower() not in ("false", "0", "no", "off")


@router.post("/enrich", response_model=EnrichResponse, responses={
    422: {"description": "model answer failed validation twice (quarantined)"},
    502: {"description": "provider error (bad key, provider failure)"},
    503: {"description": "provider rate limit"},
    504: {"description": "model timed out"}})
def enrich(req: EnrichRequest):
    flags = quality_flags(req.description)
    version = os.getenv("PROMPT_VERSION", "v2")
    if os.getenv("LLM_STUB") == "1":
        return EnrichResponse(**STUB_ANSWER, quality_flags=flags, prompt_version=version, source=Source.stub)
    if not llm_enabled():
        print(json.dumps({"event": "llm_disabled", "model_calls": 0}), flush=True)
        return EnrichResponse(**FALLBACK_ANSWER, quality_flags=flags, prompt_version=version, source=Source.fallback)
    try:
        answer, repaired = classify(version, req.title, req.description)
    except Unrepairable as e:
        return JSONResponse(status_code=422, content={
            "error": "the model could not produce a valid answer for this book",
            "reason": str(e), "prompt_version": version, "quarantined": True})
    except ProviderError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e), "prompt_version": version})
    return EnrichResponse(**answer.model_dump(), quality_flags=flags, prompt_version=version,
                          source=Source.model, repaired=repaired)
