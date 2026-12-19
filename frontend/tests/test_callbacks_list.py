"""Tests for the note list callbacks (issue #22)."""

from typing import Any

from dash import Dash, html, no_update

from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.callbacks_list import (
    FILTERED_EMPTY_STATE_TEXT,
    _resolve_banner_state,
    _resolve_load_error,
    _resolve_toggle_trigger,
    load_labels_data,
    load_notes_data,
    register_list_callbacks,
    render_notes_grid_for_filters,
    toggle_card_item_action,
)
from notizapp_frontend.components import BACKEND_UNREACHABLE_TEXT, EMPTY_STATE_TEXT
from notizapp_frontend.draft_helpers import STALE_NOTE_ERROR
from notizapp_frontend.layout import build_layout
from notizapp_frontend.models import (
    ApiValidationError,
    BackendUnavailableError,
    ChecklistItemDTO,
    NoteDTO,
    NoteNotFoundError,
)


def _checklist_note() -> NoteDTO:
    return NoteDTO(
        id="note-1",
        note_type="checklist",
        title="Einkaufsliste",
        body=None,
        items=(
            ChecklistItemDTO(id="item-1", text="Milch", is_checked=False, position=0),
            ChecklistItemDTO(id="item-2", text="Brot", is_checked=True, position=1),
        ),
        created_at="2026-12-15T00:00:00",
        updated_at="2026-12-15T00:00:00",
    )


def _checklist_note_dict() -> dict[str, Any]:
    return _checklist_note().to_dict()


def _collect_text(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, list | tuple):
        collected: list[str] = []
        for item in node:
            collected.extend(_collect_text(item))
        return collected
    children = getattr(node, "children", None)
    if children is not None:
        return _collect_text(children)
    return []


class _FakeClient(NotizappClient):
    """Lightweight fake client recording calls and replaying configurable errors."""

    def __init__(
        self,
        notes: list[NoteDTO] | None = None,
        list_error: Exception | None = None,
        patch_error: Exception | None = None,
        labels: list[str] | None = None,
        labels_error: Exception | None = None,
    ) -> None:
        # Intentionally skip super().__init__: no HTTP transport is used.
        self._notes = notes if notes is not None else []
        self._list_error = list_error
        self._patch_error = patch_error
        self._labels = labels if labels is not None else []
        self._labels_error = labels_error
        self.list_calls = 0
        self.list_kwargs: list[dict[str, Any]] = []
        self.patch_calls: list[tuple[str, str, bool | None]] = []
        self.labels_calls = 0

    def list_notes(self, *args: Any, **kwargs: Any) -> list[NoteDTO]:
        self.list_calls += 1
        self.list_kwargs.append(dict(kwargs))
        if self._list_error is not None:
            raise self._list_error
        return self._notes

    def list_labels(self, q: str | None = None) -> list[str]:
        self.labels_calls += 1
        if self._labels_error is not None:
            raise self._labels_error
        return self._labels

    def patch_item(
        self,
        note_id: str,
        item_id: str,
        is_checked: bool | None = None,
        text: str | None = None,
        position: int | None = None,
    ) -> NoteDTO:
        self.patch_calls.append((note_id, item_id, is_checked))
        if self._patch_error is not None:
            raise self._patch_error
        return _checklist_note()


def test_load_notes_data_success() -> None:
    client = _FakeClient(notes=[_checklist_note()])

    notes_data, error = load_notes_data(client)

    assert error is None
    assert isinstance(notes_data, list)
    assert notes_data == [_checklist_note().to_dict()]
    assert notes_data[0]["id"] == "note-1"
    assert notes_data[0]["items"][0] == {
        "id": "item-1",
        "text": "Milch",
        "is_checked": False,
        "position": 0,
    }


def test_load_notes_data_backend_unavailable() -> None:
    client = _FakeClient(list_error=BackendUnavailableError("down"))

    notes_data, error = load_notes_data(client)

    assert notes_data is no_update
    assert error == BACKEND_UNREACHABLE_TEXT


