"""End-to-end callback flow tests with a fake `NotizappClient` (issue #28).

Exercises the pure Dash callback handlers from ``callbacks_list``,
``callbacks_editor_open``, ``callbacks_draft``, ``callbacks_editor_save``,
``callbacks_labels``, and ``callbacks_delete`` against an offline
``FakeNotizappClient`` that records calls, replays configurable errors, and
never performs network I/O (ADR-0003).
"""

from typing import Any, Literal

from dash import no_update
from dash.development.base_component import Component

from notizapp_frontend.api_client import _UNSET, NotizappClient, _UnsetType
from notizapp_frontend.app import create_app
from notizapp_frontend.callbacks_delete import confirm_delete_action
from notizapp_frontend.callbacks_draft import mutate_draft_items
from notizapp_frontend.callbacks_editor_open import (
    build_editor_meta_state,
    build_editor_open_state,
)
from notizapp_frontend.callbacks_editor_save import save_editor_action
from notizapp_frontend.callbacks_labels import mutate_draft_labels, render_label_controls
from notizapp_frontend.callbacks_list import (
    FILTERED_EMPTY_STATE_TEXT,
    load_labels_data,
    load_notes_data,
    render_notes_grid_for_filters,
    toggle_card_item_action,
)
from notizapp_frontend.colors import DEFAULT_NOTE_COLOR, color_options
from notizapp_frontend.components import BACKEND_UNREACHABLE_TEXT
from notizapp_frontend.draft_helpers import EMPTY_NOTE_ERROR, STALE_NOTE_ERROR
from notizapp_frontend.models import (
    ApiValidationError,
    BackendUnavailableError,
    ChecklistItemDTO,
    NoteDTO,
    NoteNotFoundError,
)

_TIMESTAMP = "2026-12-15T00:00:00"


def _make_note(
    note_id: str,
    note_type: Literal["text", "checklist"] = "checklist",
    title: str = "Titel",
    body: str | None = None,
    items: tuple[tuple[str, str, bool], ...] = (),
    color: str = DEFAULT_NOTE_COLOR,
    labels: list[str] | None = None,
) -> NoteDTO:
    """Build a deterministic `NoteDTO` fixture with stable ids and timestamps."""
    return NoteDTO(
        id=note_id,
        note_type=note_type,
        title=title,
        body=body,
        items=tuple(
            ChecklistItemDTO(id=item_id, text=text, is_checked=checked, position=index)
            for index, (item_id, text, checked) in enumerate(items)
        ),
        created_at=_TIMESTAMP,
        updated_at=_TIMESTAMP,
        color=color,
        labels=list(labels) if labels is not None else [],
    )


def _seeded_checklist_note() -> NoteDTO:
    """Return the checklist note used as the shared fixture across flow tests."""
    return _make_note(
        "note-1",
        title="Einkaufsliste",
        items=(
            ("item-1", "Milch", False),
            ("item-2", "Brot", True),
            ("item-3", "Butter", False),
        ),
    )


