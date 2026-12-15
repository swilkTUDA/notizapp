"""Tests for NoteService business logic (services/note_service.py)."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from notizapp_backend.models.note import Note, NoteType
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
