from beanie import init_beanie
from pymongo.asynchronous.database import AsyncDatabase

from app.models.refresh_token import RefreshToken
from app.models.user import User

DOCUMENT_MODELS = [User, RefreshToken]


async def ensure_indexes(database: AsyncDatabase) -> None:
  """Initialize Beanie ODM and ensure application indexes."""
  await init_beanie(database=database, document_models=DOCUMENT_MODELS)
