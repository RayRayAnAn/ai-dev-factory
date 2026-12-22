NODE_BIN_DIR ?= /Users/rayray/tools/node24/node-v24.24.0-darwin-arm64/bin
export PATH := $(NODE_BIN_DIR):$(PATH)
TASK_WORKTREE ?= ./sandbox-worktree
export TASK_WORKTREE := $(TASK_WORKTREE)

.PHONY: dev test migrate build-web build-docs e2e-ui e2e-docs e2e-execution verify-all compose-api sandbox-smoke clean

dev:
	APP_HOST=0.0.0.0 APP_PORT=8089 .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8089 --reload

test:
	PYTHONPATH=. .venv/bin/pytest -q

migrate:
	.venv/bin/alembic upgrade head

build-web:
	cd frontend && npm run build

build-docs:
	cd docs-site && npm run build

e2e-ui:
	node scripts/verify-ui-v04.js

e2e-docs:
	node scripts/verify-docs-v04.js

e2e-execution:
	node scripts/verify-execution-v04.js

verify-all: test build-web build-docs e2e-ui e2e-docs e2e-execution
	curl -s http://127.0.0.1:8089/api/health

compose-api:
	docker compose up -d api

sandbox-smoke:
	docker compose --profile sandbox build worker-runner
	docker compose --profile sandbox run --rm worker-runner

clean:
	rm -f .data/app.db
