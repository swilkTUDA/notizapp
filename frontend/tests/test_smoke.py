from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.app import create_app


def test_create_app_has_title_and_layout() -> None:
    app = create_app(NotizappClient("http://backend.test/"))
    assert app.title == "Notizapp"
    assert app.layout is not None


def test_client_strips_trailing_slash() -> None:
    assert NotizappClient("http://backend.test/").base_url == "http://backend.test"
