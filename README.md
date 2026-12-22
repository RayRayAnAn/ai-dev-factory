# AI Dev Factory v0.4.0-dev

Local, runnable AI-native multi-agent development control plane staging prototype.
Hermes Projects+Kanban remains the orchestration/human-gate source of truth; OpenHands is an optional execution backend and defaults off.

## Run

```bash
cd /Users/rayray/staging_ai_dev/ai-dev-factory-v0.1
source .venv/bin/activate
make dev     # http://127.0.0.1:8089/
```

Production UI is served from `frontend/dist` at `/`, with assets under `/ui/assets`.
Legacy Vue-CDN bootstrap remains at `/static/app.js` for fallback only.

## Build + verify

```bash
make test        # pytest, currently 26 tests
make build-web   # Vue3/TS/Vite/Tailwind production bundle
make build-docs  # VitePress lifecycle docs site at /docs-site/
make e2e-ui      # Playwright WebKit: 375/390/768 × 7 routes, overflow + JS errors
make e2e-docs    # Playwright WebKit: 375/768 × docs site
make verify-all
```

## Endpoints (v0.4 staging)

- `GET /api/health` — version 0.4.0-dev, SQLite health
- Projects: `GET/POST/DELETE /api/projects`, `GET /api/projects/{id}`
- Features: `GET/POST /api/features`, `PATCH /api/features/{id}/status`
- Docs lifecycle: `GET/POST /api/docs`, `GET/PATCH /api/docs/{id}`, `PATCH /api/docs/{id}/status` (`draft/review/published`)
- Workspace: `GET /api/workspace/files|file`, safe-root traversal rejection; `.env`/keys return 403
- Git: `GET /api/workspace/git?action=status|log|diff`; non-repo returns explicit `git_unavailable`
- Board projection: `GET /api/cards/projection` read-only Hermes grouping; empty DB is `connected_empty`
- ExecutionAdapter: config/list sessions/events; Hermes default, OpenHands opt-in disabled
- Docs site: `/docs-site/`; OpenAPI: `/docs`

## Scope boundaries

- SQLite MVP is wired. PostgreSQL/Alembic production path and Compose postgres profile are skeleton, not migrated.
- No RBAC/auth yet; bind 127.0.0.1 only. Public Serveo demo URL is ephemeral and contains source IP; add access control before production.
- GitHub repo/remote/rulesets are not created or pushed from staging; CI workflow and ruleset JSON are repo-ready skeletons.
- Chat SSE/Terminal WS/ACP/Docker sandbox isolation are not claimed as verified until Docker is installed and contract tests pass.
- Hermes board on this account currently tasks=0, so UI keeps honest `connected_empty` and never fabricates T1–T7 tasks.

## Next

- Docker/Compose isolation smoke once docker+colima are available.
- Chat SSE / Terminal WS JWT allowlist + audit.
- GitHub remote onboarding, native PR checks/rulesets application, hosted Actions green evidence.
