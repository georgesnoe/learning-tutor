from datetime import UTC, datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import IndexModel


class Notebook(Document):
  owner_id: PydanticObjectId
  title: str = Field(min_length=1, max_length=120)
  description: str | None = Field(default=None, max_length=2000)
  created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
  updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

  class Settings:
    name = "notebooks"
    indexes = [
      IndexModel([("owner_id", 1), ("updated_at", -1)], name="ix_notebooks_owner_updated"),
    ]
