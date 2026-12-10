import logging
from pathlib import Path

import fitz

logger = logging.getLogger("company_policy_assistant")

_SUPPORTED = {".pdf", ".txt", ".md"}


def load_policies(directory: str) -> list[dict]:
    """Load .md, .pdf, and .txt policies.

    doc_id and document_name are the filename stem, with no extension.
    For .md, text is the raw UTF-8 file contents so later quote checks can
    test chunks as exact substrings of the source file. PDF text is extracted.
    """
    root = Path(directory)
    if not root.is_dir():
        logger.info("policy directory missing path=%s", root)
        return []

    loaded: list[dict] = []
    for path in sorted(root.iterdir()):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix not in _SUPPORTED:
            continue
        try:
            text = _read(path, suffix)
        except Exception:
            logger.warning("failed to read file name=%s", path.name)
            continue
        if not text.strip():
            continue
        loaded.append(
            {
                "document_name": path.stem,
                "doc_id": path.stem,
                "text": text,
                "source_path": str(path),
            }
        )
    return loaded


def _read(path: Path, suffix: str) -> str:
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8")
    document = fitz.open(path)
    try:
        return "\n".join(page.get_text() for page in document)
    finally:
        document.close()
