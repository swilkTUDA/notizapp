"""German Dash Bootstrap modal components and draft item/label renderers."""

from typing import Any

import dash_bootstrap_components as dbc
from dash import dcc, html

from notizapp_frontend.colors import DEFAULT_NOTE_COLOR, color_options


def build_editor_modal() -> dbc.Modal:
    """Return the German create/edit modal for notes and checklists."""
    return dbc.Modal(
        id="editor-modal",
        is_open=False,
        centered=True,
        size="lg",
        children=[
            dbc.ModalHeader(dbc.ModalTitle("Neue Notiz", id="editor-modal-title")),
            dbc.ModalBody(
                [
                    dbc.Alert(
                        id="editor-error-alert",
                        color="danger",
                        is_open=False,
                        className="mb-3",
                    ),
                    dbc.Input(
                        id="editor-title-input",
                        type="text",
                        placeholder="Titel (optional)",
                        maxLength=200,
                        className="mb-3",
                    ),
                    html.Div(
                        id="editor-body-wrapper",
                        children=[
                            dbc.Textarea(
                                id="editor-body-input",
                                placeholder="Notizinhalt eingeben",
                                rows=6,
                                className="mb-3",
                            )
                        ],
                    ),
                    html.Div(
                        id="editor-checklist-wrapper",
                        style={"display": "none"},
                        children=[
                            html.Div(id="editor-checklist-items", className="mb-2"),
                            dbc.Button(
                                "Eintrag hinzufügen",
                                id="add-draft-item-btn",
                                color="secondary",
                                outline=True,
                                size="sm",
                                type="button",
                                n_clicks=0,
                            ),
                        ],
                    ),
                    html.Div(
                        className="mt-3 mb-3",
                        children=[
                            dbc.Label(
                                "Farbe",
                                html_for="editor-color-input",
                                className="form-label fw-semibold d-block",
                            ),
                            dbc.RadioItems(
                                id="editor-color-input",
                                options=color_options(),
                                value=DEFAULT_NOTE_COLOR,
                                inline=True,
                            ),
                        ],
                    ),
                    html.Div(
                        className="mb-2",
                        children=[
                            dbc.Label(
                                "Labels",
                                html_for="editor-label-input",
                                className="form-label fw-semibold d-block",
                            ),
                            html.Datalist(id="editor-label-datalist", children=[]),
                            dbc.InputGroup(
                                className="mb-2",
                                children=[
                                    dcc.Input(
                                        id="editor-label-input",
                                        type="text",
                                        value="",
                                        list="editor-label-datalist",
                                        placeholder="Label hinzufügen",
                                        className="form-control",
                                        maxLength=50,
                                        n_submit=0,
                                    ),
                                    dbc.Button(
                                        "Hinzufügen",
                                        id="editor-add-label-btn",
                                        color="secondary",
                                        outline=True,
                                        type="button",
                                        n_clicks=0,
                                    ),
                                ],
                            ),
                            html.Div(
                                id="editor-label-feedback",
                                className="text-danger small mb-2",
                            ),
                            html.Div(
                                id="editor-labels-container",
                                className="d-flex flex-wrap gap-2",
                                children=[],
                            ),
                        ],
                    ),
                ]
            ),
            dbc.ModalFooter(
                [
                    dbc.Button(
                        "Abbrechen",
                        id="editor-cancel-btn",
                        color="secondary",
                        outline=True,
                        type="button",
                        n_clicks=0,
                    ),
                    dbc.Button(
                        "Speichern",
                        id="editor-save-btn",
                        color="primary",
                        type="button",
                        n_clicks=0,
                    ),
                ]
            ),
        ],
    )


def build_delete_modal() -> dbc.Modal:
    """Return the German delete confirmation modal."""
    return dbc.Modal(
        id="delete-modal",
        is_open=False,
        centered=True,
        children=[
            dbc.ModalHeader(dbc.ModalTitle("Notiz wirklich löschen?")),
            dbc.ModalBody("Diese Aktion kann nicht rückgängig gemacht werden."),
            dbc.ModalFooter(
                [
                    dbc.Button(
                        "Abbrechen",
                        id="delete-cancel-btn",
                        color="secondary",
                        outline=True,
                        type="button",
                        n_clicks=0,
                    ),
                    dbc.Button(
                        "Löschen",
                        id="delete-confirm-btn",
                        color="danger",
                        type="button",
                        n_clicks=0,
                    ),
                ]
            ),
        ],
    )


def render_draft_items(items: list[dict[str, Any]]) -> list[dbc.InputGroup]:
    """Render draft checklist item rows with pattern-matching IDs."""
    rows: list[dbc.InputGroup] = []
    last_index = len(items) - 1
    for index, item in enumerate(items):
        raw_text = item.get("text")
        text = "" if raw_text is None else str(raw_text)
        is_checked = bool(item.get("is_checked", False))
        rows.append(
            dbc.InputGroup(
                className="mb-2",
                children=[
                    dbc.InputGroupText(
                        dbc.Checkbox(
                            id={"type": "draft-item-check", "index": index},
                            value=is_checked,
                        )
                    ),
                    dbc.Input(
                        id={"type": "draft-item-text", "index": index},
                        type="text",
                        value=text,
                        placeholder="Eintrag eingeben",
                    ),
                    dbc.Button(
                        "↑",
                        id={"type": "draft-item-up", "index": index},
                        color="secondary",
                        outline=True,
                        size="sm",
                        type="button",
                        disabled=index == 0,
                        title="Nach oben",
                        n_clicks=0,
                    ),
                    dbc.Button(
                        "↓",
                        id={"type": "draft-item-down", "index": index},
                        color="secondary",
                        outline=True,
                        size="sm",
                        type="button",
                        disabled=index == last_index,
                        title="Nach unten",
                        n_clicks=0,
                    ),
                    dbc.Button(
                        "✕",
                        id={"type": "draft-item-remove", "index": index},
                        color="danger",
                        outline=True,
                        size="sm",
                        type="button",
                        title="Entfernen",
                        n_clicks=0,
                    ),
                ],
            )
        )
    return rows


def render_draft_labels(labels: list[str]) -> list[dbc.Badge]:
    """Render removable draft label chips with pattern-matching remove buttons."""
    chips: list[dbc.Badge] = []
    for idx, label in enumerate(labels):
        chips.append(
            dbc.Badge(
                color="light",
                text_color="dark",
                pill=True,
                className="border d-inline-flex align-items-center gap-1 px-2 py-1",
                children=[
                    html.Span(label),
                    html.Button(
                        "✕",
                        id={"type": "remove-draft-label-btn", "index": idx},
                        type="button",
                        n_clicks=0,
                        title=f"Label {label} entfernen",
                        className="border-0 bg-transparent p-0 ms-1 text-secondary",
                    ),
                ],
            )
        )
    return chips
