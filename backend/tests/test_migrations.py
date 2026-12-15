"""Tests for the initial Alembic migration creating notes and checklist_items."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from notizapp_backend.models.note import ChecklistItem, Note, NoteType

REPO_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"


def _make_alembic_config(db_url: str, monkeypatch: pytest.MonkeyPatch) -> Config:
    """Build an Alembic ``Config`` bound to ``db_url``.

    ``DATABASE_URL`` is monkeypatched as well because
    ``database/migrations/env.py`` overrides ``sqlalchemy.url`` whenever that
    environment variable is set, so a host or CI ``DATABASE_URL`` can never
    leak into the SQLite migration test.
    """
    monkeypatch.setenv("DATABASE_URL", db_url)
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(REPO_ROOT / "database" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_single_alembic_head(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The revision tree has exactly one head with no down revision."""
    cfg = _make_alembic_config("sqlite+pysqlite:///:memory:", monkeypatch)
    script = ScriptDirectory.from_config(cfg)
    assert script.get_heads() == ["0001_create_notes"]
    rev = script.get_revision("0001_create_notes")
    assert rev is not None
    assert rev.down_revision is None


def test_upgrade_downgrade_upgrade_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """upgrade -> downgrade -> upgrade applies and reverts the schema cleanly."""
    db_url = f"sqlite+pysqlite:///{tmp_path / 'migration_roundtrip.db'}"
    cfg = _make_alembic_config(db_url, monkeypatch)
    engine = sa.create_engine(db_url)
    try:
        command.upgrade(cfg, "head")

        inspector = sa.inspect(engine)
        tables = inspector.get_table_names()
        assert "notes" in tables
        assert "checklist_items" in tables

        # notes: columns, nullability, primary key, index, check constraint
        notes_columns = {col["name"]: col for col in inspector.get_columns("notes")}
        assert set(notes_columns) == {
            "id",
            "note_type",
            "title",
            "body",
            "created_at",
            "updated_at",
        }
        for name in ("id", "note_type", "title", "created_at", "updated_at"):
            assert notes_columns[name]["nullable"] is False
        assert notes_columns["body"]["nullable"] is True

        notes_pk = inspector.get_pk_constraint("notes")
        assert notes_pk["constrained_columns"] == ["id"]

        notes_indexes = {idx["name"]: idx for idx in inspector.get_indexes("notes")}
        assert "ix_notes_updated_at" in notes_indexes
        assert notes_indexes["ix_notes_updated_at"]["column_names"] == ["updated_at"]
        assert not notes_indexes["ix_notes_updated_at"]["unique"]

        notes_checks = {chk["name"]: chk for chk in inspector.get_check_constraints("notes")}
        assert "ck_notes_note_type" in notes_checks
        assert notes_checks["ck_notes_note_type"]["sqltext"] == "note_type IN ('text', 'checklist')"

        # checklist_items: columns, nullability, primary key, FK cascade, index, check
        ci_columns = {col["name"]: col for col in inspector.get_columns("checklist_items")}
        assert set(ci_columns) == {"id", "note_id", "text", "is_checked", "position"}
        for name in ("id", "note_id", "text", "is_checked", "position"):
            assert ci_columns[name]["nullable"] is False

        ci_pk = inspector.get_pk_constraint("checklist_items")
        assert ci_pk["constrained_columns"] == ["id"]

        ci_fks = inspector.get_foreign_keys("checklist_items")
        assert len(ci_fks) == 1
        assert ci_fks[0]["constrained_columns"] == ["note_id"]
        assert ci_fks[0]["referred_table"] == "notes"
        assert ci_fks[0]["referred_columns"] == ["id"]
        assert ci_fks[0]["options"].get("ondelete") == "CASCADE"

        ci_indexes = {idx["name"]: idx for idx in inspector.get_indexes("checklist_items")}
        assert "ix_checklist_items_note_id_position" in ci_indexes
        assert ci_indexes["ix_checklist_items_note_id_position"]["column_names"] == [
            "note_id",
            "position",
        ]
        assert not ci_indexes["ix_checklist_items_note_id_position"]["unique"]

        ci_checks = {chk["name"]: chk for chk in inspector.get_check_constraints("checklist_items")}
        assert "ck_checklist_items_position" in ci_checks
        assert ci_checks["ck_checklist_items_position"]["sqltext"] == "position >= 0"

        # downgrade drops both tables (indexes included) ...
        command.downgrade(cfg, "base")
        inspector = sa.inspect(engine)
        tables = inspector.get_table_names()
        assert "notes" not in tables
        assert "checklist_items" not in tables

        # ... and upgrade re-applies them cleanly.
        command.upgrade(cfg, "head")
        inspector = sa.inspect(engine)
        tables = inspector.get_table_names()
        assert "notes" in tables
        assert "checklist_items" in tables
    finally:
        engine.dispose()


