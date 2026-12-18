"""Pydantic response schemas for note labels."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class LabelResponse(BaseModel):
    """Serialized representation of a note label returned by the REST API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


__all__ = ["LabelResponse"]
