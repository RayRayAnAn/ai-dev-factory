# code-reviewer T4 规范审查 / 覆盖率门禁 evidence — feature-1-v1（V025 Real Lifecycle E2E）

本文件记录 T4（code-reviewer，card `t_88ff7855`，parent test-master `t_6f0a81fc`）
对 dev-master 实现（commit `bab7de1d8761cb6a969ef71bd497b6cca0f8bbd6`，
test-master 追加后 HEAD `b5ad78c16f1d3d8266944fda19d9d674f722465e`）的
**真实** lint / typecheck / coverage 证据。全部为本机实际执行输出；不手写、
不伪报通过率或覆盖率。

| 字段 | 值 |
|---|---|
| role / card | code-reviewer / `t_88ff7855`（parent `t_6f0a81fc` → child ci-runner `t_a2a35a17`） |
| 审查对象 | product code diff `45537c7..bab7de1`（14 files / +1547 lines，v025_lifecycle_audit 9 modules + tests）与 test-only diff `bab7de1..b5ad78c`（tests/test_audit.py +7 cases） |
| interpreter | Python 3.11.18（ADR-0001 requires-python >=3.11）；审查 venv @ workspace `t_88ff7855`（uv, CPython 3.11.18） |
| toolchain | ruff `0.17.8`、mypy `2.5.0 (compiled)`、pytest `9.2.0` + pytest-cov `7.1.0` |
| 门禁结论 | **FAIL**（lint/typecheck exit≠0）→ fix card `t_2e59dc1b`（dev-master，parent `t_112e0330`）；coverage 门禁本身 **PASS**（86.21%） |

## 1. Lint — `ruff check`（真实失败）

```bash
cd /Users/rayray/projects-e2e-v025/1/v025-complete
<workspace t_88ff7855>/.venv/bin/python -m ruff check v025_lifecycle_audit tests
```

- exit code: **1**；raw log `/tmp/v025-cr-ruff-check.log`
  （sha256 `97942191bca8606f8ac8079aa2a6d65159886427c63186cdebee0481d682d6fe`）
- 结果：**Found 8 errors.**（7 fixable；1 unsafe fix）

| rule | file:line | finding |
|---|---|---|
| RUF022 | `v025_lifecycle_audit/__init__.py:10` | `__all__ = ["audit", "AuditReport"]` 未按 isort-style 排序 |
| UP034 | `v025_lifecycle_audit/audit_core.py:92` | `max((int(d.get("plan_version")) for d in drafts))` 多余括号 |
| UP035 | `v025_lifecycle_audit/cli_report.py:14` | `from typing import Sequence` → 应自 `collections.abc` |
| FURB162 | `v025_lifecycle_audit/invariant_engine.py:42` | `datetime.fromisoformat(text.replace("Z", "+00:00"))` 多余 zero-offset replace（unsafe fix） |
| F541 | `v025_lifecycle_audit/invariant_engine.py:234` | f-string 无 placeholder |
| F541 | `v025_lifecycle_audit/invariant_engine.py:311` | f-string 无 placeholder |
| F541 | `v025_lifecycle_audit/invariant_engine.py:312` | f-string 无 placeholder |
| UP017 | `v025_lifecycle_audit/report_model.py:79` | `datetime.now(timezone.utc)` → `datetime.now(UTC)` |

诚实备注：repo `pyproject.toml` **无** `[tool.ruff]` 段；本机 ruff 默认启用极宽
规则集（`--show-settings` linter.rules.enabled 为全量列表），故该失败按实际
默认配置如实记录。dev-master fix 需显式决定 lint 契约（补 `[tool.ruff]` 选择
或修完全部 finding），门禁要求真实 `ruff check` exit 0。

## 2. Typecheck — `mypy`（真实失败）

```bash
<workspace t_88ff7855>/.venv/bin/python -m mypy v025_lifecycle_audit tests
```

- exit code: **1**；raw log `/tmp/v025-cr-mypy.log`
  （sha256 `f04d02a3ac36be3b642feb33e804649fccb8bce52859e868046eb62930c46b18`）
- 结果：**Found 9 errors in 3 files (checked 10 source files)**

