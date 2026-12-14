# ADR-0003: Pure-Python Dash UI and HTTP Client Boundary

- **Status**: Accepted
- **Date**: 2026-12-14

## Context
`AGENTS.md` mandates Plotly Dash + `dash-bootstrap-components` + `httpx`, German UI texts, no JavaScript toolchain, no imports from `notizapp_backend`, `mypy --strict` compliance, and frontend tests without a running backend.

## Decision
1. **Typed HTTP client (`NotizappClient`)**:
   - Define immutable Python `dataclass` DTOs (`NoteDTO`, `ChecklistItemDTO`) inside `notizapp_frontend/api_client.py` (zero extra dependencies, zero backend imports).
   - Map `httpx` transport/network/5xx failures to `BackendUnavailableError`, `422` to `ApiValidationError`, and `404` to `NoteNotFoundError`.
2. **Pure-Python Dash state & callbacks**:
   - Use `dcc.Store` components for transient UI state (`editor-state-store`, `draft-items-store`, `delete-target-store`, `notes-refresh-store`) and pattern-matching component IDs for per-card actions and dynamic checklist editor rows.
   - Separate pure layout/card rendering helpers into `notizapp_frontend/components.py` so callbacks stay thin and unit-testable under `mypy --strict`.
3. **Resilient German UX**:
   - Render an explicit German empty state when the note list is empty.
   - Catch `BackendUnavailableError` in all backend-calling callbacks to display a readable German `dbc.Alert` with a retry button rather than unhandled Dash errors.
   - Require explicit confirmation via a `dbc.Modal` before calling `DELETE /api/v1/notes/{note_id}`.

## Consequences
- **Positive**: Full compliance with no-JS and package-boundary rules; fast deterministic frontend tests using `httpx.MockTransport` or fake clients.
- **Trade-off**: Checklist editing updates occur via Dash server callbacks rather than client-side JS, which is fast on localhost and keeps all UI logic strictly typed in Python.
