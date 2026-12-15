"""Unit tests for NotizappClient using httpx.MockTransport."""

import ast
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

import notizapp_frontend.models as models
from notizapp_frontend.api_client import (
    ApiValidationError,
    BackendUnavailableError,
    ChecklistItemDTO,
    NoteDTO,
    NoteNotFoundError,
    NotizappClient,
)

BASE_URL = "http://backend.test"
NOTE_ID = "11111111-1111-1111-1111-111111111111"
ITEM_ID = "22222222-2222-2222-2222-222222222222"


def text_note_dict(
    note_id: str = NOTE_ID,
    title: str = "Texttitel",
    body: str | None = "Inhalt",
) -> dict[str, Any]:
    return {
        "id": note_id,
        "note_type": "text",
        "title": title,
        "body": body,
        "items": [],
        "created_at": "2026-12-15T00:00:00Z",
        "updated_at": "2026-12-15T00:00:00Z",
    }


def checklist_note_dict(
    note_id: str = NOTE_ID,
    title: str = "Checkliste",
    items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if items is None:
        items = [{"id": ITEM_ID, "text": "Milch kaufen", "is_checked": False, "position": 0}]
    return {
        "id": note_id,
        "note_type": "checklist",
        "title": title,
        "body": None,
        "items": items,
        "created_at": "2026-12-15T00:00:00Z",
        "updated_at": "2026-12-15T00:00:00Z",
    }


def json_response(status_code: int, payload: Any) -> httpx.Response:
    return httpx.Response(status_code, json=payload)


def make_client(handler: Any) -> NotizappClient:
    return NotizappClient(BASE_URL, transport=httpx.MockTransport(handler))


def test_reexports_and_constructor() -> None:
    assert NoteDTO is models.NoteDTO
    assert ChecklistItemDTO is models.ChecklistItemDTO
    assert BackendUnavailableError is models.BackendUnavailableError
    assert ApiValidationError is models.ApiValidationError
    assert NoteNotFoundError is models.NoteNotFoundError
    client = NotizappClient("http://localhost:8001/")
    assert client.base_url == "http://localhost:8001"


def test_list_notes_returns_dtos_and_empty_list() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/notes"
        return json_response(
            200,
            [
                text_note_dict(),
                checklist_note_dict(note_id="33333333-3333-3333-3333-333333333333", title="Zweite"),
            ],
        )

    notes = make_client(handler).list_notes()
    assert [note.id for note in notes] == [NOTE_ID, "33333333-3333-3333-3333-333333333333"]
    assert isinstance(notes[0], NoteDTO)
    assert notes[0].note_type == "text"
    assert notes[1].note_type == "checklist"

    def empty_handler(request: httpx.Request) -> httpx.Response:
        return json_response(200, [])

    assert make_client(empty_handler).list_notes() == []


def test_get_note_fetches_single_note() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == f"/api/v1/notes/{NOTE_ID}"
        return json_response(200, text_note_dict(title="Einzel"))

    note = make_client(handler).get_note(NOTE_ID)
    assert isinstance(note, NoteDTO)
    assert note.id == NOTE_ID
    assert note.title == "Einzel"


def test_create_note_text_and_checklist_payloads() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/v1/notes"
        seen.append(json.loads(request.content))
        if seen[-1]["note_type"] == "text":
            return json_response(201, text_note_dict(title="T", body="B"))
        return json_response(
            201,
            checklist_note_dict(
                title="C",
                items=[{"id": ITEM_ID, "text": "Task", "is_checked": False, "position": 0}],
            ),
        )

    client = make_client(handler)
    text = client.create_note("text", title="T", body="B")
    assert seen[0] == {"note_type": "text", "title": "T", "body": "B"}
    assert "items" not in seen[0]
    assert isinstance(text, NoteDTO)
    assert text.body == "B"

    items = [{"text": "Task", "is_checked": False, "position": 0}]
    checklist = client.create_note("checklist", title="C", items=items)
    assert seen[1] == {"note_type": "checklist", "title": "C", "items": items}
    assert "body" not in seen[1]
    assert isinstance(checklist, NoteDTO)
    assert len(checklist.items) == 1


def test_update_note_omits_unset_and_allows_explicit_none_body() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "PATCH"
        assert request.url.path == f"/api/v1/notes/{NOTE_ID}"
        seen.append(json.loads(request.content))
        return json_response(200, text_note_dict())

    client = make_client(handler)

    client.update_note(NOTE_ID, title="New")
    assert seen[0] == {"title": "New"}
    assert "body" not in seen[0]
    assert "items" not in seen[0]

    client.update_note(NOTE_ID, title="New", body=None)
    assert seen[1] == {"title": "New", "body": None}

    items = [{"text": "Neu", "is_checked": False, "position": 0}]
    client.update_note(NOTE_ID, items=items)
    assert seen[2] == {"items": items}


def test_delete_note_handles_204_no_content() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "DELETE"
        assert request.url.path == f"/api/v1/notes/{NOTE_ID}"
        return httpx.Response(204)

    assert make_client(handler).delete_note(NOTE_ID) is None


def test_patch_item_sends_only_provided_fields_including_falsy() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "PATCH"
        assert request.url.path == f"/api/v1/notes/{NOTE_ID}/items/{ITEM_ID}"
        seen.append(json.loads(request.content))
        return json_response(
            200,
            checklist_note_dict(
                items=[{"id": ITEM_ID, "text": "Milch kaufen", "is_checked": False, "position": 0}]
            ),
        )

    note = make_client(handler).patch_item(NOTE_ID, ITEM_ID, is_checked=False, position=0)
    assert seen[0] == {"is_checked": False, "position": 0}
    assert "text" not in seen[0]
    assert isinstance(note, NoteDTO)


@pytest.mark.parametrize(
    "exc",
    [httpx.ConnectError("boom"), httpx.ReadTimeout("slow")],
)
def test_error_mapping_request_error(exc: httpx.RequestError) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    with pytest.raises(BackendUnavailableError):
        make_client(handler).list_notes()


@pytest.mark.parametrize("status_code", [500, 503])
def test_error_mapping_5xx(status_code: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(status_code, {"detail": "Server kaputt"})

    with pytest.raises(BackendUnavailableError):
        make_client(handler).list_notes()


def test_error_mapping_404_and_validation_errors() -> None:
    def not_found(request: httpx.Request) -> httpx.Response:
        return json_response(404, {"detail": "Note not found"})

    with pytest.raises(NoteNotFoundError):
        make_client(not_found).get_note(NOTE_ID)

    def fastapi_detail(request: httpx.Request) -> httpx.Response:
        return json_response(
            422,
            {"detail": [{"loc": ["body", "title"], "msg": "Field required", "type": "missing"}]},
        )

    with pytest.raises(ApiValidationError) as exc_info:
        make_client(fastapi_detail).create_note("text", title="")
    assert exc_info.value.detail == "Field required"

    def string_detail(request: httpx.Request) -> httpx.Response:
        return json_response(422, {"detail": "Invalid note"})

    with pytest.raises(ApiValidationError) as exc_info:
        make_client(string_detail).create_note("text", title="x")
    assert exc_info.value.detail == "Invalid note"

    def bad_request(request: httpx.Request) -> httpx.Response:
        return json_response(400, {"detail": "Invalid note"})

    with pytest.raises(ApiValidationError) as exc_info:
        make_client(bad_request).create_note("text", title="x")
    assert exc_info.value.detail == "Invalid note"


def test_error_mapping_malformed_json_on_200() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not json</html>")

    with pytest.raises(BackendUnavailableError):
        make_client(handler).list_notes()


def test_api_client_has_no_backend_imports() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src" / "notizapp_frontend" / "api_client.py"
    ).read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        else:
            continue
        assert not any(module.split(".")[0] == "notizapp_backend" for module in modules)
