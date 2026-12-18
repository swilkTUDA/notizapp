"""Tests for NoteService business logic (services/note_service.py)."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from notizapp_backend.models.label import Label
from notizapp_backend.models.note import Note, NoteType
from notizapp_backend.repositories.label_repository import LabelRepository
from notizapp_backend.repositories.note_repository import NoteRepository
from notizapp_backend.schemas.checklist import ChecklistItemInput, ChecklistItemPatch
from notizapp_backend.schemas.note import NoteCreate, NoteUpdate
from notizapp_backend.services import note_service as note_service_module
from notizapp_backend.services.note_rules import (
    ChecklistItemNotFoundError,
    NoteNotFoundError,
    NoteValidationError,
)
from notizapp_backend.services.note_service import NoteService

T1 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
T2 = datetime(2026, 1, 1, 11, 0, 0, tzinfo=UTC)
T3 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def _as_utc(value: datetime) -> datetime:
    """Normalize a possibly naive SQLite datetime to aware UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _make_service(db_session: Session) -> NoteService:
    return NoteService(NoteRepository(db_session))


def _freeze_utc_now(monkeypatch: pytest.MonkeyPatch, timestamp: datetime) -> None:
    monkeypatch.setattr(note_service_module, "utc_now", lambda: timestamp)


def test_create_and_get_text_note(db_session: Session) -> None:
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(note_type=NoteType.TEXT, title="Einkauf", body="Milch")
    )

    assert created.id is not None
    assert _as_utc(created.created_at) == _as_utc(created.updated_at)

    fetched = service.get_note(created.id)
    assert fetched.id == created.id
    assert fetched.note_type == NoteType.TEXT
    assert fetched.title == "Einkauf"
    assert fetched.body == "Milch"
    assert fetched.items == []

    with pytest.raises(NoteNotFoundError):
        service.get_note(uuid4())


def test_create_checklist_note_assigns_sequential_positions(db_session: Session) -> None:
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Einkauf",
            items=[
                ChecklistItemInput(text="Äpfel"),
                ChecklistItemInput(text="Brot", is_checked=True),
                ChecklistItemInput(text="Cheesecake"),
            ],
        )
    )

    fetched = service.get_note(created.id)
    assert [item.position for item in fetched.items] == [0, 1, 2]
    assert [item.text for item in fetched.items] == ["Äpfel", "Brot", "Cheesecake"]
    assert [item.is_checked for item in fetched.items] == [False, True, False]
    assert all(item.note_id == fetched.id for item in fetched.items)


@pytest.mark.parametrize(
    "payload",
    [
        # Blank text note: empty title and blank/None body.
        NoteCreate.model_construct(note_type=NoteType.TEXT, title="  ", body="  ", items=[]),
        # Empty checklist note: empty title and no items.
        NoteCreate.model_construct(note_type=NoteType.CHECKLIST, title="", body=None, items=[]),
        # Checklist note with a body.
        NoteCreate.model_construct(
            note_type=NoteType.CHECKLIST,
            title="Einkauf",
            body="Not allowed",
            items=[],
        ),
        # Text note with checklist items.
        NoteCreate.model_construct(
            note_type=NoteType.TEXT,
            title="Einkauf",
            body=None,
            items=[ChecklistItemInput(text="Äpfel")],
        ),
        # Checklist note with whitespace-only item text (bypasses schema validator).
        NoteCreate.model_construct(
            note_type=NoteType.CHECKLIST,
            title="Einkauf",
            body=None,
            items=[ChecklistItemInput.model_construct(text="   ")],
        ),
    ],
)
def test_create_note_rejects_empty_and_type_mismatched_payloads(
    db_session: Session, payload: NoteCreate
) -> None:
    service = _make_service(db_session)
    with pytest.raises(NoteValidationError):
        service.create_note(payload)
    assert service.list_notes() == []


