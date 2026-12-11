# Tasks: Company Policy Q&A Assistant

Ordered checklist. Do not start a later task’s behavior until the tasks it calls are in place. **T-16 is blocking: no task is done until T-16 passes.**

Requirements: `.kiro/specs/company-policy-qa/requirements.md`. Design: `.kiro/specs/company-policy-qa/design.md`. Where this list is more specific than the design (delete-then-insert per document, CORS limited to localhost, startup warning if Chroma is empty, `embed` takes `list[str]`), this list wins.

### T-01

- **Description:** Environment loader. Fail fast when `GROQ_API_KEY` is missing or blank. Never log the key.
- **Files:** `app/core/config.py`
- **Done when:** `load_settings()` returns the documented defaults (`SIMILARITY_THRESHOLD=0.3`, `TOP_K=4`, `CHUNK_SIZE=500`, `CHUNK_OVERLAP=100`, `LLM_MODEL=llama-3.1-8b-instant`, `MAX_QUESTION_LENGTH=2000`, `CHROMA_PATH=storage/chroma`, `COLLECTION_NAME=policies`) and raises `RuntimeError` if `GROQ_API_KEY` is unset or empty. A test or log inspection shows the key value is not written to logs.

## T-02

- **Description:** Pydantic v2 request and response models.
- **Files:** `app/schemas/request_response.py`
- **Done when:** `AskRequest` has `question: str`. `Source` has `document`, `chunk_id`, and `score`. `AskResponse` has `answer: str`, `sources: list[Source]`, and `answered: bool`. Models are Pydantic v2 (`BaseModel`).

## T-03

- **Description:** Load PDF (PyMuPDF) and `.txt` from a directory. Set `document_name` to the file stem.
- **Files:** `app/ingestion/loader.py`
- **Done when:** `load_policies(directory)` returns `{document_name, text}` for `.pdf` and `.txt` only. `.md` and other suffixes are skipped. Empty documents are skipped. File contents are not logged.

## T-04

- **Description:** Split text into 500-character chunks with 100-character overlap and stable metadata.
- **Files:** `app/ingestion/chunker.py`
- **Done when:** `chunk_document(document_name, text)` uses `CHUNK_SIZE` and `CHUNK_OVERLAP`. Each chunk has `{document_name, chunk_index, text}` with `chunk_index` starting at 0. A short tail is kept. The same input always yields the same indexes. Empty text yields `[]`.

## T-05

- **Description:** Load `all-MiniLM-L6-v2` once per process and embed batches.
- **Files:** `app/rag/embeddings.py`
- **Done when:** `get_model()` constructs `SentenceTransformer` once. `embed(texts: list[str]) -> list[list[float]]` uses that singleton. Two calls in one process do not construct the model twice.

## T-06

- **Description:** Read-only ChromaDB `PersistentClient` wrapper.
- **Files:** `app/rag/retriever.py`
- **Done when:** `search(query_vec, k) -> list[tuple[chunk_meta, score]]` opens `PersistentClient(path=CHROMA_PATH)` and collection `COLLECTION_NAME`. `score` is cosine similarity `1 - distance`. Results are ordered by score descending and capped at `k`. An empty or missing collection returns `[]`. No write method is called. No Chroma HTTP client is used.

## T-07

- **Description:** Groq chat client with temperature 0, a 30-second timeout, and `LLMError`.
- **Files:** `app/rag/generator.py`
- **Done when:** `generate(context, question)` calls Groq with `temperature=0.0`, `max_tokens=500`, timeout 30s, and `LLM_MODEL`. The system prompt contains the four required sentences verbatim, including the exact refusal sentence. Timeouts and API errors raise `LLMError`. The key and the prompt are absent from `LLMError` and from logs.

## T-08

- **Description:** Parse citation markers and drop any that were not retrieved.
- **Files:** `app/rag/citations.py`
- **Done when:** `parse_and_validate(llm_output, retrieved_chunks)` returns the cleaned answer and `list[Source]`. A `[DocumentName, Chunk N]` marker is kept only when that pair is in `retrieved_chunks`. Malformed markers and hallucinated pairs are dropped. If no valid citation remains, the answer is exactly `Based on the provided policy documents, I cannot answer this question.` and the source list is empty. Valid sources keep `document`, `chunk_id`, and `score` from the retrieved chunk.

## T-09

- **Description:** The only place that decides refuse versus answer.
- **Files:** `app/rag/pipeline.py`
- **Done when:** `answer(question)` embeds the question, calls `search`, and if there are no hits or the top score is strictly below `SIMILARITY_THRESHOLD`, returns the exact refusal string, `answered=False`, and empty sources without calling `generate`. Otherwise it calls `generate` and then `parse_and_validate`. Logs include chunk ids, document names, scores, and latency only.

## T-10

- **Description:** Write chunks with stable ids. Idempotent per document by delete-then-insert.
- **Files:** `app/ingestion/indexer.py`
- **Done when:** `index_chunks(chunks)` uses `PersistentClient` and collection `COLLECTION_NAME` with cosine space. Chunk id is `{document_name}:{chunk_index}`. For each document in the batch, existing ids for that `document_name` are deleted, then the new chunks are inserted. Running ingest twice does not duplicate chunks. No Chroma HTTP client.

