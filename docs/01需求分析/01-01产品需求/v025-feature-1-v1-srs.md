# V025 Real Lifecycle E2E — 需求规格说明书（SRS）

| 字段 | 值 |
|---|---|
| feature_id | 1 |
| title | V025 Real Lifecycle E2E |
| module / priority | lifecycle / H |
| plan_key | feature-1-v1（plan_version=1，6 角色草案） |
| project | V025 Complete Lifecycle（slug `v025-complete`，board_slug `v025-complete`） |
| workspace_root | `/Users/rayray/projects-e2e-v025/1/v025-complete` |
| 人工确认人 | `v025owner`（app DB feature.reviewed_by；H1/H2 plan gate reviewer） |
| 文档版本/状态 | v1 / draft（repo + docs registry 待 owner publish） |
| 架构冻结依据 | H1 plan gate decision `feature-1-v1:H1`，reviewer=`v025owner` |
| 日期 | app DB created_at `2026-12-25T01:27Z`（本机 Dec 24 17:27） |

## 0. 来源与证据（source-first，均为真实读取）

- e2e app DB：`/tmp/v025-e2e-20261224.db`（app 服务 port 8094，`APP_DB_PATH=/tmp/v025-e2e-20261224.db`、`PROJECT_BASE_ROOT=/Users/rayray/projects-e2e-v025`）。
  - `project` id=1：name=V025 Complete Lifecycle，slug=v025-complete，workspace_root=`/Users/rayray/projects-e2e-v025/1/v025-complete`，board_slug=v025-complete。
  - `feature` id=1：title=V025 Real Lifecycle E2E，module=lifecycle，priority=H，status=开发中，reviewed_by=v025owner。
  - `featuretaskdraft` id=1..6：plan_key=feature-1-v1，roles dev-ray/product-manager/dev-master/test-master/code-reviewer/ci-runner，dispatch_status=dispatched_real，approved_by_human=1，reviewer_name=v025owner。
  - `featureplangatedecision` id=1/2：H1/H2，decision_key=feature-1-v1:H1 / feature-1-v1:H2，reviewer_name=v025owner。
  - `auditlog` id=1 feature_review(actor v025owner)、id=2 plan_gate_H1、id=3 plan_gate_H2（role approver，created 01:27）。
  - `kanbantasklink` id=1..6：hermes_task_id=t_32cee433/t_5c6d7333/t_112e0330/t_6f0a81fc/t_88ff7855/t_a2a35a17，board_slug=v025-complete。
  - `document` / `docversion` / `docapproval`：截至读取时为空（docs registry 尚无条目）。
- Hermes board DB：`/Users/rayray/.hermes/kanban/boards/v025-complete/kanban.db`，6 个真实 task id 与 `kanbantasklink` 一一对应；task body 含 `role=…`、`plan_key=feature-1-v1` 与相同 acceptance criteria。
- 项目 docs 脚手架：repo `docs/00立项阶段`…`08经验总结`，每阶段 README 模板；`docs/README.md` 文档规范（小写英文+`-`、Markdown、CHANGELOG）。
- app 真实派发契约：`/Users/rayray/staging_ai_dev/ai-dev-factory-v0.1/app/routers/kanban_dispatch.py`
  - L125–132：未 review→409 `review_required`；无 plan→409 `feature_plan_required`；H1/H2 决策缺失→409 `human_gates_pending`。
  - L159–207：逐角色 CLI create，仅解析真实 task id 才写 `KanbanTaskLink`；失败即停链（create_failed/create_unparsed），无伪造 id。
  - L208–231：6/6 created → feature status=开发中 + FeatureHistory `dispatched_real`；返回 dispatch state。
- 上游 docs-spec：`/Users/rayray/staging_ai_dev/ai-dev-factory-v0.1/docs-site/lifecycle/01-requirements.md`（L6 H1：dev-ray 产出需求/架构 → worker block，owner comment+unblock）、`02-architecture.md`（ADR、API schema、DB migration plan；Python 单体，拒绝 Java/GWT/Vaadin）。

## 1. 背景与目标

