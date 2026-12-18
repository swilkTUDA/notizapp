"""Unit tests for the pure-Python Dash UI components."""

from typing import Any

import dash_bootstrap_components as dbc
import pytest
from dash import html

from notizapp_frontend.components import (
    BACKEND_UNREACHABLE_TEXT,
    EMPTY_STATE_TEXT,
    build_error_banner,
    render_note_card,
    render_notes_grid,
)


def _walk_components(node: Any) -> list[Any]:
    """Recursively collect every Dash component in a component tree."""
    if isinstance(node, (list, tuple)):
        found: list[Any] = []
        for child in node:
            found.extend(_walk_components(child))
        return found
    if not hasattr(node, "to_plotly_json"):
        return []
    found = [node]
    children = getattr(node, "children", None)
    if children is not None:
        found.extend(_walk_components(children))
    return found


def _ids_of_type(tree: list[Any], id_type: str) -> list[Any]:
    """Collect all pattern-matching component IDs of a given type."""
    ids: list[Any] = []
    for component in tree:
        component_id = getattr(component, "id", None)
        if isinstance(component_id, dict) and component_id.get("type") == id_type:
            ids.append(component_id)
    return ids


def _button_labels(tree: list[Any]) -> list[Any]:
    """Collect the labels of every dbc.Button in the tree."""
    return [component.children for component in tree if isinstance(component, dbc.Button)]


def _get_card(column: dbc.Col) -> dbc.Card:
    """Return the single note card rendered inside a column."""
    cards: list[dbc.Card] = [
        component for component in _walk_components(column) if isinstance(component, dbc.Card)
    ]
    assert len(cards) == 1
    return cards[0]


def _get_card_body(tree: list[Any]) -> dbc.CardBody:
    """Return the single card body rendered inside a column tree."""
    bodies: list[dbc.CardBody] = [
        component for component in tree if isinstance(component, dbc.CardBody)
    ]
    assert len(bodies) == 1
    return bodies[0]


_LABELS_MISSING = object()


def _text_note() -> dict[str, Any]:
    """Sample serialized text note matching NoteDTO.to_dict()."""
    return {
        "id": "note-text-1",
        "note_type": "text",
        "title": "Reiseideen",
        "body": "Erste Zeile\nZweite Zeile",
        "items": [],
        "created_at": "2026-12-15T10:00:00Z",
        "updated_at": "2026-12-15T10:00:00Z",
    }


def _checklist_note() -> dict[str, Any]:
    """Sample serialized checklist note matching NoteDTO.to_dict()."""
    return {
        "id": "note-check-1",
        "note_type": "checklist",
        "title": "Wocheneinkauf",
        "body": None,
        "items": [
            {"id": "item-2", "text": "Brot", "is_checked": False, "position": 1},
            {"id": "item-1", "text": "Milch", "is_checked": True, "position": 0},
        ],
        "created_at": "2026-12-15T10:00:00Z",
        "updated_at": "2026-12-15T10:00:00Z",
    }


def test_german_constants_exact_text() -> None:
    assert EMPTY_STATE_TEXT == (
        "Noch keine Notizen vorhanden. Erstellen Sie Ihre erste Textnotiz oder Checkliste."
    )
    assert BACKEND_UNREACHABLE_TEXT == (
        "Das Backend ist derzeit nicht erreichbar. "
        "Bitte prüfen Sie, ob der Server läuft, und versuchen Sie es erneut."
    )


def test_build_error_banner_structure() -> None:
    banner = build_error_banner()
    assert isinstance(banner, dbc.Alert)
    assert banner.id == "error-banner-alert"
    assert banner.is_open is False
    assert banner.color == "danger"
    assert banner.dismissable is True

    tree = _walk_components(banner)
    spans = [component for component in tree if isinstance(component, html.Span)]
    assert any(getattr(span, "id", None) == "error-banner-text" for span in spans)
    assert any(
        span.id == "error-banner-text" and span.children == BACKEND_UNREACHABLE_TEXT
        for span in spans
    )

    buttons = [component for component in tree if isinstance(component, dbc.Button)]
    assert any(
        button.id == "retry-load-btn" and button.children == "Erneut laden" for button in buttons
    )


def test_render_notes_grid_empty_state() -> None:
    grid = render_notes_grid([])
    assert EMPTY_STATE_TEXT in str(grid)

    tree = _walk_components(grid)
    assert _ids_of_type(tree, "edit-note-btn") == []
    assert _ids_of_type(tree, "delete-note-btn") == []
    assert not [component for component in tree if isinstance(component, dbc.Checkbox)]


def test_render_note_card_text_note() -> None:
    note = _text_note()
    column = render_note_card(note)
    assert isinstance(column, dbc.Col)

    tree = _walk_components(column)
    assert [component for component in tree if isinstance(component, dbc.Card)]

    titles = [component for component in tree if isinstance(component, html.H5)]
    assert any(title.children == "Reiseideen" for title in titles)

    paragraphs = [component for component in tree if isinstance(component, html.P)]
    assert any(paragraph.children == note["body"] for paragraph in paragraphs)

    assert _ids_of_type(tree, "edit-note-btn") == [
        {"type": "edit-note-btn", "note_id": "note-text-1"}
    ]
    assert _ids_of_type(tree, "delete-note-btn") == [
        {"type": "delete-note-btn", "note_id": "note-text-1"}
    ]
    labels = _button_labels(tree)
    assert "Bearbeiten" in labels
    assert "Löschen" in labels
    assert not [component for component in tree if isinstance(component, dbc.Checkbox)]


