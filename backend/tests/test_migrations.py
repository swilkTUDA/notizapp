"""Tests for the Alembic migrations creating notes, checklist_items, labels, and note_labels."""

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

REV_0001 = "0001_create_notes"
REV_0002 = "0002_add_note_color_and_labels"
REV_0003 = "0003_expand_note_colors"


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


ALL_NOTE_COLORS = ("default", "yellow", "green", "blue", "pink", "orange", "purple", "teal")
NEW_NOTE_COLORS = ("orange", "purple", "teal")


def _insert_note(conn: sa.Connection, color: str) -> str:
    note_id = uuid4().hex
    now = datetime.now(UTC).isoformat()
    conn.execute(
        sa.text(
            "INSERT INTO notes (id, note_type, title, body, color, created_at, updated_at) "
            "VALUES (:id, 'text', :title, NULL, :color, :now, :now)"
        ),
        {"id": note_id, "title": f"Notiz {color}", "color": color, "now": now},
    )
    return note_id


def test_single_alembic_head(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The revision tree has one head chained from the initial revision."""
    cfg = _make_alembic_config("sqlite+pysqlite:///:memory:", monkeypatch)
    script = ScriptDirectory.from_config(cfg)
    assert script.get_heads() == [REV_0003]

    rev_0001 = script.get_revision(REV_0001)
    assert rev_0001 is not None
    assert rev_0001.down_revision is None

    rev_0002 = script.get_revision(REV_0002)
    assert rev_0002 is not None
    assert rev_0002.down_revision == REV_0001

    rev_0003 = script.get_revision(REV_0003)
    assert rev_0003 is not None
    assert rev_0003.down_revision == REV_0002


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
        assert "labels" in tables
        assert "note_labels" in tables

        # notes: columns, nullability, primary key, index, check constraints
        notes_columns = {col["name"]: col for col in inspector.get_columns("notes")}
        assert set(notes_columns) == {
            "id",
            "note_type",
            "title",
            "body",
            "color",
            "created_at",
            "updated_at",
        }
        for name in ("id", "note_type", "title", "color", "created_at", "updated_at"):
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
        assert "ck_notes_color" in notes_checks
        assert notes_checks["ck_notes_color"]["sqltext"] == (
            "color IN ('default', 'yellow', 'green', 'blue', 'pink', 'orange', 'purple', 'teal')"
        )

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

        # labels: columns, nullability, primary key, check constraint, unique constraint
        labels_columns = {col["name"]: col for col in inspector.get_columns("labels")}
        assert set(labels_columns) == {"id", "name", "normalized_name", "created_at"}
        for name in ("id", "name", "normalized_name", "created_at"):
            assert labels_columns[name]["nullable"] is False

        labels_pk = inspector.get_pk_constraint("labels")
        assert labels_pk["constrained_columns"] == ["id"]

        labels_checks = {chk["name"]: chk for chk in inspector.get_check_constraints("labels")}
        assert "ck_labels_name_not_empty" in labels_checks

        labels_uniques = inspector.get_unique_constraints("labels")
        assert any(unique["column_names"] == ["normalized_name"] for unique in labels_uniques), (
            labels_uniques
        )

        # note_labels: columns, composite primary key, cascade FKs, label index
        nl_columns = {col["name"]: col for col in inspector.get_columns("note_labels")}
        assert set(nl_columns) == {"note_id", "label_id"}
        for name in ("note_id", "label_id"):
            assert nl_columns[name]["nullable"] is False

        nl_pk = inspector.get_pk_constraint("note_labels")
        assert nl_pk["constrained_columns"] == ["note_id", "label_id"]

        nl_fks = {
            (
                fk["constrained_columns"][0],
                fk["referred_table"],
                fk["referred_columns"][0],
                fk["options"].get("ondelete"),
            )
            for fk in inspector.get_foreign_keys("note_labels")
        }
        assert nl_fks == {
            ("note_id", "notes", "id", "CASCADE"),
            ("label_id", "labels", "id", "CASCADE"),
        }

        nl_indexes = {idx["name"]: idx for idx in inspector.get_indexes("note_labels")}
        assert "ix_note_labels_label_id" in nl_indexes
        assert nl_indexes["ix_note_labels_label_id"]["column_names"] == ["label_id"]
        assert not nl_indexes["ix_note_labels_label_id"]["unique"]

        # stepwise downgrade to 0001 drops the 0002 objects only ...
        command.downgrade(cfg, REV_0001)
        inspector = sa.inspect(engine)
        tables = inspector.get_table_names()
        assert "labels" not in tables
        assert "note_labels" not in tables
        assert "notes" in tables
        assert "checklist_items" in tables

        notes_columns = {col["name"]: col for col in inspector.get_columns("notes")}
        assert "color" not in notes_columns
        notes_checks = {chk["name"] for chk in inspector.get_check_constraints("notes")}
        assert "ck_notes_color" not in notes_checks
        assert "ck_notes_note_type" in notes_checks
        notes_indexes = {idx["name"] for idx in inspector.get_indexes("notes")}
        assert "ix_notes_updated_at" in notes_indexes

        # ... and the full downgrade to base drops every table (indexes included) ...
        command.downgrade(cfg, "base")
        inspector = sa.inspect(engine)
        tables = inspector.get_table_names()
        for table in ("notes", "checklist_items", "labels", "note_labels"):
            assert table not in tables

        # ... and upgrade re-applies them cleanly.
        command.upgrade(cfg, "head")
        inspector = sa.inspect(engine)
        tables = inspector.get_table_names()
        for table in ("notes", "checklist_items", "labels", "note_labels"):
            assert table in tables
        nl_indexes = {idx["name"] for idx in inspector.get_indexes("note_labels")}
        assert "ix_note_labels_label_id" in nl_indexes
    finally:
        engine.dispose()


def test_upgrade_0001_to_0002_defaults_existing_notes_color(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Notes created at 0001 receive color 'default' when upgrading to 0002."""
    db_url = f"sqlite+pysqlite:///{tmp_path / 'migration_backfill.db'}"
    cfg = _make_alembic_config(db_url, monkeypatch)
    engine = sa.create_engine(db_url)
    try:
        command.upgrade(cfg, REV_0001)
        with engine.begin() as conn:
            now = datetime.now(UTC).isoformat()
            note_id = uuid4().hex
            item_id = uuid4().hex
            conn.execute(
                sa.text(
                    "INSERT INTO notes (id, note_type, title, body, created_at, updated_at) "
                    "VALUES (:id, :note_type, :title, :body, :created_at, :updated_at)"
                ),
                {
                    "id": note_id,
                    "note_type": "checklist",
                    "title": "Einkauf",
                    "body": None,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            conn.execute(
                sa.text(
                    "INSERT INTO checklist_items (id, note_id, text, is_checked, position) "
                    "VALUES (:id, :note_id, :text, :is_checked, :position)"
                ),
                {
                    "id": item_id,
                    "note_id": note_id,
                    "text": "Milch",
                    "is_checked": False,
                    "position": 0,
                },
            )

        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            title, body, color = conn.execute(
                sa.text("SELECT title, body, color FROM notes WHERE id = :id"),
                {"id": note_id},
            ).one()
            assert title == "Einkauf"
            assert body is None
            assert color == "default"
            (item_text,) = conn.execute(
                sa.text("SELECT text FROM checklist_items WHERE id = :id"),
                {"id": item_id},
            ).one()
            assert item_text == "Milch"

        command.downgrade(cfg, REV_0001)
        with engine.connect() as conn:
            title, body = conn.execute(
                sa.text("SELECT title, body FROM notes WHERE id = :id"),
                {"id": note_id},
            ).one()
            assert title == "Einkauf"
            assert body is None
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

            # Server default: title -> '', body -> NULL, color -> 'default'.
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
            title, body, color = conn.execute(
                sa.text("SELECT title, body, color FROM notes WHERE id = :id"),
                {"id": note_id},
            ).one()
            assert title == ""
            assert body is None
            assert color == "default"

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

            # CHECK constraint: color IN ('default', 'yellow', 'green', 'blue', 'pink').
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO notes (id, note_type, color, created_at, updated_at) "
                        "VALUES (:id, :note_type, :color, :created_at, :updated_at)"
                    ),
                    {
                        "id": uuid4().hex,
                        "note_type": "text",
                        "color": "invalid_color",
                        "created_at": now,
                        "updated_at": now,
                    },
                )
            yellow_note_id = uuid4().hex
            conn.execute(
                sa.text(
                    "INSERT INTO notes (id, note_type, color, created_at, updated_at) "
                    "VALUES (:id, :note_type, :color, :created_at, :updated_at)"
                ),
                {
                    "id": yellow_note_id,
                    "note_type": "text",
                    "color": "yellow",
                    "created_at": now,
                    "updated_at": now,
                },
            )
            (yellow_color,) = conn.execute(
                sa.text("SELECT color FROM notes WHERE id = :id"),
                {"id": yellow_note_id},
            ).one()
            assert yellow_color == "yellow"

            # CHECK constraint: length(trim(name)) > 0 on labels.
            for invalid_name in ("", "   "):
                with pytest.raises(IntegrityError):
                    conn.execute(
                        sa.text(
                            "INSERT INTO labels (id, name, normalized_name, created_at) "
                            "VALUES (:id, :name, :normalized_name, :created_at)"
                        ),
                        {
                            "id": uuid4().hex,
                            "name": invalid_name,
                            "normalized_name": invalid_name.strip(),
                            "created_at": now,
                        },
                    )

            # UNIQUE constraint on labels.normalized_name.
            conn.execute(
                sa.text(
                    "INSERT INTO labels (id, name, normalized_name, created_at) "
                    "VALUES (:id, :name, :normalized_name, :created_at)"
                ),
                {
                    "id": uuid4().hex,
                    "name": "Einkauf",
                    "normalized_name": "einkauf",
                    "created_at": now,
                },
            )
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO labels (id, name, normalized_name, created_at) "
                        "VALUES (:id, :name, :normalized_name, :created_at)"
                    ),
                    {
                        "id": uuid4().hex,
                        "name": "EINKAUf",
                        "normalized_name": "einkauf",
                        "created_at": now,
                    },
                )

            # note_labels ON DELETE CASCADE in both directions.
            note_1_id = uuid4().hex
            note_2_id = uuid4().hex
            label_1_id = uuid4().hex
            label_2_id = uuid4().hex
            for inserted_note_id in (note_1_id, note_2_id):
                conn.execute(
                    sa.text(
                        "INSERT INTO notes (id, note_type, created_at, updated_at) "
                        "VALUES (:id, :note_type, :created_at, :updated_at)"
                    ),
                    {
                        "id": inserted_note_id,
                        "note_type": "text",
                        "created_at": now,
                        "updated_at": now,
                    },
                )
            for label_id_, label_name in ((label_1_id, "Arbeit"), (label_2_id, "Privat")):
                conn.execute(
                    sa.text(
                        "INSERT INTO labels (id, name, normalized_name, created_at) "
                        "VALUES (:id, :name, :normalized_name, :created_at)"
                    ),
                    {
                        "id": label_id_,
                        "name": label_name,
                        "normalized_name": label_name.lower(),
                        "created_at": now,
                    },
                )
            conn.execute(
                sa.text("INSERT INTO note_labels (note_id, label_id) VALUES (:note_id, :label_id)"),
                {"note_id": note_1_id, "label_id": label_1_id},
            )
            conn.execute(
                sa.text("INSERT INTO note_labels (note_id, label_id) VALUES (:note_id, :label_id)"),
                {"note_id": note_2_id, "label_id": label_2_id},
            )

            # Deleting a note removes its label links but keeps the labels.
            conn.execute(sa.text("DELETE FROM notes WHERE id = :id"), {"id": note_1_id})
            remaining_links = conn.execute(
                sa.text("SELECT note_id, label_id FROM note_labels")
            ).all()
            assert [(row.note_id, row.label_id) for row in remaining_links] == [
                (note_2_id, label_2_id)
            ]
            (remaining_label,) = conn.execute(
                sa.text("SELECT COUNT(*) FROM labels WHERE id = :id"),
                {"id": label_1_id},
            ).one()
            assert remaining_label == 1

            # Deleting a label removes its note links but keeps the notes.
            conn.execute(sa.text("DELETE FROM labels WHERE id = :id"), {"id": label_2_id})
            remaining_links = conn.execute(
                sa.text("SELECT note_id, label_id FROM note_labels")
            ).all()
            assert list(remaining_links) == []
            (remaining_note,) = conn.execute(
                sa.text("SELECT COUNT(*) FROM notes WHERE id = :id"),
                {"id": note_2_id},
            ).one()
            assert remaining_note == 1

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


