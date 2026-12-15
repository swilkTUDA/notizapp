"""Tests for the draft checklist Dash callbacks (issue #23)."""

from types import SimpleNamespace
from typing import Any

import pytest
from dash import Dash
from dash.exceptions import PreventUpdate

from notizapp_frontend import callbacks_draft
from notizapp_frontend.callbacks_draft import (
    _handle_draft_mutation,
    _render_draft_checklist,
    mutate_draft_items,
    register_draft_callbacks,
)
from notizapp_frontend.modals import render_draft_items

SAMPLE_ITEMS: list[dict[str, Any]] = [
    {"id": "item-1", "text": "Erste", "is_checked": False},
    {"id": None, "text": "Zweite", "is_checked": True},
]


def _ctx(triggered: Any, triggered_id: Any) -> SimpleNamespace:
    return SimpleNamespace(triggered=triggered, triggered_id=triggered_id)


def test_mutate_draft_items_add_to_empty() -> None:
    result = mutate_draft_items("add-draft-item-btn", [], [], [])

    assert result == [{"id": None, "text": "", "is_checked": False}]


def test_mutate_draft_items_syncs_edits_before_add() -> None:
    result = mutate_draft_items(
        "add-draft-item-btn",
        SAMPLE_ITEMS,
        ["Neue Erste"],
        [None, None],
    )

    assert result == [
        {"id": "item-1", "text": "Neue Erste", "is_checked": False},
        {"id": None, "text": "Zweite", "is_checked": False},
        {"id": None, "text": "", "is_checked": False},
    ]


def test_mutate_draft_items_move_up_and_down_preserving_inputs() -> None:
    moved_up = mutate_draft_items(
        {"type": "draft-item-up", "index": 1},
        SAMPLE_ITEMS,
        ["A", "B"],
        [True, False],
    )
    assert moved_up == [
        {"id": None, "text": "B", "is_checked": False},
        {"id": "item-1", "text": "A", "is_checked": True},
    ]

    moved_down = mutate_draft_items(
        {"type": "draft-item-down", "index": 0},
        SAMPLE_ITEMS,
        ["A", "B"],
        [True, False],
    )
    assert moved_down == [
        {"id": None, "text": "B", "is_checked": False},
        {"id": "item-1", "text": "A", "is_checked": True},
    ]


def test_mutate_draft_items_boundary_moves_are_safe_noops() -> None:
    first_up = mutate_draft_items({"type": "draft-item-up", "index": 0}, SAMPLE_ITEMS, [], [])
    last_down = mutate_draft_items(
        {"type": "draft-item-down", "index": len(SAMPLE_ITEMS) - 1}, SAMPLE_ITEMS, [], []
    )

    assert first_up == [dict(item) for item in SAMPLE_ITEMS]
    assert last_down == [dict(item) for item in SAMPLE_ITEMS]


def test_mutate_draft_items_remove_preserving_remaining_inputs() -> None:
    result = mutate_draft_items(
        {"type": "draft-item-remove", "index": 0},
        SAMPLE_ITEMS,
        ["Gelöscht", "Behalten"],
        [True, None],
    )

    assert result == [{"id": None, "text": "Behalten", "is_checked": False}]


def test_mutate_draft_items_unknown_or_malformed_trigger_is_noop() -> None:
    expected = [dict(item) for item in SAMPLE_ITEMS]

    assert mutate_draft_items(None, SAMPLE_ITEMS, [], []) == expected
    assert mutate_draft_items("unrelated-btn", SAMPLE_ITEMS, [], []) == expected
    assert mutate_draft_items({"type": "unknown", "index": 0}, SAMPLE_ITEMS, [], []) == expected
    assert mutate_draft_items({"type": "draft-item-remove"}, SAMPLE_ITEMS, [], []) == expected
    assert (
        mutate_draft_items({"type": "draft-item-remove", "index": True}, SAMPLE_ITEMS, [], [])
        == expected
    )
    assert (
        mutate_draft_items({"type": "draft-item-up", "index": "1"}, SAMPLE_ITEMS, [], [])
        == expected
    )


def test_handle_draft_mutation_ignores_zero_click_renders(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(callbacks_draft, "ctx", _ctx([], None))
    with pytest.raises(PreventUpdate):
        _handle_draft_mutation(0, None, None, None, [], [], [])

    monkeypatch.setattr(
        callbacks_draft,
        "ctx",
        _ctx([{"prop_id": "add-draft-item-btn.n_clicks", "value": None}], None),
    )
    with pytest.raises(PreventUpdate):
        _handle_draft_mutation(None, None, None, None, [], [], [])

    # add_clicks stays 1 from an earlier click, but the fresh trigger value is 0.
    monkeypatch.setattr(
        callbacks_draft,
        "ctx",
        _ctx([{"prop_id": "add-draft-item-btn.n_clicks", "value": 0}], "add-draft-item-btn"),
    )
    with pytest.raises(PreventUpdate):
        _handle_draft_mutation(1, None, None, None, [], [], [])


def test_handle_draft_mutation_processes_positive_click_and_none_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        callbacks_draft,
        "ctx",
        _ctx(
            [{"prop_id": "add-draft-item-btn.n_clicks", "value": 1}],
            "add-draft-item-btn",
        ),
    )

    result = _handle_draft_mutation(1, None, None, None, None, None, None)

    assert result == [{"id": None, "text": "", "is_checked": False}]


def test_render_draft_checklist_handles_none_and_items() -> None:
    assert _render_draft_checklist(None) == []
    assert _render_draft_checklist(None) == render_draft_items([])

    rendered = _render_draft_checklist(SAMPLE_ITEMS)
    assert len(rendered) == len(SAMPLE_ITEMS)


def test_register_draft_callbacks_wiring_and_no_focus_loss() -> None:
    app = Dash(__name__)
    register_draft_callbacks(app)

    assert len(app.callback_map) == 2

    mutation_key = next(
        key for key in app.callback_map if "draft-items-store.data" in key.split("@")[0]
    )
    mutation_entry = app.callback_map[mutation_key]
    mutation_output = mutation_entry["output"]
    assert mutation_output.component_id == "draft-items-store"
    assert mutation_output.component_property == "data"
    assert mutation_output.allow_duplicate is True

    mutation_spec = next(
        spec
        for spec in app._callback_list
        if str(spec["output"]).split("@")[0] == "draft-items-store.data"
    )
    assert mutation_spec["prevent_initial_call"] is True

    input_repr = " ".join(str(item["id"]) for item in mutation_entry["inputs"])
    state_repr = " ".join(str(item["id"]) for item in mutation_entry["state"])
    assert "add-draft-item-btn" in input_repr
    assert "draft-item-up" in input_repr
    assert "draft-item-down" in input_repr
    assert "draft-item-remove" in input_repr
    # Text and check inputs must be State only, never Input (focus-loss guard).
    assert "draft-item-text" not in input_repr
    assert "draft-item-check" not in input_repr
    assert "draft-items-store" in state_repr
    assert "draft-item-text" in state_repr
    assert "draft-item-check" in state_repr

    render_key = next(
        key for key in app.callback_map if "editor-checklist-items.children" in key.split("@")[0]
    )
    render_entry = app.callback_map[render_key]
    assert render_entry["output"].component_id == "editor-checklist-items"
    assert render_entry["output"].component_property == "children"
    assert render_entry["inputs"] == [{"id": "draft-items-store", "property": "data"}]
