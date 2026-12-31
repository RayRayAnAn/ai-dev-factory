from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.db import init_db
from sqlmodel import Session
from app.routers.agents import router as agents_router
from app.routers.artifacts import router as artifacts_router
from app.routers.audit import router as audit_router
from app.routers.auth import router as auth_router
from app.routers.cron import router as cron_router
from app.routers.cards import router as cards_router
from app.routers.chat import router as chat_router
from app.routers.docs import router as docs_router
from app.routers.github import router as github_router
from app.routers.git_branches import router as git_branches_router
from app.routers.jobs import router as jobs_router
from app.routers.models_registry import router as models_router
from app.routers.notifications import router as notifications_router
from app.routers.membership import router as membership_router
from app.routers.vault import router as vault_router
from app.routers.execution import router as execution_router
from app.routers.features import router as features_router
from app.routers.health import router as health_router
from app.routers.projects import router as projects_router
from app.routers.project_team import router as project_team_router
from app.routers.project_docs import router as project_docs_router
from app.routers.project_provision import router as project_provision_router
from app.routers.project_uploads import router as project_uploads_router
from app.routers.project_chat import router as project_chat_router
from app.routers.kanban_dispatch import router as kanban_dispatch_router
from app.models import engine
from app.accounts import visible_project_ids
from app.routers.accounts import router as accounts_router
from app.routers.role_templates import router as role_templates_router
from app.routers.terminal import router as terminal_router
from app.routers.workspace import router as workspace_router

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
UI_DIST_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"
DOCS_DIST_DIR = Path(__file__).resolve().parents[1] / "docs-site" / ".vitepress" / "dist"
ALLOWED_ORIGINS = ["http://127.0.0.1:8010", "http://localhost:8010"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="AI Dev Factory v0.28-product-ia",
    version="0.28-product-ia-dev",
    description="Local AI-native multi-agent development control plane bootstrap.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)

@app.middleware("http")
async def product_project_owner_gate(request: Request, call_next):
    path = request.url.path
    project_id = None
    if path.startswith("/api/projects/"):
        parts = path.strip("/").split("/")
        if len(parts) >= 3 and parts[2].isdigit():
            project_id = int(parts[2])
    elif path.startswith("/api/workspace"):
        raw = request.query_params.get("project_id")
        if raw and raw.isdigit():
            project_id = int(raw)
    if project_id is not None:
        with Session(engine) as session:
            visible = visible_project_ids(request, session)
        if project_id not in visible:
            return JSONResponse(status_code=404, content={"detail": "project_not_visible_for_account"})
    return await call_next(request)

for router in [health_router, accounts_router, role_templates_router, projects_router, project_team_router, project_provision_router, project_uploads_router, project_chat_router, project_docs_router, kanban_dispatch_router, features_router, docs_router,
               cards_router, execution_router, workspace_router, chat_router, terminal_router,
               github_router, git_branches_router, cron_router, models_router, agents_router,
               audit_router, auth_router, artifacts_router,
               jobs_router, notifications_router,
               membership_router, vault_router]:
    app.include_router(router)

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")
if UI_DIST_DIR.exists():
    app.mount("/ui", StaticFiles(directory=str(UI_DIST_DIR)), name="ui")
if DOCS_DIST_DIR.exists():
    app.mount("/docs-site", StaticFiles(directory=str(DOCS_DIST_DIR), html=True), name="docs-site")


@app.get("/", include_in_schema=False)
def index():
    target = UI_DIST_DIR / "index.html" if UI_DIST_DIR.exists() else WEB_DIR / "index.html"
    return FileResponse(str(target))
