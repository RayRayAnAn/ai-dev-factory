# API / CLI Schema — feature-1-v1（V025 Real Lifecycle E2E）

| 字段 | 值 |
|---|---|
| plan_key / v | feature-1-v1 / v1（架构 FROZEN per H1 reviewer=v025owner） |
| 类型 | 本地 CLI（非 HTTP 服务；不复制 app control-plane API） |
| 实现状态 | pending dev-master（schema 已冻结，代码未生成/未运行） |

## 1. CLI 契约

```text
python -m v025_lifecycle_audit audit \
  --project-dir <repo-root> \
  --app-db <sqlite-path> \
  --board-db <sqlite-path> \
  [--json]
```

- `--project-dir`：repo root（默认当前 cwd），读取 `docs/` inventory。
- `--app-db`：e2e app DB（默认 `/tmp/v025-e2e-20261224.db` 仅示例；运行时须显式或环境提供，不硬编码伪造）。
- `--board-db`：Hermes board DB（默认按 board slug 解析，显式优先）。
- `--json`：stdout JSON；不带则 human-readable + 同 exit code。
- exit 0 = `status=ok`（全部 checks pass；warn findings 允许）；exit 2 = `status=failed`（任一 check fail / DB/schema 错误）。
- 禁止 stdout “假 pass”：失败必须 failed + error_class。

## 2. JSON schema（报告）

| field | type / enum | required |
|---|---|---|
| status | `ok` \| `failed` | yes |
| error_class | str?（app_db_missing / board_db_missing / schema_mismatch / project_not_found） | failed 时 yes |
| project | {id:int, slug:str, name:str, workspace_root:str} | ok 时 |
| feature | {id:int, title:str, module:str?, priority:str, status:str, reviewed_by:str?} | ok 时 |
| plan_key / plan_version | str / int（须 `feature-1-v1`/v1） | ok 时 |
| checks[] | [{id:`C1..C7`, status:`pass`\|`fail`\|`warn`, evidence:{…}, detail:str}] | yes |
| findings[] | [{severity:`warn`\|`info`, code:str, detail:str}]（F1 stale 等） | ok/failed 均可 |
| generated_at | ISO8601 UTC（仅输出时间，不作 evidence） | yes |

- checks 顺序固定 C1→C7；findings deterministic（按 code 排序）。
- evidence 内禁止 token/secret/`.env`；仅 id/slug/title/decision_key/reviewer/task_id/path/sha256。

## 3. 库 API（内部）

```python
audit(project_dir: str, app_db_path: str, board_db_path: str) -> AuditReport
```
- 纯函数式、无写副作用；DB 以只读 URI 打开（ADR-0002）；失败返回 failed report，不抛伪造 pass。
- C1–C7 规则见 architecture §3；schema 表清单见 DB plan。

## 4. C-check evidence 契约（摘要）

| check | evidence required |
|---|---|
| C1 | project.id/slug/workspace_root；feature.id/title/module/priority/status/reviewed_by |
| C2 | docs stage dirs 00–08；stage01/02 文件 path+sha256+size；文件名小写英文 `-` |
| C3 | latest draft 6 rows：plan_key/version、role_code、title、acceptance_criteria_json、dependencies_json |
| C4 | featureplangatedecision H1/H2 decision_key/reviewer_name/approved_at；auditlog actor/role=approver |
| C5 | kanbantasklink 6 rows hermes_task_id/assignee_profile/title；board tasks id/title/assignee |
| C6 | draft dispatch_status=dispatched_real；feature.status=开发中；partial/failed 拒绝 |
| C7 | gate_state vs decisions（warn finding）；document registry empty allowed as info；no phantom ids |

## 5. 示例报告结构（非本轮真实运行结果，仅 schema illustration）

```json
{
  "status": "ok",
  "project": {"id":1,"slug":"v025-complete","name":"V025 Complete Lifecycle",
              "workspace_root":"/Users/rayray/projects-e2e-v025/1/v025-complete"},
  "feature": {"id":1,"title":"V025 Real Lifecycle E2E","module":"lifecycle",
              "priority":"H","status":"开发中","reviewed_by":"v025owner"},
  "plan_key": "feature-1-v1", "plan_version": 1,
  "checks": [
    {"id":"C4","status":"pass",
     "evidence":{"H1":{"decision_key":"feature-1-v1:H1","reviewer_name":"v025owner"},
                 "H2":{"decision_key":"feature-1-v1:H2","reviewer_name":"v025owner"}},
     "detail":"human gates recorded"},
    {"id":"C7","status":"warn",
     "evidence":{"gate_state":"h1_pending_h2_pending"},
     "detail":"stale gate_state; dispatch reads decisions"}
  ],
  "findings": [
    {"severity":"warn","code":"gate_state_stale",
     "detail":"draft gate_state pending vs approved H1/H2 decisions"}
  ],
  "generated_at": "<runtime timestamp>"
}
```

> ⚠️ 上述为 schema 示例（字段/结构），不是 dev-master 真实运行输出；本轮无运行证据（architecture §10 P1 pending）。

## 6. 与 app HTTP API 边界

- 本 feature 不新增 app router；app `/api/features/{id}/dispatch-real`、`GET /dispatch-links` 已有真实契约（ADR-0003），本 CLI 只读校验其产物。
- docs registry `/api/docs`（stage00–08, path/content_md）由 owner 侧登记/publish；本 CLI 只读 `document` evidence，不写 registry（ADR-0002、SEC4）。

## 7. References

- architecture §3–§5；ADR-0001/0002；DB plan `02-02数据库设计/v025-feature-1-v1-db-migration-plan.md`；app `kanban_dispatch.py` L125–231。
