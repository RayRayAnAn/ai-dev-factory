# ADR-0001 — Python stdlib evidence-audit CLI（栈选型）

- 状态：**Accepted / Frozen v1**
- 冻结依据：H1 plan gate decision `feature-1-v1:H1`（reviewer=`v025owner`，app DB id=1 approved_at `2026-12-25T01:27:24.720155Z`；auditlog id=2）
- 日期：2026-12-24（本机）；feature-1-v1 v1
- 决策者：dev-ray；人工确认 reviewer=v025owner

## Context

Feature「V025 Real Lifecycle E2E」需要一个 dev-master 能“真实构建/运行”的可执行产物，用于审计本 E2E 的 docs-spec、plan、人工闸门与真实 Kanban 链接。repo 当前仅有 docs 脚手架（00–08 README），无应用代码；docs-site lifecycle/02-architecture.md 的“A方案=Python FastAPI单体 + Vue3/H5”面向 ai-dev-factory 控制面产品，不是本 repo 的 E2E harness。本项目默认 agent-heavy Python 单体（architecture-design skill），拒绝不必要的 Java/浏览器 App。

## Decision

采用 **Python 3.11 stdlib（sqlite3/json）+ CLI package `v025_lifecycle_audit`**；测试用 pytest 为 dev-only dep。构建证据=py_compile/compileall exit0；运行证据=`python -m v025_lifecycle_audit audit …` exit code + JSON。

## Alternatives & rejection reasons

| 方案 | 拒绝理由 |
|---|---|
| FastAPI 单体 + Vue3/H5（docs-site A方案） | 本 feature 只需本地审计 CLI；起服务/UI 会复制控制面 app、增加 build/deps 与未验证栈，属不必要 App。若 owner H1 comment 指定该方向→架构升 v2 |
| Java / GWT / Vaadin | architecture-design skill 明确“不引入不必要的Java/App”；浏览器 UI runtime 与 Hermes host 不兼容，重且不可复现 |
| Node/Vite CLI（复用 docs-site toolchain） | 前端 node_modules/构建链对纯审计过重；项目默认 Python，跨栈无收益 |
| OpenHands ExecutionAdapter 接管 | opt-in off；Projects/Factories 不得接管 H1/H2/T7，上游源码不改 |

## Consequences

- +：零服务依赖、可复现、stdlib 无供应链风险；py_compile/build/run 证据真实易采集。
- −：需 dev-master 新建 package/pyproject/测试脚手架；若 owner scope A2 变更（改为 app/UI），本 ADR 失效。
- 风险：FastAPI+Vue3 convention deviation 已在复核记录 F4/ADR 中说明；H1 comment 可触发修订，不伪称 owner 已批准栈选型。

## References

- SRS §2/§6（A1/A2）；architecture §2、§10 P1；app contract `kanban_dispatch.py`；docs-site lifecycle/02-architecture.md。
