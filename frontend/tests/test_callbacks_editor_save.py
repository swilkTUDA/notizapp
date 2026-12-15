"""Tests for the editor modal save callbacks (issue #25)."""

from typing import Any

import pytest
from dash import Dash, no_update
from dash.exceptions import PreventUpdate

from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.callbacks_editor_save import (
    register_editor_save_callback,
    save_editor_action,
)
from notizapp_frontend.components import BACKEND_UNREACHABLE_TEXT
from notizapp_frontend.draft_helpers import EMPTY_NOTE_ERROR, STALE_NOTE_ERROR
from notizapp_frontend.layout import build_layout
from notizapp_frontend.models import (
    ApiValidationError,
    BackendUnavailableError,
    NoteDTO,
    NoteNotFoundError,
)

_UNSET: Any = object()

_CREATE_MODAL: dict[str, Any] = {"mode": "create", "note_type": "text", "note_id": None}


def _note_dto() -> NoteDTO:
    return NoteDTO(
        id="note-1",
        note_type="text",
        title="Titel",
        body=None,
        items=(),
        created_at="2026-12-15T00:00:00",
        updated_at="2026-12-15T00:00:00",
    )


class _FakeClient(NotizappClient):
    """Lightweight fake client recording create/update calls and replaying errors."""

    def __init__(
        self,
        create_error: Exception | None = None,
        update_error: Exception | None = None,
    ) -> None:
        # Intentionally skip super().__init__: no HTTP transport is used.
        self._create_error = create_error
        self._update_error = update_error
        self.create_calls: list[dict[str, Any]] = []
        self.update_calls: list[dict[str, Any]] = []

    def create_note(
        self,
        note_type: str,
        title: str,
        body: str | None = None,
        items: list[dict[str, Any]] | None = None,
    ) -> NoteDTO:
        self.create_calls.append(
            {"note_type": note_type, "title": title, "body": body, "items": items}
        )
        if self._create_error is not None:
            raise self._create_error
        return _note_dto()

    def update_note(
        self,
        note_id: str,
        title: str | None = None,
        body: Any = _UNSET,
        items: list[dict[str, Any]] | None = None,
    ) -> NoteDTO:
        self.update_calls.append({"note_id": note_id, "title": title, "body": body, "items": items})
        if self._update_error is not None:
            raise self._update_error
        return _note_dto()


def test_save_empty_text_note_shows_inline_error_without_calling_backend() -> None:
    client = _FakeClient()

    result = save_editor_action(client, _CREATE_MODAL, "", "   ", [], [], [], 0)

    assert result == (True, True, EMPTY_NOTE_ERROR, no_update, no_update)
    assert client.create_calls == []
    assert client.update_calls == []


def test_save_empty_checklist_note_shows_inline_error_without_calling_backend() -> None:
    client = _FakeClient()
    modal_state = {"mode": "create", "note_type": "checklist", "note_id": None}
    draft_items = [
        {"id": None, "text": "", "is_checked": False},
        {"id": None, "text": "   ", "is_checked": False},
    ]

    result = save_editor_action(
        client, modal_state, "", None, draft_items, ["", "  "], [None, None], 0
    )

    assert result == (True, True, EMPTY_NOTE_ERROR, no_update, no_update)
    assert client.create_calls == []
    assert client.update_calls == []


def test_save_create_text_note_succeeds() -> None:
    client = _FakeClient()

    result = save_editor_action(client, _CREATE_MODAL, "Titel", "Inhalt", [], [], [], 2)

    assert result == (False, False, "", 3, None)
    assert client.create_calls == [
        {"note_type": "text", "title": "Titel", "body": "Inhalt", "items": None}
    ]
    assert client.update_calls == []


def test_save_create_checklist_note_syncs_draft_inputs_and_succeeds() -> None:
    client = _FakeClient()
    modal_state = {"mode": "create", "note_type": "checklist", "note_id": None}
    draft_items = [
        {"id": "item-1", "text": "alter Text", "is_checked": False},
        {"id": None, "text": "", "is_checked": False},
    ]

    result = save_editor_action(
        client,
        modal_state,
        "Einkaufsliste",
        None,
        draft_items,
        ["Neuer Text", ""],
        [True, None],
        0,
    )

    assert result == (False, False, "", 1, None)
    assert client.create_calls == [
        {
            "note_type": "checklist",
            "title": "Einkaufsliste",
            "body": None,
            "items": [{"id": "item-1", "text": "Neuer Text", "is_checked": True}],
        }
    ]


def test_save_edit_text_note_calls_update_note_and_succeeds() -> None:
    client = _FakeClient()
    modal_state = {"mode": "edit", "note_type": "text", "note_id": "note-9"}

    result = save_editor_action(client, modal_state, "Neu", "Neuer Inhalt", [], [], [], 5)

    assert result == (False, False, "", 6, None)
    assert client.update_calls == [
        {"note_id": "note-9", "title": "Neu", "body": "Neuer Inhalt", "items": None}
    ]
    assert client.create_calls == []


