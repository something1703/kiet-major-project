# Everyday commands. Needs Docker, uv (https://docs.astral.sh/uv/) and Node 22+.
.PHONY: dev down reset seed web install test lint format check

PY := server/.venv/bin

## Start the database, API (with reload) and Mailpit in Docker.
dev:
	docker compose -f deploy/compose.dev.yml up --build -d
	@echo "API: http://localhost:8000/api/health   Mail: http://localhost:8025   Web: run 'make web'"

## Stop the development stack (data is kept in the pgdata volume).
down:
	docker compose -f deploy/compose.dev.yml down

## Fake departments, sections, ~300 students, ~40 faculty and their roles (development database only).
seed:
	docker compose -f deploy/compose.dev.yml exec api python -m app.dev_seed

## Throw the development database away and start again, migrated and seeded.
reset:
	docker compose -f deploy/compose.dev.yml down -v
	docker compose -f deploy/compose.dev.yml up --build -d --wait
	docker compose -f deploy/compose.dev.yml exec api python -m app.dev_seed

## Start the web app on the host: http://localhost:3000
web:
	cd web && npm run dev

## Python 3.12 virtualenv for the server, and the web app's packages.
install:
	cd server && uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt
	cd web && npm ci

## Server tests against the kpp_test database of the development stack (start it with 'make dev' first).
test:
	cd server && .venv/bin/python -m pytest -p no:cacheprovider

## Everything CI checks before tests: ruff, web lint and type check.
lint:
	cd server && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd web && npm run lint && npx tsc --noEmit

format:
	cd server && .venv/bin/ruff format . && .venv/bin/ruff check --fix .

## lint + test + web build: what CI runs.
check: lint test
	cd web && npm run build
