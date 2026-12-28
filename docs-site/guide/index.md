# 上手与功能地图

本页回答两件事：**这个控制面现在到底有哪些能力**，以及**你要用 Agent 开发一个新项目时，从这里怎么走**.

> 一句话：这是一个“AI 开发控制面 staging 原型”（v0.20）。它负责**登记项目/文档/Feature、生成六角色任务计划、记录人工闸门与证据台账**；但**不自动派发 Kanban 任务、不启动 Agent worker、不执行会话/通知投递**。真实的编排与执行仍在 Hermes Projects+Kanban。

## 1. 入口

- UI：`http://192.168.31.242:8089/`（本机回环 `http://127.0.0.1:8089/` 也可）
- OpenAPI：同源 `/docs`
- 生命周期文档：同源 `/docs-site/`
- 健康账本：`GET /api/health`

UI 页面（Hash 路由）：

| 路径 | 用途 |
|---|---|
| `/#/dashboard` | 总览：项目/文档/Feature/Hermes任务投影/各集成状态 |
| `/#/projects` | 项目 registry，新建/查看；详情含 Files/Git/Terminal |
| `/#/docs` | 文档 registry，00–08 生命周期 + 审批/版本 |
| `/#/features` | Feature backlog：建 Feature、生成六角色计划、记录 H1/H2 闸门 |
| `/#/board` | Hermes Kanban **只读投影**（当前本机 board 0任务 → `connected_empty`） |
| `/#/execution` | ExecutionAdapter / Chat SSE / 只读 Terminal |
| `/#/agents` | 六角色模板 + AgentProfile registry + Gateway 配置 |

## 2. 能力三档（诚实边界）

### ✅ 端到端可用（有实测证据）
- 项目 CRUD、文档 lifecycle（draft/review/published）+ 审批闸门与版本快照
- Feature backlog + 状态流转、六角色任务计划草稿（`dispatch=not_dispatched`）
- H1/H2 人工确认记录（需填 reviewer_name；仅登记，不派发）
- Feature review/history/dispatch 请求台账（dispatch 仍 `not_dispatched`，无 Hermes task_id）
- Task artifact 证据台账（commit/diff/test/pipeline/coverage 齐全才 `complete`）
- Workspace Files/Git 浏览、只读 Terminal（pwd/ls/git_status/git_log/git_diff）
- Chat SSE 代理本机 V4.1-oQ2e（需 `thinking_budget`，否则 content 可能为空）
- Project member RBAC、Vault Fernet 密文登记、audit_log
- SQLite/PostgreSQL Alembic（head 20 tables）、备份/恢复校验、GitHub webhook/readiness
- Agent/Gateway **配置**登记（端口 18000–18999、api_key_env 名，不回显密钥）

### ⚠️ 登记但不落地（honest off）
- `dispatch` → Hermes Kanban task_id：**未接入**
- Agent worker/gateway spawn：`spawn_supported=false`
- ExecutionSession：Hermes 需真实 task_id；OpenHands opt-in **默认关闭**
- Notification delivery：`delivery_enabled=false`
- Job runner / Cron runner：`runner_enabled=false`

### 🔒 安全闸门
- `APP_AUTH_MODE=token` 时：Chat/Terminal 需 Bearer；viewer 角色禁止模型计算
- 公网 Host（非 RFC1918/loopback）一律拒绝 Chat/Terminal
- Workspace API 对 `.env`/密钥/`.ssh` 返回 403

## 3. 你要用 Agent 开发新项目：从这里怎么上手

### Step 0 — 认清分工
- **Hermes Projects+Kanban = 编排与人工闸门主事实源**：T1–T7 卡、owner comment+unblock。
- **本控制面 = 登记/计划草稿/闸门记录/证据台账 + Hermes 只读投影**。
- 本机真实 Hermes board `v025-complete`：**done8，其他状态0**；App 只读投影，不伪造任何 Kanban 卡或执行会话。

### Step 1 — 新建项目
`/#/projects` → ＋新建项目，填：
- `name`, `slug`
- `workspace_root`：**真实代码目录绝对路径**
- `repo_owner`/`repo_name`（可空）、`default_branch`

