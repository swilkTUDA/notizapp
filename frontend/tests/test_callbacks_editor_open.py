"""Tests for the editor modal open/populate/cancel callback (issue #24)."""

import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from dash import Dash, Input, Output
from dash.exceptions import PreventUpdate

from notizapp_frontend import callbacks_editor_open
from notizapp_frontend.callbacks_editor_open import (
    HIDDEN_STYLE,
    VISIBLE_STYLE,
    build_editor_meta_state,
    build_editor_open_state,
    register_editor_open_callback,
    resolve_editor_color,
)
from notizapp_frontend.colors import DEFAULT_NOTE_COLOR, color_options
from notizapp_frontend.draft_helpers import add_draft_item
from notizapp_frontend.layout import build_layout

TEXT_NOTE: dict[str, Any] = {
    "id": 1,
    "note_type": "text",
    "title": "Einkaufen",
    "body": "Brot und Milch",
    "items": [],
    "created_at": "2026-01-01T10:00:00+00:00",
    "updated_at": "2026-01-01T10:00:00+00:00",
}

CHECKLIST_NOTE: dict[str, Any] = {
    "id": 2,
    "note_type": "checklist",
    "title": "Projekte",
    "body": None,
    "items": [
        {"id": "item-c", "text": "Drittes", "is_checked": False, "position": 2},
        {"id": "item-a", "text": "Erstes", "is_checked": True, "position": 0},
        {"id": "item-b", "text": "Zweites", "is_checked": False, "position": 1},
    ],
    "created_at": "2026-01-02T10:00:00+00:00",
    "updated_at": "2026-01-02T10:00:00+00:00",
}

NOTES: list[dict[str, Any]] = [TEXT_NOTE, CHECKLIST_NOTE]

NEW_TEXT_STATE: tuple[Any, ...] = (
    True,
    "Neue Textnotiz",
    {"open": True, "mode": "create", "note_type": "text", "note_id": None},
    "",
    "",
    [],
    {"display": "block"},
    {"display": "none"},
    False,
    "",
)

NEW_CHECKLIST_STATE: tuple[Any, ...] = (
    True,
    "Neue Checkliste",
    {"open": True, "mode": "create", "note_type": "checklist", "note_id": None},
    "",
    "",
    [{"id": None, "text": "", "is_checked": False}],
    {"display": "none"},
    {"display": "block"},
    False,
    "",
)

CANCELLED_STATE: tuple[Any, ...] = (
    False,
    "Neue Notiz",
    {"open": False, "mode": "create", "note_type": "text", "note_id": None},
    "",
    "",
    [],
    {"display": "block"},
    {"display": "none"},
    False,
    "",
)


def _ctx(triggered: Any, triggered_id: Any) -> SimpleNamespace:
    return SimpleNamespace(triggered=triggered, triggered_id=triggered_id)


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


def test_new_text_note_state() -> None:
    state = build_editor_open_state("new-text-note-btn", [])

    assert state == NEW_TEXT_STATE
    assert state[0] is True
    assert state[1] == "Neue Textnotiz"
    assert state[2] == {"open": True, "mode": "create", "note_type": "text", "note_id": None}
    assert state[3] == ""
    assert state[4] == ""
    assert state[5] == []
    assert state[6] == {"display": "block"}
    assert state[7] == {"display": "none"}
    assert state[8] is False
    assert state[9] == ""


def test_new_checklist_state() -> None:
    state = build_editor_open_state("new-checklist-btn", [])

    assert state == NEW_CHECKLIST_STATE
    assert state[0] is True
    assert state[1] == "Neue Checkliste"
    assert state[2] == {
        "open": True,
        "mode": "create",
        "note_type": "checklist",
        "note_id": None,
    }
    assert state[5] == add_draft_item([])
    assert len(state[5]) == 1
    assert state[5][0]["text"] == ""
    assert state[5][0]["is_checked"] is False
    assert state[6] == {"display": "none"}
    assert state[7] == {"display": "block"}
    assert state[8] is False
    assert state[9] == ""


