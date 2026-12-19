"""Tests for pure draft-label and datalist helpers (issue #77)."""

import ast
from pathlib import Path

from dash import html

from notizapp_frontend.label_helpers import (
    LABEL_NAME_EMPTY_ERROR,
    LABEL_NAME_TOO_LONG_ERROR,
    MAX_LABEL_LENGTH,
    MAX_LABELS_PER_NOTE,
    MAX_LABELS_PER_NOTE_ERROR,
    add_draft_label,
    build_label_datalist_options,
    canonical_label_name,
    has_exact_label_match,
    remove_draft_label,
    suggest_labels,
)

LABEL_HELPERS_MODULE_PATH = (
    Path(__file__).parent.parent / "src" / "notizapp_frontend" / "label_helpers.py"
)


def test_constants_and_german_error_messages() -> None:
    assert MAX_LABELS_PER_NOTE == 5
    assert MAX_LABEL_LENGTH == 50
    assert LABEL_NAME_EMPTY_ERROR == "Bitte geben Sie einen Label-Namen ein."
    assert LABEL_NAME_TOO_LONG_ERROR == "Labels dürfen maximal 50 Zeichen lang sein."
    assert MAX_LABELS_PER_NOTE_ERROR == "Eine Notiz darf maximal 5 Labels enthalten."


def test_add_draft_label_trims_and_appends_immutably() -> None:
    labels = ["Arbeit"]
    before = list(labels)

    result, error = add_draft_label(labels, "  Urlaub  ")

    assert error is None
    assert result == ["Arbeit", "Urlaub"]
    # Purity: input list untouched and result is a new list object.
    assert labels == before
    assert result is not labels


def test_add_draft_label_rejects_blank_names() -> None:
    for raw_name in ("", "   ", "\t\n"):
        result, error = add_draft_label(["Arbeit"], raw_name)
        assert error == LABEL_NAME_EMPTY_ERROR
        assert result == ["Arbeit"]


def test_add_draft_label_rejects_names_longer_than_max_length() -> None:
    too_long = "x" * (MAX_LABEL_LENGTH + 1)
    result, error = add_draft_label([], f"  {too_long}  ")
    assert error == LABEL_NAME_TOO_LONG_ERROR
    assert result == []

    # Exactly MAX_LABEL_LENGTH characters after trimming is valid.
    at_limit = "y" * MAX_LABEL_LENGTH
    result, error = add_draft_label([], f"  {at_limit}  ")
    assert error is None
    assert result == [at_limit]


def test_add_draft_label_enforces_max_labels_per_note() -> None:
    labels = [f"Label-{index}" for index in range(MAX_LABELS_PER_NOTE)]
    before = list(labels)

    result, error = add_draft_label(labels, "Neu")
    assert error == MAX_LABELS_PER_NOTE_ERROR
    assert result == labels
    assert labels == before

    # One slot free: appending a sixth label to five-minus-one is valid.
    result, error = add_draft_label(labels[:-1], "Neu")
    assert error is None
    assert result == [*labels[:-1], "Neu"]


def test_add_draft_label_deduplicates_case_insensitively() -> None:
    labels = ["Arbeit", "Privat"]
    before = list(labels)

    result, error = add_draft_label(labels, "  ARBEIT ")

    assert error is None
    assert result == ["Arbeit", "Privat"]
    assert labels == before
    assert result is not labels


def test_add_draft_label_duplicate_at_limit_is_silent_noop() -> None:
    # Deduplication runs before the limit check: re-adding an existing label
    # never exceeds MAX_LABELS_PER_NOTE and stays error-free.
    labels = [f"Label-{index}" for index in range(MAX_LABELS_PER_NOTE)]

    result, error = add_draft_label(labels, "label-2")

    assert error is None
    assert result == labels


def test_remove_draft_label_removes_case_insensitively_immutably() -> None:
    labels = ["Arbeit", "Privat", "Urlaub"]
    before = list(labels)

    result = remove_draft_label(labels, "PRIVAT")

    assert result == ["Arbeit", "Urlaub"]
    # Purity: input list untouched and result is a new list object.
    assert labels == before
    assert result is not labels


def test_remove_draft_label_missing_label_returns_copy() -> None:
    labels = ["Arbeit"]
    before = list(labels)

    result = remove_draft_label(labels, "Fehlend")

    assert result == labels
    assert result is not labels
    assert labels == before

    assert remove_draft_label([], "Arbeit") == []


def test_build_label_datalist_options_filters_attached_labels_case_insensitively() -> None:
    available = ["Arbeit", "Privat", "Urlaub"]
    current = ["ARBEIT", "privat"]
    before_available = list(available)
    before_current = list(current)

    options = build_label_datalist_options(available, current)

    assert all(isinstance(option, html.Option) for option in options)
    assert [option.value for option in options] == ["Urlaub"]
    # Purity: neither input list is mutated.
    assert available == before_available
    assert current == before_current


def test_build_label_datalist_options_preserves_order_and_edge_cases() -> None:
    assert build_label_datalist_options([], ["Arbeit"]) == []
    assert build_label_datalist_options(["Arbeit"], ["arbeit"]) == []

    options = build_label_datalist_options(["Zwei", "Eins", "Drei"], [])
    assert [option.value for option in options] == ["Zwei", "Eins", "Drei"]


