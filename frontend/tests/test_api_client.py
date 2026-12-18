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


def test_list_notes_full_dto_deserialization() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/notes"
        assert request.content == b""
        return json_response(200, [text_note_dict(), checklist_note_dict()])

    notes = make_client(handler).list_notes()
    text = notes[0]
    assert text.id == NOTE_ID
    assert text.note_type == "text"
    assert text.title == "Texttitel"
    assert text.body == "Inhalt"
    assert text.items == ()
    assert text.created_at == "2026-12-15T00:00:00Z"
    assert text.updated_at == "2026-12-15T00:00:00Z"

    checklist = notes[1]
    assert checklist.id == NOTE_ID
    assert checklist.note_type == "checklist"
    assert len(checklist.items) == 1
    item = checklist.items[0]
    assert isinstance(item, ChecklistItemDTO)
    assert item.id == ITEM_ID
    assert item.text == "Milch kaufen"
    assert item.is_checked is False
    assert item.position == 0


def test_create_note_title_only_omits_body_and_items() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return json_response(201, text_note_dict(title="Nur Titel", body=None))

    note = make_client(handler).create_note("text", title="Nur Titel")
    assert seen[0] == {"note_type": "text", "title": "Nur Titel"}
    assert "body" not in seen[0]
    assert "items" not in seen[0]
    assert note.body is None


def test_url_trailing_slash_and_id_percent_encoding() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.raw_path in (
            b"/api/v1/notes",
            b"/api/v1/notes/id%2Fwith%20space",
            b"/api/v1/notes/id%2Fwith%20space/items/item%2F1%202",
        )
        if request.url.raw_path == b"/api/v1/notes":
            return json_response(200, [])
        return json_response(200, text_note_dict())

    client = NotizappClient("http://backend.test/", transport=httpx.MockTransport(handler))
    assert client.list_notes() == []
    assert client.get_note("id/with space").id == NOTE_ID
    assert client.delete_note("id/with space") is None
    assert client.patch_item("id/with space", "item/1 2", is_checked=True).id == NOTE_ID


def test_connect_error_raises_backend_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(BackendUnavailableError) as exc_info:
        make_client(handler).list_notes()
    assert "connection refused" in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, httpx.ConnectError)


def test_timeout_error_raises_backend_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(BackendUnavailableError) as exc_info:
        make_client(handler).list_notes()
    assert "timed out" in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, httpx.ReadTimeout)


@pytest.mark.parametrize(
    ("response_kwargs", "expected_detail"),
    [
        ({"json": {"detail": "Service unavailable"}}, "Service unavailable"),
        ({"text": "upstream down"}, "upstream down"),
        ({}, "HTTP 503"),
    ],
)
def test_http_503_raises_backend_unavailable(
    response_kwargs: dict[str, Any], expected_detail: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, **response_kwargs)

    with pytest.raises(BackendUnavailableError) as exc_info:
        make_client(handler).list_notes()
    message = str(exc_info.value)
    assert "503" in message
    assert expected_detail in message


def test_http_404_raises_note_not_found() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(404, {"detail": "Notiz nicht gefunden"})

    client = make_client(handler)
    with pytest.raises(NoteNotFoundError, match="Notiz nicht gefunden"):
        client.get_note(NOTE_ID)
    with pytest.raises(NoteNotFoundError, match="Notiz nicht gefunden"):
        client.update_note(NOTE_ID, title="X")
    with pytest.raises(NoteNotFoundError, match="Notiz nicht gefunden"):
        client.delete_note(NOTE_ID)
    with pytest.raises(NoteNotFoundError, match="Notiz nicht gefunden"):
        client.patch_item(NOTE_ID, ITEM_ID, is_checked=True)


def test_http_422_and_400_raise_api_validation_error() -> None:
    def fastapi_list(request: httpx.Request) -> httpx.Response:
        return json_response(
            422,
            {
                "detail": [
                    {"loc": ["body", "title"], "msg": "Field required", "type": "missing"},
                    {
                        "loc": ["body", "items"],
                        "msg": "List should have at least 1 item",
                        "type": "too_short",
                    },
                ]
            },
        )

    with pytest.raises(ApiValidationError) as exc_info:
        make_client(fastapi_list).create_note("text", title="")
    assert exc_info.value.detail == "Field required; List should have at least 1 item"

    def string_422(request: httpx.Request) -> httpx.Response:
        return json_response(422, {"detail": "Titel darf nicht leer sein"})

    with pytest.raises(ApiValidationError) as exc_info:
        make_client(string_422).create_note("text", title="")
    assert exc_info.value.detail == "Titel darf nicht leer sein"

    def bad_request(request: httpx.Request) -> httpx.Response:
        return json_response(400, {"detail": "Ungueltige Anfrage"})

    with pytest.raises(ApiValidationError) as exc_info:
        make_client(bad_request).create_note("text", title="x")
    assert exc_info.value.detail == "Ungueltige Anfrage"


def test_unexpected_4xx_raises_backend_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(403, {"detail": "Forbidden"})

    with pytest.raises(BackendUnavailableError) as exc_info:
        make_client(handler).list_notes()
    message = str(exc_info.value)
    assert "403" in message
    assert "Forbidden" in message


