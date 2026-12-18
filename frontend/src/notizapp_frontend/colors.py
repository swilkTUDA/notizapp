"""5-color note palette with German labels and hex lookup helpers (issue #75).

Single source of truth for note card backgrounds and the editor color selector,
so both share identical German labels and hex codes. Pure Python with no
backend imports (ADR-0003).
"""

__all__ = [
    "DEFAULT_NOTE_COLOR",
    "NOTE_COLORS",
    "NOTE_COLOR_HEX",
    "color_options",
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
)

# Color key -> hex background, derived from NOTE_COLORS.
NOTE_COLOR_HEX: dict[str, str] = {key: hex_code for key, _label, hex_code in NOTE_COLORS}

_FALLBACK_HEX = "#ffffff"


def color_options() -> list[dict[str, str]]:
    """Return the palette as ``{"label": ..., "value": ...}`` dicts for ``dbc.RadioItems``.

    The options follow the exact :data:`NOTE_COLORS` order.
    """
    return [{"label": label, "value": key} for key, label, _hex_code in NOTE_COLORS]


def note_background_color(color: str | None) -> str:
    """Return the hex background for ``color``.

    Falls back to ``"#ffffff"`` for ``None`` or unknown color keys.
    """
    if color is None:
        return _FALLBACK_HEX
    return NOTE_COLOR_HEX.get(color, _FALLBACK_HEX)
