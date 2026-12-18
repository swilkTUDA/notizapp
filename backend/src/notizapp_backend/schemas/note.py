"""Pydantic v2 schemas for notes and UTC timestamp normalization."""

from datetime import UTC, datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from notizapp_backend.models.note import NoteColor, NoteType
from notizapp_backend.schemas.checklist import ChecklistItemInput, ChecklistItemResponse

MAX_NOTE_TITLE_LENGTH = 200


def _validate_note_title(value: str) -> str:
    """Trim surrounding whitespace and enforce the max-length contract."""
    trimmed = value.strip()
    if len(trimmed) > MAX_NOTE_TITLE_LENGTH:
        raise ValueError(f"Note title must be at most {MAX_NOTE_TITLE_LENGTH} characters.")
    return trimmed


def _normalize_utc(value: datetime) -> datetime:
    """Attach UTC to naive datetimes and convert aware ones to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class NoteCreate(BaseModel):
    """Request payload for creating a new note via `/api/v1/notes`."""

    note_type: NoteType
    title: str = ""
    body: str | None = None
    items: list[ChecklistItemInput] = Field(default_factory=list)
    color: NoteColor = NoteColor.DEFAULT

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _validate_note_title(value)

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

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_note_title(value)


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

    @field_validator("created_at", "updated_at")
    @classmethod
    def normalize_timestamps_to_utc(cls, value: datetime) -> datetime:
        return _normalize_utc(value)


__all__ = [
    "NoteCreate",
    "NoteResponse",
    "NoteUpdate",
]
