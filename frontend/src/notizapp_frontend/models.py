"""Frontend DTOs and typed HTTP exceptions for the /api/v1/notes contract."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Self

__all__ = [
    "ApiValidationError",
    "BackendUnavailableError",
    "ChecklistItemDTO",
    "NoteDTO",
    "NoteNotFoundError",
]


class BackendUnavailableError(Exception):
    """Raised when the backend API cannot be reached or returns a server error."""


class ApiValidationError(Exception):
    """Raised when the backend rejects a request with a validation error (400/422)."""

    detail: str

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NoteNotFoundError(Exception):
    """Raised when a requested note or checklist item does not exist (404)."""


def _require_str(data: Mapping[str, Any], key: str) -> str:
    value = data[key]
    if not isinstance(value, str):
        raise TypeError(f"Field {key!r} must be a str, got {type(value).__name__}")
    return value


def _optional_str(data: Mapping[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is not None and not isinstance(value, str):
        raise TypeError(f"Field {key!r} must be a str or None, got {type(value).__name__}")
    return value


def _require_bool(data: Mapping[str, Any], key: str) -> bool:
    value = data[key]
    if not isinstance(value, bool):
        raise TypeError(f"Field {key!r} must be a bool, got {type(value).__name__}")
    return value


def _require_int(data: Mapping[str, Any], key: str) -> int:
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"Field {key!r} must be an int, got {type(value).__name__}")
    return value


def _parse_note_type(data: Mapping[str, Any]) -> Literal["text", "checklist"]:
    value = data["note_type"]
    if value == "text":
        return "text"
    if value == "checklist":
        return "checklist"
    raise ValueError(f"Unsupported note_type: {value!r}")


@dataclass(frozen=True)
class ChecklistItemDTO:
    """Frontend DTO representing a single checklist item."""

    id: str
    text: str
    is_checked: bool
    position: int

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Build a ChecklistItemDTO from a JSON-decoded mapping."""
        return cls(
            id=_require_str(data, "id"),
            text=_require_str(data, "text"),
            is_checked=_require_bool(data, "is_checked"),
            position=_require_int(data, "position"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary for Dash dcc.Store."""
        return {
            "id": self.id,
            "text": self.text,
            "is_checked": self.is_checked,
            "position": self.position,
        }


def _parse_items(data: Mapping[str, Any]) -> tuple[ChecklistItemDTO, ...]:
    raw_items = data.get("items", ())
    if not isinstance(raw_items, (list, tuple)):
        raise TypeError(f"Field 'items' must be a list or tuple, got {type(raw_items).__name__}")
    parsed: list[ChecklistItemDTO] = []
    for raw_item in raw_items:
        if not isinstance(raw_item, Mapping):
            raise TypeError(
                f"Each element of 'items' must be a mapping, got {type(raw_item).__name__}"
            )
        parsed.append(ChecklistItemDTO.from_dict(raw_item))
    return tuple(parsed)


def _parse_color(data: Mapping[str, Any]) -> str:
    value = data.get("color")
    if value is None:
        return "default"
    if not isinstance(value, str):
        raise TypeError(f"Field 'color' must be a str, got {type(value).__name__}")
    return value


def _parse_labels(data: Mapping[str, Any]) -> list[str]:
    value = data.get("labels")
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise TypeError(f"Field 'labels' must be a list, got {type(value).__name__}")
    labels: list[str] = []
    for entry in value:
        if not isinstance(entry, str):
            raise TypeError(f"Each element of 'labels' must be a str, got {type(entry).__name__}")
        labels.append(entry)
    return labels


@dataclass(frozen=True)
class NoteDTO:
    """Frontend DTO representing a text or checklist note."""

    id: str
    note_type: Literal["text", "checklist"]
    title: str
    body: str | None
    items: tuple[ChecklistItemDTO, ...]
    created_at: str
    updated_at: str
    color: str = "default"
    labels: list[str] = field(default_factory=list)

    def __hash__(self) -> int:
        # `labels` is a mutable list, so the dataclass-generated field hash would
        # raise TypeError; hash it as a tuple to keep frozen DTOs hashable.
        return hash(
            (
                self.id,
                self.note_type,
                self.title,
                self.body,
                self.items,
                self.created_at,
                self.updated_at,
                self.color,
                tuple(self.labels),
            )
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Build a NoteDTO from a JSON-decoded mapping."""
        return cls(
            id=_require_str(data, "id"),
            note_type=_parse_note_type(data),
            title=_require_str(data, "title"),
            body=_optional_str(data, "body"),
            items=_parse_items(data),
            created_at=_require_str(data, "created_at"),
            updated_at=_require_str(data, "updated_at"),
            color=_parse_color(data),
            labels=_parse_labels(data),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary for Dash dcc.Store."""
        return {
            "id": self.id,
            "note_type": self.note_type,
            "title": self.title,
            "body": self.body,
            "items": [item.to_dict() for item in self.items],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "color": self.color,
            "labels": list(self.labels),
        }