def test_render_note_card_checklist_note() -> None:
    note = _checklist_note()
    column = render_note_card(note)

    tree = _walk_components(column)
    checkboxes = [component for component in tree if isinstance(component, dbc.Checkbox)]
    assert len(checkboxes) == 2

    # Items render sorted by "position", not by their order in the source list.
    assert [(checkbox.label, checkbox.value) for checkbox in checkboxes] == [
        ("Milch", True),
        ("Brot", False),
    ]
    assert [checkbox.id for checkbox in checkboxes] == [
        {"type": "card-item-check", "note_id": "note-check-1", "item_id": "item-1"},
        {"type": "card-item-check", "note_id": "note-check-1", "item_id": "item-2"},
    ]

    checked, unchecked = checkboxes
    assert "text-decoration-line-through" in checked.label_class_name
    assert "text-decoration-line-through" not in unchecked.label_class_name

    assert _ids_of_type(tree, "edit-note-btn") == [
        {"type": "edit-note-btn", "note_id": "note-check-1"}
    ]
    assert _ids_of_type(tree, "delete-note-btn") == [
        {"type": "delete-note-btn", "note_id": "note-check-1"}
    ]
    labels = _button_labels(tree)
    assert "Bearbeiten" in labels
    assert "Löschen" in labels


def test_render_note_card_edge_cases() -> None:
    text_note_no_title = {**_text_note(), "title": None}
    text_note_blank_title = {**_text_note(), "title": "   "}
    text_note_no_body = {**text_note_blank_title, "body": ""}
    checklist_no_items = {**_checklist_note(), "items": []}
    checklist_none_items = {**_checklist_note(), "items": None}

    for note in (
        text_note_no_title,
        text_note_no_body,
        checklist_no_items,
        checklist_none_items,
    ):
        column = render_note_card(note)
        assert "None" not in str(column)

        tree = _walk_components(column)
        labels = _button_labels(tree)
        assert "Bearbeiten" in labels
        assert "Löschen" in labels


def test_render_notes_grid_multiple_notes() -> None:
    grid = render_notes_grid([_text_note(), _checklist_note()])
    rendered = str(grid)
    assert EMPTY_STATE_TEXT not in rendered

    tree = _walk_components(grid)
    assert len([component for component in tree if isinstance(component, dbc.Card)]) == 2
    assert len([component for component in tree if isinstance(component, dbc.Checkbox)]) == 2
    assert len(_ids_of_type(tree, "edit-note-btn")) == 2
    assert len(_ids_of_type(tree, "delete-note-btn")) == 2
    labels = _button_labels(tree)
    assert labels.count("Bearbeiten") == 2
    assert labels.count("Löschen") == 2


@pytest.mark.parametrize(
    ("color_key", "expected_hex"),
    [
        ("default", "#ffffff"),
        ("yellow", "#fff9c4"),
        ("green", "#dcedc8"),
        ("blue", "#bbdefb"),
        ("pink", "#f8bbd0"),
    ],
)
def test_render_note_card_applies_palette_background_color(
    color_key: str, expected_hex: str
) -> None:
    column = render_note_card(_text_note() | {"color": color_key})
    card = _get_card(column)
    assert card.style == {"backgroundColor": expected_hex}


def test_render_note_card_defaults_background_color_when_missing_or_invalid() -> None:
    missing_color_note = _text_note()
    card = _get_card(render_note_card(missing_color_note))
    assert card.style == {"backgroundColor": "#ffffff"}

    invalid_colors: list[Any] = [None, "unknown", 123, ["yellow"]]
    for invalid_color in invalid_colors:
        column = render_note_card(_text_note() | {"color": invalid_color})
        card = _get_card(column)
        assert card.style == {"backgroundColor": "#ffffff"}


def test_render_note_card_renders_label_badges() -> None:
    text_note = _text_note() | {"labels": ["Arbeit", "Dringend"]}
    checklist_note = _checklist_note() | {"color": "yellow", "labels": ["Einkauf"]}

    cases: list[tuple[dict[str, Any], str, list[str]]] = [
        (text_note, "#ffffff", ["Arbeit", "Dringend"]),
        (checklist_note, "#fff9c4", ["Einkauf"]),
    ]
    for note, expected_background, expected_labels in cases:
        column = render_note_card(note)
        tree = _walk_components(column)

        card_body = _get_card_body(tree)
        wrapper_divs: list[html.Div] = [
            child
            for child in card_body.children
            if isinstance(child, html.Div) and "note-card-labels" in (child.className or "")
        ]
        assert len(wrapper_divs) == 1

        badges: list[dbc.Badge] = [
            child for child in wrapper_divs[0].children if isinstance(child, dbc.Badge)
        ]
        assert [badge.children for badge in badges] == expected_labels
        for badge in badges:
            assert badge.color == "secondary"
            assert badge.pill is True
            assert badge.className == "me-1 mb-1"

        assert _get_card(column).style == {"backgroundColor": expected_background}


@pytest.mark.parametrize(
    "labels_variant",
    [
        pytest.param(_LABELS_MISSING, id="missing-key"),
        pytest.param([], id="empty-list"),
        pytest.param(None, id="none"),
        pytest.param(["", "   "], id="blank-only"),
    ],
)
def test_render_note_card_omits_label_container_when_labels_empty_or_missing(
    labels_variant: object,
) -> None:
    note = _text_note()
    if labels_variant is not _LABELS_MISSING:
        note["labels"] = labels_variant

    column = render_note_card(note)
    tree = _walk_components(column)

    assert not [component for component in tree if isinstance(component, dbc.Badge)]
    assert not [
        component
        for component in tree
        if isinstance(component, html.Div) and "note-card-labels" in (component.className or "")
    ]

    card_body = _get_card_body(tree)
    assert not [child for child in card_body.children if isinstance(child, html.Div)]
