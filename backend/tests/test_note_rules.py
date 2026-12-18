"""Unit tests for the pure domain rules in `notizapp_backend.services.note_rules`."""

from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from notizapp_backend.models.note import ChecklistItem, Note, NoteType
from notizapp_backend.schemas.checklist import ChecklistItemInput, ChecklistItemPatch
from notizapp_backend.services.note_rules import (
    MAX_LABEL_LENGTH,
    MAX_LABELS_PER_NOTE,
    ChecklistItemNotFoundError,
    NoteNotFoundError,
    NoteValidationError,
    apply_item_patch,
    ensure_note_not_empty,
    normalize_label_names,
    sync_checklist_items,
    utc_now,
)


def _make_item(note: Note, text: str, position: int, is_checked: bool = False) -> ChecklistItem:
    """Build a checklist item attached to ``note`` with an explicit id."""
    item = ChecklistItem(id=uuid4(), text=text, is_checked=is_checked, position=position)
    note.items.append(item)
    return item


def test_exception_classes_inherit_from_exception() -> None:
    for exc_cls in (NoteNotFoundError, ChecklistItemNotFoundError, NoteValidationError):
        assert issubclass(exc_cls, Exception)
    assert NoteNotFoundError is not ChecklistItemNotFoundError
    assert NoteNotFoundError is not NoteValidationError
    assert ChecklistItemNotFoundError is not NoteValidationError


def test_utc_now_is_timezone_aware_utc() -> None:
    now = utc_now()
    assert now.tzinfo is not None
    assert now.utcoffset() is not None
    assert now.utcoffset().total_seconds() == 0  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("title", "body", "item_count"),
    [
        ("Titel", None, 0),
        ("   ", "Inhalt", 0),
        ("Titel", "Inhalt", 0),
    ],
)
def test_ensure_note_not_empty_text_valid(title: str, body: str | None, item_count: int) -> None:
    ensure_note_not_empty(NoteType.TEXT, title, body, item_count)


@pytest.mark.parametrize(
    ("title", "body", "item_count"),
    [
        ("", None, 0),
        ("  \n", " \t ", 0),
        ("", "", 3),  # item_count never satisfies a TEXT note
    ],
)
def test_ensure_note_not_empty_text_invalid(title: str, body: str | None, item_count: int) -> None:
    with pytest.raises(NoteValidationError):
        ensure_note_not_empty(NoteType.TEXT, title, body, item_count)


@pytest.mark.parametrize(
    ("title", "body", "item_count"),
    [
        ("Einkauf", None, 0),  # non-blank title, zero items is valid
        ("", None, 1),  # blank title, one item is valid
        ("Einkauf", None, 2),
    ],
)
def test_ensure_note_not_empty_checklist_valid(
    title: str, body: str | None, item_count: int
) -> None:
    ensure_note_not_empty(NoteType.CHECKLIST, title, body, item_count)


@pytest.mark.parametrize(
    ("title", "body", "item_count"),
    [
        ("", None, 0),
        ("   ", "ignored body", 0),  # body never satisfies a CHECKLIST note
    ],
)
def test_ensure_note_not_empty_checklist_invalid(
    title: str, body: str | None, item_count: int
) -> None:
    with pytest.raises(NoteValidationError):
        ensure_note_not_empty(NoteType.CHECKLIST, title, body, item_count)


def test_sync_checklist_items_update_insert_delete_and_reindex() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    item_a = _make_item(note, "Äpfel", 0)
    item_b = _make_item(note, "Brot", 1)
    item_c = _make_item(note, "Cheesecake", 2)
    ids = (item_a.id, item_b.id, item_c.id)

    sync_checklist_items(
        note,
        [
            ChecklistItemInput(id=item_c.id, text="Cheesecake", is_checked=True),
            ChecklistItemInput(text="Dosengetränke"),
            ChecklistItemInput(id=item_a.id, text="Birnen"),
        ],
    )

    assert len(note.items) == 3
    assert note.items[0].id == ids[2]
    assert note.items[0] is item_c
    assert note.items[0].is_checked is True
    assert note.items[1].id not in ids
    assert note.items[2] is item_a
    assert note.items[2].text == "Birnen"
    assert [item.position for item in note.items] == [0, 1, 2]
    # Item B was omitted and therefore removed.
    assert all(item is not item_b for item in note.items)


def test_sync_checklist_items_empty_payload_removes_all_items() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    _make_item(note, "Äpfel", 0)

    sync_checklist_items(note, [])

    assert note.items == []


