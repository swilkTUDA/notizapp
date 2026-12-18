"""Dash callbacks for saving the editor modal (issue #25).

Pure handler (``save_editor_action``) is strictly typed and free of Dash layout logic so it can
be unit-tested with a fake ``NotizappClient``. This module never imports ``notizapp_backend``
(ADR-0003); all user-facing strings are German and imported from the existing frontend
constants (``BACKEND_UNREACHABLE_TEXT``, ``EMPTY_NOTE_ERROR``, ``STALE_NOTE_ERROR``).
"""

from typing import Any, Final, Literal

from dash import ALL, Dash, Input, Output, State, no_update
from dash.exceptions import PreventUpdate

from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.colors import DEFAULT_NOTE_COLOR
from notizapp_frontend.components import BACKEND_UNREACHABLE_TEXT
from notizapp_frontend.draft_helpers import (
    EMPTY_NOTE_ERROR,
    STALE_NOTE_ERROR,
    sync_draft_inputs,
    validate_note_draft,
)
from notizapp_frontend.models import (
    ApiValidationError,
    BackendUnavailableError,
    NoteNotFoundError,
)

__all__ = [
    "register_editor_save_callback",
    "save_editor_action",
]

#: German fallback shown when the backend raises an `ApiValidationError` without a message.
_VALIDATION_ERROR_FALLBACK: Final[str] = "Die Notiz konnte nicht gespeichert werden."

#: German message shown when the modal state carries an unknown edit mode.
_INVALID_MODE_ERROR: Final[str] = "Ungültiger Bearbeitungsmodus."