def test_load_notes_data_blank_filters_omit_kwargs() -> None:
    client = _FakeClient(notes=[_checklist_note()])

    _, error_default = load_notes_data(client)
    _, error_empty = load_notes_data(client, q="", label="")
    _, error_blank = load_notes_data(client, q="   ", label="\t ")

    assert client.list_kwargs == [{}, {}, {}]
    assert error_default is None
    assert error_empty is None
    assert error_blank is None


def test_load_notes_data_search_only() -> None:
    client = _FakeClient(notes=[_checklist_note()])

    notes_data, error = load_notes_data(client, q="  Milch  ")

    assert client.list_kwargs == [{"q": "Milch"}]
    assert error is None
    assert notes_data == [_checklist_note().to_dict()]


def test_load_notes_data_label_only() -> None:
    client = _FakeClient(notes=[_checklist_note()])

    notes_data, error = load_notes_data(client, label="  Einkauf  ")

    assert client.list_kwargs == [{"label": "Einkauf"}]
    assert error is None
    assert notes_data == [_checklist_note().to_dict()]


def test_load_notes_data_combined_search_and_label() -> None:
    client = _FakeClient(notes=[_checklist_note()])

    notes_data, error = load_notes_data(client, q="Milch", label="Einkauf")

    assert client.list_kwargs == [{"q": "Milch", "label": "Einkauf"}]
    assert error is None
    assert notes_data == [_checklist_note().to_dict()]


def test_load_notes_data_filtered_backend_unavailable() -> None:
    client = _FakeClient(list_error=BackendUnavailableError("down"))

    notes_data, error = load_notes_data(client, q="Milch", label="Einkauf")

    assert notes_data is no_update
    assert error == BACKEND_UNREACHABLE_TEXT


def test_load_labels_data_success_sorted() -> None:
    client = _FakeClient(labels=["Privat", "arbeit", "Büro"])

    labels, options = load_labels_data(client)

    assert labels == ["arbeit", "Büro", "Privat"]
    assert options == [
        {"label": "arbeit", "value": "arbeit"},
        {"label": "Büro", "value": "Büro"},
        {"label": "Privat", "value": "Privat"},
    ]
    assert client.labels_calls == 1


def test_load_labels_data_empty() -> None:
    client = _FakeClient(labels=[])

    assert load_labels_data(client) == ([], [])


def test_load_labels_data_backend_unavailable() -> None:
    client = _FakeClient(labels_error=BackendUnavailableError("down"))

    assert load_labels_data(client) == ([], [])


def test_load_labels_data_refreshes_with_newly_created_label() -> None:
    client = _FakeClient(labels=["Privat", "arbeit"])

    labels_before, options_before = load_labels_data(client)

    assert labels_before == ["arbeit", "Privat"]
    assert options_before == [
        {"label": "arbeit", "value": "arbeit"},
        {"label": "Privat", "value": "Privat"},
    ]
    assert client.labels_calls == 1

    # Simulate a note saved with new labels ("Urlaub", "Büro"): the next
    # refresh-trigger tick must reload fresh labels without stale caching.
    client._labels = ["Privat", "arbeit", "Urlaub", "Büro"]
    labels_after, options_after = load_labels_data(client)

    assert labels_after == ["arbeit", "Büro", "Privat", "Urlaub"]
    assert options_after == [
        {"label": name, "value": name} for name in ["arbeit", "Büro", "Privat", "Urlaub"]
    ]
    assert client.labels_calls == 2


def test_load_labels_data_deduplicates_and_strips_blank_labels() -> None:
    client = _FakeClient(labels=["  Privat  ", "arbeit", "Privat", "", "   ", "Büro", "ARBEIT"])

    labels, options = load_labels_data(client)

    assert labels == ["ARBEIT", "Büro", "Privat"]
    assert options == [
        {"label": "ARBEIT", "value": "ARBEIT"},
        {"label": "Büro", "value": "Büro"},
        {"label": "Privat", "value": "Privat"},
    ]


