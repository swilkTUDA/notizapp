"""Tests for the Notizapp page layout."""

from typing import Any

import dash_bootstrap_components as dbc
from dash import dcc, html

from notizapp_frontend.components import build_error_banner
from notizapp_frontend.layout import build_layout
from notizapp_frontend.modals import build_delete_modal, build_editor_modal


def _walk_components(node: Any) -> list[Any]:
    """Return all components in a Dash component tree via depth-first traversal."""
    nodes: list[Any] = [node]
    children = getattr(node, "children", None)
    if isinstance(children, (list, tuple)):
        for child in children:
            nodes.extend(_walk_components(child))
    elif children is not None and not isinstance(children, (str, int, float, bool)):
        nodes.extend(_walk_components(children))
    return nodes


def _find_by_id(root: Any, component_id: str) -> Any:
    """Return the single component matching `component_id`, asserting uniqueness."""
    matches = [node for node in _walk_components(root) if getattr(node, "id", None) == component_id]
    assert len(matches) == 1, (
        f"Expected exactly 1 component with id={component_id!r}, found {len(matches)}"
    )
    return matches[0]


def test_build_layout_renders_german_header_and_creation_buttons() -> None:
    layout = build_layout()
    assert isinstance(layout, dbc.Container)

    headings = [node for node in _walk_components(layout) if isinstance(node, html.H1)]
    assert any(h.children == "Notizapp" for h in headings)

    new_text_btn = _find_by_id(layout, "new-text-note-btn")
    assert isinstance(new_text_btn, dbc.Button)
    assert new_text_btn.children == "Neue Textnotiz"

    new_checklist_btn = _find_by_id(layout, "new-checklist-btn")
    assert isinstance(new_checklist_btn, dbc.Button)
    assert new_checklist_btn.children == "Neue Checkliste"


def test_build_layout_declares_all_eight_stores_with_typed_initial_data() -> None:
    layout = build_layout()

    notes_store = _find_by_id(layout, "notes-store")
    assert isinstance(notes_store, dcc.Store)
    assert notes_store.data == []

    error_store = _find_by_id(layout, "error-store")
    assert isinstance(error_store, dcc.Store)
    assert error_store.data is None

    refresh_trigger = _find_by_id(layout, "refresh-trigger")
    assert isinstance(refresh_trigger, dcc.Store)
    assert type(refresh_trigger.data) is int
    assert refresh_trigger.data == 0

    editor_modal_store = _find_by_id(layout, "editor-modal-store")
    assert isinstance(editor_modal_store, dcc.Store)
    assert editor_modal_store.data == {
        "open": False,
        "mode": "create",
        "note_type": "text",
        "note_id": None,
    }

    draft_items_store = _find_by_id(layout, "draft-items-store")
    assert isinstance(draft_items_store, dcc.Store)
    assert draft_items_store.data == []

    delete_target_store = _find_by_id(layout, "delete-target-store")
    assert isinstance(delete_target_store, dcc.Store)
    assert delete_target_store.data is None

    draft_labels_store = _find_by_id(layout, "draft-labels-store")
    assert isinstance(draft_labels_store, dcc.Store)
    assert draft_labels_store.data == []

    available_labels_store = _find_by_id(layout, "available-labels-store")
    assert isinstance(available_labels_store, dcc.Store)
    assert available_labels_store.data == []


def test_build_layout_renders_global_search_and_label_filter_toolbar() -> None:
    layout = build_layout()

    search_input = _find_by_id(layout, "global-search-input")
    assert isinstance(search_input, dbc.Input)
    assert search_input.type == "search"
    assert search_input.debounce is True
    assert search_input.placeholder == "Notizen durchsuchen"

    label_filter = _find_by_id(layout, "global-label-filter")
    assert isinstance(label_filter, dcc.Dropdown)
    assert label_filter.options == []
    assert label_filter.value is None
    assert label_filter.clearable is True
    assert label_filter.placeholder == "Nach Label filtern"


def test_build_layout_mounts_banner_grid_and_modals() -> None:
    layout = build_layout()

    notes_grid = _find_by_id(layout, "notes-grid-container")
    assert isinstance(notes_grid, html.Div)

    expected_banner = build_error_banner()
    assert isinstance(expected_banner.id, str)
    mounted_banner = _find_by_id(layout, expected_banner.id)
    assert isinstance(mounted_banner, dbc.Alert)

    expected_editor = build_editor_modal()
    assert isinstance(expected_editor.id, str)
    mounted_editor = _find_by_id(layout, expected_editor.id)
    assert isinstance(mounted_editor, dbc.Modal)

    expected_delete = build_delete_modal()
    assert isinstance(expected_delete.id, str)
    mounted_delete = _find_by_id(layout, expected_delete.id)
    assert isinstance(mounted_delete, dbc.Modal)


def test_build_layout_returns_fresh_store_data_per_call() -> None:
    layout_a = build_layout()
    layout_b = build_layout()

    for store_id in ("notes-store", "editor-modal-store", "draft-items-store"):
        store_a = _find_by_id(layout_a, store_id)
        store_b = _find_by_id(layout_b, store_id)
        assert store_a.data is not store_b.data


def test_build_layout_has_no_duplicate_string_ids() -> None:
    layout = build_layout()
    string_ids = [
        node.id for node in _walk_components(layout) if isinstance(getattr(node, "id", None), str)
    ]
    assert len(string_ids) == len(set(string_ids))