def test_list_notes_orders_by_updated_at_desc(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_utc_now(monkeypatch, T1)
    service = _make_service(db_session)
    oldest = service.create_note(NoteCreate(note_type=NoteType.TEXT, title="Oldest"))
    _freeze_utc_now(monkeypatch, T2)
    newest = service.create_note(NoteCreate(note_type=NoteType.TEXT, title="Newest"))
    _freeze_utc_now(monkeypatch, T3)
    service.update_note(oldest.id, NoteUpdate(title="Oldest, edited"))

    listed = service.list_notes()
    assert [note.id for note in listed] == [oldest.id, newest.id]
    assert all(isinstance(note, Note) for note in listed)


def test_update_text_note_partial_and_clear_body(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_utc_now(monkeypatch, T1)
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(note_type=NoteType.TEXT, title="Einkauf", body="Milch")
    )
    original_updated_at = created.updated_at

    _freeze_utc_now(monkeypatch, T2)
    updated = service.update_note(created.id, NoteUpdate(title="Einkaufen"))
    assert updated.title == "Einkaufen"
    assert updated.body == "Milch"  # omitted body stays unchanged
    assert _as_utc(updated.updated_at) == T2
    assert _as_utc(updated.updated_at) != _as_utc(original_updated_at)

    cleared = service.update_note(created.id, NoteUpdate(title="Einkaufen", body=None))
    assert cleared.body is None
    assert _as_utc(cleared.updated_at) == T2


def test_update_note_rejects_merged_empty_state_atomically(db_session: Session) -> None:
    service = _make_service(db_session)

    # Text note: clearing the only non-empty field leaves nothing.
    text_note = service.create_note(NoteCreate(note_type=NoteType.TEXT, title="Einkauf", body=None))
    with pytest.raises(NoteValidationError):
        service.update_note(text_note.id, NoteUpdate(title="   "))
    refetched = service.get_note(text_note.id)
    assert refetched.title == "Einkauf"
    assert refetched.body is None

    # Checklist note: clearing both title and items leaves nothing.
    checklist_note = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="",
            items=[ChecklistItemInput(text="Äpfel")],
        )
    )
    with pytest.raises(NoteValidationError):
        service.update_note(checklist_note.id, NoteUpdate(title="  ", items=[]))
    refetched = service.get_note(checklist_note.id)
    assert refetched.title == ""
    assert [item.text for item in refetched.items] == ["Äpfel"]


def test_update_note_rejects_type_forbidden_and_null_fields(db_session: Session) -> None:
    service = _make_service(db_session)
    text_note = service.create_note(
        NoteCreate(note_type=NoteType.TEXT, title="Einkauf", body="Milch")
    )
    checklist_note = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Todo",
            items=[ChecklistItemInput(text="Äpfel")],
        )
    )

    # items on a text note (empty list, populated list, or explicit None).
    item_payloads: tuple[list[ChecklistItemInput] | None, ...] = (
        [],
        [ChecklistItemInput(text="x")],
        None,
    )
    for items in item_payloads:
        with pytest.raises(NoteValidationError):
            service.update_note(text_note.id, NoteUpdate(items=items))

    # body on a checklist note (empty string or explicit None).
    body_payloads: tuple[str | None, ...] = ("", None)
    for body in body_payloads:
        with pytest.raises(NoteValidationError):
            service.update_note(checklist_note.id, NoteUpdate(body=body))

    # Explicit null title or null items.
    with pytest.raises(NoteValidationError):
        service.update_note(text_note.id, NoteUpdate(title=None))
    with pytest.raises(NoteValidationError):
        service.update_note(checklist_note.id, NoteUpdate(items=None))

    # Unknown note.
    with pytest.raises(NoteNotFoundError):
        service.update_note(uuid4(), NoteUpdate(title="Who?"))


def test_update_checklist_note_syncs_items_and_bumps_updated_at(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_utc_now(monkeypatch, T1)
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Einkauf",
            items=[ChecklistItemInput(text="Äpfel"), ChecklistItemInput(text="Brot")],
        )
    )
    kept_id = created.items[0].id

    _freeze_utc_now(monkeypatch, T2)
    updated = service.update_note(
        created.id,
        NoteUpdate(
            title="Großer Einkauf",
            items=[
                ChecklistItemInput(text="Cheesecake"),  # new item
                ChecklistItemInput(id=kept_id, text="Birnen", is_checked=True),
            ],
        ),
    )

    assert updated.title == "Großer Einkauf"
    assert _as_utc(updated.updated_at) == T2
    assert [item.position for item in updated.items] == [0, 1]
    by_text = {item.text: item for item in updated.items}
    assert by_text["Cheesecake"].id != kept_id
    assert by_text["Birnen"].id == kept_id
    assert by_text["Birnen"].is_checked is True
    # The omitted "Brot" item was removed.
    assert len(updated.items) == 2

    # Invalid item IDs raise without mutating title or existing items.
    foreign_id = uuid4()
    duplicate_id = updated.items[0].id
    with pytest.raises(NoteValidationError):
        service.update_note(
            created.id,
            NoteUpdate(
                title="Sollte nicht haften",
                items=[ChecklistItemInput(id=foreign_id, text="Fremd")],
            ),
        )
    with pytest.raises(NoteValidationError):
        service.update_note(
            created.id,
            NoteUpdate(
                items=[
                    ChecklistItemInput(id=duplicate_id, text="A"),
                    ChecklistItemInput(id=duplicate_id, text="B"),
                ]
            ),
        )
    refetched = service.get_note(created.id)
    assert refetched.title == "Großer Einkauf"
    assert {item.text for item in refetched.items} == {"Cheesecake", "Birnen"}


