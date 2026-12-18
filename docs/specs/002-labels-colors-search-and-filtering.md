# Spec 002: Labels, Note Colors, Global Search, and Label Filtering

- **Epic**: [#71 — Usability Feature](https://github.com/swilkTUDA/notizapp/issues/71)
- **Related ADRs**: [ADR-0001](../adr/0001-relational-notes-and-checklist-model.md), [ADR-0002](../adr/0002-notes-rest-api-and-validation-contract.md), [ADR-0003](../adr/0003-dash-pure-python-ui-and-http-boundary.md), [ADR-0004](../adr/0004-note-labels-colors-and-server-side-filtering.md)

## 1. Functional Requirements

1. **Labels per Note**:
   - Each note can have **0 to 5 labels** (`MAX_LABELS_PER_NOTE = 5`). Existing notes without labels remain valid.
   - Entering a label that does not yet exist dynamically adds it to the global label list when the note is saved.
   - Typing in the note editor's label input provides **autocomplete** from all known labels.
   - Labels are deduplicated case-insensitively (`"Arbeit"` and `"arbeit"` refer to the same label), trimmed of leading/trailing whitespace, non-empty, and at most 50 characters long.
2. **Note Colors**:
   - Each note can be assigned one of **5 background colors**; the note card background renders that color.
   - Canonical palette tokens, German labels, and hex backgrounds:
     | Token | German Label | Background Hex |
     | :--- | :--- | :--- |
     | `default` | Standard | `#ffffff` |
     | `yellow` | Gelb | `#fff9c4` |
     | `green` | Grün | `#dcedc8` |
     | `blue` | Blau | `#bbdefb` |
     | `pink` | Rosa | `#f8bbd0` |
   - Newly created and pre-existing notes default to `default`.
3. **Global Search**:
   - Users can search all notes from a global search input in the top toolbar.
   - Matching is case-insensitive substring matching across note `title`, text `content`, `checklist_items.text`, and attached `labels.name`.
4. **Global Label Filter**:
   - Users can filter the notes grid by selecting a label from a global label filter control in the top toolbar (clearable back to all notes).
   - When both global search (`q`) and global label filter (`label`) are active, results satisfy **both** conditions (logical AND).

## 2. Data Model & Migration (`0002_add_note_color_and_labels.py`)

### 2.1 `notes` Table Extension
- Add column `color VARCHAR(20) NOT NULL DEFAULT 'default'` with `CHECK (color IN ('default', 'yellow', 'green', 'blue', 'pink'))` (`ck_notes_color`).
- Use `op.batch_alter_table("notes")` in Alembic `upgrade` and `downgrade` for SQLite compatibility.
- Backend enum: `NoteColor(StrEnum)` in `backend/src/notizapp_backend/models/note.py`.

### 2.2 `labels` & `note_labels` Tables
- `labels` (`backend/src/notizapp_backend/models/label.py`, exported from `models/__init__.py`):
  - `id`: `Uuid(as_uuid=True)` primary key.
  - `name`: `String(50)`, `NOT NULL`, `CHECK (name <> '')` (`ck_labels_name_not_empty`).
  - `normalized_name`: `String(50)`, `NOT NULL`, `UNIQUE` (`uq_labels_normalized_name`), set to `name.strip().lower()`.
  - `created_at`: `DateTime(timezone=True)`, `NOT NULL`.
- `note_labels` (association `Table`):
  - `note_id`: `Uuid(as_uuid=True)`, `FK("notes.id", ondelete="CASCADE")`, composite PK.
  - `label_id`: `Uuid(as_uuid=True)`, `FK("labels.id", ondelete="CASCADE")`, composite PK.
  - Index `ix_note_labels_label_id` on `label_id`.
- `Note.labels`: SQLAlchemy relationship (`secondary=note_labels`, `lazy="selectin"`, `order_by="Label.normalized_name"`).

## 3. REST API Contract (`/api/v1`)

### 3.1 Note Schemas (`backend/src/notizapp_backend/schemas/note.py`)
- `NoteCreate`:
  - `color: NoteColor = NoteColor.DEFAULT`
  - `labels: list[str] = Field(default_factory=list)`
- `NoteUpdate`:
  - `color: NoteColor | None = None`
  - `labels: list[str] | None = None` (`None` preserves existing labels; any list—including `[]`—replaces the note's labels atomically).
- `NoteResponse`:
  - `color: NoteColor`
  - `labels: list[str]` (sorted alphabetically by `normalized_name`).

### 3.2 Endpoints
- `GET /api/v1/notes`
  - Query parameters:
    - `q: str | None = None` — trimmed; blank treated as omitted. Case-insensitive substring match against `notes.title`, `notes.content`, `checklist_items.text`, and `labels.name` using `EXISTS` subqueries and escaped SQL `LIKE` wildcards (`\`, `%`, `_`).
    - `label: str | None = None` — trimmed; blank treated as omitted. Matches notes linked to a label where `labels.normalized_name == label.strip().lower()`.
  - Returns `200 OK` with `list[NoteResponse]` ordered by `updated_at DESC`.
- `POST /api/v1/notes` and `PATCH /api/v1/notes/{note_id}`
  - Validates `color` against `NoteColor`.
  - Normalizes and deduplicates `labels` (trim, reject empty strings, reject length > 50, reject > 5 distinct labels) → `422` on violation.
  - Upserts missing labels into `labels` (reusing existing rows by `normalized_name`) and updates `note_labels`.
  - Existing non-empty note rule still holds: labels/color alone do not satisfy note content requirements (`422`).
- `GET /api/v1/labels` (`backend/src/notizapp_backend/api/v1/labels.py`)
  - Query parameter: `q: str | None = None` — optional case-insensitive substring filter on `normalized_name`.
  - Returns `200 OK` with `list[LabelResponse]` (`{"id": UUID, "name": str}`) ordered by `normalized_name ASC`.

## 4. Frontend Design (Pure-Python Dash + DBC)

### 4.1 Models & HTTP Client
- `frontend/src/notizapp_frontend/colors.py`: `NOTE_COLOR_OPTIONS` (5 German labels/values) and `NOTE_COLOR_HEX` lookup.
- `frontend/src/notizapp_frontend/models.py`: extend `NoteDTO` with `color: str = "default"` and `labels: list[str]`.
- `frontend/src/notizapp_frontend/api_client.py`:
  - `list_notes(q: str | None = None, label: str | None = None) -> list[NoteDTO]`
  - `list_labels(q: str | None = None) -> list[str]`
  - `create_note(..., color: str = "default", labels: list[str] | None = None)`
  - `update_note(..., color: str | None = None, labels: list[str] | None = None)`

### 4.2 Toolbar (Global Search & Label Filter)
- `layout.py`:
  - `dcc.Store(id="available-labels-store", data=[])`
  - `dbc.Input(id="global-search-input", type="search", placeholder="Notizen durchsuchen...", debounce=True)`
  - `dcc.Dropdown(id="global-label-filter", placeholder="Nach Label filtern...", clearable=True, options=[])`
- `callbacks_list.py`:
  - Reloads notes whenever `notes-refresh-store`, `global-search-input`, or `global-label-filter` changes.
  - Refreshes `available-labels-store` from `client.list_labels()` on initial load and after every note save (`notes-refresh-store`), updating `global-label-filter` options and `editor-label-datalist` options.
  - Empty filtered state displays `"Keine passenden Notizen gefunden."`.

### 4.3 Note Cards & Editor Modal
- `components.py`:
  - `render_note_card`: applies `style={"backgroundColor": NOTE_COLOR_HEX.get(color, "#ffffff")}` on `dbc.Card` and renders each label as `dbc.Badge(..., pill=True, color="secondary")`.
- `modals.py`:
  - Color selector: `dbc.RadioItems(id="editor-color-input", options=..., value="default", inline=True)`.
  - Label editor:
    - `dcc.Store(id="draft-labels-store", data=[])`
    - `html.Datalist(id="editor-label-datalist", children=[])`
    - `dbc.InputGroup` with `dcc.Input(id="editor-label-input", type="text", list="editor-label-datalist", placeholder="Label hinzufügen (max. 5)...", className="form-control", maxLength=50)` and `dbc.Button("Hinzufügen", id="editor-add-label-btn", color="outline-secondary")`
    - Removable draft badges (`{"type": "draft-label-remove", "index": idx}`) and inline German validation hint (`"Maximal 5 Labels pro Notiz erlaubt."`).
- `label_helpers.py` & `callbacks_labels.py`:
  - Pure helper functions for adding (trim, case-insensitive dedupe, max 5), removing, and filtering datalist suggestions.
  - `callbacks_editor_open.py` & `callbacks_editor_save.py` wire `color` and `labels` into editor load and save payloads.

## 5. Verification Plan
- **Migrations**: `backend/tests/test_migrations.py` verifies `0002` `upgrade` and `downgrade` on SQLite (including pre-existing notes defaulting to `color='default'`).
- **Backend unit & API tests**: color validation/persistence, label creation/case-insensitive reuse/max-5 enforcement, `GET /api/v1/labels`, `GET /api/v1/notes` with `q` (title, content, checklist item, label name, special `%`/`_` characters), `label`, and combined `q` + `label`.
- **Frontend unit tests**: `NotizappClient` query serialization & `list_labels`, `label_helpers`, card color & badge rendering, modal color/label controls, datalist autocomplete updates, and filtered list callbacks.
- **Quality gate**: `make check` (`ruff`, `mypy --strict`, `pytest`).
