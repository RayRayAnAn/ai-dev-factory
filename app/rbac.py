from __future__ import annotations

from sqlmodel import Session, select

from app.models import ProjectMember


PROJECT_ROLES = {"admin", "approver", "dev", "viewer"}
APPROVAL_ALLOWED = {"admin", "approver"}


def members_exist(session: Session, project_id: int) -> bool:
    return session.exec(
        select(ProjectMember.id).where(ProjectMember.project_id == project_id)
    ).first() is not None


def member_role(session: Session, project_id: int, member_name: str) -> str | None:
    row = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.member_name == member_name.strip(),
        )
    ).first()
    return row.role if row is not None else None


def role_allowed(session: Session, project_id: int, member_name: str, allowed: set[str]) -> bool:
    if not members_exist(session, project_id):
        return True  # legacy no-members staging stays permissive; members enforce RBAC
    role = member_role(session, project_id, member_name)
    return bool(role and role in allowed)


def approval_allowed(session: Session, project_id: int, reviewer_name: str) -> bool:
    return role_allowed(session, project_id, reviewer_name, APPROVAL_ALLOWED)
