"""FlyRank BE-07 - an LLM behind the API. Run: uvicorn src.main:app --port 8000"""
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from .routes.enrich import router  # noqa: E402

app = FastAPI(title="Book shelf enricher", version="1.0")
app.include_router(router)


@app.exception_handler(RequestValidationError)
async def bad_input(request: Request, exc: RequestValidationError):
    """Invalid input -> 400 naming the field, before any model call."""
    errors = [{"field": ".".join(str(p) for p in e["loc"] if p != "body") or "body", "problem": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=400, content={"error": "invalid input", "details": errors})


@app.get("/health")
def health():
    return {"status": "ok"}
