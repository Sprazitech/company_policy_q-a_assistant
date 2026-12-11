# Design: Company Policy Q&A Assistant

Design only. No application code in this document. Requirements are `.kiro/specs/company-policy-qa/requirements.md`.

Ingestion and the API are separate processes. They share `storage/chroma/` and no live objects. The API does not ingest on startup.

## 1. Module responsibility table

| File | Responsibility | Key functions |
| --- | --- | --- |
| `app/__init__.py` | Package marker. No logic. | — |
| `app/main.py` | Build the FastAPI app, register routes, generic exception handler. Do not ingest, do not open Groq at import beyond config. | `create_app()` |
| `app/api/__init__.py` | Package marker. | — |
| `app/api/routes.py` | HTTP contract: health, ask validation, map pipeline result to `AskResponse`, map unexpected errors to the generic 500 body. | `health()`, `ask(body)` |
| `app/core/__init__.py` | Package marker. | — |
| `app/core/config.py` | Read environment variables once. Raise if the API key is missing. Do not log secrets. | `load_settings()` |
| `app/ingestion/__init__.py` | Package marker. | — |
| `app/ingestion/loader.py` | Read `.pdf` (PyMuPDF) and `.txt` from `data/policies/`. Ignore every other suffix, including `.md`. | `load_policies(directory)` |
| `app/ingestion/chunker.py` | Split loaded text into fixed character windows with overlap and metadata. | `chunk_document(document_name, text)` |
| `app/ingestion/indexer.py` | Embed chunks and upsert them into the persistent collection. | `index_chunks(chunks)` |
| `app/rag/__init__.py` | Package marker. | — |
| `app/rag/embeddings.py` | Own the single `SentenceTransformer` instance. Embed documents and questions with `all-MiniLM-L6-v2`. | `embed(texts)`, `get_model()` |
| `app/rag/retriever.py` | Read-only search of collection `policies`. Return top-k chunks and cosine similarity. | `search(query_embedding, k)` |
| `app/rag/generator.py` | Call Groq with the fixed prompt. Wrap failures as `LLMError` without logging the key or the prompt. | `generate(context, question)` |
| `app/rag/citations.py` | Parse `[DocumentName, Chunk N]` markers and keep only pairs that were retrieved. | `parse_and_validate(output, retrieved_chunks)` |
| `app/rag/pipeline.py` | Query orchestration and the similarity gate. | `answer(question)` |
| `app/schemas/__init__.py` | Package marker. | — |
| `app/schemas/request_response.py` | Request and response models. | `AskRequest`, `Source`, `AskResponse`, `HealthResponse` |
| `app/evaluation/__init__.py` | Package marker. | — |
| `app/evaluation/evaluator.py` | Load the JSON question file and POST each question. | `load_questions(path)`, `run(base_url)` |
| `app/evaluation/metrics.py` | Count outcomes from results plus judgments. | `summary(results, judgments)` |
| `scripts/__init__.py` | Package marker so tests can import the script helpers if needed. | — |
| `scripts/ingest_documents.py` | One-shot ingestion entry point. Not imported by `app/main.py`. | `main()` |
| `tests/__init__.py` | Test package marker. | — |
| `tests/test_api.py` | Health, 400 validation, 500 body, refusal HTTP 200. | pytest cases |
| `tests/test_ingestion.py` | Loader types, chunk windows, stable ids, second upsert. | pytest cases |
| `tests/test_retrieval.py` | Top-k and cosine scores. No writes. | pytest cases |
| `tests/test_refusal.py` | Below-threshold path does not call `generate`. Exact refusal string. | pytest cases |
| `tests/test_citations.py` | Marker parse, drop unknown citations, all-invalid becomes refusal. | pytest cases |
| `data/policies/` | Drop folder for `.pdf` and `.txt`. Not read by the API. | — |
| `data/policies/.gitkeep` | Keeps the empty folder in git. | — |
| `data/evaluation/test_questions.json` | Evaluation input. Shape `{"questions": []}`. | — |
| `storage/chroma/` | Persistent Chroma directory. Contents gitignored. | — |
| `storage/chroma/.gitkeep` | Keeps the folder in git. | — |
| `.env` | Local secrets. Gitignored. Never read into the design as a real key. | — |
| `.env.example` | Tracked names of variables with empty secrets. | — |
| `.gitignore` | Ignores `.env`, virtualenvs, caches, and `storage/chroma/*` except `.gitkeep`. | — |
| `requirements.txt` | Runtime and test dependencies from the skeleton. | — |
| `pytest.ini` | `testpaths = tests`, `python_files = test_*.py`. | — |
| `README.md` | Setup, models, chunking, threshold, refusal, how to ingest, how to start the API. | — |

