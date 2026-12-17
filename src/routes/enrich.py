"""POST /enrich - one scraped book in, one validated shelf label out."""
import os

from fastapi import APIRouter

from ..llm.flags import quality_flags
from ..llm.schema import EnrichRequest, EnrichResponse, Source

router = APIRouter()

STUB_ANSWER = {
    "category": "other",
    "audience": "all_ages",
    "summary": "Stub answer: no model was called.",
    "confidence": 0.0,
}


@router.post("/enrich", response_model=EnrichResponse)
def enrich(req: EnrichRequest) -> EnrichResponse:
    flags = quality_flags(req.description)
    version = os.getenv("PROMPT_VERSION", "v1")
    if os.getenv("LLM_STUB") == "1":
        return EnrichResponse(**STUB_ANSWER, quality_flags=flags, prompt_version=version, source=Source.stub)
    raise NotImplementedError("model call arrives in Stage 2")
