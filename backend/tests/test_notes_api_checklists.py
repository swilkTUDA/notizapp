"""HTTP endpoint tests for checklist sync and item-level PATCH (ADR-0002 contract)."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from notizapp_backend.models.note import NoteType
from notizapp_backend.services import note_service as note_service_module

T0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def _create_checklist(
    client: TestClient, title: str, items: list[dict[str, Any]]
) -> dict[str, Any]:
    response = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.CHECKLIST.value, "title": title, "items": items},
    )
    assert response.status_code == HTTPStatus.CREATED
    created: dict[str, Any] = response.json()
    return created


def _create_text_note(client: TestClient, title: str, body: str) -> dict[str, Any]:
    response = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": title, "body": body},
    )
    assert response.status_code == HTTPStatus.CREATED
    note: dict[str, Any] = response.json()
    return note


def _item_ids(items: list[dict[str, Any]]) -> set[str]:
    return {item["id"] for item in items}


def test_create_checklist_and_patch_sync_persists_order_and_state(
    client: TestClient,
) -> None:
    created = _create_checklist(
        client,
        "Einkaufsliste",
        [
            {"text": "Milch", "is_checked": False},
            {"text": "Brot", "is_checked": False},
            {"text": "Eier", "is_checked": True},
        ],
    )
    assert created["note_type"] == NoteType.CHECKLIST.value
    assert created["body"] is None
    assert [item["position"] for item in created["items"]] == [0, 1, 2]
    assert [item["text"] for item in created["items"]] == ["Milch", "Brot", "Eier"]
    assert [item["is_checked"] for item in created["items"]] == [False, False, True]
    milk_id, bread_id, eggs_id = (item["id"] for item in created["items"])

    patched = client.patch(
        f"/api/v1/notes/{created['id']}",
        json={
            "items": [
                {"id": eggs_id, "text": "Eier", "is_checked": False},
                {"id": milk_id, "text": "Hafermilch", "is_checked": True},
                {"text": "Kaffee", "is_checked": False},
            ]
        },
    )
    assert patched.status_code == HTTPStatus.OK
    items = patched.json()["items"]
    assert len(items) == 3
    assert [item["position"] for item in items] == [0, 1, 2]
    assert items[0]["id"] == eggs_id
    assert items[0]["text"] == "Eier"
    assert items[0]["is_checked"] is False
    assert items[1]["id"] == milk_id
    assert items[1]["text"] == "Hafermilch"
    assert items[1]["is_checked"] is True
    coffee_id = items[2]["id"]
    assert coffee_id and coffee_id not in {milk_id, bread_id, eggs_id}
    assert items[2]["text"] == "Kaffee"
    assert items[2]["is_checked"] is False
    assert bread_id not in _item_ids(items)

    fetched = client.get(f"/api/v1/notes/{created['id']}")
    assert fetched.status_code == HTTPStatus.OK
    assert fetched.json()["items"] == items


def test_patch_checklist_rejects_cross_note_item_id_with_422(client: TestClient) -> None:
    note_a = _create_checklist(client, "Liste A", [{"text": "A1", "is_checked": False}])
    note_b = _create_checklist(client, "Liste B", [{"text": "B1", "is_checked": False}])
    a1_id = note_a["items"][0]["id"]
    b1_id = note_b["items"][0]["id"]

    response = client.patch(
        f"/api/v1/notes/{note_a['id']}",
        json={
            "items": [
                {"id": a1_id, "text": "A1 bearbeitet", "is_checked": True},
                {"id": b1_id, "text": "Gestohlen", "is_checked": False},
            ]
        },
    )
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    fetched_a = client.get(f"/api/v1/notes/{note_a['id']}")
    assert fetched_a.status_code == HTTPStatus.OK
    assert fetched_a.json()["items"] == note_a["items"]

    fetched_b = client.get(f"/api/v1/notes/{note_b['id']}")
    assert fetched_b.status_code == HTTPStatus.OK
    assert fetched_b.json()["items"] == note_b["items"]


def test_patch_text_note_rejects_items_with_422(client: TestClient) -> None:
    note = _create_text_note(client, "Notizen", "Einfacher Text")

    response = client.patch(
        f"/api/v1/notes/{note['id']}",
        json={"items": [{"text": "Aufgabe", "is_checked": False}]},
    )
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    fetched = client.get(f"/api/v1/notes/{note['id']}")
    assert fetched.status_code == HTTPStatus.OK
    assert fetched.json()["body"] == "Einfacher Text"
    assert fetched.json()["items"] == []


def test_patch_checklist_note_rejects_body_with_422(client: TestClient) -> None:
    checklist = _create_checklist(client, "Checkliste", [{"text": "Punkt 1", "is_checked": False}])

    response = client.patch(f"/api/v1/notes/{checklist['id']}", json={"body": "Nicht erlaubt"})
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    fetched = client.get(f"/api/v1/notes/{checklist['id']}")
    assert fetched.status_code == HTTPStatus.OK
    assert fetched.json()["body"] is None
    assert fetched.json()["items"] == checklist["items"]


def test_patch_item_toggles_is_checked_and_bumps_updated_at(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(note_service_module, "utc_now", lambda: T0)
    checklist = _create_checklist(
        client,
        "Liste",
        [{"text": "Erster", "is_checked": False}, {"text": "Zweiter", "is_checked": False}],
    )
    note_id = checklist["id"]
    first_id, second_id = (item["id"] for item in checklist["items"])
    before_updated_at = datetime.fromisoformat(checklist["updated_at"])

    monkeypatch.setattr(note_service_module, "utc_now", lambda: T0 + timedelta(minutes=5))
    patched = client.patch(f"/api/v1/notes/{note_id}/items/{first_id}", json={"is_checked": True})
    assert patched.status_code == HTTPStatus.OK
    patched_items = {item["id"]: item for item in patched.json()["items"]}
    assert patched_items[first_id]["is_checked"] is True
    assert patched_items[second_id]["is_checked"] is False
    after_updated_at = datetime.fromisoformat(patched.json()["updated_at"])
    assert after_updated_at > before_updated_at

    fetched = client.get(f"/api/v1/notes/{note_id}")
    assert fetched.status_code == HTTPStatus.OK
    fetched_items = {item["id"]: item for item in fetched.json()["items"]}
    assert fetched_items[first_id]["is_checked"] is True
    assert fetched.json()["updated_at"] == patched.json()["updated_at"]

    monkeypatch.setattr(note_service_module, "utc_now", lambda: T0 + timedelta(minutes=10))
    toggled_back = client.patch(
        f"/api/v1/notes/{note_id}/items/{first_id}", json={"is_checked": False}
    )
    assert toggled_back.status_code == HTTPStatus.OK
    assert {item["id"]: item for item in toggled_back.json()["items"]}[first_id][
        "is_checked"
    ] is False

    fetched_again = client.get(f"/api/v1/notes/{note_id}")
    assert fetched_again.status_code == HTTPStatus.OK
    assert {item["id"]: item for item in fetched_again.json()["items"]}[first_id][
        "is_checked"
    ] is False


def test_patch_item_updates_text_and_position_and_persists(client: TestClient) -> None:
    checklist = _create_checklist(
        client,
        "Liste",
        [
            {"text": "Erster", "is_checked": False},
            {"text": "Zweiter", "is_checked": False},
            {"text": "Dritter", "is_checked": False},
        ],
    )
    note_id = checklist["id"]
    first_id, second_id, third_id = (item["id"] for item in checklist["items"])

    patched = client.patch(
        f"/api/v1/notes/{note_id}/items/{third_id}",
        json={"text": "Dritter aktualisiert", "position": 0},
    )
    assert patched.status_code == HTTPStatus.OK
    items = patched.json()["items"]
    assert [item["id"] for item in items] == [third_id, first_id, second_id]
    assert [item["position"] for item in items] == [0, 1, 2]
    assert items[0]["text"] == "Dritter aktualisiert"

    fetched = client.get(f"/api/v1/notes/{note_id}")
    assert fetched.status_code == HTTPStatus.OK
    fetched_items = fetched.json()["items"]
    assert [item["id"] for item in fetched_items] == [third_id, first_id, second_id]
    assert [item["position"] for item in fetched_items] == [0, 1, 2]
    assert fetched_items[0]["text"] == "Dritter aktualisiert"


def test_patch_item_returns_404_for_unknown_ids(client: TestClient) -> None:
    note_a = _create_checklist(client, "Liste A", [{"text": "A1", "is_checked": False}])
    note_b = _create_checklist(client, "Liste B", [{"text": "B1", "is_checked": False}])
    item_a_id = note_a["items"][0]["id"]
    item_b_id = note_b["items"][0]["id"]

    unknown_note = client.patch(
        f"/api/v1/notes/{uuid4()}/items/{item_a_id}", json={"is_checked": True}
    )
    assert unknown_note.status_code == HTTPStatus.NOT_FOUND

    unknown_item = client.patch(
        f"/api/v1/notes/{note_a['id']}/items/{uuid4()}", json={"is_checked": True}
    )
    assert unknown_item.status_code == HTTPStatus.NOT_FOUND

    cross_note = client.patch(
        f"/api/v1/notes/{note_a['id']}/items/{item_b_id}", json={"is_checked": True}
    )
    assert cross_note.status_code == HTTPStatus.NOT_FOUND

    fetched_b = client.get(f"/api/v1/notes/{note_b['id']}")
    assert fetched_b.status_code == HTTPStatus.OK
    assert fetched_b.json()["items"] == note_b["items"]
