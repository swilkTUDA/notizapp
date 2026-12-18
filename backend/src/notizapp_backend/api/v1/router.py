"""Version 1 API router. Keep handlers thin: delegate to services and repositories."""

from fastapi import APIRouter

from notizapp_backend.api.v1 import notes
from notizapp_backend.api.v1.labels import router as labels_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(notes.router)
api_v1_router.include_router(labels_router)
