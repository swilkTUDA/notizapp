"""Dash callback registrations."""

from dash import Dash

from notizapp_frontend.api_client import NotizappClient


def register_callbacks(app: Dash, client: NotizappClient) -> None:
    """Register all callbacks on `app` (none yet)."""
