from unittest.mock import MagicMock

from app.rag.citations import REFUSAL
from app.rag.pipeline import answer


def test_below_threshold_does_not_call_generator(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("SIMILARITY_THRESHOLD", "0.99")
    monkeypatch.setattr("app.rag.pipeline.embed", lambda texts: [[0.0, 1.0]])
    monkeypatch.setattr(
        "app.rag.pipeline.search",
        lambda query_vec, k: [
            (
                {
                    "document_name": "08_parental_leave_policy",
                    "doc_id": "08_parental_leave_policy",
                    "section": "2",
                    "chunk_index": 2,
                    "chunk_id": "08_parental_leave_policy:2",
                    "text": "some policy text",
                    "source_path": "data/policies/08_parental_leave_policy.md",
                    "score": 0.1,
                },
                0.1,
            )
        ],
    )
    generate = MagicMock()
    monkeypatch.setattr("app.rag.pipeline.generate", generate)

    result = answer("How many leave days do I get?")

    generate.assert_not_called()
    assert result.answer == REFUSAL
    assert result.answered is False
    assert result.citations == []


def test_refusal_sentence_inside_answer_downgrades(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("SIMILARITY_THRESHOLD", "0.3")
    monkeypatch.setattr("app.rag.pipeline.embed", lambda texts: [[0.0, 1.0]])
    monkeypatch.setattr(
        "app.rag.pipeline.search",
        lambda query_vec, k: [
            (
                {
                    "document_name": "04_business_travel_policy",
                    "doc_id": "04_business_travel_policy",
                    "section": "4",
                    "chunk_index": 4,
                    "chunk_id": "04_business_travel_policy:4",
                    "text": "hotel limit",
                    "source_path": "data/policies/04_business_travel_policy.md",
                    "score": 0.9,
                },
                0.9,
            )
        ],
    )
    monkeypatch.setattr(
        "app.rag.pipeline.generate",
        lambda context, question: (
            "Yes, NGN 70,000 is within the limit. "
            f"{REFUSAL}\n"
            "CITATIONS:\n"
            '- doc_id: 04_business_travel_policy, section: 4, quote: "Domestic hotels: maximum **NGN 80,000 per night**."\n'
        ),
    )

    result = answer("Is NGN 70,000 within the hotel limit, and who approves it?")

    assert result.answered is False
    assert result.answer == REFUSAL
    assert result.citations == []


def test_paraphrased_refusal_inside_answer_downgrades(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("SIMILARITY_THRESHOLD", "0.3")
    monkeypatch.setattr("app.rag.pipeline.embed", lambda texts: [[0.0, 1.0]])
    monkeypatch.setattr(
        "app.rag.pipeline.search",
        lambda query_vec, k: [
            (
                {
                    "document_name": "04_business_travel_policy",
                    "doc_id": "04_business_travel_policy",
                    "section": "4",
                    "chunk_index": 4,
                    "chunk_id": "04_business_travel_policy:4",
                    "text": "hotel limit",
                    "source_path": "data/policies/04_business_travel_policy.md",
                    "score": 0.9,
                },
                0.9,
            )
        ],
    )
    monkeypatch.setattr(
        "app.rag.pipeline.generate",
        lambda context, question: (
            "Yes, NGN 70,000 is within the domestic hotel limit. "
            "The policy documents do not contain information about who needs to approve your claim.\n"
            "CITATIONS:\n"
            '- doc_id: 04_business_travel_policy, section: 4, quote: "Domestic hotels: maximum **NGN 80,000 per night**."\n'
        ),
    )

    result = answer("Is NGN 70,000 within the hotel limit, and who approves it?")

    assert result.answered is False
    assert result.answer == REFUSAL
    assert result.citations == []
