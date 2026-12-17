"""POST /enrich - one scraped book in, one validated shelf label out."""
import os

from fastapi import APIRouter

from ..llm.client import complete
from ..llm.flags import quality_flags
from ..llm.prompts import build_messages
from ..llm.schema import EnrichRequest, EnrichResponse, Source

router = APIRouter()

STUB_ANSWER = {
    "category": "other",
    "audience": "all_ages",
    "summary": "Stub answer: no model was called.",
    "confidence": 0.0,
}


@router.post("/enrich")
def enrich(req: EnrichRequest):
    flags = quality_flags(req.description)
    version = os.getenv("PROMPT_VERSION", "v1")
    if os.getenv("LLM_STUB") == "1":
        return EnrichResponse(**STUB_ANSWER, quality_flags=flags, prompt_version=version, source=Source.stub)
    # Stage 2 only: show what the model says. Stage 3 replaces this with parse + validate + repair.
    res = complete(build_messages(version, req.title, req.description))
    return {"raw": res.choices[0].message.content, "prompt_version": version}
