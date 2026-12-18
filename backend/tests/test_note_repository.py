"""Tests for NoteRepository persistence operations."""

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from notizapp_backend.models.label import Label, note_labels
from notizapp_backend.models.note import ChecklistItem, Note, NoteColor, NoteType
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
    for note in (n4, n3, n2, n1):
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


def test_note_items_ordered_by_position_and_id_tiebreaker(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    id_pos0 = UUID("00000000-0000-0000-0000-000000000030")
    id_pos1_low = UUID("00000000-0000-0000-0000-000000000010")
    id_pos1_high = UUID("00000000-0000-0000-0000-000000000020")
    note = Note(
        id=uuid4(),
        note_type=NoteType.CHECKLIST,
        title="Ordered",
        body=None,
        items=[
            ChecklistItem(id=id_pos1_high, text="Tie-High", position=1),
            ChecklistItem(id=id_pos0, text="First", position=0),
            ChecklistItem(id=id_pos1_low, text="Tie-Low", position=1),
        ],
    )
    db_session.add(note)
    note_id = note.id
    db_session.commit()
    db_session.expunge_all()
    expected_item_ids = [id_pos0, id_pos1_low, id_pos1_high]

    fetched = repo.get_note(note_id)
    db_session.expunge_all()
    assert fetched is not None
    assert [item.id for item in fetched.items] == expected_item_ids
    assert [item.text for item in fetched.items] == ["First", "Tie-Low", "Tie-High"]

    listed = repo.list_notes()
    db_session.expunge_all()
    assert len(listed) == 1
    assert [item.id for item in listed[0].items] == expected_item_ids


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


def test_delete_note_cascades_all_items_without_affecting_other_notes(
    db_session: Session,
) -> None:
    repo = NoteRepository(db_session)
    item_1 = ChecklistItem(id=uuid4(), text="Step 1", position=0)
    item_2 = ChecklistItem(id=uuid4(), text="Step 2", position=1)
    note_to_delete = Note(
        id=uuid4(),
        note_type=NoteType.CHECKLIST,
        title="Todo",
        body=None,
        items=[item_1, item_2],
    )
    other_item = ChecklistItem(id=uuid4(), text="Other", position=0)
    other_note = Note(
        id=uuid4(),
        note_type=NoteType.CHECKLIST,
        title="Other note",
        body=None,
        items=[other_item],
    )
    db_session.add_all([note_to_delete, other_note])
    deleted_note_id = note_to_delete.id
    item_1_id = item_1.id
    item_2_id = item_2.id
    other_note_id = other_note.id
    other_item_id = other_item.id
    db_session.commit()
    db_session.expunge_all()

    target = repo.get_note(deleted_note_id)
    assert target is not None
    repo.delete_note(target)
    repo.commit()
    db_session.expunge_all()

    assert repo.get_note(deleted_note_id) is None
    remaining_items = db_session.scalars(
        select(ChecklistItem).where(ChecklistItem.note_id == deleted_note_id)
    ).all()
    assert remaining_items == []
    assert db_session.get(ChecklistItem, item_1_id) is None
    assert db_session.get(ChecklistItem, item_2_id) is None

    remaining = repo.get_note(other_note_id)
    assert remaining is not None
    assert [item.id for item in remaining.items] == [other_item_id]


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


def test_invalid_note_type_raises_integrity_error(db_session: Session) -> None:
    invalid_note = Note(
        note_type=cast(NoteType, "invalid"),
        title="Invalid type",
        body=None,
    )
    db_session.add(invalid_note)
    with pytest.raises(IntegrityError) as exc_info:
        db_session.flush()
    assert "ck_notes_note_type" in str(exc_info.value)
    db_session.rollback()


def test_negative_position_raises_integrity_error(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    note = repo.add_note(Note(note_type=NoteType.CHECKLIST, title="Checklist", body=None))
    invalid_item = ChecklistItem(note_id=note.id, text="Negative", position=-1)
    db_session.add(invalid_item)
    with pytest.raises(IntegrityError) as exc_info:
        db_session.flush()
    assert "ck_checklist_items_position" in str(exc_info.value)
    db_session.rollback()


def test_note_color_enum_values() -> None:
    assert [color.value for color in NoteColor] == ["default", "yellow", "green", "blue", "pink"]
    assert NoteColor.DEFAULT == "default"
    assert NoteColor.YELLOW == "yellow"
    assert NoteColor.GREEN == "green"
    assert NoteColor.BLUE == "blue"
    assert NoteColor.PINK == "pink"


def test_note_color_defaults_to_default_and_persists_valid_colors(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    default_note = Note(note_type=NoteType.TEXT, title="Default")
    repo.add_note(default_note)
    default_note_id = default_note.id
    db_session.expunge_all()

    fetched = repo.get_note(default_note_id)
    assert fetched is not None
    assert fetched.color == NoteColor.DEFAULT == "default"

    for color in NoteColor:
        note = Note(note_type=NoteType.TEXT, title=f"Color {color.value}", color=color)
        repo.add_note(note)
        note_id = note.id
        db_session.expunge_all()
        fetched = repo.get_note(note_id)
        assert fetched is not None
        assert fetched.color == color.value


def test_note_color_rejects_invalid_value(db_session: Session) -> None:
    db_session.add(Note(note_type=NoteType.TEXT, title="Invalid", color="purple"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_note_labels_selectin_and_ordered_by_normalized_name(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    bravo = Label(name="Bravo", normalized_name="bravo")
    alpha = Label(name="alpha", normalized_name="alpha")
    charlie = Label(name="Charlie", normalized_name="charlie")
    note = Note(note_type=NoteType.TEXT, title="Labeled", labels=[bravo, charlie, alpha])
    db_session.add(note)
    db_session.commit()
    note_id = note.id
    db_session.expunge_all()

    fetched = repo.get_note(note_id)
    db_session.expunge_all()
    assert fetched is not None
    assert [label.normalized_name for label in fetched.labels] == ["alpha", "bravo", "charlie"]

    listed = repo.list_notes()
    db_session.expunge_all()
    assert [label.normalized_name for label in listed[0].labels] == ["alpha", "bravo", "charlie"]


def test_delete_note_cleans_up_note_labels_and_preserves_labels(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    label_a = Label(name="Arbeit", normalized_name="arbeit")
    label_b = Label(name="Privat", normalized_name="privat")
    note = Note(note_type=NoteType.TEXT, title="Labeled", labels=[label_a, label_b])
    db_session.add(note)
    db_session.commit()
    note_id = note.id
    label_a_id = label_a.id
    label_b_id = label_b.id
    db_session.expunge_all()

    links = db_session.execute(select(note_labels).where(note_labels.c.note_id == note_id)).all()
    assert len(links) == 2

    fetched = repo.get_note(note_id)
    assert fetched is not None
    repo.delete_note(fetched)

    assert repo.get_note(note_id) is None
    remaining_links = db_session.execute(
        select(note_labels).where(note_labels.c.note_id == note_id)
    ).all()
    assert remaining_links == []
    assert set(db_session.scalars(select(Label.id)).all()) == {label_a_id, label_b_id}
