from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Learning Tutor"
    app_env: str = "development"
    mongodb_uri: str | None = None
    mongodb_database: str = "learning_tutor"


@lru_cache
def get_settings() -> Settings:
    return Settings()