def test_delete_note_removes_note_and_raises_when_missing(db_session: Session) -> None:
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Todo",
            items=[ChecklistItemInput(text="Äpfel")],
        )
    )
    note_id = created.id
    item_id = created.items[0].id

    service.delete_note(note_id)

    with pytest.raises(NoteNotFoundError):
        service.get_note(note_id)
    with pytest.raises(NoteNotFoundError):
        service.delete_note(note_id)
    assert service.list_notes() == []
    # Cascaded removal of the checklist item.
    assert NoteRepository(db_session).get_item(note_id, item_id) is None


def test_patch_item_updates_fields_reorders_and_bumps_updated_at(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_utc_now(monkeypatch, T1)
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Einkauf",
            items=[
                ChecklistItemInput(text="Äpfel"),
                ChecklistItemInput(text="Brot"),
                ChecklistItemInput(text="Cheesecake"),
            ],
        )
    )
    first_id = created.items[0].id
    third_id = created.items[2].id

    _freeze_utc_now(monkeypatch, T2)
    patched = service.patch_item(
        created.id, first_id, ChecklistItemPatch(text="Birnen", is_checked=True)
    )
    assert _as_utc(patched.updated_at) == T2
    items_by_id = {item.id: item for item in patched.items}
    assert items_by_id[first_id].text == "Birnen"
    assert items_by_id[first_id].is_checked is True
    assert [item.position for item in patched.items] == [0, 1, 2]

    # Out-of-bounds position clamps to the last index (Cheesecake is already there).
    reordered = service.patch_item(created.id, third_id, ChecklistItemPatch(position=99))
    assert [item.position for item in reordered.items] == [0, 1, 2]
    assert [item.text for item in reordered.items] == ["Birnen", "Brot", "Cheesecake"]

    # Move Cheesecake to the front.
    moved = service.patch_item(created.id, third_id, ChecklistItemPatch(position=0))
    assert [item.text for item in moved.items] == ["Cheesecake", "Birnen", "Brot"]

    # Negative positions are clamped to 0 even though the schema forbids them:
    # Birnen (currently at index 1) moves to the front.
    negative_patch = ChecklistItemPatch.model_construct(position=-5)
    clamped = service.patch_item(created.id, first_id, negative_patch)
    assert [item.position for item in clamped.items] == [0, 1, 2]
    assert [item.text for item in clamped.items] == ["Birnen", "Cheesecake", "Brot"]


def test_patch_item_error_cases(db_session: Session) -> None:
    service = _make_service(db_session)
    text_note = service.create_note(NoteCreate(note_type=NoteType.TEXT, title="Notiz", body="Text"))
    checklist_note = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Todo",
            items=[ChecklistItemInput(text="Äpfel")],
        )
    )
    other_note = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Anderes",
            items=[ChecklistItemInput(text="Brot")],
        )
    )
    item_id = checklist_note.items[0].id
    foreign_item_id = other_note.items[0].id

    # Missing note.
    with pytest.raises(NoteNotFoundError):
        service.patch_item(uuid4(), item_id, ChecklistItemPatch(text="X"))

    # Text notes reject item patches before any item lookup.
    with pytest.raises(NoteValidationError):
        service.patch_item(text_note.id, uuid4(), ChecklistItemPatch(text="X"))

    # Missing item and foreign item on another checklist note.
    with pytest.raises(ChecklistItemNotFoundError):
        service.patch_item(checklist_note.id, uuid4(), ChecklistItemPatch(text="X"))
    with pytest.raises(ChecklistItemNotFoundError):
        service.patch_item(checklist_note.id, foreign_item_id, ChecklistItemPatch(text="X"))

    # Whitespace-only text (bypasses the schema validator) is rejected.
    with pytest.raises(NoteValidationError):
        service.patch_item(
            checklist_note.id,
            item_id,
            ChecklistItemPatch.model_construct(text="   "),
        )
    refetched = service.get_note(checklist_note.id)
    assert refetched.items[0].text == "Äpfel"


