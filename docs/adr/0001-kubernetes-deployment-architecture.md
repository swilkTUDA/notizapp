# ADR 0001: Automated Kubernetes Deployment Architecture

- **Status**: Proposed
- **Date**: 2026-12-17
- **Issue**: `swilkTUDA/notizapp#56`

## Context
`swilkTUDA/notizapp` is enabled in the AI SDLC factory (`app-deploy` / `release-verifier`), but lacks containerization, production frontend serving/probes, and GitOps manifests in `argocd-apps` / `opencode-stack`. The repo is a Python 3.13 `uv` workspace containing two independent runtime processes (`notizapp_backend` and `notizapp_frontend`) plus Alembic migrations (`database/migrations/`).

## Decisions

### 1. Single Root Multi-Arch Non-Root `Dockerfile` Serving Separate Workloads
- Build a single multi-stage `Dockerfile` at the repository root targeting `linux/amd64` and `linux/arm64`, based on `python:3.13-slim`, using `uv sync --frozen --no-dev` in the builder stage and running as numeric non-root `USER 10001:10001`.
- The final image contains `/app/.venv` (both workspace packages), `alembic.ini`, and `database/migrations/`.
- Kubernetes executes separate workloads from this single image via explicit `command`/`args`:
  - `notizapp-backend`: `uvicorn` on `:8001`
  - `notizapp-frontend`: `gunicorn` WSGI on `:8050`
  - `notizapp-db-migrate`: `alembic upgrade head` (ArgoCD `PreSync` Job)
- **Rationale**: Compatible with single-Dockerfile `app-deploy` automation and atomic Kustomize image tag bumps, while preserving process isolation, independent scaling, distinct health probes, and the `frontend/` ↔ `backend/` HTTP boundary.

### 2. Production Servers & Internal-Only Backend Exposure
- Backend runs `uvicorn notizapp_backend.main:create_app --factory --host 0.0.0.0 --port 8001`.
- Frontend runs `gunicorn` against a WSGI factory (`notizapp_frontend.app:create_wsgi_app()`) with `--worker-tmp-dir /tmp` instead of Flask's development server.
- Only `notizapp-frontend` is attached to Ingress (`/`). `notizapp-backend` uses a `ClusterIP`-only Service (`http://notizapp-backend:8001`).
- **Rationale**: Minimizes attack surface (Notizapp currently has no authentication) and avoids running Werkzeug dev server in production.

### 3. Health and Readiness Probe Semantics
- **Backend (`/health`, `/ready`)**:
  - `/health` checks process liveness only (`200 OK`, no DB dependency) to avoid crash-looping pods during transient DB failovers.
  - `/ready` executes a lightweight `SELECT 1` database check with a short timeout and returns `503 Service Unavailable` when PostgreSQL is unreachable.
- **Frontend (`/health`, `/ready`)**:
  - `/health` returns `200 OK` (liveness).
  - `/ready` returns `200 OK` once the Dash app is initialized; it intentionally does **not** fail on transient backend outages so users see the German `BackendUnavailableError` banner instead of a generic Ingress 503.

### 4. Database Migrations via ArgoCD `PreSync` Job
- Run `alembic upgrade head` in a Kubernetes `Job` annotated with `argocd.argoproj.io/hook: PreSync` and `argocd.argoproj.io/hook-delete-policy: BeforeHookCreation`.
- Migrations must follow expand-and-contract rules so currently running backend pods remain compatible during rolling upgrades.

### 5. Cross-Repository Ownership Split
- **`swilkTUDA/notizapp`** owns application code, production entrypoints, `/health` + `/ready`, root `Dockerfile`, `.dockerignore`, CI container verification, and deployment specs.
- **`argocd-apps`** owns `argocd-apps/apps/notizapp/` Kustomize manifests, ArgoCD `Application`, PostgreSQL wiring, and namespace-scoped `app-deployer` RBAC.
- **`opencode-stack`** owns `automations.yaml` (`app-deploy.apps`) registration.

## Consequences
- **Positive**: Zero special multi-Dockerfile build orchestration needed; single atomic image promotion; PSS `restricted` compliance; graceful degradation when backend restarts.
- **Trade-offs**: Image includes both backend and frontend Python dependencies (~200–250 MB slim image, acceptable for pure-Python packages); external GitOps repos must be updated in lockstep using `docs/specs/kubernetes-deployment.md`.
