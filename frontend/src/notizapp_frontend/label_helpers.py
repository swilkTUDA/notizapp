"""Pure draft-label and datalist helpers for the note editor (issue #77).

All functions in this module are pure and strictly typed: they never mutate
their inputs and never import from ``notizapp_backend`` (ADR-0003). Unlike
``draft_helpers``, :func:`build_label_datalist_options` returns
``dash.html.Option`` components, but the module holds no Dash runtime state,
so the label rules stay unit-testable without a running Dash app.

The validation limits mirror the backend service ``normalize_label_names``:
at most :data:`MAX_LABELS_PER_NOTE` distinct labels per note, each at most
:data:`MAX_LABEL_LENGTH` characters after trimming, deduplicated
case-insensitively. User-facing error messages are German.
"""

from typing import Final

from dash import html

__all__ = [
    "LABEL_NAME_EMPTY_ERROR",
    "LABEL_NAME_TOO_LONG_ERROR",
    "MAX_LABELS_PER_NOTE",
    "MAX_LABELS_PER_NOTE_ERROR",
    "MAX_LABEL_LENGTH",
    "add_draft_label",
    "build_label_datalist_options",
    "remove_draft_label",
]

MAX_LABELS_PER_NOTE: Final[int] = 5
MAX_LABEL_LENGTH: Final[int] = 50

LABEL_NAME_EMPTY_ERROR: Final[str] = "Bitte geben Sie einen Label-Namen ein."
LABEL_NAME_TOO_LONG_ERROR: Final[str] = (
    f"Labels dürfen maximal {MAX_LABEL_LENGTH} Zeichen lang sein."
)
MAX_LABELS_PER_NOTE_ERROR: Final[str] = (
    f"Eine Notiz darf maximal {MAX_LABELS_PER_NOTE} Labels enthalten."
)


def add_draft_label(labels: list[str], raw_name: str) -> tuple[list[str], str | None]:
    """Validate ``raw_name`` and append it to a copy of ``labels``.

    Returns ``(new_labels, None)`` when the trimmed name is valid and not a
    case-insensitive duplicate of an existing label. Otherwise returns
    ``(unchanged_copy, German error message)`` when the trimmed input is
    blank, longer than :data:`MAX_LABEL_LENGTH` characters, or would exceed
    :data:`MAX_LABELS_PER_NOTE` labels.

    Duplicate detection runs before the limit check, so re-adding an existing
    label is a silent no-op (mirroring the backend's distinct-label counting).
    The input list is never mutated.
    """
    name = raw_name.strip()
    if not name:
        return (list(labels), LABEL_NAME_EMPTY_ERROR)
    if len(name) > MAX_LABEL_LENGTH:
        return (list(labels), LABEL_NAME_TOO_LONG_ERROR)
    if any(existing.lower() == name.lower() for existing in labels):
        return (list(labels), None)
    if len(labels) >= MAX_LABELS_PER_NOTE:
        return (list(labels), MAX_LABELS_PER_NOTE_ERROR)
    return ([*labels, name], None)


def remove_draft_label(labels: list[str], label_to_remove: str) -> list[str]:
    """Return a new list without the label matching ``label_to_remove``.

    The comparison ignores case. When no label matches, a copy of the input is
    returned; the input list is never mutated.
    """
    target = label_to_remove.lower()
    return [label for label in labels if label.lower() != target]


def build_label_datalist_options(
    available_labels: list[str],
    current_labels: list[str],
) -> list[html.Option]:
    """Return ``html.Option(value=name)`` datalist suggestions.

    Only labels from ``available_labels`` that are not already attached to the
    draft note (``current_labels``, compared case-insensitively) are included,
    preserving the order of ``available_labels``. Neither input is mutated.
    """
    attached = {label.lower() for label in current_labels}
    return [html.Option(value=name) for name in available_labels if name.lower() not in attached]
