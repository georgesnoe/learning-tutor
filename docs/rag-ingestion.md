# RAG ingestion and retrieval

The RAG ingestion pipeline converts each source's extracted text into searchable chunks and dense semantic embeddings. It runs after URL and file source creation.

## Pipeline

1. A source is saved with `indexing_status=pending`.
2. Extracted text is normalized and split into overlapping chunks. Defaults are 1,200 characters per chunk and 200 characters of overlap. Splits prefer paragraph, line, and sentence boundaries. Each chunk records its index and character offsets.
3. The backend calls Google's Gemini Embedding 2 API (`gemini-embedding-2`) to create vectors. The model is hosted by Google; no model files are downloaded or cached in the serverless function. Each API request can contain multiple independent `Content` inputs and returns one vector per input. The default batch size is 32 chunks per API request.
4. Text-only retrieval prompts follow Google's recommended asymmetric format: documents use `title: {title} | text: {content}` and queries use `task: search result | query: {query}`.
5. Embeddings are requested at 768 dimensions. Gemini Embedding 2 supports 128–3,072 dimensions and automatically normalizes reduced-dimension vectors.
6. Chunk documents and vectors are stored in MongoDB's `source_chunks` collection. Each chunk records owner, notebook, source, index version, text, offsets, model, dimensions, and vector.
7. The source's active index version is switched only after all new chunks are stored. Old chunks are deleted after the switch. A failed re-index keeps the previous active version available for retrieval.

## Gemini API and serverless deployment

Set `GEMINI_API_KEY` in the deployment environment (for example, Vercel project environment variables). The key is read only by the backend and must never be exposed to the frontend. The API request is sent to Google's Gemini Developer API. No local model download, persistent disk, model cache, or ONNX runtime is required.

Gemini Embedding 2 supports up to 8,192 input tokens per embedding input. The default 1,200-character chunks are intentionally small relative to that limit. Each chunk in a batch is a separate `Content` object so Gemini returns a separate vector for each chunk; passing multiple parts inside one content would instead aggregate them into one vector.

The API free-tier limits are project- and model-specific and include requests per minute, input tokens per minute, and requests per day. Google exposes the active limits for the actual project in [AI Studio Rate Limits](https://aistudio.google.com/rate-limit). Daily request quotas reset at midnight Pacific time. Do not assume that every project always has the same daily allowance. Batching 32 chunk inputs per request reduces request consumption substantially, but input-token limits still apply.

A search query requires one additional embedding API request. Re-indexing a source requires approximately `ceil(chunk_count / EMBEDDING_BATCH_SIZE)` embedding requests. Avoid repeatedly re-ingesting unchanged sources; the service skips already indexed content when its content hash and embedding model match.

## Indexing status

`SourceResponse` includes:

- `indexing_status`: `pending`, `processing`, `indexed`, `failed`, or `skipped`.
- `indexing_error`: safe retry guidance when indexing fails.
- `chunk_count`, `embedding_model`, `embedding_dimensions`, and `indexed_at`.

Images and other sources with no extracted text are `skipped` until OCR is available. Use `POST /api/v1/notebooks/{notebook_id}/sources/{source_id}/ingest` to retry or rebuild a source index. Re-ingestion creates a new version and keeps the previous active version available until the replacement is ready.

## Semantic retrieval

`POST /api/v1/notebooks/{notebook_id}/search`

Request:

```json
{
  "query": "How do plants convert sunlight into energy?",
  "limit": 8,
  "source_ids": ["optional-source-id"]
}
```

`query` is required (between 2 and 2,000 characters), `limit` is between 1 and 20, and `source_ids` optionally narrows retrieval to selected sources. Results contain chunk text, cosine similarity score, source ID/title/format, URL or filename, chunk index, and character offsets. The authenticated user must own the notebook; all chunk queries are scoped by owner and notebook.

## Storage and scaling

Chunks and embeddings are stored in MongoDB in a separate `source_chunks` collection, not embedded into the source document. Retrieval currently performs exact cosine-similarity ranking over the selected notebook's active chunks. This keeps local MongoDB and the existing deployment topology compatible and is appropriate for the initial individual-student workload. It is a linear scan, not a production-scale approximate-nearest-neighbor index. For larger notebooks or high concurrency, move retrieval to MongoDB Atlas Vector Search or a dedicated vector store.

FastAPI `BackgroundTasks` are process-local and best-effort: a process crash can interrupt a job. The source status makes failures visible and the re-ingestion endpoint permits retries. A durable queue/worker should replace this mechanism before relying on ingestion guarantees across restarts or multiple workers.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | — | Google AI Studio API key; required for non-test embedding calls |
| `EMBEDDING_MODEL` | `gemini-embedding-2` | Gemini embedding model ID |
| `EMBEDDING_DIMENSIONS` | `768` | Vector dimensions; Gemini supports 128–3,072 |
| `EMBEDDING_BATCH_SIZE` | `32` | Independent chunk inputs per Gemini API request |
| `RAG_CHUNK_SIZE` | `1200` | Maximum target chunk characters |
| `RAG_CHUNK_OVERLAP` | `200` | Character overlap between adjacent chunks |

Changing the embedding model or dimensions requires re-ingesting existing sources before they can be retrieved. The embedding model, dimensions, and prompt format must remain consistent across application instances.

## Existing indexes

Embeddings produced by the previous FastEmbed model are incompatible with Gemini Embedding 2. Existing sources are therefore excluded from retrieval until re-indexed. Re-run the source ingestion endpoint for each existing source; the new version is activated only after all replacement vectors have been stored.

