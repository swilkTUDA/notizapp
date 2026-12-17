# AGENTS.md — Notizapp

A notes app similar to Google Keep. Read this file before changing code.
Feature scope comes from the GitHub epic and story issues.

## Verification
- `make check` must pass before every push (ruff lint + format check, `mypy --strict`, pytest).
- Tests run without Docker or PostgreSQL: use the `client` and `db_session` fixtures in
  `backend/tests/conftest.py` (in-memory SQLite, `StaticPool`).

## Binding rules
| Rule | Detail |
| :--- | :--- |
| Stack | Python 3.13 + `uv` workspace (`backend`, `frontend`). Backend FastAPI + Pydantic v2 + SQLAlchemy 2.0; frontend Plotly Dash + `dash-bootstrap-components` + `httpx`. |
| No JS frontend | No `package.json`, React, Vue, npm. |
| Layering | `api` → `services` → `repositories` → `models`. Route handlers contain no SQL. |
| Migrations | Every table/column change needs an Alembic migration in `database/migrations/versions/`. Every ORM model is defined in or imported by `notizapp_backend/models/__init__.py`. |
| Frontend boundary | `frontend/` never imports `notizapp_backend`; it calls the backend over HTTP via `notizapp_frontend/api_client.py`. |
| Configuration | Environment variables with prefix `NOTIZAPP_` (`pydantic-settings`), documented in `.env.example`. No secrets in the repo. |
| Containers & Probes | Single root multi-arch (`linux/amd64`, `linux/arm64`) non-root (`10001:10001`) `Dockerfile` compatible with `readOnlyRootFilesystem: true`. Both backend (`:8001`) and frontend (`:8050`) expose `/health` and `/ready` (see `docs/specs/kubernetes-deployment.md`). |
| UI language | User-facing texts are German. |
| Git | Never push to `main`; work on an issue branch and open a PR with `Closes #<N>`. |

## Repository map
- `backend/src/notizapp_backend/`
  - `main.py`: `create_app()`, `/health`, `/ready`, includes `api_v1_router`
  - `core/config.py`: `Settings`, cached `get_settings()`
  - `core/database.py`: `Base`, `get_engine()`, `get_db()`
  - `api/v1/router.py`: `api_v1_router` (prefix `/api/v1`), all v1 endpoints
  - `models/`, `schemas/`, `repositories/`, `services/`
- `backend/tests/`: pytest suite (`conftest.py` fixtures)
- `frontend/src/notizapp_frontend/`
  - `app.py`: `create_app(client)`, `main()`
  - `api_client.py`: `NotizappClient`
  - `layout.py`: `build_layout()`
  - `callbacks.py`: `register_callbacks(app, client)`
- `frontend/tests/`: pytest suite (mock HTTP with `httpx.MockTransport` or fake clients)
- `alembic.ini` (repo root), `database/migrations/`: Alembic environment and versions
- `docs/`: architecture overview (`docs/ARCHITECTURE.md`), ADRs (`docs/adr/`), and specs (`docs/specs/`)

## Local run
```bash
make setup
make run-backend    # http://127.0.0.1:8001/health
make run-frontend   # http://127.0.0.1:8050
```
