"""Page layout."""

import dash_bootstrap_components as dbc
from dash import html


def build_layout() -> dbc.Container:
    """Return the page layout (placeholder until the layout story lands)."""
    return dbc.Container([html.H1("Notizen")], className="py-4")