def test_build_editor_open_state_returns_fresh_style_copies() -> None:
    state = build_editor_open_state("new-checklist-btn", [])

    body_style, checklist_style = state[6], state[7]
    body_style["display"] = "muted"
    checklist_style["display"] = "muted"

    assert VISIBLE_STYLE == {"display": "block"}
    assert HIDDEN_STYLE == {"display": "none"}


def test_edit_text_note_populates_fields() -> None:
    state = build_editor_open_state({"type": "edit-note-btn", "note_id": 1}, NOTES)

    assert state[0] is True
    assert state[1] == "Textnotiz bearbeiten"
    assert state[2] == {"open": True, "mode": "edit", "note_type": "text", "note_id": 1}
    assert state[3] == "Einkaufen"
    assert state[4] == "Brot und Milch"
    assert state[5] == []
    assert state[6] == {"display": "block"}
    assert state[7] == {"display": "none"}
    assert state[8] is False
    assert state[9] == ""

    # None title and body normalize to empty strings.
    notes: list[dict[str, Any]] = [
        {"id": 7, "note_type": "text", "title": None, "body": None, "items": []},
    ]
    sparse_state = build_editor_open_state({"type": "edit-note-btn", "note_id": 7}, notes)

    assert sparse_state[3] == ""
    assert sparse_state[4] == ""
    assert sparse_state[2]["note_id"] == 7


def test_edit_checklist_note_populates_and_sorts_items() -> None:
    state = build_editor_open_state({"type": "edit-note-btn", "note_id": 2}, NOTES)

    assert state[0] is True
    assert state[1] == "Checkliste bearbeiten"
    assert state[2] == {"open": True, "mode": "edit", "note_type": "checklist", "note_id": 2}
    assert state[3] == "Projekte"
    assert state[4] == ""
    assert state[5] == [
        {"id": "item-a", "text": "Erstes", "is_checked": True},
        {"id": "item-b", "text": "Zweites", "is_checked": False},
        {"id": "item-c", "text": "Drittes", "is_checked": False},
    ]
    assert state[6] == {"display": "none"}
    assert state[7] == {"display": "block"}
    assert state[8] is False
    assert state[9] == ""


def test_edit_checklist_note_without_positions_keeps_order_and_filters_junk() -> None:
    notes: list[dict[str, Any]] = [
        {
            "id": "uuid-3",
            "note_type": "checklist",
            "title": "Ohne Position",
            "items": ["junk", {"text": "Eine", "is_checked": True}, {"text": None}],
        },
    ]

    state = build_editor_open_state({"type": "edit-note-btn", "note_id": "uuid-3"}, notes)

    assert state[1] == "Checkliste bearbeiten"
    assert state[5] == [
        {"id": None, "text": "Eine", "is_checked": True},
        {"id": None, "text": "", "is_checked": False},
    ]


def test_edit_note_matches_string_or_int_note_id() -> None:
    state = build_editor_open_state({"type": "edit-note-btn", "note_id": "2"}, NOTES)

    assert state[0] is True
    assert state[1] == "Checkliste bearbeiten"
    # The note's native id is preserved in the modal store, not the trigger value.
    assert state[2]["note_id"] == 2


def test_edit_note_preserves_string_note_id_from_int_trigger() -> None:
    notes: list[dict[str, Any]] = [
        {"id": "2", "note_type": "text", "title": "Zwei", "body": "Inhalt"},
    ]

    state = build_editor_open_state({"type": "edit-note-btn", "note_id": 2}, notes)

    assert state[2]["note_id"] == "2"
    assert state[3] == "Zwei"
    assert state[4] == "Inhalt"


def test_edit_missing_note_raises_prevent_update() -> None:
    with pytest.raises(PreventUpdate):
        build_editor_open_state({"type": "edit-note-btn", "note_id": 999}, NOTES)

    with pytest.raises(PreventUpdate):
        build_editor_open_state({"type": "edit-note-btn", "note_id": None}, NOTES)

    with pytest.raises(PreventUpdate):
        build_editor_open_state({"type": "edit-note-btn", "note_id": 1}, [])


