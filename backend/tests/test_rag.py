import math
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.services import rag_service
from app.services.rag_service import (
  chunk_text,
  cosine_similarity,
  prepare_document_text,
  prepare_query_text,
)


def test_chunk_text_preserves_offsets_and_overlaps() -> None:
  text = ("Photosynthesis converts sunlight into chemical energy. " * 12).strip()
  chunks = chunk_text(text, chunk_size=220, overlap=40)

  assert len(chunks) > 1
  assert all(len(chunk) <= 220 for chunk, _, _ in chunks)
  assert all(text[start:end] == chunk for chunk, start, end in chunks)
  assert chunks[1][1] < chunks[0][2]


def test_chunk_text_handles_paragraphs_and_empty_input() -> None:
  text = "First paragraph about cells.\n\nSecond paragraph about energy."
  chunks = chunk_text(text, chunk_size=220, overlap=30)

  assert len(chunks) == 1
  assert "First paragraph" in chunks[0][0]
  assert "Second paragraph" in chunks[0][0]
  assert chunk_text("  ") == []


def test_chunk_text_rejects_invalid_parameters() -> None:
  with pytest.raises(ValueError):
    chunk_text("text", chunk_size=100, overlap=100)


def test_cosine_similarity_ranks_aligned_vectors() -> None:
  query = [1.0, 0.0, 0.0]
  assert math.isclose(cosine_similarity(query, [1.0, 0.0, 0.0]), 1.0)
  assert math.isclose(cosine_similarity(query, [0.0, 1.0, 0.0]), 0.0)
  assert cosine_similarity(query, [0.5, 0.5, 0.0]) > 0
  assert cosine_similarity(query, [1.0]) == 0


def test_gemini_embedding_prompts_follow_retrieval_format() -> None:
  assert prepare_query_text("How do plants grow?") == (
    "task: search result | query: How do plants grow?"
  )
  assert prepare_document_text("Chlorophyll captures light", "Biology.pdf") == (
    "title: Biology.pdf | text: Chlorophyll captures light"
  )
  assert prepare_document_text("Text without a title") == "title: none | text: Text without a title"


def test_gemini_client_returns_one_vector_per_content(monkeypatch: pytest.MonkeyPatch) -> None:
  settings = Settings(
    app_env="development",
    embedding_model="gemini-embedding-2",
    embedding_dimensions=768,
  )
  calls: dict = {}

  class FakeModels:
    def embed_content(self, *, model, contents, config):
      calls["model"] = model
      calls["contents"] = contents
      calls["dimensions"] = config.output_dimensionality
      return SimpleNamespace(
        embeddings=[
          SimpleNamespace(values=[0.25] * settings.embedding_dimensions),
          SimpleNamespace(values=[0.5] * settings.embedding_dimensions),
        ]
      )

  monkeypatch.setattr(rag_service, "get_settings", lambda: settings)
  monkeypatch.setattr(
    rag_service, "_get_gemini_client", lambda: SimpleNamespace(models=FakeModels())
  )
  vectors = rag_service._embed_texts(["document one", "document two"])

  assert calls["model"] == "gemini-embedding-2"
  assert len(calls["contents"]) == 2
  assert [content.parts[0].text for content in calls["contents"]] == [
    "document one",
    "document two",
  ]
  assert calls["dimensions"] == 768
  assert len(vectors) == 2
  assert all(len(vector) == 768 for vector in vectors)
