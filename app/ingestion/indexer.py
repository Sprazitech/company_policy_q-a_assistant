import chromadb

from app.core.config import load_settings


def index_chunks(chunks: list[dict], embeddings: list[list[float]]) -> None:
    """Delete existing chunks per document, then insert. Ids are stable."""
    if not chunks:
        return
    if len(chunks) != len(embeddings):
        raise ValueError("chunks and embeddings length mismatch")

    settings = load_settings(require_api_key=False)
    client = chromadb.PersistentClient(path=settings.chroma_path)
    collection = client.get_or_create_collection(
        name=settings.collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    by_document: dict[str, list[int]] = {}
    for position, chunk in enumerate(chunks):
        by_document.setdefault(chunk["document_name"], []).append(position)

    for document_name, positions in by_document.items():
        _delete_document(collection, document_name)
        # Stable across re-runs. chunk_index is document-global, so section
        # is stored as metadata and is not part of the id.
        ids = [
            f"{chunks[i].get('doc_id', document_name)}:{chunks[i]['chunk_index']}"
            for i in positions
        ]
        documents = [chunks[i]["text"] for i in positions]
        vectors = [embeddings[i] for i in positions]
        metadatas = [
            {
                "document_name": document_name,
                "doc_id": str(chunks[i].get("doc_id", document_name)),
                "section": str(chunks[i].get("section", "intro")),
                "chunk_index": int(chunks[i]["chunk_index"]),
                "source_path": str(chunks[i].get("source_path", "")),
            }
            for i in positions
        ]
        collection.add(
            ids=ids,
            documents=documents,
            embeddings=vectors,
            metadatas=metadatas,
        )


def _delete_document(collection, document_name: str) -> None:
    try:
        existing = collection.get(where={"document_name": document_name})
    except Exception:
        return
    ids = existing.get("ids") or []
    if ids:
        collection.delete(ids=ids)
