from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
  model_config = SettingsConfigDict(
    env_file=REPOSITORY_ROOT / ".env",
    env_file_encoding="utf-8",
    extra="ignore",
    case_sensitive=False,
  )

  app_name: str = "Learning Tutor"
  app_env: str = "development"
  mongodb_uri: str | None = None
  mongodb_database: str = "learning_tutor"

  jwt_secret_key: str = "change-me-in-production-use-a-long-random-secret"
  jwt_algorithm: str = "HS256"
  access_token_expire_minutes: int = 15
  refresh_token_expire_days: int = 14

  refresh_cookie_name: str = "refresh_token"
  refresh_cookie_path: str = "/api/v1/auth"
  refresh_cookie_secure: bool = False
  refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
  refresh_cookie_domain: str | None = None

  blob_read_write_token: str | None = None
  max_source_upload_size_mb: int = Field(default=20, ge=1, le=100)

  gemini_api_key: SecretStr | None = None
  embedding_model: str = "gemini-embedding-2"
  embedding_dimensions: int = Field(default=768, ge=128, le=3072)
  embedding_batch_size: int = Field(default=32, ge=1, le=100)
  rag_chunk_size: int = Field(default=1200, ge=200, le=4000)
  rag_chunk_overlap: int = Field(default=200, ge=0, le=1000)


@lru_cache
def get_settings() -> Settings:
  return Settings()
