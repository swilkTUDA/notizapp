"""HTTP API tests for /api/v1/notes CRUD, ordering, 404 handling, and empty-note validation."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from itertools import count
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from notizapp_backend.models.note import NoteColor
from notizapp_backend.services import note_service as note_service_module

EXPECTED_NOTE_KEYS = {
    "id",
    "note_type",
    "title",
    "body",
    "items",
    "created_at",
    "updated_at",
    "color",
    "labels",
}

NON_DEFAULT_COLORS = [c.value for c in NoteColor if c.value != "default"]


def _install_advancing_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Patch the service clock so every write gets a strictly later UTC timestamp."""
    base = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    ticks = count()

    def fake_utc_now() -> datetime:
        return base + timedelta(seconds=next(ticks))

    monkeypatch.setattr(note_service_module, "utc_now", fake_utc_now)


def test_create_and_get_text_note(client: TestClient) -> None:
    response = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Einkauf", "body": "Milch und Brot"},
    )
    assert response.status_code == HTTPStatus.CREATED

    created = response.json()
    assert set(created.keys()) == EXPECTED_NOTE_KEYS
    assert UUID(created["id"])
    assert created["note_type"] == "text"
    assert created["title"] == "Einkauf"
    assert created["body"] == "Milch und Brot"
    assert created["items"] == []
    datetime.fromisoformat(created["created_at"])
    datetime.fromisoformat(created["updated_at"])

    get_response = client.get(f"/api/v1/notes/{created['id']}")
    assert get_response.status_code == HTTPStatus.OK
    assert get_response.json() == created


def test_list_notes_orders_by_updated_at_desc_and_patch_bumps_order(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty = client.get("/api/v1/notes")
    assert empty.status_code == HTTPStatus.OK
    assert empty.json() == []

    _install_advancing_clock(monkeypatch)

    first_response = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Erste", "body": "Inhalt 1"},
    )
    assert first_response.status_code == HTTPStatus.CREATED
    first = first_response.json()

    second_response = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Zweite", "body": "Inhalt 2"},
    )
    assert second_response.status_code == HTTPStatus.CREATED
    second = second_response.json()

    listing = client.get("/api/v1/notes")
    assert listing.status_code == HTTPStatus.OK
    assert [note["id"] for note in listing.json()] == [second["id"], first["id"]]

    patched = client.patch(f"/api/v1/notes/{first['id']}", json={"body": "Aktualisiert"})
    assert patched.status_code == HTTPStatus.OK
    assert patched.json()["title"] == "Erste"
    assert patched.json()["body"] == "Aktualisiert"
    assert datetime.fromisoformat(patched.json()["updated_at"]) > datetime.fromisoformat(
        second["updated_at"]
    )

    reordered = client.get("/api/v1/notes")
    assert reordered.status_code == HTTPStatus.OK
    assert [note["id"] for note in reordered.json()] == [first["id"], second["id"]]


def test_delete_note_removes_note_and_subsequent_get_returns_404(client: TestClient) -> None:
    created = client.post("/api/v1/notes", json={"note_type": "text", "title": "Weg damit"})
    assert created.status_code == HTTPStatus.CREATED
    note_id = created.json()["id"]

    delete_response = client.delete(f"/api/v1/notes/{note_id}")
    assert delete_response.status_code == HTTPStatus.NO_CONTENT
    assert delete_response.content == b""

    get_response = client.get(f"/api/v1/notes/{note_id}")
    assert get_response.status_code == HTTPStatus.NOT_FOUND
    assert "detail" in get_response.json()

    list_response = client.get("/api/v1/notes")
    assert list_response.status_code == HTTPStatus.OK
    assert note_id not in [note["id"] for note in list_response.json()]

    repeat_delete = client.delete(f"/api/v1/notes/{note_id}")
    assert repeat_delete.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.parametrize(
    "payload",
    [
        {"note_type": "text", "title": "", "body": ""},
        {"note_type": "text", "title": "   ", "body": "\t\n "},
    ],
)
def test_create_empty_text_note_returns_422(client: TestClient, payload: dict[str, object]) -> None:
    response = client.post("/api/v1/notes", json=payload)
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    listing = client.get("/api/v1/notes")
    assert listing.status_code == HTTPStatus.OK
    assert listing.json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {"note_type": "checklist", "title": "", "items": []},
        {"note_type": "checklist", "title": "   ", "items": []},
    ],
)
def test_create_empty_checklist_returns_422(client: TestClient, payload: dict[str, object]) -> None:
    response = client.post("/api/v1/notes", json=payload)
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    listing = client.get("/api/v1/notes")
    assert listing.status_code == HTTPStatus.OK
    assert listing.json() == []