class FakeNotizappClient(NotizappClient):
    """Offline `NotizappClient` stand-in: records calls, replays errors, no network."""

    def __init__(
        self,
        initial_notes: list[NoteDTO] | None = None,
        errors: dict[str, Exception] | None = None,
    ) -> None:
        # Intentionally skip super().__init__: no httpx transport is ever used.
        self.notes: dict[str, NoteDTO] = {note.id: note for note in initial_notes or []}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.errors: dict[str, Exception] = dict(errors) if errors is not None else {}
        self._next_id: int = 1

    def _record(self, method: str, payload: dict[str, Any]) -> None:
        """Record one client call, then replay the configured error if present."""
        self.calls.append((method, payload))
        if method in self.errors:
            raise self.errors[method]

    def _next_note_id(self) -> str:
        """Return the next deterministic synthetic note id."""
        note_id = f"note-{self._next_id}"
        self._next_id += 1
        return note_id

    def _items_from_payload(
        self,
        note_id: str,
        items: list[dict[str, Any]] | None,
    ) -> tuple[ChecklistItemDTO, ...]:
        """Build ordered `ChecklistItemDTO` entries from an API item payload."""
        if items is None:
            return ()
        parsed: list[ChecklistItemDTO] = []
        for index, item in enumerate(items):
            raw_id = item.get("id")
            item_id = raw_id if isinstance(raw_id, str) and raw_id else f"{note_id}-item-{index}"
            raw_text = item.get("text")
            parsed.append(
                ChecklistItemDTO(
                    id=item_id,
                    text=str(raw_text or ""),
                    is_checked=bool(item.get("is_checked", False)),
                    position=index,
                )
            )
        return tuple(parsed)

    def _normalize_labels(self, labels: list[str]) -> list[str]:
        """Trim labels, drop blanks, and deduplicate case-insensitively."""
        seen: dict[str, str] = {}
        for label in labels:
            cleaned = label.strip()
            if cleaned:
                seen.setdefault(cleaned.lower(), cleaned)
        return list(seen.values())

    def list_notes(
        self,
        q: str | None = None,
        label: str | None = None,
    ) -> list[NoteDTO]:
        self._record("list_notes", {"q": q, "label": label})
        notes = list(self.notes.values())
        if q is not None and q.strip():
            needle = q.strip().lower()
            notes = [
                note
                for note in notes
                if needle in note.title.lower() or needle in (note.body or "").lower()
            ]
        if label is not None and label.strip():
            target = label.strip().lower()
            notes = [
                note
                for note in notes
                if any(existing.lower() == target for existing in note.labels)
            ]
        return notes

    def list_labels(self, q: str | None = None) -> list[str]:
        self._record("list_labels", {})
        labels: dict[str, str] = {}
        for note in self.notes.values():
            for label in note.labels:
                labels.setdefault(label.lower(), label)
        names = sorted(labels.values(), key=lambda name: (name.casefold(), name))
        if q is not None and q.strip():
            needle = q.strip().lower()
            names = [name for name in names if needle in name.lower()]
        return names

    def get_note(self, note_id: str) -> NoteDTO:
        self._record("get_note", {"note_id": note_id})
        if note_id not in self.notes:
            raise NoteNotFoundError(note_id)
        return self.notes[note_id]

    def create_note(
        self,
        note_type: Literal["text", "checklist"],
        title: str,
        body: str | None = None,
        items: list[dict[str, Any]] | None = None,
        color: str | None = None,
        labels: list[str] | None = None,
    ) -> NoteDTO:
        self._record(
            "create_note",
            {
                "note_type": note_type,
                "title": title,
                "body": body,
                "items": items,
                "color": color,
                "labels": labels,
            },
        )
        note_id = self._next_note_id()
        note = NoteDTO(
            id=note_id,
            note_type=note_type,
            title=title,
            body=body,
            items=self._items_from_payload(note_id, items),
            created_at=_TIMESTAMP,
            updated_at=_TIMESTAMP,
            color=color if color is not None else DEFAULT_NOTE_COLOR,
            labels=self._normalize_labels(labels) if labels is not None else [],
        )
        self.notes[note_id] = note
        return note

    def update_note(
        self,
        note_id: str,
        title: str | None = None,
        body: str | _UnsetType | None = _UNSET,
        items: list[dict[str, Any]] | None = None,
        color: str | None = None,
        labels: list[str] | None = None,
    ) -> NoteDTO:
        self._record(
            "update_note",
            {
                "note_id": note_id,
                "title": title,
                "items": items,
                "color": color,
                "labels": labels,
            },
        )
        existing = self.notes.get(note_id)
        if existing is None:
            raise NoteNotFoundError(note_id)
        updated = NoteDTO(
            id=note_id,
            note_type=existing.note_type,
            title=title if title is not None else existing.title,
            body=existing.body if isinstance(body, _UnsetType) else body,
            items=(existing.items if items is None else self._items_from_payload(note_id, items)),
            created_at=existing.created_at,
            updated_at=_TIMESTAMP,
            color=existing.color if color is None else color,
            labels=(list(existing.labels) if labels is None else self._normalize_labels(labels)),
        )
        self.notes[note_id] = updated
        return updated

    def delete_note(self, note_id: str) -> None:
        self._record("delete_note", {"note_id": note_id})
        if note_id not in self.notes:
            raise NoteNotFoundError(note_id)
        del self.notes[note_id]

    def patch_item(
        self,
        note_id: str,
        item_id: str,
        is_checked: bool | None = None,
        text: str | None = None,
        position: int | None = None,
    ) -> NoteDTO:
        self._record(
            "patch_item",
            {
                "note_id": note_id,
                "item_id": item_id,
                "is_checked": is_checked,
                "text": text,
                "position": position,
            },
        )
        note = self.notes.get(note_id)
        if note is None:
            raise NoteNotFoundError(note_id)
        target_index = next(
            (index for index, item in enumerate(note.items) if item.id == item_id),
            None,
        )
        if target_index is None:
            raise NoteNotFoundError(f"item {item_id} not found in note {note_id}")
        target = note.items[target_index]
        updated_items = list(note.items)
        updated_items[target_index] = ChecklistItemDTO(
            id=target.id,
            text=target.text if text is None else text,
            is_checked=target.is_checked if is_checked is None else is_checked,
            position=target.position,
        )
        if position is not None and position != target_index:
            moved = updated_items.pop(target_index)
            clamped = max(0, min(len(updated_items), position))
            updated_items.insert(clamped, moved)
        updated_note = NoteDTO(
            id=note.id,
            note_type=note.note_type,
            title=note.title,
            body=note.body,
            items=tuple(
                ChecklistItemDTO(
                    id=item.id,
                    text=item.text,
                    is_checked=item.is_checked,
                    position=index,
                )
                for index, item in enumerate(updated_items)
            ),
            created_at=note.created_at,
            updated_at=_TIMESTAMP,
        )
        self.notes[note_id] = updated_note
        return updated_note


