"""FastAPI v1 endpoints for note labels."""

from typing import Annotated

from fastapi import APIRouter, Depends

from notizapp_backend.api.v1.notes import get_note_service
from notizapp_backend.schemas.label import LabelResponse
from notizapp_backend.services.note_service import NoteService

router = APIRouter(prefix="/labels", tags=["labels"])


@router.get("", response_model=list[LabelResponse])
def list_labels(
    service: Annotated[NoteService, Depends(get_note_service)],
    q: str | None = None,
) -> list[LabelResponse]:
    """Return all labels, optionally filtered by a case-insensitive substring query."""
    return [
        LabelResponse.model_validate(label, from_attributes=True)
        for label in service.list_labels(q=q)
    ]


__all__ = ["list_labels", "router"]
