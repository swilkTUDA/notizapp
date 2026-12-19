"""Expand the notes.color CHECK constraint to all 8 note colors."""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_expand_note_colors"
down_revision: str | Sequence[str] | None = "0002_add_note_color_and_labels"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Color keys allowed before this revision (from 0002_add_note_color_and_labels).
PREVIOUS_NOTE_COLOR_KEYS = "'default', 'yellow', 'green', 'blue', 'pink'"
# All 8 color keys, mirroring NoteColor and frontend/src/notizapp_frontend/colors.py.
NOTE_COLOR_KEYS = "'default', 'yellow', 'green', 'blue', 'pink', 'orange', 'purple', 'teal'"


def upgrade() -> None:
    """Replace ck_notes_color with the 8-color CHECK constraint."""
    with op.batch_alter_table("notes") as batch_op:
        batch_op.drop_constraint("ck_notes_color", type_="check")
        batch_op.create_check_constraint("ck_notes_color", f"color IN ({NOTE_COLOR_KEYS})")


def downgrade() -> None:
    """Remap newly added colors to 'default', then restore the 5-color CHECK constraint."""
    op.execute(
        f"UPDATE notes SET color = 'default' WHERE color NOT IN ({PREVIOUS_NOTE_COLOR_KEYS})"
    )
    with op.batch_alter_table("notes") as batch_op:
        batch_op.drop_constraint("ck_notes_color", type_="check")
        batch_op.create_check_constraint("ck_notes_color", f"color IN ({PREVIOUS_NOTE_COLOR_KEYS})")