def _method_names(client: FakeNotizappClient) -> list[str]:
    """Return the recorded client method names in call order."""
    return [name for name, _payload in client.calls]


def _item_texts(items: list[dict[str, Any]]) -> list[str]:
    """Return the ``text`` field of every draft item in order."""
    return [str(item["text"]) for item in items]


def _collect_text(component: Component | list[Any]) -> list[str]:
    """Return every string child of a Dash component (or component list) tree."""
    texts: list[str] = []
    children = (
        component if isinstance(component, (list, tuple)) else getattr(component, "children", None)
    )
    if isinstance(children, str):
        texts.append(children)
    elif isinstance(children, Component):
        texts.extend(_collect_text(children))
    elif isinstance(children, (list, tuple)):
        for child in children:
            if isinstance(child, Component):
                texts.extend(_collect_text(child))
    return texts


def _option_values(options: list[Any]) -> set[str]:
    """Return the ``value`` of every ``html.Option`` datalist entry."""
    return {str(getattr(option, "value", "")) for option in options}


# --- load_notes_data flows ------------------------------------------------


def test_load_notes_data_success_returns_serialized_notes() -> None:
    client = FakeNotizappClient(
        initial_notes=[
            _make_note("note-1", note_type="text", title="Brief", body="Milch kaufen"),
            _make_note("note-2", title="Abrechnung", items=(("item-1", "Miete", False),)),
        ]
    )

    notes, error = load_notes_data(client)

    assert error is None
    assert _method_names(client) == ["list_notes"]
    assert notes == [note.to_dict() for note in client.notes.values()]


def test_load_notes_data_backend_unavailable_shows_german_banner() -> None:
    client = FakeNotizappClient(errors={"list_notes": BackendUnavailableError("offline")})

    notes, error = load_notes_data(client)

    assert notes is no_update
    assert error == BACKEND_UNREACHABLE_TEXT


# --- toggle_card_item_action flows ----------------------------------------


