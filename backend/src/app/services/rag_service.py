import asyncio
import hashlib
import logging
import math
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import lru_cache

from beanie import PydanticObjectId
from google import genai
from google.genai import types

from app.core.config import get_settings
from app.models.source import Source
from app.models.source_chunk import SourceChunk

logger = logging.getLogger(__name__)


class EmbeddingServiceError(RuntimeError):
  """Raised when the configured embedding provider cannot return vectors."""


def chunk_text(
  text: str, *, chunk_size: int = 1200, overlap: int = 200
) -> list[tuple[str, int, int]]:
  """Split extracted text into overlapping chunks, preferring natural boundaries."""
  if chunk_size < 100 or overlap < 0 or overlap >= chunk_size:
    raise ValueError("Invalid chunk size or overlap")

  normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
  if not normalized:
    return []

  chunks: list[tuple[str, int, int]] = []
  start = 0
  while start < len(normalized):
    hard_end = min(start + chunk_size, len(normalized))
    end = hard_end
    if hard_end < len(normalized):
      candidates = [
        (normalized.rfind(separator, start + chunk_size // 2, hard_end), len(separator))
        for separator in ("\n\n", "\n", ". ", "? ", "! ", "; ")
      ]
      boundary, separator_length = max(candidates, key=lambda item: item[0])
      if boundary > start:
        end = boundary + separator_length

    raw_chunk = normalized[start:end]
    leading = len(raw_chunk) - len(raw_chunk.lstrip())
    trailing = len(raw_chunk) - len(raw_chunk.rstrip())
    chunk = raw_chunk.strip()
    if chunk:
      actual_start = start + leading
      actual_end = end - trailing
      chunks.append((chunk, actual_start, actual_end))

    if end >= len(normalized):
      break
    next_start = max(start + 1, end - overlap)
    while next_start < end and not normalized[next_start - 1].isspace():
      next_start += 1
    start = next_start

  return chunks


def prepare_document_text(content: str, title: str | None = None) -> str:
  return f"title: {title or 'none'} | text: {content}"


def prepare_query_text(query: str) -> str:
  return f"task: search result | query: {query}"


@lru_cache(maxsize=1)
def _get_gemini_client() -> genai.Client:
  settings = get_settings()
  if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
    raise EmbeddingServiceError("GEMINI_API_KEY is not configured")
  return genai.Client(api_key=settings.gemini_api_key.get_secret_value())


def _test_embedding(text: str, dimensions: int) -> list[float]:
  """Deterministic placeholder vectors used only by the isolated E2E test server."""
  vector = [0.0] * dimensions
  vector[0] = 1.0
  return vector


def _embed_texts(texts: Sequence[str]) -> list[list[float]]:
  settings = get_settings()
  if settings.app_env == "test":
    return [_test_embedding(text, settings.embedding_dimensions) for text in texts]

  contents = [types.Content(parts=[types.Part(text=text)], role="user") for text in texts]
  try:
    response = _get_gemini_client().models.embed_content(
      model=settings.embedding_model,
      contents=contents,
      config=types.EmbedContentConfig(output_dimensionality=settings.embedding_dimensions),
    )
    embeddings = response.embeddings or []
    vectors = [[float(value) for value in (embedding.values or [])] for embedding in embeddings]
    if len(vectors) != len(texts) or any(
      len(vector) != settings.embedding_dimensions for vector in vectors
    ):
      raise EmbeddingServiceError("Gemini returned an unexpected embedding response")
    return vectors
  except EmbeddingServiceError:
    raise
  except Exception as exc:
    logger.exception("Gemini embedding request failed")
    raise EmbeddingServiceError("Gemini embedding request failed") from exc


async def embed_texts(texts: Sequence[str]) -> list[list[float]]:
  if not texts:
    return []
  return await asyncio.to_thread(_embed_texts, texts)


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
  if len(left) != len(right) or not left:
    return 0.0
  left_norm = math.sqrt(math.fsum(value * value for value in left))
  right_norm = math.sqrt(math.fsum(value * value for value in right))
  if left_norm == 0 or right_norm == 0:
    return 0.0
  return math.fsum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)


async def ingest_source(source_id: str) -> None:
  """Index one source. The previous active version remains queryable on failure."""
  source = await Source.get(PydanticObjectId(source_id))
  if source is None:
    return
  if not source.extracted_text.strip():
    source.indexing_status = "skipped"
    source.indexing_error = None
    source.chunk_count = 0
    source.active_index_version = None
    await SourceChunk.find(SourceChunk.source_id == source.id).delete()
    await source.save()
    return

  settings = get_settings()
  current_hash = text_hash(source.extracted_text)
  if (
    source.indexing_status == "indexed"
    and source.content_hash == current_hash
    and source.embedding_model == settings.embedding_model
    and source.active_index_version
  ):
    return

  source.indexing_status = "processing"
  source.indexing_error = None
  await source.save()

  new_version = uuid.uuid4().hex
  try:
    chunks = chunk_text(
      source.extracted_text,
      chunk_size=settings.rag_chunk_size,
      overlap=settings.rag_chunk_overlap,
    )
    if not chunks:
      source.indexing_status = "skipped"
      source.chunk_count = 0
      await source.save()
      return

    pending_documents: list[SourceChunk] = []
    for batch_start in range(0, len(chunks), settings.embedding_batch_size):
      batch = chunks[batch_start : batch_start + settings.embedding_batch_size]
      document_texts = [prepare_document_text(chunk[0], source.title) for chunk in batch]
      vectors = await embed_texts(document_texts)
      if len(vectors) != len(batch):
        raise RuntimeError("Embedding provider returned an unexpected number of vectors")
      dimensions = len(vectors[0])
      if not dimensions or any(len(vector) != dimensions for vector in vectors):
        raise RuntimeError("Embedding provider returned inconsistent vector dimensions")
      for offset, ((chunk_text_value, start_char, end_char), vector) in enumerate(
        zip(batch, vectors, strict=True)
      ):
        pending_documents.append(
          SourceChunk(
            owner_id=source.owner_id,
            notebook_id=source.notebook_id,
            source_id=source.id,  # pyright: ignore[reportArgumentType]
            index_version=new_version,
            chunk_index=batch_start + offset,
            text=chunk_text_value,
            start_char=start_char,
            end_char=end_char,
            embedding=vector,
            embedding_model=settings.embedding_model,
            embedding_dimensions=dimensions,
          )
        )

    await SourceChunk.insert_many(pending_documents)
    previous_version = source.active_index_version
    source.active_index_version = new_version
    source.embedding_model = settings.embedding_model
    source.embedding_dimensions = dimensions  # pyright: ignore[reportPossiblyUnboundVariable]
    source.content_hash = current_hash
    source.chunk_count = len(pending_documents)
    source.indexing_status = "indexed"
    source.indexing_error = None
    source.indexed_at = datetime.now(UTC)
    await source.save()

    if previous_version:
      await SourceChunk.find(
        SourceChunk.source_id == source.id,
        SourceChunk.index_version == previous_version,
      ).delete()
  except Exception:
    await SourceChunk.find(
      SourceChunk.source_id == source.id,
      SourceChunk.index_version == new_version,
    ).delete()
    source.indexing_status = "failed"
    source.indexing_error = "Indexing failed. Retry source ingestion."
    await source.save()
    logger.exception("Source ingestion failed", extra={"source_id": source_id})


async def delete_source_chunks(source_id: PydanticObjectId) -> None:
  await SourceChunk.find(SourceChunk.source_id == source_id).delete()


async def delete_notebook_chunks(notebook_id: PydanticObjectId) -> None:
  await SourceChunk.find(SourceChunk.notebook_id == notebook_id).delete()


async def retrieve_chunks(
  *,
  owner_id: PydanticObjectId,
  notebook_id: PydanticObjectId,
  query: str,
  limit: int = 8,
  source_ids: list[PydanticObjectId] | None = None,
) -> list[tuple[SourceChunk, float]]:
  query_vector = (await embed_texts([prepare_query_text(query)]))[0]
  filters: dict = {
    "owner_id": owner_id,
    "notebook_id": notebook_id,
  }
  if source_ids:
    filters["source_id"] = {"$in": source_ids}
  raw_chunks = await SourceChunk.find(filters).to_list()
  active_sources = await Source.find(
    Source.owner_id == owner_id,
    Source.notebook_id == notebook_id,
  ).to_list()
  active_versions = {
    source.id: source.active_index_version
    for source in active_sources
    if source.active_index_version is not None
    and source.embedding_model == get_settings().embedding_model
    and source.embedding_dimensions == get_settings().embedding_dimensions
  }

  scored: list[tuple[SourceChunk, float]] = []
  for chunk in raw_chunks:
    if (
      active_versions.get(chunk.source_id) != chunk.index_version
      or chunk.embedding_dimensions != get_settings().embedding_dimensions
    ):
      continue
    score = cosine_similarity(query_vector, chunk.embedding)
    scored.append((chunk, score))
  scored.sort(key=lambda item: item[1], reverse=True)
  return scored[:limit]


def text_hash(text: str) -> str:
  return hashlib.sha256(text.encode("utf-8")).hexdigest()
