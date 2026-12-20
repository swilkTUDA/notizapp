"""Unit tests for the note Pydantic v2 schemas and UTC normalization."""

from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from notizapp_backend.models.label import Label
from notizapp_backend.models.note import ChecklistItem, Note, NoteColor, NoteType
from notizapp_backend.schemas.checklist import ChecklistItemInput
from notizapp_backend.schemas.note import (
    MAX_CHECKLIST_ITEMS,
    MAX_NOTE_BODY_LENGTH,
    MAX_NOTE_TITLE_LENGTH,
    NoteCreate,
    NoteResponse,
    NoteUpdate,
)


def test_note_create_text_valid_title_and_body_whitespace_preserved() -> None:
    note = NoteCreate(note_type=NoteType.TEXT, title="  Hallo  ")
    assert note.title == "Hallo"
    assert note.body is None
    assert note.items == []

    coerced = NoteCreate.model_validate({"note_type": "text", "title": "   ", "body": "  Inhalt  "})
    assert coerced.note_type is NoteType.TEXT
    assert coerced.title == ""
    assert coerced.body == "  Inhalt  "


@pytest.mark.parametrize(
    ("title", "body"),
    [("", None), ("", ""), ("   ", "   \n\t  ")],
)
def test_note_create_text_rejects_empty_content(title: str, body: str | None) -> None:
    with pytest.raises(ValidationError):
        NoteCreate(note_type=NoteType.TEXT, title=title, body=body)


def test_note_create_text_rejects_non_empty_items_allows_empty_list() -> None:
    note = NoteCreate(note_type=NoteType.TEXT, title="Titel", items=[])
    assert note.items == []

    with pytest.raises(ValidationError):
        NoteCreate(
            note_type=NoteType.TEXT,
            title="Titel",
            items=[ChecklistItemInput(text="Milch")],
        )


def test_note_create_checklist_valid_title_or_items() -> None:
    by_title = NoteCreate(note_type=NoteType.CHECKLIST, title="  Einkauf  ")
    assert by_title.title == "Einkauf"
    assert by_title.items == []

    by_items = NoteCreate.model_validate(
        {"note_type": "checklist", "items": [{"text": "  Milch  "}]}
    )
    assert by_items.note_type is NoteType.CHECKLIST
    assert by_items.title == ""
    assert by_items.items[0].text == "Milch"


def test_note_create_checklist_rejects_empty_content() -> None:
    with pytest.raises(ValidationError):
        NoteCreate(note_type=NoteType.CHECKLIST)

    with pytest.raises(ValidationError):
        NoteCreate(note_type=NoteType.CHECKLIST, title="   ", items=[])


@pytest.mark.parametrize("body", ["Text", "", "   "])
def test_note_create_checklist_rejects_non_null_body(body: str) -> None:
    with pytest.raises(ValidationError):
        NoteCreate(note_type=NoteType.CHECKLIST, title="Einkauf", body=body)


def test_note_create_title_max_length() -> None:
    exact = "a" * MAX_NOTE_TITLE_LENGTH
    padded = "  " + exact + "  "
    assert NoteCreate(note_type=NoteType.TEXT, title=padded).title == exact

    with pytest.raises(ValidationError):
        NoteCreate(note_type=NoteType.TEXT, title="a" * (MAX_NOTE_TITLE_LENGTH + 1))


def test_note_create_default_color() -> None:
    text_note = NoteCreate(note_type=NoteType.TEXT, title="Hallo")
    assert text_note.color is NoteColor.DEFAULT

    checklist_note = NoteCreate(note_type=NoteType.CHECKLIST, title="Einkauf")
    assert checklist_note.color is NoteColor.DEFAULT


EXPECTED_NOTE_COLORS = [
    "default",
    "yellow",
    "green",
    "blue",
    "pink",
    "orange",
    "purple",
    "teal",
]


def test_note_color_enum_exposes_exactly_eight_contract_keys() -> None:
    """Issue #129: NoteColor keeps every pre-existing key and adds orange, purple, teal."""
    assert len(NoteColor) == 8
    assert [color.value for color in NoteColor] == EXPECTED_NOTE_COLORS

    with pytest.raises(ValidationError):
        NoteCreate.model_validate({"note_type": "text", "title": "x", "color": "invalid"})


@pytest.mark.parametrize("color", EXPECTED_NOTE_COLORS)
def test_note_create_and_update_preserve_all_eight_contract_colors(color: str) -> None:
    created = NoteCreate.model_validate({"note_type": "text", "title": "x", "color": color})
    assert created.color is NoteColor(color)
    assert created.color.value == color

    updated = NoteUpdate.model_validate({"color": color})
    assert updated.color is NoteColor(color)
    assert updated.color.value == color


