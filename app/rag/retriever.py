import chromadb

from app.core.config import load_settings


def search(query_vec: list[float], k: int) -> list[tuple[dict, float]]:
    """Read-only similarity search. score is cosine similarity in [0, 1]."""
    settings = load_settings(require_api_key=False)
    client = chromadb.PersistentClient(path=settings.chroma_path)
    try:
        collection = client.get_collection(settings.collection_name)
    except Exception:
        return []
    if collection.count() == 0:
        return []

    found = collection.query(
        query_embeddings=[query_vec],
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )
    documents = (found.get("documents") or [[]])[0]
    metadatas = (found.get("metadatas") or [[]])[0]
    distances = (found.get("distances") or [[]])[0]

    rows: list[tuple[dict, float]] = []
    for text, meta, distance in zip(documents, metadatas, distances):
        if not meta:
            continue
        document_name = str(meta.get("document_name") or meta.get("doc_id") or "")
        doc_id = str(meta.get("doc_id") or document_name)
        chunk_index = int(meta["chunk_index"])
        score = 1.0 - float(distance)
        if score < 0.0:
            score = 0.0
        elif score > 1.0:
            score = 1.0
        chunk_meta = {
            "chunk_id": f"{doc_id}:{chunk_index}",
            "doc_id": doc_id,
            "document_name": document_name,
            "section": str(meta.get("section") or ""),
            "chunk_index": chunk_index,
            "text": text or "",
            "source_path": str(meta.get("source_path") or ""),
            "score": score,
        }
        rows.append((chunk_meta, score))
    rows.sort(key=lambda item: item[1], reverse=True)
    return rows
