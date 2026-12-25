from datetime import UTC, datetime
from typing import Literal

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import IndexModel

SourceType = Literal["url", "file"]
SourceFormat = Literal["url", "pdf", "docx", "pptx", "xlsx", "txt", "png", "jpg"]
SourceStatus = Literal["ready", "stored"]


class Source(Document):
  owner_id: PydanticObjectId
  notebook_id: PydanticObjectId
  title: str = Field(min_length=1, max_length=255)
  source_type: SourceType
  source_format: SourceFormat
  status: SourceStatus
  original_url: str | None = None
  resolved_url: str | None = None
  filename: str | None = None
  mime_type: str
  file_size: int | None = Field(default=None, ge=0)
  blob_pathname: str | None = None
  blob_url: str | None = None
  extracted_text: str = ""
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