def test_suggest_labels_empty_query_returns_alphabetical_unselected_labels() -> None:
    known = ["Urlaub", "arbeit", "Privat", "Abenteuer"]

    # Empty and whitespace-only queries behave identically: case-insensitive
    # alphabetical order, selected labels excluded, capped at the default limit.
    assert suggest_labels("", known, ["arbeit"]) == ["Abenteuer", "Privat", "Urlaub"]
    assert suggest_labels("   ", known, []) == [
        "Abenteuer",
        "arbeit",
        "Privat",
        "Urlaub",
    ]


def test_suggest_labels_empty_query_honors_limit() -> None:
    known = ["Drei", "Eins", "Zwei", "Vier"]
    assert suggest_labels("", known, [], limit=2) == ["Drei", "Eins"]
    assert suggest_labels("", known, [], limit=0) == []


def test_suggest_labels_ranks_prefix_before_substring_before_fuzzy() -> None:
    known = ["Arbeit", "Arbeitskreis", "Freiarbeit", "Urlaub"]

    # "arb" is a prefix of Arbeit/Arbeitskreis but only a substring of
    # Freiarbeit; prefix matches must come first, alphabetically within a tier.
    assert suggest_labels("arb", known, []) == ["Arbeit", "Arbeitskreis", "Freiarbeit"]

    # Exact queries land in the prefix tier as well, substring matches last.
    assert suggest_labels("arbeit", ["Arbeit", "Freiarbeit"], []) == [
        "Arbeit",
        "Freiarbeit",
    ]

    # All three tiers combined in one call: prefix before substring before
    # fuzzy, so reversing any tier order would fail this assertion.
    assert suggest_labels(
        "arbeit",
        ["Arbeiten", "Freiarbeit", "Arbait", "Urlaub"],
        [],
    ) == ["Arbeiten", "Freiarbeit", "Arbait"]


def test_suggest_labels_without_candidates_returns_empty_list() -> None:
    # Regression: difflib.get_close_matches raises ValueError when n == 0,
    # which used to crash whenever the fuzzy tier ran without any candidate.
    assert suggest_labels("Arbeit", [], []) == []
    assert suggest_labels("arbeit", ["", "   "], []) == []
    assert suggest_labels("Privat", ["Arbeit"], ["Arbeit"]) == []


def test_suggest_labels_fuzzy_typo_match_below_prefix_and_substring() -> None:
    known = ["Arbeit", "Urlaub", "Privat"]

    # "arbait" is a transposition typo: no prefix or substring match, but
    # difflib.get_close_matches ranks it highly (cutoff=0.6).
    assert suggest_labels("arbait", known, []) == ["Arbeit"]

    # Single-character queries never fuzzy-match, even near-misses.
    assert suggest_labels("q", ["Arbeit", "Urlaub"], []) == []

    # Unrelated queries yield no suggestions at all.
    assert suggest_labels("xyz", known, []) == []


def test_suggest_labels_excludes_selected_labels_case_insensitively() -> None:
    known = ["Arbeit", "Arbeitskreis", "Urlaub"]

    assert suggest_labels("arb", known, ["ARBEIT "]) == ["Arbeitskreis"]
    assert suggest_labels("", known, ["Urlaub", "PRIVAT"]) == ["Arbeit", "Arbeitskreis"]
    assert suggest_labels("arbait", known, ["arbeit"]) == []


def test_suggest_labels_deduplicates_case_insensitively() -> None:
    known = ["Arbeit", "arbeit", "ArBeiT", "Abenteuer"]

    # First known spelling wins; duplicates are dropped.
    assert suggest_labels("arb", known, []) == ["Arbeit"]


def test_suggest_labels_caps_results_at_limit() -> None:
    known = [f"Thema-{index:02d}" for index in range(10)]

    result = suggest_labels("thema", known, [], limit=3)

    assert len(result) == 3
    assert result == ["Thema-00", "Thema-01", "Thema-02"]


def test_suggest_labels_preserves_input_lists_and_casing() -> None:
    known = ["Arbeit", "Urlaub"]
    selected = ["Urlaub"]
    before_known = list(known)
    before_selected = list(selected)

    result = suggest_labels("ARB", known, selected)

    assert result == ["Arbeit"]
    assert known == before_known
    assert selected == before_selected


def test_has_exact_label_match_ignores_case_and_whitespace() -> None:
    known = ["Arbeit", "Urlaub"]

    assert has_exact_label_match("arbeit", known)
    assert has_exact_label_match("  ARBEIT ", known)
    assert not has_exact_label_match("Arbeits", known)
    assert not has_exact_label_match("", known)
    assert not has_exact_label_match("   ", ["", "   "])
    assert not has_exact_label_match("arbeit", [])


def test_canonical_label_name_preserves_existing_casing_or_trims_input() -> None:
    known = ["Arbeit", "Urlaub"]

    # Exact match returns the first existing spelling verbatim.
    assert canonical_label_name("  ARBEIT ", known) == "Arbeit"
    assert canonical_label_name("urlaub", known) == "Urlaub"

    # No match: trimmed input is returned unchanged.
    assert canonical_label_name("  Neues Label  ", known) == "Neues Label"
    assert canonical_label_name("   ", known) == ""
    assert canonical_label_name("Frei", []) == "Frei"


def test_label_helpers_do_not_import_backend() -> None:
    source = LABEL_HELPERS_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("notizapp_backend"), alias.name
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert not module.startswith("notizapp_backend"), module
