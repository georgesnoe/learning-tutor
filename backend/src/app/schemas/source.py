from datetime import datetime
from typing import Literal

from beanie import PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class SourceURLCreate(BaseModel):
  url: HttpUrl
  title: str | None = Field(default=None, min_length=1, max_length=255)

  @field_validator("title")
  @classmethod
  def clean_title(cls, value: str | None) -> str | None:
    if value is None:
      return None
    value = value.strip()
    if not value:
      raise ValueError("Title must not be blank")
    return value


class SourceUpdate(BaseModel):
  title: str = Field(min_length=1, max_length=255)

  @field_validator("title")
  @classmethod
  def clean_title(cls, value: str) -> str:
    value = value.strip()
    if not value:
      raise ValueError("Title must not be blank")
    return value


class SourceResponse(BaseModel):
  model_config = ConfigDict(from_attributes=True)

  id: PydanticObjectId
  notebook_id: PydanticObjectId
  title: str
  source_type: Literal["url", "file"]
  source_format: Literal["url", "pdf", "docx", "pptx", "xlsx", "txt", "png", "jpg"]
  status: Literal["ready", "stored"]
  original_url: str | None
  resolved_url: str | None
  filename: str | None
  mime_type: str
  file_size: int | None
  text_length: int
  indexing_status: Literal["pending", "processing", "indexed", "failed", "skipped"]
  indexing_error: str | None
  chunk_count: int
  embedding_model: str | None
  embedding_dimensions: int | None
  indexed_at: datetime | None
  created_at: datetime
  updated_at: datetime


class SourceListResponse(BaseModel):
  items: list[SourceResponse]
  total: int
  limit: int
  offset: int