| file:line | code | 真实缺陷 |
|---|---|---|
| `invariant_engine.py:142` | type-var | `max(versions)`，versions 集合含 `Any|None` |
| `invariant_engine.py:160` | arg-type | `list(parsed)`，parsed 可能为 None |
| `audit_core.py:92` | arg-type | `int(d.get("plan_version"))`，值可能为 None |
| `cli_report.py:92,93,94,95,97,99` | attr-defined | `_human_output(report: object)` 访问 `.status/.error_class/.checks/.findings/.generated_at`；实为 `AuditReport`（真实注解缺陷，非配置噪声） |

## 3. Coverage — `pytest-cov`（真实 PASS ≥80）

```bash
<workspace t_88ff7855>/.venv/bin/python -m pytest tests/test_audit.py \
  --cov=v025_lifecycle_audit \
  --cov-report=term-missing:skip-covered \
  --cov-report=xml:/tmp/v025-cr-coverage.xml \
  --cov-fail-under=80
```

- exit code: **0**；14 passed（pytest 9.2.0 / Python 3.11.18）
- **TOTAL coverage: 86.21%**（475/551 lines covered）；XML `line-rate=0.8621`
- 真实 pytest-cov artifacts：
  - `/tmp/v025-cr-pytest-cov.log`
    sha256 `52fe76d4e0d57796f601eaa7b3543f15fa416879d2a02b1878a29b649205d7f3`
  - `/tmp/v025-cr-coverage.xml`
    sha256 `aa61dfa1aacd0a20b808f4340f2fd2beffd1acf49d9bc02822207332d26d77da`
- 模块明细（term-missing）：`cli_report.py` 68%、`__main__.py` 0%（2 stmts，
  CLI entry）、其余 ≥81–98%；TOTAL 86.21% → `Required test coverage of 80%
  reached`。不手写百分比。

## 4. 规范/安全审查（diff + source grep，真实结果）

- **SEC1 read-only**：`evidence_reader.readonly_uri()` 用 `file:<path>?mode=ro`
  URI；package source DML grep=`0`（无 INSERT/UPDATE/DELETE/ALTER/DROP）。
  T3 pytest 证据另有 mode=ro write-rejection unit case + fixture DB sha256 不变。
- **SEC2 secrets**：package source 仅读 env **key 名**（`HERMES_KANBAN_DB`、
  `APP_DB_PATH`）用于 DB path resolve，不读 `.env`/vaultsecret/token 内容；
  T3 SEC2 case 断言 token marker 不出现在报告 JSON。
- **伪状态字段**：package source grep `spawn_supported|running`=`0`；
  task ids/checks evidence 均读 board DB（C5 phantom=[]），无伪造字段。
- **诚实边界**：`report_model.py` docstring 明示 exit0=ok（warn allowed）/exit2=failed，
  无 fabricated pass 字段。
- **diff scope**：test-master diff `bab7de1..b5ad78c` 仅 tests + evidence docs +
  CHANGELOG，产品代码未改动（审查对象仍为 dev-master `bab7de1`）。

## 5. 门禁 verdict / handoff

- **lint/typecheck FAIL → 不 approve**；fix card `t_2e59dc1b`（assignee
  dev-master `a1p1v025completedevmaster4`，parent `t_112e0330`）已创建并
  ready；本卡以 dependency 等待 fix，修复完成后自动重审。
- **coverage PASS**（86.21% ≥80）已在此留真实 artifact handle；fix 不得回退覆盖。
- **fix card 证据随附**：上述 ruff/mypy log path + sha256 写入 fix body。
- commit（本证据文档）：见 git log / T4 comment metadata；不伪报 task id/状态。

## 6. Fix evidence — dev-master `t_2e59dc1b`（lint/typecheck 修复，真实重跑）

本节由 dev-master 在 fix card `t_2e59dc1b` 完成后追加；原始 FAIL 记录见 §1–§2，
以下为**真实重跑**结果（log path + sha256 均为本机实际产物）。

