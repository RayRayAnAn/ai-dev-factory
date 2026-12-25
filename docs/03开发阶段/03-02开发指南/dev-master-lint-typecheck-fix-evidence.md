# dev-master lint/typecheck fix evidence — feature-1-v1（V025 Real Lifecycle E2E）

本文件记录 fix card `t_2e59dc1b`（dev-master，parent `t_112e0330`；由 T4
code-reviewer card `t_88ff7855` 的 lint/typecheck **FAIL** 派生）的真实修复与
重跑证据。全部为本机实际执行输出；不手写、不伪报 exit code 或覆盖率。

| 字段 | 值 |
|---|---|
| role / card | dev-master / `t_2e59dc1b`（parent `t_112e0330`；review card `t_88ff7855` 待重审） |
| plan_key | feature-1-v1 |
| interpreter | Python 3.11.18（ADR-0001 requires-python >=3.11）；venv @ workspace `t_88ff7855`（uv） |
| toolchain | ruff `0.17.8`、mypy `2.5.0 (compiled)`、pytest `9.2.0` + pytest-cov `7.1.0` |
| fix scope | 5 modules（`__init__.py`, `audit_core.py`, `cli_report.py`, `invariant_engine.py`, `report_model.py`）+ 证据文档；tests 未改动 |
| diff handle | `/tmp/v025-dev-master-fix.diff`，sha256 `c81f7d355122fd17710069beb307b44a914a1a4dd34a2555f97a152711e5c620`；stat 5 files / +50 −17 |
| commit | fix commit（见 git log；repo-local identity `dev-master <v025-dev-master@local>`） |

## 1. Lint — `ruff check`（修复后真实 exit 0）

```bash
cd /Users/rayray/projects-e2e-v025/1/v025-complete
<workspace t_88ff7855>/.venv/bin/python -m ruff check v025_lifecycle_audit tests
```

- exit code: **0** — `All checks passed!`
- raw log: `/tmp/v025-dev-master-ruff-fix.log`
  sha256 `f08bdda4e29585b184a7de565669337094d783aee0e7c6c64433c32ccf809250`
- 原始 T4 FAIL：8 errors（log `/tmp/v025-cr-ruff-check.log`，sha256
  `97942191bca8606f8ac8079aa2a6d65159886427c63186cdebee0481d682d6fe`）

逐 finding 处理（全部真实修改，非 rule-skip）：

| rule | file:line | fix |
|---|---|---|
| RUF022 | `__init__.py:10` | `__all__ = ["AuditReport", "audit"]`（isort-style 排序） |
| UP034 | `audit_core.py:92`（原行号） | 去掉多余括号，改写为 typed `parsed_versions` + `max(...)` |
| UP035 | `cli_report.py:14`（原行号） | `from collections.abc import Sequence` |
| FURB162 | `invariant_engine.py:42`（原行号） | 移除 zero-offset `.replace("Z","+00:00")`；**unsafe fix 先验证运行时行为**：Python 3.11.18 `fromisoformat('…T01:27:24.720155Z')` 与 `'+00:00'` 等价（log `/tmp/v025-dev-master-furb162-verify.log`，sha256 `f584c31b0c21a87df478bb66f72da3f4385dd0c02bf52b8b1298841b2b8f91be`，exit 0） |
| F541 ×3 | `invariant_engine.py:234/311/312`（原行号） | 去掉无 placeholder 的 `f` 前缀；C4/C5 detail 文案内容不变 |
| UP017 | `report_model.py:79`（原行号） | `datetime.now(UTC)`；函数内 `from datetime import UTC, datetime` |

**lint 契约决策（显式）**：repo `pyproject.toml` **不新增** `[tool.ruff]` 段。
理由：T4 真实默认规则集极宽，收窄 select 等于隐藏规则；本卡选择**修完全部
8 reported findings**，在默认宽规则下真实重跑 `ruff check` exit 0。

## 2. Typecheck — `mypy`（修复后真实 exit 0）

```bash
<workspace t_88ff7855>/.venv/bin/python -m mypy v025_lifecycle_audit tests
```

- exit code: **0** — `Success: no issues found in 10 source files`
- raw log: `/tmp/v025-dev-master-mypy-fix.log`
  sha256 `dd68a026aa180baf1521772be2b884433e2586dbc87042e3edf938c9b6fbbf94`
- 原始 T4 FAIL：9 errors in 3 files（log `/tmp/v025-cr-mypy.log`，sha256
  `f04d02a3ac36be3b642feb33e804649fccb8bce52859e868046eb62930c46b18`）

逐 error 处理（真实代码缺陷修复，非 config ignore）：

