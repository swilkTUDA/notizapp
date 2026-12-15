"""Tests for the delete confirmation modal callbacks (issue #26)."""

import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from dash import Dash
from dash.exceptions import PreventUpdate

from notizapp_frontend import callbacks_delete
from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.callbacks_delete import (
    BACKEND_UNREACHABLE_TEXT,
    STALE_NOTE_ERROR,
    confirm_delete_action,
    register_delete_callbacks,
)
from notizapp_frontend.components import BACKEND_UNREACHABLE_TEXT as COMPONENTS_UNREACHABLE_TEXT
from notizapp_frontend.draft_helpers import STALE_NOTE_ERROR as DRAFT_STALE_NOTE_ERROR
from notizapp_frontend.layout import build_layout

BASE_URL = "http://backend.test"

NOTE_ID = "11111111-1111-1111-1111-111111111111"


class _DeleteRecorder:
    """Mock transport handler recording DELETE requests to /api/v1/notes/{id}."""

    def __init__(self, status_code: int = 204) -> None:
        self.status_code = status_code
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status_code)

    @property
    def delete_calls(self) -> list[httpx.Request]:
        return [
            request
            for request in self.requests
            if request.method == "DELETE" and request.url.path.startswith("/api/v1/notes")
        ]


def _make_client(recorder: _DeleteRecorder) -> NotizappClient:
    return NotizappClient(BASE_URL, transport=httpx.MockTransport(recorder.handler))


def _ctx(triggered: Any, triggered_id: Any) -> SimpleNamespace:
    return SimpleNamespace(triggered=triggered, triggered_id=triggered_id)


def test_reexported_constants_match_existing_modules() -> None:
    assert BACKEND_UNREACHABLE_TEXT is COMPONENTS_UNREACHABLE_TEXT
    assert STALE_NOTE_ERROR is DRAFT_STALE_NOTE_ERROR


def test_confirm_delete_action_success() -> None:
    recorder = _DeleteRecorder()
    client = _make_client(recorder)

    result = confirm_delete_action(client, "note-1", 3)

    assert len(recorder.delete_calls) == 1
    assert recorder.delete_calls[0].url.path == "/api/v1/notes/note-1"
    assert result == (False, None, 4, None)


def test_confirm_delete_action_not_found_sets_stale_error_and_reloads() -> None:
    recorder = _DeleteRecorder(status_code=404)
    client = _make_client(recorder)

    result = confirm_delete_action(client, "missing-1", 2)

    assert len(recorder.delete_calls) == 1
    assert result == (False, None, 3, STALE_NOTE_ERROR)


def test_confirm_delete_action_backend_unavailable_sets_error_without_reload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = NotizappClient(BASE_URL, transport=httpx.MockTransport(handler))

    result = confirm_delete_action(client, "note-1", 2)

    assert result == (False, None, callbacks_delete.no_update, BACKEND_UNREACHABLE_TEXT)


def test_confirm_delete_action_ignores_none_or_empty_note_id() -> None:
    recorder = _DeleteRecorder()
    client = _make_client(recorder)

    for note_id in (None, ""):
        result = confirm_delete_action(client, note_id, 2)
        assert result == (False, None, callbacks_delete.no_update, callbacks_delete.no_update)

    assert recorder.requests == []


def _entries(app: Dash) -> list[dict[str, Any]]:
    return list(app.callback_map.values())


def test_register_delete_callbacks_registers_expected_callbacks() -> None:
    recorder = _DeleteRecorder()
    client = _make_client(recorder)
    app = Dash(__name__)
    app.layout = build_layout()
    register_delete_callbacks(app, client)

    entries = _entries(app)
    assert len(entries) == 2

    open_cancel = next(
        entry
        for entry in entries
        if any(inp["id"] == "delete-cancel-btn" for inp in entry["inputs"])
    )
    open_cancel_outputs = (
        open_cancel["output"]
        if isinstance(open_cancel["output"], list)
        else [open_cancel["output"]]
    )
    assert {(out.component_id, out.component_property) for out in open_cancel_outputs} == {
        ("delete-modal", "is_open"),
        ("delete-target-store", "data"),
    }
    assert all(out.allow_duplicate is True for out in open_cancel_outputs)

    pattern_inputs = [inp for inp in open_cancel["inputs"] if str(inp["id"]).startswith("{")]
    assert len(pattern_inputs) == 1
    assert pattern_inputs[0]["property"] == "n_clicks"
    pattern_id: dict[str, Any] = json.loads(pattern_inputs[0]["id"])
    assert pattern_id["type"] == "delete-note-btn"
    assert pattern_id["note_id"] == ["ALL"]

    confirm = next(
        entry
        for entry in entries
        if any(inp["id"] == "delete-confirm-btn" for inp in entry["inputs"])
    )
    confirm_outputs = (
        confirm["output"] if isinstance(confirm["output"], list) else [confirm["output"]]
    )
    assert len(confirm_outputs) == 4
    assert {(out.component_id, out.component_property) for out in confirm_outputs} == {
        ("delete-modal", "is_open"),
        ("delete-target-store", "data"),
        ("refresh-trigger", "data"),
        ("error-store", "data"),
    }
    assert all(out.allow_duplicate is True for out in confirm_outputs)
    assert {inp["id"] for inp in confirm["inputs"]} == {"delete-confirm-btn"}
    assert {state["id"] for state in confirm["state"]} == {
        "delete-target-store",
        "refresh-trigger",
    }

    for entry in entries:
        spec = next(
            item
            for item in app._callback_list
            if str(entry["inputs"][0]["id"]) in str(item["inputs"])
        )
        assert spec["prevent_initial_call"] is True


