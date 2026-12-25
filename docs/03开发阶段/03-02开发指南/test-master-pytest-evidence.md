# test-master pytest / 验收案例 evidence — feature-1-v1（V025 Real Lifecycle E2E）

本文件记录 T3（test-master，card `t_6f0a81fc`，parent dev-master `t_112e0330`）
真实 pytest 关键路径与验收案例证据。全部为本机实际执行输出；不伪造通过率、
覆盖率或 task id。

| 字段 | 值 |
|---|---|
| role / card | test-master / `t_6f0a81fc`（parent `t_112e0330` → child code-reviewer `t_88ff7855`） |
| 测试对象 | dev-master commit `bab7de1d8761cb6a969ef71bd497b6cca0f8bbd6` 的 `v025_lifecycle_audit`（M2 evidence-reader / M3 C1–C7 / M4 CLI） |
| interpreter | Python 3.11.18（ADR-0001 requires-python >=3.11）；pytest 9.2.0（uv venv `.venv` @ workspace `t_6f0a81fc`） |
| fixture | 临时 SQLite replica（DB plan M2 冻结 schema）；不碰生产 app/board DB |
| pytest log | `/tmp/v025-test-master-pytest.log` |

## 1. pytest 关键路径 — exit 0（真实运行）

```bash
cd /Users/rayray/projects-e2e-v025/1/v025-complete
<workspace t_6f0a81fc>/.venv/bin/python -m pytest tests/test_audit.py -v
```

- exit code: **0**
- 结果：**14 passed in 0.09s**（pytest 9.2.0 / Python 3.11.18；最终 post-commit log）
- baseline：T3 追加用例前 dev-master 原套件 **7 passed in 0.06s, exit 0**
  （`/tmp/v025-test-master-baseline-pytest.log`，确认接手时套件已绿）

## 2. 用例矩阵（正常 / 边界 / 失败，均为 pytest 真实断言）

| case | kind | 断言（exit code / error_class / check） |
|---|---|---|
| `test_ok_stale_warn_exit0` | normal C1–C7 key path | status=ok, exit_code=0, checks 顺序恰 C1..C7，C7=warn |
| `test_all_c1_to_c6_pass_and_schema_shape` | normal key path + JSON schema | C1–C6 全 pass、C7 warn；`to_dict()` status/project/feature/plan_key=feature-1-v1/plan_version=1 字段与 checks evidence dict、JSON serializable |
| `test_missing_app_db_exit2` | failure app DB 缺失 | failed, error_class=`app_db_missing`, exit_code=2 |
| `test_missing_board_db_exit2` | failure board DB 缺失（T3 新增） | failed, error_class=`board_db_missing`, exit_code=2 |
| `test_schema_mismatch_exit2` | failure app schema 缺失表 | failed, `schema_mismatch`, exit_code=2 |
| `test_board_schema_mismatch_exit2` | failure board schema 缺失 tasks（T3 新增） | failed, `schema_mismatch`, exit_code=2 |
| `test_project_not_found_exit2` | failure project slug 不符 | failed, `project_not_found`, exit_code=2，C1=fail |
| `test_phantom_task_id_exit2` | failure 伪造/缺失 task id | failed, `contract_violation`, exit_code=2，C5=fail + `phantom_task_ids` evidence |
| `test_dispatch_partial_exit2` | failure dispatch 非 real | failed, `contract_violation`, exit_code=2，C6=fail |
| `test_missing_required_doc_exit2` | failure 必需文档缺失 | failed, `contract_violation`, exit_code=2，C2=fail |
| `test_sec1_readonly_connection_rejects_writes` | SEC1 只读边界（T3 新增） | `open_readonly` 连接对 INSERT/commit 抛 `sqlite3.OperationalError`（readonly database） |
| `test_sec1_audit_leaves_fixture_dbs_unmodified` | SEC1 无写副作用（T3 新增） | audit 前后 fixture app/board DB sha256 不变 |
| `test_sec2_no_secret_material_read_or_leaked` | SEC2 密钥边界（T3 新增） | fixture repo `.env`/vaultsecret token marker 不出现在报告 JSON；docs evidence keys ⊆ REQUIRED_DOCS |
| `test_cli_exit_codes_0_and_missing_board_db_2` | CLI 契约（T3 新增） | `cli_report.main` fixture ok→0；board DB 缺失→2 |