| file:line | code | fix |
|---|---|---|
| `invariant_engine.py:142`（原行号） | type-var：max over `Any|None` | 新增 typed `_as_int(raw) -> int|None`；C3 改为 `parsed_versions → valid_versions list[int] → max(...)`，`version: int|None`；无效 `plan_version` 如实记 failure（不再 TypeError/静默） |
| `invariant_engine.py:160`（原行号） | arg-type：`list(parsed)` 可为 None | failure 文案改用已 typed 的 `deps_map[role]`（无效 JSON → []），不再对 None 调 `list()` |
| `audit_core.py:92`（原行号） | arg-type：`int(d.get("plan_version"))` 可为 None | typed `_as_int` 过滤后 `max(parsed_versions)`；无有效版本回退 contract `PLAN_VERSION` |
| `cli_report.py:92,93,94,95,97,99`（原行号） | attr-defined：`_human_output(report: object)` 访问 `.status/.error_class/.checks/.findings/.generated_at` | import `AuditReport`，注解改为 `report: AuditReport`（真实缺陷修复） |

## 3. Coverage — pytest-cov 重跑（门禁仍 PASS ≥80，未伪报）

```bash
<workspace t_88ff7855>/.venv/bin/python -m pytest tests/test_audit.py \
  --cov=v025_lifecycle_audit \
  --cov-report=term-missing:skip-covered \
  --cov-report=xml:/tmp/v025-dev-master-coverage.xml \
  --cov-fail-under=80
```

- exit code: **0**；14 passed（pytest 9.2.0 / Python 3.11.18）
- **TOTAL coverage: 85.09%**（485/570 lines）；XML `line-rate="0.8509"`
  （lines-valid=570 / lines-covered=485）
- `Required test coverage of 80% reached. Total coverage: 85.09%` → **PASS**
- raw artifacts：
  - `/tmp/v025-dev-master-pytest-cov.log`
    sha256 `71a8d19876106de7fd6ac59beebe65a94cb89b81ff3b86110d10249995f3d96f`
  - `/tmp/v025-dev-master-coverage.xml`
    sha256 `03cbaae3eb983f3e63378bda9da548a0e8d875152fe2f3248314c3d424cae71c`
- **诚实说明**：T4 baseline 86.21%（475/551）；本次 fix 新增 typed 守卫代码
  使分母 551→570、覆盖行 475→485，比例降至 85.09%。门禁阈值 ≥80 **仍 PASS，
  不回退门禁结论**；不伪造覆盖行或跳过测试。

## 4. Self-build / runtime（修复后真实重跑）

- `compileall`：`<venv python> -m compileall v025_lifecycle_audit tests` →
  exit **0**；log `/tmp/v025-dev-master-compileall-fix.log`
  sha256 `a05d0d5f8d58fcc3ee4d7abccbef113d0958e21692486b5b3e4ef546d528491a`
  （Python 3.11.18；逐模块 Compiling，无错误）
- CLI audit（真实 app/board DB、mode=ro）：status=`ok`，exit **0**，
  checks C1–C6 pass / C7 warn（findings `docs_registry_empty` info、
  `gate_state_stale` warn），plan_version=1
  - JSON：`/tmp/v025-dev-master-audit-fix.json`（stderr log exit 0
    `/tmp/v025-dev-master-audit-fix.log`）
  - human：`/tmp/v025-dev-master-audit-human-fix.log`（exit 0；status ok +
    C1–C7 + findings + generated_at）
- FURB162 运行时验证见 §1（Z 与 `+00:00` 等价，log exit 0）

## 5. SEC1 / SEC2 / honesty 边界（保持未动）

- **SEC1 read-only**：`evidence_reader.readonly_uri()` 仍为 `file:<path>?mode=ro`；
  本次 diff 无 INSERT/UPDATE/DELETE/ALTER/DROP；T3 SEC1 cases（INSERT 拒绝 +
  两 DB sha256 不变）在重跑 14 passed 内继续通过。
- **SEC2 secrets**：package source 只读 env **key 名**
  （`HERMES_KANBAN_DB`、`APP_DB_PATH`/`V025_APP_DB`）用于 path resolve；
  不读 `.env`/vaultsecret/token 内容；SEC2 token marker case 重跑通过。
- **伪状态字段**：本次 diff grep `spawn_supported|running` = 0；无伪造
  task id / status 字段。
- **不改 CI 门禁或跳过测试**：ruff/mypy/pytest-cov 均真实重跑；未加 ignore
  rule / type:ignore / coverage skip。

## 6. Scope / handoff

- changed_files：`v025_lifecycle_audit/__init__.py`,
  `audit_core.py`, `cli_report.py`, `invariant_engine.py`, `report_model.py`；
  evidence docs：本文件 + T4 gate evidence §6 append + `docs/CHANGELOG.md`。
- tests/test_audit.py **未改动**（test-master scope）。
- fix 完成 → T4 `t_88ff7855` dependency 自动重审；coverage 门禁 baseline
  真实 artifact 仍保留（T4 `/tmp/v025-cr-coverage.xml`）。