def test_load_labels_data_refresh_backend_unavailable_returns_empty() -> None:
    client = _FakeClient(labels=["Arbeit"])

    assert load_labels_data(client) == (["Arbeit"], [{"label": "Arbeit", "value": "Arbeit"}])

    # After a successful load, a backend outage must degrade to empty lists.
    client._labels_error = BackendUnavailableError("backend down")
    labels, options = load_labels_data(client)

    assert labels == []
    assert options == []


def test_toggle_card_item_action_success() -> None:
    client = _FakeClient()
    notes = [_checklist_note_dict()]

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", True, notes, 3)

    assert client.patch_calls == [("note-1", "item-1", True)]
    assert refresh == 4
    assert error is None


def test_toggle_card_item_action_ignores_rerender_noise() -> None:
    client = _FakeClient()
    notes = [_checklist_note_dict()]

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", False, notes, 7)

    assert client.patch_calls == []
    assert refresh is no_update
    assert error is no_update


def test_toggle_card_item_action_ignores_unknown_note_or_item() -> None:
    client = _FakeClient()
    notes = [_checklist_note_dict()]

    unknown_note = toggle_card_item_action(client, "nope", "item-1", True, notes, 0)
    unknown_item = toggle_card_item_action(client, "note-1", "nope", True, notes, 0)
    empty_notes = toggle_card_item_action(client, "note-1", "item-1", True, [], 0)

    assert client.patch_calls == []
    assert unknown_note == (no_update, no_update)
    assert unknown_item == (no_update, no_update)
    assert empty_notes == (no_update, no_update)


def test_toggle_card_item_action_note_not_found() -> None:
    client = _FakeClient(patch_error=NoteNotFoundError("404"))
    notes = [_checklist_note_dict()]

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", True, notes, 2)

    assert client.patch_calls == [("note-1", "item-1", True)]
    assert refresh == 3
    assert error == STALE_NOTE_ERROR


def test_toggle_card_item_action_backend_unavailable() -> None:
    client = _FakeClient(patch_error=BackendUnavailableError("down"))
    notes = [_checklist_note_dict()]

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", True, notes, 2)

    assert refresh is no_update
    assert error == BACKEND_UNREACHABLE_TEXT


def test_toggle_card_item_action_validation_error() -> None:
    client = _FakeClient(patch_error=ApiValidationError("Ungültige Eingabe"))
    notes = [_checklist_note_dict()]

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", True, notes, 2)

    assert refresh is no_update
    assert error == "Ungültige Eingabe"


def test_resolve_toggle_trigger_filters_invalid_and_multi_triggers() -> None:
    triggered_id = {"type": "card-item-check", "note_id": "note-1", "item_id": "item-1"}
    valid = _resolve_toggle_trigger([{"value": True}], triggered_id)
    assert valid == ("note-1", "item-1", True)

    assert _resolve_toggle_trigger([], triggered_id) is None
    assert _resolve_toggle_trigger([{"value": True}, {"value": False}], triggered_id) is None
    assert _resolve_toggle_trigger([{"value": True}], "not-a-dict") is None
    assert (
        _resolve_toggle_trigger([{"value": True}], {"type": "edit-note-btn", "note_id": "note-1"})
        is None
    )
    assert _resolve_toggle_trigger([{"value": None}], triggered_id) is None


def test_toggle_card_item_action_validation_error_empty_message_uses_german_fallback() -> None:
    client = _FakeClient(patch_error=ApiValidationError(""))
    notes = [_checklist_note_dict()]

    refresh, error = toggle_card_item_action(client, "note-1", "item-1", True, notes, 2)

    assert refresh is no_update
    assert error == "Ungültige Eingabe."
    assert error != BACKEND_UNREACHABLE_TEXT