本 feature 是 **V025 Real Lifecycle E2E**：在 `v025-complete` 项目与真实 Hermes Kanban board 上，跑通 V025 的“人工闸门 → 真实六角色派发 → 各角色可验收产物”完整链路，并留下可审计证据；不伪造 task id、覆盖率或 pipeline。

- 目标 G1：六角色链（dev-ray → product-manager → dev-master → test-master → code-reviewer → ci-runner）依赖顺序与真实 task 链接一致。
- 目标 G2：每个角色的产物有可观测 DoD（文档路径/sha、build/run exit0、pytest、覆盖率 artifact、CI pipeline URL）。
- 目标 G3：H1/H2 闸门由具名人工 reviewer 记录（app plan gate + auditlog）；未批准不得真实派发。
- 目标 G4：本仓库产出 docs-spec（01 需求、02 架构/ADR/API/DB）并冻结架构，供后续角色消费。

## 2. 范围（in scope）

1) repo docs-spec：`docs/01需求分析/01-01产品需求/v025-feature-1-v1-srs.md`（本文件）。
2) repo 02 设计：架构、ADR-0001..0004、API/CLI schema、DB/migration plan、spec/ADR 复核记录。
3) dev-ray 冻结架构的依据：H1 `feature-1-v1:H1` decision（reviewer v025owner，auditlog id=2）——本文件发布时架构状态为 FROZEN。
4) 后续角色消费上述文档：product-manager 拆卡、dev-master 实现并自编译、test-master pytest/E2E、code-reviewer ruff/typecheck+coverage≥80、ci-runner hosted CI。
5) 可执行产物（由 dev-master 实现，当前 pending）：`v025_lifecycle_audit` CLI ——读 repo docs + app/board SQLite（只读），按 C1–C7 校验本 E2E 契约，输出 JSON + exit code。

## 3. 非目标（non-goals）

- NG1：不在本仓库复制或重写 ai-dev-factory 控制面 app；不建生产 Vue3/H5 UI。
- NG2：不使用 Java/GWT/Vaadin 浏览器 UI（ADR-0001 rejected）。
- NG3：不让 OpenHands/Projects/Factories 接管 H1/H2/T7 闸门；Hermes board 只读投影。
- NG4：不在本机跑 CI runner；只用 GitHub hosted Actions + PR checks/rulesets。
- NG5：不伪造 task_id、commit/diff、test log、coverage、pipeline URL；未验证一律 pending/incomplete。

## 4. 角色与验收口径（逐字对齐 featuretaskdraft acceptance_criteria）

| role | title | acceptance criteria（plan 原文） | 依赖 |
|---|---|---|---|
| dev-ray | 复核架构/spec 与 ADR | 「产出/更新 docs-spec 与 ADR」「H1人工确认后才冻结架构」 | [] |
| product-manager | 拆解 Feature 为可验收子任务 | 「输出任务清单与依赖顺序」「H2人工确认后才派发」 | [dev-ray] |
| dev-master | 实现 Feature 并自编译连通 | 「真实构建/运行通过」「不伪报覆盖率」 | [product-manager] |
| test-master | 单元与验收案例验证 | 「关键路径 pytest/用例通过」「失败 fix 卡回 dev-master」 | [dev-master] |
| code-reviewer | 规范审查 + 覆盖率门禁 | 「ruff/eslint/typecheck 通过」「coverage≥80，失败回 dev-master」 | [test-master] |
| ci-runner | GitHub hosted CI 门禁 | 「PR checks/ruleset绿证」「不在本机跑 runner」 | [code-reviewer] |

## 5. 功能需求（FR）

