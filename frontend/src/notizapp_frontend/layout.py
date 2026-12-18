"""Page layout for the Notizapp Dash frontend."""

import dash_bootstrap_components as dbc
from dash import dcc, html

from notizapp_frontend.components import build_error_banner
from notizapp_frontend.modals import build_delete_modal, build_editor_modal


def build_layout() -> dbc.Container:
    """Build the German Notizapp start page layout, state stores, and modals."""
    stores = [
        dcc.Store(id="notes-store", data=[]),
        dcc.Store(id="error-store", data=None),
        dcc.Store(id="refresh-trigger", data=0),
        dcc.Store(
            id="editor-modal-store",
            data={
                "open": False,
                "mode": "create",
                "note_type": "text",
                "note_id": None,
            },
        ),
        dcc.Store(id="draft-items-store", data=[]),
        dcc.Store(id="delete-target-store", data=None),
        dcc.Store(id="draft-labels-store", data=[]),
        dcc.Store(id="available-labels-store", data=[]),
    ]

    header = dbc.Row(
        [
            dbc.Col(
                html.H1("Notizapp", className="mb-0"),
                xs=12,
                md="auto",
            ),
            dbc.Col(
                html.Div(
                    [
                        dbc.Button(
                            "Neue Textnotiz",
                            id="new-text-note-btn",
                            color="primary",
                            n_clicks=0,
                        ),
                        dbc.Button(
                            "Neue Checkliste",
                            id="new-checklist-btn",
                            color="secondary",
                            n_clicks=0,
                        ),
                    ],
                    className="d-flex flex-wrap gap-2 justify-content-md-end",
                ),
                xs=12,
                md=True,
            ),
        ],
        className="align-items-center g-3 mb-4",
    )

    toolbar = dbc.Row(
        [
            dbc.Col(
                dbc.Input(
                    id="global-search-input",
                    type="search",
                    debounce=True,
                    placeholder="Notizen durchsuchen",
                ),
                xs=12,
                md=6,
            ),
            dbc.Col(
                dcc.Dropdown(
                    id="global-label-filter",
                    options=[],
                    value=None,
                    clearable=True,
                    placeholder="Nach Label filtern",
                ),
                xs=12,
                md=6,
            ),
        ],
        className="align-items-center g-3 mb-4",
    )

    return dbc.Container(
        [
            *stores,
            header,
            toolbar,
            build_error_banner(),
            html.Div(id="notes-grid-container"),
            build_editor_modal(),
            build_delete_modal(),
        ],
        className="py-4",
    )
