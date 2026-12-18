"""FastAPI v1 endpoints for notes and checklist items."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from notizapp_backend.core.database import get_db
from notizapp_backend.repositories.note_repository import NoteRepository
from notizapp_backend.schemas.checklist import ChecklistItemPatch
from notizapp_backend.schemas.note import NoteCreate, NoteResponse, NoteUpdate
from notizapp_backend.services.note_rules import (
    ChecklistItemNotFoundError,
    NoteNotFoundError,
    NoteValidationError,
)
from notizapp_backend.services.note_service import NoteService

router = APIRouter(prefix="/notes", tags=["notes"])


def get_note_service(db: Annotated[Session, Depends(get_db)]) -> NoteService:
    """Build a request-scoped ``NoteService`` using the injected DB session."""
    return NoteService(NoteRepository(db))


@router.get("", response_model=list[NoteResponse])
def list_notes(
    service: Annotated[NoteService, Depends(get_note_service)],
    q: str | None = None,
    label: str | None = None,
) -> list[NoteResponse]:
    """Return notes filtered by optional search query and label, newest-updated first."""
    return [
        NoteResponse.model_validate(note, from_attributes=True)
        for note in service.list_notes(q=q, label=label)
    ]


@router.post("", response_model=NoteResponse, status_code=HTTPStatus.CREATED)
def create_note(
    payload: NoteCreate,
    service: Annotated[NoteService, Depends(get_note_service)],
) -> NoteResponse:
    """Create a text or checklist note."""
    try:
        note = service.create_note(payload)
    except NoteValidationError as exc:
        raise HTTPException(status_code=HTTPStatus.UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return NoteResponse.model_validate(note, from_attributes=True)


@router.get("/{note_id}", response_model=NoteResponse)
def get_note(
    note_id: UUID,
    service: Annotated[NoteService, Depends(get_note_service)],
) -> NoteResponse:
    """Return a single note by ID."""
    try:
        note = service.get_note(note_id)
    except NoteNotFoundError as exc:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(exc)) from exc
    return NoteResponse.model_validate(note, from_attributes=True)


@router.patch("/{note_id}", response_model=NoteResponse)
def update_note(
    note_id: UUID,
    payload: NoteUpdate,
    service: Annotated[NoteService, Depends(get_note_service)],
) -> NoteResponse:
    """Apply a partial update to a note."""
    try:
        note = service.update_note(note_id, payload)
    except NoteNotFoundError as exc:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(exc)) from exc
    except NoteValidationError as exc:
        raise HTTPException(status_code=HTTPStatus.UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return NoteResponse.model_validate(note, from_attributes=True)


@router.delete("/{note_id}", status_code=HTTPStatus.NO_CONTENT, response_class=Response)
def delete_note(
    note_id: UUID,
    service: Annotated[NoteService, Depends(get_note_service)],
) -> Response:
    """Delete a note and cascade to its checklist items."""
    try:
        service.delete_note(note_id)
    except NoteNotFoundError as exc:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=HTTPStatus.NO_CONTENT)


@router.patch("/{note_id}/items/{item_id}", response_model=NoteResponse)
def patch_note_item(
    note_id: UUID,
    item_id: UUID,
    payload: ChecklistItemPatch,
    service: Annotated[NoteService, Depends(get_note_service)],
) -> NoteResponse:
    """Edit, toggle, or reorder a single checklist item."""
    try:
        note = service.patch_item(note_id, item_id, payload)
    except (NoteNotFoundError, ChecklistItemNotFoundError) as exc:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=str(exc)) from exc
    except NoteValidationError as exc:
        raise HTTPException(status_code=HTTPStatus.UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return NoteResponse.model_validate(note, from_attributes=True)


__all__ = ["get_note_service", "router"]
