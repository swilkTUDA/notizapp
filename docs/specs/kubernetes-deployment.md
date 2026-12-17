# Specification: Automated Kubernetes Deployment (`notizapp`)

Implements `swilkTUDA/notizapp#56` per [ADR 0001](../adr/0001-kubernetes-deployment-architecture.md).

## 1. Scope Split

| Scope | Repository | Deliverables |
| :--- | :--- | :--- |
| App & Container | `swilkTUDA/notizapp` | Backend `/ready` DB check & `pool_pre_ping`, frontend `/health` + `/ready` + Gunicorn WSGI factory, `psycopg[binary]` & `gunicorn` deps, root multi-arch non-root `Dockerfile`, `.dockerignore`, CI build/smoke check. |
| GitOps Manifests & RBAC | `argocd-apps` | `argocd-apps/apps/notizapp/` Kustomize bundle, ArgoCD `Application`, PostgreSQL + Secret wiring, `app-deployer` `Role`/`RoleBinding`. |
| Factory Automation | `opencode-stack` | `automations.yaml` entry under `app-deploy.apps` for `swilkTUDA/notizapp`. |

---

## 2. Container Contract (`swilkTUDA/notizapp`)

### `Dockerfile` (repo root)
- **Platforms**: `linux/amd64`, `linux/arm64`.
- **Builder stage**: `python:3.13-slim` + pinned `uv` binary (`ghcr.io/astral-sh/uv:<pinned>`).
  - `UV_COMPILE_BYTECODE=1`, `UV_LINK_MODE=copy`, `UV_PYTHON_DOWNLOADS=never`.
  - Copy `pyproject.toml`, `uv.lock`, `backend/pyproject.toml`, `frontend/pyproject.toml` and run `uv sync --frozen --no-dev --no-install-workspace`.
  - Copy `backend/src`, `frontend/src`, `alembic.ini`, `database/` and run `uv sync --frozen --no-dev --all-packages`.
- **Runtime stage**: clean `python:3.13-slim` (no `uv`, no compilers).
  - Non-root user: `groupadd --gid 10001 app && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin app`.
  - Copy `/app/.venv`, `alembic.ini`, `database/` owned by `10001:10001`.
  - `ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1`.
  - `USER 10001:10001`, `WORKDIR /app`, `EXPOSE 8001 8050`.
  - Default `CMD` (exec form for direct `SIGTERM` delivery):
    ```dockerfile
    CMD ["uvicorn", "notizapp_backend.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8001"]
    ```
- **Role commands** (configured in K8s manifests):
  - **Backend**: `["uvicorn", "notizapp_backend.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8001"]`
  - **Frontend**: `["gunicorn", "--bind", "0.0.0.0:8050", "--workers", "2", "--threads", "4", "--timeout", "30", "--worker-tmp-dir", "/tmp", "notizapp_frontend.app:create_wsgi_app()"]`
  - **Migrations**: `["alembic", "upgrade", "head"]`

### `.dockerignore`
Exclude `.git`, `.venv`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.env`, `*.db`, `*.sqlite*`, `backend/tests`, `frontend/tests`, `docs`, `README.md`, `AGENTS.md`, `CLAUDE.md`.

### Dependency & Code Requirements
1. **`backend/pyproject.toml`**: ensure `uvicorn` and `psycopg[binary]` are production dependencies.
2. **`backend/src/notizapp_backend/core/database.py`**: enable `pool_pre_ping=True` in `get_engine()`.
3. **`database/migrations/env.py`**: read `NOTIZAPP_DATABASE_URL` via `get_settings().database_url` (or environment fallback) when running Alembic CLI.
4. **`frontend/pyproject.toml`**: add `gunicorn` as a production dependency.
5. **`frontend/src/notizapp_frontend/app.py`**:
   - Register `/health` and `/ready` on `app.server` inside `create_app()`.
   - Add `create_wsgi_app() -> Flask` (reads `NOTIZAPP_*` backend URL from env, instantiates `NotizappClient`, returns `create_app(client).server`).

---

## 3. Health & Readiness Probe Contract

| Service | Endpoint | Probe Type | Success | Failure | Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Backend (`:8001`) | `GET /health` | `startupProbe`, `livenessProbe` | `200` `{"status": "ok"}` | — | Process alive only; no DB query. |
| Backend (`:8001`) | `GET /ready` | `readinessProbe` | `200` (existing schema, e.g. `{"status": "ready"}`) | `503` `{"status": "unavailable", "detail": "database_unreachable"}` | Executes `SELECT 1` via SQLAlchemy session/engine; catches DB errors without leaking credentials or tracebacks. |
| Frontend (`:8050`) | `GET /health` | `startupProbe`, `livenessProbe` | `200` `{"status": "ok"}` | — | Flask/Gunicorn worker alive. |
| Frontend (`:8050`) | `GET /ready` | `readinessProbe` | `200` `{"status": "ready"}` | `503` | Confirms Dash app/layout initialized; does not fail on transient backend outage. |

---

## 4. Environment Variable Contract (`NOTIZAPP_*`)

All runtime variables must be documented in `.env.example`. Secrets are never committed to Git.

| Variable | Workload | Example (K8s) | Source |
| :--- | :--- | :--- | :--- |
| `NOTIZAPP_DATABASE_URL` | `backend`, `db-migrate` | `postgresql+psycopg://notizapp:***@notizapp-postgres:5432/notizapp` | K8s `Secret` (`notizapp-db-secret`) |
| `NOTIZAPP_HOST` | `backend` | `0.0.0.0` | Deployment env |
| `NOTIZAPP_PORT` | `backend` | `8001` | Deployment env |
| `NOTIZAPP_LOG_LEVEL` | `backend` | `info` | Deployment env |
| `NOTIZAPP_BACKEND_URL` *(match existing frontend key)* | `frontend` | `http://notizapp-backend:8001` | Deployment env |
| `NOTIZAPP_FRONTEND_HOST` | `frontend` | `0.0.0.0` | Deployment env |
| `NOTIZAPP_FRONTEND_PORT` | `frontend` | `8050` | Deployment env |

