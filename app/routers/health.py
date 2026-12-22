from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlmodel import Session

from app.db import db_backend, get_session
from app.settings import APP_PORT, APP_VERSION, db_file_path

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("")
def health(session: Session = Depends(get_session)):
    db_healthy = False
    try:
        session.exec(text("SELECT 1")).one()
        db_healthy = True
    except Exception:
        db_healthy = False
    return {
        "status": "ok" if db_healthy else "degraded",
        "version": APP_VERSION,
        "port": APP_PORT,
        "db_backend": db_backend(),
        "db_path": str(db_file_path()) if db_backend() == "sqlite" else None,
        "db_healthy": db_healthy,
    }
