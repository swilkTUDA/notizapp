# ADR-0001: Relational Notes and Checklist Data Model

- **Status**: Accepted
- **Date**: 2026-12-14

## Context
Notizapp persists text notes and ordered checklists in PostgreSQL 16 via Alembic migrations, while automated tests run against in-memory SQLite (`StaticPool`) without Docker. Checklist items require persisted ticked state (`is_checked`) and stable ordering (`position`) across reloads.

## Decision
1. **Two normalized tables**: `notes` and `checklist_items` linked via `checklist_items.note_id → notes.id` with `ON DELETE CASCADE`.
2. **Portable column types**:
   - Primary and foreign keys use SQLAlchemy 2.0 `Uuid(as_uuid=True)` (native `UUID` on PostgreSQL, `CHAR(32)` on SQLite).
   - `notes.note_type` uses `VARCHAR(20)` with an explicit `CHECK (note_type IN ('text', 'checklist'))` instead of a PostgreSQL `ENUM` type, avoiding `CREATE TYPE`/`DROP TYPE` migration fragility on `downgrade` and maintaining SQLite parity.
   - `created_at` and `updated_at` use `DateTime(timezone=True)` populated with timezone-aware UTC `datetime.now(UTC)` in Python and normalized to UTC on serialization.
3. **Explicit ordering**: `checklist_items.position` is a non-negative `INTEGER` (`0..n-1`) indexed with `(note_id, position)`.
4. **Dual cascade**: Declare `ForeignKey("notes.id", ondelete="CASCADE")` in the migration and `cascade="all, delete-orphan"` (with `passive_deletes=False`) on `Note.items` so cascading deletes work identically in PostgreSQL 16 and SQLite tests.
5. **Recency tracking**: Every mutation to a note or any of its checklist items updates `notes.updated_at` to `datetime.now(UTC)`. List queries sort by `updated_at DESC, created_at DESC, id DESC`.

## Consequences
- **Positive**: Single ORM definition runs cleanly on both PostgreSQL 16 and SQLite; Alembic `upgrade`/`downgrade` is simple and reversible; checklist items have stable IDs for targeted checkbox toggles.
- **Trade-off**: `note_type` constraints rely on `CHECK` rather than a PG enum type, and `body` is nullable for checklists (enforced by service/schema validation).
