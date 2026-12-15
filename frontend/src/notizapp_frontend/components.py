"""Pure-Python Dash UI components for note cards, empty state, and error banner."""

from typing import Any

import dash_bootstrap_components as dbc
from dash import html
from dash.development.base_component import Component

__all__ = [
    "BACKEND_UNREACHABLE_TEXT",
    "EMPTY_STATE_TEXT",
    "build_error_banner",
    "render_note_card",
    "render_notes_grid",
]

EMPTY_STATE_TEXT: str = (
    "Noch keine Notizen vorhanden. Erstellen Sie Ihre erste Textnotiz oder Checkliste."
)
BACKEND_UNREACHABLE_TEXT: str = (
    "Das Backend ist derzeit nicht erreichbar. "
    "Bitte prüfen Sie, ob der Server läuft, und versuchen Sie es erneut."
)


def build_error_banner() -> dbc.Alert:
    """Return the dismissible backend-unreachable alert banner (initially hidden)."""
    return dbc.Alert(
        html.Div(
            [
                html.Span(BACKEND_UNREACHABLE_TEXT, id="error-banner-text"),
                dbc.Button(
                    "Erneut laden",
                    id="retry-load-btn",
                    color="danger",
                    outline=True,
                    size="sm",
                    className="ms-3",
                ),
            ],
            className="d-flex justify-content-between align-items-center flex-wrap gap-2",
        ),
        id="error-banner-alert",
        color="danger",
        is_open=False,
        dismissable=True,
        className="mb-3",
    )


def _extract_checklist_items(note: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the checklist items of a note as a list of dictionaries, sorted by position."""
    raw_items = note.get("items")
    if not isinstance(raw_items, list):
        return []
    items = [item for item in raw_items if isinstance(item, dict)]
    indexed_items: list[tuple[int, dict[str, Any]]] = list(enumerate(items))
    if any("position" in item for _, item in indexed_items):
        indexed_items.sort(key=lambda pair: (pair[1].get("position", pair[0]), pair[0]))
    return [item for _, item in indexed_items]


def _render_checklist_body(note_id: Any, items: list[dict[str, Any]]) -> html.Div:
    """Render direct checkbox toggles for checklist items."""
    checkboxes: list[Component] = []
    for item in items:
        item_text = item.get("text") or ""
        is_checked = bool(item.get("is_checked", False))
        checkboxes.append(
            dbc.Checkbox(
                id={
                    "type": "card-item-check",
                    "note_id": note_id,
                    "item_id": item.get("id"),
                },
                label=str(item_text),
                value=is_checked,
                label_class_name=("text-decoration-line-through text-muted" if is_checked else ""),
                className="mb-1",
            )
        )
    return html.Div(checkboxes, className="d-flex flex-column gap-1")


def render_note_card(note: dict[str, Any]) -> dbc.Col:
    """Render a single text or checklist note as a responsive card column."""
    note_id = note["id"]

    body_children: list[Component] = []
    raw_title = note.get("title")
    if isinstance(raw_title, str) and raw_title.strip():
        body_children.append(html.H5(raw_title, className="card-title mb-2"))

    if note.get("note_type") == "checklist":
        body_children.append(_render_checklist_body(note_id, _extract_checklist_items(note)))
    else:
        raw_body = note.get("body")
        if isinstance(raw_body, str) and raw_body:
            body_children.append(
                html.P(raw_body, className="card-text mb-0", style={"whiteSpace": "pre-wrap"})
            )

    footer = dbc.CardFooter(
        html.Div(
            [
                dbc.Button(
                    "Bearbeiten",
                    id={"type": "edit-note-btn", "note_id": note_id},
                    color="secondary",
                    outline=True,
                    size="sm",
                ),
                dbc.Button(
                    "Löschen",
                    id={"type": "delete-note-btn", "note_id": note_id},
                    color="danger",
                    outline=True,
                    size="sm",
                ),
            ],
            className="d-flex justify-content-end gap-2",
        ),
        className="bg-transparent border-top-0 pt-0",
    )

    card = dbc.Card(
        [dbc.CardBody(body_children), footer],
        className="h-100 shadow-sm w-100",
    )
    return dbc.Col(card, xs=12, sm=6, lg=4, className="d-flex")


def render_notes_grid(notes: list[dict[str, Any]]) -> Component:
    """Render the note card grid or the German empty state when there are no notes."""
    if not notes:
        return html.Div(
            dbc.Card(
                dbc.CardBody(
                    html.P(EMPTY_STATE_TEXT, className="text-muted text-center mb-0"),
                    className="py-5",
                ),
                className="border-0 bg-light",
            ),
            className="my-4",
        )
    return html.Div(
        dbc.Row(
            [render_note_card(note) for note in notes],
            className="g-3",
        )
    )
