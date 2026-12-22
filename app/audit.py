from __future__ import annotations

import json
from typing import Any, Optional

from sqlmodel import Session

from app.auth import auth_mode, auth_role
from app.db import engine
from app.models import AuditLog


MAX_DETAIL = 4000


def record_audit(
    action: str,
    *,
    actor: Optional[str] = None,
    role: Optional[str] = None,
    target_type: str = "",
    target_id: Optional[int] = None,
    detail: Any = None,
) -> int | None:
    """Append one audit row in its own transaction; never stores secrets."""
    if actor is None:
        actor = "anonymous" if auth_mode() == "none" else f"{auth_role()}:token"
    detail_json = "" if detail is None else json.dumps(detail, ensure_ascii=False)[:MAX_DETAIL]
    with Session(engine) as session:
        row = AuditLog(
            actor=actor[:80],
            role=(role or (auth_role() if auth_mode() == "token" else None)),
            action=action[:120],
            target_type=target_type[:60],
            target_id=target_id,
            detail_json=detail_json,
        )
        session.add(row)
        session.commit()
        return row.id