## 3. 验收案例：真实 CLI audit（生产证据，只读）

```bash
cd /Users/rayray/projects-e2e-v025/1/v025-complete
<workspace .venv>/bin/python -m v025_lifecycle_audit audit \
  --project-dir /Users/rayray/projects-e2e-v025/1/v025-complete \
  --app-db /tmp/v025-e2e-20261224.db \
  --board-db /Users/rayray/.hermes/kanban/boards/v025-complete/kanban.db \
  --json
```

- exit code: **0**（真实运行，Python 3.11.18）
- status=`ok`；checks C1–C6 **pass**、C7 **warn**（stale gate_state）
- findings（按 code）：`docs_registry_empty`(info)、`gate_state_stale`(warn)
- plan_key=`feature-1-v1`, plan_version=1
- JSON：`/tmp/v025-test-master-real-audit.json`
- **SEC1 真实证据（tight window）**：app e2e DB sha256
  `5639fd3197bec5a99ed1c13b637acede5771c6dc736a23787c68681450d5989a`
  跨多次运行前后一致（静态 e2e artifact）；Hermes board DB 单次 CLI 运行
  前后 sha256 `65cf6d6a3803e6d52045a40fbf41f03762af3f9476b49c20343925d1cd19da39`
  一致（该时刻窗口）。
- 注（诚实）：board DB 是 Hermes kernel **live** DB；其他 worker/dispatcher
  的合法写入会在不同时刻改变文件内容（后续观测 `d05e994677f6...`），
  **非本 CLI 写入**。SEC1 由两重证据证明：① sqlite `mode=ro` URI + INSERT/commit
  抛 `sqlite3.OperationalError`（unit case）；② package source DML grep=0
  （无 INSERT/UPDATE/DELETE/ALTER/DROP 语句）。
- app DB sha256 `5639fd...` 跨 4 次 CLI audit + pytest fixture 恒不变 → 无写/迁移。

## 4. CLI 失败验收（真实 app DB + 缺失路径）

- `--app-db /tmp/v025-missing-app.db` → exit **2**, status=`failed`,
  error_class=`app_db_missing`；checks fail=6（C2 由 repo docs 仍可评估）
  JSON `/tmp/v025-test-master-cli-appdbmissing.json`
- `--board-db /tmp/v025-missing-board.db`（app DB 真实）→ exit **2**,
  status=`failed`, error_class=`board_db_missing`；checks fail=6
  JSON `/tmp/v025-test-master-cli-boardedbmissing.json`

## 5. Honesty / handoff

- **coverage≥80 不伪报**：T3 test-master 不声称覆盖率；真实 pytest-cov artifact
  由 T4 code-reviewer（`t_88ff7855`）产出。
- **fix card：无**。全部关键路径/边界/失败用例真实通过（14 passed exit 0），
  未发现 dev-master 实现契约失败；本卡只追加测试用例与证据，不改产品代码、
  不扩 scope。
- **环境记录（诚实）**：宿主默认 `/usr/bin/python3` 为 3.9.6（低于
  ADR-0001 requires-python >=3.11）；用其运行 CLI 时只读 board URI 触发
  原生 sqlite traceback、exit 1 —— 属**不支持解释器环境**，非契约失败；
  受支持运行均用 Python 3.11.18 venv（exit0）。下游须使用 >=3.11。
- 变更文件：`tests/test_audit.py`（+7 cases, imports hashlib/cli_main/open_readonly）、
  本文件、`docs/CHANGELOG.md`；commit SHA 见 T3 completion metadata / `git log`。

## 6. References

- architecture §3 C1–C7、§5 CLI exit0/2、§7 SEC1/SEC2
- API schema §1–§4（error_class enum、checks evidence 契约）
- ADR-0001（requires-python >=3.11）、ADR-0002（只读 mode=ro、fixture 仅临时 sqlite）
- DB plan `02-02数据库设计/v025-feature-1-v1-db-migration-plan.md`（M2 冻结 schema）
- dev-master evidence `03开发阶段/03-02开发指南/dev-master-build-run-evidence.md`