## T-11

- **Description:** CLI that runs the ingest path once and prints a summary.
- **Files:** `scripts/ingest_documents.py`
- **Done when:** `python scripts/ingest_documents.py` accepts the policies directory (default `data/policies`), runs loader, then chunker, then `embed`, then `index_chunks`, and prints document count, chunk count, and elapsed time. It does not start the API and does not require `GROQ_API_KEY`. Zero supported files prints that nothing was ingested.

## T-12

- **Description:** HTTP contract and generic server errors.
- **Files:** `app/api/routes.py`
- **Done when:** `GET /health` returns `{"status": "ok"}`. `POST /ask` rejects a missing, empty, or whitespace question with HTTP 400, rejects a raw question longer than 2000 characters with HTTP 400, and on success returns HTTP 200 with `AskResponse`. The refusal path is HTTP 200 with `answered=false` and the exact refusal string. Unhandled exceptions return HTTP 500 and exactly `{"detail": "Internal error"}` with no stack trace and no file path.

## T-13

- **Description:** FastAPI application, localhost CORS, and a non-fatal Chroma startup check.
- **Files:** `app/main.py`
- **Done when:** `create_app()` mounts the routes. CORS allows only `http://localhost` (no `*`). Startup checks that the Chroma collection exists and is non-empty. If it is missing or empty, the app logs a warning and still starts. Startup does not ingest documents.

## T-14

- **Description:** Ingestion tests against a temporary Chroma path.
- **Files:** `tests/test_ingestion.py`
- **Done when:** Tests show PDF and txt loading, `.md` skipped, chunk metadata (`document_name`, `chunk_index`, `text`), 500/100 windows, and indexer idempotency (second run, same temp `CHROMA_PATH`, no duplicate ids).

## T-15

- **Description:** Retrieval ordering and score range.
- **Files:** `tests/test_retrieval.py`
- **Done when:** Tests show `search` returns at most `k` rows, ordered by score descending, and every score is in `[0, 1]`.

## T-16 (blocking)

- **Description:** Refusal gate never calls the generator.
- **Files:** `tests/test_refusal.py`
- **Done when:** With the threshold set above the mocked top score and `generate` mocked, the test asserts `generate` was not called, `answer` equals `Based on the provided policy documents, I cannot answer this question.` by ordinary string equality, and `answered` is `False`. **No task in this list is done until this test passes.**

## T-17

- **Description:** Citation filter tests.
- **Files:** `tests/test_citations.py`
- **Done when:** A malformed marker is dropped. A `[Doc, Chunk N]` pair that is not in the retrieved set is dropped. Markers that match retrieved chunks are preserved with that chunk’s `document`, `chunk_id`, and `score`.

## T-18

- **Description:** API validation, success shape, and refusal status.
- **Files:** `tests/test_api.py`
- **Done when:** Empty question returns 400. A question longer than 2000 characters returns 400. A normal ask returns 200 and a body that validates as `AskResponse`. The refusal path returns 200 with `answered=false`.

## T-19

- **Description:** Run questions against a live base URL and count outcomes.
- **Files:** `app/evaluation/evaluator.py`, `app/evaluation/metrics.py`
- **Done when:** `load_questions(path)` reads `data/evaluation/test_questions.json`. `run(base_url)` POSTs each question with `httpx` to `{base_url}/ask` and returns `{id, question, answer, sources, answered, latency_ms}`. `summary(results, judgments)` returns counts `correct`, `correctly_refused`, `incorrect`, and `wrongly_answered`.

## T-20

- **Description:** Put the 15 evaluation questions in the JSON file. The question text is supplied by the user, not invented in this task.
- **Files:** `data/evaluation/test_questions.json`
- **Done when:** The file is valid JSON with a `questions` array of 15 items, each with `id` and `question`, using the text the user supplied.

## T-21

- **Description:** Document setup, ingest, run, models, and refusal behavior.
- **Files:** `README.md`
- **Done when:** The README has setup steps, `python scripts/ingest_documents.py`, the API start command, `all-MiniLM-L6-v2`, `llama-3.1-8b-instant`, chunk size 500, overlap 100, top-k 4, threshold 0.3, the exact refusal sentence, and a note that `.md` is not ingested. It contains no real API key.

## T-22

- **Description:** Security self-audit.
- **Files:** `app/`, `scripts/`, `.gitignore`, `.env.example` (read-only checks; fix only violations this audit finds)
- **Done when:** A search of `app/` and `scripts/` shows no hardcoded key, no `eval(`, `exec(`, or `pickle.loads` on external input, and no log of full chunk text or LLM completions. `git check-ignore` accepts `.env`. `.env` is not in `git ls-files`. The HTTP 500 body is exactly `{"detail": "Internal error"}` and a forced error response body does not contain `Traceback`.

## Blocking rule

T-16 is the gate for the whole checklist. After the other tasks are implemented, T-16 must pass before any task is treated as finished.
