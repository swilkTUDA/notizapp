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


def test_openapi_notes_list_declares_q_and_label_query_params(app: FastAPI) -> None:
    params = app.openapi()["paths"]["/api/v1/notes"]["get"]["parameters"]
    by_name = {param["name"]: param for param in params}
    for name in ("q", "label"):
        assert name in by_name
        assert by_name[name]["in"] == "query"
        assert by_name[name]["required"] is False


def test_list_notes_search_q_matches_title_body_checklist_and_label_without_duplicates(
    client: TestClient,
) -> None:
    title_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Quartalsbericht",
            "body": "Zahlen",
            "labels": ["Finanzen"],
        },
    )
    body_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Notiz",
            "body": "Enthaelt das Geheimwort Projektplan",
            "labels": ["Allgemein"],
        },
    )
    checklist_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.CHECKLIST.value,
            "title": "Besorgungen",
            "items": [{"text": "Hafermilch kaufen"}, {"text": "Brot"}],
            "labels": ["Privat"],
        },
    )
    label_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Ideen",
            "body": "Entwurf",
            "labels": ["Forschung"],
        },
    )
    multi_match_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.CHECKLIST.value,
            "title": "Alpha Plan",
            "items": [{"text": "Alpha eins"}, {"text": "Alpha zwei"}],
            "labels": ["AlphaTeam"],
        },
    )
    title_note_id = title_note.json()["id"]
    body_note_id = body_note.json()["id"]
    checklist_note_id = checklist_note.json()["id"]
    label_note_id = label_note.json()["id"]
    multi_match_note_id = multi_match_note.json()["id"]

    for params, expected_ids in (
        ({"q": "quartals"}, [title_note_id]),
        ({"q": "PROJEKTPLAN"}, [body_note_id]),
        ({"q": "hafermilch"}, [checklist_note_id]),
        ({"q": "forschung"}, [label_note_id]),
        ({"q": "alpha"}, [multi_match_note_id]),
        ({"q": "nichtvorhandenxyz"}, []),
    ):
        response = client.get("/api/v1/notes", params=params)
        assert response.status_code == 200, params
        assert [note["id"] for note in response.json()] == expected_ids, params


def test_list_notes_filter_by_label_exact_case_insensitive(client: TestClient) -> None:
    work_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Standup",
            "body": "Agenda",
            "labels": ["Arbeit"],
        },
    )
    workplace_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Buero",
            "body": "Tisch",
            "labels": ["Arbeitsplatz"],
        },
    )
    unlabeled_note = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Ohne Label", "body": "Freitext"},
    )
    work_note_id = work_note.json()["id"]
    workplace_note_id = workplace_note.json()["id"]
    unlabeled_note_id = unlabeled_note.json()["id"]
    assert workplace_note_id != work_note_id
    assert unlabeled_note_id != work_note_id

    for label_value in ("arbeit", "ARBEIT"):
        response = client.get("/api/v1/notes", params={"label": label_value})
        assert response.status_code == 200
        assert [note["id"] for note in response.json()] == [work_note_id]

    unknown = client.get("/api/v1/notes", params={"label": "unbekannt"})
    assert unknown.status_code == 200
    assert unknown.json() == []


def test_list_notes_combines_q_and_label_with_and(client: TestClient) -> None:
    both_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Budget 2026",
            "body": "Planung",
            "labels": ["Arbeit"],
        },
    )
    q_only_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Budget Urlaub",
            "body": "Flug",
            "labels": ["Privat"],
        },
    )
    label_only_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Retro",
            "body": "Notizen",
            "labels": ["Arbeit"],
        },
    )
    assert label_only_note.status_code == 201
    both_note_id = both_note.json()["id"]
    q_only_note_id = q_only_note.json()["id"]

    for params, expected_ids in (
        ({"q": "budget", "label": "arbeit"}, [both_note_id]),
        ({"q": "budget", "label": "privat"}, [q_only_note_id]),
        ({"q": "retro", "label": "privat"}, []),
    ):
        response = client.get("/api/v1/notes", params=params)
        assert response.status_code == 200, params
        assert [note["id"] for note in response.json()] == expected_ids, params


def test_list_notes_blank_query_params_return_all_in_updated_at_desc_order(
    client: TestClient,
) -> None:
    first = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Erste"},
    )
    second = client.post(
        "/api/v1/notes",
        json={"note_type": NoteType.TEXT.value, "title": "Zweite"},
    )
    first_id = first.json()["id"]
    second_id = second.json()["id"]

    updated = client.patch(f"/api/v1/notes/{first_id}", json={"title": "Erste aktualisiert"})
    assert updated.status_code == 200

    for response in (
        client.get("/api/v1/notes?q=&label="),
        client.get("/api/v1/notes", params={"q": "   ", "label": "  "}),
        client.get("/api/v1/notes", params={"q": ""}),
        client.get("/api/v1/notes", params={"label": ""}),
    ):
        assert response.status_code == 200
        assert [note["id"] for note in response.json()] == [first_id, second_id]


def test_list_notes_search_q_treats_percent_and_underscore_literally(
    client: TestClient,
) -> None:
    percent_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Rabatt 100% heute",
            "body": "Aktion",
        },
    )
    no_percent_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "Rabatt 1000 heute",
            "body": "Aktion",
        },
    )
    underscore_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "snake_case_title",
            "body": "Code",
        },
    )
    no_underscore_note = client.post(
        "/api/v1/notes",
        json={
            "note_type": NoteType.TEXT.value,
            "title": "snakeXcaseXtitle",
            "body": "Code",
        },
    )
    percent_note_id = percent_note.json()["id"]
    no_percent_note_id = no_percent_note.json()["id"]
    underscore_note_id = underscore_note.json()["id"]
    no_underscore_note_id = no_underscore_note.json()["id"]
    assert no_percent_note_id != percent_note_id
    assert no_underscore_note_id != underscore_note_id

    for q_value, expected_ids in (
        ("100%", [percent_note_id]),
        ("snake_case", [underscore_note_id]),
    ):
        response = client.get("/api/v1/notes", params={"q": q_value})
        assert response.status_code == 200
        assert [note["id"] for note in response.json()] == expected_ids
