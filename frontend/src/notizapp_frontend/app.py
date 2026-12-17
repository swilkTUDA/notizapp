"""Dash application factory and local entry point."""

import os
from typing import Any

import dash_bootstrap_components as dbc
from dash import Dash

from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.callbacks import register_callbacks
from notizapp_frontend.layout import build_layout


def create_app(client: NotizappClient) -> Dash:
    """Build the Dash app wired to `client`."""
    app = Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP], title="Notizapp")

    def health() -> tuple[dict[str, str], int]:
        return {"status": "ok"}, 200

    app.server.add_url_rule("/health", "health", health, methods=["GET"])
    app.layout = build_layout()
    register_callbacks(app, client)
    return app


def create_server() -> Any:
    """Create the WSGI server instance configured from `NOTIZAPP_BACKEND_URL`."""
    backend_url = os.environ.get("NOTIZAPP_BACKEND_URL", "http://127.0.0.1:8001")
    return create_app(NotizappClient(backend_url)).server


server: Any = create_server()


def main() -> None:
    """Run the development server."""
    backend_url = os.environ.get("NOTIZAPP_BACKEND_URL", "http://127.0.0.1:8001")
    create_app(NotizappClient(backend_url)).run(host="127.0.0.1", port=8050, debug=False)


if __name__ == "__main__":
    main()
