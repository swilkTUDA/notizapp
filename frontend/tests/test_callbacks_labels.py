"""Tests for the draft label and datalist Dash callbacks (issue #84)."""

import json
from types import SimpleNamespace
from typing import Any

import pytest
from dash import Dash, html
from dash.exceptions import PreventUpdate
from plotly.utils import PlotlyJSONEncoder

from notizapp_frontend import callbacks_labels
from notizapp_frontend.callbacks_labels import (
    _handle_label_mutation,
    mutate_draft_labels,
    register_label_callbacks,
    render_label_controls,
)
from notizapp_frontend.label_helpers import (
    LABEL_NAME_EMPTY_ERROR,
    MAX_LABELS_PER_NOTE_ERROR,
)
from notizapp_frontend.modals import render_draft_labels


def _ctx(triggered: Any, triggered_id: Any) -> SimpleNamespace:
    return SimpleNamespace(triggered=triggered, triggered_id=triggered_id)


def _serialize(components: Any) -> str:
    """Serialize Dash components recursively (components lack value equality)."""
    return json.dumps(components, cls=PlotlyJSONEncoder, sort_keys=True)


def test_mutate_draft_labels_add_valid_clears_input_and_feedback() -> None:
    current = ["Privat"]

    labels, input_value, feedback = mutate_draft_labels("editor-add-label-btn", " Arbeit ", current)

    assert labels == ["Privat", "Arbeit"]
    assert input_value == ""
    assert feedback == ""
    # The original list is never mutated.
    assert current == ["Privat"]


def test_mutate_draft_labels_add_when_current_labels_none() -> None:
    assert mutate_draft_labels("editor-add-label-btn", "Arbeit", None) == (
        ["Arbeit"],
        "",
        "",
    )


def test_mutate_draft_labels_empty_or_whitespace_returns_german_error() -> None:
    for blank in ("   ", None):
        labels, _, feedback = mutate_draft_labels("editor-add-label-btn", blank, ["Privat"])

        assert labels == ["Privat"]
        assert feedback == LABEL_NAME_EMPTY_ERROR
        assert feedback  # German, non-empty validation message.


def test_mutate_draft_labels_sixth_label_returns_german_limit_error() -> None:
    existing = ["L1", "L2", "L3", "L4", "L5"]

    labels, input_value, feedback = mutate_draft_labels("editor-add-label-btn", "Sechs", existing)

    assert labels == existing
    assert input_value == "Sechs"  # typed input preserved for correction
    assert feedback == MAX_LABELS_PER_NOTE_ERROR


def test_mutate_draft_labels_duplicate_delegates_to_add_draft_label() -> None:
    # Exact and case-insensitive duplicates are silent no-ops without
    # duplicating the label (matching add_draft_label behavior).
    assert mutate_draft_labels("editor-add-label-btn", "Arbeit", ["Arbeit"]) == (
        ["Arbeit"],
        "",
        "",
    )
    assert mutate_draft_labels("editor-add-label-btn", "arbeit", ["Arbeit"]) == (
        ["Arbeit"],
        "",
        "",
    )


def test_mutate_draft_labels_remove_by_int_index_and_str_index() -> None:
    labels, input_value, feedback = mutate_draft_labels(
        {"type": "remove-draft-label-btn", "index": 1}, "arbeit", ["Privat", "Arbeit", "Einkauf"]
    )
    assert labels == ["Privat", "Einkauf"]
    assert input_value == "arbeit"  # typed input preserved on removal
    assert feedback == ""

    labels, _, feedback = mutate_draft_labels(
        {"type": "remove-draft-label-btn", "index": "Arbeit"}, "", ["Privat", "Arbeit"]
    )
    assert labels == ["Privat"]
    assert feedback == ""


