"""Pure draft checklist and note validation helpers shared by Dash callbacks (issue #18).

All functions in this module are pure and strictly typed: they never mutate their
inputs, never import Dash, and never import from ``notizapp_backend`` (see ADR-0003).
The returned payload dictionaries match the field names of the backend
``NoteCreate``/``ChecklistItemInput`` schemas and ``NotizappClient``.
"""

from typing import Any, Final, Literal

__all__ = [
    "EMPTY_NOTE_ERROR",
    "ITEM_TEXT_TOO_LONG_ERROR",
    "MAX_CHECKLIST_ITEM_LENGTH",
    "STALE_NOTE_ERROR",
    "add_draft_item",
    "move_draft_item",
    "remove_draft_item",
    "sync_draft_inputs",
    "validate_note_draft",
]

EMPTY_NOTE_ERROR: Final[str] = "Bitte geben Sie einen Titel oder Inhalt ein."
STALE_NOTE_ERROR: Final[str] = "Diese Notiz existiert nicht mehr. Die Ansicht wurde aktualisiert."
MAX_CHECKLIST_ITEM_LENGTH: Final[int] = 500
ITEM_TEXT_TOO_LONG_ERROR: Final[str] = (
    f"Checklistenpunkte dürfen maximal {MAX_CHECKLIST_ITEM_LENGTH} Zeichen lang sein."
)


def sync_draft_inputs(
    items: list[dict[str, Any]],
    texts: list[str | None],
    checks: list[bool | None],
) -> list[dict[str, Any]]:
    """Synchronize draft checklist entries with the latest Dash UI input arrays.

    Returns a new list of new dicts; the input list and its dicts are never
    mutated. Existing ``id`` values are preserved, ``None`` texts become ``""``
    and ``None`` checks become ``False``. Shorter input arrays fall back to the
    existing item values; extra entries beyond ``len(items)`` are ignored.
    """
    synced: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        raw_text = texts[index] if index < len(texts) else item.get("text")
        text = str(raw_text or "")
        raw_check = checks[index] if index < len(checks) else item.get("is_checked", False)
        checked = bool(raw_check)
        synced.append(
            {
                "id": item.get("id"),
                "text": text,
                "is_checked": checked,
            }
        )
    return synced


def add_draft_item(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return a new list of copied items with one blank draft item appended."""
    return [dict(item) for item in items] + [{"id": None, "text": "", "is_checked": False}]


def move_draft_item(
    items: list[dict[str, Any]],
    index: int,
    delta: int,
) -> list[dict[str, Any]]:
    """Return a new list with the item at ``index`` moved by ``delta``.

    Out-of-range indices and ``delta == 0`` are safe no-ops; the target index is
    clamped to ``[0, len(items) - 1]`` so negative indices never wrap around.
    """
    copied = [dict(item) for item in items]
    if not copied or index < 0 or index >= len(copied) or delta == 0:
        return copied
    target = max(0, min(len(copied) - 1, index + delta))
    if target == index:
        return copied
    moved = copied.pop(index)
    copied.insert(target, moved)
    return copied


def remove_draft_item(
    items: list[dict[str, Any]],
    index: int,
) -> list[dict[str, Any]]:
    """Return a new list without the item at ``index``; out-of-range is a no-op."""
    if index < 0 or index >= len(items):
        return [dict(item) for item in items]
    return [dict(item) for i, item in enumerate(items) if i != index]


def validate_note_draft(
    note_type: Literal["text", "checklist"],
    title: str | None,
    body: str | None,
    items: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    """Validate a note draft and build its normalized API payload.

    Returns ``(payload, None)`` when valid, otherwise ``(None, error_message)``.
    Titles and checklist item texts are trimmed; blank checklist rows are
    dropped. The empty-note rule mirrors the backend service
    ``ensure_note_not_empty``: a note needs a non-empty trimmed title or at
    least one non-empty body (text notes) / item (checklist notes).
    """
    normalized_title = (title or "").strip()

    if note_type == "text":
        normalized_body = (body or "").strip()
        if not normalized_title and not normalized_body:
            return (None, EMPTY_NOTE_ERROR)
        payload: dict[str, Any] = {
            "note_type": "text",
            "title": normalized_title,
            "body": normalized_body,
            "items": [],
        }
        return (payload, None)

    normalized_items: list[dict[str, Any]] = []
    for item in items:
        raw_text = item.get("text")
        trimmed_text = raw_text.strip() if isinstance(raw_text, str) else ""
        if not trimmed_text:
            continue
        if len(trimmed_text) > MAX_CHECKLIST_ITEM_LENGTH:
            return (None, ITEM_TEXT_TOO_LONG_ERROR)
        normalized_items.append(
            {
                "id": item.get("id"),
                "text": trimmed_text,
                "is_checked": bool(item.get("is_checked", False)),
            }
        )

    if not normalized_title and not normalized_items:
        return (None, EMPTY_NOTE_ERROR)

    payload = {
        "note_type": "checklist",
        "title": normalized_title,
        "body": None,
        "items": normalized_items,
    }
    return (payload, None)
