"""Persistence repository for Note and ChecklistItem entities."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from notizapp_backend.models.label import Label
from notizapp_backend.models.note import ChecklistItem, Note


def _escape_like_pattern(value: str) -> str:
    """Escape SQL LIKE metacharacters (`\\`, `%`, `_`) for use with `escape='\\'`."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class NoteRepository:
    """Encapsulates all SQLAlchemy 2.0 queries and persistence for notes."""

    def __init__(self, db: Session) -> None:
        self._db: Session = db

    def list_notes(
        self,
        q: str | None = None,
        label: str | None = None,
    ) -> list[Note]:
        """Return notes with items eagerly loaded, optionally filtered by q and label.

        `q` performs a case-insensitive substring match across note title, body,
        checklist item text, and label name using SQL `EXISTS` predicates (via
        `.any()`) so matching notes appear exactly once. `label` matches the exact
        `Label.normalized_name` case-insensitively. Both filters combine with AND.
        """
        stmt = select(Note).options(selectinload(Note.items))

        normalized_q = q.strip().lower() if q is not None else ""
        if normalized_q:
            pattern = f"%{_escape_like_pattern(normalized_q)}%"
            stmt = stmt.where(
                or_(
                    func.lower(func.coalesce(Note.title, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Note.body, "")).like(pattern, escape="\\"),
                    Note.items.any(
                        func.lower(func.coalesce(ChecklistItem.text, "")).like(pattern, escape="\\")
                    ),
                    Note.labels.any(
                        func.lower(func.coalesce(Label.name, "")).like(pattern, escape="\\")
                    ),
                )
            )

        normalized_label = label.strip().lower() if label is not None else ""
        if normalized_label:
            stmt = stmt.where(Note.labels.any(Label.normalized_name == normalized_label))

        stmt = stmt.order_by(
            Note.updated_at.desc(),
            Note.created_at.desc(),
            Note.id.desc(),
        )
        return list(self._db.scalars(stmt).all())

    def get_note(self, note_id: UUID) -> Note | None:
        """Return a single note by ID with items eagerly loaded, or None if not found."""
        stmt = select(Note).options(selectinload(Note.items)).where(Note.id == note_id)
        return self._db.scalars(stmt).one_or_none()

    def get_item(self, note_id: UUID, item_id: UUID) -> ChecklistItem | None:
        """Return a checklist item matching both note_id and item_id, or None."""
        stmt = select(ChecklistItem).where(
            ChecklistItem.id == item_id,
            ChecklistItem.note_id == note_id,
        )
        return self._db.scalars(stmt).one_or_none()

    def add_note(self, note: Note) -> Note:
        """Add a note to the session, flush so defaults/IDs are populated, and return it."""
        self._db.add(note)
        self._db.flush()
        return note

    def delete_note(self, note: Note) -> None:
        """Delete a note (cascading to its checklist items) and flush."""
        self._db.delete(note)
        self._db.flush()

    def flush(self) -> None:
        """Flush pending changes to the database without committing."""
        self._db.flush()

    def commit(self) -> None:
        """Commit the current database transaction."""
        self._db.commit()
