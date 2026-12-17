# Architecture — Notizapp

Notizapp is a two-tier Python 3.13 notes application (similar to Google Keep) organized as a `uv` workspace with a FastAPI REST backend, a Plotly Dash frontend, and a PostgreSQL database managed with Alembic.

## System Components

| Component | Package | Port | Responsibility |
| :--- | :--- | :--- | :--- |
| Backend API | `notizapp_backend` (`backend/`) | `8001` | FastAPI + Pydantic v2 + SQLAlchemy 2.0 REST API (`/api/v1/*`), business rules, and persistence (`api` → `services` → `repositories` → `models`). |
| Frontend UI | `notizapp_frontend` (`frontend/`) | `8050` | Plotly Dash + `dash-bootstrap-components` server-rendered German UI. Calls the backend strictly over HTTP via `NotizappClient`; never imports `notizapp_backend`. |
| Database & Migrations | `database/migrations/` + `alembic.ini` | `5432` | PostgreSQL 16+ in production (in-memory SQLite in unit tests); schema changes tracked exclusively via Alembic migrations. |

## Kubernetes Runtime Topology

```mermaid
flowchart LR
    User["Browser (HTTPS)"] --> Ingress["Kubernetes Ingress (/)"]
    Ingress --> Frontend["notizapp-frontend\nDeployment (Gunicorn :8050)"]
    Frontend -- "HTTP ClusterIP\nhttp://notizapp-backend:8001" --> Backend["notizapp-backend\nDeployment (Uvicorn :8001)"]
    Backend -- "SQLAlchemy + psycopg\nTCP :5432" --> Postgres[("PostgreSQL 16+")]
    Migrate["notizapp-db-migrate\nArgoCD PreSync Job (alembic)"] -- "alembic upgrade head" --> Postgres
```

### Key Architectural Boundaries
- **Single Immutable Container Image, Isolated Pods**: A root multi-stage, multi-arch (`linux/amd64`, `linux/arm64`) non-root (`10001:10001`) `Dockerfile` builds one image containing the `uv` workspace `.venv` and Alembic migrations. Kubernetes runs `notizapp-backend`, `notizapp-frontend`, and `notizapp-db-migrate` as separate workloads using explicit `command`/`args`.
- **Internal-Only Backend**: Because Dash callbacks run server-side in `notizapp-frontend`, `notizapp-backend` is exposed only via a `ClusterIP` Service and is not exposed on the external Ingress.
- **Stateless Web Tier**: Frontend draft and list state live in client-side `dcc.Store` components and backend persistence, allowing horizontal scaling without sticky sessions.
- **Security Posture**: All workloads conform to Kubernetes Pod Security Standards (`restricted`): non-root numeric UID/GID, read-only root filesystem (with `/tmp` `emptyDir`), no privilege escalation, dropped Linux capabilities, and `RuntimeDefault` seccomp profile. No secrets are stored in Git.

## Documentation Index
- [ADR 0001 — Kubernetes Deployment Architecture](adr/0001-kubernetes-deployment-architecture.md)
- [Spec — Automated Kubernetes Deployment](specs/kubernetes-deployment.md)
