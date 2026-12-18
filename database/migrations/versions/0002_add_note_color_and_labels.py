"""Add note color column and labels tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_add_note_color_and_labels"
down_revision: str | Sequence[str] | None = "0001_create_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Allowed note color keys, mirroring the frontend palette in
# frontend/src/notizapp_frontend/colors.py (single source of truth for note colors).
NOTE_COLOR_KEYS = "'default', 'yellow', 'green', 'blue', 'pink'"


def upgrade() -> None:
    """Add notes.color plus the labels and note_labels tables and indexes."""
    # SQLite-safe batch mode: recreates the notes table (backfilling existing rows
    # with 'default' and preserving ck_notes_note_type and ix_notes_updated_at)
    # while PostgreSQL emits native ALTER TABLE statements.
    with op.batch_alter_table("notes") as batch_op:
        batch_op.add_column(
            sa.Column(
                "color",
                sa.String(length=20),
                server_default="default",
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "ck_notes_color",
            f"color IN ({NOTE_COLOR_KEYS})",
        )

    # Matches notizapp_backend.models.label.Label column-for-column.
    op.create_table(
        "labels",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("normalized_name", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_labels_name_not_empty",
        ),
        sa.UniqueConstraint("normalized_name", name="uq_labels_normalized_name"),
        sa.PrimaryKeyConstraint("id"),
    )

    # Matches the note_labels association table in notizapp_backend.models.label.
    op.create_table(
        "note_labels",
        sa.Column("note_id", sa.Uuid(), nullable=False),
        sa.Column("label_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["note_id"],
            ["notes.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"],
            ["labels.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("note_id", "label_id"),
    )
    op.create_index(
        "ix_note_labels_label_id",
        "note_labels",
        ["label_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop note_labels, labels, and notes.color in reverse dependency order."""
    op.drop_index("ix_note_labels_label_id", table_name="note_labels")
    op.drop_table("note_labels")
    op.drop_table("labels")
    with op.batch_alter_table("notes") as batch_op:
        batch_op.drop_constraint("ck_notes_color", type_="check")
        batch_op.drop_column("color")
