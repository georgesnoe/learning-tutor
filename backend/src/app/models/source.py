from datetime import UTC, datetime
from typing import Literal

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import IndexModel

IndexingStatus = Literal["pending", "processing", "indexed", "failed", "skipped"]


class Source(Document):
  owner_id: PydanticObjectId
  notebook_id: PydanticObjectId
  title: str = Field(min_length=1, max_length=255)
  source_type: Literal["url", "file"]
  source_format: Literal["url", "pdf", "docx", "pptx", "xlsx", "txt", "png", "jpg"]
  status: Literal["ready", "stored"]
  original_url: str | None = None
  resolved_url: str | None = None
  filename: str | None = None
  mime_type: str
  file_size: int | None = Field(default=None, ge=0)
  blob_pathname: str | None = None
  blob_url: str | None = None
  extracted_text: str = ""
  indexing_status: IndexingStatus = "pending"
  indexing_error: str | None = None
  chunk_count: int = Field(default=0, ge=0)
  embedding_model: str | None = None
  embedding_dimensions: int | None = Field(default=None, gt=0)
  content_hash: str | None = None
  active_index_version: str | None = None
  indexed_at: datetime | None = None
  created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
  updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

  class Settings:
    name = "sources"
    indexes = [
      IndexModel(
        [("owner_id", 1), ("notebook_id", 1), ("created_at", -1)],
        name="ix_sources_owner_notebook_created",
      ),
      IndexModel([("notebook_id", 1)], name="ix_sources_notebook"),
    ]