### Step 2 — 写生命周期文档
`/#/docs` → ＋新建文档，按 stage `00 立项 → 01 需求 → 02 架构 … 08 复盘`。
发布闸门：`PATCH /api/docs/{id}/status published` 前必须 `POST /api/docs/{id}/approve`（当前版本 approved）。

### Step 3 — Feature + 六角色计划
`/#/features` → ＋新建 Feature（挂 project_id）→「生成六角色任务计划（不派发）」：
dev-ray / product-manager / dev-master / test-master / code-reviewer / ci-runner。
填「人工确认者」→记录 H1（需求/架构）与 H2（拆卡）。**计划 ≠ 派发**。

### Step 4 — 评审与证据
- `POST /api/features/{id}/review`（需 reviewer）→ 待审查转待派发
- `POST /api/features/{id}/dispatch` → 只登记请求（honest `not_dispatched`）
- `POST /api/task-artifacts`：commit_sha/diff_path/test_log/pipeline_url/coverage 齐全才算 complete

### Step 5 — 真实开发闭环走 Hermes
按你的角色链在 Hermes Kanban（对应 profile board）建 T1–T7：
- dev-ray 需求/架构 → **人工确认 H1**
- product-manager 拆任务 → **人工确认 H2**
- dev-master worktree/分支实现 + 自编译连通
- test-master unit/E2E（覆盖率≥80% artifact）
- code-reviewer 规范/安全审查；失败回 dev-master fix 卡并通知人工
- ci-runner PR checks/rulesets（4 contexts: backend-tests/frontend-build/docs-build/secret-scan）
- T7 owner 人工 merge/deploy
本控制面的 `/#/board` 会只读投影这些真实任务；证据台账可同步登记。

## 4. Chat / Terminal 怎么用

当前本机 staging（LAN-first）运行 `APP_AUTH_MODE=none`，UI 内直接可用：
- Execution → Chat SSE：输入问题即走本机模型；V4.1 必须带 thinking_budget
- Execution/ProjectDetail → Terminal：只读 allowlist，命令写入 audit

切回 token 模式（将来公网/多用户）后：
```bash
# Chat SSE 需 Bearer；UI 目前不带令牌，届时需加登录入口或走 API
curl -N http://127.0.0.1:8089/api/chat \
  -H "Authorization: Bearer $APP_API_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}],"thinking_budget":64,"max_tokens":128}'
```
```bash
# Terminal WS 需 Bearer（浏览器 WebSocket API 不能自定义 header，须后端 cookie/query 方案）
```

## 5. 常用自检命令

```bash
cd /Users/rayray/staging_ai_dev/ai-dev-factory-v0.1
curl -s http://127.0.0.1:8089/api/health        # version/db_backend/db_healthy
curl -s http://127.0.0.1:8089/api/auth/status   # mode/token_configured/role
curl -s http://127.0.0.1:8089/api/cards/projection
make test && make build-web && make e2e-execution
```

## 6. 不要误解的地方

- 「派发/启动 Agent」按钮存在 ≠ 会自动建卡/起 worker；当前一律 honest off。
- `/#/board` 空不是 bug：本机 Hermes board 真的没有任务。
- Chat 回答为空多半是 thinking_budget 太小/未给，不是没连通。
- Agent registry 的 `spawn_supported=false` 是如实边界，不是配置失败。

## 7. 示例用例（可直接跑）

仓库内已有一个完整闭环示例：`tests/test_example_full_flow.py`

```bash
cd /Users/rayray/staging_ai_dev/ai-dev-factory-v0.1
PYTHONPATH=. .venv/bin/pytest -q tests/test_example_full_flow.py
# 1 passed — 建项目→立项文档审批发布→Feature六角色计划→H1/H2闸门
# →评审待派发→dispatch登记 not_dispatched→证据 complete/incomplete 全断言
```

把它当作模板：改 `name/slug/workspace_root/repo_owner/repo_name` 为你的真实项目，
其余步骤照抄；最后到 Hermes Kanban 建 T1–T7（控制面不会代你派工）。
