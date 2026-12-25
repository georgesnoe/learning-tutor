from datetime import datetime

from beanie import PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field, field_validator


class NotebookCreate(BaseModel):
  title: str = Field(min_length=1, max_length=120)
  description: str | None = Field(default=None, max_length=2000)

  @field_validator("title")
  @classmethod
  def validate_title(cls, value: str) -> str:
    value = value.strip()
    if not value:
      raise ValueError("Title must not be blank")
    return value


class NotebookUpdate(BaseModel):
  title: str | None = Field(default=None, min_length=1, max_length=120)
  description: str | None = Field(default=None, max_length=2000)

  @field_validator("title")
  @classmethod
  def validate_title(cls, value: str | None) -> str | None:
    if value is None:
      raise ValueError("Title must not be null")
    value = value.strip()
    if not value:
      raise ValueError("Title must not be blank")
    return value


class NotebookResponse(BaseModel):
  model_config = ConfigDict(from_attributes=True)

  id: PydanticObjectId
  title: str
  description: str | None
  created_at: datetime
  updated_at: datetime


class NotebookListResponse(BaseModel):
  items: list[NotebookResponse]
  total: int
  limit: int
  offset: int
