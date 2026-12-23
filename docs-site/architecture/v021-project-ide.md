# v0.21 Project IDE 实施方案（最优路径）

目标：把当前“控制面 staging”演进成**面向开发者的单项目 IDE**——每个项目有独立 workspace、代码/文件展示与编辑、按 00–08 阶段落盘的文档目录、自己的 Agent 团队（leader 协调），聊天驱动开发。
保留 v0.20 已验证的 DB/Alembic/审计/RBAC/Vault/H1-H2/T7闸门/docs lifecycle/CI rulesets；移植 jar 的可复用概念，拒绝其 Java/Kingbase/硬编码默认。

## 1. 保留 vs 移植（证据驱动）

| 来源 | 保留/移植 |
|---|---|
| v0.20 | SQLite/PG Alembic、DB Feature/docs/artifact/history、H1/H2/T7人工闸门、RBAC/Vault/audit、GitHub 4-job ruleset/PR gate、证据台账 |
| jar（静态分析） | project→Hermes board+PM/leader；per-project 数字员工(profile/gateway/model/SOUL/cwd)；workspace bootstrap AGENTS/HERMES/rules + **docs 00–08模板(38个)**；Git UI面(status/diff/commit/branch)；Chat gateway代理/sessions/history/token usage；Terminal 只读→受控PTY；Kanban boards/list/log/archive；Feature backlog |
| jar（丢弃） | Java Spring Boot/Kingbase/Flyway off/ddl-auto update、硬编码DB/Dashboard/JWT默认、CORS*、明文model key入库、私有10.48 DB不可独立运行、jar内无前端 |

## 2. 架构与页面信息架构

- 后端仍单 Python FastAPI 单体（业务+Agent runtime/SSE）；SQLite MVP、PostgreSQL/Alembic 保留。
- Vue3+TS+Vite/Tailwind mobile-first；VitePress docs site 保留。
- **项目页从“详情”升级为 IDE shell**：`/#/projects/:id?tab=` 内嵌 tabs：
  1 Overview（项目元数据/board绑定）
  2 Code（文件树+编辑器+diffsave）
  3 Docs（00–08目录树+版本/审批）
  4 Agents（项目团队 roster + leader）
  5 Tasks（Feature backlog+六角色计划+H1/H2+T1–T7真实卡）
  6 Chat（项目上下文 SSE）
  7 Git（status/log/diff/commit/branch MVP）
  8 Terminal（allowlist→受控命令）
- 全局页保留：Dashboard/Projects/Docs/Features/Board/Execution/Agents。

## 3. 数据模型新增（Alembic v0.21）

- `agentprofile` 增列：`project_id`(index)、`leader_flag` bool、`role_code`；保留 gateway_port/api_key_env 配置注册。
- 新表 `kanbantasklink`：id, feature_id(index), plan_key, role_code, hermes_task_id(unique index), board_slug, created_at；**只在 CLI真实建卡成功后才写入**。
- `Document.path` 用于 docs-tree 落盘索引；不新增重复文档正文表。
- 可选 `projectidepref`（last tab）非MVP。

## 4. 后端模块/路由（可落地清单）

- `app/routers/project_team.py`
  - GET/POST `/api/projects/{id}/agents`；PATCH `{agent_id}` leader_flag/role_code
  - GET `/api/projects/{id}/team`（leader+roles）
- `app/workspace_bootstrap.py`
  - POST `/api/projects/{id}/bootstrap-docs`：复制 `templates/lifecycle/00–08` 到项目 workspace `docs/`
  - GET `/api/projects/{id}/docs-tree`：safe-root扫描，敏感目录403
- `app/routers/workspace.py` 扩展（安全闸门不变）
  - POST `/api/workspace/file-save|rename|copy|delete`；路径必须落在 project workspace_root，拒 traversal/symlink、403 `.env/*.pem/*.key/.ssh`
- `app/routers/git.py` 扩展 MVP
  - POST commit/branch checkout（白名单参数，subprocess `git -C root`）
- `app/routers/features.py`
  - POST `/api/features/{id}/dispatch-real`：H1+H2 approved + leader 存在 → `hermes kanban create` T1–T7；每卡 `--assignee <role> --project <slug>`，依赖 parent；用 `idempotency-key=feature-{id}-{role}` 防重；失败如实 `dispatch_failed`，不写 link/task_id。
