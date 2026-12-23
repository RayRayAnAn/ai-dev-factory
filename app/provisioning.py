from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Optional

from sqlmodel import Session, select

from app.models import AgentProfile, Project, RoleTemplate
from app.role_skill_content import write_local_skills

HERMES_BIN = "/opt/hermes-tools/hermes-agent/bin/hermes"
ROLE_SKILL_NAME = "project-role"


def profiles_root() -> Path:
    return Path(os.environ.get("HERMES_PROFILES_ROOT", "/Users/rayray/.hermes/profiles")).expanduser()


def model_source_profile() -> str:
    return os.environ.get("HERMES_MODEL_SOURCE_PROFILE", "allcontrol")


def profile_namespace(account_id: int, project: Project, agent: AgentProfile) -> str:
    role = re.sub(r"[^a-z0-9]", "", (agent.role_code or agent.template_code or "member").lower())
    slug = re.sub(r"[^a-z0-9]", "", (project.slug or "").lower())[:18]
    namespace = f"a{account_id}p{project.id or 0}{slug}{role}{agent.id or 0}"
    namespace = re.sub(r"[^a-z0-9]", "", namespace.lower())
    if len(namespace) > 64:
        raise ValueError(f"namespace_too_long:{len(namespace)}")
    return namespace


def read_model_block(source_profile_dir: Path) -> list[str]:
    config = source_profile_dir / "config.yaml"
    if not config.exists():
        raise FileNotFoundError("model_source_config_missing")
    lines = config.read_text(encoding="utf-8").splitlines()
    block: list[str] = []
    for line in lines:
        if line.startswith("model:"):
            block.append(line)
            continue
        if block and (not line or not line.startswith(" ")):
            break
        if block:
            block.append(line)
    if not any(line.strip().startswith("default:") for line in block):
        raise ValueError("model_source_block_missing_default")
    return block


def write_profile_config(profile_dir: Path, model_block: list[str]) -> bool:
    target = profile_dir / "config.yaml"
    existing = ""
    if target.exists():
        existing = target.read_text(encoding="utf-8")
    if "default:" in existing and "base_url:" in existing:
        return False
    target.write_text("\n".join(model_block) + "\n", encoding="utf-8")
    os.chmod(target, 0o600)
    return True


def role_soul(agent: AgentProfile, template_name: str, description: str) -> str:
    leader = "leader/commander" if agent.leader_flag else "team member"
    return f"""# SOUL.md — {agent.code} ({leader})

你是项目 Agent 团队中的 **{template_name or agent.name}**（role_code `{agent.role_code or 'member'}`）。
职责：{description}

- 只在真实 Hermes Kanban worker 环境回报；不伪造 task_id/artifact，不伪装 running。
- MCP 若未真实配置：如实 `mcp_unconfigured`，不假装工具可用。
- 不创建 Feishu bot；不复用 allcontrol APP_ID/SECRET/.env。
"""


def role_skill(agent: AgentProfile, skills: list[str], tools: list[str], mcp_names: list[str]) -> str:
    skill_list = ", ".join(skills) if skills else "none"
    tool_list = ", ".join(tools) if tools else "none"
    mcp_state = f"declared-unavailable ({', '.join(mcp_names)})" if mcp_names else "mcp_unconfigured"
    return f"""---
name: {ROLE_SKILL_NAME}
version: 1.0
author: ai-dev-factory-provisioner
description: Project role skill for {agent.code}; honest Kanban worker protocol.
---

## 触发条件
- 收到分配给本项目角色的 Hermes Kanban task，或 leader/team member 协作请求。

## 角色约定
- role_code: {agent.role_code or 'member'}；leader_flag={str(agent.leader_flag).lower()}
- template skills: {skill_list}; tools: {tool_list}; MCP state: {mcp_state}

## 步骤
1. Read injected `HERMES_KANBAN_TASK`/body/comments; do not invent task IDs.
2. Perform only the requested scope; persist verified artifacts with real handles (path, commit/diff/test/pipeline).
3. `kanban_complete(summary=<real summary>, artifacts=[...])` only after evidence; failures -> honest block/report.
4. Human gates: blocked card + comment approval + unblock are truth; do not self-unblock.
5. MCP declared names remain unavailable unless the Hermes profile has real mcp_servers configured.
"""


def template_for(session: Session, agent: AgentProfile) -> Optional[RoleTemplate]:
    code = agent.template_code or agent.role_code
    if not code:
        return None
    return session.exec(select(RoleTemplate).where(RoleTemplate.code == code)).first()


