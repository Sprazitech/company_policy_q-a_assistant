# Requirements: Company Policy Q&A Assistant

## Introduction

A local retrieval-augmented assistant answers employee questions from company policy files dropped in `data/policies/`. Ingestion is a separate command, not part of API startup. At query time the API only reads a persistent ChromaDB collection. If the best retrieved chunk is below a similarity threshold, the service returns a fixed refusal and does not call the LLM. Citations in the response must be a subset of the chunks actually retrieved.

This document is the requirements baseline for design and implementation. Where an earlier draft followed a different external response shape, this document wins until it is revised.

## Architecture constraint

- Vector store: persistent ChromaDB at `storage/chroma/`.
- Ingestion entry point: `scripts/ingest_documents.py` only. The API process must not ingest on startup.
- Query path: embed the question, read the existing collection, optionally call the LLM. No writes to the collection during `/ask`.

## Functional requirements

### FR-1: Ingestion

Components: `app/ingestion/loader.py`, `app/ingestion/chunker.py`, `app/ingestion/indexer.py`, `scripts/ingest_documents.py`.

1. WHEN `scripts/ingest_documents.py` runs, THEN the loader SHALL read every `.pdf` (via PyMuPDF) and every `.txt` file in `data/policies/`.
2. WHEN a supported file is loaded, THEN the chunker SHALL split its text into chunks of 500 characters with a 100-character overlap.
3. EACH chunk SHALL carry metadata `{document_name, chunk_index, text}`.
4. WHEN chunks are indexed, THEN the indexer SHALL embed each chunk with the local sentence-transformers model `all-MiniLM-L6-v2`.
5. WHEN embeddings are written, THEN the indexer SHALL use a ChromaDB `PersistentClient` whose path is `storage/chroma` and whose collection name is `policies`.
6. WHEN the ingest script is run twice on the same files, THEN the collection SHALL NOT contain duplicate chunks. Chunk ids SHALL be stable and equal to `{document_name}:{chunk_index}`.
7. IF `data/policies/` contains no `.pdf` or `.txt` files, THEN the script SHALL exit without creating duplicate or partial junk ids, and SHALL report that nothing was ingested.

### FR-2: Retrieval

Components: `app/rag/embeddings.py`, `app/rag/retriever.py`.

1. WHEN a query string is embedded, THEN the system SHALL use the same model as ingestion (`all-MiniLM-L6-v2`).
2. WHEN the retriever runs, THEN it SHALL return at most `k` chunks from collection `policies` (default `k` = 4), each with a cosine similarity score.
3. THE retriever SHALL NOT call the LLM and SHALL NOT write to ChromaDB.

### FR-3: Similarity gate

Component: `app/rag/pipeline.py`.

1. IF the top retrieved similarity is strictly less than `SIMILARITY_THRESHOLD`, THEN the pipeline SHALL NOT call the generator and SHALL return the refusal in FR-7 with `answered` false.
2. `SIMILARITY_THRESHOLD` SHALL default to `0.3` and SHALL be overridable by the environment variable `SIMILARITY_THRESHOLD`.
3. ACCEPTANCE: a unit test that mocks the generator SHALL assert the generator was never called when the top score is below the threshold.

### FR-4: Generation

Component: `app/rag/generator.py`.

1. WHEN the gate passes, THEN the generator SHALL call Groq with `temperature` `0.0`, `max_tokens` `500`, and a timeout of 30 seconds.
2. IF the Groq call fails or times out, THEN the generator SHALL raise `LLMError`.
3. `LLMError` and any log line emitted on that path SHALL NOT include the API key or the prompt text.

### FR-5: Citations

Component: `app/rag/citations.py`.

1. WHEN the LLM output contains markers of the form `[DocumentName, Chunk N]`, THEN the citation parser SHALL extract each `(document, chunk)` pair.
2. WHEN a marker names a document and chunk that is not in the retrieved set for that request, THEN the parser SHALL drop that citation.
3. THE response `sources` array SHALL contain only citations that survived that check.
4. EACH source item SHALL include the retrieved `document`, `chunk_id`, and `score`.

### FR-6: API contract

Component: `app/api/routes.py`.

1. WHEN a client sends `POST /ask` with body `{"question": "<string>"}`, THEN a successful answer SHALL be HTTP 200 and JSON `{ "answer": string, "sources": [{ "document": string, "chunk_id": string, "score": number }], "answered": boolean }`.
2. WHEN a client sends `GET /health`, THEN the system SHALL respond HTTP 200 and `{"status": "ok"}`.
3. IF `question` is missing, empty, or whitespace only, THEN the system SHALL respond HTTP 400.
4. IF `question` is longer than 2000 characters, THEN the system SHALL respond HTTP 400.
5. WHEN the pipeline refuses, THEN the system SHALL respond HTTP 200 with `answered` false (a refusal is not an error status).