def test_cancel_closes_and_resets_modal() -> None:
    state = build_editor_open_state("editor-cancel-btn", NOTES)

    assert state == CANCELLED_STATE
    assert state[0] is False
    assert state[1] == "Neue Notiz"
    assert state[2] == {"open": False, "mode": "create", "note_type": "text", "note_id": None}
    assert state[3] == ""
    assert state[4] == ""
    assert state[5] == []
    assert state[6] == {"display": "block"}
    assert state[7] == {"display": "none"}
    assert state[8] is False
    assert state[9] == ""


def test_unknown_trigger_raises_prevent_update() -> None:
    with pytest.raises(PreventUpdate):
        build_editor_open_state(None, [])

    with pytest.raises(PreventUpdate):
        build_editor_open_state("unknown-btn", [])

    with pytest.raises(PreventUpdate):
        build_editor_open_state({"type": "delete-note-btn", "note_id": 1}, NOTES)

    with pytest.raises(PreventUpdate):
        build_editor_open_state({"note_id": 1}, NOTES)


def test_register_editor_open_callback_wires_dash_app_and_guards_zero_clicks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = Dash(__name__)
    app.layout = build_layout()
    register_editor_open_callback(app)

    # register_editor_open_callback registers two callbacks (open + color sync);
    # a second callback sharing editor-modal.is_open must not collide.
    @app.callback(
        Output("editor-modal", "is_open", allow_duplicate=True),
        Input("dummy-close-btn", "n_clicks"),
        prevent_initial_call=True,
    )
    def _dummy_close(_clicks: int | None) -> bool:
        return False

    assert len(app.callback_map) == 3

    entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "new-text-note-btn" for inp in item["inputs"])
    )

    outputs = entry["output"] if isinstance(entry["output"], list) else [entry["output"]]
    assert len(outputs) == 13
    assert [(out.component_id, out.component_property) for out in outputs] == [
        ("editor-modal", "is_open"),
        ("editor-modal-title", "children"),
        ("editor-modal-store", "data"),
        ("editor-title-input", "value"),
        ("editor-body-input", "value"),
        ("draft-items-store", "data"),
        ("editor-body-wrapper", "style"),
        ("editor-checklist-wrapper", "style"),
        ("editor-error-alert", "is_open"),
        ("editor-error-alert", "children"),
        ("draft-labels-store", "data"),
        ("editor-label-input", "value"),
        ("editor-label-feedback", "children"),
    ]
    assert {
        (out.component_id, out.component_property) for out in outputs if out.allow_duplicate is True
    } == {
        ("editor-modal", "is_open"),
        ("editor-modal-store", "data"),
        ("draft-items-store", "data"),
        ("editor-error-alert", "is_open"),
        ("editor-error-alert", "children"),
        ("draft-labels-store", "data"),
        ("editor-label-input", "value"),
        ("editor-label-feedback", "children"),
    }

    inputs = entry["inputs"]
    assert len(inputs) == 4
    assert {inp["id"] for inp in inputs if not str(inp["id"]).startswith("{")} == {
        "new-text-note-btn",
        "new-checklist-btn",
        "editor-cancel-btn",
    }
    pattern_inputs = [inp for inp in inputs if str(inp["id"]).startswith("{")]
    assert len(pattern_inputs) == 1
    assert pattern_inputs[0]["property"] == "n_clicks"
    pattern_id: dict[str, Any] = json.loads(pattern_inputs[0]["id"])
    assert pattern_id["type"] == "edit-note-btn"
    assert pattern_id["note_id"] == ["ALL"]

    assert len(entry["state"]) == 1
    assert entry["state"][0]["id"] == "notes-store"
    assert entry["state"][0]["property"] == "data"

    spec = next(item for item in app._callback_list if "new-text-note-btn" in str(item["inputs"]))
    assert spec["prevent_initial_call"] is True

    # Dash 4.x wraps registered callbacks in a context helper; unwrap the raw
    # function so tests do not depend on private Dash internals.
    registered = entry["callback"]
    handler = getattr(registered, "__wrapped__", registered)

    # Zero-click re-render of a freshly mounted pattern-matching edit button.
    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx(
            [{"prop_id": '{"note_id":1,"type":"edit-note-btn"}.n_clicks', "value": 0}],
            {"type": "edit-note-btn", "note_id": 1},
        ),
    )
    with pytest.raises(PreventUpdate):
        handler(0, 0, [0], 0, NOTES)

    # None click value on non-interactive re-renders.
    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "new-text-note-btn.n_clicks", "value": None}], "new-text-note-btn"),
    )
    with pytest.raises(PreventUpdate):
        handler(None, None, [], None, None)

    # Boolean click values are not positive integers.
    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "new-checklist-btn.n_clicks", "value": True}], "new-checklist-btn"),
    )
    with pytest.raises(PreventUpdate):
        handler(None, None, [], None, None)

    # Empty triggered list (initial call).
    monkeypatch.setattr(callbacks_editor_open, "ctx", _ctx([], None))
    with pytest.raises(PreventUpdate):
        handler(None, None, [], None, None)

    # Positive clicks drive the expected state transitions.
    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "new-text-note-btn.n_clicks", "value": 1}], "new-text-note-btn"),
    )
    assert handler(1, None, [], None, None) == (*NEW_TEXT_STATE, [], "", "")

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "editor-cancel-btn.n_clicks", "value": 2}], "editor-cancel-btn"),
    )
    assert handler(None, None, [], 2, NOTES) == (*CANCELLED_STATE, [], "", "")


