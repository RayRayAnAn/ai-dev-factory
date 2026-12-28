"""Audit orchestration: `audit(project_dir, app_db_path, board_db_path)`.

Pure function over real evidence (ADR-0002). DB failures produce failed reports
with honest error_class; check failures produce exit 2 contract_violation.
Warn findings keep status ok / exit 0 (architecture §3 C7).
"""

from __future__ import annotations

from typing import Any

from .contract import PLAN_KEY, PLAN_VERSION, PROJECT_SLUG
from .docs_registry import scan_docs
from .evidence_reader import EvidenceError, EvidenceReader
from .invariant_engine import evaluate
from .report_model import AuditReport, CheckResult, utc_timestamp

CHECK_IDS = ("C1", "C2", "C3", "C4", "C5", "C6", "C7")


def _as_int(raw: Any) -> int | None:
    """Honest integer parse for DB-sourced plan_version; never coerces None."""
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    try:
        return int(str(raw))
    except (TypeError, ValueError):
        return None


def _blocked_checks(error_class: str, detail: str,
                    docs_check: CheckResult | None) -> list[CheckResult]:
    blocked = [
        CheckResult(check_id, "fail", {"error_class": error_class},
                    f"blocked: {detail}")
        for check_id in CHECK_IDS
    ]
    if docs_check is not None:
        blocked[1] = docs_check  # C2 can still be evaluated from repo docs
    return blocked


def audit(project_dir: str, app_db_path: str, board_db_path: str) -> AuditReport:
    generated_at = utc_timestamp()
    docs_inventory = scan_docs(project_dir)

    reader: EvidenceReader | None = None
    try:
        reader = EvidenceReader(app_db_path, board_db_path)
    except EvidenceError as exc:
        docs_check = None
        if docs_inventory.docs_root is not None:
            from .invariant_engine import check_c2

            docs_check = check_c2(docs_inventory)
        return AuditReport(
            status="failed",
            error_class=exc.error_class,
            generated_at=generated_at,
            checks=_blocked_checks(exc.error_class, exc.detail, docs_check),
        )

    try:
        project = reader.project(PROJECT_SLUG)
        feature = (
            reader.feature(int(project["id"])) if project is not None else None
        )
        drafts = reader.latest_drafts(PLAN_KEY)
        gates = reader.gates(PLAN_KEY)
        auditlogs = (
            reader.gate_auditlogs(int(feature["id"])) if feature is not None else []
        )
        links = reader.links(PLAN_KEY)
        task_ids = [str(row.get("hermes_task_id")) for row in links]
        tasks = reader.tasks_by_ids(task_ids)
        document_count = (
            reader.document_count(int(project["id"])) if project is not None else 0
        )
    finally:
        reader.close()

    checks, findings = evaluate(
        docs=docs_inventory,
        project_dir=project_dir,
        project=project,
        feature=feature,
        drafts=drafts,
        gates=gates,
        auditlogs=auditlogs,
        links=links,
        tasks=tasks,
        document_count=document_count,
    )

    failed = any(c.status == "fail" for c in checks)
    if project is None:
        error_class: str | None = "project_not_found"
    elif failed:
        error_class = "contract_violation"
    else:
        error_class = None

    parsed_versions = [
        v for v in (_as_int(d.get("plan_version")) for d in drafts) if v is not None
    ]
    latest_version = max(parsed_versions) if parsed_versions else PLAN_VERSION
    return AuditReport(
        status="failed" if failed or project is None else "ok",
        error_class=error_class,
        generated_at=generated_at,
        project={
            "id": int(project["id"]),
            "slug": str(project.get("slug")),
            "name": str(project.get("name")),
            "workspace_root": str(project.get("workspace_root")),
        } if project is not None else None,
        feature={
            "id": int(feature["id"]),
            "title": str(feature.get("title")),
            "module": feature.get("module"),
            "priority": str(feature.get("priority")),
            "status": str(feature.get("status")),
            "reviewed_by": feature.get("reviewed_by"),
        } if feature is not None else None,
        plan_key=PLAN_KEY if project is not None else None,
        plan_version=latest_version if project is not None else None,
        checks=checks,
        findings=findings,
    )
