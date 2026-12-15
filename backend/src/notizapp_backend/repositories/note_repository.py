"""Persistence repository for Note and ChecklistItem entities."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from notizapp_backend.models.note import ChecklistItem, Note


class NoteRepository:
    """Encapsulates all SQLAlchemy 2.0 queries and persistence for notes."""

    def __init__(self, db: Session) -> None:
        self._db: Session = db

    def list_notes(self) -> list[Note]:
        """Return all notes with items eagerly loaded, ordered newest-updated first."""
        stmt = (
            select(Note)
            .options(selectinload(Note.items))
            .order_by(
                Note.updated_at.desc(),
                Note.created_at.desc(),
                Note.id.desc(),
            )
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