def _register_handler(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Register the editor-open callback and return its raw handler function."""
    app = Dash(__name__)
    app.layout = build_layout()
    register_editor_open_callback(app)
    entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "new-text-note-btn" for inp in item["inputs"])
    )
    registered = entry["callback"]
    return getattr(registered, "__wrapped__", registered)


def test_build_editor_meta_state_none() -> None:
    assert build_editor_meta_state(None) == ("default", [], "", "")
    assert build_editor_meta_state(None) == (DEFAULT_NOTE_COLOR, [], "", "")


def test_build_editor_meta_state_colored_and_labeled_note_no_aliasing() -> None:
    note: dict[str, Any] = {"color": "blue", "labels": ["Arbeit", "Privat"]}

    color, labels, label_input, label_feedback = build_editor_meta_state(note)

    assert color == "blue"
    assert labels == ["Arbeit", "Privat"]
    assert (label_input, label_feedback) == ("", "")

    # The returned list is a fresh copy; mutating it must not touch the note.
    labels.append("Zusatz")
    assert note["labels"] == ["Arbeit", "Privat"]


def test_build_editor_meta_state_missing_and_invalid_fields() -> None:
    assert build_editor_meta_state({}) == ("default", [], "", "")
    assert build_editor_meta_state({"color": None, "labels": None}) == ("default", [], "", "")
    assert build_editor_meta_state({"color": "   ", "labels": "invalid"}) == (
        "default",
        [],
        "",
        "",
    )
    assert build_editor_meta_state(
        {"color": 123, "labels": ["Arbeit", None, 42, "  ", "Privat"]}
    ) == ("default", ["Arbeit", "Privat"], "", "")


def test_callback_open_create_mode_initializes_meta_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handler = _register_handler(monkeypatch)

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "new-text-note-btn.n_clicks", "value": 1}], "new-text-note-btn"),
    )
    assert handler(1, None, [], None, None) == (*NEW_TEXT_STATE, [], "", "")

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "new-checklist-btn.n_clicks", "value": 1}], "new-checklist-btn"),
    )
    assert handler(None, 1, [], None, None) == (*NEW_CHECKLIST_STATE, [], "", "")


def test_callback_open_edit_mode_populates_color_and_labels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handler = _register_handler(monkeypatch)
    notes: list[dict[str, Any]] = [
        {
            "id": 1,
            "note_type": "text",
            "title": "Einkaufen",
            "body": "Brot und Milch",
            "color": "blue",
            "labels": ["Arbeit"],
        },
    ]

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx(
            [{"prop_id": '{"note_id":1,"type":"edit-note-btn"}.n_clicks', "value": 1}],
            {"type": "edit-note-btn", "note_id": 1},
        ),
    )
    result = handler(None, None, [1], None, notes)

    open_state = build_editor_open_state({"type": "edit-note-btn", "note_id": 1}, notes)
    assert result == (*open_state, ["Arbeit"], "", "")
    # The draft labels payload is a fresh list, not aliased to the note.
    result_labels = result[10]
    result_labels.append("Zusatz")
    assert notes[0]["labels"] == ["Arbeit"]


def test_callback_cancel_resets_color_and_draft_labels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handler = _register_handler(monkeypatch)

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "editor-cancel-btn.n_clicks", "value": 1}], "editor-cancel-btn"),
    )

    assert handler(None, None, [], 1, NOTES) == (*CANCELLED_STATE, [], "", "")


def test_callback_outputs_registered_and_present_in_layout() -> None:
    app = Dash(__name__)
    layout = build_layout()
    app.layout = layout
    register_editor_open_callback(app)

    entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "new-text-note-btn" for inp in item["inputs"])
    )
    outputs = entry["output"] if isinstance(entry["output"], list) else [entry["output"]]
    registered = {(out.component_id, out.component_property) for out in outputs}

    expected_new_outputs = {
        ("draft-labels-store", "data"),
        ("editor-label-input", "value"),
        ("editor-label-feedback", "children"),
    }
    assert expected_new_outputs <= registered

    layout_ids: set[str] = set()
    for comp in _iter_components(layout):
        comp_id = getattr(comp, "id", None)
        if isinstance(comp_id, str):
            layout_ids.add(comp_id)
    for component_id, _property in expected_new_outputs:
        assert component_id in layout_ids


# ---------------------------------------------------------------------------
# Issue #134: swatch click selection and modal-open color sync
# ---------------------------------------------------------------------------


def test_resolve_editor_color_swatch_click_selects_purple() -> None:
    color = resolve_editor_color(
        {"type": "editor-color-swatch", "color": "purple"},
        [0, 0, 0, 0, 0, 0, 1, 0],
        None,
        NOTES,
        "default",
    )

    assert color == "purple"


def test_resolve_editor_color_all_eight_swatches() -> None:
    for option in color_options():
        key = option["value"]
        assert (
            resolve_editor_color(
                {"type": "editor-color-swatch", "color": key},
                [1],
                None,
                NOTES,
                "default",
            )
            == key
        )


def test_resolve_editor_color_zero_click_keeps_current() -> None:
    triggered = {"type": "editor-color-swatch", "color": "purple"}

    # Picker re-mount renders all swatches with zero/None clicks: keep current.
    assert resolve_editor_color(triggered, [0, None, 0], None, NOTES, "teal") == "teal"
    assert resolve_editor_color(triggered, [0, None, 0], None, NOTES, None) == DEFAULT_NOTE_COLOR


def test_resolve_editor_color_unknown_swatch_key_falls_back() -> None:
    triggered = {"type": "editor-color-swatch", "color": "magenta"}

    assert resolve_editor_color(triggered, [1], None, NOTES, "green") == "green"
    assert resolve_editor_color(triggered, [1], None, NOTES, "bogus") == DEFAULT_NOTE_COLOR


def test_resolve_editor_color_new_note_resets_default() -> None:
    create_state = {"open": True, "mode": "create", "note_type": "text", "note_id": None}
    cancelled_state = {"open": False, "mode": "create", "note_type": "text", "note_id": None}

    assert resolve_editor_color("editor-modal-store", [0], create_state, NOTES, "pink") == (
        "default"
    )
    assert resolve_editor_color("editor-modal-store", [0], cancelled_state, NOTES, "pink") == (
        DEFAULT_NOTE_COLOR
    )


def test_resolve_editor_color_edit_note_syncs_teal() -> None:
    notes: list[dict[str, Any]] = [{**TEXT_NOTE, "color": "teal"}]
    edit_state = {"open": True, "mode": "edit", "note_type": "text", "note_id": 1}

    assert resolve_editor_color("editor-modal-store", [0], edit_state, notes, "default") == "teal"
    # String note_id from the modal store still matches the int note id.
    string_state = {**edit_state, "note_id": "1"}
    assert resolve_editor_color("editor-modal-store", [0], string_state, notes, "default") == "teal"


def test_resolve_editor_color_edit_missing_note_or_invalid_color() -> None:
    edit_state = {"open": True, "mode": "edit", "note_type": "text", "note_id": 999}
    assert (
        resolve_editor_color("editor-modal-store", [0], edit_state, NOTES, "teal")
        == DEFAULT_NOTE_COLOR
    )

    found_state = {"open": True, "mode": "edit", "note_type": "text", "note_id": 1}
    magenta_notes: list[dict[str, Any]] = [{**TEXT_NOTE, "color": "magenta"}]
    assert (
        resolve_editor_color("editor-modal-store", [0], found_state, magenta_notes, "teal")
        == DEFAULT_NOTE_COLOR
    )

    missing_color_notes: list[dict[str, Any]] = [dict(TEXT_NOTE)]
    assert (
        resolve_editor_color("editor-modal-store", [0], found_state, missing_color_notes, "teal")
        == DEFAULT_NOTE_COLOR
    )


def _register_sync_handler() -> Any:
    """Register the editor-open callbacks and return the color sync handler."""
    app = Dash(__name__)
    register_editor_open_callback(app)
    key = next(
        name
        for name in app.callback_map
        if "editor-color-store.data" in name and "editor-color-picker.children" in name
    )
    registered = app.callback_map[key]["callback"]
    return getattr(registered, "__wrapped__", registered)


def test_color_store_has_single_owner() -> None:
    app = Dash(__name__)
    register_editor_open_callback(app)

    keys = list(app.callback_map)
    matching = [key for key in keys if "editor-color-store.data" in key]

    assert len(matching) == 1
    assert not any("editor-color-store.data@" in key for key in keys)
    assert "editor-color-picker.children" in matching[0]


def test_sync_editor_color_callback_swatch_click(monkeypatch: pytest.MonkeyPatch) -> None:
    handler = _register_sync_handler()

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx(
            [{"prop_id": '{"color":"purple","type":"editor-color-swatch"}.n_clicks', "value": 1}],
            {"type": "editor-color-swatch", "color": "purple"},
        ),
    )
    color, picker = handler(None, [1], NOTES, "default")

    assert color == "purple"
    rendering = str(picker.to_plotly_json())
    assert "✓" in rendering
    # The active swatch carries the ✓ glyph and aria-pressed=true.
    active = next(
        comp
        for comp in _iter_components(picker)
        if getattr(comp, "id", None) == {"type": "editor-color-swatch", "color": "purple"}
    )
    assert active.children == "✓"


def test_sync_editor_color_callback_zero_click_prevents_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handler = _register_sync_handler()
    swatch_id = {"type": "editor-color-swatch", "color": "teal"}

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx(
            [{"prop_id": '{"color":"teal","type":"editor-color-swatch"}.n_clicks', "value": 0}],
            swatch_id,
        ),
    )
    with pytest.raises(PreventUpdate):
        handler(None, [0, None, 0], NOTES, "teal")

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx(
            [{"prop_id": '{"color":"teal","type":"editor-color-swatch"}.n_clicks', "value": None}],
            swatch_id,
        ),
    )
    with pytest.raises(PreventUpdate):
        handler(None, [None], NOTES, "teal")


def test_sync_editor_color_callback_modal_open_edit(monkeypatch: pytest.MonkeyPatch) -> None:
    handler = _register_sync_handler()
    notes: list[dict[str, Any]] = [{**TEXT_NOTE, "color": "teal"}]
    editor_state = {"open": True, "mode": "edit", "note_type": "text", "note_id": 1}

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "editor-modal-store.data", "value": None}], "editor-modal-store"),
    )
    color, picker = handler(editor_state, [0] * 8, notes, "default")

    assert color == "teal"
    active = next(
        comp
        for comp in _iter_components(picker)
        if getattr(comp, "id", None) == {"type": "editor-color-swatch", "color": "teal"}
    )
    assert active.children == "✓"
