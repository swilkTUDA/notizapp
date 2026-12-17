"""FastAPI application factory."""

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from notizapp_backend.api.v1.router import api_v1_router
from notizapp_backend.core.config import get_settings
from notizapp_backend.core.database import get_db
from notizapp_backend.version import app_version, git_revision


def create_app() -> FastAPI:
    """Build the FastAPI application with health probes and the v1 API."""
    application = FastAPI(title=get_settings().app_name, version=app_version())

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/version")
    def version() -> dict[str, str | None]:
        """Semantic version and commit of this backend build."""
        return {
            "service": "notizapp-backend",
            "version": app_version(),
            "revision": git_revision(),
        }

    @application.get("/ready")
    def ready(db: Session = Depends(get_db)) -> dict[str, str]:
        try:
            db.execute(text("SELECT 1"))
        except Exception as exc:
            raise HTTPException(status_code=503, detail="database unavailable") from exc
        return {"status": "ready"}

    application.include_router(api_v1_router)
    return application


app = create_app()
