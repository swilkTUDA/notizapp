"""HTTP API tests for note label creation and the /api/v1/labels endpoint."""

from http import HTTPStatus
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from notizapp_backend.models.note import NoteColor

NON_DEFAULT_COLOR = NoteColor.YELLOW.value


def _create_note(client: TestClient, payload: dict[str, object]) -> dict[str, object]:
    """POST a note payload and assert HTTP 201, returning the response body."""
    response = client.post("/api/v1/notes", json=payload)
    assert response.status_code == HTTPStatus.CREATED, response.text
    body: dict[str, object] = response.json()
    return body


def _label_names(client: TestClient, params: dict[str, str] | None = None) -> list[str]:
    """GET /api/v1/labels and return the sorted label names from the response."""
    response = client.get("/api/v1/labels", params=params)
    assert response.status_code == HTTPStatus.OK, response.text
    items: list[dict[str, object]] = response.json()
    return [str(item["name"]) for item in items]


def test_list_labels_empty(client: TestClient) -> None:
    response = client.get("/api/v1/labels")
    assert response.status_code == HTTPStatus.OK
    assert response.json() == []


def test_create_note_with_zero_and_five_labels_sorted(client: TestClient) -> None:
    no_labels = _create_note(client, {"note_type": "text", "title": "No labels"})
    assert no_labels["labels"] == []

    empty_list = _create_note(client, {"note_type": "text", "title": "Empty labels", "labels": []})
    assert empty_list["labels"] == []

    expected = ["Alpha", "beta", "charlie", "delta", "echo"]
    five = _create_note(
        client,
        {
            "note_type": "text",
            "title": "Five labels",
            "labels": ["delta", "Alpha", "charlie", "beta", "echo"],
        },
    )
    assert five["labels"] == expected

    fetched = client.get(f"/api/v1/notes/{five['id']}")
    assert fetched.status_code == HTTPStatus.OK
    assert fetched.json()["labels"] == expected

    listed = client.get("/api/v1/notes")
    assert listed.status_code == HTTPStatus.OK
    notes_body: list[dict[str, object]] = listed.json()
    by_id = {note["id"]: note for note in notes_body}
    assert by_id[five["id"]]["labels"] == expected


def test_create_note_deduplicates_labels_case_insensitively_and_reuses_existing(
    client: TestClient,
) -> None:
    first = _create_note(
        client,
        {"note_type": "text", "title": "First", "labels": ["  Work  ", "work", "WORK", "Home"]},
    )
    assert first["labels"] == ["Home", "Work"]

    second = _create_note(
        client, {"note_type": "text", "title": "Second", "labels": ["work", "Personal"]}
    )
    assert second["labels"] == ["Personal", "Work"]

    response = client.get("/api/v1/labels")
    assert response.status_code == HTTPStatus.OK
    items: list[dict[str, object]] = response.json()
    assert [item["name"] for item in items] == ["Home", "Personal", "Work"]
    for item in items:
        assert set(item.keys()) == {"id", "name"}
        assert UUID(str(item["id"]))


def test_create_note_accepts_max_length_50_char_label(client: TestClient) -> None:
    label_50 = "x" * 50
    created = _create_note(client, {"note_type": "text", "title": "Max len", "labels": [label_50]})
    assert created["labels"] == [label_50]


def test_patch_note_preserves_replaces_and_clears_labels(client: TestClient) -> None:
    created = _create_note(
        client, {"note_type": "text", "title": "Initial", "labels": ["Work", "Home"]}
    )
    note_id = created["id"]

    preserved = client.patch(f"/api/v1/notes/{note_id}", json={"title": "Renamed"})
    assert preserved.status_code == HTTPStatus.OK
    preserved_body: dict[str, object] = preserved.json()
    assert preserved_body["title"] == "Renamed"
    assert preserved_body["labels"] == ["Home", "Work"]

    replaced = client.patch(
        f"/api/v1/notes/{note_id}", json={"labels": ["Urgent", "urgent", "Alpha"]}
    )
    assert replaced.status_code == HTTPStatus.OK
    assert replaced.json()["labels"] == ["Alpha", "Urgent"]

    cleared = client.patch(f"/api/v1/notes/{note_id}", json={"labels": []})
    assert cleared.status_code == HTTPStatus.OK
    assert cleared.json()["labels"] == []

    fetched = client.get(f"/api/v1/notes/{note_id}")
    assert fetched.status_code == HTTPStatus.OK
    assert fetched.json()["labels"] == []


@pytest.mark.parametrize(
    "payload",
    [
        {"note_type": "text", "color": NON_DEFAULT_COLOR},
        {"note_type": "text", "labels": ["Work"]},
        {
            "note_type": "text",
            "color": NON_DEFAULT_COLOR,
            "labels": ["Work"],
            "title": "   ",
            "body": "   ",
        },
    ],
)
def test_create_note_rejects_empty_note_with_only_color_or_labels(
    client: TestClient, payload: dict[str, object]
) -> None:
    response = client.post("/api/v1/notes", json=payload)
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    assert client.get("/api/v1/labels").json() == []
    assert client.get("/api/v1/notes").json() == []


@pytest.mark.parametrize(
    "invalid_labels",
    [
        ["l1", "l2", "l3", "l4", "l5", "l6"],
        [""],
        ["   "],
        ["Valid", "   "],
        ["a" * 51],
    ],
)
def test_post_and_patch_reject_invalid_labels_with_422(
    client: TestClient, invalid_labels: list[str]
) -> None:
    post_response = client.post(
        "/api/v1/notes",
        json={"note_type": "text", "title": "Valid Title", "labels": invalid_labels},
    )
    assert post_response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    created = _create_note(client, {"note_type": "text", "title": "Existing", "labels": ["KeepMe"]})
    patch_response = client.patch(f"/api/v1/notes/{created['id']}", json={"labels": invalid_labels})
    assert patch_response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    fetched = client.get(f"/api/v1/notes/{created['id']}")
    assert fetched.status_code == HTTPStatus.OK
    assert fetched.json()["labels"] == ["KeepMe"]


def test_list_labels_sorted_and_filtered_case_insensitively_with_escaped_wildcards(
    client: TestClient,
) -> None:
    _create_note(
        client,
        {
            "note_type": "text",
            "title": "Seeded",
            "labels": ["Zebra", "alpha", "100% Done", "Project_1", "Personal"],
        },
    )

    response = client.get("/api/v1/labels")
    assert response.status_code == HTTPStatus.OK
    items: list[dict[str, object]] = response.json()
    for item in items:
        assert set(item.keys()) == {"id", "name"}
        assert UUID(str(item["id"]))
    assert [item["name"] for item in items] == [
        "100% Done",
        "alpha",
        "Personal",
        "Project_1",
        "Zebra",
    ]

    assert _label_names(client, params={"q": "PRO"}) == ["Project_1"]
    assert _label_names(client, params={"q": "ers"}) == ["Personal"]
    assert _label_names(client, params={"q": "%"}) == ["100% Done"]
    assert _label_names(client, params={"q": "_"}) == ["Project_1"]
    assert _label_names(client, params={"q": "no-such-label"}) == []
    assert _label_names(client, params={"q": ""}) == [
        "100% Done",
        "alpha",
        "Personal",
        "Project_1",
        "Zebra",
    ]
    assert _label_names(client, params={"q": "   "}) == [
        "100% Done",
        "alpha",
        "Personal",
        "Project_1",
        "Zebra",
    ]
