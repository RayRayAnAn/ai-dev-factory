from __future__ import annotations

import os
import re
from pathlib import Path

ROLE_SKILL_GUIDES = {
    "requirements-analysis": """## 触发条件
- 新需求、附件（PDF/图片）或项目阶段00→01文档任务。
## 步骤
1. Source-first：先读原始需求/附件；PDF抽取失败如实标记，图片交给 vision_analyze。
2. 提取用户角色、目标、边界、验收指标，写入01需求文档；保留真实来源路径/sha。
3. 不确定项列问题清单给leader，不编造答案。
4. 完成后用kanban_complete回报真实文档路径与摘要。""",
    "architecture-design": """## 触发条件
- 需求确认后进入02架构阶段或技术选型。
## 步骤
1. 依据01需求给模块边界/数据模型/API契约/部署路径。
2. 关键选型写明替代方案与拒绝理由；不引入不必要的Java/App。
3. 输出02架构文档及DoD门禁项；引用真实需求段落。
4. 不伪造benchmark或运行结果；未验证标记pending。""",
    "task-decomposition": """## 触发条件
- leader确认架构后拆Kanban任务（T1需求/T2架构/T3实现…）。
## 步骤
1. 每任务单职责、可验收，写acceptance与依赖parent。
2. human gates H1/H2/T7必须显式，未批不派真实worker。
3. 用`hermes kanban create`建卡；只有CLI返回真实task_id才记录。
4. 更新项目任务链投影，失败如实blocked并通知leader。""",
    "acceptance-design": """## 触发条件
- Feature/task进入测试验收或06案例文档。
## 步骤
1. 把需求转为正常/边界/失败用例，标注预期输出与证据。
2. API隔离、账号404、上传白名单等安全用例优先覆盖。
3. 写06测试案例文档；结果必须来自真实pytest/Playwright exit code。
4. 失败回dev-master并通知人工，不伪造通过率。""",
    "implementation": """## 触发条件
- T3实现任务，workspace已绑定项目目录/worktree。
## 步骤
1. 读01/02文档与代码树；只在项目目录内修改，不碰`.env/.ssh/*.key`。
2. 小步实现+保存diff；记录真实文件sha/路径，不伪造修改。
3. 运行自编译与相关测试；失败如实block并附错误日志。
4. 完成回报diff/命令/exit code给leader与test-master。""",
    "self-build": """## 触发条件
- 实现后需自编译、构建前端/docs或依赖检查。
## 步骤
1. 运行项目真实build/test命令；捕获exit code与日志路径。
2. 仅全绿可标self_build_pass；失败必须列命令与错误摘要。
3. 不修改CI门禁或跳过测试来伪装通过。
4. kanban_complete artifacts写真实日志/产物路径。""",
    "unit-testing": """## 触发条件
- dev-master提交实现，进入单元测试T5。
## 步骤
1. pytest覆盖新增API/模型/service；断言真实状态与错误码。
2. 隔离DB/temp workspace测试，绝不碰live `.data/app.db`。
3. coverage门禁按项目阈值；结果从pytest输出取，不估算。
4. 失败回dev-master并通知人工；blocked卡+comment是truth。""",
    "e2e-verification": """## 触发条件
- UI slice需要375/768 Playwright验收或案例复现。
## 步骤
1. 复用本地Playwright，跑登录/项目/团队/provision等真实流程。
2. 收集overflowCount、errorViews、failing与截图路径。
3. page-level溢出判定；内部input clip不算page overflow但需修复可读性。
4. 结果失败如实回报；截图必须来自真实运行文件。""",
    "code-review": """## 触发条件
- T5/T6后审查diff、API契约与安全边界。
## 步骤
1. 读真实git diff/文件；检查跨账号404、owner门禁、伪状态字段。
2. 核对Hermes诚实边界：不得伪造task_id/running/spawn_supported=true。
3. 检查secrets/env/safe-root/上传白名单；发现问题列文件行号。
4. 通过才给review_pass；否则回dev-master，不approve未验证代码。""",
    "security-check": """## 触发条件
- 任何涉及账号、上传、Git、profile provision或公网暴露变更。
## 步骤
1. Secret-scan：token/API key绝不入库、不回显；env值仅key名可读。
2. safe-root/路径穿越/.ssh/*.key/.env拒绝；图片不塞base64。
3. worker写边界：仅本项目目录/worktree或Colima mount-only network=none。
4. 高危删除/绕过main门禁必须block并请人工确认。""",
    "ci-gating": """## 触发条件
- PR创建后CI检查或main ruleset门禁。
## 步骤
1. Poll真实run_id/head SHA/jobs；4 checks全success才算CI-GREEN。
2. mergeable_state按GitHub API当前值判断；blocked不得绕过门禁。
3. main只走PR；直接push拒绝，不伪造clean/merged状态。
4. CI失败通知人工并回dev-master修复后新run。""",
    "pipeline-verification": """## 触发条件
- CI/CD T7或部署流水线验证。
## 步骤
1. 读取Actions run/job logs与artifact；结论只用真实run_id/SHA。
2. PR merge后核对main ref、本地fetch与SSH ls-remote三方一致。
3. 前端/docs build exit0与页面HTTP200必须实际请求验证。
4. 失败如实报告；不得用估算/假pipeline输出替代。""",
    "flow-supervision": """## 触发条件
- commander/leader收到项目状态、委派链或人工门禁请求。
## 步骤
1. Kanban只读投影：ready/running/done与parent/child链来自board DB。
2. 委派只在真实kanbantasklink存在时显示；没有spawn不标running。
3. 汇总谁在干活/干什么活给项目owner；失败通知人工。
4. 不自动派worker、不伪造task_id，H1/H2/T7由人工确认。""",
    "quality-gate": """## 触发条件
- H1需求/H2架构/T7 CI评审或feature gate审批。
## 步骤
1. 核对证据链：文档sha、diff、测试exit0、CI run/jobs全绿。
2. 门禁批准由人工操作；agent不得自批/自unblock。
3. blocked卡+comment approval/unblock是唯一truth路径。
4. 通过后leader派下一角色；失败回dev-master并通知人工。""",
}


def sanitize_skill_name(name: str) -> str:
    clean = re.sub(r"[^a-z0-9]", "-", name.lower()).strip("-")
    clean = re.sub(r"-{2,}", "-", clean)
    return clean[:64]


def skill_markdown(name: str, agent_code: str, tools: list[str]) -> str:
    guide = ROLE_SKILL_GUIDES.get(name)
    if not guide:
        guide = """## 触发条件
- 收到该角色相关真实任务。
## 步骤
1. 读取注入的Kanban task body/附件，source-first核实。
2. 只在允许scope内操作；保存真实路径/sha/exit code。
3. kanban_complete仅在有证据后调用；失败如实blocked。
4. 不伪造task_id、running或artifact。"""
    tool_line = ", ".join(tools) if tools else "none"
    return f"""---
name: {sanitize_skill_name(name)}
version: 1.0
author: ai-dev-factory-provisioner
description: Project role workflow {name} for {agent_code}; evidence-first.
---

{guide}

## 工具声明
- template tools: {tool_line}
"""


def write_local_skills(profile_dir: Path, agent_code: str, skill_names: list[str], tools: list[str]) -> list[str]:
    written: list[str] = []
    for raw_name in skill_names:
        clean = sanitize_skill_name(raw_name)
        if not clean or clean == "project-role":
            continue
        skill_dir = profile_dir / "skills" / clean
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(skill_markdown(raw_name, agent_code, tools), encoding="utf-8")
        os.chmod(skill_dir / "SKILL.md", 0o600)
        written.append(clean)
    return written
