# V025 Real Lifecycle E2E — 任务清单与依赖顺序（feature-1-v1）

| 字段 | 值 |
|---|---|
| plan_key / v | feature-1-v1 / v1（架构 FROZEN per H1 reviewer=`v025owner`） |
| 产出角色 | product-manager（card `t_5c6d7333`，assignee `a1p1v025completeproductmanager3`） |
| 验收口径 | 「输出任务清单与依赖顺序」「H2人工确认后才派发」（featuretaskdraft id=2 原文） |
| H1 依据 | plan gate decision `feature-1-v1:H1`，reviewer=`v025owner`，approved_at `2026-12-25T01:27:24.720155Z`，auditlog id=2 |
| H2 依据 | plan gate decision `feature-1-v1:H2`，reviewer=`v025owner`，approved_at `2026-12-25T01:27:24.723646Z`，auditlog id=3 |
| 派发状态 | `dispatched_real`（6/6 KanbanTaskLink ↔ 真实 board task，见 §3） |
| 日期 | app DB created_at `2026-12-25T01:27Z`（本机 Dec 24 17:27） |

## 0. 来源与证据（source-first，均为真实读取）

- app e2e DB `/tmp/v025-e2e-20261224.db`（只读 `mode=ro` 读取，无写操作）：
  - `featuretaskdraft` id=1..6：plan_key=`feature-1-v1`、plan_version=1，role 顺序 dev-ray→product-manager→dev-master→test-master→code-reviewer→ci-runner；`dispatch_status=dispatched_real`、`approved_by_human=1`、reviewer=`v025owner`。
  - `featureplangatedecision` id=1（H1）/id=2（H2）：reviewer_name=`v025owner`，approved_at `…01:27:24.720155Z` / `…01:27:24.723646Z`。
  - `auditlog` id=2 action=`plan_gate_H1`、id=3 action=`plan_gate_H2`，actor=`v025owner`，role=`approver`。
  - `kanbantasklink` id=1..6：hermes_task_id=`t_32cee433/t_5c6d7333/t_112e0330/t_6f0a81fc/t_88ff7855/t_a2a35a17`，board_slug=`v025-complete`，assignee_profile 见 §2；created_at `…01:27:26.626485Z` ~ `…01:27:28.530165Z`（均晚于 H2 approved_at）。
- Hermes board `/Users/rayray/.hermes/kanban/boards/v025-complete`：逐个 `kanban_show` 核对上述 6 id，title/assignee/parents 与 §2、§3 一致；另有独立 smoke task `t_68e918cd`（done，不计入本链）。
- 上游 docs-spec：SRS `docs/01需求分析/01-01产品需求/v025-feature-1-v1-srs.md`；架构/ADR/API schema/DB plan 见 `docs/02设计阶段/…`（commit `35fa4a9`）。

## 1. 依赖顺序（严格顺序链，无并行分支）

```text
dev-ray (t_32cee433) → product-manager (t_5c6d7333) → dev-master (t_112e0330)
  → test-master (t_6f0a81fc) → code-reviewer (t_88ff7855) → ci-runner (t_a2a35a17)
```

- dependencies_json 与真实 board `parents` 逐项一致：dev-ray `[]`；PM `[t_32cee433]`；dev-master `[t_5c6d7333]`；test-master `[t_112e0330]`；reviewer `[t_6f0a81fc]`；ci `[t_a2a35a17 的 parent t_88ff7855]`。
- 门禁顺序：H1（架构冻结，dev-ray 阶段）→ H2（plan 人工确认后方可真实派发）。H1/H2 均已有具名 reviewer decision + auditlog；6 个真实 task id 的 KanbanTaskLink created_at 均晚于 H2 approved_at，符合「H2确认后才派发」。

## 2. 任务清单（逐卡可验收 DoD）

