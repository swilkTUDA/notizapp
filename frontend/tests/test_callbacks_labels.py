"""Tests for the draft label, datalist, and live suggestion Dash callbacks.

Covers issue #84 (draft labels and datalist), #137 (live suggestions), and
#138 (suggestion add/prefill, Enter submit, and canonical casing wiring).
"""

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
    _render_label_suggestions,
    mutate_draft_labels,
    register_label_callbacks,
    render_label_controls,
    render_label_suggestions,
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


def _collect_props(components: Any) -> list[dict[str, Any]]:
    """Recursively collect the serialized ``props`` dicts of every component."""
    tree = json.loads(_serialize(components))
    collected: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if "type" in node and "props" in node:
                collected.append(node["props"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(tree)
    return collected


def _find_button_props(
    props_list: list[dict[str, Any]],
    component_id: dict[str, str],
) -> dict[str, Any] | None:
    """Return the props of the first button whose ``id`` equals ``component_id``."""
    for props in props_list:
        if props.get("id") == component_id:
            return props
    return None


def _has_create_button(props_list: list[dict[str, Any]]) -> bool:
    """Return whether any button renders the German 'Neu erstellen: …' text."""
    return any(
        isinstance(props.get("children"), str) and props["children"].startswith("Neu erstellen:")
        for props in props_list
    )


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


def test_mutate_draft_labels_suggestion_add_attaches_canonical_and_clears_input() -> None:
    current = ["Privat"]

    labels, input_value, feedback = mutate_draft_labels(
        {"type": "label-suggestion-add", "label": "projekt-2025"},
        "proj",
        current,
        ["Projekt-2025"],
    )

    assert labels == ["Privat", "Projekt-2025"]
    assert (input_value, feedback) == ("", "")
    # The original list is never mutated.
    assert current == ["Privat"]


def test_mutate_draft_labels_suggestion_add_new_label_and_limit_error() -> None:
    # The explicit create-new suggestion ('Neu erstellen: „…“') attaches the label.
    labels, input_value, feedback = mutate_draft_labels(
        {"type": "label-suggestion-add", "label": "Projekt-2026"},
        "proj",
        ["Privat"],
        ["Projekt-2025"],
    )
    assert labels == ["Privat", "Projekt-2026"]
    assert (input_value, feedback) == ("", "")

    # At the 5-label limit the draft stays unchanged, the input is preserved,
    # and the German limit error is surfaced.
    at_limit = ["L1", "L2", "L3", "L4", "L5"]
    labels, input_value, feedback = mutate_draft_labels(
        {"type": "label-suggestion-add", "label": "Neu"},
        "beibehalten",
        at_limit,
        [],
    )
    assert labels == at_limit
    assert input_value == "beibehalten"
    assert feedback == MAX_LABELS_PER_NOTE_ERROR


def test_mutate_draft_labels_suggestion_add_malformed_label_is_noop() -> None:
    for label in (None, 123):
        assert mutate_draft_labels(
            {"type": "label-suggestion-add", "label": label},
            "x",
            ["Privat"],
            ["Projekt-2025"],
        ) == (["Privat"], "x", "")


def test_mutate_draft_labels_suggestion_prefill_copies_to_input_without_mutating_draft() -> None:
    current = ["Privat"]

    labels, input_value, feedback = mutate_draft_labels(
        {"type": "label-suggestion-prefill", "label": "Projekt-2025"},
        "Pro",
        current,
        ["Projekt-2025"],
    )

    assert labels == ["Privat"]
    assert input_value == "Projekt-2025"
    assert feedback == ""
    # The draft-label store is never modified by a prefill click.
    assert current == ["Privat"]


def test_mutate_draft_labels_prefill_then_edit_and_enter_creates_similar_label() -> None:
    # Step 1: prefill copies the template into the input, draft stays untouched.
    labels, input_value, feedback = mutate_draft_labels(
        {"type": "label-suggestion-prefill", "label": "Projekt-2025"},
        "Pro",
        ["Privat"],
        ["Projekt-2025"],
    )
    assert labels == ["Privat"]
    assert input_value == "Projekt-2025"
    assert feedback == ""

    # Step 2: the user edits the prefilled text and presses Enter.
    labels, input_value, feedback = mutate_draft_labels(
        "editor-label-input",
        "Projekt-2026",
        labels,
        ["Projekt-2025"],
    )
    assert labels == ["Privat", "Projekt-2026"]
    assert (input_value, feedback) == ("", "")


def test_mutate_draft_labels_suggestion_prefill_malformed_or_blank_is_noop() -> None:
    for label in (None, "   "):
        assert mutate_draft_labels(
            {"type": "label-suggestion-prefill", "label": label},
            "x",
            ["Privat"],
            ["Projekt-2025"],
        ) == (["Privat"], "x", "")


def test_mutate_draft_labels_enter_submit_trims_and_reuses_canonical_casing() -> None:
    assert mutate_draft_labels(
        "editor-label-input",
        "  projekt-2025  ",
        [],
        ["Projekt-2025"],
    ) == (["Projekt-2025"], "", "")


def test_mutate_draft_labels_manual_add_reuses_canonical_casing() -> None:
    assert mutate_draft_labels(
        "editor-add-label-btn",
        "projekt-2025",
        ["Privat"],
        ["Projekt-2025"],
    ) == (["Privat", "Projekt-2025"], "", "")


def test_mutate_draft_labels_enter_submit_empty_returns_german_error() -> None:
    labels, input_value, feedback = mutate_draft_labels(
        "editor-label-input",
        "   ",
        ["Privat"],
    )
    assert labels == ["Privat"]
    assert input_value == "   "
    assert feedback == LABEL_NAME_EMPTY_ERROR


def test_render_label_controls_returns_badges_and_filtered_datalist_options() -> None:
    chips, options = render_label_controls(["Arbeit"], ["Arbeit", "Privat", "arbeit", "Einkauf"])

    assert _serialize(chips) == _serialize(render_draft_labels(["Arbeit"]))
    assert all(isinstance(option, html.Option) for option in options)
    # Attached labels are excluded case-insensitively from the suggestions.
    assert [option.value for option in options] == ["Privat", "Einkauf"]


def test_render_label_controls_handles_none_and_empty_stores() -> None:
    assert render_label_controls(None, None) == ([], [])
    assert render_label_controls([], []) == ([], [])


def _outputs_of(entry: dict[str, Any]) -> list[Any]:
    """Return the callback entry outputs as a list (single outputs are bare)."""
    output = entry["output"]
    return output if isinstance(output, list) else [output]


def test_register_label_callbacks_wires_three_callbacks_including_suggestions() -> None:
    app = Dash(__name__)
    register_label_callbacks(app)

    assert len(app.callback_map) == 3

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

    input_pairs = {(str(inp["id"]), inp["property"]) for inp in mutation_entry["inputs"]}
    assert ("editor-add-label-btn", "n_clicks") in input_pairs
    assert ("editor-label-input", "n_submit") in input_pairs
    assert any("label-suggestion-add" in key and "ALL" in key for key, _ in input_pairs)
    assert any("label-suggestion-prefill" in key and "ALL" in key for key, _ in input_pairs)
    assert any("remove-draft-label-btn" in key and "ALL" in key for key, _ in input_pairs)

    state_ids = [(str(inp["id"]), inp["property"]) for inp in mutation_entry["state"]]
    assert ("editor-label-input", "value") in state_ids
    assert ("draft-labels-store", "data") in state_ids
    assert ("available-labels-store", "data") in state_ids
    # The label input value must be State only, never Input (focus-loss guard);
    # only its n_submit counter is an Input (issue #138).
    assert ("editor-label-input", "value") not in input_pairs

    mutation_spec = next(
        item for item in app._callback_list if "editor-add-label-btn" in str(item["inputs"])
    )
    assert mutation_spec["prevent_initial_call"] is True

    # Disambiguated by output: the suggestions callback also reads
    # draft-labels-store.data as an Input (issue #137).
    render_entry = next(
        item
        for item in app.callback_map.values()
        if any(
            out.component_id == "editor-labels-container" and out.component_property == "children"
            for out in _outputs_of(item)
        )
    )
    render_outputs = _outputs_of(render_entry)
    assert {(out.component_id, out.component_property) for out in render_outputs} == {
        ("editor-labels-container", "children"),
        ("editor-label-datalist", "children"),
    }
    assert [(str(inp["id"]), inp["property"]) for inp in render_entry["inputs"]] == [
        ("draft-labels-store", "data"),
        ("available-labels-store", "data"),
    ]

    suggestions_entry = next(
        item
        for item in app.callback_map.values()
        if any(
            out.component_id == "editor-label-suggestions" and out.component_property == "children"
            for out in _outputs_of(item)
        )
    )
    assert {
        (out.component_id, out.component_property) for out in _outputs_of(suggestions_entry)
    } == {("editor-label-suggestions", "children")}
    assert {(str(inp["id"]), inp["property"]) for inp in suggestions_entry["inputs"]} == {
        ("editor-label-input", "value"),
        ("available-labels-store", "data"),
        ("draft-labels-store", "data"),
    }


def test_render_label_suggestions_handler_delegates_to_pure_helper() -> None:
    query: str | None = "proj"
    known: list[str] | None = ["Projekt-2025", "Privat"]
    selected: list[str] | None = []

    assert _serialize(_render_label_suggestions(query, known, selected)) == _serialize(
        render_label_suggestions(query, known, selected)
    )


def test_render_label_suggestions_dual_action_and_create_for_novel_query() -> None:
    props = _collect_props(render_label_suggestions("proj", ["Projekt-2025", "Privat"], []))

    add_btn = _find_button_props(props, {"type": "label-suggestion-add", "label": "Projekt-2025"})
    assert add_btn is not None
    assert add_btn["children"] == "Projekt-2025"
    assert add_btn["type"] == "button"
    assert add_btn["n_clicks"] == 0

    prefill_btn = _find_button_props(
        props, {"type": "label-suggestion-prefill", "label": "Projekt-2025"}
    )
    assert prefill_btn is not None
    assert prefill_btn["title"] == "Als Vorlage übernehmen"
    aria_label = prefill_btn.get("aria-label")
    assert isinstance(aria_label, str) and aria_label
    assert "Projekt-2025" in aria_label
    assert "Vorlage" in aria_label

    create_btn = _find_button_props(props, {"type": "label-suggestion-add", "label": "proj"})
    assert create_btn is not None
    assert create_btn["children"] == "Neu erstellen: „proj“"

    # The non-matching label "Privat" is not suggested.
    assert _find_button_props(props, {"type": "label-suggestion-add", "label": "Privat"}) is None


def test_render_label_suggestions_omits_create_on_case_insensitive_exact_match() -> None:
    props = _collect_props(render_label_suggestions("projekt-2025", ["Projekt-2025"], []))

    # The known label still renders as a dual-action suggestion row.
    assert (
        _find_button_props(props, {"type": "label-suggestion-add", "label": "Projekt-2025"})
        is not None
    )
    assert (
        _find_button_props(props, {"type": "label-suggestion-prefill", "label": "Projekt-2025"})
        is not None
    )
    # The case-insensitive exact match suppresses the create-new button.
    assert not _has_create_button(props)


def test_render_label_suggestions_excludes_selected_labels() -> None:
    # A selected label with an exact match yields no rows at all.
    assert render_label_suggestions("projekt-2025", ["Projekt-2025"], ["Projekt-2025"]) == []

    props = _collect_props(
        render_label_suggestions("proj", ["Projekt-2025", "Projekt-2026"], ["Projekt-2025"])
    )
    # The selected label is excluded, the unselected sibling and create remain.
    assert (
        _find_button_props(props, {"type": "label-suggestion-add", "label": "Projekt-2025"}) is None
    )
    assert (
        _find_button_props(props, {"type": "label-suggestion-add", "label": "Projekt-2026"})
        is not None
    )
    create_btn = _find_button_props(props, {"type": "label-suggestion-add", "label": "proj"})
    assert create_btn is not None
    assert create_btn["children"] == "Neu erstellen: „proj“"


def test_render_label_suggestions_trims_query_and_handles_blank_and_none() -> None:
    # Surrounding whitespace is trimmed in the create-new button.
    props = _collect_props(render_label_suggestions("  Neu  ", ["Privat"], []))
    create_btn = _find_button_props(props, {"type": "label-suggestion-add", "label": "Neu"})
    assert create_btn is not None
    assert create_btn["children"] == "Neu erstellen: „Neu“"

    # Blank and None queries never render a create-new button.
    for blank in (None, "", "   "):
        blank_props = _collect_props(render_label_suggestions(blank, ["Privat"], []))
        assert not _has_create_button(blank_props)

    # None stores normalize safely to an empty list.
    assert render_label_suggestions(None, None, None) == []

    # An already-selected novel label suppresses the create-new button.
    selected_props = _collect_props(render_label_suggestions("Neu", ["Privat"], ["Neu"]))
    assert not _has_create_button(selected_props)


def test_handle_label_mutation_ignores_zero_click_renders(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(callbacks_labels, "ctx", _ctx([], None))
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(0, None, None, None, None, "", ["Privat"])

    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-add-label-btn.n_clicks", "value": None}], None),
    )
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(None, None, None, None, None, "", None)

    # add_clicks stays 1 from an earlier click, but the fresh trigger value is 0.
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-add-label-btn.n_clicks", "value": 0}], "editor-add-label-btn"),
    )
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(1, None, None, None, None, "Arbeit", [])

    # bool click values are rejected (isinstance(True, int) is True).
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-add-label-btn.n_clicks", "value": True}], "editor-add-label-btn"),
    )
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(1, None, None, None, None, "Arbeit", [])