def test_toggle_card_item_noop_does_not_call_patch_item() -> None:
    client = FakeNotizappClient(initial_notes=[_seeded_checklist_note()])
    notes, _error = load_notes_data(client)

    refresh, error = toggle_card_item_action(client, "note-1", "item-2", True, notes, 0)

    assert refresh is no_update
    assert error is no_update
    assert _method_names(client) == ["list_notes"]


def test_toggle_card_item_real_change_calls_patch_item_and_persists() -> None:
    client = FakeNotizappClient(initial_notes=[_seeded_checklist_note()])
    notes, _error = load_notes_data(client)

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", True, notes, 3)

    assert error is None
    assert refresh == 4
    patch_calls = [call for call in client.calls if call[0] == "patch_item"]
    assert len(patch_calls) == 1
    assert patch_calls[0][1]["note_id"] == "note-1"
    assert patch_calls[0][1]["item_id"] == "item-1"
    assert patch_calls[0][1]["is_checked"] is True

    reloaded, reload_error = load_notes_data(client)
    assert reload_error is None
    assert isinstance(reloaded, list)
    assert client.notes["note-1"].items[0].is_checked is True
    first_item = next(item for item in reloaded[0]["items"] if item["id"] == "item-1")
    assert first_item["is_checked"] is True


def test_toggle_card_item_stale_note_returns_stale_error() -> None:
    client = FakeNotizappClient(initial_notes=[_seeded_checklist_note()])
    notes, _error = load_notes_data(client)
    client.errors["patch_item"] = NoteNotFoundError("note-1")

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", True, notes, 0)

    assert refresh == 1
    assert error == STALE_NOTE_ERROR


def test_toggle_card_item_backend_unavailable_shows_german_banner() -> None:
    client = FakeNotizappClient(initial_notes=[_seeded_checklist_note()])
    notes, _error = load_notes_data(client)
    client.errors["patch_item"] = BackendUnavailableError("offline")

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", True, notes, 0)

    assert refresh is no_update
    assert error == BACKEND_UNREACHABLE_TEXT


# --- create flow: open -> draft mutations -> save -> reload ----------------


def test_create_checklist_note_flow_with_draft_mutations_and_reload() -> None:
    client = FakeNotizappClient()

    (
        is_open,
        modal_title,
        modal_state,
        title_value,
        body_value,
        draft_items,
        _body_style,
        _checklist_style,
        error_open,
        error_message,
    ) = build_editor_open_state("new-checklist-btn", [])
    assert is_open is True
    assert modal_title == "Neue Checkliste"
    assert modal_state["mode"] == "create"
    assert modal_state["note_type"] == "checklist"
    assert modal_state["note_id"] is None
    assert title_value == ""
    assert body_value == ""
    assert draft_items == [{"id": None, "text": "", "is_checked": False}]
    assert error_open is False
    assert error_message == ""

    items = mutate_draft_items("add-draft-item-btn", draft_items, ["Eins"], [False])
    assert _item_texts(items) == ["Eins", ""]
    items = mutate_draft_items("add-draft-item-btn", items, ["Eins", "Zwei"], [False, False])
    assert _item_texts(items) == ["Eins", "Zwei", ""]
    items = mutate_draft_items(
        "add-draft-item-btn", items, ["Eins", "Zwei", "Drei"], [False, False, False]
    )
    assert _item_texts(items) == ["Eins", "Zwei", "Drei", ""]

    items = mutate_draft_items(
        {"type": "draft-item-up", "index": 2},
        items,
        ["Eins", "Zwei", "Drei", ""],
        [False, False, False, False],
    )
    assert _item_texts(items) == ["Eins", "Drei", "Zwei", ""]
    items = mutate_draft_items(
        {"type": "draft-item-remove", "index": 3},
        items,
        ["Eins", "Drei", "Zwei", ""],
        [False, False, False, False],
    )
    assert _item_texts(items) == ["Eins", "Drei", "Zwei"]

    modal_open, alert_open, alert_text, refresh, store_error = save_editor_action(
        client,
        modal_state,
        "Einkaufsliste",
        None,
        items,
        ["Eins", "Drei", "Zwei"],
        [False, False, False],
        0,
    )
    assert (modal_open, alert_open, alert_text, refresh, store_error) == (
        False,
        False,
        "",
        1,
        None,
    )

    create_calls = [call for call in client.calls if call[0] == "create_note"]
    assert len(create_calls) == 1
    payload = create_calls[0][1]
    assert payload["note_type"] == "checklist"
    assert payload["title"] == "Einkaufsliste"
    assert [item["text"] for item in payload["items"]] == ["Eins", "Drei", "Zwei"]

    notes, error = load_notes_data(client)
    assert error is None
    assert isinstance(notes, list)
    assert notes[0]["title"] == "Einkaufsliste"
    assert [item["text"] for item in notes[0]["items"]] == ["Eins", "Drei", "Zwei"]