def test_patch_clearing_text_note_title_and_body_returns_422(client: TestClient) -> None:
    # Subcase A: explicit clearing of title and body.
    created = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Titel", "body": "Text"},
    )
    assert created.status_code == HTTPStatus.CREATED
    note_id = created.json()["id"]

    cleared = client.patch(f"/api/v1/notes/{note_id}", json={"title": "", "body": ""})
    assert cleared.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    unchanged = client.get(f"/api/v1/notes/{note_id}")
    assert unchanged.status_code == HTTPStatus.OK
    assert unchanged.json()["title"] == "Titel"
    assert unchanged.json()["body"] == "Text"

    # Subcase B: merged state becomes empty when only the title is cleared.
    merged = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Nur Titel", "body": ""},
    )
    assert merged.status_code == HTTPStatus.CREATED
    merged_id = merged.json()["id"]

    whitespace_title = client.patch(f"/api/v1/notes/{merged_id}", json={"title": "   "})
    assert whitespace_title.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    still_there = client.get(f"/api/v1/notes/{merged_id}")
    assert still_there.status_code == HTTPStatus.OK
    assert still_there.json()["title"] == "Nur Titel"


def test_patch_clearing_checklist_note_returns_422(client: TestClient) -> None:
    # Subcase A: explicit clearing of title and items.
    created = client.post(
        "/api/v1/notes",
        json={
            "note_type": "checklist",
            "title": "Aufgaben",
            "items": [{"text": "Erster Punkt", "is_checked": False}],
        },
    )
    assert created.status_code == HTTPStatus.CREATED
    note_id = created.json()["id"]

    cleared = client.patch(f"/api/v1/notes/{note_id}", json={"title": "", "items": []})
    assert cleared.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    unchanged = client.get(f"/api/v1/notes/{note_id}")
    assert unchanged.status_code == HTTPStatus.OK
    assert unchanged.json()["title"] == "Aufgaben"
    assert [item["text"] for item in unchanged.json()["items"]] == ["Erster Punkt"]

    # Subcase B: merged state becomes empty when only the items are cleared.
    merged = client.post(
        "/api/v1/notes",
        json={
            "note_type": "checklist",
            "title": "",
            "items": [{"text": "Einziger Punkt"}],
        },
    )
    assert merged.status_code == HTTPStatus.CREATED
    merged_id = merged.json()["id"]

    items_cleared = client.patch(f"/api/v1/notes/{merged_id}", json={"items": []})
    assert items_cleared.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    merged_unchanged = client.get(f"/api/v1/notes/{merged_id}")
    assert merged_unchanged.status_code == HTTPStatus.OK
    assert merged_unchanged.json()["title"] == ""
    assert [item["text"] for item in merged_unchanged.json()["items"]] == ["Einziger Punkt"]


def test_unknown_note_id_returns_404(client: TestClient) -> None:
    missing_id = uuid4()

    missing_get = client.get(f"/api/v1/notes/{missing_id}")
    assert missing_get.status_code == HTTPStatus.NOT_FOUND
    assert "detail" in missing_get.json()

    missing_patch = client.patch(f"/api/v1/notes/{missing_id}", json={"title": "Unbekannt"})
    assert missing_patch.status_code == HTTPStatus.NOT_FOUND
    assert "detail" in missing_patch.json()

    missing_delete = client.delete(f"/api/v1/notes/{missing_id}")
    assert missing_delete.status_code == HTTPStatus.NOT_FOUND
    assert "detail" in missing_delete.json()


