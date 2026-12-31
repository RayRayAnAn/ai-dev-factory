from __future__ import annotations

import json
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

from sqlmodel import Session, select

HERMES_BIN = "/opt/hermes-tools/hermes-agent/bin/hermes"
PROMPT_CAP = 32_000
ATTACH_TEXT_CAP = 12_000


def project_workspace(project) -> Path:
    return Path(project.workspace_root).expanduser().resolve()


def leader_profile_for(session: Session, project_id: int):
    from app.models import AgentProfile
    return session.exec(
        select(AgentProfile).where(
            AgentProfile.project_id == project_id,
            AgentProfile.leader_flag == True,  # noqa: E712
        )
    ).first()


def last_chat_session(session: Session, project_id: int) -> str | None:
    from app.models import ProjectChatMessage
    row = session.exec(
        select(ProjectChatMessage).where(ProjectChatMessage.project_id == project_id)
        .order_by(ProjectChatMessage.id.desc())  # type: ignore[attr-defined]
    ).first()
    return row.session_id if row else None


def _safe_upload_path(root: Path, rel_path: str) -> Path:
    target = (root / rel_path).resolve()
    if not target.is_relative_to(root):
        raise ValueError("upload_path_outside_safe_root")
    return target


def build_leader_prompt(project, uploads: list, message: str) -> str:
    root = project_workspace(project)
    lines = [
        f"你是项目 leader（项目 `{project.name}` / slug `{project.slug}`）的 Chat bridge。",
        f"项目 workspace 绝对路径：`{root}`。先 `cd {root}`，再用 file/terminal 工具读取 docs/code；只在 workspace safe-root内操作。",
        "项目文档目录 `docs/`（阶段00–08）与代码树按需读取；不要伪造文件/sha/task_id。",
        "",
        "用户消息：",
        message.strip(),
        "",
    ]
    if uploads:
        lines.append("附件（App已安全落盘并抽取；图片用 vision_analyze 读取绝对路径，不塞base64）：")
        for upload in uploads:
            target = _safe_upload_path(root, upload.rel_path)
            if upload.kind == "image":
                lines.append(f"- [image] {upload.filename} sha={upload.sha256[:12]} 绝对路径 `{target}`；请用 vision_analyze。")
                continue
            text = upload.extracted_text[:ATTACH_TEXT_CAP]
            status_line = f"- [doc] {upload.filename} sha={upload.sha256[:12]} 绝对路径 `{target}` text_status={upload.text_status}"
            if upload.extract_reason:
                status_line += f" reason={upload.extract_reason}"
            lines.append(status_line)
            if text:
                lines.extend(["抽取文本：", "```text", text, "```"])
            else:
                lines.append("（无可用抽取文本；如需读取原件请用工具打开该绝对路径，失败如实说明）")
    prompt = "\n".join(lines)
    if len(prompt) > PROMPT_CAP:
        prompt = prompt[:PROMPT_CAP] + "\n[truncated_to_prompt_cap]"
    return prompt


def run_leader_bridge(session: Session, project, uploads: list, message: str) -> dict:
    leader = leader_profile_for(session, project.id)
    if leader is None or not leader.hermes_profile:
        return {"status": "leader_profile_missing",
                "reason": "项目无真实provision leader Hermes profile；先Provision profiles"}
    root = project_workspace(project)
    if not root.is_dir():
        return {"status": "workspace_missing", "reason": str(root)}
    prompt = build_leader_prompt(project, uploads, message)
    resume_id = last_chat_session(session, project.id)
    usage_path = Path(tempfile.gettempdir()) / f"projectchat_{uuid.uuid4().hex}.json"
    command = [HERMES_BIN, "-p", leader.hermes_profile]
    if resume_id:
        command.extend(["--resume", resume_id])
    command.extend(["-z", prompt, "--no-restore-cwd", "--usage-file", str(usage_path)])
    try:
        proc = subprocess.run(command, cwd=str(root), capture_output=True, text=True, timeout=240)
    except subprocess.TimeoutExpired:
        return {"status": "leader_bridge_timeout", "reason": "240s"}
    answer = re.sub(r"\x1b\[[0-9;]*m", "", proc.stdout or "").strip()
    usage = {}
    if usage_path.exists():
        try:
            usage = json.loads(usage_path.read_text(encoding="utf-8"))
        except ValueError:
            usage = {}
    session_id = str(usage.get("session_id") or "") if isinstance(usage, dict) else ""
    completed = bool(usage.get("completed")) if usage else proc.returncode == 0
    failed = bool(usage.get("failed")) if usage else False
    result = {
        "status": "ok" if proc.returncode == 0 and completed and not failed else "leader_bridge_failed",
        "answer": answer,
        "session_id": session_id or None,
        "exit_code": proc.returncode,
        "usage": {
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "reasoning_tokens": usage.get("reasoning_tokens"),
            "api_calls": usage.get("api_calls"),
        },
        "leader_profile": leader.hermes_profile,
        "workspace_root": str(root),
    }
    if result["status"] != "ok":
        result["reason"] = "cli_failed_or_incomplete"
    return result


