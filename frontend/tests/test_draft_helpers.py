"""Tests for pure draft checklist and note validation helpers (issue #18)."""

import ast
from pathlib import Path
from typing import Any

from notizapp_frontend.draft_helpers import (
    EMPTY_NOTE_ERROR,
    ITEM_TEXT_TOO_LONG_ERROR,
    MAX_CHECKLIST_ITEM_LENGTH,
    STALE_NOTE_ERROR,
    add_draft_item,
    move_draft_item,
    remove_draft_item,
    sync_draft_inputs,
    validate_note_draft,
)

DRAFT_MODULE_PATH = Path(__file__).parent.parent / "src" / "notizapp_frontend" / "draft_helpers.py"


def _snapshot(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(item) for item in items]


def test_error_constants() -> None:
    assert EMPTY_NOTE_ERROR == "Bitte geben Sie einen Titel oder Inhalt ein."
    assert STALE_NOTE_ERROR == "Diese Notiz existiert nicht mehr. Die Ansicht wurde aktualisiert."
    assert MAX_CHECKLIST_ITEM_LENGTH == 500
    assert ITEM_TEXT_TOO_LONG_ERROR  # non-empty German message


def test_sync_draft_inputs_updates_values_and_preserves_ids_immutably() -> None:
    items: list[dict[str, Any]] = [
        {"id": "item-1", "text": "Alt", "is_checked": True},
        {"id": None, "text": "Behalten", "is_checked": False},
    ]
    before = _snapshot(items)

    result = sync_draft_inputs(items, ["  Neu  ", None], [None, True])

    assert result == [
        {"id": "item-1", "text": "  Neu  ", "is_checked": False},
        {"id": None, "text": "", "is_checked": True},
    ]
    # Purity: inputs untouched and result dicts are new objects.
    assert items == before
    assert all(result[index] is not items[index] for index in range(len(items)))


def test_sync_draft_inputs_mismatched_lengths() -> None:
    items: list[dict[str, Any]] = [
        {"id": "item-1", "text": "Eins", "is_checked": True},
        {"id": "item-2", "text": "Zwei", "is_checked": False},
    ]
    before = _snapshot(items)

    # Shorter texts/checks fall back to existing values; extra entries are ignored.
    result = sync_draft_inputs(items, ["Geändert"], [True, False, True])

    assert result == [
        {"id": "item-1", "text": "Geändert", "is_checked": True},
        {"id": "item-2", "text": "Zwei", "is_checked": False},
    ]
    assert items == before


def test_add_draft_item_appends_blank_item_immutably() -> None:
    empty_result = add_draft_item([])
    assert empty_result == [{"id": None, "text": "", "is_checked": False}]

    items: list[dict[str, Any]] = [{"id": "item-1", "text": "X", "is_checked": True}]
    before = _snapshot(items)
    result = add_draft_item(items)

    assert result == [
        {"id": "item-1", "text": "X", "is_checked": True},
        {"id": None, "text": "", "is_checked": False},
    ]
    assert items == before
    assert result[0] is not items[0]


def test_move_draft_item_swaps_and_clamps_bounds() -> None:
    items: list[dict[str, Any]] = [
        {"id": "a", "text": "A", "is_checked": False},
        {"id": "b", "text": "B", "is_checked": False},
        {"id": "c", "text": "C", "is_checked": False},
    ]
    before = _snapshot(items)

    moved_down = move_draft_item(items, 0, 1)
    assert [item["id"] for item in moved_down] == ["b", "a", "c"]

    moved_up = move_draft_item(items, 2, -1)
    assert [item["id"] for item in moved_up] == ["a", "c", "b"]

    # Clamp: first item up / last item down / large deltas stay within bounds.
    assert [item["id"] for item in move_draft_item(items, 0, -1)] == ["a", "b", "c"]
    assert [item["id"] for item in move_draft_item(items, 2, 1)] == ["a", "b", "c"]
    assert [item["id"] for item in move_draft_item(items, 0, 10)] == ["b", "c", "a"]
    assert [item["id"] for item in move_draft_item(items, 2, -10)] == ["c", "a", "b"]

    # No-ops: delta 0, negative index, out-of-bounds index, empty list.
    assert move_draft_item(items, 1, 0) == before
    assert move_draft_item(items, -1, 1) == before
    assert move_draft_item(items, 99, 1) == before
    assert move_draft_item([], 0, 1) == []

    # Purity: input list and dicts never mutate; result dicts are copies.
    assert items == before
    assert moved_down[0] is not items[0]


