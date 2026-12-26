from typing import Annotated

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.models.notebook import Notebook
from app.models.source import Source
from app.models.user import User
from app.schemas.rag import RetrievalRequest, RetrievalResponse, RetrievalResult
from app.services.rag_service import EmbeddingServiceError, retrieve_chunks

router = APIRouter(prefix="/notebooks/{notebook_id}/search", tags=["retrieval"])


@router.post("", response_model=RetrievalResponse)
async def search_notebook(
  notebook_id: PydanticObjectId,
  payload: RetrievalRequest,
  current_user: Annotated[User, Depends(get_current_user)],
) -> RetrievalResponse:
  notebook = await Notebook.find_one(
    Notebook.id == notebook_id,
    Notebook.owner_id == current_user.id,
  )
  if notebook is None:
    raise HTTPException(status_code=404, detail="Notebook not found")

  try:
    scored_chunks = await retrieve_chunks(
      owner_id=current_user.id,
      notebook_id=notebook_id,
      query=payload.query,
      limit=payload.limit,
      source_ids=payload.source_ids,
    )
  except EmbeddingServiceError as exc:
    raise HTTPException(
      status_code=503, detail="Embedding service temporarily unavailable"
    ) from exc
  source_ids = list({chunk.source_id for chunk, _ in scored_chunks})
  sources = (
    await Source.find(
      Source.owner_id == current_user.id,
      Source.notebook_id == notebook_id,
      {"_id": {"$in": source_ids}},
    ).to_list()
    if source_ids
    else []
  )
  sources_by_id = {source.id: source for source in sources}

  results = []
  for chunk, score in scored_chunks:
    source = sources_by_id.get(chunk.source_id)
    if source is None:
      continue
    results.append(
      RetrievalResult(
        source_id=source.id,
        source_title=source.title,
        source_format=source.source_format,
        original_url=source.original_url,
        filename=source.filename,
        chunk_id=chunk.id,
        chunk_index=chunk.chunk_index,
        text=chunk.text,
        score=round(score, 6),
        start_char=chunk.start_char,
        end_char=chunk.end_char,
      )
    )
  return RetrievalResponse(query=payload.query, results=results)
