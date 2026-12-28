# ADR-0002 — 只读外部证据边界，真实 task id（不迁移/不伪造）

- 状态：**Accepted / Frozen v1**
- 冻结依据：H1 `feature-1-v1:H1`（reviewer=v025owner，auditlog id=2）
- 日期：2026-12-24；feature-1-v1 v1

## Context

本 E2E 的权威证据分散在：app e2e DB `/tmp/v025-e2e-20261224.db`（project/feature/draft/gates/audit/links/document）与 Hermes board DB `/Users/rayray/.hermes/kanban/boards/v025-complete/kanban.db`（tasks）。真实派发契约要求“仅解析 CLI 返回的真实 id/task_id，失败即停链、无伪造”（`kanban_dispatch.py` L185–207）。docs-spec 也要求不可伪造 task_id/coverage/pipeline。

## Decision

审计器对两 DB **只读**（sqlite `file:…?mode=ro` URI 或 query-only）；不写、不迁移、不复制 schema。任何表/字段缺失→`status=failed` + honest `error_class`，exit2；绝不猜造 id/coverage。测试可在临时 sqlite fixture 建最小 schema，但生产路径只读。

## Alternatives & rejection reasons

| 方案 | 拒绝理由 |
|---|---|
| copy DB / 重建 registry 副本 | schema drift、两份 truth，易掩盖 app/board 真实差异；违反 source-first |
| direct INSERT/UPDATE app DB | 绕过 `/api/docs`、plan gate、auditlog；等于伪造人类批准或 registry 状态 |
| 在 repo 新增自有任务表/镜像 | Hermes task id 已是唯一真 ref；重复表会造成 phantom ids（app model TaskArtifact 注释：Hermes card reference, not duplicated） |
| 本地假 fixture 当生产结果 | 会把测试数据伪装成 E2E evidence，禁止 |

## Consequences

- +：单一 truth（app+board DB），审计输出可追溯、不可篡改；C5/C6 用真实 id。
- −：DB 路径/服务进程须存在；audit 对 schema version 敏感（表名固定，见 DB plan）。
- 安全：禁止读取 `.env`/vaultsecret/token；路径含密钥不输出（architecture SEC1/SEC2）。

## References

- architecture §3 C5/C6、§4 数据模型、SEC1–2；app `kanban_dispatch.py` L185–207；DB plan `02-02数据库设计/v025-feature-1-v1-db-migration-plan.md`。
