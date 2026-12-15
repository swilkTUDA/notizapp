"""Version 1 API router. Keep handlers thin: delegate to services and repositories."""

from fastapi import APIRouter

from notizapp_backend.api.v1 import notes

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(notes.router)