def test_resolve_load_error_preserves_stale_note_error_across_refresh() -> None:
    # A successful reload triggered by refresh-trigger must not wipe STALE_NOTE_ERROR.
    assert _resolve_load_error("refresh-trigger", STALE_NOTE_ERROR, None) is no_update


def test_resolve_load_error_clears_backend_unreachable_on_recovery() -> None:
    # BACKEND_UNREACHABLE_TEXT is cleared once the backend answers successfully.
    assert _resolve_load_error("refresh-trigger", BACKEND_UNREACHABLE_TEXT, None) is None
    assert _resolve_load_error(None, None, None) is None


def test_resolve_load_error_retry_button_clears_all_errors() -> None:
    assert _resolve_load_error("retry-load-btn", STALE_NOTE_ERROR, None) is None
    assert _resolve_load_error("retry-load-btn", BACKEND_UNREACHABLE_TEXT, None) is None


def test_resolve_load_error_fresh_error_takes_precedence() -> None:
    # A failed reload surfaces the new error even when a stale error was pending.
    assert (
        _resolve_load_error("refresh-trigger", STALE_NOTE_ERROR, BACKEND_UNREACHABLE_TEXT)
        == BACKEND_UNREACHABLE_TEXT
    )


def test_resolve_banner_state_opens_and_closes() -> None:
    assert _resolve_banner_state(STALE_NOTE_ERROR) == (True, STALE_NOTE_ERROR)
    assert _resolve_banner_state(BACKEND_UNREACHABLE_TEXT) == (True, BACKEND_UNREACHABLE_TEXT)
    assert _resolve_banner_state(None) == (False, "")


def test_register_list_callbacks_registers_without_duplicate_conflicts() -> None:
    app = Dash(__name__)
    app.layout = build_layout()

    register_list_callbacks(app, _FakeClient())

    registered_outputs: set[tuple[str, str]] = set()
    for entry in app.callback_map.values():
        output = entry["output"]
        outputs = output if isinstance(output, list) else [output]
        for item in outputs:
            registered_outputs.add((str(item.component_id), str(item.component_property)))

    assert ("notes-store", "data") in registered_outputs
    assert ("error-store", "data") in registered_outputs
    assert ("notes-grid-container", "children") in registered_outputs
    assert ("error-banner-alert", "is_open") in registered_outputs
    assert ("error-banner-text", "children") in registered_outputs
    assert ("refresh-trigger", "data") in registered_outputs

    # The pattern-matching card-item-check callback must be registered twice-safe
    # (allow_duplicate outputs) and the loader must own the initial stores.
    loader_inputs = [
        [(str(item.component_id), str(item.component_property)) for item in entry["raw_inputs"]]
        for entry in app.callback_map.values()
    ]
    # The loader watches the refresh trigger, retry button, and the global
    # search/label filters (issue #97).
    assert [
        ("refresh-trigger", "data"),
        ("retry-load-btn", "n_clicks"),
        ("global-search-input", "value"),
        ("global-label-filter", "value"),
    ] in loader_inputs

    # The loader must also read the current error-store state so a pending
    # STALE_NOTE_ERROR survives the refresh-trigger reload (issue #22 review).
    loader_states = [
        [(str(dep["id"]), str(dep["property"])) for dep in entry["state"]]
        for entry in app.callback_map.values()
    ]
    assert [("error-store", "data")] in loader_states
    card_item_inputs = [
        inputs
        for inputs in loader_inputs
        if any("card-item-check" in input_id for input_id, _ in inputs)
    ]
    assert len(card_item_inputs) == 1


