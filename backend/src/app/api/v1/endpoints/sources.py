from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import quote, urlsplit

from beanie import PydanticObjectId
from fastapi import (
  APIRouter,
  BackgroundTasks,
  Depends,
  File,
  HTTPException,
  Query,
  Response,
  UploadFile,
  status,
)

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.models.notebook import Notebook
from app.models.source import Source
from app.models.user import User
from app.schemas.source import SourceListResponse, SourceResponse, SourceUpdate, SourceURLCreate
from app.services.rag_service import delete_source_chunks, ingest_source
from app.services.source_service import (
  create_file_source,
  delete_blob,
  download_from_blob,
  fetch_url_text,
)

router = APIRouter(prefix="/notebooks/{notebook_id}/sources", tags=["sources"])


def _source_response(source: Source) -> SourceResponse:
  return SourceResponse(
    id=source.id,
    notebook_id=source.notebook_id,
    title=source.title,
    source_type=source.source_type,
    source_format=source.source_format,
    status=source.status,
    original_url=source.original_url,
    resolved_url=source.resolved_url,
    filename=source.filename,
    mime_type=source.mime_type,
    file_size=source.file_size,
    text_length=len(source.extracted_text),
    indexing_status=source.indexing_status,
    indexing_error=source.indexing_error,
    chunk_count=source.chunk_count,
    embedding_model=source.embedding_model,
    embedding_dimensions=source.embedding_dimensions,
    indexed_at=source.indexed_at,
    created_at=source.created_at,
    updated_at=source.updated_at,
  )


async def _get_owned_notebook(notebook_id: PydanticObjectId, user: User) -> Notebook:
  notebook = await Notebook.find_one(
    Notebook.id == notebook_id,
    Notebook.owner_id == user.id,
  )
  if notebook is None:
    raise HTTPException(status_code=404, detail="Notebook not found")
  return notebook


async def _get_owned_source(
  notebook_id: PydanticObjectId, source_id: PydanticObjectId, user: User
) -> Source:
  source = await Source.find_one(
    Source.id == source_id,
    Source.notebook_id == notebook_id,
    Source.owner_id == user.id,
  )
  if source is None:
    raise HTTPException(status_code=404, detail="Source not found")
  return source


