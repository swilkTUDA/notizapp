"""Pydantic v2 schemas for notes and UTC timestamp normalization."""

from datetime import UTC, datetime
from typing import Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from notizapp_backend.models.note import NoteColor, NoteType
from notizapp_backend.schemas.checklist import ChecklistItemInput, ChecklistItemResponse
from notizapp_backend.services.note_rules import NoteValidationError, normalize_label_names

MAX_NOTE_TITLE_LENGTH = 200
MAX_NOTE_BODY_LENGTH = 50_000
MAX_CHECKLIST_ITEMS = 500


def _validate_note_title(value: str) -> str:
    """Trim surrounding whitespace and enforce the max-length contract."""
    trimmed = value.strip()
    if len(trimmed) > MAX_NOTE_TITLE_LENGTH:
        raise ValueError(f"Note title must be at most {MAX_NOTE_TITLE_LENGTH} characters.")
    return trimmed


def _validate_note_body(value: str | None) -> str | None:
    """Enforce the maximum body length contract on note bodies."""
    if value is not None and len(value) > MAX_NOTE_BODY_LENGTH:
        raise ValueError(f"Note body must be at most {MAX_NOTE_BODY_LENGTH} characters.")
    return value


def _validate_checklist_item_count(
    value: list[ChecklistItemInput],
) -> list[ChecklistItemInput]:
    """Enforce the maximum number of checklist items on a note."""
    if len(value) > MAX_CHECKLIST_ITEMS:
        raise ValueError(f"A note can have at most {MAX_CHECKLIST_ITEMS} checklist items.")
    return value


def _normalize_utc(value: datetime) -> datetime:
    """Attach UTC to naive datetimes and convert aware ones to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _validate_label_names(value: list[str]) -> list[str]:
    """Apply shared label rules: trim, non-empty, <=50 chars, <=5 distinct."""
    try:
        normalized = normalize_label_names(value)
    except NoteValidationError as exc:
        raise ValueError(str(exc)) from exc
    return [display for display, _key in normalized]


def _coerce_label_names(value: Any) -> Any:
    """Convert ORM ``Label`` objects or strings into a case-insensitively sorted list."""
    if value is None:
        return []
    if not isinstance(value, (list, tuple, set)):
        return value  # let pydantic raise the list_type error
    names: list[Any] = [item.name if hasattr(item, "name") else item for item in value]
    return sorted(names, key=lambda item: str(item).lower())


class NoteCreate(BaseModel):
    """Request payload for creating a new note via `/api/v1/notes`."""

    note_type: NoteType
    title: str = ""
    body: str | None = None
    items: list[ChecklistItemInput] = Field(default_factory=list)
    color: NoteColor = NoteColor.DEFAULT
    labels: list[str] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _validate_note_title(value)

    @field_validator("labels")
    @classmethod
    def validate_labels(cls, value: list[str]) -> list[str]:
        return _validate_label_names(value)

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str | None) -> str | None:
        return _validate_note_body(value)

    @field_validator("items")
    @classmethod
    def validate_items(cls, value: list[ChecklistItemInput]) -> list[ChecklistItemInput]:
        return _validate_checklist_item_count(value)

    @model_validator(mode="after")
    def validate_note_invariants(self) -> Self:
        if self.note_type is NoteType.TEXT:
            if self.items:
                raise ValueError("Text notes cannot contain checklist items.")
            has_body = self.body is not None and self.body.strip() != ""
            if not self.title and not has_body:
                raise ValueError("Text note must have a non-empty title or body.")
        elif self.note_type is NoteType.CHECKLIST:
            if self.body is not None:
                raise ValueError("Checklist notes cannot have a body.")
            if not self.title and not self.items:
                raise ValueError("Checklist note must have a non-empty title or at least one item.")
        return self


class NoteUpdate(BaseModel):
    """Partial update payload; omitted fields stay unset (see `model_fields_set`)."""

    title: str | None = None
    body: str | None = None
    items: list[ChecklistItemInput] | None = None
    color: NoteColor | None = None
    labels: list[str] | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_note_title(value)

    @field_validator("labels")
    @classmethod
    def validate_labels(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _validate_label_names(value)

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str | None) -> str | None:
        return _validate_note_body(value)

    @field_validator("items")
    @classmethod
    def validate_items(
        cls, value: list[ChecklistItemInput] | None
    ) -> list[ChecklistItemInput] | None:
        if value is None:
            return None
        return _validate_checklist_item_count(value)


class NoteResponse(BaseModel):
    """Response representation of a note (dict or ORM attribute object)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    note_type: NoteType
    title: str
    body: str | None
    items: list[ChecklistItemResponse]
    created_at: datetime
    updated_at: datetime
    color: NoteColor = NoteColor.DEFAULT
    labels: list[str] = Field(default_factory=list)

    @field_validator("created_at", "updated_at")
    @classmethod
    def normalize_timestamps_to_utc(cls, value: datetime) -> datetime:
        return _normalize_utc(value)

    @field_validator("labels", mode="before")
    @classmethod
    def coerce_labels(cls, value: Any) -> Any:
        return _coerce_label_names(value)


__all__ = [
    "NoteCreate",
    "NoteResponse",
    "NoteUpdate",
]
