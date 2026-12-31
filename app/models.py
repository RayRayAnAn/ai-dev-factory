from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlmodel import Field, Session, SQLModel, create_engine

DB_PATH = os.getenv("APP_DB_PATH", ".data/app.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Project(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    slug: str = Field(index=True, unique=True)
    owner_account_id: Optional[int] = Field(default=None, index=True)  # product-account ownership; None=legacy LAN registry
    workspace_root: str
    repo_owner: Optional[str] = None
    repo_name: Optional[str] = None
    default_branch: str = "main"
    board_slug: Optional[str] = None
    deleted: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class Feature(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    title: str
    module: Optional[str] = None
    priority: str = "M"
    status: str = "待审查"  # 待审查/待派发/开发中
    reviewed_by: Optional[str] = None
    review_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Document(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    stage: str = "00"
    title: str
    path: Optional[str] = None
    version: int = 1
    status: str = "draft"  # draft/review/published
    owner: Optional[str] = None
    content_md: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class ExecutionSession(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    task_id: Optional[str] = None  # Hermes Kanban card id; not duplicated as a task table
    backend_type: str = "hermes"  # hermes/openhands/acp
    external_session_id: Optional[str] = None
    agent_profile_code: Optional[str] = None
    workspace_path: Optional[str] = None
    status: str = "created"  # created/running/paused/interrupted/done/failed/unavailable
    started_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)


class ExecutionEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(index=True)
    seq: int = 0
    event_type: str
    payload_json: str = ""
    artifact_ref: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class GitHubDelivery(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    delivery_id: str = Field(index=True, unique=True)
    event_type: str
    repository_full_name: Optional[str] = None
    action: Optional[str] = None
    ref: Optional[str] = None
    pr_number: Optional[int] = None
    received_at: datetime = Field(default_factory=utcnow)


class ModelProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    base_url: str = "http://127.0.0.1:8000/v1"
    model_id: str = "deepseek-v41-oq2e"
    context_length: int = 1048576
    max_tokens: int = 8192
    thinking_budget: Optional[int] = 2048
    precision: str = "oQ2e"
    api_key_env: Optional[str] = None
    enabled: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class AgentProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    name: str
    role_description: str = ""
    template_code: Optional[str] = None
    project_id: Optional[int] = Field(default=None, index=True)  # per-project roster; None=global registry
    leader_flag: bool = False  # commander/leader for one project team; API enforces single leader
    role_code: Optional[str] = None  # commander/dev-ray/product-manager/dev-master/test-master/code-reviewer/ci-runner
    model_profile_id: Optional[int] = Field(default=None, index=True)
    skills_json: str = "[]"
    tools_json: str = "[]"
    mcp_json: str = "[]"
    hermes_profile: Optional[str] = None
    gateway_port: Optional[int] = Field(default=None, index=True)  # staging config registry only; no live spawn claim
    api_key_env: Optional[str] = None  # env var name only; secret value never stored (Vault pending)
    status: str = "unlinked"  # unlinked/configured/running unavailable unless verified
    created_at: datetime = Field(default_factory=utcnow)


class FeatureTaskDraft(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    feature_id: int = Field(index=True)
    plan_key: str = Field(index=True)  # feature-{id}-vN, multiple task rows share it
    plan_version: int = 1
    role_code: str
    title: str
    acceptance_criteria_json: str = "[]"
    dependencies_json: str = "[]"
    gate_state: str = "h1_pending_h2_pending"  # H1/H2 are human gates, never auto-approved
    dispatch_status: str = "not_dispatched"  # no Hermes Kanban write adapter/task_id yet
    approved_by_human: bool = False  # only records explicit H1 reviewer; H2 remains pending
    reviewer_name: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class KanbanTaskLink(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    feature_id: int = Field(index=True)
    plan_key: str = Field(index=True)  # feature-{id}-vN
    role_code: str
    hermes_task_id: str = Field(index=True, unique=True)  # written only after verified CLI create
    assignee_profile: Optional[str] = None  # actual Hermes namespace assigned; role_code alone cannot spawn
    board_slug: Optional[str] = None
    title: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class FeaturePlanGateDecision(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    feature_id: int = Field(index=True)
    plan_key: str = Field(index=True)  # feature-{id}-vN
    gate_code: str  # H1/H2 only; explicit human confirmation record, not dispatch
    decision_key: str = Field(index=True, unique=True)  # plan_key:gate_code idempotent
    reviewer_name: str
    approved_at: datetime = Field(default_factory=utcnow)


class ExecutionSessionCreate(SQLModel):
    project_id: int
    task_id: Optional[str] = None
    backend_type: Optional[str] = None  # omitted -> EXECUTION_BACKEND env default


class ModelProfileCreate(SQLModel):
    name: str
    base_url: str = "http://127.0.0.1:8000/v1"
    model_id: str = "deepseek-v41-oq2e"
    context_length: int = 1048576
    max_tokens: int = 8192
    thinking_budget: Optional[int] = 2048
    precision: str = "oQ2e"
    api_key_env: Optional[str] = None
    enabled: bool = True


class ModelProfileUpdate(SQLModel):
    name: Optional[str] = None
    base_url: Optional[str] = None
    model_id: Optional[str] = None
    context_length: Optional[int] = None
    max_tokens: Optional[int] = None
    thinking_budget: Optional[int] = None
    precision: Optional[str] = None
    api_key_env: Optional[str] = None
    enabled: Optional[bool] = None


class AgentGatewayStart(SQLModel):
    port: Optional[int] = None
    api_key_env: Optional[str] = None


class AgentProfileCreate(SQLModel):
    code: str
    name: Optional[str] = None
    role_description: Optional[str] = None
    template_code: Optional[str] = None
    project_id: Optional[int] = None
    leader_flag: bool = False
    role_code: Optional[str] = None
    model_profile_id: Optional[int] = None
    skills_json: Optional[str] = None
    tools_json: Optional[str] = None
    mcp_json: Optional[str] = None
    bound_account_id: Optional[int] = None  # project roster binding; optional for legacy global agents
    soul_md: Optional[str] = None  # per-project member SOUL; stored separately
    api_key_env: Optional[str] = None  # env-var name only; AgentProfile.api_key_env remains registry label


class ProjectCreate(SQLModel):
    name: str
    slug: str
    workspace_root: Optional[str] = None  # account-owned project derives projects/<account>/<slug>
    repo_owner: Optional[str] = None
    repo_name: Optional[str] = None
    default_branch: str = "main"
    board_slug: Optional[str] = None


class ProjectTeamMemberInput(SQLModel):
    role_code: str
    template_code: Optional[str] = None
    employee_name: Optional[str] = None  # display name only; profile code generated server-side
    leader_flag: bool = False
    bound_account_id: Optional[int] = None
    model_profile_id: Optional[int] = None
    soul_md: Optional[str] = None
    api_key_env: Optional[str] = None  # env-var name only, never a secret value


class ProjectEnvironmentInput(SQLModel):
    constraints_md: str = ""
    database_kind: Optional[str] = None
    database_url: Optional[str] = None
    database_user: Optional[str] = None
    db_password_env: Optional[str] = None  # env-var name only, never plaintext
    frontend_type: str = "vue3"
    frontend_directory: Optional[str] = None
    frontend_stack: str = "Vue3/Vite/Tailwind"
    frontend_port: Optional[int] = None
    backend_type: str = "fastapi"
    backend_directory: Optional[str] = None
    backend_jdk_version: Optional[str] = None
    backend_root_package: Optional[str] = None
    backend_runtime_context: Optional[str] = None
    backend_stack: str = "FastAPI/Uvicorn/SQLite"
    backend_log_path: Optional[str] = None
    backend_port: Optional[int] = None


class ProjectFullCreate(SQLModel):
    name: str
    slug: str
    description: Optional[str] = None  # project overview stored in ProjectEnvironment.description_md
    git_url: Optional[str] = None  # remote only; credentials from SSH/token env, not this field
    default_branch: str = "main"
    environment: ProjectEnvironmentInput = Field(default_factory=ProjectEnvironmentInput)
    team_members: list[ProjectTeamMemberInput] = Field(default_factory=list)


class ProjectUpdate(SQLModel):
    name: Optional[str] = None
    workspace_root: Optional[str] = None
    repo_owner: Optional[str] = None
    repo_name: Optional[str] = None
    default_branch: Optional[str] = None
    board_slug: Optional[str] = None


class FeatureCreate(SQLModel):
    project_id: int
    title: str
    module: Optional[str] = None
    priority: str = "M"


class FeatureStatusUpdate(SQLModel):
    status: str


class FeaturePlanRequest(SQLModel):
    approved_by_human: bool = False  # explicit H1 confirmation only; H2 stays pending
    reviewer_name: Optional[str] = None


class FeaturePlanGateApprove(SQLModel):
    reviewer_name: str  # human identity required; empty rejected, no anonymous auto-approval


class DocumentCreate(SQLModel):
    project_id: int
    stage: str = "00"
    title: str
    path: Optional[str] = None
    owner: Optional[str] = None
    content_md: str = ""


class DocumentUpdate(SQLModel):
    title: Optional[str] = None
    path: Optional[str] = None
    owner: Optional[str] = None
    content_md: Optional[str] = None


class DocumentStatusUpdate(SQLModel):
    status: str


class FeatureReviewRequest(SQLModel):
    reviewer_name: str  # explicit human identity; empty rejected


class TaskArtifactCreate(SQLModel):
    task_id: str  # Hermes Kanban card ref only; no duplicate task table
    project_id: Optional[int] = None
    commit_sha: Optional[str] = None
    diff_path: Optional[str] = None
    test_log: Optional[str] = None
    pipeline_url: Optional[str] = None
    coverage: Optional[float] = Field(default=None, ge=0, le=100)


class DocApproveCreate(SQLModel):
    reviewer_name: str
    decision: str = "approved"  # approved/rejected


class TaskArtifact(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    task_id: str = Field(index=True)  # Hermes card reference, not duplicated
    project_id: Optional[int] = Field(default=None, index=True)
    commit_sha: Optional[str] = None
    diff_path: Optional[str] = None
    test_log: Optional[str] = None
    pipeline_url: Optional[str] = None
    coverage: Optional[float] = None
    evidence_status: str = "incomplete"  # complete only when all required evidence present
    missing_json: str = "[]"
    created_at: datetime = Field(default_factory=utcnow)


class FeatureHistory(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    feature_id: int = Field(index=True)
    action: str = Field(index=True)  # reviewed/status_change/dispatch_requested
    actor: Optional[str] = None
    previous_status: Optional[str] = None
    new_status: Optional[str] = None
    detail_json: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class DocVersion(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    doc_id: int = Field(index=True)
    version: int
    status: str
    content_md: str = ""
    approver: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class DocApproval(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    doc_id: int = Field(index=True)
    version: int
    reviewer_name: str
    decision: str  # approved/rejected
    created_at: datetime = Field(default_factory=utcnow)


class ProjectMemberCreate(SQLModel):
    member_name: str
    role: str = "viewer"


class VaultSecretStore(SQLModel):
    name: str
    value: str


class ProjectMember(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    member_name: str = Field(index=True)  # human identity matching gate reviewer_name
    role: str = "viewer"  # admin/approver/dev/viewer; staging registry, app enforces gates
    created_at: datetime = Field(default_factory=utcnow)


class VaultSecret(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)  # env/Vault secret label; ciphertext only
    ciphertext: str = ""  # Fernet token base64; plaintext never stored/echoed
    created_at: datetime = Field(default_factory=utcnow)


class NotificationSubCreate(SQLModel):
    platform: str
    chat_id: str
    user_id: Optional[str] = None
    task_id: Optional[str] = None


class JobQueueCreate(SQLModel):
    job_type: str


class NotificationSub(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    platform: str = Field(index=True)  # feishu/kanban subscription only; no delivery claim
    chat_id: str = Field(index=True)
    user_id: Optional[str] = None
    task_id: Optional[str] = Field(default=None, index=True)  # Hermes card ref only
    owner_profile: Optional[str] = None  # named adapter rule: notify owner stays empty unless verified
    last_event: str = ""
    cursor: int = 0
    created_at: datetime = Field(default_factory=utcnow, index=True)


class JobQueue(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    job_type: str = Field(index=True)  # compress/prompt_optimize/commit_message
    status: str = "queued"  # queued/running/done/failed/cancelled; no runner claim
    retry_count: int = 0
    cancel_requested: bool = False
    payload_json: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class AuditLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    actor: str = "anonymous"
    role: Optional[str] = None
    action: str = Field(index=True)
    target_type: str = ""
    target_id: Optional[int] = None
    detail_json: str = ""
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Account(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)  # normalized lowercase product login identity
    password_hash: str = ""  # PBKDF2-HMAC-SHA256 encoded string only; plaintext never stored
    nickname: str = ""  # required at registration API layer
    phone: Optional[str] = None  # optional
    email: Optional[str] = None  # optional
    created_at: datetime = Field(default_factory=utcnow)


class AccountSession(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    account_id: int = Field(index=True)
    token_hash: str = Field(index=True, unique=True)  # sha256(cookie token); raw bearer only client-side
    expires_at: datetime = Field(index=True)
    created_at: datetime = Field(default_factory=utcnow)


class AccountCreate(SQLModel):
    username: str
    password: str
    nickname: str
    phone: Optional[str] = None
    email: Optional[str] = None


class AccountLogin(SQLModel):
    username: str
    password: str


class RoleTemplate(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)  # commander/dev-ray/product-manager/dev-master/test-master/code-reviewer/ci-runner
    name: str
    role_description: str = ""
    skills_json: str = "[]"
    tools_json: str = "[]"
    mcp_json: str = "[]"  # desired MCP names; provisioning actual server is explicit later
    version: int = 1
    updated_at: datetime = Field(default_factory=utcnow)
    created_at: datetime = Field(default_factory=utcnow)


class RoleTemplateUpdate(SQLModel):
    name: Optional[str] = None
    role_description: Optional[str] = None
    skills: Optional[list[str]] = None
    tools: Optional[list[str]] = None
    mcp_servers: Optional[list[str]] = None


class ProjectUpload(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    uploader_account_id: Optional[int] = Field(default=None, index=True)  # None=legacy anonymous staging
    filename: str = ""  # safe basename only; never raw traversal path
    rel_path: str  # workspace-relative uploads/<sha12>/<safe name>
    sha256: str = Field(index=True)
    size: int = 0
    mime_type: str = ""
    kind: str = "doc"  # doc/image
    text_status: str = "unavailable"  # ok/image_path/extract_unavailable
    extracted_text: str = ""  # pypdf/docx/txt actual extraction; image uses path+vision_analyze
    extract_reason: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class ProjectChatMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    account_id: Optional[int] = Field(default=None, index=True)
    message_text: str  # user message only; Hermes assistant正文 intentionally not copied
    upload_ids_json: str = "[]"
    leader_profile: Optional[str] = None  # real project leader Hermes namespace
    session_id: Optional[str] = Field(default=None, index=True)  # CLI usage-file session id for resume
    role: str = "user"
    created_at: datetime = Field(default_factory=utcnow)


class ProjectChatReply(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    user_message_id: Optional[int] = Field(default=None, index=True)  # links the persisted user turn
    agent_profile_code: str = Field(index=True)  # selected project roster code, not global id
    hermes_profile: Optional[str] = None  # actual profile used for the CLI bridge
    answer_text: str = ""  # assistant body persisted only after a successful verified call
    session_id: Optional[str] = Field(default=None, index=True)
    usage_json: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class ProjectEnvironment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True, unique=True)  # one explicit environment record per project
    description_md: str = ""
    git_url: Optional[str] = None  # sanitized remote only; no embedded credentials
    constraints_md: str = ""
    database_kind: Optional[str] = None  # sqlite/postgres/mysql; registry label only
    database_url: Optional[str] = None  # host/db path without plaintext password
    database_user: Optional[str] = None
    db_password_env: Optional[str] = None  # env-var name only; secret value never stored
    frontend_type: str = "vue3"
    frontend_directory: Optional[str] = None
    frontend_stack: str = "Vue3/Vite/Tailwind"
    frontend_port: Optional[int] = None
    backend_type: str = "fastapi"
    backend_directory: Optional[str] = None
    backend_jdk_version: Optional[str] = None  # only when backend_type declares Java/JDK
    backend_root_package: Optional[str] = None
    backend_runtime_context: Optional[str] = None
    backend_stack: str = "FastAPI/Uvicorn/SQLite"
    backend_log_path: Optional[str] = None
    backend_port: Optional[int] = None
    runtime_host: str = "127.0.0.1"  # local address only; probe status never fabricated
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class ProjectAgentBinding(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    agent_profile_id: int = Field(index=True, unique=True)  # roster record; never a Hermes namespace
    bound_account_id: Optional[int] = Field(default=None, index=True)  # owner account by default
    soul_md: str = ""  # selected member SOUL; stored separately to avoid altering legacy rows
    created_at: datetime = Field(default_factory=utcnow)


class GitOperation(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    actor_account_id: Optional[int] = Field(default=None, index=True)  # owner performing fetch/pull
    action: str  # init/fetch/pull/status/log/diff (write actions are recorded)
    branch: str = "main"
    remote_url: Optional[str] = None  # SSH443 URL without embedded credentials
    result_status: str = "failed"  # ok/failed/timeout/no_git/unavailable
    head_sha: Optional[str] = None  # verified rev-parse after successful fetch/pull
    output_summary: str = ""  # capped CLI stdout evidence; never token/secret dump
    error_class: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)


class ProjectAccess(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    agent_profile_code: str = Field(index=True)  # roster code, not Hermes namespace
    write_scope: str = "project"  # project|none; owner account remains the hard boundary
    created_at: datetime = Field(default_factory=utcnow)



def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session


FEATURE_STATUSES = {"待审查", "待派发", "开发中"}
DOC_STAGES = {f"{i:02d}" for i in range(9)}
DOC_STATUSES = {"draft", "review", "published"}