`load_policies` returns `{document_name, text}` where `document_name` is the filename stem. `chunk_document` returns `{document_name, chunk_index, text}`. `search` returns `{document_name, chunk_index, chunk_id, text, score}` with `chunk_id = "{document_name}:{chunk_index}"` and `score = 1 - cosine_distance`.

## 2. Ingestion data flow

Runs once, by hand:

```text
python scripts/ingest_documents.py
```

Not on API startup. `app/main.py` must not call this script.

```text
data/policies/
  -> loader.load_policies
  -> chunker.chunk_document          (per document)
  -> embeddings.embed                (batch of chunk texts)
  -> indexer.index_chunks            (upsert)
  -> storage/chroma/                 (PersistentClient, collection "policies")
```

Steps:

1. `loader.load_policies("data/policies")` reads `.pdf` with PyMuPDF and `.txt` as UTF-8. Other files are skipped. `document_name` is the stem (`04_business_travel_policy.pdf` becomes `04_business_travel_policy`).
2. `chunker.chunk_document` applies `CHUNK_SIZE` and `CHUNK_OVERLAP` and attaches `{document_name, chunk_index, text}`. `chunk_index` starts at 0.
3. `embeddings.embed` encodes every chunk text with the process-wide `all-MiniLM-L6-v2` model.
4. `indexer.index_chunks` opens `chromadb.PersistentClient(path=CHROMA_PATH)`, gets or creates collection `COLLECTION_NAME` with cosine space, and upserts ids, embeddings, documents, and metadatas.
5. The script prints file count and chunk count only. It does not print chunk text. Zero supported files prints that nothing was ingested and writes no ids.

The ten `.md` files currently in `data/policies/` are out of scope for this flow. The loader skips them.

## 3. Query data flow

```text
POST /ask
  -> routes.ask
       validate question (present, not whitespace, length <= MAX_QUESTION_LENGTH)
  -> embeddings.embed(question)
  -> retriever.search(query_embedding, k=TOP_K)
  -> pipeline.answer
       if no chunks or top_score < SIMILARITY_THRESHOLD:
            return FR-7 refusal
            generator.generate is NOT called
       else:
            generator.generate(context, question)
            citations.parse_and_validate(output, retrieved_chunks)
            build AskResponse
```

`context` is the retrieved chunk list (document name, chunk index, text), not a second search. `parse_and_validate` returns the answer string, `answered`, and `sources`. `routes.ask` returns that as `AskResponse`.

`GET /health` returns `{"status": "ok"}` and does not touch Chroma or Groq.

`embeddings.embed` accepts either one question string or a list of chunk strings. Both paths use `get_model()`.

## 4. LLM prompt template

`generator.generate` sends a system message and a user message. The system message contains the four rules below verbatim. The user message holds the question and the retrieved chunks. Chunk text is not logged.

```text
Answer ONLY using the provided context. Do not use any outside knowledge.
Every factual claim must cite the source using the format: [DocumentName, Chunk N].
If the context does not contain enough information, respond with EXACTLY: 'Based on the provided policy documents, I cannot answer this question.'
If you are unsure, refuse. Do not guess.

Context:
{for each retrieved chunk}
[{document_name}, Chunk {chunk_index}]
{chunk text}

Question:
{question}
```