| # | role | card id | assignee profile | parents → children | acceptance criteria（plan 原文） | DoD 证据 handle |
|---|---|---|---|---|---|---|
| T0 | dev-ray | `t_32cee433`（done） | `a1p1v025completedevray2` | `[]` → `[t_5c6d7333]` | 「产出/更新 docs-spec 与 ADR」「H1人工确认后才冻结架构」 | repo paths + sha256（SRS/architecture/ADR-0001..0004/API/DB/review）；commit `35fa4a9`；H1 decision row + auditlog id=2 |
| T1 | product-manager | `t_5c6d7333`（running） | `a1p1v025completeproductmanager3` | `[t_32cee433]` → `[t_112e0330]` | 「输出任务清单与依赖顺序」「H2人工确认后才派发」 | 本文件路径 + commit sha；H2 decision row（id=2, reviewer v025owner）+ auditlog id=3；6 link/board 核对记录 |
| T2 | dev-master | `t_112e0330`（todo） | `a1p1v025completedevmaster4` | `[t_5c6d7333]` → `[t_6f0a81fc]` | 「真实构建/运行通过」「不伪报覆盖率」 | `python -m compileall` exit 0 log；CLI audit run stdout JSON + exit code（ok=0/failed=2）；commit/diff；不得伪报 coverage |
| T3 | test-master | `t_6f0a81fc`（todo） | `a1p1v025completetestmaster5` | `[t_112e0330]` → `[t_88ff7855]` | 「关键路径 pytest/用例通过」「失败 fix 卡回 dev-master」 | pytest key-path log + exit code；正常/边界/失败用例（C1–C7、DB 缺失→exit2）；失败 fix card child of dev-master |
| T4 | code-reviewer | `t_88ff7855`（todo） | `a1p1v025completecodereviewer6` | `[t_6f0a81fc]` → `[t_a2a35a17]` | 「ruff/eslint/typecheck 通过」「coverage≥80，失败回 dev-master」 | ruff/typecheck log exit 0；coverage artifact ≥80（真实 pytest-cov 报告）；失败 fix card → dev-master |
| T5 | ci-runner | `t_a2a35a17`（todo） | `a1p1v025completecirunner7` | `[t_88ff7855]` → `[]` | 「PR checks/ruleset绿证」「不在本机跑 runner」 | GitHub hosted pipeline URL + job/check 全绿记录；无本机 runner 执行证据（ADR-0004） |

> T2–T5 当前均为 todo/pending；本文件不伪造其 build/test/coverage/pipeline，证据由各角色真实产出后回填。

## 3. H2 人工闸门与派发核对（可复现）

- C4 gate：`featureplangatedecision` H1/H2 存在且 reviewer_name=`v025owner`；auditlog id=2/3 actor+role=`approver` → pass。
- 派发时序：H1 approved_at `01:27:24.720155Z`，H2 approved_at `01:27:24.723646Z`；KanbanTaskLink created_at 从 `01:27:26.626485Z` 起 → 真实派发晚于两道闸门，无「未批先派」。
- C5 links/tasks：恰 6 link；hermes_task_id 唯一；每个 id 在 board tasks 存在，title/assignee 与 plan/draft/link 匹配（本次逐个 kanban_show 核对）。
- C6 dispatch：draft `dispatch_status=dispatched_real`、feature.status=`开发中`；无 partial/failed 伪造 real。

## 4. Findings（如实记录，不伪报）

- F1 `gate_state_stale`（warn）：draft 行 `gate_state=h1_pending_h2_pending`，与已存在 H1/H2 decisions 不一致；dispatch-real 实际读 decision（app contract L125–132），不影响派发合法性与本链。E2E 契约 C7 允许 warn 并保留 finding；下游 fix（control-plane UI/state 同步）不在本 repo 范围。
- F3 `docs_registry_visibility_404`（info）：app `/api/docs` 登记与 project visibility 仍待 owner/account token；本文件为 repo docs-spec，非 registry publish，不伪造 docapproval/docversion。
- F2 `docs_site_h1_vs_plan_gates`（info，上游复核）：docs-site lifecycle H1 描述为「worker block + owner comment/unblock」，本 E2E 采用 plan gate decision+auditlog；ADR-0003 已记录差异。

## 5. Pending / 未验证（诚实标记）

- P1 dev-master audit CLI 代码、build/run log：pending（architecture §10）。
- P2 test-master pytest 覆盖、code-reviewer coverage≥80 artifact：pending。
- P3 ci-runner hosted pipeline URL/jobs：pending；本机无 runner 结果。
- P4 docs registry publish/docapproval：pending owner。

## 6. 复现/核对命令（只读）

```bash
sqlite3 "file:/tmp/v025-e2e-20261224.db?mode=ro" \
  "select id,role_code,dependencies_json,dispatch_status from featuretaskdraft where plan_key='feature-1-v1' order by id;" \
  "select gate_code,decision_key,reviewer_name,approved_at from featureplangatedecision where plan_key='feature-1-v1';" \
  "select id,action,actor,role from auditlog;" \
  "select role_code,hermes_task_id,assignee_profile from kanbantasklink where plan_key='feature-1-v1' order by id;"
```

## 7. References

- SRS `docs/01需求分析/01-01产品需求/v025-feature-1-v1-srs.md` §4–§5、§8 A3/A4
- architecture `docs/02设计阶段/02-01架构设计/v025-feature-1-v1-architecture.md` §3 C4/C5/C6、§8 DoD 门禁
- ADR-0003 `adr-0003-v025-plan-gates-real-dispatch.md`（H1/H2 plan gate + real dispatch 前置条件）
- app contract `app/routers/kanban_dispatch.py` L125–231（409 human_gates_pending / 真实 CLI id 解析）
- board `v025-complete` task ids：t_32cee433 / t_5c6d7333 / t_112e0330 / t_6f0a81fc / t_88ff7855 / t_a2a35a17