| gate | command（venv @ `t_88ff7855`，Python 3.11.18） | exit / result | raw log (sha256) |
|---|---|---|---|
| lint — ruff 0.17.8 | `python -m ruff check v025_lifecycle_audit tests` | **0** — `All checks passed!` | `/tmp/v025-dev-master-ruff-fix.log` — `f08bdda4e29585b184a7de565669337094d783aee0e7c6c64433c32ccf809250` |
| typecheck — mypy 2.5.0 | `python -m mypy v025_lifecycle_audit tests` | **0** — `Success: no issues found in 10 source files` | `/tmp/v025-dev-master-mypy-fix.log` — `dd68a026aa180baf1521772be2b884433e2586dbc87042e3edf938c9b6fbbf94` |
| coverage — pytest-cov 7.1.0 | `pytest tests/test_audit.py --cov=v025_lifecycle_audit --cov-report=term-missing:skip-covered --cov-report=xml:/tmp/v025-dev-master-coverage.xml --cov-fail-under=80` | **0**；14 passed；TOTAL **85.09%**（485/570），XML `line-rate=0.8509`；≥80 PASS | `/tmp/v025-dev-master-pytest-cov.log` — `71a8d19876106de7fd6ac59beebe65a94cb89b81ff3b86110d10249995f3d96f`；XML `/tmp/v025-dev-master-coverage.xml` — `03cbaae3eb983f3e63378bda9da548a0e8d875152fe2f3248314c3d424cae71c` |

修复决策（显式、honest）：

- **ruff**：8 findings 全部真实修改；repo `pyproject.toml` **未新增**
  `[tool.ruff]` 收窄段（避免以 select 隐藏宽默认规则）。FURB162 unsafe fix
  先做运行时验证：Python 3.11.18 `fromisoformat('…Z')` == `'+00:00'`
  （log `/tmp/v025-dev-master-furb162-verify.log` sha256
  `f584c31b0c21a87df478bb66f72da3f4385dd0c02bf52b8b1298841b2b8f91be`，exit 0），
  再移除 `.replace("Z","+00:00")`。
- **mypy**：9 errors 全按真实代码缺陷修复（typed `_as_int` / C3 valid-version
  list / dependency failure 文案 / `_human_output(report: AuditReport)`）；
  未加 `type:ignore` 或 config ignore。
- **coverage**：T4 baseline 86.21%（475/551）→ fix 85.09%（485/570）；分母因
  typed 守卫新增代码而增大，**门禁 ≥80 仍 PASS**；未伪造覆盖/跳过测试。
- **self-build/runtime**：`compileall` exit 0（log sha
  `a05d0d5f8d58fcc3ee4d7abccbef113d0958e21692486b5b3e4ef546d528491a`）；
  真实 DB CLI audit status=ok exit 0（C1–C6 pass / C7 warn），JSON/human logs
  见 §4。
- **diff/scope**：`/tmp/v025-dev-master-fix.diff`
  sha256 `c81f7d355122fd17710069beb307b44a914a1a4dd34a2555f97a152711e5c620`
  （5 modules / +50 −17）；tests/test_audit.py 未改动；SEC1 mode=ro、
  SEC2 env-key-only 边界保持。
- fix evidence doc：`03开发阶段/03-02开发指南/dev-master-lint-typecheck-fix-evidence.md`。
- fix 完成 → T4 `t_88ff7855` 自动重审。

## 7. Re-review PASS — code-reviewer `t_88ff7855`（fix `cffc18f` 后独立重跑，真实）

本节为 T4 **重新审查**记录：fix card `t_2e59dc1b` 完成后本卡自动恢复（run 8），
审查对象 HEAD `cffc18f56a72854574caccfe357a9d5555e3991f`（dev-master fix commit；
产品代码 5 modules + docs，tests/test_audit.py **未被 fix 改动**）。以下结果均由
code-reviewer **本机实际执行**，与 dev-master §6 声明独立复核一致；不引用他人
日志当自身证据。

| gate | command（venv @ `t_88ff7855`，Python 3.11.18） | exit / result | raw log (sha256) |
|---|---|---|---|
| lint — ruff 0.17.8 | `python -m ruff check v025_lifecycle_audit tests` | **0** — `All checks passed!`（两次独立重跑均 0） | `/tmp/v025-cr8-ruff.log` — `82b3e6a6c090a57601d22943bd23fca9218d1031dbe5a7b754092f9a156b4f18` |
| typecheck — mypy 2.5.0 | `python -m mypy v025_lifecycle_audit tests` | **0** — `Success: no issues found in 10 source files`（两次均 0） | `/tmp/v025-cr8-mypy.log` — `14fdf673bd175fe32ef42df34666481bb15e465313f7dbef32d0aea2ba76a26e` |
| coverage — pytest-cov 7.1.0 | `python -m pytest tests/test_audit.py --cov=v025_lifecycle_audit --cov-fail-under=80 --cov-report=xml:/tmp/v025-cr8-coverage.xml` | **0**；14 passed；TOTAL **85.09%**（485/570）；XML `line-rate=0.8509`；≥80 PASS | `/tmp/v025-cr8-pytest.log` — `9557a5afece977754709ee0308fc349cda0a29da3dbe9c247e5c2849d664e736`；XML `/tmp/v025-cr8-coverage.xml` — `2e796a70fcaf304511a209bc8c416b90fa630bf986a9a16841ba68f7ce931373` |