def test_save_edit_checklist_note_calls_update_note_and_succeeds() -> None:
    client = _FakeClient()
    modal_state = {"mode": "edit", "note_type": "checklist", "note_id": "note-9"}
    draft_items = [
        {"id": "item-1", "text": "Milch", "is_checked": False},
        {"id": None, "text": "", "is_checked": False},
    ]

    result = save_editor_action(
        client, modal_state, "Liste", None, draft_items, ["Brot"], [False], 3
    )

    assert result == (False, False, "", 4, None)
    assert client.update_calls == [
        {
            "note_id": "note-9",
            "title": "Liste",
            "body": _UNSET,
            "items": [{"id": "item-1", "text": "Brot", "is_checked": False}],
        }
    ]


def test_save_api_validation_error_keeps_modal_open_with_inline_alert() -> None:
    client = _FakeClient(create_error=ApiValidationError("Titel ist zu lang."))

    result = save_editor_action(client, _CREATE_MODAL, "Titel", "Inhalt", [], [], [], 0)

    assert result == (True, True, "Titel ist zu lang.", no_update, no_update)
    assert len(client.create_calls) == 1

    empty_message_client = _FakeClient(create_error=ApiValidationError(""))
    fallback_result = save_editor_action(
        empty_message_client, _CREATE_MODAL, "Titel", "Inhalt", [], [], [], 0
    )
    assert fallback_result == (
        True,
        True,
        "Die Notiz konnte nicht gespeichert werden.",
        no_update,
        no_update,
    )


def test_save_backend_unavailable_error_keeps_modal_open_with_unreachable_text() -> None:
    client = _FakeClient(create_error=BackendUnavailableError("down"))

    result = save_editor_action(client, _CREATE_MODAL, "Titel", "Inhalt", [], [], [], 0)

    assert result == (True, True, BACKEND_UNREACHABLE_TEXT, no_update, no_update)


def test_save_note_not_found_error_closes_modal_sets_stale_error_and_refreshes() -> None:
    client = _FakeClient(update_error=NoteNotFoundError("gone"))
    modal_state = {"mode": "edit", "note_type": "text", "note_id": "note-9"}

    result = save_editor_action(client, modal_state, "Titel", "Inhalt", [], [], [], 4)

    assert result == (False, False, "", 5, STALE_NOTE_ERROR)
    assert len(client.update_calls) == 1


def test_save_edit_mode_missing_note_id_handles_stale_state_safely() -> None:
    client = _FakeClient()
    modal_state = {"mode": "edit", "note_type": "text", "note_id": None}

    result = save_editor_action(client, modal_state, "Titel", "Inhalt", [], [], [], 2)

    assert client.update_calls == []
    assert result == (False, False, "", 3, STALE_NOTE_ERROR)


def test_save_unknown_mode_keeps_modal_open_with_german_error() -> None:
    client = _FakeClient()
    modal_state = {"mode": "duplicate", "note_type": "text", "note_id": None}

    result = save_editor_action(client, modal_state, "Titel", "Inhalt", [], [], [], 0)

    assert result == (True, True, "Ungültiger Bearbeitungsmodus.", no_update, no_update)
    assert client.create_calls == []
    assert client.update_calls == []


def test_register_editor_save_callback_wires_outputs_and_guards_unclicked() -> None:
    app = Dash(__name__)
    app.layout = build_layout()

    captured: dict[str, Any] = {}
    original_callback = app.callback

    def spy(*args: Any, **kwargs: Any) -> Any:
        def decorator(fn: Any) -> Any:
            captured["fn"] = fn
            return original_callback(*args, **kwargs)

        return decorator

    app.callback = spy
    register_editor_save_callback(app, _FakeClient())

    save_entry = next(
        entry
        for entry in app.callback_map.values()
        if any(str(item.get("id")) == "editor-save-btn" for item in entry["inputs"])
    )

    outputs = save_entry["output"]
    output_list = outputs if isinstance(outputs, list) else [outputs]
    output_pairs = sorted(
        (str(item.component_id), str(item.component_property)) for item in output_list
    )
    assert output_pairs == [
        ("editor-error-alert", "children"),
        ("editor-error-alert", "is_open"),
        ("editor-modal", "is_open"),
        ("error-store", "data"),
        ("refresh-trigger", "data"),
    ]
    assert all(item.allow_duplicate is True for item in output_list)
    assert [(str(item.get("id")), str(item.get("property"))) for item in save_entry["inputs"]] == [
        ("editor-save-btn", "n_clicks")
    ]

    state_pairs = [(str(item.get("id")), str(item.get("property"))) for item in save_entry["state"]]
    assert ("editor-modal-store", "data") in state_pairs
    assert ("editor-title-input", "value") in state_pairs
    assert ("editor-body-input", "value") in state_pairs
    assert ("draft-items-store", "data") in state_pairs
    assert any("draft-item-text" in pair[0] for pair in state_pairs)
    assert any("draft-item-check" in pair[0] for pair in state_pairs)
    assert ("refresh-trigger", "data") in state_pairs

    save_spec = next(
        spec
        for spec in app._callback_list
        if "editor-save-btn" in " ".join(str(item["id"]) for item in spec["inputs"])
    )
    assert save_spec["prevent_initial_call"] is True

    callback_fn = captured["fn"]
    valid_state = {"mode": "create", "note_type": "text", "note_id": None}
    with pytest.raises(PreventUpdate):
        callback_fn(None, valid_state, None, None, None, None, None, None)
    with pytest.raises(PreventUpdate):
        callback_fn(0, valid_state, None, None, None, None, None, None)
    with pytest.raises(PreventUpdate):
        callback_fn(1, None, None, None, None, None, None, None)
