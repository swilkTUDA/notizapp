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
T4 = datetime(2026, 1, 1, 13, 0, 0, tzinfo=UTC)
T5 = datetime(2026, 1, 1, 14, 0, 0, tzinfo=UTC)


def _build_note(
    title: str,
    *,
    body: str | None = None,
    item_texts: list[str] | None = None,
    labels: list[Label] | None = None,
    updated_at: datetime | None = None,
) -> Note:
    """Build a Note with optional checklist items and labels for filter tests."""
    note_type = NoteType.CHECKLIST if item_texts else NoteType.TEXT
    note = Note(note_type=note_type, title=title, body=body)
    if item_texts:
        note.items = [
            ChecklistItem(text=text, position=index) for index, text in enumerate(item_texts)
        ]
    if labels:
        note.labels = list(labels)
    if updated_at is not None:
        note.updated_at = updated_at
    return note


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
    assert [color.value for color in NoteColor] == [
        "default",
        "yellow",
        "green",
        "blue",
        "pink",
        "orange",
        "purple",
        "teal",
    ]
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
    db_session.add(Note(note_type=NoteType.TEXT, title="Invalid", color="invalid"))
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


def test_list_notes_q_matches_title_body_checklist_and_label_case_insensitively(
    db_session: Session,
) -> None:
    repo = NoteRepository(db_session)
    milch_label = Label(name="Milch", normalized_name="milch")
    n_title = _build_note("Milchreis", updated_at=T5)
    n_body = _build_note("Einkauf", body="Milch kaufen", updated_at=T4)
    n_item = _build_note("Zucker", item_texts=["Milch trinken"], updated_at=T3)
    n_label = _build_note("Getraenke", labels=[milch_label], updated_at=T2)
    n_other = _build_note("Brot", body="Wasser", updated_at=T1)
    db_session.add_all([n_title, n_body, n_item, n_label, n_other])
    db_session.commit()
    expected_ids = [note.id for note in (n_title, n_body, n_item, n_label)]
    db_session.expunge_all()

    listed = repo.list_notes(q="  MiLcH  ")
    assert [note.id for note in listed] == expected_ids


def test_list_notes_q_deduplicates_multiple_matching_items_and_labels(
    db_session: Session,
) -> None:
    repo = NoteRepository(db_session)
    alpha_label = Label(name="Alpha", normalized_name="alpha")
    alpha_label_two = Label(name="ALPHA-2", normalized_name="alpha-2")
    note = _build_note(
        "Alpha Notiz",
        body="alpha Inhalt",
        item_texts=["alpha eins", "alpha zwei", "alpha drei"],
        labels=[alpha_label, alpha_label_two],
    )
    db_session.add(note)
    db_session.commit()
    note_id = note.id
    db_session.expunge_all()

    listed = repo.list_notes(q="ALPHA")
    assert [listed_note.id for listed_note in listed] == [note_id]


def test_list_notes_q_escapes_like_wildcards(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    pct_body_yes = _build_note("Angebot A", body="50% off")
    pct_body_no = _build_note("Angebot B", body="500 off")
    pct_item_yes = _build_note("Rabatt", item_texts=["50% Rabatt"])
    pct_item_no = _build_note("Rabatt zwei", item_texts=["500 Rabatt"])
    us_body_yes = _build_note("Aufgabe", body="task_1")
    us_body_no = _build_note("Aufgabe zwei", body="taskX1")
    us_item_yes = _build_note("Erledigen", item_texts=["task_1 erledigen"])
    us_item_no = _build_note("Erledigen zwei", item_texts=["taskX1 erledigen"])
    us_label_yes = _build_note(
        "Schlagwort", labels=[Label(name="Task_1", normalized_name="task_1")]
    )
    bs_body_yes = _build_note("Pfad", body="a\\b")
    bs_body_no = _build_note("Pfad zwei", body="ab")
    bs_label_yes = _build_note(
        "Schlagwort zwei", labels=[Label(name="A\\B", normalized_name="a\\b")]
    )
    db_session.add_all(
        [
            pct_body_yes,
            pct_body_no,
            pct_item_yes,
            pct_item_no,
            us_body_yes,
            us_body_no,
            us_item_yes,
            us_item_no,
            us_label_yes,
            bs_body_yes,
            bs_body_no,
            bs_label_yes,
        ]
    )
    db_session.commit()
    expected_pct_ids = {pct_body_yes.id, pct_item_yes.id}
    expected_us_ids = {us_body_yes.id, us_item_yes.id, us_label_yes.id}
    expected_bs_ids = {bs_body_yes.id, bs_label_yes.id}
    db_session.expunge_all()

    assert {note.id for note in repo.list_notes(q="50%")} == expected_pct_ids
    assert {note.id for note in repo.list_notes(q="task_1")} == expected_us_ids
    assert {note.id for note in repo.list_notes(q="a\\b")} == expected_bs_ids


def test_list_notes_label_exact_case_insensitive_match(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    work_label = Label(name="Work", normalized_name="work")
    homework_label = Label(name="Homework", normalized_name="homework")
    n_work = _build_note("Buerostunden", body="Notizen", labels=[work_label], updated_at=T3)
    n_homework = _build_note("Hausaufgaben", body="Mathe", labels=[homework_label], updated_at=T2)
    n_unlabeled = _build_note("Allgemein", body="Sonstiges", updated_at=T1)
    db_session.add_all([n_work, n_homework, n_unlabeled])
    db_session.commit()
    work_id, homework_id = n_work.id, n_homework.id
    db_session.expunge_all()

    assert [note.id for note in repo.list_notes(label="  WORK  ")] == [work_id]
    assert [note.id for note in repo.list_notes(q="work")] == [work_id, homework_id]


def test_list_notes_combines_q_and_label_with_and(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    urgent_label = Label(name="Urgent", normalized_name="urgent")
    n_a = _build_note(
        "Monatsuebersicht", body="Monthly report draft", labels=[urgent_label], updated_at=T2
    )
    n_b = _build_note("Planung", body="report planning", updated_at=T1)
    n_c = _build_note("Status", labels=[urgent_label], updated_at=T3)
    n_d = _build_note("Entwurf", item_texts=["report final"], labels=[urgent_label], updated_at=T4)
    db_session.add_all([n_a, n_b, n_c, n_d])
    db_session.commit()
    a_id, d_id = n_a.id, n_d.id
    db_session.expunge_all()

    listed = repo.list_notes(q="report", label="URGENT")
    assert [note.id for note in listed] == [d_id, a_id]


def test_list_notes_blank_filters_return_all_notes_in_order(db_session: Session) -> None:
    repo = NoteRepository(db_session)
    n_old = _build_note("Aeltest", body="Inhalt", updated_at=T1)
    n_new = _build_note("Neu", body="Inhalt", updated_at=T2)
    db_session.add_all([n_old, n_new])
    db_session.commit()
    old_id, new_id = n_old.id, n_new.id
    db_session.expunge_all()

    expected_ids = [new_id, old_id]
    assert [note.id for note in repo.list_notes(q="", label="")] == expected_ids
    assert [note.id for note in repo.list_notes(q="   ", label="   ")] == expected_ids
    assert [note.id for note in repo.list_notes(q=None, label=None)] == expected_ids
