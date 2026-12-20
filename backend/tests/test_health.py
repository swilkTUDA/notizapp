import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, StatementError

from notizapp_backend.core import database
from notizapp_backend.core.database import get_engine


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_ready(client: TestClient) -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


SECRET_MARKER = "SECRET-MARKER"

_DDL = "CREATE TABLE secret_notes (id INTEGER PRIMARY KEY, body TEXT NOT NULL UNIQUE)"
_INSERT = "INSERT INTO secret_notes (id, body) VALUES (:id, :body)"


def _error_text(exc: BaseException) -> str:
    """Render the whole exception chain the way a logger traceback would."""
    parts: list[str] = []
    current: BaseException | None = exc
    while current is not None:
        parts.append(str(current))
        parts.append(repr(current))
        current = current.__cause__ or current.__context__
    return "\n".join(parts)


def test_sqlite_engine_hides_parameters() -> None:
    unique_url = f"sqlite+pysqlite:///notizapp-{uuid.uuid4().hex}.db"
    assert get_engine(unique_url).hide_parameters is True


def test_in_memory_sqlite_engine_hides_parameters() -> None:
    assert get_engine("sqlite+pysqlite:///:memory:").hide_parameters is True


def test_engine_for_postgres_url_hides_parameters(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_create_engine(url: object, *args: object, **kwargs: object) -> object:
        captured["url"] = url
        captured["args"] = args
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(database, "create_engine", fake_create_engine)
    database_url = f"postgresql://notizapp:secret@127.0.0.1:5432/notizapp_{uuid.uuid4().hex}"
    get_engine(database_url)
    assert captured["url"] == database_url
    assert captured["args"] == ()
    assert captured["hide_parameters"] is True
    assert captured["pool_pre_ping"] is True


def test_database_error_omits_sql_parameter_values() -> None:
    engine = get_engine(f"sqlite+pysqlite:///notizapp-{uuid.uuid4().hex}.db")
    with engine.begin() as connection:
        connection.execute(text(_DDL))

    with pytest.raises(IntegrityError) as excinfo, engine.begin() as connection:
        connection.execute(text(_INSERT), {"id": 1, "body": SECRET_MARKER})
        connection.execute(text(_INSERT), {"id": 2, "body": SECRET_MARKER})

    assert SECRET_MARKER not in _error_text(excinfo.value)


def test_sql_parameters_are_visible_without_the_engine_flag() -> None:
    engine = create_engine(f"sqlite+pysqlite:///notizapp-{uuid.uuid4().hex}.db")
    try:
        with engine.begin() as connection:
            connection.execute(text(_DDL))
        with pytest.raises(StatementError) as excinfo, engine.begin() as connection:
            connection.execute(text(_INSERT), {"id": 1, "body": SECRET_MARKER})
            connection.execute(text(_INSERT), {"id": 2, "body": SECRET_MARKER})
        assert SECRET_MARKER in _error_text(excinfo.value)
    finally:
        engine.dispose()