- `app/routers/kanban_bind.py`
  - GET/PATCH `/api/projects/{id}/board-binding`：`hermes kanban boards create <slug> --switch` + `hermes project create … --board`
- Chat：`POST /api/chat` 增可选 `project_id`；server按 AGENTS.md/docs摘要注入上下文（不伪造文件）。
- Terminal：阶段化 allowlist→受控命令（make test/build/git status 等），任意 shell 延后。

## 5. 角色团队 + leader 映射

- 新增 commander 模板（jar: “流程监管与质量保障中心”）= **项目 leader**；协调 H1/H2、派卡、看板监控。
- 团队角色：commander(leader)、dev-ray(需求/架构)、product-manager(pm拆卡)、dev-master(fullstack实现)、test-master(qa测试)、code-reviewer(审查)、ci-runner(CI)。
- 每项目 AgentProfile=`Hermes profile`链接；gateway/model/SOUL/cwd 配置沿用 v0.20 registry，**spawn_supported=false 直到真实 profile/gateway smoke 证据**。
- leader不自动 unblock：H1/H2/T7仍 owner comment+unblock。

## 6. 分阶段落地 + DoD（每阶段真实验证）

| Phase | 内容 | DoD/证据 |
|---|---|---|
| P0（本轮已做） | 从 jar 静态提取38个 lifecycle docs模板到 `templates/lifecycle/`；核实 Kanban CLI写命令 | 文件数38、无jar执行、模板可读 |
| P1 | IDE shell + Code/Docs/Agents/Tasks tabs；workspace file-save/diff MVP | pytest全绿、build-web/e2e-ui overflow0 |
| P2 | Alembic projectagent/kanbanlink；team+leader registry API/UI | SQLite/PG upgrade head、curl roster真实 |
| P3 | bootstrap docs目录+docs-tree扫描；文档审批发布沿用 v0.20 | 真实项目 docs/00–08存在、scan count |
| P4 | dispatch-real→Kanban T1–T7；link表task_id；Board投影出现真实卡 | `hermes kanban list`与DB link一致、无伪造 |
| P5 | Chat项目上下文 + Git commit/branch MVP；Terminal受控命令 | SSE真实回答、git commit SHA证据 |
| P6（可选） | OpenHands session在worktree sandbox执行；artifact回写 | 容器隔离probe、session/event真实 |
| P7（可选） | preview/deploy/CI webhook（LAN-first，公网暂缓） | hosted Actions run id绿证 |

## 7. Kanban真实派发命令（已核实 CLI）

```bash
hermes kanban boards create <slug> --switch
hermes project create "<项目名>" /abs/workspace/path --board <slug> --use
hermes kanban create "T1 需求+架构" --assignee dev-ray --project <slug> \
  --body "产出 docs/spec+ADR；待owner H1 comment/unblock"
hermes kanban create "T2 拆任务" --assignee product-manager --parent <t1> --project <slug>
hermes kanban create "T3 实现" --assignee dev-master --parent <t2> --project <slug> \
  --workspace worktree:<path> --branch feat/<task-id>
```

## 8. 风险与护栏

- Kanban CLI写需 `HERMES_HOME=profile目录` + board pin；不能用home根导致 active profile/notifier错配。
- dispatch只在H1+H2 approved后；**绝不自动unblock/merge/deploy**。
- 所有workspace写路径 safe-root；`.env/*.pem/*.key/.ssh`403；terminal受控命令+危险拦截。
- jar模板静态复用，不执行jar代码；丢弃私有DB/Dashboard硬编码依赖。
- 版本号、README/health/tests同步；每阶段 commit+hosted CI（若推PR）4 jobs绿。
- 单用户LAN staging `APP_AUTH_MODE=none`；公网再启token/cookie登录。

## 9. MVP边界（不做）

- 不fork OpenHands后端；只REST adapter/sandbox。
- Monaco/CodeMirror重编辑器延后P2；MVP textarea+diff。
- 不做任意shell、自动merge/deploy、多租户计费/模型市场。
