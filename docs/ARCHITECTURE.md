# Notizapp Architecture

Notizapp is a Google Keep–inspired notes application built with a strict separation between a Python/FastAPI backend and a pure-Python Plotly Dash frontend.

## System Overview

```mermaid
flowchart LR
    Browser["Browser (HTML/CSS)"] --> Dash["Frontend: Plotly Dash + DBC (port 8050)"]
    Dash -->|"HTTP/JSON via NotizappClient (httpx)"| API["Backend: FastAPI /api/v1 (port 8001)"]
    API --> Service["Services (Domain Rules)"]
    Service --> Repo["Repositories (SQLAlchemy 2.0)"]
    Repo --> DB[("PostgreSQL 16 (Prod/Dev) / SQLite (Tests)")]
```

## Architectural Boundaries

1. **No JavaScript toolchain**: The UI is built exclusively with Python (`dash`, `dash-bootstrap-components`). No `package.json`, Node.js, React, or npm build step. The editor modal renders a pure-Python visual 8-color circular swatch picker (`render_color_picker()` in `notizapp_frontend/modals.py`), backed by `dcc.Store(id="editor-color-store")` and `html.Div(id="editor-color-picker")`, using the `notizapp_frontend.colors` palette helpers with accessible German ARIA labels and a `Farbe: <Name>` readout. The editor modal also renders live pure-Python label suggestions (`render_label_suggestions()` in `notizapp_frontend/callbacks_labels.py`) into `editor-label-suggestions`, with pattern-matching add (`label-suggestion-add`), template prefill (`label-suggestion-prefill`), and explicit German create-new (`Neu erstellen: „<query>“`) buttons backed by `editor-label-input`, `available-labels-store`, and `draft-labels-store`.
2. **Strict HTTP frontend/backend boundary**: `frontend/` must never import `notizapp_backend`. All communication goes through `notizapp_frontend.api_client.NotizappClient` using `httpx`.
3. **Layered backend (`api` → `services` → `repositories` → `models`)**:
   - `api/v1/`: FastAPI routers, dependency injection, HTTP status mapping. Contains no SQL.
   - `services/`: Business rules, validation invariants, ordering normalization, `updated_at` lifecycle, domain exceptions.
   - `repositories/`: SQLAlchemy 2.0 queries and persistence operations only.
   - `models/`: SQLAlchemy 2.0 declarative ORM models, all imported by `notizapp_backend/models/__init__.py` for Alembic autogenerate/discovery.
   - `schemas/`: Pydantic v2 request/response DTOs.

## Database & Testing Strategy

- **Production / local DB**: PostgreSQL 16 managed via Alembic migrations in `database/migrations/versions/`. Every migration must support both `upgrade` and `downgrade`.
- **Migration history**: `0001_create_notes` (notes, checklist_items) → `0002_add_note_color_and_labels` (`notes.color` with 5-color `ck_notes_color`, labels, note_labels) → `0003_expand_note_colors` (widens `ck_notes_color` to all 8 `NoteColor` keys: default, yellow, green, blue, pink, orange, purple, teal). CHECK-constraint changes use `op.batch_alter_table('notes')` for SQLite/PostgreSQL parity; the `0003` downgrade remaps `orange`/`purple`/`teal` rows to `'default'` before restoring the 5-color constraint.
- **Test DB**: Backend tests run without Docker or PostgreSQL via in-memory SQLite (`StaticPool`) fixtures in `backend/tests/conftest.py`.
- **Dialect portability**: ORM models and migrations use SQLAlchemy portable types (`Uuid`, `String` + `CHECK` constraints instead of PostgreSQL `ENUM`, timezone-aware UTC timestamps) and pair database-level `ON DELETE CASCADE` with ORM-level `cascade="all, delete-orphan"`.
- **Frontend tests**: Run with `pytest` using `httpx.MockTransport` or fake `NotizappClient` implementations — no live backend or browser required.

## Configuration & Error Handling

- Configuration uses `pydantic-settings` with the `NOTIZAPP_` environment variable prefix (documented in `.env.example`).
- Backend returns standard FastAPI JSON error responses (`404`, `422`).
- `NotizappClient` translates network/HTTP failures into typed frontend exceptions (`BackendUnavailableError`, `ApiValidationError`, `NoteNotFoundError`) which Dash callbacks render as readable German UI messages.

## Specifications & ADRs

- [Spec 001: Text Notes and Checklists](specs/001-text-notes-and-checklists.md)
- [ADR-0001: Relational Notes and Checklist Data Model](adr/0001-relational-notes-and-checklist-model.md)
- [ADR-0002: Notes REST API and Validation Contract](adr/0002-notes-rest-api-and-validation-contract.md)
- [ADR-0003: Pure-Python Dash UI and HTTP Client Boundary](adr/0003-dash-pure-python-ui-and-http-boundary.md)
