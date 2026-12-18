"""Dash callback registrations."""

from dash import Dash

from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.callbacks_delete import register_delete_callbacks
from notizapp_frontend.callbacks_draft import register_draft_callbacks
from notizapp_frontend.callbacks_editor_open import register_editor_open_callback
from notizapp_frontend.callbacks_editor_save import register_editor_save_callback
from notizapp_frontend.callbacks_labels import register_label_callbacks
from notizapp_frontend.callbacks_list import register_list_callbacks


def register_callbacks(app: Dash, client: NotizappClient) -> None:
    """Register all frontend callbacks on `app`."""
    register_list_callbacks(app, client)
    register_draft_callbacks(app)
    register_label_callbacks(app)
    register_editor_open_callback(app)
    register_editor_save_callback(app, client)
    register_delete_callbacks(app, client)