@pytest.mark.parametrize("color", list(NoteColor))
def test_note_create_accepts_all_valid_colors(color: NoteColor) -> None:
    direct = NoteCreate(note_type=NoteType.TEXT, title="Hallo", color=color)
    assert direct.color is color

    coerced = NoteCreate.model_validate(
        {"note_type": "text", "title": "Hallo", "color": color.value}
    )
    assert coerced.color is color


@pytest.mark.parametrize("invalid_color", ["invalid", "", "YELLOW", None])
def test_note_create_rejects_invalid_color(invalid_color: str | None) -> None:
    with pytest.raises(ValidationError):
        NoteCreate.model_validate({"note_type": "text", "title": "Hallo", "color": invalid_color})


def test_note_update_trims_title_and_tracks_model_fields_set() -> None:
    empty = NoteUpdate()
    assert empty.model_fields_set == set()

    trimmed = NoteUpdate(title="  Neu  ")
    assert trimmed.title == "Neu"
    assert trimmed.model_fields_set == {"title"}

    cleared = NoteUpdate(title="   ")
    assert cleared.title == ""
    assert cleared.model_fields_set == {"title"}

    explicit_body = NoteUpdate(body=None)
    assert explicit_body.body is None
    assert explicit_body.model_fields_set == {"body"}

    explicit_items = NoteUpdate(items=[])
    assert explicit_items.items == []
    assert explicit_items.model_fields_set == {"items"}

    explicit_none_title = NoteUpdate(title=None)
    assert explicit_none_title.title is None
    assert explicit_none_title.model_fields_set == {"title"}

    with pytest.raises(ValidationError):
        NoteUpdate(title="a" * (MAX_NOTE_TITLE_LENGTH + 1))


def test_note_update_color_omitted_and_none() -> None:
    empty = NoteUpdate()
    assert empty.color is None
    assert "color" not in empty.model_fields_set

    explicit_none = NoteUpdate(color=None)
    assert explicit_none.color is None
    assert explicit_none.model_fields_set == {"color"}


@pytest.mark.parametrize("color", list(NoteColor))
def test_note_update_accepts_all_valid_colors(color: NoteColor) -> None:
    direct = NoteUpdate(color=color)
    assert direct.color is color
    assert direct.model_fields_set == {"color"}

    coerced = NoteUpdate.model_validate({"color": color.value})
    assert coerced.color is color
    assert coerced.model_fields_set == {"color"}


@pytest.mark.parametrize("invalid_color", ["invalid", "", "YELLOW"])
def test_note_update_rejects_invalid_color(invalid_color: str) -> None:
    with pytest.raises(ValidationError):
        NoteUpdate.model_validate({"color": invalid_color})


def test_note_response_utc_normalization_naive_and_aware() -> None:
    def make_response(created_at: datetime, updated_at: datetime) -> NoteResponse:
        return NoteResponse(
            id=uuid4(),
            note_type=NoteType.TEXT,
            title="Hallo",
            body=None,
            items=[],
            created_at=created_at,
            updated_at=updated_at,
        )

    naive = make_response(datetime(2026, 1, 15, 10, 30), datetime(2026, 1, 15, 10, 30))
    assert naive.created_at == datetime(2026, 1, 15, 10, 30, tzinfo=UTC)
    assert naive.created_at.tzinfo is UTC
    assert naive.updated_at.tzinfo is UTC

    offset = timezone(timedelta(hours=2))
    aware = make_response(
        datetime(2026, 1, 15, 12, 30, tzinfo=offset),
        datetime(2026, 1, 15, 12, 30, tzinfo=offset),
    )
    assert aware.created_at == datetime(2026, 1, 15, 10, 30, tzinfo=UTC)
    assert aware.created_at.tzinfo is UTC
    assert aware.updated_at == datetime(2026, 1, 15, 10, 30, tzinfo=UTC)

    utc_aware = make_response(
        datetime(2026, 1, 15, 10, 30, tzinfo=UTC),
        datetime(2026, 1, 15, 10, 30, tzinfo=UTC),
    )
    assert utc_aware.created_at.tzinfo is UTC
    assert utc_aware.created_at == datetime(2026, 1, 15, 10, 30, tzinfo=UTC)


