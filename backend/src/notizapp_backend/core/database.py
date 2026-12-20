"""SQLAlchemy 2.0 declarative base, engine and session dependency."""

from collections.abc import Generator
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from notizapp_backend.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all ORM models."""


# SQL parameter values (note titles and note texts) must never reach the logs, so every
# engine is created with hide_parameters=True.
_ENGINE_KWARGS: dict[str, Any] = {"hide_parameters": True}


@lru_cache
def get_engine(database_url: str) -> Engine:
    """Create and cache an engine; in-memory SQLite shares one connection.

    Every engine is created with ``hide_parameters=True`` so bound parameter values
    (note titles and note texts) are not rendered into database error messages, which
    are written to the log on unhandled errors.
    """
    if database_url.startswith("sqlite") and ":memory:" in database_url:
        return create_engine(
            database_url,
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
            **_ENGINE_KWARGS,
        )
    return create_engine(database_url, pool_pre_ping=True, **_ENGINE_KWARGS)


def get_db() -> Generator[Session]:
    """FastAPI dependency yielding a session bound to the configured database."""
    factory = sessionmaker(bind=get_engine(get_settings().database_url), autoflush=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