def test_handle_label_mutation_ignores_all_wildcard_rerender(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Dynamic suggestion re-renders (issue #137/#138) fire the mutation
    # callback while the user types; none of the ALL wildcard entries
    # carries a positive count, so the callback must not mutate anything.
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx(
            [
                {"prop_id": "label-suggestion-add.n_clicks", "value": None},
                {"prop_id": "label-suggestion-prefill.n_clicks", "value": 0},
            ],
            None,
        ),
    )
    with pytest.raises(PreventUpdate):
        _handle_label_mutation(None, None, [None], [0], None, "", [])


def test_handle_label_mutation_processes_positive_click(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-add-label-btn.n_clicks", "value": 1}], "editor-add-label-btn"),
    )

    result = _handle_label_mutation(1, None, None, None, None, " Arbeit ", ["Privat"])

    assert result == (["Privat", "Arbeit"], "", "")


def test_handle_label_mutation_routes_enter_submit_and_suggestion_clicks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Enter submission (editor-label-input.n_submit) with canonical casing.
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx([{"prop_id": "editor-label-input.n_submit", "value": 1}], "editor-label-input"),
    )
    assert _handle_label_mutation(
        None, 1, None, None, None, "  projekt-2025  ", [], ["Projekt-2025"]
    ) == (["Projekt-2025"], "", "")

    # Suggestion add click attaches the clicked label.
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx(
            [{"prop_id": "label-suggestion-add.n_clicks", "value": 1}],
            {"type": "label-suggestion-add", "label": "Projekt-2025"},
        ),
    )
    assert _handle_label_mutation(
        None, None, [0, 1], None, None, "proj", ["Privat"], ["Projekt-2025"]
    ) == (["Privat", "Projekt-2025"], "", "")

    # Template prefill click copies the label into the input.
    monkeypatch.setattr(
        callbacks_labels,
        "ctx",
        _ctx(
            [{"prop_id": "label-suggestion-prefill.n_clicks", "value": 1}],
            {"type": "label-suggestion-prefill", "label": "Projekt-2025"},
        ),
    )
    assert _handle_label_mutation(
        None, None, None, [1], None, "Pro", ["Privat"], ["Projekt-2025"]
    ) == (["Privat"], "Projekt-2025", "")