def test_note_response_from_sqlite_orm_note_with_items(db_session: Session) -> None:
    note = Note(note_type=NoteType.CHECKLIST.value, title="Einkauf", body=None)
    note.items = [
        ChecklistItem(text="Milch", is_checked=False, position=0),
        ChecklistItem(text="Brot", is_checked=True, position=1),
    ]
    db_session.add(note)
    db_session.flush()
    note_id = note.id
    db_session.commit()

    db_session.expire_all()
    reloaded = db_session.get(Note, note_id)
    assert reloaded is not None

    response = NoteResponse.model_validate(reloaded)
    assert response.id == note_id
    assert response.note_type is NoteType.CHECKLIST
    assert response.title == "Einkauf"
    assert response.body is None
    assert response.created_at.tzinfo is UTC
    assert response.updated_at.tzinfo is UTC
    assert [(item.text, item.position, item.is_checked) for item in response.items] == [
        ("Milch", 0, False),
        ("Brot", 1, True),
    ]
    dumped = response.model_dump()
    assert dumped["items"][0]["text"] == "Milch"
    assert dumped["items"][1]["text"] == "Brot"


def test_note_response_reads_orm_color_and_serializes(db_session: Session) -> None:
    default_note = Note(note_type=NoteType.TEXT.value, title="Standard", body="Text")
    colored_note = Note(
        note_type=NoteType.TEXT.value,
        title="Pink",
        body="Text",
        color=NoteColor.PINK.value,
    )
    db_session.add_all([default_note, colored_note])
    db_session.flush()
    default_id = default_note.id
    colored_id = colored_note.id
    db_session.commit()

    db_session.expire_all()
    reloaded_default = db_session.get(Note, default_id)
    reloaded_colored = db_session.get(Note, colored_id)
    assert reloaded_default is not None
    assert reloaded_colored is not None

    default_response = NoteResponse.model_validate(reloaded_default)
    assert default_response.color is NoteColor.DEFAULT
    assert default_response.model_dump(mode="json")["color"] == "default"

    colored_response = NoteResponse.model_validate(reloaded_colored)
    assert colored_response.color is NoteColor.PINK
    assert colored_response.model_dump(mode="json")["color"] == "pink"


@pytest.mark.parametrize("invalid_color", ["invalid", "", "YELLOW", None])
def test_note_response_rejects_invalid_color(invalid_color: str | None) -> None:
    with pytest.raises(ValidationError):
        NoteResponse.model_validate(
            {
                "id": uuid4(),
                "note_type": "text",
                "title": "Hallo",
                "body": None,
                "items": [],
                "created_at": datetime(2026, 1, 15, 10, 30, tzinfo=UTC),
                "updated_at": datetime(2026, 1, 15, 10, 30, tzinfo=UTC),
                "color": invalid_color,
            }
        )


def test_note_create_labels_default_empty() -> None:
    note = NoteCreate(note_type=NoteType.TEXT, title="Hallo")
    assert note.labels == []
    assert "labels" not in note.model_fields_set


def test_note_create_accepts_up_to_five_labels() -> None:
    five = NoteCreate(note_type=NoteType.TEXT, title="Hallo", labels=["a", "b", "c", "d", "e"])
    assert five.labels == ["a", "b", "c", "d", "e"]

    trimmed = NoteCreate(note_type=NoteType.TEXT, title="Hallo", labels=["  Arbeit  "])
    assert trimmed.labels == ["Arbeit"]


def test_note_create_labels_case_insensitive_dedup() -> None:
    note = NoteCreate(
        note_type=NoteType.TEXT,
        title="Hallo",
        labels=["Work", "work", " WORK ", "Home"],
    )
    assert note.labels == ["Work", "Home"]


def test_note_create_labels_six_with_duplicate_is_valid() -> None:
    note = NoteCreate(
        note_type=NoteType.TEXT,
        title="Hallo",
        labels=["a", "b", "c", "d", "e", "A"],
    )
    assert note.labels == ["a", "b", "c", "d", "e"]


def test_note_create_label_max_length() -> None:
    exact = NoteCreate(note_type=NoteType.TEXT, title="Hallo", labels=["x" * 50])
    assert exact.labels == ["x" * 50]

    with pytest.raises(ValidationError):
        NoteCreate(note_type=NoteType.TEXT, title="Hallo", labels=["x" * 51])


@pytest.mark.parametrize(
    "labels",
    [[""], ["   "], ["x" * 51], ["a", "b", "c", "d", "e", "f"]],
)
def test_note_create_rejects_invalid_labels(labels: list[str]) -> None:
    with pytest.raises(ValidationError):
        NoteCreate.model_validate({"note_type": "text", "title": "Hallo", "labels": labels})


def test_note_update_labels_omitted_and_none() -> None:
    empty = NoteUpdate()
    assert empty.labels is None
    assert "labels" not in empty.model_fields_set

    explicit_none = NoteUpdate(labels=None)
    assert explicit_none.labels is None
    assert explicit_none.model_fields_set == {"labels"}


