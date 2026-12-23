from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlmodel import Session, select

from app.models import Account, AccountSession, Project, engine

PBKDF2_ITERATIONS = 210000
SESSION_COOKIE_NAME = "adf_account_session"
SESSION_MAX_AGE_SECONDS = 7 * 24 * 3600


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations_raw, salt_b64, digest_b64 = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iterations_raw)
        salt = base64.b64decode(salt_b64.encode())
        expected = base64.b64decode(digest_b64.encode())
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def new_session_token() -> str:
    return secrets.token_urlsafe(40)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def session_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(seconds=SESSION_MAX_AGE_SECONDS)


def current_account(request: Request) -> Account | None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    with Session(engine, expire_on_commit=False) as session:
        row = session.exec(
            select(AccountSession).where(AccountSession.token_hash == token_hash(token))
        ).first()
        if row is None:
            return None
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        expires = row.expires_at.replace(tzinfo=None) if row.expires_at.tzinfo else row.expires_at
        if expires <= now:
            session.delete(row)
            session.commit()
            return None
        account = session.get(Account, row.account_id)
    return account if account else None


def serialize_account(account: Account) -> dict:
    return {
        "id": account.id,
        "username": account.username,
        "nickname": account.nickname,
        "phone": account.phone or None,
        "email": account.email or None,
        "created_at": account.created_at.isoformat(),
    }


def visible_project_ids(request: Request, session: Session) -> set[int]:
    account = current_account(request)
    if account is None:
        statement = select(Project.id).where(
            Project.deleted == False,  # noqa: E712
            Project.owner_account_id == None,  # noqa: E711 — unauth may only read legacy LAN projects
        )
    else:
        statement = select(Project.id).where(
            Project.deleted == False,  # noqa: E712
            Project.owner_account_id == account.id,
        )
    return {int(row) for row in session.exec(statement).all() if row is not None}


def can_access_project(request: Request, project: Project) -> bool:
    if project is None or project.deleted:
        return False
    account = current_account(request)
    if account is None:
        return project.owner_account_id is None
    return project.owner_account_id == account.id
