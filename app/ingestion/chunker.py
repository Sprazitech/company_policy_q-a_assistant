import re

from app.core.config import load_settings

# Numbered section headings. "## 4. Accommodation" and "## 4 Accommodation"
# are the primary forms. "### 4. Accommodation" is accepted as a fallback.
# A leading "# Title" is the document title, not a section.
_SECTION_HEADING = re.compile(r"^(#{2,3})[ \t]+(\d+)\.?[ \t]+\S", re.MULTILINE)


def chunk_document(document_name: str, text: str, source_path: str = "") -> list[dict]:
    """Split one policy by section, then by fixed windows inside each section.

    chunk_index starts at 0 and increases across the whole document, not per
    section. Stable chunk ids are therefore "{doc_id}:{chunk_index}".

    Text before the first numbered heading (or a file with no such heading)
    is section "intro". Each chunk's text is a verbatim slice of `text`.
    """
    if not text:
        return []
    settings = load_settings(require_api_key=False)
    size = settings.chunk_size
    step = size - settings.chunk_overlap

    chunks: list[dict] = []
    index = 0
    for section, body in _sections(text):
        start = 0
        while start < len(body):
            piece = body[start : start + size]
            if not piece:
                break
            chunks.append(
                {
                    "document_name": document_name,
                    "doc_id": document_name,
                    "section": section,
                    "chunk_index": index,
                    "text": piece,
                    "source_path": source_path,
                }
            )
            index += 1
            if start + size >= len(body):
                break
            start += step
    return chunks


def _sections(text: str) -> list[tuple[str, str]]:
    matches = list(_SECTION_HEADING.finditer(text))
    if not matches:
        return [("intro", text)]

    parts: list[tuple[str, str]] = []
    if matches[0].start() > 0:
        parts.append(("intro", text[: matches[0].start()]))
    for position, match in enumerate(matches):
        end = matches[position + 1].start() if position + 1 < len(matches) else len(text)
        parts.append((match.group(2), text[match.start() : end]))
    return parts
