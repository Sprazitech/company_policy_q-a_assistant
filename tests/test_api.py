from fastapi.testclient import TestClient

from app.rag.citations import REFUSAL
from app.schemas.request_response import AskResponse


def _client(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("CHROMA_PATH", "storage/chroma")
    from app.main import create_app

    return TestClient(create_app())


def _answered(question: str) -> AskResponse:
    return AskResponse(
        question=question,
        answer="Twenty days.",
        citations=[
            {
                "doc_id": "01_annual_leave_policy",
                "section": "3",
                "quote": "Full-time employees receive 20 working days.",
            }
        ],
        answered=True,
    )


def test_health(monkeypatch):
    client = _client(monkeypatch)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_empty_question_is_422(monkeypatch):
    client = _client(monkeypatch)
    response = client.post("/ask", json={"question": ""})
    assert response.status_code == 422
    assert set(response.json()) == {"error"}


def test_whitespace_question_is_422(monkeypatch):
    client = _client(monkeypatch)
    response = client.post("/ask", json={"question": "   "})
    assert response.status_code == 422
    assert "error" in response.json()
    assert "detail" not in response.json()


def test_one_char_question_is_200(monkeypatch):
    monkeypatch.setattr("app.api.routes.answer", _answered)
    client = _client(monkeypatch)
    response = client.post("/ask", json={"question": "a"})
    assert response.status_code == 200
    body = response.json()
    AskResponse.model_validate(body)
    assert body["question"] == "a"
    assert body["answered"] is True
    assert "answer" in body
    assert body["citations"]


def test_question_of_1000_chars_is_200(monkeypatch):
    monkeypatch.setattr("app.api.routes.answer", _answered)
    client = _client(monkeypatch)
    question = "a" * 1000
    response = client.post("/ask", json={"question": question})
    assert response.status_code == 200
    assert response.json()["question"] == question


def test_question_of_1001_chars_is_422(monkeypatch):
    client = _client(monkeypatch)
    response = client.post("/ask", json={"question": "a" * 1001})
    assert response.status_code == 422
    assert response.json() == {"error": "question is too long"}


def test_normal_ask_matches_schema(monkeypatch):
    monkeypatch.setattr("app.api.routes.answer", _answered)
    client = _client(monkeypatch)
    response = client.post("/ask", json={"question": "How much leave?"})
    assert response.status_code == 200
    body = response.json()
    AskResponse.model_validate(body)
    assert set(body) == {"question", "answered", "answer", "citations"}
    assert body["answered"] is True
    assert body["citations"][0]["doc_id"] == "01_annual_leave_policy"


def test_refusal_is_200(monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.answer",
        lambda question: AskResponse(question=question, answer=REFUSAL, citations=[], answered=False),
    )
    client = _client(monkeypatch)
    response = client.post("/ask", json={"question": "Can I bring my dog?"})
    assert response.status_code == 200
    body = response.json()
    assert body["answered"] is False
    assert body["answer"] == REFUSAL
    assert body["citations"] == []