Groq call settings: model `LLM_MODEL`, `temperature=0.0`, `max_tokens=500`, timeout 30 seconds. Any SDK error, HTTP error, timeout, or empty completion becomes `LLMError`. The exception text and logs must not contain `GROQ_API_KEY` or the prompt.

## 5. Citation validation

Choice: drop each citation that is not in the retrieved set. If none remain, replace the whole answer with the FR-7 refusal and set `answered` to false. A half-cited answer is not returned, because every factual claim would then be unsupported.

`citations.parse_and_validate(output, retrieved_chunks)`:

1. If `output` equals `Based on the provided policy documents, I cannot answer this question.` then return that string, `answered=false`, `sources=[]`. Ignore any extra markers.
2. Find markers with the pattern `[DocumentName, Chunk N]`. `DocumentName` is the file stem. `N` is a non-negative integer.
3. Build the allowed set from `retrieved_chunks`: `(document_name, chunk_index)`.
4. Keep a marker only when `(DocumentName, N)` is in that set. Discard the rest. Duplicate pairs are kept once, in first-seen order.
5. If the kept set is empty, discard the model text and return the FR-7 sentence, `answered=false`, `sources=[]`.
6. If the kept set is non-empty, return the model text unchanged, `answered=true`, and `sources` built only from kept pairs. Each source is `{document, chunk_id, score}` taken from the retrieved chunk. The model does not supply `chunk_id` or `score`.

`chunk_id` is `{document_name}:{chunk_index}`.

## 6. Chunking parameters

| Parameter | Value | Rationale |
| --- | --- | --- |
| `CHUNK_SIZE` | 500 characters | Small enough that a retrieved hit is mostly one policy point, which keeps the citation quote local. Large enough for a short policy paragraph. Specified by FR-1. |
| `CHUNK_OVERLAP` | 100 characters | A rule that crosses a cut still appears in two chunks, so retrieval can land on either window. Step size is `CHUNK_SIZE - CHUNK_OVERLAP` = 400. |
| Index origin | 0 | `Chunk N` in the prompt is `chunk_index`. |
| Short tail | Emitted | A remainder shorter than 500 is its own chunk so the end of a policy is searchable. |
| Empty text | No chunks | Nothing is upserted for that file. |

These are character counts, not tokens. The embedding model never defines the window.

## 7. Failure modes

| Mode | Detection | Handling |
| --- | --- | --- |
| Retrieval miss (no chunk is actually about the question, but the store is non-empty) | Top cosine similarity `< SIMILARITY_THRESHOLD` | Skip `generate`. HTTP 200, FR-7 answer, `answered=false`, `sources=[]`. |
| Below-threshold false negative (the right chunk scored under `0.3`) | Same gate. Not distinguishable at request time. | Same refusal. Do not lower the threshold inside the request. Threshold changes only via `SIMILARITY_THRESHOLD`. Record the case in evaluation notes later if a judged question was refused. |
| LLM ignores the refusal rule and answers without the documents | `parse_and_validate` finds zero markers that match retrieved chunks | Drop the text. Return the FR-7 refusal. HTTP 200, `answered=false`. |
| Hallucinated citation (`[Doc, Chunk N]` not in the retrieved set) | Pair missing from the allowed set | Drop that citation. If at least one other citation is valid, keep the answer and the valid sources only. If none are valid, refuse as above. |
| Empty storage (collection missing or zero chunks) | `search` returns `[]` | Same as below threshold. Do not call Groq. Do not create the collection on the query path. |
| Missing `GROQ_API_KEY` | `load_settings()` sees a missing or blank value | Raise `RuntimeError` at startup. The process does not serve traffic. |
| LLM timeout or Groq error | Client timeout (30s) or SDK exception | Raise `LLMError`. Route returns HTTP 500 and `{"detail": "Internal error"}`. This is not a refusal and not HTTP 200. |
| Empty, whitespace, or missing `question` | `routes.ask` | HTTP 400. Generator not called. |
| Question longer than `MAX_QUESTION_LENGTH` | `len(question) > 2000` on the raw string | HTTP 400. Generator not called. |
| Unsupported policy file (for example `.md`) | Suffix not `.pdf` or `.txt` | Skip the file. If nothing else loaded, ingest reports that nothing was ingested. |

