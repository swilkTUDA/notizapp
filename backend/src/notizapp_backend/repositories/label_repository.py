"""Persistence repository for Label entities."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from notizapp_backend.models.label import Label


def _escape_like_pattern(value: str) -> str:
    """Escape SQL LIKE metacharacters (`\\`, `%`, `_`) for use with `escape='\\'`."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class LabelRepository:
    """Encapsulates SQLAlchemy 2.0 queries and concurrency-safe upserts for labels."""

    def __init__(self, session: Session) -> None:
        self._session: Session = session

    def list_labels(self, q: str | None = None) -> list[Label]:
        """Return labels sorted by `normalized_name` ASC, optionally filtered case-insensitively."""
        stmt = select(Label)
        if q is not None:
            cleaned = q.strip()
            if cleaned:
                escaped = _escape_like_pattern(cleaned.lower())
                pattern = f"%{escaped}%"
                stmt = stmt.where(func.lower(Label.name).like(pattern, escape="\\"))
        stmt = stmt.order_by(Label.normalized_name.asc())
        return list(self._session.scalars(stmt).all())

    def get_or_create_many(self, label_pairs: list[tuple[str, str]]) -> list[Label]:
        """Upsert `(name, normalized_name)` pairs and return labels sorted by `normalized_name`."""
        if not label_pairs:
            return []

        requested: dict[str, str] = {}
        for name, normalized_name in label_pairs:
            requested.setdefault(normalized_name, name)

        existing_stmt = select(Label).where(Label.normalized_name.in_(requested.keys()))
        labels_by_norm: dict[str, Label] = {
            label.normalized_name: label for label in self._session.scalars(existing_stmt).all()
        }

        for normalized_name in sorted(requested):
            if normalized_name in labels_by_norm:
                continue
            label = Label(name=requested[normalized_name], normalized_name=normalized_name)
            try:
                with self._session.begin_nested():
                    self._session.add(label)
                    self._session.flush()
            except IntegrityError:
                fetched = self._session.scalars(
                    select(Label).where(Label.normalized_name == normalized_name)
                ).one_or_none()
                if fetched is None:
                    raise
                labels_by_norm[normalized_name] = fetched
            else:
                labels_by_norm[normalized_name] = label

        return [labels_by_norm[norm] for norm in sorted(requested)]
