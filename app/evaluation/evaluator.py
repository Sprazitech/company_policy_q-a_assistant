import csv
from pathlib import Path

import httpx

QUESTIONS_PATH = Path("data/evaluation/test_questions.csv")
RESULTS_PATH = Path("data/evaluation/results.csv")
RESULT_COLUMNS = ["id", "question", "answered", "answer", "citations", "outcome", "notes"]


def run(base_url: str = "http://localhost:8000", questions_path: Path = QUESTIONS_PATH, results_path: Path = RESULTS_PATH) -> Path:
    """POST every question to /ask and write results.csv. outcome and notes stay blank."""
    questions = _read_questions(questions_path)
    rows = []
    with httpx.Client(base_url=base_url, timeout=60.0) as client:
        for item in questions:
            response = client.post("/ask", json={"question": item["question"]})
            response.raise_for_status()
            body = response.json()
            rows.append(
                {
                    "id": item["id"],
                    "question": body["question"],
                    "answered": str(bool(body["answered"])).lower(),
                    "answer": body["answer"],
                    "citations": _format_citations(body.get("citations") or []),
                    "outcome": "",
                    "notes": "",
                }
            )
    results_path.parent.mkdir(parents=True, exist_ok=True)
    with results_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESULT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return results_path


def _read_questions(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [{"id": row["id"], "question": row["question"]} for row in csv.DictReader(handle)]


def _format_citations(citations: list[dict]) -> str:
    return ";".join(f"{item['doc_id']}#{item['section']}" for item in citations)
