# ADR-0004: Visual 8-Color Palette and Client-Side Label Autocomplete

- **Status**: Proposed
- **Date**: 2026-12-19

## Context

Issue #127 requests two usability improvements when creating notes:
1. Expanding note colors to up to 8 options with a real visual color selector.
2. Providing label autocompletion so users can reuse existing labels and create similar labels more easily.

The solution must respect `AGENTS.md` and existing ADRs:
- Pure-Python Plotly Dash + `dash-bootstrap-components` frontend with no JavaScript toolchain (ADR-0003).
- No imports from `notizapp_backend` inside `frontend/` (ADR-0003).
- Portable PostgreSQL 16 + SQLite migrations without PostgreSQL `ENUM` types (ADR-0001).
- Fast, deterministic unit tests via `pytest` without a browser or live backend.

## Decision

1. **8-Color Backend & Migration Contract**:
   - Expand `NoteColor(StrEnum)` to 8 total values while preserving every existing key from migration `0002_add_note_color_and_labels.py`.
   - Ship a reversible Alembic migration (`0003_expand_note_colors.py`) using `op.batch_alter_table("notes")` to update the `notes.color` `CHECK` constraint safely on both SQLite and PostgreSQL.
   - On `downgrade()`, update any rows using newly added color values to `'default'` before re-applying the narrower `CHECK` constraint.
   - Keep frontend/backend color key parity enforced by unit tests in both packages rather than introducing a new `/api/v1/colors` endpoint.

2. **Pure-Python Visual Color Swatch Bar**:
   - Render 8 circular `html.Button` color swatches using pattern-matching IDs (`{"type": "editor-color-swatch", "color": key}`) and inline CSS background/border styles from `notizapp_frontend/colors.py`, paired with `dcc.Store(id="editor-color-store", data="default")`.
   - Prefer an always-visible swatch bar over a dropdown (`dcc.Dropdown` with rich option labels) or native `<input type="color">` because:
     - All 8 allowed palette colors are visible at a glance in one click.
     - Users cannot accidentally choose unsupported arbitrary hex codes.
     - Accessibility (German `aria-label`/`title`, `✓` active marker, German label readout) and pure-Python component unit testing remain straightforward without JS.

3. **Client-Side Label Autocompletion with Dual Actions**:
   - Filter and rank label suggestions purely in `notizapp_frontend/label_helpers.py` (`suggest_labels`) against the already-loaded `GET /api/v1/labels` store (`load_labels_data`) rather than adding per-keystroke backend search endpoints.
   - Rank matches deterministically: prefix matches → substring matches → stdlib `difflib.get_close_matches` similarity fallback (`cutoff=0.6`, query length ≥ 2), matching case-insensitively with `.strip().casefold()`.
   - Render a reactive pure-Python suggestion list below `dbc.Input(..., debounce=False, autoComplete="off")` with two explicit actions per suggestion:
     - **Primary click**: attach the existing label directly to the draft note.
     - **`"Vorlage"` click**: prefill the label input with the existing label text without submitting, directly supporting the requirement to create similar labels easily.
   - Keep `mutate_draft_labels` as the single Dash callback owning `draft-labels-store` and `editor-label-input.value` to prevent duplicate-output conflicts.

## Consequences

### Positive
- Zero JavaScript dependencies and zero new third-party Python packages (uses stdlib `difflib` and existing Dash/DBC primitives).
- Zero extra HTTP round-trips per keystroke during label typing; no out-of-order network race conditions.
- Full SQLite/PostgreSQL migration parity with safe downgrades.
- High pure-Python unit testability across color helpers, swatch rendering, suggestion ranking, and Dash callbacks.

### Negative / Trade-offs
- Color key names are mirrored by contract between `notizapp_backend.models.note.NoteColor` and `notizapp_frontend.colors`; mitigated by dedicated parity tests in both test suites.
- Client-side label filtering assumes personal-scale label counts (up to a few thousand labels); if Notizapp later becomes multi-tenant with massive label catalogs, an optional `?q=` filter on `GET /api/v1/labels` can be added without changing the UI contract.
