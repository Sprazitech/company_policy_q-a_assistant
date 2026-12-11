# Company Policy Q&A Assistant (RAG with Citations)

## Overview

This is a FastAPI service that answers employee policy questions using only the 10 markdown policy documents in `data/policies/`. An answer is returned with citations that quote exact text from the source file. When the documents do not contain the answer, the service refuses in plain language and returns an empty citation list. It does not guess.

## Architecture

```
Ingestion (offline, run once):
  data/policies/*.md
    -> loader (section-aware)
    -> chunker (500/100, section preserved)
    -> embeddings (all-MiniLM-L6-v2, local)
    -> indexer
    -> storage/chroma/ (persistent)

Query:
  POST /ask
    -> embed question
    -> retriever (top-k=4)
    -> threshold gate (SIMILARITY_THRESHOLD=0.4)
    -> below threshold: refusal, no LLM call
    -> generator (Groq)
    -> citations validator (verbatim substring check against source file)
    -> AskResponse
```

## Setup

Prerequisites: Python 3.11 or newer, and a free Groq API key from https://console.groq.com.

```bash
python -m venv .venv
```

Linux or macOS:

```bash
source .venv/bin/activate
```

Windows:

```bash
.venv\Scripts\activate
```

```bash
pip install -r requirements.txt
```

Linux or macOS:

```bash
cp .env.example .env
```

Windows:

```bash
copy .env.example .env
```

Paste your Groq key into `.env` as `GROQ_API_KEY`. Do not commit `.env`.

```bash
python scripts/ingest_documents.py
```

```bash
uvicorn app.main:app --reload
```

`PORT` defaults to 8000. `python app/main.py` reads `PORT` from the environment. To use another port with uvicorn, pass `--port` or set `PORT` and start `python app/main.py`.

```bash
curl http://localhost:8000/health
```

## API Reference

`GET /health` returns:

```json
{"status": "ok"}
```

`POST /ask` takes a JSON body:

```json
{"question": "..."}
```

The question must be 1–1000 characters after stripping whitespace. A success response is HTTP 200:

```json
{
  "question": "...",
  "answered": true,
  "answer": "...",
  "citations": [
    {"doc_id": "...", "section": "...", "quote": "..."}
  ]
}
```

A refusal is also HTTP 200. `answered` is false, `citations` is `[]`, and `answer` is exactly: `The policy documents do not contain information about this.`

A missing, empty, or too-long question returns 422. An internal failure returns 500. Both bodies are `{"error": "<short message>"}`. A refusal is not an error.

Answered example (paternity leave):

```bash
curl -s http://localhost:8000/ask -H "Content-Type: application/json" -d "{\"question\": \"How much paternity leave do I get?\"}"
```

Request body:

```json
{"question": "How much paternity leave do I get?"}
```

Expected response shape:

```json
{
  "question": "How much paternity leave do I get?",
  "answered": true,
  "answer": "You are entitled to 10 working days of paternity leave at full pay.",
  "citations": [
    {
      "doc_id": "08_parental_leave_policy",
      "section": "2",
      "quote": "Fathers and partners receive **10 working days** of paternity leave at full pay."
    }
  ]
}
```

Refused example (dog in the office):

```bash
curl -s http://localhost:8000/ask -H "Content-Type: application/json" -d "{\"question\": \"Can I bring my dog to the office?\"}"
```

Request body:

```json
{"question": "Can I bring my dog to the office?"}
```

Expected response shape:

```json
{
  "question": "Can I bring my dog to the office?",
  "answered": false,
  "answer": "The policy documents do not contain information about this.",
  "citations": []
}
```

## Evaluation

The 15 test questions are in `data/evaluation/test_questions.csv`. Start the server, then run:

```bash
python -c "from app.evaluation.evaluator import run; run('http://localhost:8000')"
```

The submitted results file is `results.csv` at the repo root. The same file is kept at `data/evaluation/results.csv`. Columns are `id`, `question`, `answered`, `answer`, `citations`, `outcome`, and `notes`.

| outcome | count |
|---|---|
| correct | 10 |
| correct_refusal | 3 |
| partially_correct | 2 |
| incorrect | 0 |
| wrong_refusal | 0 |
| missed_refusal | 0 |

Total: 15. Correct answers and correct refusals: 13/15. Partial: 2/15.

## Threshold analysis

Two threshold values were tested and both result files are preserved:

- `data/evaluation/results_thr40.csv` (`SIMILARITY_THRESHOLD=0.4`, chosen)
- `data/evaluation/results_thr30.csv` (`SIMILARITY_THRESHOLD=0.3`, comparison)

No `answered` flag changed between them. At 0.4, questions 13 (pension, score 0.3075) and 15 (stock options, score 0.3663) are refused at the threshold gate before the LLM is called. At 0.3 they reach the LLM, which refuses them anyway. 0.4 was chosen because it makes the refusal architectural rather than prompt-dependent. The lowest correct answer score is 0.4502 (question 7), so 0.4 leaves margin without refusing any correct answer.

## Failure analysis

