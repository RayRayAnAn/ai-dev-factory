# AGENTS.md — AI Dev Factory staging

## Stack
- Backend: Python 3.11 (`uv` venv), FastAPI + SQLModel, SQLite MVP; Alembic/PostgreSQL production path is skeleton.
- Frontend: Vue 3 + TypeScript + Vite 7 + TailwindCSS 3, Vue Router hash history, Pinia. Base `/ui/`.
- Docs: VitePress 1.6, base `/docs-site/`, lifecycle stages `00–08`.
- CI: GitHub hosted Actions workflow + branch ruleset JSON skeleton; no local Runner.

## Commands
```bash
make test        # PYTHONPATH=. .venv/bin/pytest -q
make build-web   # vue-tsc --noEmit && vite build (frontend/dist)
make build-docs  # vitepress build (docs-site/.vitepress/dist)
make e2e-ui      # Playwright WebKit 375/390/768, all routes
make e2e-docs    # Playwright WebKit docs site 375/768
```

## Conventions / guardrails
- Keep all SQLModel table classes in one `app/models.py` registry.
- Tests import local package: always `PYTHONPATH=.`.
- Build frontend/docs **before** serving dist; FastAPI mounts `/ui` and `/docs-site` only when dist exists.
- Never fabricate Hermes Kanban tasks, CI green status, OpenHands sessions, coverage numbers or Docker isolation.
- Hermes `tasks/task_comments` are gate truth; projection is read-only. H1/H2/T7 remain owner comment+unblock.
- Secrets: PAT/API key/session key/HMAC only in profile `.env` mode600/Vault; workspace API must 403 `.env`, `*.pem/.key`, `.hermes/secrets/.ssh`.
- Bind 127.0.0.1; CORS whitelist local origins only.
- Chat POST and Terminal WS enforce `is_local_host`: public tunnel Host returns 403/close, no anonymous model compute or shell.
- Mobile baseline: 375/390 bottom tabs, 768+ sidebar; no horizontal overflow and controls ≥44px.