# --- edit flow: open populated -> mutate -> update --------------------------


def test_edit_note_flow_populates_reorders_and_updates() -> None:
    client = FakeNotizappClient(initial_notes=[_seeded_checklist_note()])
    notes_data, _error = load_notes_data(client)

    (
        is_open,
        modal_title,
        modal_state,
        title_value,
        _body_value,
        draft_items,
        _body_style,
        _checklist_style,
        error_open,
        error_message,
    ) = build_editor_open_state({"type": "edit-note-btn", "note_id": "note-1"}, notes_data)
    assert is_open is True
    assert modal_title == "Checkliste bearbeiten"
    assert modal_state == {
        "open": True,
        "mode": "edit",
        "note_type": "checklist",
        "note_id": "note-1",
    }
    assert title_value == "Einkaufsliste"
    assert draft_items == [
        {"id": "item-1", "text": "Milch", "is_checked": False},
        {"id": "item-2", "text": "Brot", "is_checked": True},
        {"id": "item-3", "text": "Butter", "is_checked": False},
    ]
    assert error_open is False
    assert error_message == ""

    items = mutate_draft_items(
        {"type": "draft-item-down", "index": 0},
        draft_items,
        ["Milch", "Brot", "Butter"],
        [False, True, False],
    )
    assert _item_texts(items) == ["Brot", "Milch", "Butter"]
    items = mutate_draft_items(
        {"type": "draft-item-remove", "index": 2},
        items,
        ["Brot", "Milch", "Butter"],
        [True, False, False],
    )
    assert _item_texts(items) == ["Brot", "Milch"]

    modal_open, alert_open, alert_text, refresh, store_error = save_editor_action(
        client,
        modal_state,
        "Einkaufsliste",
        None,
        items,
        ["Brot", "Milch"],
        [True, False],
        0,
    )
    assert (modal_open, alert_open, alert_text, refresh, store_error) == (
        False,
        False,
        "",
        1,
        None,
    )

    update_calls = [call for call in client.calls if call[0] == "update_note"]
    assert len(update_calls) == 1
    assert update_calls[0][1]["note_id"] == "note-1"
    assert [item["text"] for item in update_calls[0][1]["items"]] == ["Brot", "Milch"]

    reloaded, reload_error = load_notes_data(client)
    assert reload_error is None
    assert isinstance(reloaded, list)
    assert [item["text"] for item in reloaded[0]["items"]] == ["Brot", "Milch"]


# --- save error flows -------------------------------------------------------


def test_save_editor_empty_checklist_note_rejected_inline_without_api_call() -> None:
    client = FakeNotizappClient()
    modal_state = {"open": True, "mode": "create", "note_type": "checklist", "note_id": None}

    result = save_editor_action(client, modal_state, "   ", None, [], [], [], 0)

    assert result == (True, True, EMPTY_NOTE_ERROR, no_update, no_update)
    assert client.calls == []


def test_save_editor_empty_text_note_rejected_inline_without_api_call() -> None:
    client = FakeNotizappClient()
    modal_state = {"open": True, "mode": "create", "note_type": "text", "note_id": None}

    result = save_editor_action(client, modal_state, "  ", "   ", [], [], [], 0)

    assert result == (True, True, EMPTY_NOTE_ERROR, no_update, no_update)
    assert client.calls == []


