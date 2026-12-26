from datetime import UTC, datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import IndexModel


class SourceChunk(Document):
  owner_id: PydanticObjectId
  notebook_id: PydanticObjectId
  source_id: PydanticObjectId
  index_version: str
  chunk_index: int = Field(ge=0)
  text: str
  start_char: int = Field(ge=0)
  end_char: int = Field(ge=0)
  embedding: list[float]
  embedding_model: str
  embedding_dimensions: int = Field(gt=0)
  created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

  class Settings:
    name = "source_chunks"
    indexes = [
      IndexModel(
        [("owner_id", 1), ("notebook_id", 1), ("source_id", 1), ("index_version", 1)],
        name="ix_chunks_owner_notebook_source_version",
      ),
      IndexModel(
        [("notebook_id", 1), ("source_id", 1), ("chunk_index", 1)],
        name="ix_chunks_notebook_source_order",
      ),
    ]
