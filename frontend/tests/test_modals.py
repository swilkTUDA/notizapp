"""Unit tests for German editor/delete modals, draft rows, and label chips."""

from collections.abc import Iterator
from typing import Any

import dash_bootstrap_components as dbc
from dash import dcc, html

from notizapp_frontend.colors import DEFAULT_NOTE_COLOR, color_label, color_palette
from notizapp_frontend.modals import (
    build_delete_modal,
    build_editor_modal,
    render_color_picker,
    render_draft_items,
    render_draft_labels,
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


def test_build_editor_modal_color_and_label_controls() -> None:
    modal = build_editor_modal()

    color_store = _find_by_id(modal, "editor-color-store")
    assert isinstance(color_store, dcc.Store)
    assert color_store.data == DEFAULT_NOTE_COLOR == "default"

    color_picker = _find_by_id(modal, "editor-color-picker")
    assert isinstance(color_picker, html.Div)

    datalist = _find_by_id(modal, "editor-label-datalist")
    assert isinstance(datalist, html.Datalist)

    label_input = _find_by_id(modal, "editor-label-input")
    assert isinstance(label_input, dbc.Input)
    assert label_input.list == "editor-label-datalist"
    assert label_input.className == "form-control"
    assert label_input.maxLength == 50
    assert label_input.type == "text"
    assert label_input.value == ""

    add_label_button = _find_by_id(modal, "editor-add-label-btn")
    assert isinstance(add_label_button, dbc.Button)
    assert add_label_button.children == "Hinzufügen"
    assert add_label_button.type == "button"

    feedback = _find_by_id(modal, "editor-label-feedback")
    assert isinstance(feedback, html.Div)

    labels_container = _find_by_id(modal, "editor-labels-container")
    assert isinstance(labels_container, html.Div)

    label_texts = {
        getattr(comp, "children", None)
        for comp in _iter_components(modal)
        if isinstance(comp, dbc.Label)
    }
    assert "Farbe" in label_texts
    assert "Labels" in label_texts

    wrapper_ids: set[Any] = set()
    for wrapper_id in ("editor-body-wrapper", "editor-checklist-wrapper"):
        wrapper = _find_by_id(modal, wrapper_id)
        for comp in _iter_components(wrapper):
            wrapper_ids.add(getattr(comp, "id", None))
    assert "editor-label-input" not in wrapper_ids

    modal_ids = {
        comp_id
        for comp in _iter_components(modal)
        if isinstance(comp_id := getattr(comp, "id", None), str)
    }
    assert "editor-color-input" not in modal_ids


def test_editor_label_input_live_suggestion_props() -> None:
    modal = build_editor_modal()
    label_input = _find_by_id(modal, "editor-label-input")
    assert isinstance(label_input, dbc.Input)
    assert label_input.debounce is False
    assert label_input.n_submit == 0
    assert label_input.autoComplete == "off"


def test_editor_label_suggestions_container_present() -> None:
    modal = build_editor_modal()
    suggestions = _find_by_id(modal, "editor-label-suggestions")
    assert isinstance(suggestions, html.Div)
    assert "d-flex" in suggestions.className and "flex-column" in suggestions.className
    ids = [getattr(comp, "id", None) for comp in _iter_components(modal)]
    assert ids.count("editor-label-suggestions") == 1
    assert ids.index("editor-label-input") < ids.index("editor-label-suggestions")


def test_render_color_picker_teal_selection() -> None:
    picker = render_color_picker("teal")
    assert isinstance(picker, html.Div)

    palette = color_palette()
    assert len(palette) == 8

    by_key: dict[str, html.Button] = {}
    for key, label, hex_color in palette:
        swatch = _find_by_id(picker, {"type": "editor-color-swatch", "color": key})
        assert isinstance(swatch, html.Button)
        assert swatch.type == "button"
        assert swatch.n_clicks == 0
        assert swatch.style["backgroundColor"] == hex_color
        assert swatch.style["borderRadius"] == "50%"
        assert swatch.title == f"Farbe: {label}"
        assert getattr(swatch, "aria-label") == f"Farbe: {label}"
        by_key[key] = swatch
    assert len(by_key) == 8

    teal = by_key["teal"]
    assert teal.children == "✓"
    assert getattr(teal, "aria-pressed") == "true"
    assert "#212529" in teal.style["border"]

    for key, swatch in by_key.items():
        if key == "teal":
            continue
        assert swatch.children == ""
        assert getattr(swatch, "aria-pressed") == "false"
        assert swatch.style["border"] != ""

    readout = _find_by_id(picker, "editor-color-readout")
    assert readout.children == f"Farbe: {color_label('teal')}"


def test_render_color_picker_default_and_white_swatch_border() -> None:
    picker = render_color_picker()

    default_swatch = _find_by_id(picker, {"type": "editor-color-swatch", "color": "default"})
    assert default_swatch.children == "✓"
    assert getattr(default_swatch, "aria-pressed") == "true"
    assert default_swatch.style["backgroundColor"] == "#ffffff"
    assert "#212529" in default_swatch.style["border"]

    readout = _find_by_id(picker, "editor-color-readout")
    assert readout.children == f"Farbe: {color_label(DEFAULT_NOTE_COLOR)}"

    yellow_picker = render_color_picker("yellow")
    white_swatch = _find_by_id(yellow_picker, {"type": "editor-color-swatch", "color": "default"})
    assert white_swatch.style["border"] == "1px solid #6c757d"


def test_render_color_picker_unknown_color_falls_back_to_default() -> None:
    picker = render_color_picker("unknown-color")

    default_swatch = _find_by_id(picker, {"type": "editor-color-swatch", "color": "default"})
    assert default_swatch.children == "✓"
    assert getattr(default_swatch, "aria-pressed") == "true"

    for key, _label, _hex_code in color_palette():
        if key == DEFAULT_NOTE_COLOR:
            continue
        swatch = _find_by_id(picker, {"type": "editor-color-swatch", "color": key})
        assert swatch.children == ""
        assert getattr(swatch, "aria-pressed") == "false"

    readout = _find_by_id(picker, "editor-color-readout")
    assert readout.children == f"Farbe: {color_label(DEFAULT_NOTE_COLOR)}"


def test_build_editor_modal_color_picker_and_store() -> None:
    modal = build_editor_modal()

    color_store = _find_by_id(modal, "editor-color-store")
    assert isinstance(color_store, dcc.Store)
    assert color_store.data == DEFAULT_NOTE_COLOR

    color_picker = _find_by_id(modal, "editor-color-picker")
    assert isinstance(color_picker, html.Div)

    for key, _label, _hex_code in color_palette():
        swatch = _find_by_id(color_picker, {"type": "editor-color-swatch", "color": key})
        assert isinstance(swatch, html.Button)

    active = _find_by_id(color_picker, {"type": "editor-color-swatch", "color": DEFAULT_NOTE_COLOR})
    assert active.children == "✓"
    assert getattr(active, "aria-pressed") == "true"

    modal_ids = {
        comp_id
        for comp in _iter_components(modal)
        if isinstance(comp_id := getattr(comp, "id", None), str)
    }
    assert "editor-color-input" not in modal_ids


def test_render_draft_labels_renders_removable_chips() -> None:
    chips = render_draft_labels(["Arbeit", "Privat"])
    assert len(chips) == 2
    assert all(isinstance(chip, dbc.Badge) for chip in chips)

    for idx, label in enumerate(["Arbeit", "Privat"]):
        chip = chips[idx]
        assert chip.children[0].children == label
        remove_button = _find_by_id(chip, {"type": "remove-draft-label-btn", "index": idx})
        assert isinstance(remove_button, html.Button)
        assert remove_button.children == "✕"
        assert remove_button.type == "button"
        assert remove_button.n_clicks == 0
        assert remove_button.title == f"Label {label} entfernen"


def test_render_draft_labels_empty_and_multiple_german_labels() -> None:
    assert render_draft_labels([]) == []

    labels = ["Büro", "Überweisung", "Grün", "Wichtig", "Ideen"]
    chips = render_draft_labels(labels)
    assert len(chips) == 5
    assert all(isinstance(chip, dbc.Badge) for chip in chips)
    assert labels == ["Büro", "Überweisung", "Grün", "Wichtig", "Ideen"]

    for idx, label in enumerate(labels):
        assert chips[idx].children[0].children == label
        remove_button = _find_by_id(chips[idx], {"type": "remove-draft-label-btn", "index": idx})
        assert remove_button.id == {"type": "remove-draft-label-btn", "index": idx}
        assert remove_button.title == f"Label {label} entfernen"
