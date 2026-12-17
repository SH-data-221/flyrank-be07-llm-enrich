"""POST /enrich - one scraped book in, one validated shelf label out. Never raw model text."""
import os

from fastapi import APIRouter
from fastapi.responses import JSONResponse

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


@router.post("/enrich", response_model=EnrichResponse, responses={422: {"description": "model answer failed validation twice"}})
def enrich(req: EnrichRequest):
    flags = quality_flags(req.description)
    version = os.getenv("PROMPT_VERSION", "v1")
    if os.getenv("LLM_STUB") == "1":
        return EnrichResponse(**STUB_ANSWER, quality_flags=flags, prompt_version=version, source=Source.stub)
    try:
        answer, repaired = classify(version, req.title, req.description)
    except Unrepairable as e:
        return JSONResponse(status_code=422, content={
            "error": "the model could not produce a valid answer for this book",
            "reason": str(e), "prompt_version": version, "quarantined": True})
    return EnrichResponse(**answer.model_dump(), quality_flags=flags, prompt_version=version,
                          source=Source.model, repaired=repaired)
