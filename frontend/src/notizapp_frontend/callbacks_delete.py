"""Dash callbacks for the German note delete confirmation modal (issue #26).

Pure Python per ADR-0003: no JavaScript, no imports from ``notizapp_backend``.
The callbacks connect the ``delete-note-btn`` card buttons and the delete
modal buttons in ``modals.py`` to ``NotizappClient.delete_note`` in
``api_client.py``, with stale-note and unreachable-backend handling.
"""

from typing import Any

from dash import ALL, Dash, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.components import BACKEND_UNREACHABLE_TEXT
from notizapp_frontend.draft_helpers import STALE_NOTE_ERROR
from notizapp_frontend.models import BackendUnavailableError, NoteNotFoundError

__all__ = [
    "BACKEND_UNREACHABLE_TEXT",
    "STALE_NOTE_ERROR",
    "confirm_delete_action",
    "register_delete_callbacks",
]


def confirm_delete_action(
    client: NotizappClient,
    note_id: str | None,
    refresh_count: int,
) -> tuple[bool, None, Any, Any]:
    """Delete the targeted note and compute the delete modal output tuple.

    Returns ``(delete-modal.is_open, delete-target-store.data,
    refresh-trigger.data, error-store.data)``. On success the modal closes,
    the target is cleared, the note list reloads, and no error is set. A
    ``NoteNotFoundError`` also reloads the notes and shows ``STALE_NOTE_ERROR``;
    a ``BackendUnavailableError`` leaves the reload counter untouched and shows
    ``BACKEND_UNREACHABLE_TEXT``.
    """
    if not note_id:
        return False, None, no_update, no_update
    try:
        client.delete_note(note_id)
    except NoteNotFoundError:
        return False, None, refresh_count + 1, STALE_NOTE_ERROR
    except BackendUnavailableError:
        return False, None, no_update, BACKEND_UNREACHABLE_TEXT
    return False, None, refresh_count + 1, None


def register_delete_callbacks(app: Dash, client: NotizappClient) -> None:
    """Register the delete modal open/cancel and confirm callbacks on ``app``."""

    @app.callback(
        Output("delete-modal", "is_open", allow_duplicate=True),
        Output("delete-target-store", "data", allow_duplicate=True),
        Input({"type": "delete-note-btn", "note_id": ALL}, "n_clicks"),
        Input("delete-cancel-btn", "n_clicks"),
        prevent_initial_call=True,
    )
    def toggle_delete_modal(
        delete_clicks: list[int | None] | None,
        cancel_clicks: int | None,
    ) -> tuple[bool, str | None]:
        triggered = ctx.triggered
        triggered_id = ctx.triggered_id
        if not triggered or triggered_id is None:
            raise PreventUpdate

        triggered_value = triggered[0].get("value")
        if triggered_id == "delete-cancel-btn":
            if not cancel_clicks or not triggered_value:
                raise PreventUpdate
            return False, None

        if isinstance(triggered_id, dict) and triggered_id.get("type") == "delete-note-btn":
            if not triggered_value or not any(clicks for clicks in (delete_clicks or ()) if clicks):
                raise PreventUpdate
            note_id = triggered_id.get("note_id")
            if not isinstance(note_id, str) or not note_id:
                raise PreventUpdate
            return True, note_id

        raise PreventUpdate

    @app.callback(
        Output("delete-modal", "is_open", allow_duplicate=True),
        Output("delete-target-store", "data", allow_duplicate=True),
        Output("refresh-trigger", "data", allow_duplicate=True),
        Output("error-store", "data", allow_duplicate=True),
        Input("delete-confirm-btn", "n_clicks"),
        State("delete-target-store", "data"),
        State("refresh-trigger", "data"),
        prevent_initial_call=True,
    )
    def confirm_delete(
        confirm_clicks: int | None,
        note_id: str | None,
        refresh_count: int | None,
    ) -> tuple[bool, None, Any, Any]:
        if not confirm_clicks:
            raise PreventUpdate
        return confirm_delete_action(client, note_id, refresh_count or 0)
