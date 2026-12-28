# ADR-0004 — GitHub hosted CI 门禁；拒绝本机 runner

- 状态：**Accepted / Frozen v1**
- 冻结依据：H1 `feature-1-v1:H1`（reviewer=v025owner，auditlog id=2）
- 日期：2026-12-24；feature-1-v1 v1

## Context

ci-runner 验收口径：「PR checks/ruleset绿证」「不在本机跑 runner」。docs-site lifecycle/07-release.md 与项目既有 staging 约定：GitHub hosted Actions + PR checks/rulesets，T7 人工 merge/deploy。本 repo 尚无远端/CI workflow；feature 只在架构层声明门禁形态，不伪造 pipeline。

## Decision

本 feature 的 CI 证据只来自 **GitHub hosted Actions**（PR checks/ruleset jobs 全绿 + pipeline URL）；不在本机启动 runner，不伪报 job。后续 ci-runner 负责真实创建/验证；本任务无 pipeline artifact（pending）。

## Alternatives & rejection reasons

| 方案 | 拒绝理由 |
|---|---|
| 本机 self-hosted runner / local shell “CI” | 明确违反验收口径；主机结果不可当 hosted PR check |
| GitLab CI self-managed | 项目当前远端未确认；docs-site/既有约定 GitHub hosted，跨平台无收益 |
| 跳过 CI（仅本地 lint/test） | 不满足 T7/PR ruleset 绿证；掩盖 merge gate |
| 伪造 pipeline URL/jobs | honesty 禁止（NF1）；无真实 run id |

## Consequences

- +：门禁证据独立于开发主机、可审计；PR merge 前全绿。
- −：需 repo/远端与 workflow 由 ci-runner 真实落地；在未确认前标 pending，不编造 URL。
- −：code-reviewer 本地 lint/coverage 不能替代 hosted CI；两道门禁分别取证。

## References

- SRS §4 ci-runner row、NF6；architecture §8 DoD table、§10 P3；docs-site lifecycle/07-release.md。
