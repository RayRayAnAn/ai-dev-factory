# AI Dev Factory v0.9.0-dev

Local, runnable AI-native multi-agent development control plane staging prototype.
Hermes Projects+Kanban remains the orchestration/human-gate source of truth; OpenHands is an optional execution backend and defaults off.

## Run

```bash
cd /Users/rayray/staging_ai_dev/ai-dev-factory-v0.1
source .venv/bin/activate
make dev     # LAN: http://192.168.31.242:8089/ (0.0.0.0); loopback also works
```

Production UI is served from `frontend/dist` at `/`, with assets under `/ui/assets`.
Legacy Vue-CDN bootstrap remains at `/static/app.js` for fallback only.

## Build + verify

```bash
make test        # pytest: 65 tests; measured coverage >=80 (84.36% local)
make build-web   # Vue3/TS/Vite/Tailwind production bundle
make build-docs  # VitePress lifecycle docs site at /docs-site/
make e2e-ui      # Playwright WebKit: 375/390/768 × 7 routes, overflow + JS errors
make e2e-docs    # Playwright WebKit: 375/768 × docs site
make e2e-execution # Playwright WebKit: real Chat SSE + read-only Terminal at 375/768
make verify-all
```

## Endpoints (v0.9 staging)

- `GET /api/health` — version 0.9.0-dev, SQLite health
- Projects: `GET/POST/DELETE /api/projects`, `GET /api/projects/{id}`
- Features: `GET/POST /api/features`, `PATCH /api/features/{id}/status`
- Feature→Task plan: `POST/GET /api/features/{id}/plan`; deterministic six-role draft, H1/H2 gates explicit, dispatch always not_dispatched (no Hermes task_id).
- Feature plan gate: `POST /api/features/{id}/plan/H1|H2` with required reviewer_name; records human decisions idempotently, still not_dispatched.
- Docs lifecycle: `GET/POST /api/docs`, `GET/PATCH /api/docs/{id}`, `PATCH /api/docs/{id}/status` (`draft/review/published`)
- Workspace: `GET /api/workspace/files|file`, safe-root traversal rejection; `.env`/keys return 403
- Git: `GET /api/workspace/git?action=status|log|diff`; non-repo returns explicit `git_unavailable`
- Board projection: `GET /api/cards/projection` read-only Hermes grouping; empty DB is `connected_empty`
- ExecutionAdapter: config/list sessions/events; Hermes default, OpenHands opt-in disabled
- Chat SSE: `GET /api/chat/config`, `POST /api/chat`; proxies local `/v1/chat/completions` with thinking_budget
- Terminal WS: `GET /api/workspace/terminal/config`, `/api/workspace/terminal?project_id=`; read-only allowlist
- GitHub webhook: `GET /api/github/config|deliveries`, `POST /api/github/webhook`; HMAC SHA256 required, dedup by X-GitHub-Delivery
- GitHub repo readiness: `GET /api/github/repo-readiness`; parse ci.yml jobs + ruleset required checks match, remote names only (no URLs/credentials), `actions_green=false` until real hosted evidence.
- Cron plan: `GET /api/cron/plan?project_id=`; safe `.cronjobs.yaml` parse only, runner disabled
- Model registry: `GET/POST /api/models`, `PATCH /api/models/{id}`, `POST /api/models/{id}/test`; local loopback/RFC1918 only
- Agent registry: `GET /api/agents/templates` (六角色), `GET/POST /api/agents`; template-only, no fake spawn
- Docs site: `/docs-site/`; OpenAPI: `/docs`

## Scope boundaries

- SQLite MVP is wired. PostgreSQL/Alembic production path and Compose postgres profile are skeleton, not migrated.
- No RBAC/auth yet; staging binds 0.0.0.0 for RFC1918 LAN access, public tunnel Host remains blocked.
- GitHub repo/remote/rulesets are not created or pushed from staging; CI workflow and ruleset JSON are repo-ready skeletons.
- GitHub webhook HMAC/dedup verified locally with dummy secret; live `GITHUB_WEBHOOK_SECRET` absent → 503 honest, no fabricated delivery. No remote repo/ruleset yet.
- GitHub repo readiness verified live: ci.yml parsed 4 jobs backend-tests/docs-build/frontend-build/secret-scan; ruleset required checks match=true; remote names=[] (local skeleton not pushed); head=86a693e; `actions_green=false` — no hosted Actions evidence, never fake green.
- Git-backed Cron plan verified live: `.cronjobs.yaml` parsed 2 jobs; runner_enabled=false, no local scheduler claim.
- Model registry verified live: `V4.1-oQ2e local` id=1, key_presence=true without echo; real POST test `127.0.0.1:8000/v1/models` HTTP200, ids V4.1-oQ2e/Qwen38-27B-bf16, latency30ms.
- Agent registry: six role templates actual; live `dev-ray-local` profile status=unlinked, `spawn_supported=false`, no fake Hermes worker/gateway.
- Feature→Task plan verified live: `POST /api/features/1/plan` HTTP201 → 6 roles dev-ray/product-manager/dev-master/test-master/code-reviewer/ci-runner; plan v1/v2, H1/H2 pending in draft UI click; `dispatch=not_dispatched`, no task_id field. H1 approval only records reviewer; H2 stays pending.
- Feature plan gates verified live: `POST /api/features/1/plan/H1` reviewer ray + H2 reviewer review-master → both gates `approved_by_human`, but dispatch still `not_dispatched` and items no task_id. Invalid gate/blank reviewer→422 (`plan_gate_invalid` / `reviewer_name_required`). UI filled reviewer and clicked H1/H2 on feature-1-v3; both approved, zero overflow.
- Chat SSE is locally verified against V4.1-oQ2e (reasoning+content, thinking_budget). RFC1918 LAN Host allowed; public Host returns 403 so anonymous tunnels cannot consume model compute.
- Terminal WS is read-only (`pwd/ls/git_status/git_log/git_diff`), staging enabled; auth_mode=none and public Host blocked until JWT/RBAC.
- Docker/Colima verified locally: Colima VM Ubuntu 24.04 / Docker engine 29.5.2, registry mirror daocloud; worker-runner image built (231MB).
- Compose sandbox smoke passed: pytest 1/1; container sees only task worktree, host home=false, Hermes secret=false, Docker socket=false, network=blocked(OSError), no secret env vars.
- Colima bind source must be VM-visible under host-mounted `$HOME`; host `/tmp` is guest tmp. Staging smoke used `TASK_WORKTREE=/Users/rayray/staging_ai_dev/sandbox-worktree`.
- Hermes board on this account currently tasks=0, so UI keeps honest `connected_empty` and never fabricates T1–T7 tasks.

## Next

- Public tunnel deferred; LAN-first staging until stable authenticated access exists.
- Chat SSE / Terminal WS JWT allowlist + audit.
- GitHub remote onboarding, native PR checks/rulesets application, hosted Actions green evidence.
