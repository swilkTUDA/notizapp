"""Tests for the editor modal open/populate/cancel callback (issue #24)."""

import json
from types import SimpleNamespace
from typing import Any

import pytest
from dash import Dash, Input, Output
from dash.exceptions import PreventUpdate

from notizapp_frontend import callbacks_editor_open
from notizapp_frontend.callbacks_editor_open import (
    HIDDEN_STYLE,
    VISIBLE_STYLE,
    build_editor_open_state,
    register_editor_open_callback,
)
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

    # A second callback sharing editor-modal.is_open must not collide.
    @app.callback(
        Output("editor-modal", "is_open", allow_duplicate=True),
        Input("dummy-close-btn", "n_clicks"),
        prevent_initial_call=True,
    )
    def _dummy_close(_clicks: int | None) -> bool:
        return False

    assert len(app.callback_map) == 2

    entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "new-text-note-btn" for inp in item["inputs"])
    )

    outputs = entry["output"] if isinstance(entry["output"], list) else [entry["output"]]
    assert len(outputs) == 10
    assert {(out.component_id, out.component_property) for out in outputs} == {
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
    }
    assert {
        (out.component_id, out.component_property) for out in outputs if out.allow_duplicate is True
    } == {
        ("editor-modal", "is_open"),
        ("editor-modal-store", "data"),
        ("draft-items-store", "data"),
        ("editor-error-alert", "is_open"),
        ("editor-error-alert", "children"),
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
    assert handler(1, None, [], None, None) == NEW_TEXT_STATE

    monkeypatch.setattr(
        callbacks_editor_open,
        "ctx",
        _ctx([{"prop_id": "editor-cancel-btn.n_clicks", "value": 2}], "editor-cancel-btn"),
    )
    assert handler(None, None, [], 2, NOTES) == CANCELLED_STATE
