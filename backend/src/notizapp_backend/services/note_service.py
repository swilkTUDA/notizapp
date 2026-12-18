"""NoteService: note and checklist orchestration enforcing ADR-0002 invariants."""

from typing import cast
from uuid import UUID

from notizapp_backend.models.label import Label
from notizapp_backend.models.note import ChecklistItem, Note, NoteType
from notizapp_backend.repositories.label_repository import LabelRepository
from notizapp_backend.repositories.note_repository import NoteRepository
from notizapp_backend.schemas.checklist import ChecklistItemInput, ChecklistItemPatch
from notizapp_backend.schemas.note import NoteCreate, NoteUpdate
from notizapp_backend.services.note_rules import (
    ChecklistItemNotFoundError,
    NoteNotFoundError,
    NoteValidationError,
    apply_item_patch,
    ensure_note_not_empty,
    normalize_label_names,
    sync_checklist_items,
    utc_now,
)


def _normalize_filter(value: str | None) -> str | None:
    """Strip whitespace from an optional filter string, returning ``None`` if blank."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class NoteService:
    """Orchestrates note and checklist CRUD while enforcing ADR-0002 invariants."""

    def __init__(
        self,
        repo: NoteRepository,
        label_repository: LabelRepository | None = None,
    ) -> None:
        self._repo: NoteRepository = repo
        self._label_repo: LabelRepository = (
            label_repository
            if label_repository is not None
            # Share the exact same Session as the note repository so label
            # upserts participate in the same transaction.
            else LabelRepository(repo._db)
        )

    def list_notes(
        self,
        q: str | None = None,
        label: str | None = None,
    ) -> list[Note]:
        """Return notes newest-updated first, optionally filtered by query and label."""
        return self._repo.list_notes(
            q=_normalize_filter(q),
            label=_normalize_filter(label),
        )

    def list_labels(self, q: str | None = None) -> list[Label]:
        """Return all labels sorted by normalized name, optionally filtered by query."""
        return self._label_repo.list_labels(q)

    def get_note(self, note_id: UUID) -> Note:
        """Return the note with ``note_id`` or raise :class:`NoteNotFoundError`."""
        note = self._repo.get_note(note_id)
        if note is None:
            raise NoteNotFoundError(f"Note {note_id} not found.")
        return note

    def create_note(self, payload: NoteCreate) -> Note:
        """Create and persist a text or checklist note, then return it."""
        body: str | None
        checklist_items: list[ChecklistItem]

        if payload.note_type == NoteType.TEXT:
            if payload.items:
                raise NoteValidationError("Text notes cannot have checklist items.")
            ensure_note_not_empty(NoteType.TEXT, payload.title, payload.body, 0)
            body = payload.body
            checklist_items = []
        else:
            if payload.body is not None:
                raise NoteValidationError("Checklist notes cannot have a body.")
            raw_items: list[ChecklistItemInput] = list(payload.items)
            ensure_note_not_empty(NoteType.CHECKLIST, payload.title, None, len(raw_items))
            for entry in raw_items:
                if not entry.text.strip():
                    raise NoteValidationError("Checklist item text must not be empty.")
            body = None
            checklist_items = [
                ChecklistItem(
                    text=entry.text,
                    is_checked=entry.is_checked,
                    position=position,
                )
                for position, entry in enumerate(raw_items)
            ]

        # Normalize and upsert labels before constructing the note: invalid names
        # raise before any Label row is created, and savepoint-based upserts cannot
        # interfere with a pending Note insert.
        label_pairs = normalize_label_names(payload.labels)
        labels = self._label_repo.get_or_create_many(label_pairs)

        now = utc_now()
        note = Note(
            note_type=payload.note_type,
            title=payload.title,
            body=body,
            color=payload.color.value,
            items=checklist_items,
            labels=labels,
            created_at=now,
            updated_at=now,
        )
        self._repo.add_note(note)
        self._repo.commit()
        return note

    def update_note(self, note_id: UUID, payload: NoteUpdate) -> Note:
        """Apply a partial update, keeping ``note_type`` immutable and timestamps in sync."""
        note = self.get_note(note_id)
        note_type = cast("NoteType", note.note_type)
        fields_set = payload.model_fields_set

        if note_type == NoteType.TEXT and "items" in fields_set:
            raise NoteValidationError("Text notes cannot have checklist items.")
        if note_type == NoteType.CHECKLIST and "body" in fields_set:
            raise NoteValidationError("Checklist notes cannot have a body.")

        # Compute the merged candidate state before mutating anything (atomic validation).
        new_title = note.title
        if "title" in fields_set:
            if payload.title is None:
                raise NoteValidationError("Note title must not be null.")
            new_title = payload.title

        new_body: str | None = note.body
        if "body" in fields_set:
            new_body = payload.body

        new_items: list[ChecklistItemInput] | None = None
        if "items" in fields_set:
            if payload.items is None:
                raise NoteValidationError("Checklist items must not be null.")
            new_items = payload.items

        # Normalize labels during the validation phase: invalid names raise before
        # any mutation or Label upsert. ``None`` means "leave labels untouched".
        new_label_pairs: list[tuple[str, str]] | None = None
        if payload.labels is not None:
            new_label_pairs = normalize_label_names(payload.labels)

        item_count = len(new_items) if new_items is not None else len(note.items)
        ensure_note_not_empty(
            note_type=note_type,
            title=new_title,
            body=new_body,
            item_count=item_count,
        )

        if new_items is not None:
            sync_checklist_items(note, new_items)

        if "title" in fields_set:
            note.title = new_title
        if "body" in fields_set:
            note.body = new_body
        if payload.color is not None:
            note.color = payload.color.value
        if new_label_pairs is not None:
            if new_label_pairs:
                # Flush prior note/item edits into the outer transaction before
                # LabelRepository.get_or_create_many opens begin_nested() savepoints.
                self._repo.flush()
            note.labels = self._label_repo.get_or_create_many(new_label_pairs)
        note.updated_at = utc_now()
        self._repo.flush()
        self._repo.commit()
        return note

    def delete_note(self, note_id: UUID) -> None:
        """Delete the note (cascading to its items) or raise :class:`NoteNotFoundError`."""
        note = self.get_note(note_id)
        self._repo.delete_note(note)
        self._repo.commit()

    def patch_item(
        self,
        note_id: UUID,
        item_id: UUID,
        payload: ChecklistItemPatch,
    ) -> Note:
        """Edit, toggle, or reorder one checklist item and bump ``note.updated_at``."""
        note = self.get_note(note_id)
        if note.note_type != NoteType.CHECKLIST:
            raise NoteValidationError("Cannot patch checklist items on a text note.")

        item = self._repo.get_item(note_id, item_id)
        if item is None:
            raise ChecklistItemNotFoundError(
                f"Checklist item {item_id} not found on note {note_id}."
            )

        apply_item_patch(note, item, payload)
        note.updated_at = utc_now()
        self._repo.flush()
        self._repo.commit()
        return note


__all__ = ["NoteService"]
