# CHANGELOG

本文件记录文档中心的重大变更。

## [Unreleased]

### Added

- feature-1-v1（V025 Real Lifecycle E2E）：01 需求规格说明书、02 架构设计与 DoD、ADR-0001..0004（Accepted/Frozen）、API/CLI schema、DB/migration plan、spec/ADR 复核记录
- 架构冻结依据：H1 plan gate decision `feature-1-v1:H1`（reviewer=v025owner，app DB approved_at 2026-12-25T01:27:24.720155Z；auditlog id=2）
- 复核 findings：F1 gate_state stale（warn）、F2 H1 plan-gate vs docs-site comment+unblock（info）、F3 docs registry visibility 404（info）
- feature-1-v1 product-manager：任务清单与依赖顺序 `03开发阶段/03-02开发指南/v025-feature-1-v1-task-decomposition.md`（6 真实 card id + parents 链、逐角色 DoD/证据 handle；H2 decision `feature-1-v1:H2` reviewer=v025owner、auditlog id=3；派发 6/6 dispatched_real）
- feature-1-v1 dev-master：实现可执行审计 CLI `v025_lifecycle_audit`（Python 3.11 stdlib sqlite3，只读 `mode=ro`；C1–C7、JSON/human 输出、exit0 ok / exit2 failed）；真实 `python -m compileall` exit 0 + CLI audit run status=ok exit 0（证据 `03开发阶段/03-02开发指南/dev-master-build-run-evidence.md`）；不伪报 coverage
- feature-1-v1 test-master：真实 pytest 关键路径 **14 passed, exit 0**（Python 3.11.18 / pytest 9.2.0）；覆盖 C1–C7 normal、app/board DB 缺失→error_class+exit2、SEC1 只读（INSERT 拒绝 + DB sha256 不变）、SEC2 无密钥泄漏；验收 CLI audit status=ok exit0 + 失败 CLI app_db_missing/board_db_missing→exit2（证据 `03开发阶段/03-02开发指南/test-master-pytest-evidence.md`）；无 fix card、不伪报 coverage≥80
- feature-1-v1 code-reviewer T4：真实 ruff 0.17.8 `ruff check` exit **1**（Found 8 errors）、mypy 2.5.0 `mypy` exit **1**（Found 9 errors in 3 files）→ lint/typecheck 门禁 **FAIL**，fix card `t_2e59dc1b`（dev-master，parent t_112e0330）；真实 pytest-cov `--cov-fail-under=80` exit 0、**86.21%（475/551）** XML artifact PASS；SEC1 mode=ro/DML grep=0、SEC2 无密钥泄漏（证据 `03开发阶段/03-02开发指南/code-reviewer-t4-gate-evidence.md`）；不伪报通过率
- feature-1-v1 dev-master fix `t_2e59dc1b`：T4 lint/typecheck FAIL 修复 — ruff check exit **0**（All checks passed；8 findings 全修，FURB162 unsafe fix 先 runtime verify Z==+00:00）、mypy exit **0**（9 errors 按真实代码缺陷修，无 type:ignore）；pytest-cov 重跑 exit **0**、**85.09%（485/570，XML line-rate=0.8509）≥80 PASS**（T4 baseline 86.21% 551行 → fix 分母 570因 typed守卫新增；不回退门禁）；`compileall` exit0 + CLI audit 真实 DB status=ok exit0；证据 `03开发阶段/03-02开发指南/dev-master-lint-typecheck-fix-evidence.md` + 追加 T4 evidence §6；不伪报 coverage/exit

- feature-1-v1 code-reviewer T4 **re-review PASS**（fix `cffc18f` 后独立重跑）：ruff check exit **0**（All checks passed；宽默认规则集 407 条未被收窄）、mypy exit **0**（no issues in 10 files）；pytest-cov exit **0**、**85.09%（485/570，XML line-rate=0.8509）≥80 PASS**；真实 DB CLI audit status=ok exit0（C1–C6 pass/C7 warn）；SEC1 mode=ro/DML grep=0、SEC2 env-key-only 无密钥读取泄漏保持；evidence §7–§8 追加（`03开发阶段/03-02开发指南/code-reviewer-t4-gate-evidence.md`）；不伪报通过率/覆盖率。

## [1.0.0] - 2026-06-25

### Added

- 初始化文档中心目录结构
- 创建全生命周期阶段目录（00立项阶段 ~ 07项目管理）
- 创建各阶段子目录及 README.md
- 添加文档规范说明
- 添加服务器配置文档
- 添加S1+S2项目执行计划
