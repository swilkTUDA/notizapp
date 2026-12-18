"""Dash callbacks for the editor modal draft labels and datalist autocomplete (issue #84).

Wires the ``editor-add-label-btn`` button and the pattern-matching
``remove-draft-label-btn`` chips from ``modals.py`` to the pure helpers in
``label_helpers.py`` and the ``draft-labels-store``/``available-labels-store``
components. The label input and the draft-label store are deliberately
registered as ``State`` (never ``Input``) so typing inside the modal never
triggers a re-render and never loses input focus.

Pure Python per ADR-0003: no JavaScript, no imports from ``notizapp_backend``.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Final

import dash_bootstrap_components as dbc
from dash import ALL, Dash, Input, Output, State, ctx, html
from dash.exceptions import PreventUpdate

from notizapp_frontend.label_helpers import (
    add_draft_label,
    build_label_datalist_options,
    remove_draft_label,
)
from notizapp_frontend.modals import render_draft_labels

EDITOR_ADD_LABEL_BTN_ID: Final = "editor-add-label-btn"
REMOVE_DRAFT_LABEL_BTN_TYPE: Final = "remove-draft-label-btn"
DRAFT_LABELS_STORE_ID: Final = "draft-labels-store"
AVAILABLE_LABELS_STORE_ID: Final = "available-labels-store"
EDITOR_LABELS_CONTAINER_ID: Final = "editor-labels-container"
EDITOR_LABEL_DATALIST_ID: Final = "editor-label-datalist"
EDITOR_LABEL_INPUT_ID: Final = "editor-label-input"
EDITOR_LABEL_FEEDBACK_ID: Final = "editor-label-feedback"


def _normalize_string_list(values: list[str] | None) -> list[str]:
    """Return a fresh list containing only the string entries of ``values``.

    Non-list or ``None`` inputs yield ``[]``. The result is always a new
    list, so caller-owned lists are never mutated in place.
    """
    if isinstance(values, list):
        return [item for item in values if isinstance(item, str)]
    return []


def mutate_draft_labels(
    triggered_id: Any,
    input_value: str | None,
    current_labels: list[str] | None,
) -> tuple[list[str], str, str]:
    """Apply the triggered draft-label action after normalizing the inputs.

    Returns ``(labels, input_value, feedback)``:

    - ``editor-add-label-btn``: validates and appends the trimmed input via
      ``add_draft_label``. On success the input and feedback are cleared;
      on failure the typed input is preserved and the German validation
      message is surfaced as feedback.
    - ``{"type": "remove-draft-label-btn", "index": ...}``: removes the
      clicked chip by integer position (bounds-checked, ``bool`` rejected)
      or by string label name via ``remove_draft_label`` and clears the
      feedback. Out-of-range or malformed indices are safe no-ops.
    - Unrecognized, ``None``, or malformed triggers: unchanged labels, the
      raw input value, and empty feedback.
    """
    labels = _normalize_string_list(current_labels)
    raw_input = input_value if isinstance(input_value, str) else ""

    if triggered_id == EDITOR_ADD_LABEL_BTN_ID:
        updated_labels, error = add_draft_label(labels, raw_input)
        if error is not None:
            return (updated_labels, raw_input, error)
        return (updated_labels, "", "")

    if (
        isinstance(triggered_id, Mapping)
        and triggered_id.get("type") == REMOVE_DRAFT_LABEL_BTN_TYPE
    ):
        raw_target = triggered_id.get("index")
        if isinstance(raw_target, int) and not isinstance(raw_target, bool):
            if 0 <= raw_target < len(labels):
                return (remove_draft_label(labels, labels[raw_target]), raw_input, "")
            return (labels, raw_input, "")
        if isinstance(raw_target, str):
            return (remove_draft_label(labels, raw_target), raw_input, "")
        return (labels, raw_input, "")

    return (labels, raw_input, "")


def render_label_controls(
    draft_labels: list[str] | None,
    available_labels: list[str] | None,
) -> tuple[list[dbc.Badge], list[html.Option]]:
    """Render removable label chips and filtered datalist suggestions.

    ``draft_labels`` becomes ``dbc.Badge`` chips via ``render_draft_labels``;
    ``available_labels`` becomes ``html.Option`` datalist entries via
    ``build_label_datalist_options``, excluding labels already attached to
    the draft (case-insensitively). ``None`` or malformed stores yield
    ``([], [])``.
    """
    current_draft = _normalize_string_list(draft_labels)
    current_available = _normalize_string_list(available_labels)
    chips: list[dbc.Badge] = render_draft_labels(current_draft)
    options: list[html.Option] = build_label_datalist_options(current_available, current_draft)
    return (chips, options)


def _has_positive_click(triggered: Sequence[Mapping[str, Any]] | None) -> bool:
    """Return True only when the trigger carries a strictly positive click count.

    Re-renders of ``editor-labels-container`` mount fresh pattern-matching
    buttons whose ``ctx.triggered`` entries have ``value=0`` or ``None``;
    checking the trigger value (not raw ``n_clicks`` arguments) reliably
    ignores those zero-click renders.
    """
    if not triggered:
        return False
    value = triggered[0].get("value")
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _handle_label_mutation(
    _add_clicks: int | None,
    _remove_clicks: list[int | None] | None,
    input_value: str | None,
    draft_labels: list[str] | None,
) -> tuple[list[str], str, str]:
    """Callback handler writing ``draft-labels-store.data``."""
    if ctx.triggered_id is None or not _has_positive_click(ctx.triggered):
        raise PreventUpdate
    return mutate_draft_labels(ctx.triggered_id, input_value, draft_labels)


def _render_label_controls(
    draft_labels: list[str] | None,
    available_labels: list[str] | None,
) -> tuple[list[dbc.Badge], list[html.Option]]:
    """Callback handler rendering the label chips and datalist options."""
    return render_label_controls(draft_labels, available_labels)


def register_label_callbacks(app: Dash) -> None:
    """Register the draft label mutation and render callbacks on `app`.

    Registers exactly two callbacks:

    1. A mutation callback writing ``draft-labels-store.data`` plus the
       label input value and feedback (``allow_duplicate=True``,
       ``prevent_initial_call=True``) triggered by the add button and the
       pattern-matching remove buttons, reading the input and the store
       strictly as ``State`` to prevent focus loss and phantom re-renders.
    2. A render callback mapping ``draft-labels-store.data`` and
       ``available-labels-store.data`` to ``editor-labels-container.children``
       and ``editor-label-datalist.children``.
    """
    app.callback(
        Output(DRAFT_LABELS_STORE_ID, "data", allow_duplicate=True),
        Output(EDITOR_LABEL_INPUT_ID, "value", allow_duplicate=True),
        Output(EDITOR_LABEL_FEEDBACK_ID, "children", allow_duplicate=True),
        [
            Input(EDITOR_ADD_LABEL_BTN_ID, "n_clicks"),
            Input({"type": REMOVE_DRAFT_LABEL_BTN_TYPE, "index": ALL}, "n_clicks"),
        ],
        [
            State(EDITOR_LABEL_INPUT_ID, "value"),
            State(DRAFT_LABELS_STORE_ID, "data"),
        ],
        prevent_initial_call=True,
    )(_handle_label_mutation)

    app.callback(
        Output(EDITOR_LABELS_CONTAINER_ID, "children"),
        Output(EDITOR_LABEL_DATALIST_ID, "children"),
        [
            Input(DRAFT_LABELS_STORE_ID, "data"),
            Input(AVAILABLE_LABELS_STORE_ID, "data"),
        ],
    )(_render_label_controls)
