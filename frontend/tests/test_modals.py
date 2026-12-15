"""Unit tests for German editor/delete modals and checklist draft row renderer."""

from collections.abc import Iterator
from typing import Any

import dash_bootstrap_components as dbc

from notizapp_frontend.modals import (
    build_delete_modal,
    build_editor_modal,
    render_draft_items,
)


def _iter_components(node: Any) -> Iterator[Any]:
    if node is None or isinstance(node, (str, int, float, bool)):
        return
    yield node
    children = getattr(node, "children", None)
    if children is None:
        return
    if isinstance(children, (list, tuple)):
        for child in children:
            yield from _iter_components(child)
    elif isinstance(children, (str, int, float, bool)):
        return
    else:
        yield from _iter_components(children)


def _find_by_id(root: Any, target_id: str | dict[str, Any]) -> Any:
    for comp in _iter_components(root):
        if getattr(comp, "id", None) == target_id:
            return comp
    raise AssertionError(f"Component with id={target_id!r} not found")


def test_build_editor_modal_structure_and_german_labels() -> None:
    modal = build_editor_modal()
    assert isinstance(modal, dbc.Modal)
    assert modal.id == "editor-modal"
    assert modal.is_open is False

    title = _find_by_id(modal, "editor-modal-title")
    assert title.children == "Neue Notiz"

    alert = _find_by_id(modal, "editor-error-alert")
    assert isinstance(alert, dbc.Alert)
    assert alert.color == "danger"
    assert alert.is_open is False

    title_input = _find_by_id(modal, "editor-title-input")
    assert title_input.placeholder == "Titel (optional)"
    assert title_input.maxLength == 200

    body_wrapper = _find_by_id(modal, "editor-body-wrapper")
    body_input = _find_by_id(body_wrapper, "editor-body-input")
    assert body_input.placeholder == "Notizinhalt eingeben"

    checklist_wrapper = _find_by_id(modal, "editor-checklist-wrapper")
    checklist_items = _find_by_id(checklist_wrapper, "editor-checklist-items")
    assert checklist_items.id == "editor-checklist-items"
    add_button = _find_by_id(checklist_wrapper, "add-draft-item-btn")
    assert add_button.children == "Eintrag hinzufügen"

    cancel_button = _find_by_id(modal, "editor-cancel-btn")
    assert cancel_button.children == "Abbrechen"
    save_button = _find_by_id(modal, "editor-save-btn")
    assert save_button.children == "Speichern"


def test_build_delete_modal_structure_and_german_labels() -> None:
    modal = build_delete_modal()
    assert isinstance(modal, dbc.Modal)
    assert modal.id == "delete-modal"
    assert modal.is_open is False
    assert "Notiz wirklich löschen?" in str(modal)

    cancel_button = _find_by_id(modal, "delete-cancel-btn")
    assert cancel_button.children == "Abbrechen"

    confirm_button = _find_by_id(modal, "delete-confirm-btn")
    assert confirm_button.children == "Löschen"
    assert confirm_button.color == "danger"


def test_render_draft_items_single_item() -> None:
    rows = render_draft_items([{"id": None, "text": "Brot", "is_checked": False}])
    assert len(rows) == 1
    row = rows[0]
    assert isinstance(row, dbc.InputGroup)

    check = _find_by_id(row, {"type": "draft-item-check", "index": 0})
    assert check.value is False

    text_input = _find_by_id(row, {"type": "draft-item-text", "index": 0})
    assert text_input.value == "Brot"

    up_button = _find_by_id(row, {"type": "draft-item-up", "index": 0})
    assert up_button.children == "↑"
    assert up_button.disabled is True

    down_button = _find_by_id(row, {"type": "draft-item-down", "index": 0})
    assert down_button.children == "↓"
    assert down_button.disabled is True

    remove_button = _find_by_id(row, {"type": "draft-item-remove", "index": 0})
    assert remove_button.children == "✕"


def test_render_draft_items_multiple_items_order_and_disabled_bounds() -> None:
    items: list[dict[str, Any]] = [
        {"id": "1", "text": "Äpfel", "is_checked": True},
        {"id": "2", "text": "Brot", "is_checked": False},
        {"id": "3", "text": "Müsli", "is_checked": True},
    ]
    rows = render_draft_items(items)
    assert len(rows) == 3
    assert all(isinstance(row, dbc.InputGroup) for row in rows)

    expected_texts = ["Äpfel", "Brot", "Müsli"]
    expected_checked = [True, False, True]
    for index in range(3):
        check = _find_by_id(rows[index], {"type": "draft-item-check", "index": index})
        assert check.value is expected_checked[index]

        text_input = _find_by_id(rows[index], {"type": "draft-item-text", "index": index})
        assert text_input.value == expected_texts[index]

        up_button = _find_by_id(rows[index], {"type": "draft-item-up", "index": index})
        down_button = _find_by_id(rows[index], {"type": "draft-item-down", "index": index})
        if index == 0:
            assert up_button.disabled is True
            assert down_button.disabled is False
        elif index == 2:
            assert up_button.disabled is False
            assert down_button.disabled is True
        else:
            assert up_button.disabled is False
            assert down_button.disabled is False


def test_render_draft_items_empty_and_missing_fields() -> None:
    assert render_draft_items([]) == []

    rows = render_draft_items([{}, {"text": None, "is_checked": True}])
    assert len(rows) == 2

    first_text = _find_by_id(rows[0], {"type": "draft-item-text", "index": 0})
    assert first_text.value == ""
    first_check = _find_by_id(rows[0], {"type": "draft-item-check", "index": 0})
    assert first_check.value is False

    second_text = _find_by_id(rows[1], {"type": "draft-item-text", "index": 1})
    assert second_text.value == ""
    second_check = _find_by_id(rows[1], {"type": "draft-item-check", "index": 1})
    assert second_check.value is True