def test_remove_draft_item_removes_valid_index_and_ignores_out_of_bounds() -> None:
    items: list[dict[str, Any]] = [
        {"id": "a", "text": "A", "is_checked": False},
        {"id": "b", "text": "B", "is_checked": False},
        {"id": "c", "text": "C", "is_checked": False},
    ]
    before = _snapshot(items)

    assert [item["id"] for item in remove_draft_item(items, 0)] == ["b", "c"]
    assert [item["id"] for item in remove_draft_item(items, 1)] == ["a", "c"]
    assert [item["id"] for item in remove_draft_item(items, 2)] == ["a", "b"]
    assert remove_draft_item([{"id": "a", "text": "A", "is_checked": False}], 0) == []

    # Out-of-bounds and negative indices are safe no-ops.
    assert remove_draft_item(items, -1) == before
    assert remove_draft_item(items, 3) == before
    assert remove_draft_item([], 0) == []

    assert items == before
    assert remove_draft_item(items, 0)[0] is not items[0]


def test_validate_note_draft_text_empty_and_valid() -> None:
    for title, body in [("", "   "), (None, None), ("  ", "  ")]:
        assert validate_note_draft("text", title, body, []) == (None, EMPTY_NOTE_ERROR)

    title_only = validate_note_draft("text", "  Titel  ", None, [])
    assert title_only == (
        {"note_type": "text", "title": "Titel", "body": "", "items": []},
        None,
    )

    body_only = validate_note_draft("text", None, "  Inhalt  ", [])
    assert body_only == (
        {"note_type": "text", "title": "", "body": "Inhalt", "items": []},
        None,
    )

    both = validate_note_draft("text", "Titel", "Inhalt", [])
    assert both == (
        {"note_type": "text", "title": "Titel", "body": "Inhalt", "items": []},
        None,
    )


def test_validate_note_draft_checklist_drops_blank_rows_and_trims() -> None:
    items: list[dict[str, Any]] = [
        {"id": "item-1", "text": "  Milch  ", "is_checked": False},
        {"id": "item-2", "text": "   ", "is_checked": True},
        {"id": None, "text": "", "is_checked": False},
        {"id": "item-3", "text": "Brot", "is_checked": True},
    ]
    before = _snapshot(items)

    payload, error = validate_note_draft("checklist", "  Einkauf  ", None, items)

    assert error is None
    assert payload == {
        "note_type": "checklist",
        "title": "Einkauf",
        "body": None,
        "items": [
            {"id": "item-1", "text": "Milch", "is_checked": False},
            {"id": "item-3", "text": "Brot", "is_checked": True},
        ],
    }
    assert items == before


def test_validate_note_draft_checklist_empty_matches_backend_rule() -> None:
    # All-blank rows with an empty title -> rejected with EMPTY_NOTE_ERROR.
    payload, error = validate_note_draft(
        "checklist",
        "  ",
        None,
        [{"id": None, "text": "  ", "is_checked": False}],
    )
    assert (payload, error) == (None, EMPTY_NOTE_ERROR)

    # Parity with ensure_note_not_empty: a title-only checklist note is valid
    # even without any items.
    payload, error = validate_note_draft("checklist", "Nur Titel", None, [])
    assert error is None
    assert payload == {"note_type": "checklist", "title": "Nur Titel", "body": None, "items": []}


def test_validate_note_draft_checklist_max_length_boundary() -> None:
    trimmed_max = "a" * MAX_CHECKLIST_ITEM_LENGTH
    exactly_max = f"   {trimmed_max}   "

    payload, error = validate_note_draft(
        "checklist",
        None,
        None,
        [{"id": None, "text": f"   {exactly_max}   ", "is_checked": False}],
    )
    assert error is None
    assert payload is not None
    assert payload["items"][0]["text"] == trimmed_max

    too_long = trimmed_max + "y"
    payload, error = validate_note_draft(
        "checklist",
        "Titel",
        None,
        [{"id": None, "text": too_long, "is_checked": False}],
    )
    assert payload is None
    assert error == ITEM_TEXT_TOO_LONG_ERROR
    assert error is not None and error.strip() != ""


def test_draft_helpers_do_not_import_backend() -> None:
    source = DRAFT_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("notizapp_backend"), alias.name
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert not module.startswith("notizapp_backend"), module