def provision_project_profiles(
    session: Session,
    project_id: int,
    *,
    root_override: Optional[Path] = None,
    source_profile_dir: Optional[Path] = None,
    hermes_bin: str = HERMES_BIN,
) -> dict:
    project = session.get(Project, project_id)
    if project is None or project.deleted:
        return {"status": "project_missing", "reason": f"project_id={project_id}"}
    if project.owner_account_id is None:
        return {"status": "account_required_for_provision", "reason": "legacy owner-null project 不创建系统 profile"}
    agents = sorted(
        session.exec(select(AgentProfile).where(AgentProfile.project_id == project_id)).all(),
        key=lambda item: (not item.leader_flag, item.id or 0),
    )
    if not agents:
        return {"status": "team_empty", "reason": "项目无 AgentProfile roster；先建团队再provision"}
    root = (root_override or profiles_root()).expanduser().resolve()
    source_dir = (source_profile_dir or (root / model_source_profile())).expanduser().resolve()
    try:
        model_block = read_model_block(source_dir)
    except (FileNotFoundError, ValueError) as exc:
        return {"status": "model_source_failed", "reason": str(exc)}
    workspace_root = Path(project.workspace_root).expanduser().resolve()
    records: list[dict] = []
    created = existing = failed = 0
    for agent in agents:
        try:
            namespace = profile_namespace(project.owner_account_id, project, agent)
        except ValueError as exc:
            failed += 1
            records.append({"agent_code": agent.code, "status": "failed", "reason": str(exc)})
            continue
        profile_dir = root / namespace
        was_existing = profile_dir.is_dir() and (profile_dir / "SOUL.md").exists()
        if not was_existing:
            proc = subprocess.run(
                [hermes_bin, "profile", "create", namespace, "--no-alias", "--description",
                 (agent.role_description or agent.name)[:180]],
                capture_output=True, text=True, timeout=45,
            )
            if proc.returncode != 0:
                failed += 1
                records.append({"agent_code": agent.code, "namespace": namespace,
                                "status": "create_failed", "exit_code": proc.returncode})
                continue
            created += 1
        else:
            existing += 1

        template = template_for(session, agent)
        template_name = template.name if template else agent.template_code or ""
        description = (template.role_description if template else agent.role_description) or "project role"
        skills = _json_list(template.skills_json if template else agent.skills_json)
        tools = _json_list(template.tools_json if template else agent.tools_json)
        mcp_names = _json_list(template.mcp_json if template else getattr(agent, "mcp_json", None))
        if template is not None:
            agent.skills_json = template.skills_json
            agent.tools_json = template.tools_json
            agent.mcp_json = template.mcp_json
        config_written = write_profile_config(profile_dir, model_block)
        (profile_dir / "SOUL.md").write_text(role_soul(agent, template_name or agent.name, description), encoding="utf-8")
        skill_dir = profile_dir / "skills" / ROLE_SKILL_NAME
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(role_skill(agent, skills, tools, mcp_names), encoding="utf-8")
        local_role_skills = write_local_skills(profile_dir, agent.code, skills, tools)
        os.chmod(profile_dir, 0o700)
        for filename in ("SOUL.md", "config.yaml"):
            os.chmod(profile_dir / filename, 0o600)
        manifest_state = "skipped_workspace_missing"
        if workspace_root.is_dir():
            agents_dir = (workspace_root / "agents" / namespace).resolve()
            if agents_dir.is_relative_to(workspace_root):
                agents_dir.mkdir(parents=True, exist_ok=True)
                manifest = {
                    "agent_code": agent.code,
                    "role_code": agent.role_code or None,
                    "leader_flag": bool(agent.leader_flag),
                    "template_code": agent.template_code or None,
                    "namespace": namespace,
                    "hermes_profile": namespace,
                    "skills": skills,
                    "local_skills": [ROLE_SKILL_NAME] + local_role_skills,
                    "tools": tools,
                    "mcp_servers_declared": mcp_names,
                    "mcp_state": "declared_unavailable" if mcp_names else "mcp_unconfigured",
                    "feishu_env_copied": False,
                }
                (agents_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
                (agents_dir / "skills.json").write_text(
                    json.dumps({"declared": skills, "local": [ROLE_SKILL_NAME] + local_role_skills,
                                "tools": tools}, ensure_ascii=False), encoding="utf-8"
                )
                manifest_state = "written"
        records.append({
            "agent_code": agent.code,
            "namespace": namespace,
            "profile_dir_exists": profile_dir.is_dir(),
            "model_config_written": config_written,
            "skills_count_local": 1 + len(local_role_skills),
            "local_skill_names": [ROLE_SKILL_NAME] + local_role_skills,
            "mcp_state": "declared_unavailable" if mcp_names else "mcp_unconfigured",
            "manifest_state": manifest_state,
            "status": "existing_verified" if was_existing else "created",
        })
        agent.hermes_profile = namespace
        if agent.status == "unlinked":
            agent.status = "configured"
        session.add(agent)
        session.commit()
    leader_count = sum(1 for agent in agents if agent.leader_flag)
    status = "partial" if failed else ("provisioned_existing" if created == 0 else "provisioned")
    return {
        "status": status,
        "project_id": project.id,
        "account_id": project.owner_account_id,
        "counts": {"agents": len(agents), "created": created, "existing": existing, "failed": failed},
        "leader_count": leader_count,
        "single_leader_enforced": leader_count == 1,
        "spawn_supported_for_project_tasks": False,
        "kanban_worker_smoke_separate": True,
        "profiles_root": str(root),
        "records": records,
    }


def _json_list(raw: Optional[str]) -> list[str]:
    try:
        parsed = json.loads(raw or "[]")
    except (ValueError, TypeError):
        return []
    return [str(item) for item in parsed if isinstance(item, str)]
