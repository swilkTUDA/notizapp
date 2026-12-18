"""Tests for the frontend 5-color note palette module (issue #75)."""

import ast
import inspect
from pathlib import Path

import pytest

import notizapp_frontend.colors as colors
from notizapp_frontend.colors import (
    DEFAULT_NOTE_COLOR,
    NOTE_COLOR_HEX,
    NOTE_COLORS,
    color_options,
    note_background_color,
)

EXPECTED_PALETTE: list[tuple[str, str, str]] = [
    ("default", "Standard", "#ffffff"),
    ("yellow", "Gelb", "#fff9c4"),
    ("green", "Grün", "#dcedc8"),
    ("blue", "Blau", "#bbdefb"),
    ("pink", "Rosa", "#f8bbd0"),
]

EXPECTED_HEX: dict[str, str] = {key: hex_code for key, _label, hex_code in EXPECTED_PALETTE}


def test_note_colors_defines_exact_five_palette_entries() -> None:
    assert list(NOTE_COLORS) == EXPECTED_PALETTE
    assert len(NOTE_COLORS) == 5


def test_default_note_color_is_first_palette_entry() -> None:
    assert DEFAULT_NOTE_COLOR == "default"
    assert NOTE_COLORS[0][0] == DEFAULT_NOTE_COLOR


def test_note_color_hex_maps_every_key_to_its_hex() -> None:
    assert NOTE_COLOR_HEX == EXPECTED_HEX


def test_color_options_returns_five_german_options_in_palette_order() -> None:
    assert color_options() == [
        {"label": "Standard", "value": "default"},
        {"label": "Gelb", "value": "yellow"},
        {"label": "Grün", "value": "green"},
        {"label": "Blau", "value": "blue"},
        {"label": "Rosa", "value": "pink"},
    ]


def test_color_options_structure_is_radio_items_ready() -> None:
    for option in color_options():
        assert set(option) == {"label", "value"}
        assert isinstance(option["label"], str)
        assert isinstance(option["value"], str)


def test_color_options_returns_fresh_dicts_on_each_call() -> None:
    options = color_options()
    options[0]["label"] = "geändert"
    assert color_options()[0]["label"] == "Standard"


@pytest.mark.parametrize(
    ("color_key", "hex_code"),
    [(key, hex_code) for key, _label, hex_code in EXPECTED_PALETTE],
)
def test_note_background_color_returns_exact_hex_for_valid_keys(
    color_key: str, hex_code: str
) -> None:
    assert note_background_color(color_key) == hex_code


@pytest.mark.parametrize("color", [None, "invalid"])
def test_note_background_color_falls_back_to_white(color: str | None) -> None:
    assert note_background_color(color) == "#ffffff"


def test_colors_has_zero_backend_imports() -> None:
    source = inspect.getsource(colors)
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("notizapp_backend")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert not module.startswith("notizapp_backend")
    # Sanity check: the source file actually exists on disk at the expected path.
    module_path = Path(colors.__file__).resolve()
    assert module_path == Path(__file__).parents[1] / "src" / "notizapp_frontend" / "colors.py"
