.PHONY: help install dev test lint format migrate backup docker-check build up down logs

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

install: ## Instalar dependencias de backend y frontend
	cd backend && uv sync --all-extras
	cd frontend && npm ci

dev: ## Levantar backend y frontend en modo desarrollo
	cd backend && uv run uvicorn app.main:create_app --factory --no-access-log --reload --app-dir src & \
	cd frontend && npm run dev

test: ## Ejecutar tests con cobertura
	cd backend && uv run pytest --cov=src/app --cov-report=term-missing --cov-report=xml
	cd frontend && npm run test

lint: ## Linter, tipos y verificacion de capas
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports
	cd frontend && npm run lint

format: ## Formatear codigo
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd frontend && npm run format

migrate: ## Aplicar migraciones
	cd backend && uv run alembic upgrade head

backup: ## Copia de seguridad manual (disponible a partir de E11)
	cd backend && uv run python -m app.contexts.ops.adapters.cli backup

docker-check: ## Comprobar el despliegue con Docker (en una copia limpia)
	bash scripts/comprobar-docker.sh

build: ## Construir imagenes
	docker compose build

up: ## Levantar la aplicacion
	docker compose up -d

down: ## Detener la aplicacion
	docker compose down

logs: ## Ver logs
	docker compose logs -f
