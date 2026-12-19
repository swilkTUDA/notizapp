"""Tests for the frontend 8-color note palette module (issue #132)."""

import ast
import inspect
import re
from pathlib import Path

import pytest

import notizapp_frontend.colors as colors
from notizapp_frontend.colors import (
    DEFAULT_NOTE_COLOR,
    NOTE_COLOR_HEX,
    NOTE_COLORS,
    color_label,
    color_options,
    color_palette,
    note_background_color,
)

EXPECTED_PALETTE: list[tuple[str, str, str]] = [
    ("default", "Standard", "#ffffff"),
    ("yellow", "Gelb", "#fff9c4"),
    ("green", "Grün", "#dcedc8"),
    ("blue", "Blau", "#bbdefb"),
    ("pink", "Rosa", "#f8bbd0"),
    ("orange", "Orange", "#ffe0b2"),
    ("purple", "Lila", "#e1bee7"),
    ("teal", "Türkis", "#b2dfdb"),
]

EXPECTED_HEX: dict[str, str] = {key: hex_code for key, _label, hex_code in EXPECTED_PALETTE}


def test_note_colors_and_color_palette_define_exact_eight_entries() -> None:
    assert list(NOTE_COLORS) == EXPECTED_PALETTE
    assert color_palette() == tuple(EXPECTED_PALETTE)
    assert isinstance(color_palette(), tuple)
    assert len(color_palette()) == 8
    assert [key for key, _label, _hex_code in color_palette()] == [
        "default",
        "yellow",
        "green",
        "blue",
        "pink",
        "orange",
        "purple",
        "teal",
    ]


def test_palette_labels_and_hex_codes_are_valid_and_distinct() -> None:
    labels = [label for _key, label, _hex_code in color_palette()]
    assert all(label.strip() for label in labels)
    assert len(set(labels)) == 8
    hex_codes = [hex_code for _key, _label, hex_code in color_palette()]
    assert all(re.fullmatch(r"#[0-9a-f]{6}", hex_code) for hex_code in hex_codes)
    assert len(set(hex_codes)) == 8


def test_default_note_color_is_first_palette_entry() -> None:
    assert DEFAULT_NOTE_COLOR == "default"
    assert color_palette()[0] == ("default", "Standard", "#ffffff")


def test_note_color_hex_maps_every_key_to_its_hex() -> None:
    assert NOTE_COLOR_HEX == EXPECTED_HEX


def test_color_options_returns_eight_german_options_in_palette_order() -> None:
    assert color_options() == [
        {"label": "Standard", "value": "default"},
        {"label": "Gelb", "value": "yellow"},
        {"label": "Grün", "value": "green"},
        {"label": "Blau", "value": "blue"},
        {"label": "Rosa", "value": "pink"},
        {"label": "Orange", "value": "orange"},
        {"label": "Lila", "value": "purple"},
        {"label": "Türkis", "value": "teal"},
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


@pytest.mark.parametrize("color", [None, "", "unknown", "invalid", "YELLOW"])
def test_note_background_color_falls_back_to_white(color: str | None) -> None:
    assert note_background_color(color) == "#ffffff"


@pytest.mark.parametrize(
    ("color_key", "expected_label"),
    [(key, label) for key, label, _hex_code in EXPECTED_PALETTE],
)
def test_color_label_returns_german_label_for_valid_keys(
    color_key: str, expected_label: str
) -> None:
    assert color_label(color_key) == expected_label


@pytest.mark.parametrize("color", [None, "", "unknown", "invalid", "YELLOW"])
def test_color_label_falls_back_to_standard(color: str | None) -> None:
    assert color_label(color) == "Standard"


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
