"""Unit tests for German UI components, modals, and draft helpers (issue #21).

Pure component-tree assertions only: no HTTP, no callbacks, no backend imports.
"""

from typing import Any, Literal

import dash_bootstrap_components as dbc
import pytest

from notizapp_frontend.components import (
    EMPTY_STATE_TEXT,
    build_error_banner,
    render_note_card,
    render_notes_grid,
)
from notizapp_frontend.draft_helpers import (
    EMPTY_NOTE_ERROR,
    add_draft_item,
    move_draft_item,
    remove_draft_item,
    sync_draft_inputs,
    validate_note_draft,
)
from notizapp_frontend.modals import (
    build_delete_modal,
    build_editor_modal,
    render_draft_items,
)


def _walk_tree(node: Any) -> list[Any]:
    """Recursively collect all Dash component nodes from a component tree."""
    if isinstance(node, (list, tuple)):
        found: list[Any] = []
        for child in node:
            found.extend(_walk_tree(child))
        return found
    if not hasattr(node, "to_plotly_json"):
        return []
    found = [node]
    children = getattr(node, "children", None)
    if children is not None:
        found.extend(_walk_tree(children))
    return found


def _collect_texts(node: Any) -> list[str]:
    """Collect string leaves plus label/placeholder/title props of all components."""
    texts: list[str] = []
    for component in _walk_tree(node):
        children = getattr(component, "children", None)
        if isinstance(children, str):
            texts.append(children)
        for prop in ("label", "placeholder", "title"):
            value = getattr(component, prop, None)
            if isinstance(value, str):
                texts.append(value)
    return texts


def _collect_ids(node: Any) -> list[Any]:
    """Collect all non-None component IDs (string and pattern-matching dict IDs)."""
    return [
        component_id
        for component in _walk_tree(node)
        if (component_id := getattr(component, "id", None)) is not None
    ]


def _find_by_type(node: Any, component_type: type[Any]) -> list[Any]:
    """Return all nodes in the tree that are instances of ``component_type``."""
    return [n for n in _walk_tree(node) if isinstance(n, component_type)]


def _text_note(note_id: str = "note-text-1") -> dict[str, Any]:
    return {
        "id": note_id,
        "note_type": "text",
        "title": "Reiseideen",
        "body": "Erste Zeile\nZweite Zeile",
        "items": [],
    }


def _checklist_note(note_id: str = "note-check-1") -> dict[str, Any]:
    return {
        "id": note_id,
        "note_type": "checklist",
        "title": "Wocheneinkauf",
        "body": None,
        "items": [
            {"id": "item-1", "text": "Milch", "is_checked": True, "position": 0},
            {"id": "item-2", "text": "Brot", "is_checked": False, "position": 1},
        ],
    }


def _draft_items() -> list[dict[str, Any]]:
    return [
        {"id": "d-1", "text": "Milch", "is_checked": True},
        {"id": None, "text": "Brot", "is_checked": False},
    ]


# --- Component and modal rendering tests -----------------------------------


def test_render_notes_grid_empty_state() -> None:
    grid = render_notes_grid([])
    texts = _collect_texts(grid)

    assert EMPTY_STATE_TEXT in texts
    assert "Bearbeiten" not in texts
    assert "Löschen" not in texts
    assert _find_by_type(grid, dbc.Checkbox) == []


def test_render_notes_grid_text_note() -> None:
    note = _text_note()
    assert isinstance(render_note_card(note), dbc.Col)

    grid = render_notes_grid([note])
    texts = _collect_texts(grid)
    ids = _collect_ids(grid)

    assert "Reiseideen" in texts
    assert note["body"] in texts
    assert "Bearbeiten" in texts
    assert "Löschen" in texts
    assert {"type": "edit-note-btn", "note_id": note["id"]} in ids
    assert {"type": "delete-note-btn", "note_id": note["id"]} in ids
    assert _find_by_type(grid, dbc.Checkbox) == []

    blank_title = render_notes_grid([{**note, "title": "   "}])
    assert "   " not in _collect_texts(blank_title)
    assert note["body"] in _collect_texts(blank_title)


def test_render_notes_grid_checklist_note() -> None:
    note = _checklist_note()
    grid = render_notes_grid([note])
    texts = _collect_texts(grid)

    assert "Wocheneinkauf" in texts
    assert "Milch" in texts
    assert "Brot" in texts
    assert "Bearbeiten" in texts
    assert "Löschen" in texts

    checkboxes = _find_by_type(grid, dbc.Checkbox)
    assert len(checkboxes) == 2
    assert [(cb.label, cb.value) for cb in checkboxes] == [("Milch", True), ("Brot", False)]
    assert [cb.id for cb in checkboxes] == [
        {"type": "card-item-check", "note_id": note["id"], "item_id": "item-1"},
        {"type": "card-item-check", "note_id": note["id"], "item_id": "item-2"},
    ]


