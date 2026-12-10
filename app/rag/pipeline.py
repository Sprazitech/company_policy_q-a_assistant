import logging
import re
import time

from app.core.config import load_settings
from app.rag.citations import REFUSAL, parse_and_validate
from app.rag.embeddings import embed
from app.rag.generator import generate
from app.rag.retriever import search
from app.schemas.request_response import AskResponse

logger = logging.getLogger("company_policy_assistant")

_REFUSAL_PATTERN = re.compile(
    r"the policy documents do not (contain|cover|include) (information|anything) about"
    r"|i cannot answer"
    r"|i do not have enough information",
    re.IGNORECASE,
)


def answer(question: str) -> AskResponse:
    """Decide refuse vs answer. This is the only place that choice is made."""
    settings = load_settings()
    started = time.perf_counter()
    vector = embed([question])[0]
    hits = search(vector, settings.top_k)
    latency_ms = (time.perf_counter() - started) * 1000
    _log_hits(hits, latency_ms)

    if not hits or hits[0][1] < settings.similarity_threshold:
        return _refusal(question)

    context = [_context_chunk(meta) for meta, _score in hits]
    output = generate(context, question)
    cleaned, citations = parse_and_validate(output, [meta for meta, _score in hits])
    if cleaned == REFUSAL or _contains_refusal(cleaned):
        return _refusal(question)
    return AskResponse(
        question=question,
        answer=cleaned,
        citations=citations,
        answered=True,
    )


def _refusal(question: str) -> AskResponse:
    return AskResponse(question=question, answer=REFUSAL, citations=[], answered=False)


def _contains_refusal(text: str) -> bool:
    return _REFUSAL_PATTERN.search(text) is not None


def _context_chunk(meta: dict) -> dict:
    return {
        "doc_id": meta["doc_id"],
        "section": meta["section"],
        "text": meta["text"],
    }


def _log_hits(hits: list[tuple[dict, float]], latency_ms: float) -> None:
    logger.info(
        "retrieval chunk_ids=%s documents=%s scores=%s latency_ms=%.1f",
        [meta["chunk_id"] for meta, _score in hits],
        [meta["doc_id"] for meta, _score in hits],
        [round(score, 4) for _meta, score in hits],
        latency_ms,
    )
