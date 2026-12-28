"""Frozen feature-1-v1 contract constants (architecture v1, H1 reviewer=v025owner).

These are the assertions the audit CLI checks against real evidence. They mirror
architecture §3 (C1–C7), SRS §4/§5 and the DB migration plan table list.
"""

from __future__ import annotations

import re
from typing import Final

PLAN_KEY: Final[str] = "feature-1-v1"
PLAN_VERSION: Final[int] = 1

PROJECT_ID: Final[int] = 1
PROJECT_SLUG: Final[str] = "v025-complete"
PROJECT_NAME: Final[str] = "V025 Complete Lifecycle"
BOARD_SLUG: Final[str] = "v025-complete"

FEATURE_ID: Final[int] = 1
FEATURE_TITLE: Final[str] = "V025 Real Lifecycle E2E"
FEATURE_MODULE: Final[str] = "lifecycle"
FEATURE_PRIORITY: Final[str] = "H"
FEATURE_STATUS_ACTIVE: Final[str] = "开发中"

# Strict, sequential dependency chain (no parallel branches).
ROLE_CHAIN: Final[tuple[str, ...]] = (
    "dev-ray",
    "product-manager",
    "dev-master",
    "test-master",
    "code-reviewer",
    "ci-runner",
)

EXPECTED_DEPENDENCIES: Final[dict[str, tuple[str, ...]]] = {
    "dev-ray": (),
    "product-manager": ("dev-ray",),
    "dev-master": ("product-manager",),
    "test-master": ("dev-master",),
    "code-reviewer": ("test-master",),
    "ci-runner": ("code-reviewer",),
}

DISPATCH_REAL: Final[str] = "dispatched_real"

GATE_CODES: Final[tuple[str, ...]] = ("H1", "H2")
GATE_ACTIONS: Final[dict[str, str]] = {
    "H1": "plan_gate_H1",
    "H2": "plan_gate_H2",
}
GATE_DECISION_PREFIX: Final[str] = f"{PLAN_KEY}:"

STAGE_PREFIXES: Final[tuple[str, ...]] = tuple(f"{i:02d}" for i in range(9))

DOCS_ROOT_RELATIVE: Final[str] = "docs"

# Required docs-spec files, relative to the repo `docs/` root.
REQUIRED_DOCS: Final[tuple[str, ...]] = (
    "01需求分析/01-01产品需求/v025-feature-1-v1-srs.md",
    "02设计阶段/02-01架构设计/v025-feature-1-v1-architecture.md",
    "02设计阶段/02-01架构设计/adr-0001-python-stdlib-evidence-cli.md",
    "02设计阶段/02-01架构设计/adr-0002-readonly-evidence-boundary.md",
    "02设计阶段/02-01架构设计/adr-0003-v025-plan-gates-real-dispatch.md",
    "02设计阶段/02-01架构设计/adr-0004-hosted-ci-only.md",
    "02设计阶段/02-01架构设计/spec-adr-review-v025-feature-1-v1.md",
    "02设计阶段/02-03API设计/v025-feature-1-v1-api-schema.md",
    "02设计阶段/02-02数据库设计/v025-feature-1-v1-db-migration-plan.md",
)

# docs/README.md spec: lowercase English words separated by hyphens, Markdown.
DOC_FILENAME_RE: Final[re.Pattern[str]] = re.compile(
    r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$"
)

# app e2e DB read-only table/column contract (DB migration plan §1).
APP_TABLE_COLUMNS: Final[dict[str, tuple[str, ...]]] = {
    "project": ("id", "name", "slug", "workspace_root", "board_slug"),
    "feature": (
        "id",
        "project_id",
        "title",
        "module",
        "priority",
        "status",
        "reviewed_by",
    ),
    "featuretaskdraft": (
        "id",
        "feature_id",
        "plan_key",
        "plan_version",
        "role_code",
        "title",
        "acceptance_criteria_json",
        "dependencies_json",
        "gate_state",
        "dispatch_status",
        "approved_by_human",
        "reviewer_name",
    ),
    "kanbantasklink": (
        "id",
        "feature_id",
        "plan_key",
        "role_code",
        "hermes_task_id",
        "board_slug",
        "title",
        "created_at",
        "assignee_profile",
    ),
    "featureplangatedecision": (
        "id",
        "feature_id",
        "plan_key",
        "gate_code",
        "decision_key",
        "reviewer_name",
        "approved_at",
    ),
    "auditlog": (
        "id",
        "action",
        "target_type",
        "target_id",
        "actor",
        "role",
    ),
    "document": ("id", "project_id", "stage", "title", "path", "status"),
}

# Hermes board DB (kernel schema): only fields the audit reads.
BOARD_TABLE_COLUMNS: Final[dict[str, tuple[str, ...]]] = {
    "tasks": ("id", "title", "assignee"),
}
