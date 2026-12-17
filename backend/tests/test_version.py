"""The app's semantic version: one value in every pyproject, overridable by the image."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from notizapp_backend import version as backend_version

ROOT = Path(__file__).resolve().parents[2]
SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)


def _version(pyproject: Path) -> str:
    return str(tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"])


def test_root_version_is_semantic() -> None:
    assert SEMVER.match(_version(ROOT / "pyproject.toml"))


@pytest.mark.parametrize("package", ["backend", "frontend"])
def test_every_package_carries_the_root_version(package: str) -> None:
    assert _version(ROOT / package / "pyproject.toml") == _version(ROOT / "pyproject.toml")


def test_image_version_wins_over_package_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_VERSION", "9.8.7")
    monkeypatch.setenv("GIT_SHA", "abc123")
    assert backend_version.app_version() == "9.8.7"
    assert backend_version.git_revision() == "abc123"


def test_without_image_version_the_installed_package_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("APP_VERSION", raising=False)
    monkeypatch.delenv("GIT_SHA", raising=False)
    assert backend_version.app_version() == _version(ROOT / "backend" / "pyproject.toml")
    assert backend_version.git_revision() is None


def test_version_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    monkeypatch.setenv("GIT_SHA", "deadbeef")
    assert client.get("/version").json() == {
        "service": "notizapp-backend",
        "version": "1.2.3",
        "revision": "deadbeef",
    }
