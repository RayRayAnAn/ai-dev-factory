# AGENTS.md — AI Dev Factory staging

## Stack
- Backend: Python 3.11 (`uv` venv), FastAPI + SQLModel, SQLite MVP; PostgreSQL production path verified v0.11 via Compose `postgres` profile + psycopg; app runtime selects backend from `APP_DATABASE_URL`.
- Alembic v0.18: baseline `aa58084e4176` + `f221cccfe7c3` (auditlog) + `bbb13f190843` (taskartifact/featurehistory/docversion/docapproval, feature reviewed_by/review_at) + `15ffc97a2458` (notificationsub/jobqueue) + `0b54f7421feb` (agentprofile gateway_port/api_key_env) + `fe4241158d28` (projectmember/vaultsecret); SQLite/PostgreSQL upgrade head verified 20 public tables incl alembic_version; downgrade base leaves alembic_version only. Do not claim hosted/production deploy green until real evidence.
- Tests always use the SQLite fixture DB (`APP_DATABASE_URL` cleared in conftest); PostgreSQL integration test creates/drops its own throwaway DB (`make test-pg`).
- Frontend: Vue 3 + TypeScript + Vite 7 + TailwindCSS 3, Vue Router hash history, Pinia. Base `/ui/`; views Dashboard/Projects(+Detail Files/Git/Terminal)/Docs/Features(plan/workflow)/Board(cards)/Execution/Agents(v0.19 registry).
- Docs: VitePress 1.6, base `/docs-site/`, lifecycle stages `00–08`.
- CI: GitHub hosted Actions workflow + branch ruleset applied active id `30278549` after repo public transition; main only via PR (review_count0 solo owner, strict 4 required checks); direct push rejected; PR #1 run `51219196058` 4/4 success, merge blocked before checks HTTP405 then merged after green HTTP200 sha13045ff. No local Runner.
- Remote onboarding: repo `RayRayAnAn/ai-dev-factory` transitioned public (private=false); staging push HTTPS + PAT askpass; SSH key upload blocked by PAT scope, SSH443 pending.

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
- Bind 0.0.0.0 for staging RFC1918 LAN; Chat POST/Terminal WS allow private LAN Host but public tunnel Host returns 403/close.
- Chat POST and Terminal WS enforce `is_local_host`: public tunnel Host returns 403/close, no anonymous model compute or shell.
- Auth v0.14: `APP_AUTH_MODE=none|token`; secret only env mode600 (never echo/commit); Chat SSE/Terminal WS require `Authorization: Bearer`; denials + terminal commands written to auditlog via `/api/audit`. Auth/RBAC v0.20 role semantics: APP_AUTH_ROLE validated admin/approver/dev/viewer; token Chat compute only admin/approver/dev (viewer→403 role_forbidden_model_compute, invalid→503 auth_role_invalid); Terminal WS valid roles read-only allowlist/invalid closed; audit `rbac_denied` recorded. Single-user admin token staging, per-member registry deferred multi-user.
- Audit v0.14: `GET /api/audit?action=&limit=`; record plan gates H1/H2 (actor reviewer), document publish transitions, terminal commands, auth denials; detail_json never contains secrets.
- GitHub webhook: secret absent →503 honest; invalid HMAC→403; dedup X-GitHub-Delivery unique table, store only safe metadata (repo/action/ref/pr).
- GitHub repo readiness: parse ci.yml jobs + ruleset required_status_checks; mismatch → `repo_skeleton_invalid`; only remote names returned (never URLs/credentials); `actions_green=false` until real hosted Actions evidence.
- Cron plan: `.cronjobs.yaml` safe YAML, max64KB; runner_enabled=false — parse only, never claim local scheduling.
- Model registry: loopback/RFC1918 endpoints only; `api_key_env` stores env name not secret value; test connection response never echoes key.
- Agent registry: six role templates, `spawn_supported=false`, profiles start `unlinked`; never claim Hermes worker/gateway spawn.
- Feature→Task plan: deterministic six-role draft; H1/H2 states explicit (H2 always pending), `dispatch_status=not_dispatched`; never fabricate Hermes task_id/Kanban cards.
- Feature plan gates: `POST /api/features/{id}/plan/H1|H2` requires non-empty reviewer_name; decision_key idempotent per plan+gate; even H1+H2 approved still dispatch=not_dispatched, no auto-approval.
- Feature review v0.15: `POST /api/features/{id}/review` requires reviewer (blank→422), sets reviewed_by/review_at, 待审查→待派发; dispatch still honest not_dispatched (no Hermes task_id); history table records reviewed/status_change/dispatch_requested.
- Task artifacts v0.15: evidence_status=complete only when commit_sha/diff_path/test_log/pipeline_url/coverage all present; missing_json lists gaps; never fabricate evidence.
- Doc gate v0.15: publish requires an approved `docapproval` for the current doc.version else 409 doc_approval_required; publish increments version and writes `docversion` snapshot with approver; rejected approval does not unlock.
- Notifications v0.16: subscription registry only (`delivery_enabled=false`); owner_profile default None per named adapter rule; never claim Feishu/Kanban delivery.
- Job queue v0.16: status queued/cancelled via API but `runner_enabled=false`; retry only from failed/cancelled, increments count resets queued; never fabricate execution/done.
- Agent gateway v0.17: port registry 18000–18999 + api_key_env name only; spawn_supported=false (Hermes HERMES_HOME pin/adapter unverified); conflict→409, stop clears config only.
- Backup/restore v0.17: `make backup` SQLite sqlite3 .backup / PG docker pg_dump gzip; `make restore-check FILE=` verifies integrity/tables/version, PG into throwaway DB then drops; backups mode700 gitignored.
- RBAC: v0.18 projectmember roles admin/approver/dev/viewer; gates/review/docs approval enforce approver/admin only when members exist (legacy no-members permissive); duplicate→409, invalid role→422. v0.20 token-mode single actor env role semantics same enum; per-member registry deferred single-user.
- Vault v0.18: APP_VAULT_KEY Fernet env mode600; ciphertext stored, plaintext/value never echoed/stored; verify endpoint boolean only; missing/invalid key →409 vault_key_unavailable.
- Mobile baseline: 375/390 bottom tabs, 768+ sidebar; no horizontal overflow and controls ≥44px.
- Docker/Colima sandbox: task worktree bind source must be VM-visible under host-mounted `$HOME`; host `/tmp` is guest tmp.
- Compose plugin: Docker CLI needs `~/.docker/cli-plugins/docker-compose`; brew caveat `cliPluginsExtraDirs` did not work on Docker 29.5.
- Dockerfile `RUN pip install "pytest>=8,<9"`: version spec must be quoted; unquoted sh treats `>` as redirect.
- Verified sandbox: network none blocks egress; container sees only task worktree, no host home/secrets/Docker socket.
- Alembic v0.11 baseline: revision `aa58084e4176` from SQLModel.metadata (10 app tables); fresh SQLite upgrade/downgrade verified; live DB stamped head at 11 tables/revision. `APP_DB_PATH/APP_DATABASE_URL` override env.py; SQLite batch mode. PostgreSQL verified live v0.11 via Compose postgres:16 + psycopg 3.3.10 (upgrade head=11 public tables, downgrade base=alembic_version only); runtime `db_backend` reported without credentials. Do not claim PostgreSQL migration green until real DB evidence.