def test_sync_checklist_items_rejects_foreign_id_without_partial_mutation() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    item = _make_item(note, "Äpfel", 0)

    with pytest.raises(NoteValidationError):
        sync_checklist_items(
            note,
            [
                ChecklistItemInput(id=item.id, text="Birnen", is_checked=True),
                ChecklistItemInput(id=uuid4(), text="Fremd"),
            ],
        )

    assert len(note.items) == 1
    assert note.items[0] is item
    assert item.text == "Äpfel"
    assert item.is_checked is False


def test_sync_checklist_items_rejects_duplicate_id_without_partial_mutation() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    item = _make_item(note, "Äpfel", 0)

    with pytest.raises(NoteValidationError):
        sync_checklist_items(
            note,
            [
                ChecklistItemInput(id=item.id, text="Erster", is_checked=True),
                ChecklistItemInput(id=item.id, text="Zweiter"),
            ],
        )

    assert len(note.items) == 1
    assert note.items[0] is item
    assert item.text == "Äpfel"
    assert item.is_checked is False


def test_sync_checklist_items_rejects_blank_text() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    _make_item(note, "Äpfel", 0)

    # The schema rejects blank text at validation time; bypass with model_construct
    # to prove the domain rule itself also rejects it.
    with pytest.raises(NoteValidationError):
        sync_checklist_items(note, [ChecklistItemInput.model_construct(text="   ")])

    assert len(note.items) == 1


def test_apply_item_patch_partial_text_and_is_checked_edits() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    item_a = _make_item(note, "Äpfel", 0)
    item_b = _make_item(note, "Brot", 1)
    item_c = _make_item(note, "Cheesecake", 2)

    apply_item_patch(note, item_a, ChecklistItemPatch(text="Birnen"))
    assert item_a.text == "Birnen"
    assert item_a.is_checked is False
    assert [existing.position for existing in note.items] == [0, 1, 2]
    assert [existing.text for existing in note.items] == ["Birnen", "Brot", "Cheesecake"]

    apply_item_patch(note, item_b, ChecklistItemPatch(is_checked=True))
    assert item_b.text == "Brot"
    assert item_b.is_checked is True

    apply_item_patch(note, item_c, ChecklistItemPatch(text="Cracker", is_checked=True))
    assert item_c.text == "Cracker"
    assert item_c.is_checked is True
    assert [existing.position for existing in note.items] == [0, 1, 2]


def test_apply_item_patch_reorders_forward_backward_and_same_position() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    item_a = _make_item(note, "A", 0)
    item_b = _make_item(note, "B", 1)
    item_c = _make_item(note, "C", 2)

    apply_item_patch(note, item_a, ChecklistItemPatch(position=2))
    assert [existing.text for existing in note.items] == ["B", "C", "A"]
    assert [existing.position for existing in note.items] == [0, 1, 2]

    apply_item_patch(note, item_c, ChecklistItemPatch(position=0))
    assert [existing.text for existing in note.items] == ["C", "B", "A"]

    apply_item_patch(note, item_b, ChecklistItemPatch(position=1))
    assert [existing.text for existing in note.items] == ["C", "B", "A"]
    assert [existing.position for existing in note.items] == [0, 1, 2]


def test_apply_item_patch_clamps_out_of_bounds_positions() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    item_a = _make_item(note, "A", 0)
    _make_item(note, "B", 1)
    _make_item(note, "C", 2)

    # position=99 clamps to len(items) - 1.
    apply_item_patch(note, item_a, ChecklistItemPatch(position=99))
    assert [existing.text for existing in note.items] == ["B", "C", "A"]

    # Negative positions are clamped to 0 even though the schema forbids them.
    negative_patch = ChecklistItemPatch.model_construct(position=-5)
    apply_item_patch(note, item_a, negative_patch)
    assert [existing.text for existing in note.items] == ["A", "B", "C"]
    assert [existing.position for existing in note.items] == [0, 1, 2]

    # Single-item edge case: any position clamps to 0.
    single_note = Note(note_type=NoteType.CHECKLIST, title="Einzeln")
    only_item = _make_item(single_note, "Allein", 0)
    apply_item_patch(single_note, only_item, ChecklistItemPatch(position=42))
    assert [existing.position for existing in single_note.items] == [0]


