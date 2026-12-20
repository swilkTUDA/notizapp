"""Smoke tests for full Dash app assembly and callback registration."""

from collections.abc import Callable

import httpx
import pytest
from dash import Dash

from notizapp_frontend import callbacks as callbacks_module
from notizapp_frontend.api_client import NotizappClient
from notizapp_frontend.app import create_app, server


def _make_fake_client() -> NotizappClient:
    """Build a `NotizappClient` that never performs live network I/O."""
    return NotizappClient(
        "http://backend.test/",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=[])),
    )


def _collect_layout_text(node: object) -> list[str]:
    """Return every plain-string text node inside a Dash component tree."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, (list, tuple)):
        texts: list[str] = []
        for item in node:
            texts.extend(_collect_layout_text(item))
        return texts
    children = getattr(node, "children", None)
    if children is None:
        return []
    return _collect_layout_text(children)


def _collect_static_component_ids(node: object) -> set[str]:
    """Return all string component IDs mounted in a Dash component tree."""
    ids: set[str] = set()
    if isinstance(node, (list, tuple)):
        for item in node:
            ids |= _collect_static_component_ids(item)
        return ids
    comp_id = getattr(node, "id", None)
    if isinstance(comp_id, str):
        ids.add(comp_id)
    children = getattr(node, "children", None)
    if children is not None:
        ids |= _collect_static_component_ids(children)
    return ids


def _output_component_ids(output: str) -> set[str]:
    """Extract static (non-pattern-matching) component IDs from an output string."""
    ids: set[str] = set()
    stripped = output
    if stripped.startswith(".."):
        stripped = stripped[2:]
    if stripped.endswith(".."):
        stripped = stripped[:-2]
    for entry in stripped.split("..."):
        if entry.startswith("{"):
            continue
        component_id = entry.split(".", 1)[0].split("@", 1)[0]
        if component_id:
            ids.add(component_id)
    return ids


def _extract_static_callback_ids(callback_map: dict[str, dict[str, object]]) -> set[str]:
    """Return all static component IDs referenced by registered callbacks."""
    ids: set[str] = set()
    for definition in callback_map.values():
        for key in ("inputs", "state"):
            dependencies = definition.get(key)
            if not isinstance(dependencies, (list, tuple)):
                continue
            for dependency in dependencies:
                if not isinstance(dependency, dict):
                    continue
                dep_id = dependency.get("id")
                if isinstance(dep_id, str) and not dep_id.lstrip().startswith("{"):
                    ids.add(dep_id)
        output = definition.get("output")
        if isinstance(output, str):
            ids |= _output_component_ids(output)
    return ids


def test_create_app_has_title_and_layout() -> None:
    app = create_app(_make_fake_client())
    assert app.title == "Notizapp"
    assert app.layout is not None

    texts = _collect_layout_text(app.layout)
    joined = " ".join(texts)
    assert "Notizapp" in joined
    assert "Neue Textnotiz" in joined
    assert "Neue Checkliste" in joined


def test_create_app_registers_callbacks_without_conflicts() -> None:
    app = create_app(_make_fake_client())
    assert len(app.callback_map) >= 5

    layout_ids = _collect_static_component_ids(app.layout)
    referenced_ids = _extract_static_callback_ids(app.callback_map)
    assert referenced_ids <= layout_ids


def test_register_callbacks_delegates_to_all_five_modules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, tuple[object, ...]]] = []

    def _recorder(name: str) -> Callable[..., None]:
        def _record(*args: object) -> None:
            calls.append((name, args))

        return _record

    monkeypatch.setattr(callbacks_module, "register_list_callbacks", _recorder("list"))
    monkeypatch.setattr(callbacks_module, "register_draft_callbacks", _recorder("draft"))
    monkeypatch.setattr(callbacks_module, "register_editor_open_callback", _recorder("editor_open"))
    monkeypatch.setattr(callbacks_module, "register_editor_save_callback", _recorder("editor_save"))
    monkeypatch.setattr(callbacks_module, "register_delete_callbacks", _recorder("delete"))

    app = Dash(__name__)
    client = _make_fake_client()
    callbacks_module.register_callbacks(app, client)

    assert calls == [
        ("list", (app, client)),
        ("draft", (app,)),
        ("editor_open", (app,)),
        ("editor_save", (app, client)),
        ("delete", (app, client)),
    ]


def test_client_strips_trailing_slash() -> None:
    assert NotizappClient("http://backend.test/").base_url == "http://backend.test"


def test_version_route_reports_the_image_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    monkeypatch.setenv("GIT_SHA", "deadbeef")
    app_server = create_app(_make_fake_client()).server

    response = app_server.test_client().get("/version")

    assert response.status_code == 200
    assert response.get_json() == {
        "service": "notizapp-frontend",
        "version": "1.2.3",
        "revision": "deadbeef",
    }


def test_health_route_and_wsgi_server() -> None:
    resp = create_app(NotizappClient("http://backend.test")).server.test_client().get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}
    assert server is not None  # gunicorn entry point `notizapp_frontend.app:server`


_EXPECTED_SECURITY_HEADERS = {
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


@pytest.mark.parametrize("path", ["/", "/_dash-layout", "/health", "/version"])
def test_security_headers_are_sent_on_pages_and_dash_routes(path: str) -> None:
    """Every frontend route sends the four browser hardening headers."""
    response = create_app(_make_fake_client()).server.test_client().get(path)

    assert response.status_code == 200
    for header, value in _EXPECTED_SECURITY_HEADERS.items():
        assert response.headers[header] == value, f"{header} missing on {path}"


def test_security_headers_are_sent_on_error_responses() -> None:
    """Error and fallback responses are hardened too, so they cannot be framed.

    Dash serves its SPA index (200) for unknown paths instead of a 404; the
    hook covers that fallback and real error statuses (e.g. 405 below).
    """
    response = create_app(_make_fake_client()).server.test_client().get("/does-not-exist")

    assert response.status_code in (200, 404)
    for header, value in _EXPECTED_SECURITY_HEADERS.items():
        assert response.headers[header] == value


def test_security_headers_are_sent_on_non_get_requests() -> None:
    """The hook covers non-GET verbs; POST to the GET-only /health yields 405."""
    response = create_app(_make_fake_client()).server.test_client().post("/health")

    assert response.status_code == 405
    for header, value in _EXPECTED_SECURITY_HEADERS.items():
        assert response.headers[header] == value


def test_content_security_policy_has_no_additional_directives() -> None:
    """Only `frame-ancestors`: Dash needs inline scripts and a CDN Bootstrap theme."""
    response = create_app(_make_fake_client()).server.test_client().get("/")

    assert response.headers["Content-Security-Policy"] == "frame-ancestors 'none'"
