"""Tests for frontend DTOs and typed HTTP exceptions (issues #14 and #76)."""

import ast
import dataclasses
import inspect
import json
from pathlib import Path
from typing import Any

import pytest

import notizapp_frontend.models as models
from notizapp_frontend.models import (
    ApiValidationError,
    BackendUnavailableError,
    ChecklistItemDTO,
    NoteDTO,
    NoteNotFoundError,
)

VALID_TEXT_NOTE: dict[str, Any] = {
    "id": "note-1",
    "note_type": "text",
    "title": "Hallo",
    "body": "Ein Text",
    "items": [],
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-02T00:00:00Z",
    "color": "default",
    "labels": [],
}

VALID_ITEM: dict[str, Any] = {
    "id": "item-1",
    "text": "Milch kaufen",
    "is_checked": False,
    "position": 0,
}

VALID_CHECKLIST_NOTE: dict[str, Any] = {
    "id": "note-2",
    "note_type": "checklist",
    "title": "Einkaufsliste",
    "body": None,
    "items": [
        {
            "id": "item-1",
            "text": "Milch kaufen",
            "is_checked": False,
            "position": 0,
        },
        {
            "id": "item-2",
            "text": "Brot kaufen",
            "is_checked": True,
            "position": 1,
        },
    ],
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-03T00:00:00Z",
    "color": "default",
    "labels": [],
}


def test_exceptions_hierarchy_and_api_validation_error_detail() -> None:
    assert issubclass(BackendUnavailableError, Exception)
    assert issubclass(ApiValidationError, Exception)
    assert issubclass(NoteNotFoundError, Exception)

    exc = ApiValidationError("Titel darf nicht leer sein")
    assert exc.detail == "Titel darf nicht leer sein"
    assert str(exc) == "Titel darf nicht leer sein"


def test_checklist_item_dto_round_trip_and_frozen() -> None:
    dto = ChecklistItemDTO.from_dict(VALID_ITEM)
    assert ChecklistItemDTO.from_dict(dto.to_dict()) == dto
    assert dto.to_dict() == VALID_ITEM

    with pytest.raises(dataclasses.FrozenInstanceError):
        dto.text = "geändert"  # type: ignore[misc]
    assert isinstance(hash(dto), int)


def test_note_dto_text_note_round_trip_and_json_serializable() -> None:
    dto = NoteDTO.from_dict(VALID_TEXT_NOTE)
    serialized = dto.to_dict()
    assert serialized == VALID_TEXT_NOTE

    json_round_tripped = json.loads(json.dumps(serialized))
    assert json_round_tripped == VALID_TEXT_NOTE
    assert NoteDTO.from_dict(json_round_tripped) == dto


def test_note_dto_checklist_note_round_trip_with_nested_items() -> None:
    dto = NoteDTO.from_dict(VALID_CHECKLIST_NOTE)
    assert isinstance(dto.items, tuple)
    assert all(isinstance(item, ChecklistItemDTO) for item in dto.items)
    assert len(dto.items) == 2
    assert dto.items[0].is_checked is False
    assert dto.items[0].position == 0
    assert dto.items[1].is_checked is True
    assert dto.items[1].position == 1
    assert dto.body is None

    serialized = dto.to_dict()
    assert isinstance(serialized["items"], list)
    assert all(isinstance(item, dict) for item in serialized["items"])
    assert NoteDTO.from_dict(serialized) == dto
    assert serialized == VALID_CHECKLIST_NOTE


def test_note_dto_defaults_missing_optional_body_and_items() -> None:
    payload = {
        "id": "note-3",
        "note_type": "text",
        "title": "Nur Titel",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
    }
    dto = NoteDTO.from_dict(payload)
    assert dto.body is None
    assert dto.items == ()


def test_note_dto_defaults_color_and_labels_when_constructed_or_parsed_without_them() -> None:
    payload = {
        key: value for key, value in VALID_TEXT_NOTE.items() if key not in ("color", "labels")
    }
    parsed = NoteDTO.from_dict(payload)
    assert parsed.color == "default"
    assert parsed.labels == []

    constructed = NoteDTO(
        id="note-4",
        note_type="text",
        title="Ohne Farbe",
        body=None,
        items=(),
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )
    assert constructed.color == "default"
    assert constructed.labels == []


def test_note_dto_round_trip_preserves_explicit_color_and_labels() -> None:
    payload = {**VALID_TEXT_NOTE, "color": "green", "labels": ["Arbeit", "Privat"]}
    dto = NoteDTO.from_dict(payload)
    assert dto.color == "green"
    assert dto.labels == ["Arbeit", "Privat"]

    serialized = dto.to_dict()
    assert serialized["color"] == "green"
    assert serialized["labels"] == ["Arbeit", "Privat"]

    json_round_tripped = json.loads(json.dumps(serialized))
    assert json_round_tripped == serialized
    assert NoteDTO.from_dict(serialized) == dto
    assert NoteDTO.from_dict(json_round_tripped) == dto


