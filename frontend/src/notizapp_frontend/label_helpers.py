"""Pure draft-label and datalist helpers for the note editor (issues #77, #130).

All functions in this module are pure and strictly typed: they never mutate
their inputs and never import from ``notizapp_backend`` (ADR-0003). Unlike
``draft_helpers``, :func:`build_label_datalist_options` returns
``dash.html.Option`` components, but the module holds no Dash runtime state,
so the label rules stay unit-testable without a running Dash app.

The validation limits mirror the backend service ``normalize_label_names``:
at most :data:`MAX_LABELS_PER_NOTE` distinct labels per note, each at most
:data:`MAX_LABEL_LENGTH` characters after trimming, deduplicated
case-insensitively. User-facing error messages are German.

The suggestion helpers (:func:`suggest_labels`, :func:`has_exact_label_match`,
:func:`canonical_label_name`) power deterministic client-side label
autocomplete: matching always normalizes via ``.strip().casefold()``.
"""

import difflib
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
    "canonical_label_name",
    "has_exact_label_match",
    "remove_draft_label",
    "suggest_labels",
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


def _normalize_label(value: str) -> str:
    """Return the canonical comparison form: trimmed and case-folded."""
    return value.strip().casefold()


def has_exact_label_match(query: str, known_labels: list[str]) -> bool:
    """Return whether ``query`` exactly matches any known label.

    The comparison ignores case and surrounding whitespace via
    ``.strip().casefold()``. An empty or whitespace-only query never matches,
    even if ``known_labels`` contains blank entries.
    """
    target = _normalize_label(query)
    if not target:
        return False
    return any(_normalize_label(label) == target for label in known_labels)


def canonical_label_name(query: str, known_labels: list[str]) -> str:
    """Return the existing label casing for ``query`` or the trimmed input.

    When ``query`` matches a known label case-insensitively (see
    :func:`has_exact_label_match`), the first such known label is returned
    verbatim so the user's typing converges onto the existing spelling.
    Otherwise the trimmed ``query`` is returned unchanged.
    """
    target = _normalize_label(query)
    if target:
        for label in known_labels:
            if _normalize_label(label) == target:
                return label
    return query.strip()


def suggest_labels(
    query: str,
    known_labels: list[str],
    selected_labels: list[str],
    limit: int = 6,
) -> list[str]:
    """Return deterministic label suggestions for the typed ``query``.

    Matching normalizes every comparison via ``.strip().casefold()``:

    * Already-selected labels (``selected_labels``) are excluded.
    * An empty or whitespace-only ``query`` returns up to ``limit`` unselected
      known labels in case-insensitive alphabetical order.
    * Otherwise suggestions are ranked in tiers: prefix matches first, then
      substring matches, then fuzzy matches from
      :func:`difflib.get_close_matches` (``cutoff=0.6``, only when the
      normalized query is at least two characters long). The prefix and
      substring tiers are ordered case-insensitively alphabetically, while
      the fuzzy tier preserves the similarity-descending order of
      :func:`difflib.get_close_matches`.
    * Results are deduplicated case-insensitively (keeping the first known
      spelling) and capped at ``limit`` entries. Original label casing is
      preserved. Neither input list is mutated.
    """
    if limit <= 0:
        return []

    selected = {_normalize_label(label) for label in selected_labels}
    candidates: list[str] = []
    seen: set[str] = set()
    for label in known_labels:
        normalized = _normalize_label(label)
        if not normalized or normalized in seen or normalized in selected:
            continue
        seen.add(normalized)
        candidates.append(label)

    if not candidates:
        return []

    normalized_query = _normalize_label(query)
    if not normalized_query:
        return sorted(candidates, key=_normalize_label)[:limit]

    alphabetical = sorted(candidates, key=_normalize_label)
    prefix_matches: list[str] = []
    substring_matches: list[str] = []
    for label in alphabetical:
        normalized_label = _normalize_label(label)
        if normalized_label.startswith(normalized_query):
            prefix_matches.append(label)
        elif normalized_query in normalized_label:
            substring_matches.append(label)
    ranked = [*prefix_matches, *substring_matches]

    normalized_by_label = {_normalize_label(label): label for label in alphabetical}
    already_ranked = {_normalize_label(label) for label in ranked}
    remaining = [key for key in normalized_by_label if key not in already_ranked]
    if len(normalized_query) >= 2 and remaining:
        # ``difflib.get_close_matches`` requires ``n > 0``, so the fuzzy tier
        # only runs while unranked candidates remain.
        fuzzy_matches = difflib.get_close_matches(
            normalized_query,
            remaining,
            n=len(remaining),
            cutoff=0.6,
        )
        ranked.extend(normalized_by_label[match] for match in fuzzy_matches)

    return ranked[:limit]