def _open_cancel_handler(monkeypatch: pytest.MonkeyPatch) -> Any:
    app = Dash(__name__)
    app.layout = build_layout()
    recorder = _DeleteRecorder()
    client = _make_client(recorder)
    register_delete_callbacks(app, client)

    entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "delete-cancel-btn" for inp in item["inputs"])
    )
    registered = entry["callback"]
    handler = getattr(registered, "__wrapped__", registered)
    return handler


def test_open_delete_modal_on_card_delete_click(monkeypatch: pytest.MonkeyPatch) -> None:
    handler = _open_cancel_handler(monkeypatch)

    monkeypatch.setattr(
        callbacks_delete,
        "ctx",
        _ctx(
            [
                {
                    "prop_id": '{"note_id":"note-42","type":"delete-note-btn"}.n_clicks',
                    "value": 1,
                }
            ],
            {"type": "delete-note-btn", "note_id": "note-42"},
        ),
    )
    assert handler([None, 1], None) == (True, "note-42")


def test_open_delete_modal_ignores_zero_click_card_renders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handler = _open_cancel_handler(monkeypatch)

    # Freshly mounted cards render with only None/0 click counts.
    monkeypatch.setattr(
        callbacks_delete,
        "ctx",
        _ctx(
            [
                {
                    "prop_id": '{"note_id":"note-42","type":"delete-note-btn"}.n_clicks',
                    "value": 0,
                }
            ],
            {"type": "delete-note-btn", "note_id": "note-42"},
        ),
    )
    with pytest.raises(PreventUpdate):
        handler([None, 0], None)

    # Stale triggered value None on a non-interactive re-render.
    monkeypatch.setattr(
        callbacks_delete,
        "ctx",
        _ctx(
            [
                {
                    "prop_id": '{"note_id":"note-42","type":"delete-note-btn"}.n_clicks',
                    "value": None,
                }
            ],
            {"type": "delete-note-btn", "note_id": "note-42"},
        ),
    )
    with pytest.raises(PreventUpdate):
        handler([1, None], None)

    # Unknown triggers are ignored.
    monkeypatch.setattr(callbacks_delete, "ctx", _ctx([], None))
    with pytest.raises(PreventUpdate):
        handler(None, None)


def test_cancel_delete_modal_closes_without_deleting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = Dash(__name__)
    app.layout = build_layout()
    recorder = _DeleteRecorder()
    client = _make_client(recorder)
    register_delete_callbacks(app, client)

    entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "delete-cancel-btn" for inp in item["inputs"])
    )
    registered = entry["callback"]
    handler = getattr(registered, "__wrapped__", registered)

    monkeypatch.setattr(
        callbacks_delete,
        "ctx",
        _ctx([{"prop_id": "delete-cancel-btn.n_clicks", "value": 1}], "delete-cancel-btn"),
    )
    assert handler([1], 1) == (False, None)
    assert recorder.delete_calls == []


def _confirm_handler(monkeypatch: pytest.MonkeyPatch, recorder: _DeleteRecorder) -> Any:
    app = Dash(__name__)
    app.layout = build_layout()
    client = _make_client(recorder)
    register_delete_callbacks(app, client)

    entry = next(
        item
        for item in app.callback_map.values()
        if any(inp["id"] == "delete-confirm-btn" for inp in item["inputs"])
    )
    registered = entry["callback"]
    return getattr(registered, "__wrapped__", registered)


def test_confirm_delete_callback_guards_zero_clicks_and_handles_none_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = _DeleteRecorder()
    handler = _confirm_handler(monkeypatch, recorder)

    for confirm_clicks in (None, 0):
        with pytest.raises(PreventUpdate):
            handler(confirm_clicks, "note-42", 2)
    assert recorder.delete_calls == []

    result = handler(1, "note-42", None)
    assert result == (False, None, 1, None)
    assert len(recorder.delete_calls) == 1
    assert recorder.delete_calls[0].url.path == "/api/v1/notes/note-42"