@pytest.mark.parametrize("color", [123, True, [], {}])
def test_note_dto_from_dict_rejects_invalid_color(color: Any) -> None:
    payload = {**VALID_TEXT_NOTE, "color": color}
    with pytest.raises(TypeError):
        NoteDTO.from_dict(payload)


@pytest.mark.parametrize("labels", ["rot", 5, {"name": "Arbeit"}])
def test_note_dto_from_dict_rejects_invalid_labels(labels: Any) -> None:
    payload = {**VALID_TEXT_NOTE, "labels": labels}
    with pytest.raises(TypeError):
        NoteDTO.from_dict(payload)


@pytest.mark.parametrize("labels", [["ok", 123], [None], [True], [["nested"]]])
def test_note_dto_from_dict_rejects_non_str_label_elements(labels: Any) -> None:
    payload = {**VALID_TEXT_NOTE, "labels": labels}
    with pytest.raises(TypeError):
        NoteDTO.from_dict(payload)


def test_note_dto_is_frozen_and_hashable() -> None:
    dto = NoteDTO.from_dict(VALID_TEXT_NOTE)
    with pytest.raises(dataclasses.FrozenInstanceError):
        dto.title = "geändert"  # type: ignore[misc]

    checklist_dto = NoteDTO.from_dict(VALID_CHECKLIST_NOTE)
    unique = {checklist_dto, dto}
    assert len(unique) == 2
    assert checklist_dto in unique


@pytest.mark.parametrize("note_type", ["markdown", "", None, 123])
def test_note_dto_from_dict_rejects_invalid_note_type(note_type: Any) -> None:
    payload = {**VALID_TEXT_NOTE, "note_type": note_type}
    with pytest.raises(ValueError):
        NoteDTO.from_dict(payload)


@pytest.mark.parametrize("position", [True, False, "0"])
def test_checklist_item_dto_from_dict_rejects_bool_position_and_wrong_types(
    position: Any,
) -> None:
    payload = {**VALID_ITEM, "position": position}
    with pytest.raises(TypeError):
        ChecklistItemDTO.from_dict(payload)


@pytest.mark.parametrize("is_checked", [1, 0, "true"])
def test_checklist_item_dto_from_dict_rejects_non_bool_is_checked(
    is_checked: Any,
) -> None:
    payload = {**VALID_ITEM, "is_checked": is_checked}
    with pytest.raises(TypeError):
        ChecklistItemDTO.from_dict(payload)


@pytest.mark.parametrize(("key", "value"), [("id", 123), ("text", None)])
def test_checklist_item_dto_from_dict_rejects_wrong_field_types(key: str, value: Any) -> None:
    payload = {**VALID_ITEM, key: value}
    with pytest.raises(TypeError):
        ChecklistItemDTO.from_dict(payload)


@pytest.mark.parametrize("missing_key", ["id", "text", "is_checked", "position"])
def test_checklist_item_dto_from_dict_rejects_missing_keys(missing_key: str) -> None:
    payload = {key: value for key, value in VALID_ITEM.items() if key != missing_key}
    with pytest.raises(KeyError):
        ChecklistItemDTO.from_dict(payload)


@pytest.mark.parametrize("missing_key", ["id", "note_type", "title", "created_at", "updated_at"])
def test_note_dto_from_dict_rejects_missing_required_keys(missing_key: str) -> None:
    payload = {key: value for key, value in VALID_TEXT_NOTE.items() if key != missing_key}
    with pytest.raises(KeyError):
        NoteDTO.from_dict(payload)


@pytest.mark.parametrize("body", [123, True, []])
def test_note_dto_from_dict_rejects_invalid_body(body: Any) -> None:
    payload = {**VALID_TEXT_NOTE, "body": body}
    with pytest.raises(TypeError):
        NoteDTO.from_dict(payload)


@pytest.mark.parametrize("items", ["not-a-list", None, 5, {"id": "x"}])
def test_note_dto_from_dict_rejects_invalid_items(items: Any) -> None:
    payload = {**VALID_CHECKLIST_NOTE, "items": items}
    with pytest.raises(TypeError):
        NoteDTO.from_dict(payload)


@pytest.mark.parametrize("bad_element", ["item", 42, None, ["nested"]])
def test_note_dto_from_dict_rejects_non_mapping_item_elements(bad_element: Any) -> None:
    payload = {**VALID_CHECKLIST_NOTE, "items": [bad_element]}
    with pytest.raises(TypeError):
        NoteDTO.from_dict(payload)


def test_models_has_zero_backend_imports() -> None:
    source = inspect.getsource(models)
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("notizapp_backend")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert not module.startswith("notizapp_backend")
    # Sanity check: the source file actually exists on disk at the expected path.
    module_path = Path(models.__file__).resolve()
    assert module_path == Path(__file__).parents[1] / "src" / "notizapp_frontend" / "models.py"