def test_save_editor_stale_note_404_closes_modal_and_bumps_refresh() -> None:
    client = FakeNotizappClient(initial_notes=[_seeded_checklist_note()])
    notes_data, _error = load_notes_data(client)
    state = build_editor_open_state({"type": "edit-note-btn", "note_id": "note-1"}, notes_data)
    client.errors["update_note"] = NoteNotFoundError("note-1")

    result = save_editor_action(
        client,
        state[2],
        "Einkaufsliste",
        None,
        state[5],
        ["Milch", "Brot", "Butter"],
        [False, True, False],
        2,
    )

    assert result == (False, False, "", 3, STALE_NOTE_ERROR)


def test_save_editor_api_validation_error_keeps_modal_open_inline() -> None:
    client = FakeNotizappClient(errors={"create_note": ApiValidationError("ungültig")})
    modal_state = {"open": True, "mode": "create", "note_type": "text", "note_id": None}

    result = save_editor_action(client, modal_state, "Titel", "Inhalt", [], [], [], 0)

    assert result == (True, True, "ungültig", no_update, no_update)
    assert _method_names(client) == ["create_note"]


def test_save_editor_backend_unavailable_shows_german_banner_inline() -> None:
    client = FakeNotizappClient(errors={"create_note": BackendUnavailableError("offline")})
    modal_state = {"open": True, "mode": "create", "note_type": "text", "note_id": None}

    result = save_editor_action(client, modal_state, "Titel", "Inhalt", [], [], [], 0)

    assert result == (True, True, BACKEND_UNREACHABLE_TEXT, no_update, no_update)
    assert _method_names(client) == ["create_note"]


# --- confirm_delete_action flows --------------------------------------------


def test_confirm_delete_flow_deletes_and_reloads() -> None:
    client = FakeNotizappClient(initial_notes=[_seeded_checklist_note()])

    modal_open, target, refresh, store_error = confirm_delete_action(client, "note-1", 0)

    assert (modal_open, target, refresh, store_error) == (False, None, 1, None)
    assert client.calls == [("delete_note", {"note_id": "note-1"})]

    notes, error = load_notes_data(client)
    assert error is None
    assert notes == []


def test_confirm_delete_missing_note_returns_stale_error() -> None:
    client = FakeNotizappClient()

    modal_open, target, refresh, store_error = confirm_delete_action(client, "missing", 4)

    assert (modal_open, target, refresh, store_error) == (False, None, 5, STALE_NOTE_ERROR)
    assert _method_names(client) == ["delete_note"]


def test_confirm_delete_backend_unavailable_shows_german_banner() -> None:
    client = FakeNotizappClient(
        initial_notes=[_seeded_checklist_note()],
        errors={"delete_note": BackendUnavailableError("offline")},
    )

    modal_open, target, refresh, store_error = confirm_delete_action(client, "note-1", 0)

    assert (modal_open, target, refresh, store_error) == (
        False,
        None,
        no_update,
        BACKEND_UNREACHABLE_TEXT,
    )


def test_confirm_delete_missing_id_is_a_noop() -> None:
    client = FakeNotizappClient(initial_notes=[_seeded_checklist_note()])

    modal_open, target, refresh, store_error = confirm_delete_action(client, None, 0)

    assert (modal_open, target, refresh, store_error) == (False, None, no_update, no_update)
    assert client.calls == []


# --- Dash app wiring ---------------------------------------------------------


def test_create_app_registers_callbacks_with_fake_client() -> None:
    client = FakeNotizappClient()

    app = create_app(client)

    assert app.callback_map
    assert client.calls == []


# --- color and label end-to-end flow (issue #98) -----------------------------


