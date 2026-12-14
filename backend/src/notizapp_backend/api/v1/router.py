"""Version 1 API router. Keep handlers thin: delegate to services and repositories."""

from fastapi import APIRouter

api_v1_router = APIRouter(prefix="/api/v1")
