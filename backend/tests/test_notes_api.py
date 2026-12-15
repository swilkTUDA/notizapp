"""HTTP endpoint tests for the /api/v1/notes router (ADR-0002 contract)."""

from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from notizapp_backend.models.note import NoteType


def test_openapi_registers_notes_routes(app: FastAPI) -> None:
    paths = app.openapi()["paths"]
    assert "/api/v1/notes" in paths
    assert {"get", "post"} <= set(paths["/api/v1/notes"])
    assert "/api/v1/notes/{note_id}" in paths
    assert {"get", "patch", "delete"} <= set(paths["/api/v1/notes/{note_id}"])
    assert "/api/v1/notes/{note_id}/items/{item_id}" in paths
    assert "patch" in paths["/api/v1/notes/{note_id}/items/{item_id}"]


def test_list_notes_empty_and_populated(client: TestClient) -> None:
    response = client.get("/api/v1/notes")
    assert response.status_code == 200
    assert response.json() == []

    created = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Erste Notiz", "body": "Inhalt"},
    )
    assert created.status_code == 201

    response = client.get("/api/v1/notes")
    assert response.status_code == 200
    notes = response.json()
    assert len(notes) == 1
    assert notes[0]["title"] == "Erste Notiz"


def test_create_text_and_checklist_notes(client: TestClient) -> None:
    text_response = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Text", "body": "Body"},
    )
    assert text_response.status_code == 201
    text_note = text_response.json()
    assert UUID(text_note["id"])
    assert text_note["note_type"] == NoteType.TEXT.value
    assert text_note["title"] == "Text"
    assert text_note["body"] == "Body"
    assert text_note["items"] == []
    assert text_note["created_at"]
    assert text_note["updated_at"]

    checklist_response = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.CHECKLIST.value,
            "title": "Einkaufsliste",
            "items": [
                {"text": "Milch", "is_checked": False},
                {"text": "Brot", "is_checked": True},
            ],
        },
    )
    assert checklist_response.status_code == 201
    checklist_note = checklist_response.json()
    assert checklist_note["note_type"] == NoteType.CHECKLIST.value
    assert checklist_note["title"] == "Einkaufsliste"
    assert checklist_note["body"] is None
    assert [item["text"] for item in checklist_note["items"]] == ["Milch", "Brot"]
    assert [item["position"] for item in checklist_note["items"]] == [0, 1]
    assert [item["is_checked"] for item in checklist_note["items"]] == [False, True]


def test_create_note_validation_error_returns_422(client: TestClient) -> None:
    text_with_items = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Falsch",
            "items": [{"text": "Sollte nicht erlaubt sein"}],
        },
    )
    assert text_with_items.status_code == 422

    checklist_with_body = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.CHECKLIST.value,
            "title": "Falsch",
            "body": "Checklisten haben keinen Fließtext.",
        },
    )
    assert checklist_with_body.status_code == 422

    empty_text = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "", "body": ""},
    )
    assert empty_text.status_code == 422


def test_get_note_found_and_not_found(client: TestClient) -> None:
    created = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Hallo"},
    )
    note_id = created.json()["id"]

    response = client.get(f"/api/v1/notes/{note_id}")
    assert response.status_code == 200
    assert response.json()["title"] == "Hallo"

    missing = client.get(f"/api/v1/notes/{uuid4()}")
    assert missing.status_code == 404


def test_update_note_success_not_found_and_validation_error(client: TestClient) -> None:
    created = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Alt", "body": "Alter Text"},
    )
    note_id = created.json()["id"]

    updated = client.patch(f"/api/v1/notes/{note_id}", json={"title": "Neu", "body": "Neu"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "Neu"
    assert updated.json()["body"] == "Neu"

    missing = client.patch(f"/api/v1/notes/{uuid4()}", json={"title": "Ghost"})
    assert missing.status_code == 404

    items_on_text = client.patch(f"/api/v1/notes/{note_id}", json={"items": [{"text": "X"}]})
    assert items_on_text.status_code == 422

    emptied = client.patch(f"/api/v1/notes/{note_id}", json={"title": "", "body": ""})
    assert emptied.status_code == 422

    checklist = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.CHECKLIST.value,
            "title": "Liste",
            "items": [{"text": "Erster Punkt"}],
        },
    )
    checklist_id = checklist.json()["id"]
    updated_items = client.patch(
        f"/api/v1/notes/{checklist_id}",
        json={"items": [{"text": "Erster Punkt", "is_checked": True}, {"text": "Zweiter"}]},
    )
    assert updated_items.status_code == 200
    assert len(updated_items.json()["items"]) == 2

    body_on_checklist = client.patch(
        f"/api/v1/notes/{checklist_id}", json={"body": "Nicht erlaubt"}
    )
    assert body_on_checklist.status_code == 422


def test_delete_note_returns_204_and_removes_note(client: TestClient) -> None:
    created = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Weg damit"},
    )
    note_id = created.json()["id"]

    deleted = client.delete(f"/api/v1/notes/{note_id}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    gone = client.get(f"/api/v1/notes/{note_id}")
    assert gone.status_code == 404

    missing = client.delete(f"/api/v1/notes/{uuid4()}")
    assert missing.status_code == 404


def test_patch_checklist_item_success_not_found_and_validation_error(
    client: TestClient,
) -> None:
    created = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.CHECKLIST.value,
            "title": "Liste",
            "items": [{"text": "Punkt eins"}, {"text": "Punkt zwei"}],
        },
    )
    note_id = created.json()["id"]
    items = created.json()["items"]
    first_item_id = items[0]["id"]

    toggled = client.patch(
        f"/api/v1/notes/{note_id}/items/{first_item_id}",
        json={"is_checked": True},
    )
    assert toggled.status_code == 200
    toggled_items = {item["id"]: item for item in toggled.json()["items"]}
    assert toggled_items[first_item_id]["is_checked"] is True
    assert toggled_items[first_item_id]["text"] == "Punkt eins"

    renamed = client.patch(
        f"/api/v1/notes/{note_id}/items/{first_item_id}",
        json={"text": "Umbenannt"},
    )
    assert renamed.status_code == 200
    renamed_items = {item["id"]: item for item in renamed.json()["items"]}
    assert renamed_items[first_item_id]["text"] == "Umbenannt"

    unknown_note = client.patch(
        f"/api/v1/notes/{uuid4()}/items/{first_item_id}",
        json={"is_checked": True},
    )
    assert unknown_note.status_code == 404

    unknown_item = client.patch(
        f"/api/v1/notes/{note_id}/items/{uuid4()}",
        json={"is_checked": True},
    )
    assert unknown_item.status_code == 404

    text_note = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Keine Liste"},
    )
    text_note_id = text_note.json()["id"]
    invalid = client.patch(
        f"/api/v1/notes/{text_note_id}/items/{first_item_id}",
        json={"is_checked": True},
    )
    assert invalid.status_code == 422
