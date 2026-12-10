import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.rag.pipeline import answer

logger = logging.getLogger("company_policy_assistant")
router = APIRouter()

MAX_QUESTION_LENGTH = 1000


@router.get("/health")
def health():
    return {"status": "ok"}


@router.post("/ask")
async def ask(request: Request):
    try:
        body = await request.json()
    except Exception:
        return _error(422, "question is required")

    question = body.get("question") if isinstance(body, dict) else None
    if not isinstance(question, str) or len(question.strip()) < 1:
        return _error(422, "question is required")
    if len(question.strip()) > MAX_QUESTION_LENGTH:
        return _error(422, "question is too long")

    try:
        result = answer(question)
    except Exception:
        logger.error("request failed")
        return _error(500, "Internal error")
    return JSONResponse(status_code=200, content=result.model_dump())


def _error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": message})
