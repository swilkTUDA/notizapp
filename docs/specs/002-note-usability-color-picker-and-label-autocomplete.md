# Spec 002: Note Usability — Visual Color Picker and Label Autocomplete

- **Epic**: [#127 — improve usability](https://github.com/swilkTUDA/notizapp/issues/127)
- **Status**: Draft
- **Related ADR**: [ADR-0004: Visual 8-Color Palette and Client-Side Label Autocomplete](../adr/0004-visual-color-palette-and-label-autocomplete.md)

## 1. Goals

Improve note creation and editing usability in the pure-Python Dash UI:
1. Support **8 distinct note colors** selectable through a **real visual color swatch picker** instead of a text-only selector.
2. Provide **live label autocompletion** when choosing labels so users can quickly reuse existing labels and create similarly named labels without accidental duplicates.

Both features apply uniformly in the shared note editor modal (creating and editing notes).

## 2. Feature 1: 8-Color Palette & Visual Swatch Selector

### 2.1 Color Palette Contract
- Retain **100% of existing `NoteColor` enum keys** from migration `0002_add_note_color_and_labels.py` verbatim so existing persisted notes remain valid.
- Expand `NoteColor(StrEnum)` and `notizapp_frontend.colors` to **exactly 8 total selectable colors** (`default` + 7 soft pastel tones).
- Target canonical 8-color palette (keep existing keys intact; add missing keys from this table until 8 total colors are defined):

| Key | German Label | Card / Swatch Hex | Border Hex |
| :--- | :--- | :--- | :--- |
| `default` | Standard | `#ffffff` | `#ced4da` |
| `yellow` | Gelb | `#fff9c4` | `#e6d68a` |
| `green` | Grün | `#dcedc8` | `#b8d49c` |
| `blue` | Blau | `#bbdefb` | `#8ec2f0` |
| `pink` | Rosa | `#f8bbd0` | `#e496b2` |
| `orange` | Orange | `#ffe0b2` | `#e8be80` |
| `purple` | Lila | `#e1bee7` | `#c596ce` |
| `teal` | Türkis | `#b2dfdb` | `#84c2bc` |

- All card backgrounds must preserve WCAG AA contrast with dark foreground text (`#212529`).

### 2.2 Visual Color Picker UI & Accessibility
- Rendered inside the note editor modal via pure-Python helper `render_color_picker(selected_color: str)`:
  - Displays all 8 colors simultaneously as clickable circular swatches (`html.Button`, `id={"type": "editor-color-swatch", "color": key}`).
  - Each swatch renders its real hex `backgroundColor` and border (so `"default"` `#ffffff` stays visible on white modal backgrounds).
  - Every swatch includes German `title` and `aria-label` (`"Farbe: <German Label>"`).
  - Active selection uses non-color-only visual cues: prominent dark border/ring, a `✓` indicator inside the selected swatch, and a visible German readout (`"Farbe: <German Label>"`).
- Transient selection state is held in `dcc.Store(id="editor-color-store", data="default")`:
  - Creating a new note resets `editor-color-store` to `"default"`.
  - Editing an existing note initializes `editor-color-store` to the note's persisted `color`.
  - Clicking a swatch updates `editor-color-store` and re-renders the picker with the new active state.
  - Saving a note submits `editor-color-store` in the `POST/PATCH /api/v1/notes` payload.
- `notizapp_frontend.colors.color_options()` and `note_background_color()` support all 8 keys so note cards and any filter dropdowns remain consistent.

### 2.3 Database & API Impact
- **Migration `0003_expand_note_colors.py`**: Uses `op.batch_alter_table("notes")` to replace the `notes.color` `CHECK` constraint with all 8 allowed values (SQLite + PostgreSQL compatible). `downgrade()` remaps any rows holding newly added colors back to `'default'` before restoring the previous `CHECK` constraint.
- **API**: No new endpoints. `POST /api/v1/notes` and `PATCH /api/v1/notes/{note_id}` accept all 8 `NoteColor` values and continue rejecting unknown values with HTTP `422`.

## 3. Feature 2: Label Autocompletion & Similar-Label Creation

### 3.1 Suggestion Matching & Ranking (`label_helpers.py`)
Pure function `suggest_labels(query: str, known_labels: list[str], selected_labels: list[str], limit: int = 6) -> list[str]`:
1. Normalize `query` and label names with `.strip().casefold()` (aligned with backend `normalize_label_names`).
2. Exclude labels already present in `selected_labels` (case-insensitive) and deduplicate `known_labels`.
3. Ranking order:
   - If `query` is empty: return up to `limit` unselected `known_labels` sorted alphabetically (case-insensitive).
   - If `query` is non-empty:
     1. **Prefix matches** (`label.casefold().startswith(q)`), sorted alphabetically.
     2. **Substring matches** (`q in label.casefold()`, excluding prefix matches), sorted alphabetically.
     3. **Close similarity matches** via stdlib `difflib.get_close_matches(..., cutoff=0.6)` when `len(q) >= 2` and fewer than `limit` matches were found.
   - Truncate to `limit`.

Pure helper `has_exact_label_match(query: str, known_labels: list[str]) -> bool`:
- Returns `True` if `query.strip().casefold()` matches any label in `known_labels`.

### 3.2 Editor Autocomplete UI & Interaction
- Label input (`dbc.Input`) configures `debounce=False`, `n_submit=0`, `autoComplete="off"`, and German placeholder (`"Label eingeben oder auswählen…"`).
- Below the input, an autocomplete suggestion list (`editor-label-suggestions`) updates live from the already-loaded `GET /api/v1/labels` store (`labels-store`) and current draft labels:
  - Each suggested existing label offers two actions:
    1. **Attach existing label** (`{"type": "label-suggestion-add", "label": name}`): adds the label to `draft-labels-store` in one click and clears the input.
    2. **Use as template** (`{"type": "label-suggestion-prefill", "label": name}`, button/tooltip `"Vorlage"` / `"Als Vorlage übernehmen"`): fills the input with `name` without submitting so the user can modify a prefix/suffix to create a similar label (e.g., `"Projekt-2025"` → `"Projekt-2026"`).
  - When `query.strip()` is non-empty and `not has_exact_label_match(query, known_labels)`, display a create-new action (`"Neu erstellen: „<trimmed query>“"`).
  - Pressing `Enter` (`n_submit`) or clicking `"Hinzufügen"` adds the label: if an exact case-insensitive match exists in `known_labels`, reuse its canonical casing; otherwise add the new trimmed label. Clear the input afterward.
- All draft-label mutations (Add button, Enter, suggestion add, suggestion prefill, badge remove) remain owned by a single callback (`mutate_draft_labels`) to prevent Dash duplicate-output conflicts.
- Saving a note with a new label refreshes the frontend labels store so the new label immediately appears in autocomplete for subsequent notes.

## 4. Acceptance Criteria

1. All 8 colors are accepted by `POST /api/v1/notes` and `PATCH /api/v1/notes/{note_id}`, persisted across reloads, and unknown colors return HTTP `422`.
2. Migration `0003` upgrades and downgrades cleanly on SQLite and PostgreSQL, remapping removed colors to `'default'` on downgrade.
3. The note editor displays 8 circular color swatches with their real background colors, German tooltips/aria-labels, and clear active state (`✓` + border + German color label).
4. Typing in the editor label field shows live ranked suggestions (prefix → substring → close match) from existing labels without extra HTTP calls per keystroke.
5. Clicking a suggestion attaches that existing label; clicking `"Vorlage"` prefills the input for creating a similar label; typing a new name and pressing Enter or clicking `"Neu erstellen"` attaches the new label.
6. `make check` (`ruff`, `mypy --strict`, `pytest`) passes with zero warnings or errors.
