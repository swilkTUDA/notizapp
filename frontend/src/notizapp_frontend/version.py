"""Semantic version of the running Notizapp frontend.

Single source: `version` in the repository's root `pyproject.toml` (the package's own
`pyproject.toml` must match it; `backend/tests/test_version.py` checks that). The
factory's `app-deploy` bakes the version and commit into the image as `APP_VERSION` /
`GIT_SHA`; outside a factory-built image the installed package metadata answers.
"""

from __future__ import annotations

import os
from importlib.metadata import PackageNotFoundError, version

DISTRIBUTION = "notizapp-frontend"
UNKNOWN_VERSION = "0.0.0+unknown"


def app_version() -> str:
    """`APP_VERSION` from the image, else the installed distribution's version."""
    baked = os.environ.get("APP_VERSION", "").strip()
    if baked:
        return baked
    try:
        return version(DISTRIBUTION)
    except PackageNotFoundError:
        return UNKNOWN_VERSION


def git_revision() -> str | None:
    """Commit the image was built from (`GIT_SHA`), if known."""
    return os.environ.get("GIT_SHA", "").strip() or None
