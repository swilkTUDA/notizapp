"""Typed HTTP client for the Notizapp backend."""


class NotizappClient:
    """Client for the backend API at `base_url`."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
