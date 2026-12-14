"""SQLAlchemy 2.0 declarative base, engine and session dependency."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from notizapp_backend.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all ORM models."""


@lru_cache
def get_engine(database_url: str) -> Engine:
    """Create and cache an engine; in-memory SQLite shares one connection."""
    if database_url.startswith("sqlite") and ":memory:" in database_url:
        return create_engine(
            database_url, connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    return create_engine(database_url, pool_pre_ping=True)


def get_db() -> Generator[Session]:
    """FastAPI dependency yielding a session bound to the configured database."""
    factory = sessionmaker(bind=get_engine(get_settings().database_url), autoflush=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
