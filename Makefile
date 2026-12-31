.DEFAULT_GOAL := help
.PHONY: help setup up down dev-api dev-web dev-worker migrate types push-keys eval fmt check e2e

help: ## Show this list
	@grep -E '^[a-z0-9-]+:.*##' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "%-10s %s\n", $$1, $$2}'

setup: ## Install dependencies for both apps
	cd apps/api && uv sync
	cd apps/web && npm ci

up: ## Build and run everything at http://localhost:3000
	docker compose --profile full up --build --wait

down: ## Stop everything (data is kept)
	docker compose --profile full down

dev-api: migrate ## Run the API with reload on :8000
	cd apps/api && uv run uvicorn companion.main:create_app --factory --reload --port 8000

dev-worker: ## Run background jobs (reminders, Google sync)
	cd apps/api && uv run python -m companion.worker

dev-web: ## Run the web app with reload on :3000
	cd apps/web && npm run dev

migrate: ## Start the database and apply migrations
	docker compose up -d --wait db
	cd apps/api && uv run alembic upgrade head

types: ## Regenerate the web client's types from the API schema
	cd apps/web && npm run types

push-keys: ## Print a new key pair for reminder notifications
	@cd apps/api && uv run python scripts/generate_push_keys.py

eval: ## Score the configured model (ARGS="--set agent --per-minute 4" for the free tier)
	cd apps/api && uv run python -m evals.run $(ARGS)

fmt: ## Format and auto-fix the API code
	cd apps/api && uv run ruff format . && uv run ruff check --fix .

check: ## Lint, type-check and test both apps
	cd apps/api && uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run pytest -q
	cd apps/web && npm run lint && npm run typecheck && npm test

e2e: ## Browser tests against a running stack (make up first)
	cd apps/web && npm run e2e