def test_create_note_without_color_defaults_to_default(client: TestClient) -> None:
    response = client.post("/api/v1/notes", json={"note_type": "text", "title": "Ohne Farbe"})
    assert response.status_code == HTTPStatus.CREATED
    assert response.json()["color"] == "default"

    get_response = client.get(f"/api/v1/notes/{response.json()['id']}")
    assert get_response.status_code == HTTPStatus.OK
    assert get_response.json()["color"] == "default"


def test_create_note_with_explicit_color_persists(client: TestClient) -> None:
    color = NON_DEFAULT_COLORS[0]
    response = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Bunt", "color": color},
    )
    assert response.status_code == HTTPStatus.CREATED
    assert response.json()["color"] == color

    note_id = response.json()["id"]
    get_response = client.get(f"/api/v1/notes/{note_id}")
    assert get_response.status_code == HTTPStatus.OK
    assert get_response.json()["color"] == color

    listing = client.get("/api/v1/notes")
    assert listing.status_code == HTTPStatus.OK
    assert [note["id"] for note in listing.json()] == [note_id]
    assert listing.json()[0]["color"] == color


def test_create_checklist_note_with_explicit_color_persists(client: TestClient) -> None:
    response = client.post(
        "/api/v1/notes",
        json={
            "note_type": "checklist",
            "title": "Liste",
            "items": [{"text": "Milch"}],
            "color": NON_DEFAULT_COLORS[0],
        },
    )
    assert response.status_code == HTTPStatus.CREATED
    assert response.json()["color"] == NON_DEFAULT_COLORS[0]

    get_response = client.get(f"/api/v1/notes/{response.json()['id']}")
    assert get_response.status_code == HTTPStatus.OK
    assert get_response.json()["color"] == NON_DEFAULT_COLORS[0]


def test_patch_note_updates_color(client: TestClient) -> None:
    start = NON_DEFAULT_COLORS[0]
    target = NON_DEFAULT_COLORS[-1] if NON_DEFAULT_COLORS[-1] != start else "default"

    created = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Farbe", "color": start},
    )
    assert created.status_code == HTTPStatus.CREATED
    note_id = created.json()["id"]

    patched = client.patch(f"/api/v1/notes/{note_id}", json={"color": target})
    assert patched.status_code == HTTPStatus.OK
    assert patched.json()["color"] == target
    assert patched.json()["title"] == "Farbe"

    get_response = client.get(f"/api/v1/notes/{note_id}")
    assert get_response.status_code == HTTPStatus.OK
    assert get_response.json()["color"] == target


def test_patch_note_without_color_preserves_color(client: TestClient) -> None:
    color = NON_DEFAULT_COLORS[0]
    created = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Erhaltung", "body": "Alt", "color": color},
    )
    assert created.status_code == HTTPStatus.CREATED
    note_id = created.json()["id"]

    patched = client.patch(f"/api/v1/notes/{note_id}", json={"body": "Neu"})
    assert patched.status_code == HTTPStatus.OK
    assert patched.json()["color"] == color
    assert patched.json()["body"] == "Neu"

    get_response = client.get(f"/api/v1/notes/{note_id}")
    assert get_response.status_code == HTTPStatus.OK
    assert get_response.json()["color"] == color


def test_create_note_with_invalid_color_returns_422(client: TestClient) -> None:
    response = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "X", "color": "invalid"},
    )
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    listing = client.get("/api/v1/notes")
    assert listing.status_code == HTTPStatus.OK
    assert listing.json() == []


def test_patch_note_with_invalid_color_returns_422(client: TestClient) -> None:
    color = NON_DEFAULT_COLORS[0]
    created = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Ungültig", "color": color},
    )
    assert created.status_code == HTTPStatus.CREATED
    note_id = created.json()["id"]

    patched = client.patch(f"/api/v1/notes/{note_id}", json={"color": "invalid"})
    assert patched.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    get_response = client.get(f"/api/v1/notes/{note_id}")
    assert get_response.status_code == HTTPStatus.OK
    assert get_response.json()["color"] == color
