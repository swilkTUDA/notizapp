.PHONY: help setup lint format typecheck test check migrate run-backend run-frontend

UV ?= uv

help:
	@echo "make setup         Sync the uv workspace (backend, frontend, dev tools)"
	@echo "make check         Quality gate: ruff lint + format check, mypy --strict, pytest"
	@echo "make format        Auto-fix lint and formatting"
	@echo "make migrate       alembic upgrade head (DATABASE_URL overrides alembic.ini)"
	@echo "make run-backend   FastAPI on 127.0.0.1:8001"
	@echo "make run-frontend  Dash on 127.0.0.1:8050"

setup:
	@$(UV) sync --all-packages

lint:
	@$(UV) run ruff check backend frontend database
	@$(UV) run ruff format --check backend frontend database

format:
	@$(UV) run ruff check --fix backend frontend database
	@$(UV) run ruff format backend frontend database

typecheck:
	@$(UV) run mypy backend/src frontend/src

test:
	@$(UV) run pytest

check: lint typecheck test

migrate:
	@$(UV) run alembic upgrade head

run-backend:
	@$(UV) run uvicorn notizapp_backend.main:app --reload --host 127.0.0.1 --port 8001

run-frontend:
	@$(UV) run python -m notizapp_frontend.app
