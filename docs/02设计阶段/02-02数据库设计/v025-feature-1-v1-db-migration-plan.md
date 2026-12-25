# 数据库设计与迁移计划 — feature-1-v1（V025 Real Lifecycle E2E）

| 字段 | 值 |
|---|---|
| plan_key / v | feature-1-v1 / v1（架构 FROZEN per H1 reviewer=v025owner） |
| 归属 DB | **无自有 schema/迁移**；只读外部 app e2e DB + Hermes board DB |
| Alembic | 本 feature **不改** ai-dev-factory alembic revision/表结构（ADR-0002） |
| 实现状态 | pending dev-master；测试 fixture 仅临时 sqlite（不生产迁移） |

## 1. 数据模型契约（只读表清单）

| source | table | feature 使用的字段 |
|---|---|---|
| app e2e DB `/tmp/v025-e2e-20261224.db` | `project` | id, name, slug, workspace_root, board_slug |
| app e2e DB | `feature` | id, project_id, title, module, priority, status, reviewed_by |
| app e2e DB | `featuretaskdraft` | feature_id, plan_key, plan_version, role_code, title, acceptance_criteria_json, dependencies_json, gate_state, dispatch_status, approved_by_human, reviewer_name |
| app e2e DB | `kanbantasklink` | feature_id, plan_key, role_code, hermes_task_id, board_slug, assignee_profile |
| app e2e DB | `featureplangatedecision` | feature_id, plan_key, gate_code, decision_key, reviewer_name, approved_at |
| app e2e DB | `auditlog` | action, target_type, target_id, actor, role |
| app e2e DB | `document` | id, project_id, stage(00–08), title, path, version, status(draft/review/published), owner |
| app e2e DB | `docversion`/`docapproval`（可选） | doc_id, version, reviewer_name, decision |
| Hermes board DB `/Users/rayray/.hermes/kanban/boards/v025-complete/kanban.db` | `tasks` | id, title, body(role+plan_key), assignee, status |

- 所有查询以 sqlite `mode=ro`/query-only；schema mismatch（缺表）→failed exit2，不猜造。
- app DB 已有 `alembic_version` 表，但本 feature 只读、不 bump revision；迁移计划为 **no-op**。

## 2. Migration plan（本 feature）

| step | action | evidence |
|---|---|---|
| M0 | 打开只读 DB，检查上表存在于 `sqlite_master`；缺失→error_class schema_mismatch | sqlite_master query |
| M1 | 无 DDL/DML：不新增表、不改列、不写数据；迁移=No-op | no diff on DB |
| M2 | 测试 fixture：pytest 在 tempdir 建最小等价 schema（project/feature/draft/link/gate/tasks）并插真实样例数据；fixture 销毁，不进生产 | temp path/log |
| M3 | audit JSON/report 为 ephemeral stdout；不落本地持久表（v2 可选 `audit_evidence` 留 owner，未实现） | exit code/stdout |

- Rollback：不适用（无迁移）。
- 数据保留/安全：report 不含 token/PII；DB path 含密钥不输出（SEC2）；不做备份改写。

## 3. 拒绝方案（替代 DB 设计）

| 方案 | 拒绝理由 |
|---|---|
| repo 内建 `audit_evidence`/镜像 task 表（v1） | Hermes task id 唯一真 ref；重复表→phantom ids、两套 truth（ADR-0002） |
| 用 Alembic/PostgreSQL 迁到自有 schema | 无 app ownership；控制面 app 迁移由上游负责，本 feature 不引入不必要的 DB |
| 复制 `/tmp` DB 到 repo 作为 evidence | schema drift、冻结快照会掩盖真实差异；source-first 禁止 |
| direct INSERT registry/document | 绕过 `/api/docs` + docapproval/audit；等于伪造发布（SEC4） |

## 4. Pending

- dev-master fixture/审计代码：pending（architecture §10 P1）。
- test-master pytest 覆盖≥80 对 reader/engine/report：pending。
- owner docs registry publish（`document/docversion/docapproval`）：当前 visibility 404，pending owner/account token。

## 5. References

- architecture §4、§10；ADR-0002/0003；API schema `02-03API设计/v025-feature-1-v1-api-schema.md`；app models `models.py` Document/FeatureTaskDraft/KanbanTaskLink。