def test_create_app_registers_label_callbacks() -> None:
    client = FakeNotizappClient()

    app = create_app(client)

    outputs = {str(key) for key in app.callback_map}
    assert any("draft-labels-store" in key and "data" in key for key in outputs)
    assert any("editor-label-input" in key and "value" in key for key in outputs)
    assert any("editor-label-feedback" in key and "children" in key for key in outputs)
    assert any("editor-labels-container" in key and "children" in key for key in outputs)
    assert any("editor-label-datalist" in key and "children" in key for key in outputs)
    # Pre-existing callback groups stay registered alongside the label callbacks.
    assert any("notes-store" in key and "data" in key for key in outputs)
    assert any("available-labels-store" in key and "data" in key for key in outputs)
    assert any("editor-modal" in key and "is_open" in key for key in outputs)
    assert any("refresh-trigger" in key and "data" in key for key in outputs)
    assert any("error-store" in key and "data" in key for key in outputs)
    assert client.calls == []


def test_color_and_label_create_autocomplete_edit_flow() -> None:
    client = FakeNotizappClient()
    palette = [entry["value"] for entry in color_options()]
    non_default_colors = [value for value in palette if value != DEFAULT_NOTE_COLOR]
    color_a, color_b = non_default_colors[0], non_default_colors[1]
    assert color_a != color_b

    (
        is_open,
        _modal_title,
        modal_state,
        _title_value,
        _body_value,
        _draft_items,
        _body_style,
        _checklist_style,
        error_open,
        error_message,
    ) = build_editor_open_state("new-text-note-btn", [])
    assert is_open is True
    assert modal_state == {
        "open": True,
        "mode": "create",
        "note_type": "text",
        "note_id": None,
    }
    assert error_open is False
    assert error_message == ""
    assert build_editor_meta_state(None) == (DEFAULT_NOTE_COLOR, [], "", "")

    draft_labels: list[str] = []
    draft_labels, input_value, feedback = mutate_draft_labels(
        "editor-add-label-btn", "  Arbeit  ", draft_labels
    )
    assert draft_labels == ["Arbeit"]
    assert (input_value, feedback) == ("", "")
    draft_labels, _input_value, _feedback = mutate_draft_labels(
        "editor-add-label-btn", "Wichtig", draft_labels
    )
    assert draft_labels == ["Arbeit", "Wichtig"]
    draft_labels, input_value, _feedback = mutate_draft_labels(
        "editor-add-label-btn", "arbeit", draft_labels
    )
    assert draft_labels == ["Arbeit", "Wichtig"]
    assert input_value == ""

    modal_open, alert_open, alert_text, refresh, store_error = save_editor_action(
        client,
        modal_state,
        "Projektstart",
        "Kickoff vorbereiten",
        [],
        [],
        [],
        0,
        color=color_a,
        labels=["Arbeit", "Wichtig"],
    )
    assert (modal_open, alert_open, alert_text, refresh, store_error) == (
        False,
        False,
        "",
        1,
        None,
    )
    create_calls = [call for call in client.calls if call[0] == "create_note"]
    assert len(create_calls) == 1
    assert create_calls[0][1]["color"] == color_a
    assert create_calls[0][1]["labels"] == ["Arbeit", "Wichtig"]
    assert client.notes["note-1"].color == color_a
    assert client.notes["note-1"].labels == ["Arbeit", "Wichtig"]

    notes_data, error = load_notes_data(client)
    assert error is None
    assert isinstance(notes_data, list)
    assert notes_data[0]["color"] == color_a
    assert notes_data[0]["labels"] == ["Arbeit", "Wichtig"]

    available_labels, _options = load_labels_data(client)
    assert "list_labels" in _method_names(client)
    assert "Arbeit" in available_labels
    assert "Wichtig" in available_labels

    fresh_chips, fresh_options = render_label_controls([], available_labels)
    assert fresh_chips == []
    assert {"Arbeit", "Wichtig"} <= _option_values(fresh_options)
    partial_chips, partial_options = render_label_controls(["Arbeit"], available_labels)
    assert "Arbeit" in _collect_text(partial_chips)
    assert "Arbeit" not in _option_values(partial_options)
    assert "Wichtig" in _option_values(partial_options)

    (
        _reopen,
        _reopen_title,
        edit_state,
        edit_title,
        edit_body,
        _edit_draft_items,
        _edit_body_style,
        _edit_checklist_style,
        _edit_error_open,
        _edit_error_message,
    ) = build_editor_open_state({"type": "edit-note-btn", "note_id": "note-1"}, notes_data)
    edit_color, edit_labels, _label_input, _label_feedback = build_editor_meta_state(notes_data[0])
    assert edit_color == color_a
    assert edit_labels == ["Arbeit", "Wichtig"]

    edit_labels, _remove_input, _remove_feedback = mutate_draft_labels(
        {"type": "remove-draft-label-btn", "index": 1},
        "",
        edit_labels,
    )
    assert edit_labels == ["Arbeit"]

    edit_result = save_editor_action(
        client,
        edit_state,
        edit_title,
        edit_body,
        [],
        [],
        [],
        1,
        color=color_b,
        labels=edit_labels,
    )
    assert edit_result == (False, False, "", 2, None)
    update_calls = [call for call in client.calls if call[0] == "update_note"]
    assert len(update_calls) == 1
    assert update_calls[0][1]["color"] == color_b
    assert update_calls[0][1]["labels"] == ["Arbeit"]

    reloaded_notes, reload_error = load_notes_data(client)
    assert reload_error is None
    assert isinstance(reloaded_notes, list)
    assert reloaded_notes[0]["color"] == color_b
    assert reloaded_notes[0]["labels"] == ["Arbeit"]

    refreshed_labels, _refreshed_options = load_labels_data(client)
    assert "Arbeit" in refreshed_labels
    assert "Wichtig" not in refreshed_labels
    _final_chips, final_options = render_label_controls([], refreshed_labels)
    assert "Wichtig" not in _option_values(final_options)


