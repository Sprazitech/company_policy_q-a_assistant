from app.ingestion.indexer import index_chunks
from app.rag.retriever import search


def test_search_orders_by_score_and_scores_are_unit_interval(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    monkeypatch.setenv("COLLECTION_NAME", "policies")
    chunks = [
        {"document_name": "leave", "chunk_index": 0, "text": "annual leave"},
        {"document_name": "travel", "chunk_index": 1, "text": "hotel limit"},
    ]
    index_chunks(chunks, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])

    rows = search([1.0, 0.0, 0.0], k=2)
    assert len(rows) == 2
    scores = [score for _meta, score in rows]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= score <= 1.0 for score in scores)
    assert rows[0][0]["chunk_id"] == "leave:0"
    assert rows[0][0]["document_name"] == "leave"
