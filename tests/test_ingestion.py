import fitz

from app.ingestion.chunker import chunk_document
from app.ingestion.indexer import index_chunks
from app.ingestion.loader import load_policies


def test_loader_reads_pdf_txt_and_md(tmp_path):
    txt = tmp_path / "leave.txt"
    txt.write_text("annual leave text", encoding="utf-8")
    raw_md = "## 1. Purpose\nhello"
    (tmp_path / "notes.md").write_text(raw_md, encoding="utf-8")
    pdf_path = tmp_path / "travel.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "travel policy")
    document.save(pdf_path)
    document.close()

    loaded = {item["doc_id"]: item for item in load_policies(str(tmp_path))}
    assert set(loaded) == {"leave", "travel", "notes"}
    assert loaded["leave"]["document_name"] == "leave"
    assert "annual leave text" in loaded["leave"]["text"]
    assert "travel policy" in loaded["travel"]["text"]
    assert loaded["notes"]["text"] == raw_md


def test_chunk_metadata_and_window_sizes():
    text = "a" * 1000
    chunks = chunk_document("policy", text)
    assert [chunk["chunk_index"] for chunk in chunks] == [0, 1, 2]
    assert all(chunk["document_name"] == "policy" for chunk in chunks)
    assert len(chunks[0]["text"]) == 500
    assert chunks[1]["text"][:100] == chunks[0]["text"][-100:]
    assert chunk_document("policy", "") == []


def test_indexer_second_run_does_not_duplicate(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    monkeypatch.setenv("COLLECTION_NAME", "policies")
    chunks = [
        {"document_name": "leave", "chunk_index": 0, "text": "one"},
        {"document_name": "leave", "chunk_index": 1, "text": "two"},
    ]
    vectors = [[0.1, 0.2, 0.3], [0.3, 0.2, 0.1]]
    index_chunks(chunks, vectors)
    index_chunks(chunks, vectors)

    import chromadb

    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    collection = client.get_collection("policies")
    assert collection.count() == 2
    stored = set(collection.get()["ids"])
    assert stored == {"leave:0", "leave:1"}
