# V025 Real Lifecycle E2E — 架构设计与 DoD（feature-1-v1）

| 字段 | 值 |
|---|---|
| plan_key | feature-1-v1 / v1 |
| feature | V025 Real Lifecycle E2E（module=lifecycle，priority H） |
| 状态 | **FROZEN v1** — 依据 H1 plan gate decision `feature-1-v1:H1`（reviewer=`v025owner`，app DB id=1 approved_at `2026-12-25T01:27:24.720155Z`；auditlog id=2） |
| 冻结范围 | 组件边界、数据契约、CLI/API schema、DB/migration plan、ADR-0001..0004 |
| 修订触发 | H1 comment 若纠正 A2 scope（audit CLI vs 其他 app），本文件升 v2；未修订前 dev-master 按本文实现 |
| 来源 | SRS `docs/01需求分析/01-01产品需求/v025-feature-1-v1-srs.md`；app contract `app/routers/kanban_dispatch.py` L125–231；docs-site lifecycle 01/02 |

## 1. 架构目标与边界

本 feature 的交付物是“真实生命周期 E2E 的可执行证据审计器”（由 dev-master 实现）+ repo docs-spec。系统不复制控制面 app、不起服务/UI，只读外部证据。

- 边界 B1：repo docs registry（Markdown 产物）为静态输入；不由本系统改写。
- B2：app e2e DB（`/tmp/v025-e2e-20261224.db`）与 Hermes board DB（v025-complete/kanban.db）为只读证据源。
- B3：H1/H2/T7 闸门属于 Hermes/app 人工路径；本系统只校验记录，不批准、不 unblock。
- B4：OpenHands/Projects/Factories 不接管状态机；ExecutionAdapter Hermes 默认。

## 2. 组件/模块边界（dev-master 实现映射）

| 模块 | 职责 | 输入 | 输出 |
|---|---|---|---|
| M1 docs-registry | 读取 repo stage00–08 目录/README/feature 文档，校验路径与文件名规范 | `--project-dir`（repo root） | docs inventory JSON |
| M2 evidence-reader | 只读 SQLite：app DB（project/feature/featuretaskdraft/kanbanlink/gatedecision/auditlog/document）与 board DB（tasks 表）；schema 缺失→honest error，不猜 | `--app-db`、`--board-db` | 归一化 evidence rows |
| M3 invariant-engine | C1–C7 校验（下表） | M1/M2 output | checks[{id,status,evidence,detail}] |
| M4 cli-report | CLI flags、JSON schema、exit code 0/2；无 stdout 伪造成功 | argv + M3 | report JSON / exit code |

## 3. 校验清单（C1–C7，均可由真实 DB/文档复现）

| check | 断言 | 证据字段 |
|---|---|---|
| C1 project/feature | project slug=v025-complete、workspace_root 指向 repo；feature id1 title/module/priority 与来源一致 | project.id/slug; feature.title/module/priority |
| C2 docs stages | `docs/` 含 00–08 阶段目录；stage01 SRS、stage02 architecture+ADR/API/DB/review 文件存在；文件名合规 | path/sha256/size |
| C3 plan contract | latest `feature-1-v1` v1 恰 6 行；role 顺序与 dependencies_json 链一致（dev-ray→PM→dev-master→test-master→reviewer→ci） | draft rows |
| C4 human gates | H1/H2 `featureplangatedecision` 存在、reviewer_name 非空；auditlog plan_gate_H1/H2 actor+approver | decision_key/reviewer/audit |
| C5 links/tasks | 恰 6 `KanbanTaskLink`；hermes_task_id 唯一且每个 id 在 board tasks 中存在并 title/assignee 匹配；assignee_profile 非空；允许非本 plan 的独立任务（如 smoke）但不计入链 | link rows + board tasks |
| C6 dispatch status | draft dispatch_status=dispatched_real；feature.status=开发中；partial/failed 不得标 real | status fields |
| C7 honesty/stale | gate_state 若与 decisions 不一致→finding（warn）；无伪造 task id/coverage；document registry 为空可如实报告 | findings[] |

> C7 warn 不改变 exit0（E2E 契约未要求 gate_state UI 同步）；但 finding 必须出现在 JSON，供 code-reviewer/下游 fix。

## 4. 数据模型（只读契约）