def test_migrated_schema_defaults_constraints_and_cascade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Server defaults, CHECK constraints, ON DELETE CASCADE, and ORM compatibility."""
    db_url = f"sqlite+pysqlite:///{tmp_path / 'migration_schema.db'}"
    cfg = _make_alembic_config(db_url, monkeypatch)
    command.upgrade(cfg, "head")
    engine = sa.create_engine(db_url)
    try:
        with engine.connect() as conn:
            # SQLite only enforces foreign keys when the pragma is enabled.
            conn.execute(sa.text("PRAGMA foreign_keys = ON"))

            # Server default: title -> '', body -> NULL.
            now = datetime.now(UTC).isoformat()
            note_id = uuid4().hex
            conn.execute(
                sa.text(
                    "INSERT INTO notes (id, note_type, created_at, updated_at) "
                    "VALUES (:id, :note_type, :created_at, :updated_at)"
                ),
                {
                    "id": note_id,
                    "note_type": "text",
                    "created_at": now,
                    "updated_at": now,
                },
            )
            title, body = conn.execute(
                sa.text("SELECT title, body FROM notes WHERE id = :id"),
                {"id": note_id},
            ).one()
            assert title == ""
            assert body is None

            # Server default: is_checked -> false.
            item_id = uuid4().hex
            conn.execute(
                sa.text(
                    "INSERT INTO checklist_items (id, note_id, text, position) "
                    "VALUES (:id, :note_id, :text, :position)"
                ),
                {"id": item_id, "note_id": note_id, "text": "Milch", "position": 0},
            )
            (is_checked,) = conn.execute(
                sa.text("SELECT is_checked FROM checklist_items WHERE id = :id"),
                {"id": item_id},
            ).one()
            assert bool(is_checked) is False

            # CHECK constraint: note_type IN ('text', 'checklist').
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO notes (id, note_type, created_at, updated_at) "
                        "VALUES (:id, :note_type, :created_at, :updated_at)"
                    ),
                    {
                        "id": uuid4().hex,
                        "note_type": "invalid",
                        "created_at": now,
                        "updated_at": now,
                    },
                )

            # CHECK constraint: position >= 0.
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO checklist_items (id, note_id, text, position) "
                        "VALUES (:id, :note_id, :text, :position)"
                    ),
                    {"id": uuid4().hex, "note_id": note_id, "text": "x", "position": -1},
                )

            # ON DELETE CASCADE removes child rows with the parent note.
            conn.execute(sa.text("DELETE FROM notes WHERE id = :id"), {"id": note_id})
            remaining = conn.execute(sa.text("SELECT COUNT(*) FROM checklist_items")).scalar()
            assert remaining == 0

        # ORM compatibility: Note/ChecklistItem persist against the migrated schema.
        session_factory = sessionmaker(bind=engine, autoflush=False)
        with session_factory() as session:
            note = Note(
                note_type=NoteType.CHECKLIST,
                title="Einkauf",
                items=[ChecklistItem(text="Milch", position=0)],
            )
            session.add(note)
            session.commit()
            saved = session.execute(sa.select(Note)).scalars().one()
            assert saved.title == "Einkauf"
            assert saved.items[0].is_checked is False
    finally:
        engine.dispose()
