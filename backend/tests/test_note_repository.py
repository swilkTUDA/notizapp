"""Tests for NoteRepository persistence operations."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from notizapp_backend.models.note import ChecklistItem, Note, NoteType
from notizapp_backend.repositories.note_repository import NoteRepository

T1 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
T2 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=UTC)
T3 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def test_list_notes_empty(db_session: Session) -> None:
    assert NoteRepository(db_session).list_notes() == []


def test_add_and_get_note_text(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    note = Note(note_type=NoteType.TEXT, title="Einkauf", body="Milch")
    returned = repo.add_note(note)
    assert returned.id is not None
    assert returned.created_at is not None
    assert returned.updated_at is not None

    fetched = repo.get_note(returned.id)
    assert fetched is not None
    assert fetched.id == returned.id
    assert fetched.title == "Einkauf"
    assert fetched.items == []


def test_get_note_returns_none_when_missing(db_session: Session) -> None:
    assert NoteRepository(db_session).get_note(uuid4()) is None


def test_list_notes_deterministic_ordering(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    n1 = Note(
        id=UUID("00000000-0000-0000-0000-000000000001"),
        note_type=NoteType.TEXT,
        title="n1",
        body=None,
        created_at=T1,
        updated_at=T3,
    )
    n2 = Note(
        id=UUID("00000000-0000-0000-0000-000000000002"),
        note_type=NoteType.TEXT,
        title="n2",
        body=None,
        created_at=T2,
        updated_at=T2,
    )
    n3 = Note(
        id=UUID("00000000-0000-0000-0000-000000000004"),
        note_type=NoteType.TEXT,
        title="n3",
        body=None,
        created_at=T1,
        updated_at=T2,
    )
    n4 = Note(
        id=UUID("00000000-0000-0000-0000-000000000003"),
        note_type=NoteType.TEXT,
        title="n4",
        body=None,
        created_at=T1,
        updated_at=T2,
    )
    for note in (n1, n2, n3, n4):
        db_session.add(note)
    expected_ids = [n1.id, n2.id, n3.id, n4.id]
    db_session.commit()
    db_session.expunge_all()

    listed = repo.list_notes()
    assert [n.id for n in listed] == expected_ids


def test_list_notes_and_get_note_eagerly_load_items(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    note = Note(
        id=uuid4(),
        note_type=NoteType.CHECKLIST,
        title="Todo",
        body=None,
        items=[
            ChecklistItem(id=uuid4(), text="C", position=2),
            ChecklistItem(id=uuid4(), text="A", position=0),
            ChecklistItem(id=uuid4(), text="B", position=1),
        ],
    )
    db_session.add(note)
    note_id = note.id
    db_session.commit()
    db_session.expunge_all()

    listed = repo.list_notes()
    db_session.expunge_all()
    assert len(listed) == 1
    assert [item.text for item in listed[0].items] == ["A", "B", "C"]

    fetched = repo.get_note(note_id)
    db_session.expunge_all()
    assert fetched is not None
    assert [item.text for item in fetched.items] == ["A", "B", "C"]


def test_get_item_found_missing_and_wrong_note(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    item_a = ChecklistItem(id=uuid4(), text="A", position=0)
    item_b = ChecklistItem(id=uuid4(), text="B", position=0)
    note_a = Note(
        id=uuid4(), note_type=NoteType.CHECKLIST, title="Note A", body=None, items=[item_a]
    )
    note_b = Note(
        id=uuid4(), note_type=NoteType.CHECKLIST, title="Note B", body=None, items=[item_b]
    )
    db_session.add_all([note_a, note_b])
    note_a_id = note_a.id
    item_a_id = item_a.id
    item_b_id = item_b.id
    db_session.commit()
    db_session.expunge_all()

    found = repo.get_item(note_a_id, item_a_id)
    assert found is not None
    assert found.id == item_a_id
    assert found.text == "A"

    assert repo.get_item(note_a_id, uuid4()) is None
    assert repo.get_item(uuid4(), item_a_id) is None
    assert repo.get_item(note_a_id, item_b_id) is None


def test_delete_note_cascades_checklist_items(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    item = ChecklistItem(text="Step", position=0)
    note = Note(note_type=NoteType.CHECKLIST, title="Todo", body=None, items=[item])
    db_session.add(note)
    db_session.commit()

    note_id = note.id
    item_id = item.id
    fetched = repo.get_note(note_id)
    assert fetched is not None
    repo.delete_note(fetched)
    repo.commit()

    assert repo.get_note(note_id) is None
    assert repo.get_item(note_id, item_id) is None


def test_flush_does_not_commit_and_commit_persists(db_session: Session, db_engine: Engine) -> None:
    repo = NoteRepository(db_session)

    note_uncommitted = Note(note_type=NoteType.TEXT, title="Draft", body=None)
    repo.add_note(note_uncommitted)
    note_uncommitted.title = "Updated"
    repo.flush()

    assert repo.get_note(note_uncommitted.id) is not None
    assert repo.get_note(note_uncommitted.id).title == "Updated"

    db_session.rollback()
    assert repo.get_note(note_uncommitted.id) is None

    note_committed = Note(note_type=NoteType.TEXT, title="Saved", body=None)
    repo.add_note(note_committed)
    repo.commit()

    other_session = sessionmaker(bind=db_engine, autoflush=False)()
    try:
        fetched = NoteRepository(other_session).get_note(note_committed.id)
        assert fetched is not None
        assert fetched.title == "Saved"
    finally:
        other_session.close()
