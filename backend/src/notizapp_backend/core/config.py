"""Application settings loaded from `NOTIZAPP_*` environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for the backend."""

    model_config = SettingsConfigDict(env_prefix="NOTIZAPP_", extra="ignore")

    app_name: str = "Notizapp API"
    database_url: str = "sqlite+pysqlite:///:memory:"


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
