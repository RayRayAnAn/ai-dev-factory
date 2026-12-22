from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, Query

from app.projection.board_projection import build_board_projection

router = APIRouter(prefix="/api/cards", tags=["cards"])

BOARD_ENV = os.getenv("APP_KANBAN_BOARD", "default")


@router.get("")
def list_cards():
    # v0.1 deliberately does not fabricate Hermes tasks.
    return {
        "status": "adapter_unavailable",
        "board": BOARD_ENV,
        "items": [],
        "reason": "v0.1 本地控制面尚未接 Hermes Kanban；v0.2 用 dev-ray gateway + pinned board DB 接入",
    }


@router.get("/projection")
def board_projection(
    project: Optional[str] = Query(default=None, description="Hermes Project/board slug"),
    board: Optional[str] = Query(default=None, description="Named Hermes Kanban board slug"),
):
    """Read-only OpenHands-style grouping of real Hermes Kanban tasks.

    Explicit `board` wins; otherwise explicit `project` is treated as board slug.
    With neither, APP_KANBAN_DB env or ~/.hermes/kanban.db is used.
    This endpoint never writes Hermes tasks, comments, gates or statuses.
    """
    selected_board = board or project
    return build_board_projection(selected_board)
