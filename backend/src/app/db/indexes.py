from beanie import init_beanie
from pymongo.asynchronous.database import AsyncDatabase

from app.models.notebook import Notebook
from app.models.refresh_token import RefreshToken
from app.models.source import Source
from app.models.source_chunk import SourceChunk
from app.models.user import User

DOCUMENT_MODELS = [User, RefreshToken, Notebook, Source, SourceChunk]


async def ensure_indexes(database: AsyncDatabase) -> None:
  """Initialize Beanie ODM and ensure application indexes."""
  await init_beanie(database=database, document_models=DOCUMENT_MODELS)
