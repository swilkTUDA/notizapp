"""Dash callback and state builder for opening, populating, and cancelling the editor modal.

Pure Python per ADR-0003: no JavaScript, no imports from ``notizapp_backend``.
"""

from typing import Any

from dash import ALL, Dash, Input, Output, State, ctx, html
from dash.exceptions import PreventUpdate

from notizapp_frontend.colors import DEFAULT_NOTE_COLOR, color_options
from notizapp_frontend.draft_helpers import add_draft_item
from notizapp_frontend.modals import render_color_picker

VISIBLE_STYLE: dict[str, str] = {"display": "block"}
HIDDEN_STYLE: dict[str, str] = {"display": "none"}

DEFAULT_MODAL_TITLE = "Neue Notiz"
NEW_TEXT_TITLE = "Neue Textnotiz"
NEW_CHECKLIST_TITLE = "Neue Checkliste"
EDIT_TEXT_TITLE = "Textnotiz bearbeiten"
EDIT_CHECKLIST_TITLE = "Checkliste bearbeiten"

type EditorOpenState = tuple[
    bool,
    str,
    dict[str, Any],
    str,
    str,
    list[dict[str, Any]],
    dict[str, str],
    dict[str, str],
    bool,
    str,
]

type EditorMetaState = tuple[str, list[str], str, str]

type EditorOpenCallbackOutput = tuple[
    bool,
    str,
    dict[str, Any],
    str,
    str,
    list[dict[str, Any]],
    dict[str, str],
    dict[str, str],
    bool,
    str,
    list[str],
    str,
    str,
]


def _find_note_by_id(notes: list[dict[str, Any]], note_id: Any) -> dict[str, Any] | None:
    """Return the note whose id matches, comparing int and string ids safely."""
    if note_id is None:
        return None
    for candidate in notes:
        candidate_id = candidate.get("id")
        if candidate_id is None:
            continue
        if candidate_id == note_id or str(candidate_id) == str(note_id):
            return candidate
    return None


def _item_sort_key(item: dict[str, Any]) -> int:
    """Return the integer sort position of a draft item, defaulting to 0."""
    position = item.get("position")
    if isinstance(position, int) and not isinstance(position, bool):
        return position
    return 0


def _normalize_draft_items(raw_items: Any) -> list[dict[str, Any]]:
    """Return position-sorted draft items matching the ``draft_helpers`` item schema."""
    if not isinstance(raw_items, list):
        return []
    items: list[dict[str, Any]] = [item for item in raw_items if isinstance(item, dict)]
    items.sort(key=_item_sort_key)
    normalized: list[dict[str, Any]] = []
    for item in items:
        raw_text = item.get("text")
        normalized.append(
            {
                "id": item.get("id"),
                "text": "" if raw_text is None else str(raw_text),
                "is_checked": bool(item.get("is_checked", False)),
            }
        )
    return normalized


def _has_positive_click(triggered: list[dict[str, Any]], triggered_id: Any) -> bool:
    """Return True only when the trigger carries a strictly positive click count.

    Re-renders of dynamically mounted ``edit-note-btn`` buttons produce
    ``ctx.triggered`` entries with ``value=0`` or ``None``; checking the trigger
    value reliably ignores those zero-click renders.
    """
    if not triggered or triggered_id is None:
        return False
    triggered_value: Any = triggered[0].get("value")
    return (
        isinstance(triggered_value, int)
        and not isinstance(triggered_value, bool)
        and triggered_value > 0
    )


def _valid_color_keys() -> set[str]:
    """Return the set of palette color keys from :func:`color_options`."""
    return {str(option["value"]) for option in color_options()}


def _normalize_color(color: Any) -> str:
    """Return ``color`` when it is a valid palette key, else ``DEFAULT_NOTE_COLOR``."""
    if isinstance(color, str) and color in _valid_color_keys():
        return color
    return DEFAULT_NOTE_COLOR