Question 11 asks two things: whether a domestic hotel at NGN 70,000 per night is within the limit, and who must approve the claim. Retrieval returned `04_business_travel_policy` section 4, which states the domestic maximum of NGN 80,000 per night. It did not return `05_expense_reimbursement_policy` section 3, which says claims above NGN 50,000 need both the line manager and Finance. The generator answered the hotel half from the chunk it had and wrote a refusal phrase for the approval half. The pipeline treats any refusal-shaped sentence inside an otherwise successful answer as a mixed response and replaces the whole reply with the exact refusal string and an empty citation list. The root cause is retrieval: one document was retrieved for a question whose facts live in two documents. Raising `TOP_K` from 4 to 6 and adding a cross-document reranker would give the expense policy a chance to appear beside the travel policy. Splitting the question into sub-questions and retrieving each one separately would do the same thing more directly.

Question 12 also asks two things: what the employee owes after resigning 8 months after a certification that cost NGN 300,000, and what happens to unused annual leave. The repayment rule is in `07_learning_and_development_policy` section 4: a course above NGN 200,000 that is followed by resignation within 12 months must be repaid at 50 percent. The leave payout is in `01_annual_leave_policy` section 6: accrued unused annual leave is paid at the basic daily rate in the final salary. The same pattern occurred. The model covered the certification half and used a refusal phrase for the leave half, so the downgrade discarded both. The root cause is again a multi-document question answered from a single retrieved document, plus the rule that any refusal pattern fails the entire response. The same two improvements apply: `TOP_K=6` with a cross-document reranker, or an explicit retrieval call per sub-question.

Both failures are the cost of the "refuse on any mixed answer+refusal" policy, which was chosen to guarantee no unparseable mixed responses. A future version could answer each sub-question independently and mark uncovered sub-questions rather than refusing the whole response.

## Security Notes

- The API key is read from the `GROQ_API_KEY` environment variable only. The app fails fast if it is missing. `.env` is gitignored. `.env.example` is tracked.
- Logs record chunk IDs, document IDs, and scores. They do not record chunk text or the full LLM response.
- Every error response is a generic `{"error": "..."}`. The client does not receive a stack trace or a file path.
- The similarity threshold gate stops the LLM from being called when retrieval is weak. That is also a cost control.
- The citation validator rejects any quote that does not appear verbatim in the cited source file. Markdown `**`, `#`, `-`, and extra spaces are ignored, as the contract requires.
- The embedding model and the vector store run locally. The only data that leaves the machine is the question and the retrieved context sent to Groq.

## Known Limitations

- Retrieval quality depends on chunking and the embedding model. Paraphrased questions, and questions that need more than one document, can miss a relevant section. Questions 11 and 12 are the examples.
- The LLM may ignore the refusal instruction. The threshold gate and the citation validator reduce that risk. They do not remove it.
- ChromaDB is persistent. If `data/policies/` changes, the index is stale until `python scripts/ingest_documents.py` is run again.
- The citation validator checks that the quote appears verbatim in the cited document. It does not check that the quote semantically supports the claim.
- A multi-part question is answered in full or refused in full. There is no partial-answer mode. That is a deliberate choice. See Failure analysis.

## Defense Notes

- RAG is used instead of fine-tuning because a policy change takes effect on the next ingest. There is no retraining step.
- Chroma is persistent so ingestion is separate from serving. Restarting the API does not rebuild the index. Re-ingestion is its own command.
- Citation validation guarantees that a citation does not name a document, or quote text, that is absent from that source file. It does not guarantee that the quote semantically justifies the sentence in the answer.
- Failures fall into three classes. A retrieval miss means the top score was low or the retrieved chunk was the wrong one. A generation failure means the right chunk was retrieved and the answer was still wrong. A downgrade means a usable answer was thrown away because it was mixed with a partial refusal. Questions 11 and 12 are downgrades caused by a retrieval miss on one half of a two-part question.
- Refusal is enforced in three layers: the threshold gate in code, the refusal instruction in the prompt, and the citation downgrade after generation.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | required, no default | Groq API key. The process refuses to start a request that needs the model when this is missing. |
| `PORT` | `8000` | TCP port for `python app/main.py`. |
| `LLM_MODEL` | `openai/gpt-oss-20b` | Groq chat model. This id is on the free tier. |
| `SIMILARITY_THRESHOLD` | `0.4` | Minimum cosine similarity of the top chunk. Below this, the service refuses and does not call the model. |
| `TOP_K` | `4` | Number of chunks retrieved for each question. |
| `CHUNK_SIZE` | `500` | Maximum characters in one chunk, applied inside a single section. |
| `CHUNK_OVERLAP` | `100` | Characters shared by adjacent windows inside the same section. |
| `CHROMA_PATH` | `storage/chroma` | Directory for the persistent Chroma database. |
| `COLLECTION_NAME` | `policies` | Chroma collection that stores policy chunks. |
| `MAX_QUESTION_LENGTH` | `1000` | Maximum question length. The `/ask` route enforces 1–1000 characters. |


## Demo Video 

https://drive.google.com/file/d/1ff9CQphu-gX_FjBsqiSuoJTZ3AVocROf/view?usp=sharing

A 2-4 minutes walkthrough of the assistant can be found in the link above.
It demonstrates starting the server, querying the API for a cited answer, and triggering a refusal.
