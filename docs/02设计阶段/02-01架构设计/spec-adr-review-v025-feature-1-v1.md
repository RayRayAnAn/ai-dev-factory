# spec/ADR 复核记录 — feature-1-v1（V025 Real Lifecycle E2E）

| 字段 | 值 |
|---|---|
| plan_key / version | feature-1-v1 / v1 |
| 复核范围 | docs-spec（01需求/02架构）、ADR-0001..0004、API/CLI schema、DB migration plan |
| 复核输入 | app e2e DB `/tmp/v025-e2e-20261224.db`；Hermes board DB v025-complete；app contract `kanban_dispatch.py`；docs-site lifecycle 01/02 |
| 复核结论 | **PASS（含 warn/info findings）**；架构按 H1 record FROZEN |
| 日期 | 2026-12-24（本机）；app DB created_at `2026-12-25T01:27Z` |

## 1. 复核对象与证据链

- repo docs-spec：本目录 `v025-feature-1-v1-architecture.md`、ADR 4 份、API schema（02-03）、DB plan（02-02）；01 SRS。
- app e2e DB 关键 rows：
  - project id1 `v025-complete`；feature id1 title=V025 Real Lifecycle E2E/module lifecycle/priority H/status 开发中/reviewed_by v025owner。
  - draft id1..6 `feature-1-v1`；links id1..6（t_32cee433…t_a2a35a17）；gate decisions H1/H2 reviewer v025owner；auditlog id1–3。
- Hermes board DB：6 tasks ids/titles/assignees 与 links 一致（body role+plan_key+criteria）。
- app contract：`kanban_dispatch.py` L125–132 gate 前置；L159–207 real id only/link；L208–231 dispatched_real。

## 2. 验收口径 traceability（plan acceptance → docs/ADR/C-check）

| role | plan criteria | 覆盖位置 |
|---|---|---|
| dev-ray | 产出/更新 docs-spec 与 ADR；H1人工确认后才冻结架构 | SRS §2/§7 DOD-1/DOD-2；architecture header（FROZEN + H1 row）；ADR statuses |
| product-manager | 输出任务清单与依赖顺序；H2人工确认后才派发 | SRS §4/FR-02/FR-03；ADR-0003 H2 decision |
| dev-master | 真实构建/运行通过；不伪报覆盖率 | architecture §8 DoD；ADR-0001 consequences/build evidence；§10 P1 pending |
| test-master | 关键路径 pytest/用例通过；失败 fix 卡回 dev-master | SRS §4、NF5；architecture §8 DoD；§10 P2 pending |
| code-reviewer | ruff/eslint/typecheck 通过；coverage≥80，失败回 dev-master | SRS NF5；architecture §8 DoD/C7 findings；§10 P2 pending |
| ci-runner | PR checks/ruleset绿证；不在本机跑 runner | ADR-0004；architecture §8 DoD/§10 P3 pending |

## 3. Findings（真实差异，不伪报）

| id | severity | finding | evidence / impact |
|---|---|---|---|
| F1 | warn | `featuretaskdraft.gate_state=h1_pending_h2_pending` 与已存在的 H1/H2 decisions 不一致（stale） | draft gate_state vs featureplangatedecision H1/H2 reviewer v025owner；dispatch-real 读 decision（L130–132），故 dispatched_real/links 不受影响；UI/GET 可能误报 gates pending → 建议下游 fix（不直写外部 DB） |
| F2 | info | docs-site lifecycle H1 表述（worker block + owner comment/unblock）与 v025 plan gate API/audit 并存；H1/H2 记录于 artifacts 产出前（01:27），docapproval/docversion 为空 | docs-site lifecycle/01 L6 vs app decision rows；本 e2e 按验收口径以 plan gate 作为冻结依据，artifact-level publish 留 owner；不伪造 doc approval |
| F3 | info | app docs registry（document/docversion/docapproval）为空；实测 GET `/api/projects/1`→404 `project_not_visible_for_account`、POST `/api/docs`（stage01 SRS 真实 payload）→404 `项目不存在`；原因 project owner_account_id=null，AUTH_MODE=none 仍不可见 | repo docs 已落盘；owner/account token 可登记/publish，agent 不自批（SEC4） |
| F4 | info | repo docs scaffold 仅 README 模板，无既有 spec/ADR；docs-site stack convention A方案=FastAPI+Vue3/H5，本 feature 采用 stdlib CLI | scaffold inventory（00–08 README）；ADR-0001 拒绝理由 + SRS A2；scope deviation 待 H1 comment 修订 |
| F5 | pass | 真实派发证据：6 `KanbanTaskLink` hermes_task_id（t_32cee433…t_a2a35a17）均在 board tasks 中存在且 title/assignee 匹配；6/6 → dispatched_real，feature status=开发中；board 另有独立 `t_68e918cd`「V025 Worker Completion Smoke [ci-runner]」done，不在 feature-1-v1 链/links，不影响 C5 | link rows + board DB tasks；无 phantom id |

## 4. Verdict

- docs-spec（01 SRS + 02 architecture/ADR/API/DB）与 app v025 real dispatch contract、plan acceptance criteria 对齐；architecture 按 H1 decision `feature-1-v1:H1`（reviewer=v025owner，auditlog id=2）冻结为 v1。
- 无伪造 benchmark/run/test/pipeline：本轮 dev-ray 未跑代码测试（§10 P1–P3 pending）。
- warn F1/info F2/F3 留 owner/code-reviewer 处理；不自动改外部 DB、不自批 docapproval。
- H1 comment 若纠正 scope A2（CLI vs app/UI），架构升 v2，再行冻结；未纠正则 dev-master 按本记录实现。
