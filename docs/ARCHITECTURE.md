# Architecture: Notizapp (Brief arc42)

## 1. Introduction & Goals

Notizapp is a notes app similar to Google Keep: text notes and checklists with labels and colors. The
interface is in German.

1. **Simple**: writing a note takes one dialog.
2. **Clear boundary**: frontend and backend share nothing but the HTTP API.
3. **Fast tests**: the suite runs without Docker, PostgreSQL or a browser.

## 2. Architecture Constraints

- Python only: no `package.json`, Node.js or React.
- PostgreSQL 16 in the cluster, SQLite in memory for tests. Models and migrations must work on both.

## 3. Context & Scope

```mermaid
flowchart LR
    Browser["Browser"] --> Dash["Dash frontend :8050"]
    Dash -->|"HTTP /api/v1"| API["FastAPI backend :8001"]
    API --> DB[("PostgreSQL 16")]
```

The app calls no outside service.

| Method and path | Purpose |
| --- | --- |
| `GET`, `POST /api/v1/notes` | List (with search and label filter) and create notes |
| `GET`, `PATCH`, `DELETE /api/v1/notes/{id}` | Read, change and delete a note |
| `PATCH /api/v1/notes/{id}/items/{item_id}` | Change one checklist entry |
| `GET /api/v1/labels` | Labels in use |
| `GET /health`, `GET /ready` | Probes; `/ready` checks the database |

## 4. Solution Strategy

- **Layered backend**: `api` → `services` → `repositories` → `models`. Routes contain no SQL.
- **Frontend over HTTP only**: `frontend/` never imports `notizapp_backend`.
- **Portable database types**: `Uuid`, and `String` with `CHECK` instead of PostgreSQL `ENUM`.
- **Every schema change is a reversible Alembic migration.**

## 5. Building Block View

```mermaid
flowchart TD
    subgraph FE["frontend"]
        Layout["layout.py, modals.py"] --> CB["callbacks*.py"]
        CB --> Client["api_client.py"]
    end
    Client -->|"HTTP"| Api["api/v1"]
    subgraph BE["backend"]
        Api --> Service["services"]
        Service --> Repo["repositories"]
        Repo --> Models["models"]
    end
    Models --> DB[("database")]
```

| Building block | Path | Responsibility |
| --- | --- | --- |
| Layout and dialogs | `frontend/src/notizapp_frontend/layout.py`, `modals.py`, `components.py` | Page, note cards, editor |
| Callbacks | `callbacks_list.py`, `callbacks_editor_*.py`, `callbacks_labels.py`, `callbacks_delete.py`, `callbacks_draft.py` | One file per task |
| Colors | `colors.py` | The eight note colors and their German names |
| API client | `api_client.py` | HTTP calls and typed errors |
| Routes | `backend/src/notizapp_backend/api/v1/` | HTTP only |
| Rules | `services/note_service.py`, `note_rules.py` | Validation, ordering, `updated_at` |
| Persistence | `repositories/`, `models/` | Queries and tables |

| Migration | Content |
| --- | --- |
| `0001` | Notes and checklist entries |
| `0002` | Color, labels, link between notes and labels |
| `0003` | Eight colors instead of five; the downgrade maps the new ones to `default` |

## 6. Runtime View

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant B as Backend
    participant D as Database
    U->>F: fill the dialog, Speichern
    F->>B: POST or PATCH /api/v1/notes
    B->>B: check limits, normalize labels and order
    B->>D: save
    B-->>F: stored note
    F->>B: reload notes and labels
    F-->>U: updated cards
```

- Label suggestions appear while typing, from the labels already in use. An unknown text can be created as
  a new label.
- If the backend is down, a German banner says so. Rejected input is explained in the dialog.

## 7. Deployment View

One image from the root `Dockerfile` runs both parts. Argo CD applies `argocd-apps/apps/notizapp` in the
namespace `apps`.

| Workload | Port | Notes |
| --- | --- | --- |
| `notizapp-backend` | 8001 | Init container `migrate` runs `alembic upgrade head` |
| `notizapp-frontend` | 8050, Service 80 | Gunicorn |
| `notizapp-postgres` | 5432 | PostgreSQL 16 |

The route sends `/api/v1` to the backend and everything else to the frontend. The factory builds each green
commit on `main` and rolls it out. The repository is public, so CI runs on GitHub's own runners.

## 8. Cross-cutting Concepts

- **Limits**: title 200 characters, text 50,000, 500 checklist entries of 500 characters each, 5 labels of
  50 characters. Larger input gets `422`.
- **Private logs**: `hide_parameters=True` keeps note texts out of database error messages.
- **Browser protection**: the frontend forbids embedding in other sites (`X-Frame-Options`,
  `Content-Security-Policy`).
- **Errors**: `NotizappClient` turns failures into `BackendUnavailableError`, `ApiValidationError` or
  `NoteNotFoundError`.
- **Settings**: environment variables with the prefix `NOTIZAPP_`.

## 9. Architecture Decisions

- [ADR-0001: Relational Notes and Checklist Data Model](adr/0001-relational-notes-and-checklist-model.md)
- [ADR-0002: Notes REST API and Validation Contract](adr/0002-notes-rest-api-and-validation-contract.md)
- [ADR-0003: Pure-Python Dash UI and HTTP Client Boundary](adr/0003-dash-pure-python-ui-and-http-boundary.md)
- [Spec 001: Text Notes and Checklists](specs/001-text-notes-and-checklists.md)

## 11. Risks & Technical Debt

- No login: whoever reaches the app can read and change all notes.
- Without `NOTIZAPP_DATABASE_URL` the backend silently uses SQLite in memory and loses data on restart.
