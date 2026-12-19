# Spec 001: Text Notes and Checklists

- **Epic**: `#1` (`[Epic]: Text notes and checklists`)
- **Status**: Proposed
- **Out of scope**: Pinning, labels, search, archive, trash, reminders, sharing, user accounts/login, deployment.

## 1. Data Model

### Table `notes`
| Column | Type (PG 16 / SQLAlchemy) | Constraints |
| :--- | :--- | :--- |
| `id` | `UUID` / `Uuid(as_uuid=True)` | Primary key, default `uuid4` |
| `note_type` | `VARCHAR(20)` / `String(20)` | `NOT NULL`, `CHECK (note_type IN ('text', 'checklist'))` |
| `title` | `VARCHAR(200)` / `String(200)` | `NOT NULL`, default `''` |
| `body` | `TEXT` / `Text` | `NULL` (used only when `note_type = 'text'`) |
| `color` | `VARCHAR(20)` / `String(20)` | `NOT NULL`, default `'default'`, `CHECK (color IN ('default', 'yellow', 'green', 'blue', 'pink', 'orange', 'purple', 'teal'))` |
| `created_at` | `TIMESTAMPTZ` / `DateTime(timezone=True)` | `NOT NULL`, UTC |
| `updated_at` | `TIMESTAMPTZ` / `DateTime(timezone=True)` | `NOT NULL`, UTC |

- **Index**: `ix_notes_updated_at` on `notes(updated_at)`.

### Table `checklist_items`
| Column | Type (PG 16 / SQLAlchemy) | Constraints |
| :--- | :--- | :--- |
| `id` | `UUID` / `Uuid(as_uuid=True)` | Primary key, default `uuid4` |
| `note_id` | `UUID` / `Uuid(as_uuid=True)` | `NOT NULL`, FK → `notes.id` `ON DELETE CASCADE` |
| `text` | `VARCHAR(500)` / `String(500)` | `NOT NULL` |
| `is_checked` | `BOOLEAN` / `Boolean` | `NOT NULL`, default `false` |
| `position` | `INTEGER` / `Integer` | `NOT NULL`, `CHECK (position >= 0)` |

- **Index**: `ix_checklist_items_note_id_position` on `checklist_items(note_id, position)`.
- **ORM relationship**: `Note.items` configured with `order_by="ChecklistItem.position"` and `cascade="all, delete-orphan"` (leaving `passive_deletes=False` so SQLite tests also cascade deletes cleanly).
- **Model registration**: Export `Note`, `ChecklistItem`, and `NoteType` from `notizapp_backend/models/__init__.py`.

## 2. REST API Contract (`/api/v1/notes`)

All timestamps are serialized as ISO-8601 UTC strings.