def resolve_editor_color(
    triggered_id: Any,
    swatch_clicks: list[int | None],
    editor_state: dict[str, Any] | None,
    notes_data: list[dict[str, Any]] | None,
    current_color: str | None,
) -> str:
    """Resolve the selected editor color from a swatch click or modal open (pure).

    Swatch triggers return the clicked palette key when the trigger carries a
    positive click count; unknown keys or zero/``None`` click counts fall back
    to the normalized ``current_color``. An ``editor-modal-store`` trigger
    resolves the persisted color of the edited note, or ``DEFAULT_NOTE_COLOR``
    for new notes, cancelled modals, and missing notes.
    """
    if isinstance(triggered_id, dict) and triggered_id.get("type") == "editor-color-swatch":
        has_click = any(
            isinstance(click, int) and not isinstance(click, bool) and click > 0
            for click in (swatch_clicks or [])
        )
        if not has_click:
            return _normalize_color(current_color)
        clicked = triggered_id.get("color")
        if isinstance(clicked, str) and clicked in _valid_color_keys():
            return clicked
        return _normalize_color(current_color)

    if triggered_id == "editor-modal-store":
        state = editor_state or {}
        if state.get("open") and state.get("mode") == "edit":
            note = _find_note_by_id(notes_data or [], state.get("note_id"))
            if note is not None:
                return _normalize_color(note.get("color"))
        return DEFAULT_NOTE_COLOR

    return _normalize_color(current_color)


def build_editor_open_state(
    triggered_id: Any,
    notes: list[dict[str, Any]],
) -> tuple[
    bool,
    str,
    dict[str, Any],
    str,
    str,
    list[dict[str, Any]],
    dict[str, str],
    dict[str, str],
    bool,
    str,
]:
    """Compute the full editor modal state for the given trigger (pure function).

    Returns the 10-tuple consumed by the ``editor-modal`` callback outputs:
    ``(is_open, modal_title, modal_store, title_value, body_value, draft_items,
    body_style, checklist_style, error_open, error_message)``. Raises
    ``PreventUpdate`` for unknown triggers or edit clicks on missing notes.
    """
    if triggered_id == "new-text-note-btn":
        return (
            True,
            NEW_TEXT_TITLE,
            {"open": True, "mode": "create", "note_type": "text", "note_id": None},
            "",
            "",
            [],
            dict(VISIBLE_STYLE),
            dict(HIDDEN_STYLE),
            False,
            "",
        )

    if triggered_id == "new-checklist-btn":
        return (
            True,
            NEW_CHECKLIST_TITLE,
            {"open": True, "mode": "create", "note_type": "checklist", "note_id": None},
            "",
            "",
            add_draft_item([]),
            dict(HIDDEN_STYLE),
            dict(VISIBLE_STYLE),
            False,
            "",
        )

    if triggered_id == "editor-cancel-btn":
        return (
            False,
            DEFAULT_MODAL_TITLE,
            {"open": False, "mode": "create", "note_type": "text", "note_id": None},
            "",
            "",
            [],
            dict(VISIBLE_STYLE),
            dict(HIDDEN_STYLE),
            False,
            "",
        )

    if isinstance(triggered_id, dict) and triggered_id.get("type") == "edit-note-btn":
        note = _find_note_by_id(notes, triggered_id.get("note_id"))
        if note is None:
            raise PreventUpdate
        resolved_note_id = note.get("id")
        raw_title = note.get("title")
        title = "" if raw_title is None else str(raw_title)
        note_type = str(note.get("note_type", "text"))
        if note_type == "checklist":
            draft_items = _normalize_draft_items(note.get("items"))
            return (
                True,
                EDIT_CHECKLIST_TITLE,
                {
                    "open": True,
                    "mode": "edit",
                    "note_type": "checklist",
                    "note_id": resolved_note_id,
                },
                title,
                "",
                draft_items,
                dict(HIDDEN_STYLE),
                dict(VISIBLE_STYLE),
                False,
                "",
            )
        raw_body = note.get("body")
        body = "" if raw_body is None else str(raw_body)
        return (
            True,
            EDIT_TEXT_TITLE,
            {
                "open": True,
                "mode": "edit",
                "note_type": "text",
                "note_id": resolved_note_id,
            },
            title,
            body,
            [],
            dict(VISIBLE_STYLE),
            dict(HIDDEN_STYLE),
            False,
            "",
        )

    raise PreventUpdate


