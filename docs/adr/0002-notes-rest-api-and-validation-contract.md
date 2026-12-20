# ADR-0002: Notes REST API and Validation Contract

- **Status**: Accepted
- **Date**: 2026-12-14

## Context
The frontend talks to the backend exclusively over HTTP under `/api/v1/notes`. Users need to create, list, edit, and delete text notes and checklists, reorder/edit/remove checklist items in an editor, and tick off checklist items cleanly. Notes with neither title nor content must be rejected.

## Decision
1. **Resource endpoints**:
   - `GET /api/v1/notes`, `POST /api/v1/notes`, `GET /api/v1/notes/{note_id}`, `PATCH /api/v1/notes/{note_id}`, `DELETE /api/v1/notes/{note_id}`.
   - `PATCH /api/v1/notes/{note_id}/items/{item_id}` for lightweight single-item updates (such as toggling `is_checked` directly from a note card).
2. **Whole-list checklist synchronization on note edit**: When `PATCH /api/v1/notes/{note_id}` includes `items`, the service synchronizes the ordered list atomically (updating matching item IDs belonging to that note, inserting items without an ID, deleting omitted items, and assigning contiguous positions `0..n-1`). Submitting an item ID belonging to another note returns `422`.
3. **Immutable `note_type`**: A note's type (`"text"` or `"checklist"`) cannot change after creation; sending fields belonging to the opposite type returns `422`.
4. **Defense-in-depth validation**: Pydantic schemas validate input shape, field lengths, whitespace trimming, and create-time invariants; `NoteService` validates merged state on updates so no update can leave a note without both title and content or with blank checklist items.
5. **Input size limits**: `NoteCreate` and `NoteUpdate` enforce `MAX_NOTE_BODY_LENGTH = 50_000` characters on `body` and `MAX_CHECKLIST_ITEMS = 500` items on `items`; oversized payloads are rejected with `422`. `NoteResponse` carries no limits, so notes created before this constraint (or by other means) remain readable and deletable.

## Consequences
- **Positive**: Single atomic HTTP request for saving an edited checklist (including reorders, additions, edits, and removals) while still enabling a single-call checkbox toggle on cards.
- **Trade-off**: Checklist item creation/deletion outside full-note edit goes through `PATCH /api/v1/notes/{note_id}` rather than separate item `POST`/`DELETE` endpoints, keeping the API surface small and avoiding partial-save inconsistency.
