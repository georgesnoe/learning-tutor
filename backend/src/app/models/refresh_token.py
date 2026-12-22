from datetime import UTC, datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import IndexModel


class RefreshToken(Document):
  user_id: PydanticObjectId
  family_id: str
  token_hash: str
  expires_at: datetime
  created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
  revoked_at: datetime | None = None
  replaced_by_hash: str | None = None
  user_agent: str | None = None
  ip_address: str | None = None

  class Settings:
    name = "refresh_tokens"
    indexes = [
      IndexModel([("token_hash", 1)], unique=True, name="uq_refresh_tokens_hash"),
      IndexModel([("user_id", 1)], name="ix_refresh_tokens_user_id"),
      IndexModel([("family_id", 1)], name="ix_refresh_tokens_family_id"),
      IndexModel(
        [("expires_at", 1)],
        expireAfterSeconds=0,
        name="ttl_refresh_tokens_expires_at",
      ),
    ]
