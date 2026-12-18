"""Tests for LabelRepository upsert and search-listing behavior."""

from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from notizapp_backend.models.label import Label
from notizapp_backend.repositories.label_repository import LabelRepository


def _seed_labels(db_session: Session, pairs: list[tuple[str, str]]) -> None:
    """Seed labels from `(name, normalized_name)` pairs and commit."""
    for name, normalized_name in pairs:
        db_session.add(Label(name=name, normalized_name=normalized_name))
    db_session.commit()


def test_get_or_create_many_empty_input_returns_empty_list(db_session: Session) -> None:
    result = LabelRepository(db_session).get_or_create_many([])
    assert result == []
    assert db_session.scalars(select(Label)).all() == []


def test_get_or_create_many_creates_missing_labels_sorted_by_normalized_name(
    db_session: Session,
) -> None:
    result = LabelRepository(db_session).get_or_create_many(
        [("Zebra", "zebra"), ("Arbeit", "arbeit"), ("Einkauf", "einkauf")]
    )
    assert [label.normalized_name for label in result] == ["arbeit", "einkauf", "zebra"]
    assert [label.name for label in result] == ["Arbeit", "Einkauf", "Zebra"]
    assert all(label.id is not None for label in result)

    db_session.commit()
    listed = LabelRepository(db_session).list_labels()
    assert [label.normalized_name for label in listed] == ["arbeit", "einkauf", "zebra"]


def test_get_or_create_many_reuses_existing_case_insensitive_labels_and_deduplicates_input(
    db_session: Session,
) -> None:
    existing = Label(name="Arbeit", normalized_name="arbeit")
    db_session.add(existing)
    db_session.commit()

    result = LabelRepository(db_session).get_or_create_many(
        [("ARBEIT", "arbeit"), ("Privat", "privat"), ("PRIVAT", "privat")]
    )
    assert len(result) == 2
    assert [label.normalized_name for label in result] == ["arbeit", "privat"]
    assert result[0].id == existing.id
    assert result[0].name == "Arbeit"
    assert result[1].name == "Privat"


def test_get_or_create_many_recovers_from_integrity_error_without_aborting_outer_transaction(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    existing = Label(name="Arbeit", normalized_name="arbeit")
    db_session.add(existing)
    db_session.commit()
    existing_id = existing.id
    db_session.expunge_all()

    outer = Label(name="Outer", normalized_name="outer")
    db_session.add(outer)
    db_session.flush()

    class _EmptyScalarResult:
        def all(self) -> list[Label]:
            return []

    original_scalars = db_session.scalars
    calls = 0

    def fake_scalars(statement: Any, *args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _EmptyScalarResult()
        return original_scalars(statement, *args, **kwargs)

    monkeypatch.setattr(db_session, "scalars", fake_scalars)

    result = LabelRepository(db_session).get_or_create_many([("ARBEIT", "arbeit"), ("Neu", "neu")])

    assert [label.normalized_name for label in result] == ["arbeit", "neu"]
    assert result[0].id == existing_id
    assert result[0].name == "Arbeit"
    assert result[1].name == "Neu"

    db_session.commit()
    persisted = db_session.scalars(select(Label).order_by(Label.normalized_name.asc())).all()
    assert [label.normalized_name for label in persisted] == ["arbeit", "neu", "outer"]


def test_get_or_create_many_reraises_non_duplicate_integrity_error(db_session: Session) -> None:
    with pytest.raises(IntegrityError) as exc_info:
        LabelRepository(db_session).get_or_create_many([("   ", "")])
    assert "ck_labels_name_not_empty" in str(exc_info.value)


def test_list_labels_alphabetical_ordering_and_blank_query(db_session: Session) -> None:
    _seed_labels(db_session, [("Zebra", "zebra"), ("arbeit", "arbeit"), ("Einkauf", "einkauf")])
    repo = LabelRepository(db_session)

    expected = ["arbeit", "einkauf", "zebra"]
    assert [label.normalized_name for label in repo.list_labels()] == expected
    assert [label.normalized_name for label in repo.list_labels(q=None)] == expected
    assert [label.normalized_name for label in repo.list_labels(q="")] == expected
    assert [label.normalized_name for label in repo.list_labels(q="   ")] == expected


def test_list_labels_case_insensitive_substring_filter(db_session: Session) -> None:
    _seed_labels(
        db_session,
        [("Arbeit", "arbeit"), ("Farbe", "farbe"), ("Privat", "privat")],
    )
    repo = LabelRepository(db_session)

    assert [label.normalized_name for label in repo.list_labels(q="arb")] == ["arbeit", "farbe"]
    assert [label.normalized_name for label in repo.list_labels(q="  ARB  ")] == [
        "arbeit",
        "farbe",
    ]
    assert repo.list_labels(q="nonexistent") == []


def test_list_labels_escapes_percent_underscore_and_backslash_literals(db_session: Session) -> None:
    _seed_labels(
        db_session,
        [
            ("100% Fokus", "100% fokus"),
            ("1000 Fokus", "1000 fokus"),
            ("foo_bar", "foo_bar"),
            ("fooxbar", "fooxbar"),
            ("C:\\Work", "c:\\work"),
            ("C:Work", "c:work"),
            ("a\\%_b\\", "a\\%_b\\"),
            ("a\\xxb\\", "a\\xxb\\"),
        ],
    )
    repo = LabelRepository(db_session)

    assert [label.normalized_name for label in repo.list_labels(q="100%")] == ["100% fokus"]
    assert [label.normalized_name for label in repo.list_labels(q="foo_b")] == ["foo_bar"]
    assert [label.normalized_name for label in repo.list_labels(q="c:\\w")] == ["c:\\work"]
    assert [label.normalized_name for label in repo.list_labels(q="\\%_")] == ["a\\%_b\\"]