def test_0003_upgrade_accepts_all_note_colors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Upgrading to head allows all 8 NoteColor values and rejects unknown colors."""
    db_url = f"sqlite+pysqlite:///{tmp_path / 'colors_upgrade.db'}"
    cfg = _make_alembic_config(db_url, monkeypatch)
    engine = sa.create_engine(db_url)
    try:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            for color in ALL_NOTE_COLORS:
                _insert_note(conn, color)
        with engine.connect() as conn:
            colors = sorted(row[0] for row in conn.execute(sa.text("SELECT color FROM notes")))
        assert colors == sorted(ALL_NOTE_COLORS)

        with pytest.raises(IntegrityError), engine.begin() as conn:
            _insert_note(conn, "magenta")
    finally:
        engine.dispose()


def test_0003_downgrade_remaps_new_colors_and_reupgrades(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Downgrading to 0002 remaps new colors to 'default'; re-upgrading restores them."""
    db_url = f"sqlite+pysqlite:///{tmp_path / 'colors_roundtrip.db'}"
    cfg = _make_alembic_config(db_url, monkeypatch)
    engine = sa.create_engine(db_url)
    try:
        command.upgrade(cfg, "head")
        with engine.begin() as conn:
            note_ids = {color: _insert_note(conn, color) for color in ("yellow", *NEW_NOTE_COLORS)}

        engine.dispose()
        command.downgrade(cfg, REV_0002)

        with engine.connect() as conn:
            rows = {row[0]: row[1] for row in conn.execute(sa.text("SELECT id, color FROM notes"))}
        assert len(rows) == 4
        assert rows[note_ids["yellow"]] == "yellow"
        for color in NEW_NOTE_COLORS:
            assert rows[note_ids[color]] == "default"

        notes_checks = {
            chk["name"]: chk for chk in sa.inspect(engine).get_check_constraints("notes")
        }
        assert notes_checks["ck_notes_color"]["sqltext"] == (
            "color IN ('default', 'yellow', 'green', 'blue', 'pink')"
        )

        with pytest.raises(IntegrityError), engine.begin() as conn:
            _insert_note(conn, "orange")

        engine.dispose()
        command.upgrade(cfg, "head")

        with engine.begin() as conn:
            _insert_note(conn, "teal")
        notes_checks = {
            chk["name"]: chk for chk in sa.inspect(engine).get_check_constraints("notes")
        }
        assert notes_checks["ck_notes_color"]["sqltext"] == (
            "color IN ('default', 'yellow', 'green', 'blue', 'pink', 'orange', 'purple', 'teal')"
        )
    finally:
        engine.dispose()