### Resource Representation (`NoteRead`)
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "note_type": "checklist",
  "title": "Einkauf",
  "body": null,
  "items": [
    {
      "id": "660e8400-e29b-41d4-a716-446655440001",
      "text": "Milch",
      "is_checked": false,
      "position": 0
    }
  ],
  "created_at": "2026-12-14T22:00:00Z",
  "updated_at": "2026-12-14T22:05:00Z",
  "color": "default"
}
```

### Endpoints

1. **`GET /api/v1/notes`** → `200 OK`
   - Returns `list[NoteRead]` ordered by `updated_at DESC, created_at DESC, id DESC`.
   - Checklist `items` are ordered by `position ASC, id ASC`; text notes return `"items": []`.

2. **`POST /api/v1/notes`** → `201 Created` | `422 Unprocessable Entity`
   - Request (`NoteCreate`):
     - `note_type`: `"text"` | `"checklist"` (required)
     - `title`: `str` (optional, default `""`, trimmed, max 200 chars)
     - `body`: `str | None` (text notes only)
     - `items`: `list[{text: str, is_checked: bool = False}]` (checklists only; assigned `position = 0..n-1`)
     - `color`: one of `"default"`, `"yellow"`, `"green"`, `"blue"`, `"pink"`, `"orange"`, `"purple"`, `"teal"` (optional, default `"default"`; unknown keys → `422`)

3. **`GET /api/v1/notes/{note_id}`** → `200 OK` | `404 Not Found`
   - Returns single `NoteRead`.

4. **`PATCH /api/v1/notes/{note_id}`** → `200 OK` | `404 Not Found` | `422 Unprocessable Entity`
   - Request (`NoteUpdate`, partial):
     - `title`: `str | None`
     - `body`: `str | None` (valid for text notes only)
     - `items`: `list[{id?: UUID, text: str, is_checked: bool = False}] | None` (valid for checklists only)
     - `color`: one of the eight `NoteColor` keys (`"default"`, `"yellow"`, `"green"`, `"blue"`, `"pink"`, `"orange"`, `"purple"`, `"teal"`); unknown keys → `422`
   - When `items` is provided, it replaces the checklist's ordered item set: existing items matching `id` (belonging to this note) are updated in place, items without `id` are inserted, omitted existing items are deleted, and `position` is reassigned `0..n-1`. An `id` not belonging to `note_id` returns `422`.
   - Refreshes `note.updated_at` to current UTC time.

5. **`DELETE /api/v1/notes/{note_id}`** → `204 No Content` | `404 Not Found`
   - Deletes the note and all child checklist items.

6. **`PATCH /api/v1/notes/{note_id}/items/{item_id}`** → `200 OK` | `404 Not Found` | `422 Unprocessable Entity`
   - Request (`ChecklistItemPatch`): optional `text`, `is_checked`, `position`.
   - Updates the target item (must belong to `note_id`), bumps parent `note.updated_at`, and returns `ChecklistItemRead`.

### Validation Rules
- `note_type` is immutable after creation.
- **Note color invariant**: `color` must be one of the eight `NoteColor` keys (`default`, `yellow`, `green`, `blue`, `pink`, `orange`, `purple`, `teal`); `POST` and `PATCH /api/v1/notes` reject unknown color keys with `422`.
- **Non-empty note invariant** (enforced on both create and merged update):
  - Text note is rejected (`422`) if `title.strip() == ""` and `(body or "").strip() == ""`.
  - Checklist is rejected (`422`) if `title.strip() == ""` and `len(items) == 0`.
- **Checklist item invariant**: every item's `text.strip()` must be non-empty (`1..500` chars), else `422`.
- **Type mismatch invariant**: passing non-empty `items` for a text note or non-null `body` for a checklist returns `422`.

## 3. Frontend UI Specification (German)

All user-facing texts are in German.

### Layout & Views
- **Header**: Title `"Notizapp"`, action buttons `"Neue Textnotiz"` and `"Neue Checkliste"`.
- **Error Banner**: Dismissible `dbc.Alert` (`color="danger"`) with `"Erneut laden"` button.
  - Unreachable backend message: `"Das Backend ist derzeit nicht erreichbar. Bitte prüfen Sie, ob der Server läuft, und versuchen Sie es erneut."`
  - Missing note (`404`) message: `"Die Notiz wurde nicht gefunden."`
- **Empty State**: Displayed when no notes exist: `"Noch keine Notizen vorhanden. Erstellen Sie Ihre erste Textnotiz oder Checkliste."`
- **Notes Grid**: Responsive Bootstrap card grid (`dbc.Row`/`dbc.Col`), sorted by backend `updated_at DESC`.
  - Text card: optional title + body (`white-space: pre-wrap`).
  - Checklist card: optional title + ordered list of checkboxes (`is_checked` toggles via `PATCH /api/v1/notes/{note_id}/items/{item_id}`, checked items styled with strikethrough; list refreshes so updated order reflects recency).
  - Card actions: `"Bearbeiten"` and `"Löschen"`.

### Modals
- **Create / Edit Modal**:
  - Titles: `"Neue Textnotiz"`, `"Neue Checkliste"`, `"Notiz bearbeiten"`, `"Checkliste bearbeiten"`.
  - Title input: placeholder `"Titel (optional)"`.
  - Text body: `dbc.Textarea`, placeholder `"Notiz schreiben..."`.
  - Checklist editor: dynamic draft rows in `dcc.Store` with checkbox, text input (`placeholder="Eintrag..."`), move up (`↑`) / move down (`↓`), remove (`×`), plus `"Eintrag hinzufügen"` button.
  - Inline validation alert when attempting to save an empty note or blank checklist item: `"Bitte geben Sie einen Titel oder Inhalt ein."` / `"Checklisten-Einträge dürfen nicht leer sein."`
  - Footer: `"Abbrechen"`, `"Speichern"`.
- **Delete Confirmation Modal**:
  - Heading: `"Notiz löschen"`, body: `"Möchten Sie diese Notiz wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden."`
  - Footer: `"Abbrechen"`, `"Löschen"` (`color="danger"`).

## 4. Module Ownership (Existing & New)
- **Backend**:
  - `backend/src/notizapp_backend/models/note.py` + `models/__init__.py`
  - `backend/src/notizapp_backend/schemas/note.py` + `schemas/__init__.py`
  - `backend/src/notizapp_backend/repositories/note_repository.py`
  - `backend/src/notizapp_backend/services/note_service.py`
  - `backend/src/notizapp_backend/api/v1/notes.py` + `api/v1/router.py`
  - `database/migrations/versions/0001_create_notes_and_checklist_items.py`
- **Frontend**:
  - `frontend/src/notizapp_frontend/api_client.py` (extend `NotizappClient`)
  - `frontend/src/notizapp_frontend/components.py` (pure UI render helpers + German text constants)
  - `frontend/src/notizapp_frontend/layout.py` (extend `build_layout()`)
  - `frontend/src/notizapp_frontend/callbacks.py` (extend `register_callbacks()`)

## 5. Verification Checklist
- [ ] Text notes and checklists can be created, listed (most recently changed first), edited, and deleted with confirmation in the UI.
- [ ] Ticked state and checklist item order persist across full browser reloads.
- [ ] Creating or updating a note with neither title nor content returns `422` from the API and shows a German error in the UI.
- [ ] Empty state renders when zero notes exist; readable German error renders when backend is unreachable.
- [ ] Alembic migration runs `upgrade head` → `downgrade base` → `upgrade head` cleanly on PostgreSQL 16.
- [ ] `make check` (`ruff`, `mypy --strict`, `pytest`) passes without Docker or PostgreSQL.
