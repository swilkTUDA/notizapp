"""Create notes and checklist_items tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_create_notes"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create initial notes and checklist_items tables and indexes."""
    op.create_table(
        "notes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("note_type", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=200), server_default="", nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "note_type IN ('text', 'checklist')",
            name="ck_notes_note_type",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notes_updated_at", "notes", ["updated_at"], unique=False)

    op.create_table(
        "checklist_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("note_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.String(length=500), nullable=False),
        sa.Column(
            "is_checked",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "position >= 0",
            name="ck_checklist_items_position",
        ),
        sa.ForeignKeyConstraint(
            ["note_id"],
            ["notes.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_checklist_items_note_id_position",
        "checklist_items",
        ["note_id", "position"],
        unique=False,
    )


def downgrade() -> None:
    """Drop checklist_items and notes indexes and tables in reverse dependency order."""
    op.drop_index(
        "ix_checklist_items_note_id_position",
        table_name="checklist_items",
    )
    op.drop_table("checklist_items")
    op.drop_index("ix_notes_updated_at", table_name="notes")
    op.drop_table("notes")