def test_render_notes_grid_multiple_notes_preserves_order() -> None:
    grid = render_notes_grid([_text_note("note-text-1"), _checklist_note("note-check-1")])
    texts = _collect_texts(grid)

    assert "Reiseideen" in texts
    assert "Wocheneinkauf" in texts
    assert texts.index("Reiseideen") < texts.index("Wocheneinkauf")
    assert len(_find_by_type(grid, dbc.Col)) == 2


def test_build_error_banner() -> None:
    banner = build_error_banner()
    assert isinstance(banner, dbc.Alert)
    assert banner.id == "error-banner-alert"
    assert banner.is_open is False
    assert banner.color == "danger"
    assert banner.dismissable is True

    texts = _collect_texts(banner)
    ids = _collect_ids(banner)
    assert any(text.startswith("Das Backend ist derzeit nicht erreichbar.") for text in texts)
    assert "Erneut laden" in texts
    assert "error-banner-text" in ids
    assert "retry-load-btn" in ids


def test_build_editor_modal() -> None:
    modal = build_editor_modal()
    assert isinstance(modal, dbc.Modal)
    assert modal.id == "editor-modal"
    assert modal.is_open is False

    ids = _collect_ids(modal)
    for required_id in (
        "editor-modal-title",
        "editor-error-alert",
        "editor-title-input",
        "editor-body-input",
        "editor-checklist-items",
        "add-draft-item-btn",
        "editor-cancel-btn",
        "editor-save-btn",
    ):
        assert required_id in ids

    texts = _collect_texts(modal)
    for required_text in (
        "Neue Notiz",
        "Titel (optional)",
        "Notizinhalt eingeben",
        "Eintrag hinzufügen",
        "Abbrechen",
        "Speichern",
    ):
        assert required_text in texts


def test_build_delete_modal() -> None:
    modal = build_delete_modal()
    assert isinstance(modal, dbc.Modal)
    assert modal.id == "delete-modal"
    assert modal.is_open is False

    ids = _collect_ids(modal)
    assert "delete-cancel-btn" in ids
    assert "delete-confirm-btn" in ids

    texts = _collect_texts(modal)
    for required_text in (
        "Notiz wirklich löschen?",
        "Diese Aktion kann nicht rückgängig gemacht werden.",
        "Abbrechen",
        "Löschen",
    ):
        assert required_text in texts


def test_render_draft_items() -> None:
    assert render_draft_items([]) == []

    items = _draft_items()
    rows = render_draft_items(items)
    assert isinstance(rows, list)
    assert all(isinstance(row, dbc.InputGroup) for row in rows)
    assert len(rows) == len(items)

    texts = _collect_texts(rows)
    ids = _collect_ids(rows)
    for index in range(len(items)):
        for type_name in (
            "draft-item-check",
            "draft-item-text",
            "draft-item-up",
            "draft-item-down",
            "draft-item-remove",
        ):
            assert {"type": type_name, "index": index} in ids

    assert "Eintrag eingeben" in texts
    assert "Nach oben" in texts
    assert "Nach unten" in texts
    assert "Entfernen" in texts

    checkboxes = _find_by_type(rows, dbc.Checkbox)
    assert [(cb.id, cb.value) for cb in checkboxes] == [
        ({"type": "draft-item-check", "index": 0}, True),
        ({"type": "draft-item-check", "index": 1}, False),
    ]

    text_inputs = _find_by_type(rows, dbc.Input)
    assert [ti.value for ti in text_inputs] == ["Milch", "Brot"]

    buttons = _find_by_type(rows, dbc.Button)
    disabled: dict[Any, Any] = {
        (button.id["type"], button.id["index"]): getattr(button, "disabled", False)
        for button in buttons
    }
    assert disabled[("draft-item-up", 0)] is True
    assert disabled[("draft-item-down", 0)] is False
    assert disabled[("draft-item-up", 1)] is False
    assert disabled[("draft-item-down", 1)] is True


# --- Draft checklist helper tests -------------------------------------------


def test_sync_draft_inputs_updates_values_without_mutating_original() -> None:
    items = _draft_items()
    before = [dict(item) for item in items]

    result = sync_draft_inputs(items, ["  Seife  ", None], [None, True])

    assert result == [
        # checks[0] is None -> coerced to False (raw_check falsy), not kept as True.
        {"id": "d-1", "text": "  Seife  ", "is_checked": False},
        {"id": None, "text": "", "is_checked": True},
    ]
    assert items == before
    assert all(result[index] is not items[index] for index in range(len(items)))

    # Empty input list returns a new empty list without touching anything.
    assert sync_draft_inputs([], [], []) == []

    # Shorter arrays fall back to existing item values; extra entries are ignored.
    fallback = sync_draft_inputs(items, ["Geändert"], [True, False, True])
    assert fallback == [
        {"id": "d-1", "text": "Geändert", "is_checked": True},
        {"id": None, "text": "Brot", "is_checked": False},
    ]


def test_add_draft_item_appends_default_item_immutably() -> None:
    assert add_draft_item([]) == [{"id": None, "text": "", "is_checked": False}]

    items = _draft_items()
    before = [dict(item) for item in items]
    result = add_draft_item(items)

    assert len(result) == len(items) + 1
    assert result[-1] == {"id": None, "text": "", "is_checked": False}
    assert result[:-1] == items
    assert items == before
    assert result[0] is not items[0]


