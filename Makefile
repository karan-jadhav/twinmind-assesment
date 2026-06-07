API_PORT ?= 8000

.PHONY: api worker dev infra migrate test

api:
	uv run fastapi dev backend/main.py --port $(API_PORT)

worker:
	uv run celery -A backend.worker.celery_app:celery_app worker --loglevel=info

dev:
	API_PORT=$(API_PORT) uv run honcho start -f Procfile.dev

infra:
	docker compose up -d postgres redis minio minio-init

migrate:
	uv run alembic upgrade head

test:
	uv run pytest backend/tests/unit