def test_note_update_labels_valid_and_dedup() -> None:
    cleared = NoteUpdate(labels=[])
    assert cleared.labels == []
    assert cleared.model_fields_set == {"labels"}

    deduped = NoteUpdate(labels=["Work", "work"])
    assert deduped.labels == ["Work"]
    assert deduped.model_fields_set == {"labels"}


@pytest.mark.parametrize(
    "labels",
    [[""], ["   "], ["x" * 51], ["a", "b", "c", "d", "e", "f"]],
)
def test_note_update_rejects_invalid_labels(labels: list[str]) -> None:
    with pytest.raises(ValidationError):
        NoteUpdate.model_validate({"labels": labels})


def _note_response_dict(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "id": uuid4(),
        "note_type": "text",
        "title": "Hallo",
        "body": None,
        "items": [],
        "created_at": datetime(2026, 1, 15, 10, 30, tzinfo=UTC),
        "updated_at": datetime(2026, 1, 15, 10, 30, tzinfo=UTC),
    }
    payload.update(overrides)
    return payload


def test_note_response_labels_from_strings_sorted() -> None:
    response = NoteResponse.model_validate(_note_response_dict(labels=["beta", "Alpha", "gamma"]))
    assert response.labels == ["Alpha", "beta", "gamma"]

    omitted = NoteResponse.model_validate(_note_response_dict())
    assert omitted.labels == []


def test_note_response_labels_from_objects_with_name() -> None:
    response = NoteResponse.model_validate(
        _note_response_dict(
            labels=[SimpleNamespace(name="beta"), SimpleNamespace(name="Alpha")],
        )
    )
    assert response.labels == ["Alpha", "beta"]


def test_note_response_model_validate_orm_note_with_labels(db_session: Session) -> None:
    note = Note(note_type=NoteType.TEXT.value, title="Hallo", body="Text")
    note.labels = [
        Label(name="beta", normalized_name="beta"),
        Label(name="Alpha", normalized_name="alpha"),
    ]
    db_session.add(note)
    db_session.flush()
    note_id = note.id
    db_session.commit()

    db_session.expire_all()
    reloaded = db_session.get(Note, note_id)
    assert reloaded is not None

    response = NoteResponse.model_validate(reloaded)
    assert response.labels == ["Alpha", "beta"]

    dumped = response.model_dump()
    assert dumped["labels"] == ["Alpha", "beta"]
    assert all(isinstance(name, str) for name in dumped["labels"])


def test_note_create_body_max_length() -> None:
    exact = "a" * MAX_NOTE_BODY_LENGTH
    assert NoteCreate(note_type=NoteType.TEXT, title="Titel", body=exact).body == exact

    with pytest.raises(ValidationError):
        NoteCreate(note_type=NoteType.TEXT, title="Titel", body="a" * (MAX_NOTE_BODY_LENGTH + 1))


def test_note_create_items_max_count() -> None:
    exact_items = [ChecklistItemInput(text="Punkt") for _ in range(MAX_CHECKLIST_ITEMS)]
    assert (
        len(NoteCreate(note_type=NoteType.CHECKLIST, title="Liste", items=exact_items).items)
        == MAX_CHECKLIST_ITEMS
    )

    with pytest.raises(ValidationError):
        NoteCreate(
            note_type=NoteType.CHECKLIST,
            title="Liste",
            items=[ChecklistItemInput(text="Punkt") for _ in range(MAX_CHECKLIST_ITEMS + 1)],
        )


def test_note_update_body_max_length() -> None:
    exact = "a" * MAX_NOTE_BODY_LENGTH
    assert NoteUpdate(body=exact).body == exact

    with pytest.raises(ValidationError):
        NoteUpdate(body="a" * (MAX_NOTE_BODY_LENGTH + 1))


def test_note_update_items_max_count() -> None:
    exact_items = [ChecklistItemInput(text="Punkt") for _ in range(MAX_CHECKLIST_ITEMS)]
    assert len(NoteUpdate(items=exact_items).items) == MAX_CHECKLIST_ITEMS

    with pytest.raises(ValidationError):
        NoteUpdate(items=[ChecklistItemInput(text="Punkt") for _ in range(MAX_CHECKLIST_ITEMS + 1)])


def test_note_response_allows_oversized_body() -> None:
    """NoteResponse carries no length limit so pre-existing large notes stay readable."""
    now = datetime.now(UTC)
    oversized = "a" * (MAX_NOTE_BODY_LENGTH + 1)
    response = NoteResponse(
        id=uuid4(),
        note_type=NoteType.TEXT,
        title="Legacy",
        body=oversized,
        items=[],
        created_at=now,
        updated_at=now,
    )
    assert response.body == oversized
