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
    remove_draft_label,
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