def test_create_note_creates_and_attaches_normalized_labels(db_session: Session) -> None:
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Notiz",
            body="Mit Labels",
            labels=["  Privat ", "Arbeit", "arbeit"],
        )
    )

    fetched = service.get_note(created.id)
    assert fetched is not None
    assert [label.name for label in fetched.labels] == ["Arbeit", "Privat"]
    assert [label.name for label in service.list_labels()] == ["Arbeit", "Privat"]


def test_create_note_reuses_existing_labels_case_insensitively_across_notes(
    db_session: Session,
) -> None:
    service = _make_service(db_session)
    note1 = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Notiz 1",
            body="Arbeitsthemen",
            labels=["Arbeit"],
        )
    )
    note2 = service.create_note(
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Aufgaben",
            items=[ChecklistItemInput(text="Mail beantworten")],
            labels=["ARBEIT", "Dringend"],
        )
    )

    fetched1 = service.get_note(note1.id)
    fetched2 = service.get_note(note2.id)
    assert fetched1 is not None and fetched2 is not None
    label1 = fetched1.labels[0]
    label2 = fetched2.labels[0]
    assert isinstance(label1, Label) and isinstance(label2, Label)
    assert label1.id == label2.id
    assert label1.name == "Arbeit"
    assert label2.name == "Arbeit"
    assert [label.name for label in service.list_labels()] == ["Arbeit", "Dringend"]


def test_update_note_replaces_labels_atomically_and_updates_timestamp(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_utc_now(monkeypatch, T1)
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Notiz",
            body="Labels alt",
            labels=["Arbeit", "Alt"],
        )
    )
    original_ids = {label.name: label.id for label in created.labels}

    _freeze_utc_now(monkeypatch, T2)
    updated = service.update_note(created.id, NoteUpdate(labels=["  arbeit ", "Neu"]))

    assert [label.name for label in updated.labels] == ["Arbeit", "Neu"]
    assert updated.labels[0].id == original_ids["Arbeit"]
    assert _as_utc(updated.updated_at) == T2
    # The detached label remains in the labels table.
    assert [label.name for label in service.list_labels()] == ["Alt", "Arbeit", "Neu"]


def test_update_note_preserves_labels_when_omitted_or_none(db_session: Session) -> None:
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Notiz",
            body="Labels bleiben",
            labels=["Arbeit", "Privat"],
        )
    )

    service.update_note(created.id, NoteUpdate(title="Geändert"))
    service.update_note(created.id, NoteUpdate(title="Nochmal", labels=None))

    refetched = service.get_note(created.id)
    assert refetched is not None
    assert [label.name for label in refetched.labels] == ["Arbeit", "Privat"]


def test_update_note_clears_labels_when_empty_list(db_session: Session) -> None:
    service = _make_service(db_session)
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Notiz",
            body="Labels weg",
            labels=["Arbeit", "Privat"],
        )
    )

    updated = service.update_note(created.id, NoteUpdate(labels=[]))

    assert updated.labels == []
    refetched = service.get_note(created.id)
    assert refetched is not None
    assert refetched.labels == []
    # Label rows are preserved even without note associations.
    assert [label.name for label in service.list_labels()] == ["Arbeit", "Privat"]


def test_validation_and_not_found_errors_do_not_create_orphan_labels(
    db_session: Session,
) -> None:
    service = _make_service(db_session)
    existing = service.create_note(NoteCreate(note_type=NoteType.TEXT, title="Bestand"))

    # Rejected create: empty note carrying labels must not persist anything.
    with pytest.raises(NoteValidationError):
        service.create_note(
            NoteCreate.model_construct(
                note_type=NoteType.TEXT, title="  ", body="  ", labels=["Orphan"]
            )
        )
    # Invalid label name bypasses the schema validator via model_construct.
    with pytest.raises(NoteValidationError):
        service.create_note(
            NoteCreate.model_construct(
                note_type=NoteType.TEXT, title="Titel", body="Text", labels=["   "]
            )
        )
    # Rejected update: merged empty state with labels.
    with pytest.raises(NoteValidationError):
        service.update_note(existing.id, NoteUpdate(title="   ", labels=["NichtAnlegen"]))
    # Invalid label name on update.
    with pytest.raises(NoteValidationError):
        service.update_note(
            existing.id,
            NoteUpdate.model_construct(labels=["x" * 51]),
        )
    # Unknown note.
    with pytest.raises(NoteNotFoundError):
        service.update_note(uuid4(), NoteUpdate(labels=["NichtAnlegen"]))

    assert service.list_labels() == []
    refetched = service.get_note(existing.id)
    assert refetched.title == "Bestand"
    assert refetched.labels == []