def test_malformed_200_responses_raise_backend_unavailable() -> None:
    def invalid_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    with pytest.raises(BackendUnavailableError, match="invalid JSON"):
        make_client(invalid_json).get_note(NOTE_ID)
    with pytest.raises(BackendUnavailableError, match="invalid JSON"):
        make_client(invalid_json).list_notes()

    def non_object(request: httpx.Request) -> httpx.Response:
        return json_response(200, [])

    with pytest.raises(BackendUnavailableError):
        make_client(non_object).get_note(NOTE_ID)

    def non_list(request: httpx.Request) -> httpx.Response:
        return json_response(200, {"id": NOTE_ID})

    with pytest.raises(BackendUnavailableError):
        make_client(non_list).list_notes()

    def missing_keys(request: httpx.Request) -> httpx.Response:
        return json_response(200, {"id": NOTE_ID})

    with pytest.raises(BackendUnavailableError, match="malformed note payload"):
        make_client(missing_keys).get_note(NOTE_ID)

    def missing_keys_list(request: httpx.Request) -> httpx.Response:
        return json_response(200, [{"id": NOTE_ID}])

    with pytest.raises(BackendUnavailableError, match="malformed note payload"):
        make_client(missing_keys_list).list_notes()


def test_list_notes_passes_query_and_label_params_and_omits_blank() -> None:
    seen: list[dict[str, str]] = []
    raw_queries: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/notes"
        seen.append(dict(request.url.params))
        raw_queries.append(request.url.query)
        return json_response(200, [])

    client = make_client(handler)
    client.list_notes(q="milch", label="einkauf")
    client.list_notes(q="  käse  ", label="   ")
    client.list_notes(q="   ", label="  arbeit ")
    client.list_notes(q="", label="   ")
    client.list_notes()

    assert seen[0] == {"q": "milch", "label": "einkauf"}
    assert seen[1] == {"q": "käse"}
    assert seen[2] == {"label": "arbeit"}
    assert seen[3] == {}
    assert raw_queries[3] == b""
    assert seen[4] == {}
    assert raw_queries[4] == b""


def test_list_labels_returns_names_with_optional_q() -> None:
    seen: list[dict[str, str]] = []
    raw_queries: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/labels"
        seen.append(dict(request.url.params))
        raw_queries.append(request.url.query)
        # Exact backend shape: list[LabelResponse] with {"id": uuid, "name": str}.
        return json_response(
            200,
            [
                {"id": "11111111-1111-1111-1111-111111111111", "name": "arbeit"},
                {"id": "22222222-2222-2222-2222-222222222222", "name": "einkauf"},
            ],
        )

    client = make_client(handler)
    labels = client.list_labels()
    assert isinstance(labels, list)
    assert labels == ["arbeit", "einkauf"]
    assert seen[0] == {}
    assert raw_queries[0] == b""

    labels = client.list_labels(q="  ar ")
    assert labels == ["arbeit", "einkauf"]
    assert seen[1] == {"q": "ar"}

    labels = client.list_labels(q="   ")
    assert labels == ["arbeit", "einkauf"]
    assert seen[2] == {}
    assert raw_queries[2] == b""

    def plain_strings(request: httpx.Request) -> httpx.Response:
        return json_response(200, ["arbeit", "einkauf"])

    assert make_client(plain_strings).list_labels() == ["arbeit", "einkauf"]


def test_list_labels_maps_errors_and_malformed_payloads() -> None:
    for status_code in (500, 503):

        def server_error(request: httpx.Request, code: int = status_code) -> httpx.Response:
            return json_response(code, {"detail": "Server kaputt"})

        with pytest.raises(BackendUnavailableError):
            make_client(server_error).list_labels()

    def connect_error(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(BackendUnavailableError):
        make_client(connect_error).list_labels()

    def validation_error(request: httpx.Request) -> httpx.Response:
        return json_response(422, {"detail": "Ungueltiger Filter"})

    with pytest.raises(ApiValidationError) as exc_info:
        make_client(validation_error).list_labels()
    assert exc_info.value.detail == "Ungueltiger Filter"

    def invalid_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    with pytest.raises(BackendUnavailableError, match="invalid JSON"):
        make_client(invalid_json).list_labels()

    def non_list(request: httpx.Request) -> httpx.Response:
        return json_response(200, {"labels": ["arbeit"]})

    with pytest.raises(BackendUnavailableError, match="non-list labels payload"):
        make_client(non_list).list_labels()

    for malformed in ([123], [{"other": "x"}], [{"name": 123}]):

        def malformed_payload(request: httpx.Request, payload: Any = malformed) -> httpx.Response:
            return json_response(200, payload)

        with pytest.raises(BackendUnavailableError, match="malformed label entry"):
            make_client(malformed_payload).list_labels()


def test_create_note_includes_optional_color_and_labels() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/v1/notes"
        seen.append(json.loads(request.content))
        return json_response(201, text_note_dict(title="T", body="B"))

    client = make_client(handler)

    note = client.create_note(
        "text", title="T", body="B", color="yellow", labels=["arbeit", "einkauf"]
    )
    assert seen[0] == {
        "note_type": "text",
        "title": "T",
        "body": "B",
        "color": "yellow",
        "labels": ["arbeit", "einkauf"],
    }
    assert isinstance(note, NoteDTO)

    client.create_note("text", title="T", body="B", labels=[])
    assert seen[1]["labels"] == []
    assert "color" not in seen[1]

    client.create_note("text", title="T", body="B")
    assert "color" not in seen[2]
    assert "labels" not in seen[2]


def test_update_note_includes_optional_color_and_labels() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "PATCH"
        assert request.url.path == f"/api/v1/notes/{NOTE_ID}"
        seen.append(json.loads(request.content))
        return json_response(200, text_note_dict())

    client = make_client(handler)

    client.update_note(NOTE_ID, color="blue", labels=["privat"])
    assert seen[0] == {"color": "blue", "labels": ["privat"]}

    client.update_note(NOTE_ID, labels=[])
    assert seen[1] == {"labels": []}

    client.update_note(NOTE_ID, color="default")
    assert seen[2] == {"color": "default"}

    client.update_note(NOTE_ID, title="Only")
    assert seen[3] == {"title": "Only"}
    assert "color" not in seen[3]
    assert "labels" not in seen[3]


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
