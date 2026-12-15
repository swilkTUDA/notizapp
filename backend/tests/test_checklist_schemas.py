"""Unit tests for the checklist item Pydantic v2 schemas."""

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from notizapp_backend.schemas.checklist import (
    MAX_CHECKLIST_ITEM_TEXT_LENGTH,
    ChecklistItemInput,
    ChecklistItemPatch,
    ChecklistItemResponse,
)


def test_checklist_item_input_defaults_and_trimming() -> None:
    item = ChecklistItemInput(text="  Milch  ")
    assert item.text == "Milch"
    assert item.id is None
    assert item.is_checked is False

    trimmed = ChecklistItemInput(text="\t Brot \n")
    assert trimmed.text == "Brot"


def test_checklist_item_input_accepts_explicit_id_and_checked() -> None:
    item_id = uuid4()
    item = ChecklistItemInput(id=item_id, text="Brot", is_checked=True)
    assert isinstance(item.id, UUID)
    assert item.id == item_id
    assert item.is_checked is True

    parsed = ChecklistItemInput.model_validate({"id": str(item_id), "text": "Brot"})
    assert parsed.id == item_id
    assert parsed.is_checked is False


def test_checklist_item_input_accepts_boundary_lengths() -> None:
    assert ChecklistItemInput(text="a").text == "a"

    exact = "a" * MAX_CHECKLIST_ITEM_TEXT_LENGTH
    assert ChecklistItemInput(text=exact).text == exact

    padded = "  " + exact + "  "
    assert ChecklistItemInput(text=padded).text == exact


@pytest.mark.parametrize("raw_text", ["", "   ", "\t\n ", "a" * 501])
def test_checklist_item_input_rejects_blank_and_too_long_text(raw_text: str) -> None:
    with pytest.raises(ValidationError):
        ChecklistItemInput(text=raw_text)

    with pytest.raises(ValidationError):
        ChecklistItemInput.model_validate({})


def test_checklist_item_patch_defaults_to_all_none() -> None:
    patch = ChecklistItemPatch()
    assert patch.text is None
    assert patch.is_checked is None
    assert patch.position is None

    explicit = ChecklistItemPatch(text=None, is_checked=None, position=None)
    assert explicit.text is None
    assert explicit.is_checked is None
    assert explicit.position is None


def test_checklist_item_patch_trims_valid_text_and_accepts_valid_position() -> None:
    patch = ChecklistItemPatch(text="  Eier  ", is_checked=True, position=0)
    assert patch.text == "Eier"
    assert patch.is_checked is True
    assert patch.position == 0

    assert ChecklistItemPatch(position=3).position == 3


@pytest.mark.parametrize("raw_text", ["", "  ", "\t\n", "a" * 501])
def test_checklist_item_patch_rejects_invalid_text_and_negative_position(
    raw_text: str,
) -> None:
    with pytest.raises(ValidationError):
        ChecklistItemPatch(text=raw_text)

    with pytest.raises(ValidationError):
        ChecklistItemPatch(position=-1)


def test_checklist_item_response_from_attributes() -> None:
    item_id = uuid4()
    obj = SimpleNamespace(id=item_id, text="Milch", is_checked=True, position=2)
    response = ChecklistItemResponse.model_validate(obj)
    assert response.id == item_id
    assert response.text == "Milch"
    assert response.is_checked is True
    assert response.position == 2
    assert response.model_dump() == {
        "id": item_id,
        "text": "Milch",
        "is_checked": True,
        "position": 2,
    }

    from_dict = ChecklistItemResponse.model_validate(
        {"id": str(item_id), "text": "Milch", "is_checked": True, "position": 2}
    )
    assert from_dict.id == item_id
    assert from_dict.model_dump() == response.model_dump()
