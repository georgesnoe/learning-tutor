.PHONY: install dev test lint format check build

install:
	cd backend && uv sync
	cd frontend && npm ci

dev:
	@echo "Lancer le backend et le frontend dans deux terminaux :"
	@echo "  make backend-dev"
	@echo "  make frontend-dev"

backend-dev:
	cd backend && uv run --env-file ../.env uvicorn app.main:app --reload --app-dir src

frontend-dev:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest
	cd frontend && npm test -- --run

lint:
	cd backend && uv run ruff check .
	cd frontend && npm run lint

format:
	cd backend && uv run ruff format .
	cd frontend && npm run format

check:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest
	cd frontend && npm run lint && npm run format:check && npm run typecheck && npm test -- --run

build:
	cd frontend && npm run build