def build_editor_meta_state(note: dict[str, Any] | None) -> EditorMetaState:
    """Compute color and draft label editor state for create/cancel (None) or edit.

    Returns ``(color, labels, label_input, label_feedback)``. Always returns a
    fresh ``labels`` list so callers never alias ``note["labels"]``.
    """
    if note is None:
        return (DEFAULT_NOTE_COLOR, [], "", "")

    raw_color = note.get("color")
    color = (
        raw_color.strip()
        if isinstance(raw_color, str) and raw_color.strip()
        else DEFAULT_NOTE_COLOR
    )

    raw_labels = note.get("labels")
    labels: list[str] = []
    if isinstance(raw_labels, list):
        for raw_label in raw_labels:
            if isinstance(raw_label, str):
                cleaned = raw_label.strip()
                if cleaned:
                    labels.append(cleaned)

    return (color, labels, "", "")


def register_editor_open_callback(app: Dash) -> None:
    """Register the callback that opens, populates, and cancels the editor modal."""

    @app.callback(
        Output("editor-modal", "is_open", allow_duplicate=True),
        Output("editor-modal-title", "children"),
        Output("editor-modal-store", "data", allow_duplicate=True),
        Output("editor-title-input", "value"),
        Output("editor-body-input", "value"),
        Output("draft-items-store", "data", allow_duplicate=True),
        Output("editor-body-wrapper", "style"),
        Output("editor-checklist-wrapper", "style"),
        Output("editor-error-alert", "is_open", allow_duplicate=True),
        Output("editor-error-alert", "children", allow_duplicate=True),
        Output("draft-labels-store", "data", allow_duplicate=True),
        Output("editor-label-input", "value", allow_duplicate=True),
        Output("editor-label-feedback", "children", allow_duplicate=True),
        Input("new-text-note-btn", "n_clicks"),
        Input("new-checklist-btn", "n_clicks"),
        Input({"type": "edit-note-btn", "note_id": ALL}, "n_clicks"),
        Input("editor-cancel-btn", "n_clicks"),
        State("notes-store", "data"),
        prevent_initial_call=True,
    )
    def handle_editor_open(
        _new_text_clicks: int | None,
        _new_checklist_clicks: int | None,
        _edit_clicks: list[int | None],
        _cancel_clicks: int | None,
        notes: list[dict[str, Any]] | None,
    ) -> EditorOpenCallbackOutput:
        if not _has_positive_click(ctx.triggered, ctx.triggered_id):
            raise PreventUpdate
        notes_list: list[dict[str, Any]] = notes if isinstance(notes, list) else []
        triggered_id = ctx.triggered_id
        open_state = build_editor_open_state(triggered_id, notes_list)

        note: dict[str, Any] | None = None
        if isinstance(triggered_id, dict) and triggered_id.get("type") == "edit-note-btn":
            note = _find_note_by_id(notes_list, triggered_id.get("note_id"))
        _note_color, draft_labels, label_input, label_feedback = build_editor_meta_state(note)

        (
            is_open,
            modal_title,
            modal_store,
            title_value,
            body_value,
            draft_items,
            body_style,
            checklist_style,
            error_open,
            error_message,
        ) = open_state
        return (
            is_open,
            modal_title,
            modal_store,
            title_value,
            body_value,
            draft_items,
            body_style,
            checklist_style,
            error_open,
            error_message,
            draft_labels,
            label_input,
            label_feedback,
        )

    @app.callback(
        Output("editor-color-store", "data"),
        Output("editor-color-picker", "children"),
        Input("editor-modal-store", "data"),
        Input({"type": "editor-color-swatch", "color": ALL}, "n_clicks"),
        State("notes-store", "data"),
        State("editor-color-store", "data"),
        prevent_initial_call=True,
    )
    def sync_editor_color(
        editor_state: dict[str, Any] | None,
        swatch_clicks: list[int | None],
        notes_data: list[dict[str, Any]] | None,
        current_color: str | None,
    ) -> tuple[str, html.Div]:
        triggered_id = ctx.triggered_id
        if (
            isinstance(triggered_id, dict)
            and triggered_id.get("type") == "editor-color-swatch"
            and not _has_positive_click(ctx.triggered, triggered_id)
        ):
            raise PreventUpdate
        color = resolve_editor_color(
            triggered_id, swatch_clicks, editor_state, notes_data, current_color
        )
        return color, render_color_picker(color)
