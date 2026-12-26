from beanie import PydanticObjectId
from pydantic import BaseModel, Field


class RetrievalRequest(BaseModel):
  query: str = Field(min_length=2, max_length=2000)
  limit: int = Field(default=8, ge=1, le=20)
  source_ids: list[PydanticObjectId] | None = Field(default=None, max_length=50)


class RetrievalResult(BaseModel):
  source_id: PydanticObjectId
  source_title: str
  source_format: str
  original_url: str | None
  filename: str | None
  chunk_id: PydanticObjectId
  chunk_index: int
  text: str
  score: float
  start_char: int
  end_char: int


class RetrievalResponse(BaseModel):
  query: str
  results: list[RetrievalResult]