## 8. Environment variables

| Variable | Required | Default | Used by |
| --- | --- | --- | --- |
| `GROQ_API_KEY` | Yes for the API process | none | `config.load_settings`, `generator.generate` |
| `SIMILARITY_THRESHOLD` | No | `0.3` | `pipeline.answer` |
| `TOP_K` | No | `4` | `retriever.search` |
| `CHUNK_SIZE` | No | `500` | `chunker.chunk_document` |
| `CHUNK_OVERLAP` | No | `100` | `chunker.chunk_document` |
| `LLM_MODEL` | No | `llama-3.1-8b-instant` | `generator.generate` |
| `MAX_QUESTION_LENGTH` | No | `2000` | `routes.ask` |
| `CHROMA_PATH` | No | `storage/chroma` | `indexer.index_chunks`, `retriever.search` |
| `COLLECTION_NAME` | No | `policies` | `indexer.index_chunks`, `retriever.search` |

`PORT` may still be passed to Uvicorn (default `8000`) but it is not read by retrieval. A non-numeric threshold, a non-positive `TOP_K`, or `CHUNK_OVERLAP >= CHUNK_SIZE` is a `RuntimeError` at startup.

The ingest script does not require `GROQ_API_KEY`. The API does.

## 9. Security controls

| NFR | File | Function | Control |
| --- | --- | --- | --- |
| NFR-1 key from env only; missing key raises | `app/core/config.py` | `load_settings` | Read `GROQ_API_KEY` from the environment. Blank or unset raises `RuntimeError` before routes serve. |
| NFR-2 no hardcoded secrets | `.gitignore`, `.env.example`, `app/core/config.py` | `load_settings` | No key literal in source. `.env` gitignored. `.env.example` tracked with an empty value. |
| NFR-3 logs omit chunk text and completions | `app/rag/pipeline.py`, `app/rag/generator.py` | `answer`, `generate` | Log chunk ids, document names, scores, latencies. Do not log chunk text, prompt, or completion. |
| NFR-4 model once per process | `app/rag/embeddings.py` | `get_model` | Module-level singleton. `embed` does not construct the model. |
| NFR-5 local Chroma only | `app/ingestion/indexer.py`, `app/rag/retriever.py` | `index_chunks`, `search` | `PersistentClient(path=CHROMA_PATH)` only. No Chroma HTTP client. |
| NFR-6 CORS | `app/main.py` | `create_app` | Do not add `CORSMiddleware`. No `Access-Control-Allow-Origin: *`. |
| NFR-7 no dynamic execution | `app/ingestion/loader.py`, `app/api/routes.py`, `app/rag/citations.py` | `load_policies`, `ask`, `parse_and_validate` | No `eval`, `exec`, or `pickle.loads` on file text, request bodies, or model output. |
| NFR-8 generic 500 body | `app/api/routes.py`, `app/main.py` | `ask`, `create_app` exception handler | Unexpected errors and `LLMError` return `{"detail": "Internal error"}` with no traceback and no filesystem path. |

## 10. Idempotent ingestion

Chunk identity is `"{document_name}:{chunk_index}"`.

`indexer.index_chunks` calls Chroma `upsert`, not `add` / insert. A second run of `python scripts/ingest_documents.py` on the same files replaces those ids and does not create a second copy. `chunk_index` is assigned only from the chunker, so the same text and the same parameters produce the same ids.

Upsert does not delete ids that disappeared because a file was removed. Stale-chunk deletion is out of scope.

Query handling never upserts. An empty ask does not create ids.