- app DB 表：`project(id,name,slug,workspace_root,board_slug)`、`feature(project_id,title,module,priority,status,reviewed_by)`、`featuretaskdraft(feature_id,plan_key,plan_version,role_code,title,acceptance_criteria_json,dependencies_json,gate_state,dispatch_status,approved_by_human,reviewer_name)`、`kanbantasklink(feature_id,plan_key,role_code,hermes_task_id,board_slug,assignee_profile)`、`featureplangatedecision(plan_key,gate_code,decision_key,reviewer_name,approved_at)`、`auditlog(action,target_type,target_id,actor,role)`、`document(project_id,stage,title,path,status,owner)`。
- board DB 表：`tasks(id,title,body,assignee,status,parents…)`（Hermes kernel schema）。
- 本 feature **不新增/迁移表**；详见 `02-02数据库设计/v025-feature-1-v1-db-migration-plan.md`。
- 审计产物结构（JSON schema）详见 `02-03API设计/v025-feature-1-v1-api-schema.md`。

## 5. API/CLI 契约（摘要）

- CLI：`python -m v025_lifecycle_audit audit --project-dir <repo> --app-db <db> --board-db <db> [--json]`
- 成功：stdout JSON `{"status":"ok","checks":[...],"findings":[warn...]}`，exit 0。
- 失败：`{"status":"failed","error_class":...}`，exit 2；不得打印假 pass。
- 库 API：`audit(project_dir, app_db_path, board_db_path) -> AuditReport`（纯函数式、无写副作用）。

## 6. 部署路径

- D1 local CLI（no server）：在 repo 运行，Python ≥3.11；`python -m compileall`/py_compile 为 dev-master build evidence。
- D2 CI（后续 ci-runner）：GitHub hosted Actions + PR checks/rulesets；不在本机 runner（ADR-0004）。
- D3 docs：repo `docs/` 与 CHANGELOG；registry publish 由 owner（当前 visibility 404，见 SRS F3）。

## 7. 安全/边界控制

- SEC1 只读 DB：打开 sqlite `mode=ro`（URI）或 query-only；禁止 INSERT/UPDATE/Alembic 对 app/board DB。
- SEC2 不读取 `.env`、vaultsecret、token；路径中含密钥一律不输出（honesty 403-like）。
- SEC3 无网络请求；CI evidence 由 ci-runner 真实 pipeline URL，本 CLI 只校验已有记录（taskartifact）。
- SEC4 人工闸门：agent 不自批/自 unblock；docapproval/docversion 空白不得伪造。

## 8. DoD 门禁（按角色）

| gate | 要求 | 证据 handle |
|---|---|---|
| dev-ray (本任务) | docs-spec+ADR 落盘；架构按 H1 record FROZEN；复核 finding | repo paths/sha256、H1 decision row |
| product-manager | T 清单+依赖顺序；H2 approval（已有 `feature-1-v1:H2` reviewer v025owner） | plan/decomposition doc |
| dev-master | 真实 build/run exit0；`python -m compileall` log；不伪报 coverage | commit/diff/run log |
| test-master | key path pytest 通过；失败→fix 卡回 dev-master | pytest log/exit code |
| code-reviewer | ruff/eslint/typecheck 通过；coverage≥80 artifact；失败回 dev-master | lint log、coverage artifact |
| ci-runner | PR checks/ruleset 绿；不在本机 runner | pipeline URL/jobs |

## 9. ADR index（全部 Accepted/Frozen）

- `adr-0001-python-stdlib-evidence-cli.md`：栈选型（Python stdlib CLI；拒绝 Java/GWT/Vaadin、FastAPI/Vue3 server、OpenHands takeover）。
- `adr-0002-readonly-evidence-boundary.md`：只读外部 DB + 真实 task id，不迁移/不伪造。
- `adr-0003-v025-plan-gates-real-dispatch.md`：H1/H2=plan_gate decisions+audit；dispatch 前置条件与 docs-site lifecycle H1 phrasing 差异。
- `adr-0004-hosted-ci-only.md`：GitHub hosted CI；拒绝本机 runner/self-hosted。

## 10. Pending / 未验证（诚实标记）

- P1 audit CLI 代码、build/run log：pending dev-master（本轮未实现，不伪造）。
- P2 pytest 覆盖/coverage≥80：pending test-master/code-reviewer。
- P3 CI pipeline URL/jobs：pending ci-runner；本机无 runner 结果。
- P4 docs registry publish/docapproval：pending owner（project visibility 404，agent 不自批）。