def test_move_draft_item_up_down_and_boundary_clamping() -> None:
    items = [
        {"id": "a", "text": "A", "is_checked": False},
        {"id": "b", "text": "B", "is_checked": False},
        {"id": "c", "text": "C", "is_checked": False},
    ]
    before = [dict(item) for item in items]

    moved_up = move_draft_item(items, 1, -1)
    assert [item["id"] for item in moved_up] == ["b", "a", "c"]

    moved_down = move_draft_item(items, 1, 1)
    assert [item["id"] for item in moved_down] == ["a", "c", "b"]

    # Boundary clamping at first and last index.
    assert move_draft_item(items, 0, -1) == before
    assert move_draft_item(items, 2, 1) == before

    # Out-of-range indices and empty lists are safe no-ops.
    assert move_draft_item(items, -1, 1) == before
    assert move_draft_item(items, 99, 1) == before
    assert move_draft_item([], 0, -1) == []

    assert items == before
    assert moved_up[0] is not items[0]


def test_remove_draft_item_handles_positions_and_out_of_bounds() -> None:
    items = [
        {"id": "a", "text": "A", "is_checked": False},
        {"id": "b", "text": "B", "is_checked": False},
        {"id": "c", "text": "C", "is_checked": False},
    ]
    before = [dict(item) for item in items]

    assert [item["id"] for item in remove_draft_item(items, 1)] == ["a", "c"]
    assert [item["id"] for item in remove_draft_item(items, 0)] == ["b", "c"]
    assert [item["id"] for item in remove_draft_item(items, 2)] == ["a", "b"]
    assert remove_draft_item([{"id": "a", "text": "A", "is_checked": False}], 0) == []

    # Out-of-range indices are safe no-ops.
    assert remove_draft_item(items, -1) == before
    assert remove_draft_item(items, 5) == before
    assert remove_draft_item([], 0) == []

    assert items == before
    assert remove_draft_item(items, 0)[0] is not items[0]


# --- Draft validation tests --------------------------------------------------


@pytest.mark.parametrize(
    ("title", "body"),
    [
        ("  Titel  ", "  Inhalt  "),
        ("  Titel  ", None),
        (None, "  Inhalt  "),
        ("  Titel  ", "   "),
    ],
)
def test_validate_note_draft_valid_text_notes(title: str | None, body: str | None) -> None:
    payload, error = validate_note_draft("text", title, body, [])

    assert error is None
    assert payload == {
        "note_type": "text",
        "title": (title or "").strip(),
        "body": (body or "").strip(),
        "items": [],
    }


def test_validate_note_draft_valid_checklist_notes() -> None:
    items = [
        {"id": "item-1", "text": "  Milch  ", "is_checked": False},
        {"id": "item-2", "text": "Brot", "is_checked": True},
    ]
    payload, error = validate_note_draft("checklist", "  Einkauf  ", None, items)

    assert error is None
    assert payload == {
        "note_type": "checklist",
        "title": "Einkauf",
        "body": None,
        "items": [
            {"id": "item-1", "text": "Milch", "is_checked": False},
            {"id": "item-2", "text": "Brot", "is_checked": True},
        ],
    }

    # Blank title with non-empty items is still valid; blank rows are dropped.
    payload, error = validate_note_draft(
        "checklist",
        "   ",
        None,
        [
            {"id": "item-1", "text": "Milch", "is_checked": False},
            {"id": "item-2", "text": "   ", "is_checked": True},
            {"id": None, "text": "", "is_checked": False},
        ],
    )
    assert error is None
    assert payload == {
        "note_type": "checklist",
        "title": "",
        "body": None,
        "items": [{"id": "item-1", "text": "Milch", "is_checked": False}],
    }

    # Title-only checklist note without items is valid (mirrors backend rule).
    payload, error = validate_note_draft("checklist", "Nur Titel", None, [])
    assert error is None
    assert payload == {
        "note_type": "checklist",
        "title": "Nur Titel",
        "body": None,
        "items": [],
    }


@pytest.mark.parametrize(
    ("note_type", "title", "body", "items"),
    [
        ("text", "   ", " \n\t ", []),
        ("text", None, None, []),
        ("text", "", "", []),
        ("checklist", "", None, []),
        ("checklist", "  ", None, [{"id": None, "text": "   ", "is_checked": False}]),
    ],
)
def test_validate_note_draft_rejects_empty_notes_with_empty_note_error(
    note_type: Literal["text", "checklist"],
    title: str | None,
    body: str | None,
    items: list[dict[str, Any]],
) -> None:
    payload, error = validate_note_draft(note_type, title, body, items)

    assert payload is None
    assert error == EMPTY_NOTE_ERROR

    assert isinstance(EMPTY_NOTE_ERROR, str)
    assert EMPTY_NOTE_ERROR.strip() != ""
