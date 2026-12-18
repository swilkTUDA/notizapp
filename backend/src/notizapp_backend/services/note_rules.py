"""Pure domain exceptions, checklist, and label business rules for notes (see ADR-0002)."""

from datetime import UTC, datetime
from uuid import UUID

from notizapp_backend.models.note import ChecklistItem, Note, NoteType
from notizapp_backend.schemas.checklist import ChecklistItemInput, ChecklistItemPatch


class NoteNotFoundError(Exception):
    """Raised when a note cannot be found."""


class ChecklistItemNotFoundError(Exception):
    """Raised when a checklist item does not belong to the note / cannot be found."""


class NoteValidationError(Exception):
    """Raised when a note or checklist payload violates domain invariants."""


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def ensure_note_not_empty(
    note_type: NoteType,
    title: str,
    body: str | None,
    item_count: int,
) -> None:
    """Enforce the ADR-0002 non-empty invariant for text and checklist notes."""
    has_title = bool(title.strip())
    if note_type == NoteType.TEXT:
        has_body = bool(body is not None and body.strip())
        if not has_title and not has_body:
            raise NoteValidationError("A text note must have a non-empty title or body.")
    else:
        if not has_title and item_count <= 0:
            raise NoteValidationError(
                "A checklist note must have a non-empty title or at least one item."
            )


def sync_checklist_items(
    note: Note,
    payload_items: list[ChecklistItemInput],
) -> None:
    """Atomically sync ``note.items`` with ``payload_items``.

    Existing items owned by ``note`` are updated in place, new items are
    created, omitted items are removed, and positions are normalized to
    ``0..n-1``. All validation happens before any mutation.
    """
    existing_by_id: dict[UUID, ChecklistItem] = {
        item.id: item for item in note.items if item.id is not None
    }

    # Validation pass: no mutations until every entry is valid.
    seen_ids: set[UUID] = set()
    for entry in payload_items:
        if entry.id is not None:
            if entry.id in seen_ids:
                raise NoteValidationError(f"Duplicate checklist item id: {entry.id}")
            if entry.id not in existing_by_id:
                raise NoteValidationError(
                    f"Checklist item {entry.id} does not belong to this note."
                )
            seen_ids.add(entry.id)
        if not entry.text.strip():
            raise NoteValidationError("Checklist item text must not be empty.")

    # Mutation pass.
    synced_items: list[ChecklistItem] = []
    for position, entry in enumerate(payload_items):
        if entry.id is not None:
            item = existing_by_id[entry.id]
            item.text = entry.text
            item.is_checked = entry.is_checked
            item.position = position
        else:
            item = ChecklistItem(
                text=entry.text,
                is_checked=entry.is_checked,
                position=position,
            )
        synced_items.append(item)

    note.items[:] = synced_items


def apply_item_patch(
    note: Note,
    item: ChecklistItem,
    payload: ChecklistItemPatch,
) -> None:
    """Apply ``text``/``is_checked`` edits and an optional reorder to ``item``.

    Positions are re-normalized to ``0..n-1`` and out-of-bounds ``position``
    values are clamped to the valid range.
    """
    ordered_items: list[ChecklistItem] = sorted(
        note.items,
        key=lambda existing: existing.position,
    )

    current_index: int | None = None
    for idx, existing in enumerate(ordered_items):
        if existing is item or (item.id is not None and existing.id == item.id):
            current_index = idx
            break
    if current_index is None:
        raise ChecklistItemNotFoundError("Checklist item does not belong to this note.")

    if payload.text is not None and not payload.text.strip():
        raise NoteValidationError("Checklist item text must not be empty.")

    target = ordered_items[current_index]
    if payload.text is not None:
        target.text = payload.text
    if payload.is_checked is not None:
        target.is_checked = payload.is_checked

    if payload.position is not None:
        target_index = max(0, min(payload.position, len(ordered_items) - 1))
        moved = ordered_items.pop(current_index)
        ordered_items.insert(target_index, moved)

    for index, existing in enumerate(ordered_items):
        existing.position = index
    note.items[:] = ordered_items


MAX_LABELS_PER_NOTE = 5
MAX_LABEL_LENGTH = 50


def normalize_label_names(raw_labels: list[str]) -> list[tuple[str, str]]:
    """Trim, validate, and deduplicate raw label names.

    Returns ``(name, normalized_name)`` tuples in first-occurrence order, where
    ``name`` preserves the casing of the first trimmed occurrence and
    ``normalized_name`` is its lowercased form used for case-insensitive
    deduplication. Raises :class:`NoteValidationError` when an entry is empty
    after trimming, exceeds ``MAX_LABEL_LENGTH`` characters after trimming, or
    when more than ``MAX_LABELS_PER_NOTE`` distinct labels remain.
    """
    normalized: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_label in raw_labels:
        name = raw_label.strip()
        if not name:
            raise NoteValidationError("Label names must not be empty.")
        if len(name) > MAX_LABEL_LENGTH:
            raise NoteValidationError(f"Label names must not exceed {MAX_LABEL_LENGTH} characters.")
        normalized_name = name.lower()
        if normalized_name in seen:
            continue
        seen.add(normalized_name)
        normalized.append((name, normalized_name))
    if len(normalized) > MAX_LABELS_PER_NOTE:
        raise NoteValidationError(f"A note may have at most {MAX_LABELS_PER_NOTE} labels.")
    return normalized


__all__ = [
    "MAX_LABELS_PER_NOTE",
    "MAX_LABEL_LENGTH",
    "ChecklistItemNotFoundError",
    "NoteNotFoundError",
    "NoteValidationError",
    "apply_item_patch",
    "ensure_note_not_empty",
    "normalize_label_names",
    "sync_checklist_items",
    "utc_now",
]
