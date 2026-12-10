import re
from pathlib import Path

from app.schemas.request_response import Citation

REFUSAL = "The policy documents do not contain information about this."

_CITE = re.compile(
    r"^-\s*doc_id:\s*(?P<doc_id>[^,]+),\s*section:\s*(?P<section>[^,]+),\s*quote:\s*\"(?P<quote>.*)\"\s*$",
    re.MULTILINE,
)


def parse_and_validate(llm_output: str, retrieved_chunks: list[dict]) -> tuple[str, list[Citation]]:
    """Keep citations whose quote is in the cited source file. Otherwise refuse."""
    text = (llm_output or "").strip()
    if text.startswith("CITATIONS:"):
        answer, citations_block = "", text[len("CITATIONS:") :]
    else:
        answer, separator, citations_block = text.partition("\nCITATIONS:")
        if not separator:
            citations_block = ""
    answer = answer.strip()
    if not answer or answer == REFUSAL:
        return REFUSAL, []

    citations = _valid_citations(citations_block, retrieved_chunks)
    if not citations:
        return REFUSAL, []
    return answer, citations


def _valid_citations(citations_block: str, retrieved_chunks: list[dict]) -> list[Citation]:
    by_key: dict[tuple[str, str], dict] = {}
    for chunk in retrieved_chunks:
        by_key[(str(chunk["doc_id"]), str(chunk["section"]))] = chunk

    citations: list[Citation] = []
    best: dict[tuple[str, str], Citation] = {}
    order: list[tuple[str, str]] = []
    for match in _CITE.finditer(citations_block):
        doc_id = match.group("doc_id").strip()
        section = match.group("section").strip()
        quote = match.group("quote").strip()
        pair = (doc_id, section)
        chunk = by_key.get(pair)
        if chunk is None or not _quote_in_source(quote, chunk.get("source_path", "")):
            continue
        citation = Citation(doc_id=doc_id, section=section, quote=quote)
        current = best.get(pair)
        # One citation per (doc_id, section). Keep the longest valid quote.
        if current is None:
            order.append(pair)
            best[pair] = citation
        elif len(quote) > len(current.quote):
            best[pair] = citation
    citations.extend(best[pair] for pair in order)
    return citations


def _quote_in_source(quote: str, source_path: str) -> bool:
    if not quote or not source_path:
        return False
    path = Path(source_path)
    if not path.is_file():
        return False
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return False
    normalized_quote = _normalize(quote)
    if not normalized_quote:
        return False
    return normalized_quote in _normalize(raw)


def _normalize(text: str) -> str:
    """Ignore markdown markers and extra whitespace, matching the API contract."""
    for marker in ("**", "#", "-"):
        text = text.replace(marker, "")
    return re.sub(r"\s+", " ", text).strip()
