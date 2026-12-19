# How-To: notizapp

This guide describes prerequisites, quickstart and configuration for notizapp.

## Prerequisites

- Python 3.13
- `uv` (workspace tool for backend, frontend and dev tools)
- A PostgreSQL 16 database for persistent data

## Quickstart

1. Install all packages: `make setup`
2. Export the configuration variables:

   ```bash
   export NOTIZAPP_DATABASE_URL=postgresql+psycopg://notizapp:<password>@127.0.0.1:5432/notizapp
   export DATABASE_URL="$NOTIZAPP_DATABASE_URL"
   export NOTIZAPP_BACKEND_URL=http://127.0.0.1:8001
   ```

3. Create the database schema: `make migrate`
4. Start the backend: `make run-backend`
   Health check: http://127.0.0.1:8001/health
5. Start the frontend: `make run-frontend`
   Open: http://127.0.0.1:8050

Request flow:

```mermaid
flowchart LR
    B["Browser"] --> F["Dash frontend :8050"]
    F --> A["FastAPI backend :8001"]
    A --> P["PostgreSQL :5432"]
```

## Configuration

App settings use the `NOTIZAPP_` prefix (backend via `pydantic-settings`); `make migrate` reads `DATABASE_URL`.

| Variable | Used by | Default | Meaning |
| :--- | :--- | :--- | :--- |
| `NOTIZAPP_DATABASE_URL` | backend | `sqlite+pysqlite:///:memory:` | Database connection string (PostgreSQL DSN) |
| `NOTIZAPP_BACKEND_URL` | frontend | `http://127.0.0.1:8001` | Base URL of the backend API |
| `DATABASE_URL` | only `make migrate` | unset | Database URL for Alembic; overrides `alembic.ini` |

Without `NOTIZAPP_DATABASE_URL` the backend uses an in-memory SQLite database,
so data is lost on every restart. Set `NOTIZAPP_DATABASE_URL` for persistent data.