def build_agent_prompt(project, profile, uploads: list, message: str) -> str:
    root = project_workspace(project)
    role_label = getattr(profile, "role_code", None) or profile.template_code or "项目成员"
    lines = [
        f"你是项目 `{project.name}` / slug `{project.slug}` 的开发团队成员「{profile.name}」，角色={role_label}。",
        f"项目 workspace 绝对路径：`{root}`。先 `cd {root}`，再用 file/terminal 工具读取 docs/code；只在 workspace safe-root内操作。",
        "项目文档目录 `docs/`（阶段00–08）与代码树按需读取；不要伪造文件/sha/task_id。",
        f"你的职责说明：{profile.role_description or role_label}",
        "",
        "用户消息：",
        message.strip(),
        "",
    ]
    if uploads:
        lines.append("附件（App已安全落盘并抽取；图片用 vision_analyze 读取绝对路径，不塞base64）：")
        for upload in uploads:
            target = _safe_upload_path(root, upload.rel_path)
            if upload.kind == "image":
                lines.append(f"- [image] {upload.filename} sha={upload.sha256[:12]} 绝对路径 `{target}`；请用 vision_analyze。")
                continue
            text = upload.extracted_text[:ATTACH_TEXT_CAP]
            status_line = f"- [doc] {upload.filename} sha={upload.sha256[:12]} 绝对路径 `{target}` text_status={upload.text_status}"
            if upload.extract_reason:
                status_line += f" reason={upload.extract_reason}"
            lines.append(status_line)
            if text:
                lines.extend(["抽取文本：", "```text", text, "```"])
            else:
                lines.append("（无可用抽取文本；如需读取原件请用工具打开该绝对路径，失败如实说明）")
    prompt = "\n".join(lines)
    if len(prompt) > PROMPT_CAP:
        prompt = prompt[:PROMPT_CAP] + "\n[truncated_to_prompt_cap]"
    return prompt


def last_reply_session(session: Session, project_id: int, agent_profile_code: str) -> str | None:
    from app.models import ProjectChatReply
    row = session.exec(
        select(ProjectChatReply).where(
            ProjectChatReply.project_id == project_id,
            ProjectChatReply.agent_profile_code == agent_profile_code,
        ).order_by(ProjectChatReply.id.desc())  # type: ignore[attr-defined]
    ).first()
    return row.session_id if row else None


def run_project_agent_bridge(session: Session, project, profile, uploads: list, message: str) -> dict:
    if profile is None or not getattr(profile, "hermes_profile", None):
        return {"status": "agent_profile_missing",
                "reason": "选中项目成员尚无真实provision Hermes profile；先Provision profiles"}
    root = project_workspace(project)
    if not root.is_dir():
        return {"status": "workspace_missing", "reason": str(root)}
    prompt = build_agent_prompt(project, profile, uploads, message)
    resume_id = last_reply_session(session, project.id, profile.code)
    usage_path = Path(tempfile.gettempdir()) / f"projectchat_{uuid.uuid4().hex}.json"
    command = [HERMES_BIN, "-p", profile.hermes_profile]
    if resume_id:
        command.extend(["--resume", resume_id])
    command.extend(["-z", prompt, "--no-restore-cwd", "--usage-file", str(usage_path)])
    try:
        proc = subprocess.run(command, cwd=str(root), capture_output=True, text=True, timeout=240)
    except subprocess.TimeoutExpired:
        return {"status": "agent_bridge_timeout", "reason": "240s"}
    answer = re.sub(r"\x1b\[[0-9;]*m", "", proc.stdout or "").strip()
    usage = {}
    if usage_path.exists():
        try:
            usage = json.loads(usage_path.read_text(encoding="utf-8"))
        except ValueError:
            usage = {}
    session_id = str(usage.get("session_id") or "") if isinstance(usage, dict) else ""
    completed = bool(usage.get("completed")) if usage else proc.returncode == 0
    failed = bool(usage.get("failed")) if usage else False
    result = {
        "status": "ok" if proc.returncode == 0 and completed and not failed else "agent_bridge_failed",
        "answer": answer,
        "session_id": session_id or None,
        "exit_code": proc.returncode,
        "usage": {
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "reasoning_tokens": usage.get("reasoning_tokens"),
            "api_calls": usage.get("api_calls"),
        },
        "hermes_profile": profile.hermes_profile,
        "agent_profile_code": profile.code,
        "workspace_root": str(root),
    }
    if result["status"] != "ok":
        result["reason"] = "cli_failed_or_incomplete"
    return result