def test_register_list_callbacks_wires_search_label_filter_and_labels_refresh() -> None:
    app = Dash(__name__)
    app.layout = build_layout()

    register_list_callbacks(app, _FakeClient())

    notes_loader = app.callback_map["..notes-store.data...error-store.data.."]
    loader_input_pairs = [(str(dep["id"]), str(dep["property"])) for dep in notes_loader["inputs"]]
    assert ("refresh-trigger", "data") in loader_input_pairs
    assert ("retry-load-btn", "n_clicks") in loader_input_pairs
    assert ("global-search-input", "value") in loader_input_pairs
    assert ("global-label-filter", "value") in loader_input_pairs
    assert not notes_loader.get("prevent_initial_call")

    (
        labels_refresh := app.callback_map[
            "..available-labels-store.data...global-label-filter.options.."
        ]
    )
    assert labels_refresh["inputs"] == [{"id": "refresh-trigger", "property": "data"}]
    # No prevent_initial_call: the label filter and editor datalist are
    # populated on initial page load, before the first save (issue #97).
    assert not labels_refresh.get("prevent_initial_call")


def test_register_list_callbacks_wires_refresh_trigger_to_labels_store() -> None:
    app = Dash(__name__)
    app.layout = build_layout()
    client = _FakeClient(labels=["Arbeit"])

    register_list_callbacks(app, client)

    # Exactly one callback targets available-labels-store.data, and it must be
    # driven by the refresh-trigger so saving a note refreshes the cached
    # labels for live editor autocomplete (issue #139).
    labels_entries = [
        entry for key, entry in app.callback_map.items() if "available-labels-store.data" in key
    ]
    assert len(labels_entries) == 1
    assert {"id": "refresh-trigger", "property": "data"} in labels_entries[0]["inputs"]


def test_render_notes_grid_for_filters_empty_with_search_query() -> None:
    result = render_notes_grid_for_filters([], q="  Milch  ", label=None)

    assert isinstance(result, html.P)
    assert result.children == FILTERED_EMPTY_STATE_TEXT
    assert result.children == "Keine passenden Notizen gefunden."
    assert result.className == "text-muted text-center mb-0"


def test_render_notes_grid_for_filters_empty_with_label() -> None:
    result = render_notes_grid_for_filters([], q=None, label="  Einkauf  ")

    assert isinstance(result, html.P)
    assert result.children == FILTERED_EMPTY_STATE_TEXT
    assert result.className == "text-muted text-center mb-0"


def test_render_notes_grid_for_filters_empty_with_both_filters() -> None:
    result = render_notes_grid_for_filters([], q="Milch", label="Einkauf")

    assert isinstance(result, html.P)
    assert result.children == FILTERED_EMPTY_STATE_TEXT
    assert result.className == "text-muted text-center mb-0"


def test_render_notes_grid_for_filters_empty_without_active_filters() -> None:
    for q, label in ((None, None), ("", ""), ("   ", "\t\n")):
        result = render_notes_grid_for_filters([], q=q, label=label)

        text = _collect_text(result)
        assert EMPTY_STATE_TEXT in text
        assert FILTERED_EMPTY_STATE_TEXT not in text


def test_render_notes_grid_for_filters_non_empty_renders_cards_with_and_without_filters() -> None:
    notes = [_checklist_note_dict()]

    for q, label in ((None, None), ("Milch", "Einkauf")):
        result = render_notes_grid_for_filters(notes, q=q, label=label)

        assert not isinstance(result, html.P)
        text = _collect_text(result)
        assert "Einkaufsliste" in text
        assert EMPTY_STATE_TEXT not in text
        assert FILTERED_EMPTY_STATE_TEXT not in text


def test_register_list_callbacks_grid_reads_filter_states() -> None:
    app = Dash(__name__)
    app.layout = build_layout()

    register_list_callbacks(app, _FakeClient())

    entry = app.callback_map["notes-grid-container.children"]
    assert entry["inputs"] == [{"id": "notes-store", "property": "data"}]
    assert entry["state"] == [
        {"id": "global-search-input", "property": "value"},
        {"id": "global-label-filter", "property": "value"},
    ]
