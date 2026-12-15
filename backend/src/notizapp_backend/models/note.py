"""ORM models for notes and checklist items (see ADR-0001)."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from notizapp_backend.core.database import Base


def _utcnow() -> datetime:
    """Current UTC time as timezone-aware datetime."""
    return datetime.now(UTC)


class NoteType(StrEnum):
    """Distinguishes plain-text notes from checklists."""

    TEXT = "text"
    CHECKLIST = "checklist"


class Note(Base):
    """A single note, either plain text or a checklist."""

    __tablename__ = "notes"
    __table_args__ = (
        CheckConstraint("note_type IN ('text', 'checklist')", name="ck_notes_note_type"),
        Index("ix_notes_updated_at", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    note_type: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200), default="", server_default="")
    body: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    items: Mapped[list["ChecklistItem"]] = relationship(
        "ChecklistItem",
        back_populates="note",
        cascade="all, delete-orphan",
        passive_deletes=False,
        order_by="ChecklistItem.position, ChecklistItem.id",
    )


class ChecklistItem(Base):
    """One checklist entry belonging to a :class:`Note`."""

    __tablename__ = "checklist_items"
    __table_args__ = (
        CheckConstraint("position >= 0", name="ck_checklist_items_position"),
        Index("ix_checklist_items_note_id_position", "note_id", "position"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    note_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("notes.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(String(500))
    is_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer)

    note: Mapped[Note] = relationship("Note", back_populates="items")
