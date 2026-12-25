# dev-master build/run evidence — feature-1-v1 (V025 Real Lifecycle E2E)

本文件记录 T2（dev-master）真实构建与运行证据，均为本机实际执行输出；
不伪报覆盖率（coverage≥80 由 T4 code-reviewer 产出真实 pytest-cov artifact）。

| 字段 | 值 |
|---|---|
| role / card | dev-master / `t_112e0330`（parent `t_5c6d7333`） |
| 输入契约 | architecture v1（FROZEN per H1 `feature-1-v1:H1` reviewer=v025owner）、API/CLI schema、DB plan（只读 mode=ro，ADR-0002） |
| 实现产物 | `v025_lifecycle_audit` stdlib CLI package（M1 docs-registry / M2 evidence-reader / M3 invariant-engine C1–C7 / M4 cli-report）；`pyproject.toml`；`tests/test_audit.py` |
| 证据源 | app e2e DB `/tmp/v025-e2e-20261224.db`（mode=ro）；Hermes board DB `/Users/rayray/.hermes/kanban/boards/v025-complete/kanban.db`（mode=ro） |

## 1. 真实构建：compileall

```bash
cd /Users/rayray/projects-e2e-v025/1/v025-complete
python -m compileall v025_lifecycle_audit
```

- interpreter: `Python 3.11.18`（ADR-0001 requires-python >=3.11）
- exit code: **0**
- 编译模块：`__init__.py`, `__main__.py`, `audit_core.py`, `cli_report.py`,
  `contract.py`, `docs_registry.py`, `evidence_reader.py`, `invariant_engine.py`,
  `report_model.py`（全部 Compiling，无错误）
- raw log: `/tmp/v025-dev-master-compileall.log`

## 2. 真实运行：audit CLI（JSON）

```bash
python -m v025_lifecycle_audit audit \
  --project-dir /Users/rayray/projects-e2e-v025/1/v025-complete \
  --app-db /tmp/v025-e2e-20261224.db \
  --board-db /Users/rayray/.hermes/kanban/boards/v025-complete/kanban.db \
  --json
```

- exit code: **0**（status=ok；C7 warn finding 不改变 exit）
- JSON status: `ok`; plan_key=`feature-1-v1`, plan_version=1
- checks C1–C7: **6 pass + 1 warn**（C7 warn = stale gate_state）
- findings（按 code 排序）：`docs_registry_empty`（info）、
  `gate_state_stale`（warn）
- C5 真实证据：6 unique KanbanTaskLink ids `t_32cee433`…`t_a2a35a17`
  均在 board tasks 存在、title/assignee 匹配，且 created_at 晚于 H2
  approved_at（`links_created_after_h2=true`）；phantom_task_ids=[]
- C6 真实证据：dispatch_statuses=[`dispatched_real`]、approved_by_human=6、
  feature.status=`开发中`
- raw stdout JSON: `/tmp/v025-dev-master-audit.json`

## 3. 真实自测：stdlib unittest（负路径 exit2）

```bash
cd /Users/rayray/projects-e2e-v025/1/v025-complete
python -m unittest tests.test_audit -v
```

- exit code: **0**（7 tests OK）
- 覆盖：ok/exit0+C7 warn；app_db_missing→failed exit2；
  schema_mismatch→exit2；project_not_found→exit2；
  phantom task id→C5 fail exit2；dispatch_partial→C6 fail exit2；
  missing required doc→C2 fail exit2
- raw log: `/tmp/v025-dev-master-unittest.log`
- 注：本测试为 dev-master 连通自测，**不作 coverage 证据**；coverage≥80
  由 test-master/code-reviewer 真实 pytest-cov artifact 产出。

## 4. Honesty / pending

- P2 coverage≥80：pending（T4 code-reviewer）。
- P3 CI pipeline URL/jobs：pending（T5 ci-runner；本机无 runner）。
- P4 docs registry publish/docapproval：pending owner（document 表为空，
  本 CLI 如实报 `docs_registry_empty` info，不自批）。
- C7 stale gate_state（warn）为真实 finding F1；dispatch-real 读 decisions，
  不影响本卡 build/run。
