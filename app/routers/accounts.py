from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.accounts import (
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE_SECONDS,
    current_account,
    hash_password,
    new_session_token,
    serialize_account,
    session_expiry,
    token_hash,
    verify_password,
)
from app.db import get_session
from app.models import Account, AccountCreate, AccountLogin, AccountSession, Project, engine

router = APIRouter(prefix="/api/accounts", tags=["product-accounts"])

USERNAME_RE = re.compile(r"^[a-z0-9_-]{3,32}$")


def _clean_username(raw: str) -> str:
    username = raw.strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise HTTPException(status_code=422, detail="username 需3-32位小写字母/数字/_/-")
    return username


def _required(raw: str, field: str) -> str:
    value = (raw or "").strip()
    if not value:
        raise HTTPException(status_code=422, detail=f"{field}必填")
    return value


def _create_session(db: Session, account_id: int) -> str:
    token = new_session_token()
    row = AccountSession(
        account_id=account_id,
        token_hash=token_hash(token),
        expires_at=session_expiry(),
    )
    db.add(row)
    db.commit()
    return token


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
    )


@router.post("/register", status_code=201)
def register(payload: AccountCreate, response: Response, db_session: Session = Depends(get_session)):
    username = _clean_username(payload.username)
    nickname = _required(payload.nickname, "nickname")
    password = _required(payload.password, "password")
    existing = db_session.exec(select(Account).where(Account.username == username)).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="account_exists")
    account = Account(
        username=username,
        password_hash=hash_password(password),
        nickname=nickname[:64],
        phone=(payload.phone or "").strip() or None,
        email=(payload.email or "").strip() or None,
    )
    db_session.add(account)
    try:
        db_session.commit()
    except IntegrityError:
        db_session.rollback()
        raise HTTPException(status_code=409, detail="account_exists")
    db_session.refresh(account)
    token = _create_session(db_session, account.id)
    _set_cookie(response, token)
    return {"status": "registered", "logged_in": True, "account": serialize_account(account)}


@router.post("/login")
def login(payload: AccountLogin, response: Response, db_session: Session = Depends(get_session)):
    username = (payload.username or "").strip().lower()
    account = db_session.exec(select(Account).where(Account.username == username)).first()
    if account is None or not verify_password(payload.password, account.password_hash):
        raise HTTPException(status_code=401, detail="credentials_invalid")
    token = _create_session(db_session, account.id)
    _set_cookie(response, token)
    return {"status": "logged_in", "account": serialize_account(account)}


@router.get("/me")
def me(request: Request):
    account = current_account(request)
    if account is None:
        raise HTTPException(status_code=401, detail="account_login_required")
    return {"status": "ok", "logged_in": True, "account": serialize_account(account)}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    with Session(engine, expire_on_commit=False) as db:
        if token:
            row = db.exec(
                select(AccountSession).where(AccountSession.token_hash == token_hash(token))
            ).first()
            if row:
                db.delete(row)
                db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/{account_id}/projects-count")
def account_projects_count(account_id: int):
    with Session(engine, expire_on_commit=False) as db:
        account = db.get(Account, account_id)
        if account is None:
            raise HTTPException(status_code=404, detail="account_not_found")
        rows = db.exec(
            select(Project).where(Project.owner_account_id == account_id, Project.deleted == False)
        ).all()
    return {"status": "ok", "account_id": account_id, "count": len(rows)}
