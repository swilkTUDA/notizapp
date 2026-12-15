"""Pydantic v2 schemas for checklist items."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_CHECKLIST_ITEM_TEXT_LENGTH = 500


def _validate_checklist_text(value: str) -> str:
    """Trim surrounding whitespace and enforce the 1..500 character contract."""
    trimmed = value.strip()
    if not trimmed:
        raise ValueError("Checklist item text must not be empty.")
    if len(trimmed) > MAX_CHECKLIST_ITEM_TEXT_LENGTH:
        raise ValueError(
            f"Checklist item text must be at most {MAX_CHECKLIST_ITEM_TEXT_LENGTH} characters."
        )
    return trimmed


class ChecklistItemInput(BaseModel):
    """Request payload for a checklist item within `/api/v1/notes`."""

    id: UUID | None = None
    text: str
    is_checked: bool = False

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        return _validate_checklist_text(value)


class ChecklistItemPatch(BaseModel):
    """Partial update payload for an existing checklist item."""

    text: str | None = None
    is_checked: bool | None = None
    position: int | None = Field(default=None, ge=0)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_checklist_text(value)


class ChecklistItemResponse(BaseModel):
    """Response representation of a checklist item (dict or ORM attribute object)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    text: str
    is_checked: bool
    position: int


__all__ = [
    "ChecklistItemInput",
    "ChecklistItemPatch",
    "ChecklistItemResponse",
]