def test_apply_item_patch_normalizes_gapped_positions() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    _make_item(note, "A", 2)
    _make_item(note, "B", 7)
    _make_item(note, "C", 15)

    apply_item_patch(note, note.items[0], ChecklistItemPatch(text="A'"))

    assert [existing.text for existing in note.items] == ["A'", "B", "C"]
    assert [existing.position for existing in note.items] == [0, 1, 2]


def test_apply_item_patch_rejects_item_not_on_note() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    _make_item(note, "Äpfel", 0)
    foreign_item = ChecklistItem(text="Fremd", is_checked=False, position=0)

    with pytest.raises(ChecklistItemNotFoundError):
        apply_item_patch(note, foreign_item, ChecklistItemPatch(text="Geändert"))

    assert note.items[0].text == "Äpfel"


def test_apply_item_patch_rejects_blank_text() -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf")
    item = _make_item(note, "Äpfel", 0)

    with pytest.raises(NoteValidationError):
        apply_item_patch(note, item, ChecklistItemPatch.model_construct(text="   "))

    assert item.text == "Äpfel"


def test_sync_and_patch_with_db_session(db_session: Session) -> None:
    note = Note(note_type=NoteType.CHECKLIST, title="Einkauf", items=[])
    _make_item(note, "Äpfel", 0)
    _make_item(note, "Brot", 1)
    db_session.add(note)
    db_session.flush()

    kept, removed = note.items[0], note.items[1]
    sync_checklist_items(
        note,
        [
            ChecklistItemInput(text="Cheesecake"),
            ChecklistItemInput(id=kept.id, text="Birnen", is_checked=True),
        ],
    )
    db_session.flush()

    items = db_session.query(ChecklistItem).order_by(ChecklistItem.position).all()
    assert [item.position for item in items] == [0, 1]
    assert {item.text for item in items} == {"Cheesecake", "Birnen"}
    assert items[0].note_id == note.id
    assert items[1].note_id == note.id
    assert items[1].is_checked is True
    # The omitted item was deleted as an orphan.
    assert db_session.get(ChecklistItem, removed.id) is None

    apply_item_patch(note, items[0], ChecklistItemPatch(position=1))
    db_session.flush()

    items = db_session.query(ChecklistItem).order_by(ChecklistItem.position).all()
    assert [item.position for item in items] == [0, 1]
    assert items[0].text == "Birnen"
    assert items[1].text == "Cheesecake"


def test_normalize_label_names_empty_list_returns_empty() -> None:
    assert normalize_label_names([]) == []


def test_normalize_label_names_trims_whitespace() -> None:
    assert normalize_label_names(["  Arbeit  ", "\tPrivat\n"]) == [
        ("Arbeit", "arbeit"),
        ("Privat", "privat"),
    ]


def test_normalize_label_names_deduplicates_case_insensitively() -> None:
    assert normalize_label_names(["  Work ", "work", "WORK"]) == [("Work", "work")]


def test_normalize_label_names_allows_max_number_of_labels() -> None:
    labels = [f"Label-{index}" for index in range(MAX_LABELS_PER_NOTE)]
    assert normalize_label_names(labels) == [(label, label.lower()) for label in labels]


def test_normalize_label_names_counts_distinct_labels_towards_limit() -> None:
    # Six raw entries collapse to four distinct labels and stay valid.
    labels = ["Work", "work", "  WORK  ", "Private", "Urlaub", "Einkauf"]
    assert normalize_label_names(labels) == [
        ("Work", "work"),
        ("Private", "private"),
        ("Urlaub", "urlaub"),
        ("Einkauf", "einkauf"),
    ]


def test_normalize_label_names_allows_label_at_max_length() -> None:
    label = "x" * MAX_LABEL_LENGTH
    assert normalize_label_names([f"  {label}  "]) == [(label, label)]


@pytest.mark.parametrize("invalid_label", ["", "   ", "\t\n"])
def test_normalize_label_names_rejects_empty_or_whitespace_only_labels(
    invalid_label: str,
) -> None:
    with pytest.raises(NoteValidationError):
        normalize_label_names(["Valid", invalid_label])


def test_normalize_label_names_rejects_label_longer_than_max_length() -> None:
    with pytest.raises(NoteValidationError):
        normalize_label_names(["x" * (MAX_LABEL_LENGTH + 1)])


def test_normalize_label_names_rejects_more_than_max_number_of_labels() -> None:
    labels = [f"Label-{index}" for index in range(MAX_LABELS_PER_NOTE + 1)]
    with pytest.raises(NoteValidationError):
        normalize_label_names(labels)
