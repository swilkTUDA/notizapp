"""Dash callback and state builder for opening, populating, and cancelling the editor modal.

Pure Python per ADR-0003: no JavaScript, no imports from ``notizapp_backend``.
"""

from typing import Any

from dash import ALL, Dash, Input, Output, State, ctx
from dash.exceptions import PreventUpdate

from notizapp_frontend.draft_helpers import add_draft_item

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
    ) -> EditorOpenState:
        if not _has_positive_click(ctx.triggered, ctx.triggered_id):
            raise PreventUpdate
        return build_editor_open_state(ctx.triggered_id, notes or [])