def test_global_search_and_label_filter_flow() -> None:
    client = FakeNotizappClient(
        initial_notes=[
            _make_note(
                "note-1",
                note_type="text",
                title="Projektplan",
                body="Meilensteine Q1",
                color="yellow",
                labels=["Arbeit", "Dringend"],
            ),
            _make_note(
                "note-2",
                title="Einkaufsliste",
                items=(("i-1", "Milch", False),),
                color="green",
                labels=["Privat", "Dringend"],
            ),
            _make_note(
                "note-3",
                note_type="text",
                title="Projektnotizen",
                body="Gartenideen",
                labels=["Privat"],
            ),
        ]
    )

    def rendered_titles(q: str | None = None, label: str | None = None) -> list[str]:
        notes, error = load_notes_data(client, q=q, label=label)
        assert error is None
        assert isinstance(notes, list)
        return _collect_text(render_notes_grid_for_filters(notes, q, label))

    available_labels, _options = load_labels_data(client)
    assert {"Arbeit", "Dringend", "Privat"} <= set(available_labels)

    unfiltered = rendered_titles()
    assert {"Projektplan", "Einkaufsliste", "Projektnotizen"} <= set(unfiltered)

    search_only = rendered_titles(q="projekt")
    assert "Projektplan" in search_only
    assert "Projektnotizen" in search_only
    assert "Einkaufsliste" not in search_only

    label_only = rendered_titles(label="Dringend")
    assert "Projektplan" in label_only
    assert "Einkaufsliste" in label_only
    assert "Projektnotizen" not in label_only

    combined = rendered_titles(q="projekt", label="Dringend")
    assert "Projektplan" in combined
    assert "Einkaufsliste" not in combined
    assert "Projektnotizen" not in combined

    zero_match = rendered_titles(q="Milch", label="Arbeit")
    assert FILTERED_EMPTY_STATE_TEXT in zero_match
    assert not ({"Projektplan", "Einkaufsliste", "Projektnotizen"} & set(zero_match))

    reset = rendered_titles()
    assert {"Projektplan", "Einkaufsliste", "Projektnotizen"} <= set(reset)
