# ADR-0004: Note Labels, Colors, and Server-Side Filtering

- **Status**: Proposed
- **Date**: 2026-12-18

## Context
Epic #71 adds four usability capabilities to Notizapp:
1. Up to 5 dynamically created labels per note with autocomplete on entry.
2. Coloring each note card using one of 5 background colors.
3. Global search across notes.
4. A global label filter.

All changes must preserve PostgreSQL 16 / SQLite `StaticPool` parity (ADR-0001), layered REST boundaries (ADR-0002), and a pure-Python Plotly Dash frontend with no JavaScript toolchain (ADR-0003).

## Decision

1. **Normalized relational label tables (`labels` + `note_labels`) with case-insensitive canonical key**:
   - Store unique labels in `labels(id, name, normalized_name, created_at)` where `normalized_name = name.strip().lower()` has a `UNIQUE` constraint, and link notes via `note_labels(note_id, label_id)` with composite PK and `ON DELETE CASCADE`.
   - Labels are created on demand when attached to a note (create-on-use) and retained in `labels` as the dynamic autocomplete vocabulary.
   - `Note.labels` uses `lazy="selectin"` ordered by `Label.normalized_name` to prevent N+1 queries and ensure deterministic output.
   - *Alternatives rejected*: PostgreSQL `TEXT[]` / JSON column (breaks SQLite parity and complicates indexed label listing/filtering); PostgreSQL functional `LOWER(name)` unique index (inconsistent Alembic/SQLite behavior).

2. **Closed 5-value `notes.color` column with portable `CHECK` constraint**:
   - Add `notes.color VARCHAR(20) NOT NULL DEFAULT 'default'` with `CHECK (color IN ('default', 'yellow', 'green', 'blue', 'pink'))` backed by `NoteColor(StrEnum)`.
   - Migration `0002` uses `op.batch_alter_table("notes")` so `upgrade` and `downgrade` run cleanly on both PostgreSQL and SQLite.
   - *Alternatives rejected*: PostgreSQL `ENUM` type (fragile downgrades, no native SQLite equivalent); arbitrary hex strings (violates fixed 5-color requirement).

3. **Server-side global search and label filtering on `GET /api/v1/notes` plus `GET /api/v1/labels`**:
   - Extend `GET /api/v1/notes` with optional `q` (case-insensitive substring match across `title`, `content`, `checklist_items.text`, and `labels.name`) and `label` (case-insensitive exact match on `labels.normalized_name`), combined with logical AND.
   - Implement multi-table predicates using SQLAlchemy `.any(...)` (`EXISTS`) and escaped `func.lower(...).like(..., escape="\\")` to prevent duplicate rows and wildcard injection across PostgreSQL and SQLite.
   - Expose `GET /api/v1/labels` (optional `?q=` filter) returning `list[LabelResponse]` (`id`, `name`) sorted alphabetically.
   - *Alternatives rejected*: Frontend-only filtering (duplicates query logic and does not scale); raw `LEFT OUTER JOIN` without `EXISTS` (risks duplicate note rows).

4. **Pure-Python Dash autocomplete via `dcc.Input` + `html.Datalist`**:
   - Pair `dcc.Input(list="editor-label-datalist", className="form-control")` with `html.Datalist` populated from `available-labels-store`, an "Hinzufügen" button (`n_submit` / `n_clicks`), `draft-labels-store` (max 5), and removable `dbc.Badge` chips.
   - Use `dbc.RadioItems` for the 5-color picker, `dbc.Input(type="search", debounce=True)` for global search, and a clearable `dcc.Dropdown` for the global label filter.
   - *Alternatives rejected*: Custom React/JS combobox (forbidden by `AGENTS.md`); `dcc.Dropdown` free-text hacks (fragile callback loops and poor UX for creating brand-new labels).

## Consequences
- Existing notes and clients remain 100% backwards-compatible (`color` defaults to `"default"`, `labels` defaults to `[]`, `q` and `label` query params are optional).
- `LabelRepository` must guard concurrent label upserts on `normalized_name` using a nested savepoint (`begin_nested`) and re-fetch on `IntegrityError`.
- All new UI behavior remains unit-testable in pure Python `pytest` without a browser or live backend.