- FR-01 docs-spec：01 SRS + 02 架构/ADR/API schema/DB migration plan 存在且可读；文件名遵循 `docs/README.md`（小写英文、`-` 分隔）。
- FR-02 plan contract：最新 plan_key=feature-1-v1、plan_version=1，恰好 6 行角色草案；dependencies_json 严格为顺序链（dev-ray→PM→dev-master→test-master→reviewer→ci）。
- FR-03 gates：H1/H2 decision 必须具名 reviewer（非空）；auditlog 记录 actor+role=approver；缺失 H1/H2 → dispatch-real 409 `human_gates_pending`（app 契约）。
- FR-04 real dispatch：dispatch-real 仅当 review+plan+H1/H2 齐备；六个真实 CLI task id + `KanbanTaskLink`（唯一 hermes_task_id、assignee_profile）；6/6 成功才 `dispatched_real`，部分失败→dispatch_partial/not_dispatched。
- FR-05 honesty：CLI 只解析真实 `id/task_id`；不可解析即 create_unparsed，不补造 id。featuretaskdraft 的 gate_state/dispatch_status 需如实反映（见复核 finding F1）。
- FR-06 executable audit CLI（proposed，pending dev-master）：输入 `--project-dir`、`--app-db`、`--board-db`；校验 C1–C7（见 02-01 架构与 API schema）；成功 exit0，失败 exit2；JSON `status/checks/findings`。
- FR-07 docs registry（可选）：app `/api/docs` 可登记 stage01/02 Document + path/content_md；当前因 project owner_account_id=null 导致 `project_not_visible_for_account`，registry 登记待 owner/account token（见复核 finding F3）。

## 6. 非功能需求（NFR）

- NF1 honesty：所有 artifact handle 为真实路径/sha/exit code/URL；无网络或未验证项标 pending。
- NF2 evidence boundary：审计只读 app e2e DB + Hermes board DB；不写、不迁移外部 schema（ADR-0002）。
- NF3 deterministic：纯 Python stdlib + sqlite3，无服务依赖；同一 DB/文档输入结果可复现。
- NF4 docs规范：Markdown、小写英文文件名；CHANGELOG 版本记录。
- NF5 quality gate：pytest key path pass、coverage≥80 artifact；ruff/typecheck 通过（code-reviewer）；失败回 dev-master fix 卡。
- NF6 CI：GitHub hosted PR checks/rulesets 全绿；不在本机跑 runner。
- NF7 stack boundary：Python 单体/CLI，拒绝 Java/GWT/Vaadin；Hermes ExecutionAdapter 默认、OpenHands opt-in off。

## 7. DoD / H1 冻结条款

- DOD-1：01/02 docs-spec 产出并落盘 repo（本文件 + architecture + ADR + api/db）。
- DOD-2：架构冻结条件 = H1 plan gate decision `feature-1-v1:H1` 存在且 reviewer=`v025owner`（app DB id=1 approved_at `2026-12-25T01:27:24.720155Z`；auditlog id=2）。未满足不得标 FROZEN。
- DOD-3：ADRs 状态 Accepted/Frozen；每条含替代方案与拒绝理由，不引入不必要 Java/App。
- DOD-4：复核记录列出与 app v025 契约、docs-site lifecycle spec 的差异 finding；不伪报 benchmark/test（本轮 dev-ray 未跑代码测试，标 pending）。

## 8. 假设与未决问题（不编造答案）

- A1：feature record 仅有 title/module/priority，无 PRD/描述；本 SRS 由 title + plan acceptance criteria + app dispatch contract 推导，owner 可在 H1 comment 纠正。
- A2：可执行产物（audit CLI）是 dev-ray 架构提案，dev-master 尚未实现/编译；状态 pending。若 owner 指定其他 app（如 FastAPI/Vue3），需 H1 comment 修订架构。
- A3：H1/H2 plan gate 在派发前（01:27）记录；`docapproval`/`docversion` 为空，无 artifact-level 文档批准。本文件冻结依据 plan gate record（验收口径明文要求），不伪造 doc approval。
- A4：`featuretaskdraft.gate_state=h1_pending_h2_pending` 与已存在的 H1/H2 decisions 不一致（stale finding F1）；dispatch-real 实际读 decision，不受影响；建议下游 fix 卡。
- Q1：owner 是否接受 A2 audit CLI scope？未答则 dev-master 阶段需 H1 comment。
- Q2：docs registry/publish 需 owner/account token（当前 project visibility 404），由 owner 在 UI/API 执行；agent 不自批。

## 9. 复核结论引用

- spec/ADR 复核记录：`docs/02设计阶段/02-01架构设计/spec-adr-review-v025-feature-1-v1.md`
- 架构：`docs/02设计阶段/02-01架构设计/v025-feature-1-v1-architecture.md`