---

## 5. Reference Kubernetes & ArgoCD Layout (`argocd-apps/apps/notizapp/`)

```text
argocd-apps/apps/notizapp/
├── kustomization.yaml          # Image tag pinned & bumped by app-deploy
├── namespace.yaml              # Namespace notizapp (PSA: restricted)
├── postgres.yaml               # PostgreSQL 16+ (CNPG Cluster or StatefulSet + PVC)
├── migrate-job.yaml            # ArgoCD PreSync Job: alembic upgrade head
├── backend-deployment.yaml     # Deployment (:8001, PSS restricted, /health & /ready)
├── backend-service.yaml        # ClusterIP Service (:8001)
├── frontend-deployment.yaml    # Deployment (:8050, Gunicorn, PSS restricted, /health & /ready)
├── frontend-service.yaml       # ClusterIP Service (:8050)
├── ingress.yaml                # Ingress / -> notizapp-frontend:8050 (TLS)
├── networkpolicy.yaml          # Restrict DB to backend/migrator, backend to frontend
└── rbac.yaml                   # Namespace-scoped Role & RoleBinding for app-deployer
```

### Mandatory Pod Security Context (all workloads)
```yaml
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  fsGroup: 10001
  seccompProfile:
    type: RuntimeDefault
containers:
  - securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities:
        drop: ["ALL"]
    volumeMounts:
      - name: tmp
        mountPath: /tmp
volumes:
  - name: tmp
    emptyDir:
      sizeLimit: 64Mi
```

### Recommended Probe & Resource Defaults
- **Probes**: `startupProbe` (`GET /health`, `periodSeconds: 5`, `failureThreshold: 12`), `livenessProbe` (`GET /health`, `periodSeconds: 15`, `timeoutSeconds: 3`, `failureThreshold: 3`), `readinessProbe` (`GET /ready`, `periodSeconds: 10`, `timeoutSeconds: 3`, `failureThreshold: 3`).
- **Resources**:
  - `notizapp-backend`: requests `50m CPU / 128Mi`, limits `500m CPU / 384Mi`
  - `notizapp-frontend`: requests `50m CPU / 128Mi`, limits `500m CPU / 512Mi`
  - `notizapp-db-migrate`: `backoffLimit: 3`, `activeDeadlineSeconds: 120`, annotations `argocd.argoproj.io/hook: PreSync` and `argocd.argoproj.io/hook-delete-policy: BeforeHookCreation`.

### `app-deployer` RBAC (`rbac.yaml`)
Grant namespace-scoped `Role` + `RoleBinding` in namespace `notizapp` for the `app-deployer` ServiceAccount with least-privilege verbs (`get`, `list`, `watch`, `create`, `update`, `patch`) on `deployments`, `replicasets`, `pods`, `pods/log`, `services`, `jobs`, `ingresses`, `configmaps`, and ArgoCD sync permissions on the `notizapp` `Application`.

---

## 6. Factory Registration (`opencode-stack`)

Register `swilkTUDA/notizapp` in `opencode-stack` `automations.yaml` under `app-deploy.apps`:
- `slug`: `notizapp`
- `repo`: `swilkTUDA/notizapp`
- `branch`: `main`
- `dockerfile`: `Dockerfile`
- `platforms`: `["linux/amd64", "linux/arm64"]`
- `namespace`: `notizapp`
- `manifests_path`: `argocd-apps/apps/notizapp`
- `argocd_app`: `notizapp`

---

## 7. Verification Criteria
1. **In-repo CI**: `make check` passes (`ruff`, `mypy --strict`, `pytest`), including unit tests for backend `/ready` (200 & 503) and frontend `/health` + `/ready` + `create_wsgi_app()`.
2. **Container smoke test (CI)**: Image builds cleanly, runs as UID `10001` with `--read-only --tmpfs /tmp`, responds `200` on backend `/health` and frontend `/health` + `/ready`.
3. **Cluster / `release-verifier`**: Multi-arch manifest published, `PreSync` migration Job succeeds, `notizapp-backend` and `notizapp-frontend` reach `Ready`, and Ingress serves the German Notizapp UI over HTTPS.
