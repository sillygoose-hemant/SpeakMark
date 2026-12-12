.PHONY: install dev dev-mock backend frontend test test-backend test-frontend e2e lint format types deploy

install:
	cd backend && uv sync --extra ml
	cd frontend && pnpm install

# Backend on :8000 and Vite on :5173 (proxying /api and /ws).
dev:
	$(MAKE) -j2 backend frontend

dev-mock:
	SPEAKMARK_MOCK=1 $(MAKE) -j2 backend frontend

backend:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && pnpm dev

test: test-backend test-frontend

test-backend:
	cd backend && uv run pytest -q

test-frontend:
	cd frontend && pnpm test

e2e:
	cd frontend && pnpm e2e

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && pnpm lint && pnpm typecheck

format:
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd frontend && pnpm format

# Regenerate frontend/src/types/ws.ts from backend/app/schemas/ws.py.
types:
	cd backend && uv run python scripts/gen_ws_types.py ../frontend/src/types/ws.ts
	cd frontend && pnpm exec prettier --write src/types/ws.ts

# Pilot deployment on one VM (see README "Deploy").
deploy:
	test -f .env || (echo "Create .env from .env.example first" && exit 1)
	docker compose -f deploy/docker-compose.prod.yml --env-file .env up -d --build
