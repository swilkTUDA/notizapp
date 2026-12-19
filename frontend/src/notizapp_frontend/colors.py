"""8-color note palette with German labels and hex lookup helpers (issue #132).

Single source of truth for note card backgrounds, filters, and the editor
color picker, so all of them share identical German labels and hex codes.
Pure Python with no backend imports (ADR-0003).
"""

__all__ = [
    "DEFAULT_NOTE_COLOR",
    "NOTE_COLORS",
    "NOTE_COLOR_HEX",
    "color_label",
    "color_options",
    "color_palette",
    "note_background_color",
]

DEFAULT_NOTE_COLOR = "default"

# Ordered palette entries: (color key, German label, hex background).
NOTE_COLORS: tuple[tuple[str, str, str], ...] = (
    ("default", "Standard", "#ffffff"),
    ("yellow", "Gelb", "#fff9c4"),
    ("green", "Grün", "#dcedc8"),
    ("blue", "Blau", "#bbdefb"),
    ("pink", "Rosa", "#f8bbd0"),
    ("orange", "Orange", "#ffe0b2"),
    ("purple", "Lila", "#e1bee7"),
    ("teal", "Türkis", "#b2dfdb"),
)

# Color key -> hex background, derived from NOTE_COLORS.
NOTE_COLOR_HEX: dict[str, str] = {key: hex_code for key, _label, hex_code in NOTE_COLORS}

# Color key -> German label, derived from NOTE_COLORS.
_NOTE_COLOR_LABELS: dict[str, str] = {key: label for key, label, _hex_code in NOTE_COLORS}

_FALLBACK_HEX: str = NOTE_COLOR_HEX[DEFAULT_NOTE_COLOR]
_FALLBACK_LABEL: str = _NOTE_COLOR_LABELS[DEFAULT_NOTE_COLOR]


def color_palette() -> tuple[tuple[str, str, str], ...]:
    """Return the immutable 8-entry palette as ``(key, german_label, hex_color)`` tuples."""
    return NOTE_COLORS


def color_label(color: str | None) -> str:
    """Return the German display label for ``color``.

    Falls back to ``"Standard"`` for ``None`` or unknown color keys.
    """
    if color is None:
        return _FALLBACK_LABEL
    return _NOTE_COLOR_LABELS.get(color, _FALLBACK_LABEL)


def color_options() -> list[dict[str, str]]:
    """Return the palette as ``{"label": ..., "value": ...}`` dicts for ``dbc.RadioItems``.

    The options follow the exact :data:`NOTE_COLORS` order and are fresh
    mutable dicts on every call.
    """
    return [{"label": label, "value": key} for key, label, _hex_code in color_palette()]


def note_background_color(color: str | None) -> str:
    """Return the hex background for ``color``.

    Falls back to ``"#ffffff"`` for ``None`` or unknown color keys.
    """
    if color is None:
        return _FALLBACK_HEX
    return NOTE_COLOR_HEX.get(color, _FALLBACK_HEX)
