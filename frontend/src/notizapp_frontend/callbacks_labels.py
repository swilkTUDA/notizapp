"""Dash callbacks for the editor modal draft labels and datalist autocomplete (issue #84).

Wires the ``editor-add-label-btn`` button, the ``editor-label-input`` Enter
submission (``n_submit``), the live dual-action suggestion buttons
(``label-suggestion-add`` / ``label-suggestion-prefill`` from issue #137),
and the pattern-matching ``remove-draft-label-btn`` chips from ``modals.py``
to the pure helpers in ``label_helpers.py`` and the
``draft-labels-store``/``available-labels-store`` components. All label
mutations flow through the single-owner mutation callback
(``_handle_label_mutation``): manual adds and Enter submissions resolve
their canonical casing via ``canonical_label_name`` against the cached
``available-labels-store`` labels, suggestion-add clicks attach the clicked
label, and prefill clicks copy it into the input as a template. The label
input ``value`` and the stores are deliberately registered as ``State``
(never ``Input``) in the mutation callback so typing inside the modal never
triggers a re-render and never loses input focus.

The live suggestions callback (issue #137) separately watches
``editor-label-input.value`` and only re-renders
``editor-label-suggestions.children`` — it never re-renders or writes the
input itself, so focus is preserved while dual-action suggestions (add,
template prefill, and an explicit German create-new action) update as the
user types.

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
    canonical_label_name,
    has_exact_label_match,
    remove_draft_label,
    suggest_labels,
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
EDITOR_LABEL_SUGGESTIONS_ID: Final = "editor-label-suggestions"
LABEL_SUGGESTION_ADD_TYPE: Final = "label-suggestion-add"
LABEL_SUGGESTION_PREFILL_TYPE: Final = "label-suggestion-prefill"
LABEL_PREFILL_TOOLTIP: Final = "Als Vorlage übernehmen"


def _normalize_string_list(values: Sequence[str] | None) -> list[str]:
    """Return a fresh list containing only the string entries of ``values``.

    Non-sequence, ``str``/``bytes``, or ``None`` inputs yield ``[]``. The
    result is always a new list, so caller-owned sequences are never
    mutated in place.
    """
    if isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
        return [item for item in values if isinstance(item, str)]
    return []


def mutate_draft_labels(
    triggered_id: Any,
    input_value: str | None,
    current_labels: list[str] | None,
    known_labels: Sequence[str] | None = None,
) -> tuple[list[str], str, str]:
    """Apply the triggered draft-label action after normalizing the inputs.

    Returns ``(labels, input_value, feedback)``:

    - ``editor-add-label-btn`` or ``editor-label-input`` (Enter submission):
      resolves the canonical casing of the trimmed input via
      ``canonical_label_name`` against ``known_labels`` so case-insensitive
      exact matches reuse the existing spelling, then appends it via
      ``add_draft_label``. On success the input and feedback are cleared;
      on failure the typed input is preserved and the German validation
      message is surfaced as feedback.
    - ``{"type": "label-suggestion-add", "label": name}``: attaches the
      clicked suggestion (including the explicit German create-new button)
      with canonical casing from ``known_labels`` and clears the input.
      Non-string labels are safe no-ops; validation errors (e.g. the
      5-label limit or a blank label) preserve the input and surface the
      German message.
    - ``{"type": "label-suggestion-prefill", "label": name}``: copies the
      clicked label string into the input value as a template for a similar
      label, leaving ``current_labels`` untouched and clearing stale
      feedback. Non-string or blank labels are safe no-ops.
    - ``{"type": "remove-draft-label-btn", "index": ...}``: removes the
      clicked chip by integer position (bounds-checked, ``bool`` rejected)
      or by string label name via ``remove_draft_label`` and clears the
      feedback. Out-of-range or malformed indices are safe no-ops.
    - Unrecognized, ``None``, or malformed triggers: unchanged labels, the
      raw input value, and empty feedback.

    ``known_labels`` defaults to ``None`` (no canonical casing resolution),
    so existing three-argument callers keep working unchanged.
    """
    labels = _normalize_string_list(current_labels)
    raw_input = input_value if isinstance(input_value, str) else ""
    known = _normalize_string_list(known_labels)

    if triggered_id in (EDITOR_ADD_LABEL_BTN_ID, EDITOR_LABEL_INPUT_ID):
        candidate = canonical_label_name(raw_input, known)
        updated_labels, error = add_draft_label(labels, candidate)
        if error is not None:
            return (updated_labels, raw_input, error)
        return (updated_labels, "", "")

    if isinstance(triggered_id, Mapping) and triggered_id.get("type") == LABEL_SUGGESTION_ADD_TYPE:
        raw_label = triggered_id.get("label")
        if not isinstance(raw_label, str):
            return (labels, raw_input, "")
        candidate = canonical_label_name(raw_label, known)
        updated_labels, error = add_draft_label(labels, candidate)
        if error is not None:
            return (updated_labels, raw_input, error)
        return (updated_labels, "", "")

    if (
        isinstance(triggered_id, Mapping)
        and triggered_id.get("type") == LABEL_SUGGESTION_PREFILL_TYPE
    ):
        raw_label = triggered_id.get("label")
        if isinstance(raw_label, str) and raw_label.strip():
            return (labels, raw_label, "")
        return (labels, raw_input, "")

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


def render_label_suggestions(
    query: str | None,
    known_labels: list[str] | None,
    selected_labels: list[str] | None,
) -> list[Any]:
    """Render live dual-action label suggestion rows for the typed ``query``.

    Each label returned by :func:`label_helpers.suggest_labels` (already
    excluding ``selected_labels`` case-insensitively) becomes an ``html.Div``
    row with:

    * a primary add button ``{"type": "label-suggestion-add", "label": name}``
      showing the label name with a German ``aria-label``, and
    * a template prefill button ``{"type": "label-suggestion-prefill",
      "label": name}`` (``↗``) with ``title="Als Vorlage übernehmen"`` and a
      German ``aria-label``.

    When ``query.strip()`` is non-empty and not an exact case-insensitive
    match against ``known_labels`` or ``selected_labels``, an explicit German
    create-new button ``'Neu erstellen: „<trimmed>“'`` (id
    ``{"type": "label-suggestion-add", "label": trimmed}``) is appended.
    ``None``/malformed inputs normalize safely to ``[]`` and caller-owned
    lists are never mutated.
    """
    raw_query = query if isinstance(query, str) else ""
    trimmed = raw_query.strip()
    normalized_known = _normalize_string_list(known_labels)
    normalized_selected = _normalize_string_list(selected_labels)

    suggestions = suggest_labels(trimmed, normalized_known, normalized_selected)

    rows: list[Any] = []
    for name in suggestions:
        add_aria: dict[str, Any] = {"aria-label": f"Label „{name}“ hinzufügen"}
        prefill_aria: dict[str, Any] = {"aria-label": f"„{name}“ als Vorlage übernehmen"}
        rows.append(
            html.Div(
                className="d-flex align-items-center gap-1 py-1",
                children=[
                    html.Button(
                        name,
                        id={"type": LABEL_SUGGESTION_ADD_TYPE, "label": name},
                        type="button",
                        n_clicks=0,
                        className="btn btn-light btn-sm flex-grow-1 text-start",
                        **add_aria,
                    ),
                    html.Button(
                        "↗",
                        id={"type": LABEL_SUGGESTION_PREFILL_TYPE, "label": name},
                        type="button",
                        n_clicks=0,
                        className="btn btn-outline-secondary btn-sm",
                        title=LABEL_PREFILL_TOOLTIP,
                        **prefill_aria,
                    ),
                ],
            )
        )

    if (
        trimmed
        and not has_exact_label_match(trimmed, normalized_known)
        and not has_exact_label_match(trimmed, normalized_selected)
    ):
        create_aria: dict[str, Any] = {"aria-label": f"Neues Label „{trimmed}“ erstellen"}
        rows.append(
            html.Div(
                className="d-flex align-items-center pt-1",
                children=[
                    html.Button(
                        f"Neu erstellen: „{trimmed}“",
                        id={"type": LABEL_SUGGESTION_ADD_TYPE, "label": trimmed},
                        type="button",
                        n_clicks=0,
                        className="btn btn-outline-primary btn-sm w-100 text-start",
                        **create_aria,
                    ),
                ],
            )
        )
    return rows


def _has_positive_click(triggered: Sequence[Mapping[str, Any]] | None) -> bool:
    """Return True only when a trigger entry carries a strictly positive click count.

    Re-renders of ``editor-label-suggestions`` and ``editor-labels-container``
    mount fresh pattern-matching buttons whose ``ctx.triggered`` entries have
    ``value=0`` or ``None``; checking the trigger values (not raw
    ``n_clicks``/``n_submit`` arguments) reliably ignores those zero-click
    renders. At least one entry with a positive integer value is required.
    """
    if not triggered:
        return False
    for entry in triggered:
        value = entry.get("value")
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return True
    return False


def _handle_label_mutation(
    _add_clicks: int | None,
    _input_submit: int | None,
    _suggestion_add_clicks: Sequence[int | None] | None,
    _suggestion_prefill_clicks: Sequence[int | None] | None,
    _remove_clicks: Sequence[int | None] | None,
    input_value: str | None,
    current_labels: list[str] | None,
    available_labels: list[str] | None = None,
) -> tuple[list[str], str, str]:
    """Single-owner callback handler writing ``draft-labels-store.data``.

    Handles manual add, Enter submission (``n_submit``),
    ``label-suggestion-add`` and ``label-suggestion-prefill`` clicks, and
    badge removal by delegating to :func:`mutate_draft_labels`, resolving
    canonical casing against the cached ``available-labels-store`` labels.
    Raises ``PreventUpdate`` for spurious triggers (missing ``triggered_id``
    or zero/None ``n_clicks``/``n_submit`` values from dynamic ``ALL``
    suggestion re-renders while typing).
    """
    if ctx.triggered_id is None or not _has_positive_click(ctx.triggered):
        raise PreventUpdate
    return mutate_draft_labels(ctx.triggered_id, input_value, current_labels, available_labels)


def _render_label_controls(
    draft_labels: list[str] | None,
    available_labels: list[str] | None,
) -> tuple[list[dbc.Badge], list[html.Option]]:
    """Callback handler rendering the label chips and datalist options."""
    return render_label_controls(draft_labels, available_labels)


def _render_label_suggestions(
    query: str | None,
    available_labels: list[str] | None,
    draft_labels: list[str] | None,
) -> list[Any]:
    """Callback handler rendering live dual-action label suggestions."""
    return render_label_suggestions(query, available_labels, draft_labels)


def register_label_callbacks(app: Dash) -> None:
    """Register the draft label mutation, render, and suggestions callbacks on `app`.

    Registers exactly three callbacks:

    1. The single-owner mutation callback (``_handle_label_mutation``)
       writing ``draft-labels-store.data`` plus the label input value and
       feedback (``allow_duplicate=True``, ``prevent_initial_call=True``),
       triggered by the add button, the input's Enter submission
       (``n_submit``), the ``label-suggestion-add`` and
       ``label-suggestion-prefill`` pattern-matching buttons, and the
       pattern-matching remove buttons. It reads the input value and both
       stores strictly as ``State`` to prevent focus loss and phantom
       re-renders, and resolves canonical label casing via
       ``available-labels-store.data``.
    2. A render callback mapping ``draft-labels-store.data`` and
       ``available-labels-store.data`` to ``editor-labels-container.children``
       and ``editor-label-datalist.children``.
    3. A live suggestions callback (issue #137) mapping
       ``editor-label-input.value``, ``available-labels-store.data`` (the
       cached labels store populated by ``load_labels_data``), and
       ``draft-labels-store.data`` to ``editor-label-suggestions.children``.
       It only re-renders the suggestions container — never the input — so
       typing keeps focus.
    """
    app.callback(
        Output(DRAFT_LABELS_STORE_ID, "data", allow_duplicate=True),
        Output(EDITOR_LABEL_INPUT_ID, "value", allow_duplicate=True),
        Output(EDITOR_LABEL_FEEDBACK_ID, "children", allow_duplicate=True),
        [
            Input(EDITOR_ADD_LABEL_BTN_ID, "n_clicks"),
            Input(EDITOR_LABEL_INPUT_ID, "n_submit"),
            Input({"type": LABEL_SUGGESTION_ADD_TYPE, "label": ALL}, "n_clicks"),
            Input({"type": LABEL_SUGGESTION_PREFILL_TYPE, "label": ALL}, "n_clicks"),
            Input({"type": REMOVE_DRAFT_LABEL_BTN_TYPE, "index": ALL}, "n_clicks"),
        ],
        [
            State(EDITOR_LABEL_INPUT_ID, "value"),
            State(DRAFT_LABELS_STORE_ID, "data"),
            State(AVAILABLE_LABELS_STORE_ID, "data"),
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

    app.callback(
        Output(EDITOR_LABEL_SUGGESTIONS_ID, "children"),
        Input(EDITOR_LABEL_INPUT_ID, "value"),
        Input(AVAILABLE_LABELS_STORE_ID, "data"),
        Input(DRAFT_LABELS_STORE_ID, "data"),
    )(_render_label_suggestions)