def test_list_labels_returns_sorted_and_filtered_labels(db_session: Session) -> None:
    service = _make_service(db_session)
    assert service.list_labels() == []

    service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Notiz",
            body="Zebra",
            labels=["Zebra", "Arbeit"],
        )
    )
    service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Notiz 2",
            body="Mond",
            labels=["Mond"],
        )
    )

    assert [label.name for label in service.list_labels()] == ["Arbeit", "Mond", "Zebra"]
    assert [label.name for label in service.list_labels(q="ARB")] == ["Arbeit"]
    # Whitespace-only query behaves as unfiltered.
    assert [label.name for label in service.list_labels(q="   ")] == ["Arbeit", "Mond", "Zebra"]
    assert service.list_labels(q="gibt es nicht") == []


def test_note_service_accepts_explicit_label_repository(db_session: Session) -> None:
    service = NoteService(
        NoteRepository(db_session),
        label_repository=LabelRepository(db_session),
    )
    created = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Explizit",
            body="Label-Repo",
            labels=["Explizit"],
        )
    )

    fetched = service.get_note(created.id)
    assert fetched is not None
    assert [label.name for label in fetched.labels] == ["Explizit"]
    assert [label.name for label in service.list_labels()] == ["Explizit"]


def test_list_notes_filters_by_q_label_and_combined(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_utc_now(monkeypatch, T1)
    service = _make_service(db_session)
    note_a = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Milch kaufen",
            body="Vollmilch",
            labels=["Einkauf"],
        )
    )
    _freeze_utc_now(monkeypatch, T2)
    note_b = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Milch bestellen",
            body="Büro",
            labels=["Arbeit"],
        )
    )
    _freeze_utc_now(monkeypatch, T3)
    note_c = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Brot kaufen",
            body="Roggen",
            labels=["Einkauf"],
        )
    )

    # q filter alone preserves updated_at DESC ordering.
    assert [note.id for note in service.list_notes(q="Milch")] == [note_b.id, note_a.id]
    # label filter alone preserves updated_at DESC ordering.
    assert [note.id for note in service.list_notes(label="Einkauf")] == [note_c.id, note_a.id]
    # Combined q and label returns only the matching intersection.
    assert [note.id for note in service.list_notes(q="Milch", label="Einkauf")] == [note_a.id]
    # Surrounding whitespace around non-blank filters is trimmed.
    assert [note.id for note in service.list_notes(q="  Milch  ", label="  Einkauf  ")] == [
        note_a.id
    ]
    # Non-matching combination returns an empty list.
    assert service.list_notes(q="Brot", label="Arbeit") == []


def test_list_notes_whitespace_only_filters_return_all_notes(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _freeze_utc_now(monkeypatch, T1)
    service = _make_service(db_session)
    note_a = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Milch kaufen",
            labels=["Einkauf"],
        )
    )
    _freeze_utc_now(monkeypatch, T2)
    note_b = service.create_note(
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Meeting",
            labels=["Arbeit"],
        )
    )

    expected_ids = [note_b.id, note_a.id]
    # Blank / whitespace-only inputs return all notes in updated_at DESC order.
    assert [note.id for note in service.list_notes(q="   ", label="  ")] == expected_ids
    assert [note.id for note in service.list_notes(q="", label="")] == expected_ids
    assert [note.id for note in service.list_notes(q=" \t\n ", label=None)] == expected_ids
    assert [note.id for note in service.list_notes(q=None, label=" \t ")] == expected_ids

    # One blank filter does not interfere with the other active filter.
    assert [note.id for note in service.list_notes(q="   ", label="Einkauf")] == [note_a.id]
    assert [note.id for note in service.list_notes(q="Milch", label="   ")] == [note_a.id]


def test_list_notes_normalizes_and_forwards_filters_to_repository(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = NoteRepository(db_session)
    service = NoteService(repo)

    captured: list[tuple[str | None, str | None]] = []

    def fake_list_notes(*, q: str | None = None, label: str | None = None) -> list[Note]:
        captured.append((q, label))
        return []

    monkeypatch.setattr(repo, "list_notes", fake_list_notes)

    service.list_notes()
    service.list_notes(q="   ", label=" \t ")
    service.list_notes(q="", label="")
    service.list_notes(q="  Milch  ", label="  Einkauf  ")
    service.list_notes(q="  Milch ", label="   ")
    service.list_notes(q="   ", label=" Einkauf ")

    assert captured == [
        (None, None),
        (None, None),
        (None, None),
        ("Milch", "Einkauf"),
        ("Milch", None),
        (None, "Einkauf"),
    ]
