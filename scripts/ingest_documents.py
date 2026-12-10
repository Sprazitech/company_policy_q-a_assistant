import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ingestion.chunker import chunk_document
from app.ingestion.indexer import index_chunks
from app.ingestion.loader import load_policies
from app.rag.embeddings import embed


def _assert_verbatim(document: dict, chunks: list[dict]) -> None:
    """Each chunk must be an exact substring of that document's source text."""
    source_path = document.get("source_path") or ""
    suffix = Path(source_path).suffix.lower()
    if suffix in {".md", ".txt"}:
        raw = Path(source_path).read_text(encoding="utf-8")
    else:
        raw = document["text"]
    doc_id = document["doc_id"]
    for chunk in chunks:
        text = chunk["text"]
        if text in raw:
            continue
        position = 0
        while position < len(text) and text[: position + 1] in raw:
            position += 1
        raise AssertionError(
            f"chunk is not a verbatim substring of the source file "
            f"doc_id={doc_id} chunk_index={chunk['chunk_index']} "
            f"divergent_at={position}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest policy PDF and txt files")
    parser.add_argument("--policies", default="data/policies")
    args = parser.parse_args()

    started = time.perf_counter()
    documents = load_policies(args.policies)
    chunks: list[dict] = []
    for document in documents:
        doc_chunks = chunk_document(
            document["document_name"],
            document["text"],
            source_path=document.get("source_path", ""),
        )
        sections: list[str] = []
        for chunk in doc_chunks:
            if chunk["section"] not in sections:
                sections.append(chunk["section"])
        print(
            f"doc_id={document['doc_id']} sections={','.join(sections) or '-'} "
            f"chunks={len(doc_chunks)}"
        )
        _assert_verbatim(document, doc_chunks)
        chunks.extend(doc_chunks)

    if not documents or not chunks:
        elapsed = time.perf_counter() - started
        print(f"nothing was ingested docs=0 chunks=0 elapsed_s={elapsed:.2f}")
        return

    vectors = embed([chunk["text"] for chunk in chunks])
    index_chunks(chunks, vectors)
    elapsed = time.perf_counter() - started
    print(f"docs={len(documents)} chunks={len(chunks)} elapsed_s={elapsed:.2f}")


if __name__ == "__main__":
    main()
