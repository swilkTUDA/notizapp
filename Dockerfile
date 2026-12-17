# Build inputs are pinned by digest/checksum: update them deliberately, never to a moving tag.
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.13.15@sha256:9e1afff0fa28872489c48436636abdb8b81f1a7cb4ad2052e73cb28b834f0027 /uv /uvx /usr/local/bin/

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY backend/pyproject.toml ./backend/
COPY frontend/pyproject.toml ./frontend/

RUN uv sync --frozen --no-dev --no-install-workspace --all-packages

COPY backend/src ./backend/src
COPY frontend/src ./frontend/src
COPY alembic.ini ./
COPY database ./database

RUN uv sync --frozen --no-dev --all-packages

# Set by the factory's app-deploy (`APP_VERSION` from the root pyproject.toml, `GIT_SHA`).
ARG APP_VERSION=""
ARG GIT_SHA=""
ENV APP_VERSION=${APP_VERSION} \
    GIT_SHA=${GIT_SHA}

RUN useradd --create-home --uid 10001 appuser \
    && chown -R 10001:10001 /app

USER 10001

EXPOSE 8001 8050

CMD ["uvicorn", "notizapp_backend.main:app", "--host", "0.0.0.0", "--port", "8001"]
