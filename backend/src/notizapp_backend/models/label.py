"""ORM model for reusable labels and the note-label association table (Epic #71)."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Table,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from notizapp_backend.core.database import Base


def _utcnow() -> datetime:
    """Current UTC time as timezone-aware datetime."""
    return datetime.now(UTC)


note_labels = Table(
    "note_labels",
    Base.metadata,
    Column(
        "note_id",
        Uuid(as_uuid=True),
        ForeignKey("notes.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "label_id",
        Uuid(as_uuid=True),
        ForeignKey("labels.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Index("ix_note_labels_label_id", "label_id"),
)


class Label(Base):
    """A reusable, case-insensitive label that notes can reference via :data:`note_labels`."""

    __tablename__ = "labels"
    __table_args__ = (CheckConstraint("length(trim(name)) > 0", name="ck_labels_name_not_empty"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(50))
    normalized_name: Mapped[str] = mapped_column(String(50), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
