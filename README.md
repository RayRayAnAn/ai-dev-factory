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
make test        # pytest: 39 tests; measured coverage >=80 (81.09% local)
make build-web   # Vue3/TS/Vite/Tailwind production bundle
make build-docs  # VitePress lifecycle docs site at /docs-site/
make e2e-ui      # Playwright WebKit: 375/390/768 × 7 routes, overflow + JS errors
make e2e-docs    # Playwright WebKit: 375/768 × docs site
make e2e-execution # Playwright WebKit: real Chat SSE + read-only Terminal at 375/768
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
- Chat SSE: `GET /api/chat/config`, `POST /api/chat`; proxies local `/v1/chat/completions` with thinking_budget
- Terminal WS: `GET /api/workspace/terminal/config`, `/api/workspace/terminal?project_id=`; read-only allowlist
- Docs site: `/docs-site/`; OpenAPI: `/docs`

## Scope boundaries

- SQLite MVP is wired. PostgreSQL/Alembic production path and Compose postgres profile are skeleton, not migrated.
- No RBAC/auth yet; bind 127.0.0.1 only. Pinggy/Serveo anonymous demo URLs are temporary (60/10 min) and contain source IP; add access control before production.
- GitHub repo/remote/rulesets are not created or pushed from staging; CI workflow and ruleset JSON are repo-ready skeletons.
- Chat SSE is locally verified against V4.1-oQ2e (reasoning+content, thinking_budget). Public Host returns 403 so anonymous tunnels cannot consume model compute.
- Terminal WS is read-only (`pwd/ls/git_status/git_log/git_diff`), staging enabled; auth_mode=none and public Host blocked until JWT/RBAC.
- Docker/Colima verified locally: Colima VM Ubuntu 24.04 / Docker engine 29.5.2, registry mirror daocloud; worker-runner image built (231MB).
- Compose sandbox smoke passed: pytest 1/1; container sees only task worktree, host home=false, Hermes secret=false, Docker socket=false, network=blocked(OSError), no secret env vars.
- Colima bind source must be VM-visible under host-mounted `$HOME`; host `/tmp` is guest tmp. Staging smoke used `TASK_WORKTREE=/Users/rayray/staging_ai_dev/sandbox-worktree`.
- Hermes board on this account currently tasks=0, so UI keeps honest `connected_empty` and never fabricates T1–T7 tasks.

## Next

- Persistent authenticated public tunnel (Pinggy/Serveo ephemeral; Cloudflare Quick Tunnel CN error1015) and JWT/RBAC.
- Chat SSE / Terminal WS JWT allowlist + audit.
- GitHub remote onboarding, native PR checks/rulesets application, hosted Actions green evidence.
