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

## Common Tasks

**Create a text note**
- Click `Neue Textnotiz` on the start page.
- Fill the dialog, click `Speichern`; `Abbrechen` returns to the start page.

**Create a checklist**
- Click `Neue Checkliste`, then add entries with `Eintrag hinzufügen`.

**Labels and color**
- Type a label, click `Hinzufügen`.
- Pick a color under `Farbe`.

**Search and filter**
- Search via `Notizen durchsuchen`; filter via `Nach Label filtern`.

**Edit a note**
- Click `Bearbeiten` on the note card.

**Delete a note**
- Click `Löschen`, then confirm in `Notiz wirklich löschen?`.

Creating a note:

```mermaid
flowchart LR
    S["Start page"] --> D["New note dialog"]
    D -->|"Speichern"| C["Note card"]
    D -->|"Abbrechen"| S
```

## Operations

Deployment facts (manifests live in another repository):

| Fact | Value |
| :--- | :--- |
| Namespace | `apps` |
| Backend | Deployment `notizapp-backend`, port 8001; init container `migrate` runs `alembic upgrade head` |
| Frontend | Deployment `notizapp-frontend`, Gunicorn, port 8050, Service port 80 |
| Database | PostgreSQL 16 |
| Addresses | http://notizapp.192.168.64.2.nip.io, and an HTTPS address for devices in the tailnet |

- Argo CD applies the manifests from `swilkTUDA/argocd-apps` under `apps/notizapp`.
- Green commits on `main` are built and rolled out by the software factory.

## Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| Banner `Das Backend ist derzeit nicht erreichbar` | Backend down or URL wrong | Check `NOTIZAPP_BACKEND_URL` |
| `/ready` answers 503 `database unavailable` | Database unreachable | Check `NOTIZAPP_DATABASE_URL` |
| Notes disappear after a backend restart | In-memory SQLite default | Set `NOTIZAPP_DATABASE_URL` to PostgreSQL |
| `https://notizapp.192.168.64.2.nip.io` does not load | HTTPS exists only on the Tailscale address | Use `http://` or the Tailscale address |
| A note is rejected when saving | A limit is exceeded, for example 50,000 characters or 500 entries | Split the note; all limits are in section 8 of `ARCHITECTURE.md` |