def _prepare_checklist_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return checklist rows with blank texts dropped and texts trimmed for the API payload.

    Matches the backend ``ChecklistItemInput`` contract: only ``id``, ``text``, and
    ``is_checked`` are sent; blank draft rows are filtered so an extra empty row does
    not trigger a backend validation error on an otherwise valid checklist.
    """
    prepared: list[dict[str, Any]] = []
    for item in items:
        raw_text = item.get("text")
        if not isinstance(raw_text, str) or not raw_text.strip():
            continue
        prepared.append(
            {
                "id": item.get("id"),
                "text": raw_text.strip(),
                "is_checked": bool(item.get("is_checked", False)),
            }
        )
    return prepared


def save_editor_action(
    client: NotizappClient,
    modal_state: dict[str, Any],
    title: str | None,
    body: str | None,
    draft_items: list[dict[str, Any]],
    texts: list[str | None],
    checks: list[bool | None],
    refresh_count: int,
    color: str | None = None,
    labels: list[str] | None = None,
) -> tuple[Any, bool, str, Any, Any]:
    """Validate and persist the editor modal draft; return Dash callback output values.

    The returned tuple maps to ``(editor-modal.is_open, editor-error-alert.is_open,
    editor-error-alert.children, refresh-trigger.data, error-store.data)``.

    Empty drafts are rejected inline via ``validate_note_draft`` without calling the
    backend. Valid submissions call ``client.create_note`` (``mode == "create"``) or
    ``client.update_note`` (``mode == "edit"``). ``ApiValidationError`` and
    ``BackendUnavailableError`` keep the modal open with a German inline alert;
    ``NoteNotFoundError`` closes the modal, sets the stale-note error, and bumps
    the refresh trigger so the list reloads.

    ``color`` and ``labels`` carry the optional note metadata selected in the editor
    modal. Whenever either argument is not ``None``, ``color`` (trimmed, falling back
    to :data:`DEFAULT_NOTE_COLOR` when blank) and ``labels`` (defaulting to ``[]`` so
    an empty list clears existing labels) are forwarded to the client call. When both
    are ``None``, the client is called without ``color``/``labels`` kwargs to preserve
    backwards compatibility with existing callers.
    """
    synced_items = sync_draft_inputs(draft_items, texts, checks)

    mode = modal_state.get("mode")
    raw_note_type = modal_state.get("note_type", "text")
    note_type: Literal["text", "checklist"] = (
        "checklist" if raw_note_type == "checklist" else "text"
    )
    note_id = modal_state.get("note_id")

    payload, validation_error = validate_note_draft(note_type, title, body, synced_items)
    if payload is None or validation_error is not None:
        return (True, True, validation_error or EMPTY_NOTE_ERROR, no_update, no_update)

    next_refresh = refresh_count + 1
    normalized_title = str(payload.get("title") or "")
    if note_type == "checklist":
        items: list[dict[str, Any]] | None = _prepare_checklist_items(synced_items)
        note_body: str | None = None
    else:
        items = None
        note_body = str(payload.get("body") or "")

    has_meta = color is not None or labels is not None
    normalized_color: str = (
        color.strip() if isinstance(color, str) and color.strip() else DEFAULT_NOTE_COLOR
    )
    normalized_labels: list[str] = list(labels) if labels is not None else []

    try:
        if mode == "create":
            if has_meta:
                client.create_note(
                    note_type,
                    normalized_title,
                    body=note_body,
                    items=items,
                    color=normalized_color,
                    labels=normalized_labels,
                )
            else:
                client.create_note(note_type, normalized_title, body=note_body, items=items)
        elif mode == "edit":
            if note_id is None:
                raise NoteNotFoundError(STALE_NOTE_ERROR)
            if note_type == "checklist":
                if has_meta:
                    client.update_note(
                        str(note_id),
                        title=normalized_title,
                        items=items,
                        color=normalized_color,
                        labels=normalized_labels,
                    )
                else:
                    client.update_note(str(note_id), title=normalized_title, items=items)
            elif has_meta:
                client.update_note(
                    str(note_id),
                    title=normalized_title,
                    body=note_body,
                    color=normalized_color,
                    labels=normalized_labels,
                )
            else:
                client.update_note(str(note_id), title=normalized_title, body=note_body)
        else:
            return (True, True, _INVALID_MODE_ERROR, no_update, no_update)
    except ApiValidationError as exc:
        error_text = str(exc).strip() or _VALIDATION_ERROR_FALLBACK
        return (True, True, error_text, no_update, no_update)
    except BackendUnavailableError:
        return (True, True, BACKEND_UNREACHABLE_TEXT, no_update, no_update)
    except NoteNotFoundError:
        return (False, False, "", next_refresh, STALE_NOTE_ERROR)

    return (False, False, "", next_refresh, None)


def register_editor_save_callback(app: Dash, client: NotizappClient) -> None:
    """Register the editor modal save callback on `app`."""

    @app.callback(
        Output("editor-modal", "is_open", allow_duplicate=True),
        Output("editor-error-alert", "is_open", allow_duplicate=True),
        Output("editor-error-alert", "children", allow_duplicate=True),
        Output("refresh-trigger", "data", allow_duplicate=True),
        Output("error-store", "data", allow_duplicate=True),
        Input("editor-save-btn", "n_clicks"),
        State("editor-modal-store", "data"),
        State("editor-title-input", "value"),
        State("editor-body-input", "value"),
        State("draft-items-store", "data"),
        State({"type": "draft-item-text", "index": ALL}, "value"),
        State({"type": "draft-item-check", "index": ALL}, "value"),
        State("refresh-trigger", "data"),
        State("editor-color-input", "value"),
        State("draft-labels-store", "data"),
        prevent_initial_call=True,
    )
    def _editor_save(
        n_clicks: int | None,
        modal_state: dict[str, Any] | None,
        title: str | None,
        body: str | None,
        draft_items: list[dict[str, Any]] | None,
        texts: list[str | None] | None,
        checks: list[bool | None] | None,
        refresh_count: int | None,
        color: str | None = None,
        draft_labels: list[str] | None = None,
    ) -> tuple[Any, bool, str, Any, Any]:
        if not n_clicks or not modal_state:
            raise PreventUpdate
        return save_editor_action(
            client,
            modal_state,
            title,
            body,
            draft_items if isinstance(draft_items, list) else [],
            texts if isinstance(texts, list) else [],
            checks if isinstance(checks, list) else [],
            refresh_count if isinstance(refresh_count, int) else 0,
            color=color,
            labels=list(draft_labels) if draft_labels is not None else None,
        )