def test_mutate_draft_labels_remove_invalid_indices_are_safe_noops() -> None:
    for trigger in (
        {"type": "remove-draft-label-btn", "index": -1},
        {"type": "remove-draft-label-btn", "index": 99},
        {"type": "remove-draft-label-btn", "index": True},
        {"type": "remove-draft-label-btn", "index": None},
    ):
        assert mutate_draft_labels(trigger, "", ["Privat", "Arbeit"]) == (
            ["Privat", "Arbeit"],
            "",
            "",
        )


def test_mutate_draft_labels_unrecognized_or_none_trigger_is_noop() -> None:
    for trigger in (None, "other-btn", {"type": "other", "index": 0}):
        assert mutate_draft_labels(trigger, "x", ["Privat"]) == (["Privat"], "x", "")


def test_render_label_controls_returns_badges_and_filtered_datalist_options() -> None:
    chips, options = render_label_controls(["Arbeit"], ["Arbeit", "Privat", "arbeit", "Einkauf"])

    assert _serialize(chips) == _serialize(render_draft_labels(["Arbeit"]))
    assert all(isinstance(option, html.Option) for option in options)
    # Attached labels are excluded case-insensitively from the suggestions.
    assert [option.value for option in options] == ["Privat", "Einkauf"]


def test_render_label_controls_handles_none_and_empty_stores() -> None:
    assert render_label_controls(None, None) == ([], [])
    assert render_label_controls([], []) == ([], [])


def test_register_label_callbacks_wires_two_callbacks() -> None:
    app = Dash(__name__)
    register_label_callbacks(app)

    assert len(app.callback_map) == 2

    mutation_entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "editor-add-label-btn" for inp in item["inputs"])
    )
    outputs = mutation_entry["output"]
    assert isinstance(outputs, list)
    assert {(out.component_id, out.component_property) for out in outputs} == {
        ("draft-labels-store", "data"),
        ("editor-label-input", "value"),
        ("editor-label-feedback", "children"),
    }
    assert all(out.allow_duplicate is True for out in outputs)

    input_ids = [str(inp["id"]) for inp in mutation_entry["inputs"]]
    assert "editor-add-label-btn" in input_ids
    assert any("remove-draft-label-btn" in item and "ALL" in item for item in input_ids)

    state_ids = [(str(inp["id"]), inp["property"]) for inp in mutation_entry["state"]]
    assert ("editor-label-input", "value") in state_ids
    assert ("draft-labels-store", "data") in state_ids
    # The label input must be State only, never Input (focus-loss guard).
    assert "editor-label-input" not in input_ids

    mutation_spec = next(
        item for item in app._callback_list if "editor-add-label-btn" in str(item["inputs"])
    )
    assert mutation_spec["prevent_initial_call"] is True

    render_entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "draft-labels-store" for inp in item["inputs"])
    )
    render_outputs = render_entry["output"]
    assert isinstance(render_outputs, list)
    assert {(out.component_id, out.component_property) for out in render_outputs} == {
        ("editor-labels-container", "children"),
        ("editor-label-datalist", "children"),
    }
    assert [(str(inp["id"]), inp["property"]) for inp in render_entry["inputs"]] == [
        ("draft-labels-store", "data"),
        ("available-labels-store", "data"),
    ]


def test_handle_label_mutation_ignores_zero_click_renders(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(callbacks_labels, "ctx", _ctx([], None))
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(0, None, "", ["Privat"])

    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-add-label-btn.n_clicks", "value": None}], None),
    )
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(None, None, "", None)

    # add_clicks stays 1 from an earlier click, but the fresh trigger value is 0.
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-add-label-btn.n_clicks", "value": 0}], "editor-add-label-btn"),
    )
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(1, None, "Arbeit", [])

    # bool click values are rejected (isinstance(True, int) is True).
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-add-label-btn.n_clicks", "value": True}], "editor-add-label-btn"),
    )
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(1, None, "Arbeit", [])


def test_handle_label_mutation_processes_positive_click(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-add-label-btn.n_clicks", "value": 1}], "editor-add-label-btn"),
    )

    result = _handle_label_mutation(1, None, " Arbeit ", ["Privat"])

    assert result == (["Privat", "Arbeit"], "", "")
