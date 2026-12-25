# ADR-0003 — V025 人工闸门 = plan gate decisions + audit；dispatch-real 前置条件

- 状态：**Accepted / Frozen v1**
- 冻结依据：H1 `feature-1-v1:H1`（reviewer=v025owner，auditlog id=2）
- 日期：2026-12-24；feature-1-v1 v1

## Context

两套 spec 并存：
1) docs-site lifecycle/01-requirements.md L6：「H1：dev-ray产出需求/架构 → worker block；owner `/kanban comment 批准` + unblock」。
2) app v025 real dispatch contract（`kanban_dispatch.py` L125–132）：feature 未 review→409 `review_required`；无 plan→409 `feature_plan_required`；H1/H2 决策缺失→409 `human_gates_pending`。e2e DB 已有 `featureplangatedecision` H1/H2 reviewer=v025owner + auditlog plan_gate_H1/H2（role approver），随后 6/6 `dispatched_real`。

本 feature 验收口径：「H1人工确认后才冻结架构」「H2人工确认后才派发」。

## Decision

以 **具名 reviewer 的 plan_gate H1/H2 decision + auditlog** 作为本 e2e 的人工确认 truth：
- H1：架构冻结条件（decision `feature-1-v1:H1` reviewer 非空）。
- H2：product-manager 派发条件（decision `feature-1-v1:H2` reviewer 非空）。
- dispatch-real：review + plan rows + H1&H2 decisions 齐备才真建卡；6/6 created → dispatched_real，否则 partial/failed。
- 棋盘 artifact-level review（文档发布/后续评审）仍走 worker block + owner comment/unblock；agent 不自批/自 unblock。

## Alternatives & rejection reasons

| 方案 | 拒绝理由 |
|---|---|
| 同时要求 kanban comment approval + plan gate（双闸） | e2e owner 已在派发前记录 plan gates；再 block/unblock 会重复闸门、卡住真实链 |
| 只看 `approved_by_human` flag | code L130–132 实际读 decision key；blank reviewer 被拒（422 `reviewer_name_required`），flag 不足 |
| agent 自动批准/unblock | 违反 quality-gate/project-role：人工门禁只能 human；不伪造 reviewer |
| 仅 docs-site owner comment+unblock | v025 dispatch 已实现 plan gate API/audit；旧 phrasing 不覆盖 real dispatch，作为 artifact-level review 保留 |

## Consequences

- +：真实派发前置明确、可审计（decision_key/actor/reviewer）；H1/H2 已有 e2e evidence。
- −：**finding F1（warn）** `featuretaskdraft.gate_state=h1_pending_h2_pending` 与 decisions 不一致（stale UI/GET）；dispatch 不受影响。下游 code-reviewer fix，agent 不直写外部 DB。
- −：H1/H2 在 artifacts 产出前（01:27）记录，`docapproval/docversion` 为空；本 e2e 以 plan gate 为冻结依据，doc-level publish 留 owner（复核 F2/F3）。

## References

- docs-site lifecycle/01-requirements.md L6；app `kanban_dispatch.py` L125–132、L159–231；e2e DB rows `featureplangatedecision`/`auditlog`；SRS §7 DOD-2；复核记录 F1/F2。
