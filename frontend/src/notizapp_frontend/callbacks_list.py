"""Dash callbacks for the note list: loading, grid rendering, error banner, and card toggles.

Pure handlers (``load_notes_data``, ``load_labels_data``, ``toggle_card_item_action``) are
strictly typed and free of Dash layout logic so they can be unit-tested with a fake
``NotizappClient``. This module never imports ``notizapp_backend`` (ADR-0003); all user-facing
strings are German and imported from the existing frontend constants.
"""

from typing import Any, Final

from dash import ALL, Dash, Input, Output, State, ctx, html, no_update
from dash.development.base_component import Component

from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.components import BACKEND_UNREACHABLE_TEXT, render_notes_grid
from notizapp_frontend.draft_helpers import STALE_NOTE_ERROR
from notizapp_frontend.models import (
    ApiValidationError,
    BackendUnavailableError,
    NoteDTO,
    NoteNotFoundError,
)

__all__ = [
    "FILTERED_EMPTY_STATE_TEXT",
    "load_labels_data",
    "load_notes_data",
    "register_list_callbacks",
    "render_notes_grid_for_filters",
    "toggle_card_item_action",
]

#: German fallback shown when the backend raises an `ApiValidationError` without a message.
_VALIDATION_ERROR_FALLBACK: Final[str] = "Ungültige Eingabe."

#: German empty-state text shown when active search/label filters match no notes.
FILTERED_EMPTY_STATE_TEXT: Final[str] = "Keine passenden Notizen gefunden."


def render_notes_grid_for_filters(
    notes: list[dict[str, Any]],
    q: str | None = None,
    label: str | None = None,
) -> Component:
    """Render the notes grid or a German filtered empty state when active filters match nothing.

    When ``notes`` is empty and either ``q`` or ``label`` is non-blank after stripping
    whitespace, returns a muted centered paragraph with ``FILTERED_EMPTY_STATE_TEXT``.
    Otherwise delegates to ``render_notes_grid(notes)`` so the unfiltered empty state
    (``EMPTY_STATE_TEXT``) and card grid remain unchanged.
    """
    q_clean = q.strip() if isinstance(q, str) else ""
    label_clean = label.strip() if isinstance(label, str) else ""
    if not notes and (q_clean or label_clean):
        return html.P(FILTERED_EMPTY_STATE_TEXT, className="text-muted text-center mb-0")
    return render_notes_grid(notes)


def _serialize_note(note: NoteDTO) -> dict[str, Any]:
    """Serialize a `NoteDTO` into the JSON-compatible dict schema used by `dcc.Store`."""
    return note.to_dict()


def load_notes_data(
    client: NotizappClient,
    q: str | None = None,
    label: str | None = None,
) -> tuple[Any, str | None]:
    """Fetch notes from the backend and return `(notes_data, error_message)`.

    Non-blank `q` and `label` values are stripped and forwarded as keyword
    arguments to `client.list_notes`. When both are `None` or blank,
    `client.list_notes()` is called with no arguments (preserving compatibility
    with zero-arg fake clients). On `BackendUnavailableError` the existing
    `notes-store` data is preserved (`no_update`) and the German
    backend-unreachable message is returned.
    """
    q_clean = q.strip() if q else ""
    label_clean = label.strip() if label else ""
    try:
        if q_clean and label_clean:
            notes = client.list_notes(q=q_clean, label=label_clean)
        elif q_clean:
            notes = client.list_notes(q=q_clean)
        elif label_clean:
            notes = client.list_notes(label=label_clean)
        else:
            notes = client.list_notes()
    except BackendUnavailableError:
        return no_update, BACKEND_UNREACHABLE_TEXT
    return [_serialize_note(note) for note in notes], None


def load_labels_data(
    client: NotizappClient,
) -> tuple[list[str], list[dict[str, str]]]:
    """Fetch available labels and return `(label_names, dropdown_options)`.

    Surrounding whitespace is stripped, blank entries are ignored, and
    duplicate label names (case-insensitive) are collapsed deterministically
    in case-insensitive sorted order. On `BackendUnavailableError` returns
    `([], [])` so the filter dropdown and editor autocomplete degrade
    gracefully.
    """
    try:
        raw_labels = client.list_labels()
    except BackendUnavailableError:
        return [], []
    cleaned = [name.strip() for name in raw_labels]
    ordered = sorted(
        (name for name in cleaned if name),
        key=lambda name: (name.casefold(), name),
    )
    labels: list[str] = []
    seen: set[str] = set()
    for name in ordered:
        folded = name.casefold()
        if folded not in seen:
            seen.add(folded)
            labels.append(name)
    options = [{"label": name, "value": name} for name in labels]
    return labels, options


def _resolve_load_error(
    triggered_id: Any,
    current_error: str | None,
    new_error: str | None,
) -> Any:
    """Decide the `error-store` output after a note load attempt.

    A successful reload triggered by `refresh-trigger` must not wipe a pending
    `STALE_NOTE_ERROR` (the stale-note banner is shown while the list refreshes),
    while `BACKEND_UNREACHABLE_TEXT` is cleared on recovery and every error is
    cleared when the user clicks the retry button or on the initial load.
    """
    if new_error is not None:
        return new_error
    if triggered_id == "retry-load-btn":
        return None
    if triggered_id == "refresh-trigger" and current_error == STALE_NOTE_ERROR:
        return no_update
    return None


def _resolve_banner_state(error_message: str | None) -> tuple[bool, str]:
    """Map the `error-store` value to `(is_open, text)` for the error banner alert."""
    if error_message:
        return True, error_message
    return False, ""