@router.post("", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def upload_source(
  notebook_id: PydanticObjectId,
  background_tasks: BackgroundTasks,
  current_user: Annotated[User, Depends(get_current_user)],
  file: Annotated[UploadFile, File()],
) -> SourceResponse:
  notebook = await _get_owned_notebook(notebook_id, current_user)
  settings = get_settings()
  source = await create_file_source(
    owner_id=current_user.id,
    notebook_id=notebook_id,
    upload=file,
    max_bytes=settings.max_source_upload_size_mb * 1024 * 1024,
  )
  notebook.updated_at = datetime.now(UTC)
  await notebook.save()
  if source.indexing_status == "pending":
    background_tasks.add_task(ingest_source, str(source.id))
  return _source_response(source)


@router.post("/url", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def add_url_source(
  notebook_id: PydanticObjectId,
  background_tasks: BackgroundTasks,
  payload: SourceURLCreate,
  current_user: Annotated[User, Depends(get_current_user)],
) -> SourceResponse:
  notebook = await _get_owned_notebook(notebook_id, current_user)
  original_url = str(payload.url)
  extracted_text, resolved_url, page_title, mime_type = await fetch_url_text(original_url)
  title = payload.title or page_title.strip() or urlsplit(original_url).hostname or original_url
  source = Source(
    owner_id=current_user.id,
    notebook_id=notebook_id,
    title=title[:255],
    source_type="url",
    source_format="url",
    status="ready",
    original_url=original_url,
    resolved_url=resolved_url,
    mime_type=mime_type,
    extracted_text=extracted_text,
  )
  await source.insert()
  notebook.updated_at = datetime.now(UTC)
  await notebook.save()
  background_tasks.add_task(ingest_source, str(source.id))
  return _source_response(source)


@router.get("", response_model=SourceListResponse)
async def list_sources(
  notebook_id: PydanticObjectId,
  current_user: Annotated[User, Depends(get_current_user)],
  limit: Annotated[int, Query(ge=1, le=100)] = 20,
  offset: Annotated[int, Query(ge=0)] = 0,
) -> SourceListResponse:
  await _get_owned_notebook(notebook_id, current_user)
  query = Source.find(
    Source.owner_id == current_user.id,
    Source.notebook_id == notebook_id,
  )
  total = await query.count()
  sources = await query.sort(-Source.created_at, -Source.id).skip(offset).limit(limit).to_list()
  return SourceListResponse(
    items=[_source_response(source) for source in sources],
    total=total,
    limit=limit,
    offset=offset,
  )


@router.get("/{source_id}", response_model=SourceResponse)
async def get_source(
  notebook_id: PydanticObjectId,
  source_id: PydanticObjectId,
  current_user: Annotated[User, Depends(get_current_user)],
) -> SourceResponse:
  await _get_owned_notebook(notebook_id, current_user)
  source = await _get_owned_source(notebook_id, source_id, current_user)
  return _source_response(source)


@router.patch("/{source_id}", response_model=SourceResponse)
async def update_source(
  notebook_id: PydanticObjectId,
  source_id: PydanticObjectId,
  payload: SourceUpdate,
  current_user: Annotated[User, Depends(get_current_user)],
) -> SourceResponse:
  notebook = await _get_owned_notebook(notebook_id, current_user)
  source = await _get_owned_source(notebook_id, source_id, current_user)
  source.title = payload.title
  source.updated_at = datetime.now(UTC)
  await source.save()
  notebook.updated_at = source.updated_at
  await notebook.save()
  return _source_response(source)


@router.get("/{source_id}/file")
async def download_source_file(
  notebook_id: PydanticObjectId,
  source_id: PydanticObjectId,
  current_user: Annotated[User, Depends(get_current_user)],
) -> Response:
  await _get_owned_notebook(notebook_id, current_user)
  source = await _get_owned_source(notebook_id, source_id, current_user)
  if not source.blob_pathname or not source.filename:
    raise HTTPException(status_code=404, detail="Source file not found")
  content = await download_from_blob(source.blob_pathname)
  filename = quote(source.filename, safe="")
  return Response(
    content=content,
    media_type=source.mime_type,
    headers={
      "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
      "X-Content-Type-Options": "nosniff",
      "Cache-Control": "private, no-store",
    },
  )


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
  notebook_id: PydanticObjectId,
  source_id: PydanticObjectId,
  current_user: Annotated[User, Depends(get_current_user)],
) -> Response:
  notebook = await _get_owned_notebook(notebook_id, current_user)
  source = await _get_owned_source(notebook_id, source_id, current_user)
  await delete_blob(source.blob_pathname)
  await delete_source_chunks(source.id)
  await source.delete()
  notebook.updated_at = datetime.now(UTC)
  await notebook.save()
  return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
  "/{source_id}/ingest", response_model=SourceResponse, status_code=status.HTTP_202_ACCEPTED
)
async def reingest_source(
  notebook_id: PydanticObjectId,
  source_id: PydanticObjectId,
  background_tasks: BackgroundTasks,
  current_user: Annotated[User, Depends(get_current_user)],
) -> SourceResponse:
  await _get_owned_notebook(notebook_id, current_user)
  source = await _get_owned_source(notebook_id, source_id, current_user)
  if not source.extracted_text.strip():
    raise HTTPException(status_code=422, detail="Source has no extracted text to index")
  if source.indexing_status == "processing":
    raise HTTPException(status_code=409, detail="Source ingestion is already running")
  source.indexing_status = "pending"
  source.indexing_error = None
  await source.save()
  background_tasks.add_task(ingest_source, str(source.id))
  return _source_response(source)