复核细节（真实、honest）：

- **ruff 规则集未被收窄**：repo `pyproject.toml` 仍无 `[tool.ruff]`；本机
  `--show-settings v025_lifecycle_audit`（log `/tmp/v025-cr8-ruff-settings.log`
  sha256 `7ccb43e2be815bf225efad254c3505f36411d84692cbc7a8950308fd43faf618`，
  exit 0）显示 `linter.rules.enabled` **407** 条宽规则列表，且包含原 FAIL 的
  `(RUF022)`、`(UP034)`、`(UP035)`、`(FURB162)`、`(F541)`、`(UP017)`；
  `preview = disabled`，无 repo-level ignore。故 exit0=全量默认规则真实通过。
- **FURB162 unsafe fix 独立运行时验证**（非只信 dev-master log）：Python 3.11.18
  `datetime.fromisoformat('2026-12-24T01:27:24.720155Z')` → isoformat
  `…+00:00`，与显式 `+00:00` offset 相等且 tz=UTC（command exit 0）。
- **真实 DB CLI audit**：`python -m v025_lifecycle_audit audit --project-dir <repo>
  --app-db /tmp/v025-e2e-20261224.db --board-db <kanban.db> --json` exit **0**，
  JSON status=`ok`、无 `error_class`；C1–C6 pass、C7 warn（架构 §3 warn 保 ok/exit0），
  findings `docs_registry_empty`(info) + `gate_state_stale`(warn)，generated_at
  `2026-12-25T04:07:10Z`；artifact `/tmp/v025-cr8-cli-audit.json`
  sha256 `426367fecc2885c09c81cac17cea98c7bf67d303ad6d54ec8880600a121c9af3`。
- **SEC1 read-only 边界未动**：fix diff 未触及 `evidence_reader.py`；source
  仍为 `file:<path>?mode=ro`（`evidence_reader.py:28`），package source DML
  grep=`0`（无 INSERT/UPDATE/DELETE/ALTER/DROP；含 __pycache__ 二进制亦为0）。
- **SEC2 secrets**：package source grep `.env|vaultsecret|token|OPENAI_API_KEY|
  sk-*`=`0`；env **仅 key 名**用于 DB path（`cli_report.py:26-28,55-57`
  读 `HERMES_KANBAN_DB`/`V025_BOARD_DB`/`APP_DB_PATH`/`V025_APP_DB` 键名，
  值仅作路径 resolve，不读 token 内容）。
- **诚实边界 / 伪状态**：package source grep `spawn_supported|running`=`0`；
  伪造 task id 模式 `t_[0-9a-f]{8}` in package=`0`；C5 证据读真实 board DB
  不伪报 task id。
- **coverage 真实性**：artifact 由 pytest-cov 直接写 XML（lines-covered=485,
  lines-valid=570, line-rate=0.8509）；T4 baseline 551→fix 570（typed 守卫新增
  代码使分母增大），百分比真实降至 85.09% 仍 ≥80；未手写/伪报。诚实备注：
  coverage.xml sha256 因每次运行嵌入 timestamp 而逐次变化（本记录取本次 run 值）。

## 8. Re-review verdict / handoff

- **PASS**：ruff exit0 + mypy exit0（真实、宽规则集）+ pytest-cov 85.09% ≥80
  真实 XML artifact → T4 门禁全部满足，**approve**。
- **scope**：fix commit `cffc18f` 8 files = 5 product modules + 3 docs
  （CHANGELOG、T4 evidence §6、fix evidence doc）；`tests/test_audit.py`
  在 fix 中未改；SEC1/SEC2 边界保持。
- **下游**：child `t_a2a35a17`（ci-runner）在本卡 PASS 后推进；不伪报任何
  running/spawn_supported/task id。
- commit（本次 §7–§8 evidence）：见 git log HEAD 之后一条；不伪报 task id/状态。
