from datetime import UTC, datetime
from typing import Annotated

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.deps import get_current_user
from app.models.notebook import Notebook
from app.models.source import Source
from app.models.user import User
from app.schemas.notebook import (
  NotebookCreate,
  NotebookListResponse,
  NotebookResponse,
  NotebookUpdate,
)
from app.services.rag_service import delete_notebook_chunks
from app.services.source_service import delete_blob

router = APIRouter(prefix="/notebooks", tags=["notebooks"])


@router.post("", response_model=NotebookResponse, status_code=status.HTTP_201_CREATED)
async def create_notebook(
  payload: NotebookCreate,
  current_user: Annotated[User, Depends(get_current_user)],
) -> NotebookResponse:
  if current_user.id is None:
    raise HTTPException(status_code=401, detail="Invalid user")

  notebook = Notebook(owner_id=current_user.id, **payload.model_dump())
  await notebook.insert()
  return NotebookResponse.model_validate(notebook)


@router.get("", response_model=NotebookListResponse)
async def list_notebooks(
  current_user: Annotated[User, Depends(get_current_user)],
  limit: Annotated[int, Query(ge=1, le=100)] = 20,
  offset: Annotated[int, Query(ge=0)] = 0,
) -> NotebookListResponse:
  query = Notebook.find(Notebook.owner_id == current_user.id)
  total = await query.count()
  notebooks = (
    await query.sort(-Notebook.updated_at, -Notebook.id).skip(offset).limit(limit).to_list()
  )
  return NotebookListResponse(
    items=[NotebookResponse.model_validate(notebook) for notebook in notebooks],
    total=total,
    limit=limit,
    offset=offset,
  )


@router.get("/{notebook_id}", response_model=NotebookResponse)
async def get_notebook(
  notebook_id: PydanticObjectId,
  current_user: Annotated[User, Depends(get_current_user)],
) -> NotebookResponse:
  notebook = await Notebook.find_one(
    Notebook.id == notebook_id,
    Notebook.owner_id == current_user.id,
  )
  if notebook is None:
    raise HTTPException(status_code=404, detail="Notebook not found")
  return NotebookResponse.model_validate(notebook)


@router.patch("/{notebook_id}", response_model=NotebookResponse)
async def update_notebook(
  notebook_id: PydanticObjectId,
  payload: NotebookUpdate,
  current_user: Annotated[User, Depends(get_current_user)],
) -> NotebookResponse:
  changes = payload.model_dump(exclude_unset=True)
  if not changes:
    raise HTTPException(status_code=400, detail="No fields to update")

  notebook = await Notebook.find_one(
    Notebook.id == notebook_id,
    Notebook.owner_id == current_user.id,
  )
  if notebook is None:
    raise HTTPException(status_code=404, detail="Notebook not found")

  for field, value in changes.items():
    setattr(notebook, field, value)
  notebook.updated_at = datetime.now(UTC)
  await notebook.save()
  return NotebookResponse.model_validate(notebook)


@router.delete("/{notebook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_notebook(
  notebook_id: PydanticObjectId,
  current_user: Annotated[User, Depends(get_current_user)],
) -> Response:
  notebook = await Notebook.find_one(
    Notebook.id == notebook_id,
    Notebook.owner_id == current_user.id,
  )
  if notebook is None:
    raise HTTPException(status_code=404, detail="Notebook not found")

  sources = await Source.find(
    Source.owner_id == current_user.id,
    Source.notebook_id == notebook_id,
  ).to_list()
  for source in sources:
    await delete_blob(source.blob_pathname)
  await delete_notebook_chunks(notebook_id)
  if sources:
    await Source.find(
      Source.owner_id == current_user.id,
      Source.notebook_id == notebook_id,
    ).delete()
  await notebook.delete()
  return Response(status_code=status.HTTP_204_NO_CONTENT)