def _find_checklist_item(
    notes: list[dict[str, Any]],
    note_id: str,
    item_id: str,
) -> dict[str, Any] | None:
    """Return the stored checklist item dict for `(note_id, item_id)`, or `None`."""
    for note in notes:
        if note.get("id") != note_id:
            continue
        raw_items = note.get("items")
        if not isinstance(raw_items, list):
            return None
        for item in raw_items:
            if isinstance(item, dict) and item.get("id") == item_id:
                return item
        return None
    return None


def _resolve_toggle_trigger(
    triggered: list[dict[str, Any]],
    triggered_id: Any,
) -> tuple[str, str, bool] | None:
    """Validate a single pattern-matching checkbox trigger.

    Returns `(note_id, item_id, is_checked)` for exactly one valid
    ``card-item-check`` trigger; `None` for empty trigger lists, multi-trigger
    mount re-renders, non-dict ids, wrong types, or non-boolean values.
    """
    if len(triggered) != 1 or not isinstance(triggered_id, dict):
        return None
    if triggered_id.get("type") != "card-item-check":
        return None
    note_id = triggered_id.get("note_id")
    item_id = triggered_id.get("item_id")
    raw_value = triggered[0].get("value")
    if not isinstance(note_id, str) or not isinstance(item_id, str):
        return None
    if not isinstance(raw_value, bool):
        return None
    return note_id, item_id, raw_value


def toggle_card_item_action(
    client: NotizappClient,
    note_id: str,
    item_id: str,
    is_checked: bool,
    notes: list[dict[str, Any]],
    refresh_count: int,
) -> tuple[Any, Any]:
    """Toggle a checklist item on a card if its value differs from stored state.

    Re-render noise (checkbox value equal to the stored `is_checked`) and unknown
    notes/items are ignored without calling `patch_item`. On success the refresh
    trigger is bumped; on `NoteNotFoundError` the refresh trigger is bumped and the
    German stale-note error is surfaced; on `BackendUnavailableError` or
    `ApiValidationError` the German error banner text is returned.
    """
    current_item = _find_checklist_item(notes, note_id, item_id)
    if current_item is None or bool(current_item.get("is_checked")) == is_checked:
        return no_update, no_update
    try:
        client.patch_item(note_id, item_id, is_checked=is_checked)
    except NoteNotFoundError:
        return refresh_count + 1, STALE_NOTE_ERROR
    except BackendUnavailableError:
        return no_update, BACKEND_UNREACHABLE_TEXT
    except ApiValidationError as exc:
        return no_update, str(exc) or _VALIDATION_ERROR_FALLBACK
    return refresh_count + 1, None


def register_list_callbacks(app: Dash, client: NotizappClient) -> None:
    """Register note list loading, label store refresh, grid rendering, and error callbacks."""

    @app.callback(
        Output("notes-store", "data"),
        Output("error-store", "data"),
        Input("refresh-trigger", "data"),
        Input("retry-load-btn", "n_clicks"),
        Input("global-search-input", "value"),
        Input("global-label-filter", "value"),
        State("error-store", "data"),
    )
    def _load_notes(
        _refresh_trigger: int | None,
        _retry_clicks: int | None,
        search_query: str | None,
        selected_label: str | None,
        current_error: str | None,
    ) -> tuple[Any, Any]:
        notes_data, new_error = load_notes_data(
            client,
            q=search_query,
            label=selected_label,
        )
        resolved_error = _resolve_load_error(ctx.triggered_id, current_error, new_error)
        return notes_data, resolved_error

    @app.callback(
        Output("available-labels-store", "data"),
        Output("global-label-filter", "options"),
        Input("refresh-trigger", "data"),
    )
    def _load_labels(
        _refresh_trigger: int | None,
    ) -> tuple[list[str], list[dict[str, str]]]:
        return load_labels_data(client)

    @app.callback(
        Output("notes-grid-container", "children"),
        Input("notes-store", "data"),
        State("global-search-input", "value"),
        State("global-label-filter", "value"),
    )
    def _render_notes_grid_callback(
        notes: list[dict[str, Any]] | None,
        q: str | None = None,
        label: str | None = None,
    ) -> Component:
        return render_notes_grid_for_filters(notes if isinstance(notes, list) else [], q, label)

    @app.callback(
        Output("error-banner-alert", "is_open"),
        Output("error-banner-text", "children"),
        Input("error-store", "data"),
    )
    def _render_error_banner(error_message: str | None) -> tuple[bool, str]:
        return _resolve_banner_state(error_message)

    @app.callback(
        Output("refresh-trigger", "data", allow_duplicate=True),
        Output("error-store", "data", allow_duplicate=True),
        Input({"type": "card-item-check", "note_id": ALL, "item_id": ALL}, "value"),
        State("notes-store", "data"),
        State("refresh-trigger", "data"),
        prevent_initial_call=True,
    )
    def _toggle_card_item(
        _checked_values: list[Any],
        notes: list[dict[str, Any]] | None,
        refresh_count: int | None,
    ) -> tuple[Any, Any]:
        resolved = _resolve_toggle_trigger(ctx.triggered, ctx.triggered_id)
        if resolved is None:
            return no_update, no_update
        note_id, item_id, is_checked = resolved
        return toggle_card_item_action(
            client=client,
            note_id=note_id,
            item_id=item_id,
            is_checked=is_checked,
            notes=notes if isinstance(notes, list) else [],
            refresh_count=refresh_count if isinstance(refresh_count, int) else 0,
        )