### FR-7: Refusal string

1. WHEN the assistant refuses, THEN `answer` SHALL be exactly, byte for byte: `Based on the provided policy documents, I cannot answer this question.`
2. ACCEPTANCE: a test compares the refusal answer to that literal with ordinary string equality (no trimming, no added punctuation).

### FR-8: Evaluation

Components: `app/evaluation/evaluator.py`, `app/evaluation/metrics.py`.

1. `evaluator.load_questions(path)` SHALL read `data/evaluation/test_questions.json` and return the question list from that file.
2. `evaluator.run(base_url)` SHALL POST each question to `{base_url}/ask` and return a list of records `{id, question, answer, sources, answered, latency_ms}`.
3. `metrics.summary(results, judgments)` SHALL return counts for `correct`, `correctly_refused`, `incorrect`, and `wrongly_answered`.
4. ACCEPTANCE: a unit test feeds a fixed `results` list and `judgments` map and asserts those four counts.

## Non-functional and security requirements

### NFR-1: API key required at startup

1. `app/core/config.py` SHALL read `GROQ_API_KEY` from the environment only.
2. IF `GROQ_API_KEY` is missing or empty at process startup, THEN `config.py` SHALL raise `RuntimeError` before serving requests.
3. ACCEPTANCE: a test unsets `GROQ_API_KEY` and asserts `RuntimeError`.

### NFR-2: No secrets in the repo

1. THE source tree SHALL contain no hardcoded API key, token, or password.
2. `.env` SHALL be listed in `.gitignore` and SHALL NOT be tracked by git.
3. `.env.example` SHALL be tracked and SHALL NOT contain a real key.
4. ACCEPTANCE: `git ls-files` does not list `.env`, and a search of tracked files finds no `GROQ_API_KEY=` value other than an empty placeholder in `.env.example`.

### NFR-3: Logs do not dump content

1. THE system SHALL NOT log full chunk text or full LLM responses.
2. Logs MAY include chunk ids, document names, similarity scores, and latencies.
3. ACCEPTANCE: a test or log review of the query path shows no log record whose message contains the chunk body or the model completion text.

### NFR-4: Embedding model loaded once

1. THE sentence-transformers model SHALL be loaded once per process as a module-level singleton in `app/rag/embeddings.py`.
2. THE model SHALL NOT be constructed inside a per-request function.
3. ACCEPTANCE: two calls to the public embed function in one process do not construct the model twice (constructor or loader spy called once).

### NFR-5: Local persistent ChromaDB

1. ChromaDB SHALL be opened with `PersistentClient` and `path="storage/chroma"`.
2. THE vector store client SHALL NOT be configured with an HTTP client or remote host.
3. ACCEPTANCE: the indexer and retriever construct `chromadb.PersistentClient`, and no test or production path imports or calls Chroma's HTTP client for this collection.

### NFR-6: CORS

1. CORS SHALL be disabled, or allowed origins SHALL be limited to `http://localhost` (and localhost ports if credentials require an explicit origin list).
2. `Access-Control-Allow-Origin: *` SHALL NOT be set.
3. ACCEPTANCE: a response to a cross-origin request from an origin other than localhost does not allow that origin.

### NFR-7: No dynamic execution of input

1. THE codebase SHALL NOT call `eval`, `exec`, or `pickle.load` / `pickle.loads` on request bodies, uploaded file text, or model output.
2. ACCEPTANCE: a repository search of application code shows no `eval(`, `exec(`, or `pickle.loads` applied to external input.

### NFR-8: Generic client errors

1. WHEN an unhandled exception escapes a route in `app/api/routes.py`, THEN the client SHALL receive a generic JSON body `{"detail": "Internal error"}`.
2. THAT body SHALL NOT include a stack trace, exception class message from dependencies, or a filesystem path.
3. ACCEPTANCE: a test that forces an unexpected exception in the ask handler asserts the response JSON equals `{"detail": "Internal error"}` and that the body does not contain `Traceback` or a path separator pattern from the stack.

## Out of scope for this requirements set

- A user interface.
- Ingestion-on-startup or any vector-store write inside the request path.
- Cloud or remote ChromaDB.
- Changing the refusal sentence, the `sources` field names, or the 2000-character limit without a requirements change.

## Explicit non-goals relative to the skeleton

- `data/evaluation/test_questions.json` remains the evaluation input for FR-8. A separate CSV results file is not required by this document.
- PDF and `.txt` are the only ingestion formats required by FR-1.
