"""M3 invariant-engine: C1–C7 checks over docs inventory + normalized evidence.

Pure functions; no DB writes. Each check returns pass/fail/warn plus real
evidence fields and a deterministic finding set (sorted by code).
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .contract import (
    BOARD_SLUG,
    DISPATCH_REAL,
    EXPECTED_DEPENDENCIES,
    FEATURE_ID,
    FEATURE_MODULE,
    FEATURE_PRIORITY,
    FEATURE_STATUS_ACTIVE,
    FEATURE_TITLE,
    GATE_ACTIONS,
    GATE_CODES,
    PLAN_KEY,
    PLAN_VERSION,
    PROJECT_SLUG,
    ROLE_CHAIN,
)
from .docs_registry import DocsInventory
from .report_model import CheckResult, Finding

_ROLE_SUFFIX_RE = re.compile(r"\s*\[[^\]]+\]\s*$")


def _parse_dt(raw: Any) -> datetime | None:
    if raw is None:
        return None
    text = str(raw).strip().replace(" ", "T")
    try:
        # Python >=3.11 (ADR-0001) parses the ISO 'Z' suffix natively; verified
        # runtime: fromisoformat('...T19:00:04Z') == '...+00:00'. No zero-offset
        # replacement needed (FURB162 unsafe-fix decision recorded in evidence).
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _as_int(raw: Any) -> int | None:
    """Honest integer parse for DB-sourced values; never coerces None."""
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    try:
        return int(str(raw))
    except (TypeError, ValueError):
        return None


def _check(check_id: str, failures: list[str], evidence: dict[str, Any],
           pass_detail: str) -> CheckResult:
    if failures:
        return CheckResult(check_id, "fail", evidence, "; ".join(failures))
    return CheckResult(check_id, "pass", evidence, pass_detail)


def _dependencies(raw: Any) -> tuple[str, ...] | None:
    try:
        parsed = json.loads(str(raw))
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, list) or not all(isinstance(x, str) for x in parsed):
        return None
    return tuple(parsed)


def _normalized_board_title(title: str) -> str:
    """Board titles carry a `[role]` suffix; link rows store the base title."""
    return _ROLE_SUFFIX_RE.sub("", str(title)).strip()


def check_c1(project_dir: str, project: dict[str, Any] | None,
             feature: dict[str, Any] | None) -> CheckResult:
    evidence: dict[str, Any] = {
        "project": project,
        "feature": feature,
        "workspace_root_matches_project_dir": None,
    }
    failures: list[str] = []
    if project is None:
        return _check("C1", ["project slug v025-complete not found"], evidence,
                      "unreachable")
    failures.extend(
        []
        if project.get("slug") == PROJECT_SLUG
        else [f"project slug={project.get('slug')!r} != {PROJECT_SLUG!r}"]
    )
    if project.get("id") != 1:
        failures.append(f"project id={project.get('id')!r} != 1")
    if project.get("board_slug") != BOARD_SLUG:
        failures.append(f"project board_slug={project.get('board_slug')!r} != {BOARD_SLUG!r}")
    workspace_ok = Path(str(project.get("workspace_root"))).expanduser().resolve() == (
        Path(project_dir).expanduser().resolve()
    )
    evidence["workspace_root_matches_project_dir"] = workspace_ok
    if not workspace_ok:
        failures.append("workspace_root does not point to --project-dir")

    if feature is None:
        failures.append("feature row for project not found")
    else:
        expected = {
            "id": FEATURE_ID,
            "title": FEATURE_TITLE,
            "module": FEATURE_MODULE,
            "priority": FEATURE_PRIORITY,
        }
        for key, want in expected.items():
            got = feature.get(key)
            if got != want:
                failures.append(f"feature {key}={got!r} != {want!r}")
        if feature.get("reviewed_by") in (None, ""):
            failures.append("feature reviewed_by empty")

    return _check(
        "C1", failures, evidence,
        f"project {PROJECT_SLUG} + feature id={FEATURE_ID} ({FEATURE_TITLE}) consistent",
    )


def check_c2(docs: DocsInventory) -> CheckResult:
    failures = []
    if docs.docs_root is None:
        failures.append("repo docs/ root not found")
    for prefix in sorted(docs.missing_stages):
        failures.append(f"missing docs stage dir {prefix}")
    for rel in sorted(docs.missing_required_files):
        failures.append(f"missing required doc {rel}")
    for rel in sorted(docs.bad_filenames):
        failures.append(f"filename not lowercase-hyphen markdown: {rel}")
    return _check("C2", failures, docs.evidence(),
                  "docs stages 00-08 + required feature docs present with sha256")


def check_c3(drafts: list[dict[str, Any]]) -> CheckResult:
    evidence: dict[str, Any] = {
        "plan_key": PLAN_KEY,
        "row_count": len(drafts),
        "rows": [],
    }
    failures: list[str] = []
    parsed_versions = [_as_int(d.get("plan_version")) for d in drafts]
    invalid_versions = [
        d.get("plan_version")
        for d, parsed_v in zip(drafts, parsed_versions)
        if parsed_v is None
    ]
    if invalid_versions:
        failures.append(f"plan_version missing/unparseable: {invalid_versions!r}")
    valid_versions = [v for v in parsed_versions if v is not None]
    version: int | None = max(valid_versions) if valid_versions else None
    evidence["latest_plan_version"] = version
    if len(drafts) != 6:
        failures.append(f"latest {PLAN_KEY} draft rows={len(drafts)} != 6")
    if version is not None and version != PLAN_VERSION:
        failures.append(f"latest plan_version={version!r} != {PLAN_VERSION}")
    roles = [str(d.get("role_code")) for d in drafts]
    evidence["roles"] = roles
    if roles != list(ROLE_CHAIN):
        failures.append(f"role order={roles!r} != {list(ROLE_CHAIN)!r}")
    deps_map: dict[str, list[str]] = {}
    for row in drafts:
        role = str(row.get("role_code"))
        parsed = _dependencies(row.get("dependencies_json"))
        deps_map[role] = list(parsed) if parsed is not None else []
        expected = EXPECTED_DEPENDENCIES.get(role, ())
        if parsed != tuple(expected):
            failures.append(
                f"{role} dependencies={deps_map[role]!r} != {list(expected)!r}"
            )
        if str(row.get("title", "")).strip() == "":
            failures.append(f"{role} draft title empty")
        evidence["rows"].append(
            {
                "id": row.get("id"),
                "role_code": role,
                "title": row.get("title"),
                "acceptance_criteria_json": row.get("acceptance_criteria_json"),
                "dependencies_json": list(parsed) if parsed is not None else str(
                    row.get("dependencies_json")
                ),
            }
        )
    evidence["dependencies"] = deps_map
    return _check(
        "C3", failures, evidence,
        f"latest {PLAN_KEY} v{version}: 6 roles in strict chain with matching dependencies",
    )


def check_c4(gates: list[dict[str, Any]],
             auditlogs: list[dict[str, Any]]) -> CheckResult:
    gate_map = {str(g.get("gate_code")): g for g in gates}
    evidence: dict[str, Any] = {
        "gates": {},
        "auditlog_gate_actions": [
            {
                "action": log.get("action"),
                "actor": log.get("actor"),
                "role": log.get("role"),
                "target_type": log.get("target_type"),
                "target_id": log.get("target_id"),
            }
            for log in auditlogs
        ],
    }
    failures: list[str] = []
    for code in GATE_CODES:
        row = gate_map.get(code)
        if row is None:
            failures.append(f"{code} featureplangatedecision missing")
            evidence["gates"][code] = None
            continue
        expected_key = f"{PLAN_KEY}:{code}"
        evidence["gates"][code] = {
            "decision_key": row.get("decision_key"),
            "reviewer_name": row.get("reviewer_name"),
            "approved_at": row.get("approved_at"),
        }
        if str(row.get("reviewer_name") or "").strip() == "":
            failures.append(f"{code} reviewer_name empty")
        if row.get("decision_key") != expected_key:
            failures.append(
                f"{code} decision_key={row.get('decision_key')!r} != {expected_key!r}"
            )
        if _parse_dt(row.get("approved_at")) is None:
            failures.append(f"{code} approved_at missing/unparseable")

    for code, action in GATE_ACTIONS.items():
        matches = [log for log in auditlogs if log.get("action") == action]
        evidence.setdefault("auditlog_by_action", {})[code] = len(matches)
        if not matches:
            failures.append(f"auditlog {action} missing")
            continue
        for log in matches:
            if str(log.get("actor") or "").strip() == "":
                failures.append(f"auditlog {action} actor empty")
            if log.get("role") != "approver":
                failures.append(f"auditlog {action} role={log.get('role')!r} != approver")

    return _check(
        "C4", failures, evidence,
        "H1/H2 decisions by named reviewer + plan_gate_H1/H2 auditlog approver",
    )


def check_c5(links: list[dict[str, Any]], tasks: dict[str, dict[str, Any]],
             gates: list[dict[str, Any]]) -> CheckResult:
    evidence: dict[str, Any] = {
        "link_count": len(links),
        "links": [
            {
                "id": row.get("id"),
                "role_code": row.get("role_code"),
                "hermes_task_id": row.get("hermes_task_id"),
                "board_slug": row.get("board_slug"),
                "title": row.get("title"),
                "assignee_profile": row.get("assignee_profile"),
                "created_at": row.get("created_at"),
            }
            for row in links
        ],
        "board_tasks": {},
        "phantom_task_ids": [],
    }
    failures: list[str] = []
    if len(links) != 6:
        failures.append(f"KanbanTaskLink rows={len(links)} != 6")
    task_ids = [str(row.get("hermes_task_id")) for row in links]
    if len(set(task_ids)) != len(links):
        failures.append("hermes_task_id not unique across links")
    link_roles = [str(row.get("role_code")) for row in links]
    if link_roles != list(ROLE_CHAIN):
        failures.append(f"link role order={link_roles!r} != {list(ROLE_CHAIN)!r}")
    phantom = [tid for tid in task_ids if tid not in tasks]
    evidence["phantom_task_ids"] = phantom
    if phantom:
        failures.append(f"task ids absent from board tasks: {phantom!r}")

    for row in links:
        tid = str(row.get("hermes_task_id"))
        evidence["board_tasks"][tid] = tasks.get(tid)
        profile = str(row.get("assignee_profile") or "")
        if not profile.strip():
            failures.append(f"{tid} assignee_profile empty")
        board_row = tasks.get(tid)
        if board_row is None:
            continue
        normalized = _normalized_board_title(str(board_row.get("title", "")))
        if normalized != str(row.get("title", "")).strip():
            failures.append(
                f"{tid} board title={normalized!r} != link title={row.get('title')!r}"
            )
        if str(board_row.get("assignee", "")) != profile:
            failures.append(
                f"{tid} board assignee={board_row.get('assignee')!r} != {profile!r}"
            )
        if str(row.get("board_slug") or "") != BOARD_SLUG:
            failures.append(f"{tid} link board_slug={row.get('board_slug')!r} != {BOARD_SLUG!r}")

    h2 = next((g for g in gates if str(g.get("gate_code")) == "H2"), None)
    h2_at = _parse_dt(h2.get("approved_at")) if h2 else None
    evidence["h2_approved_at"] = str(h2.get("approved_at")) if h2 else None
    timing_flags: list[bool] = []
    for row in links:
        link_at = _parse_dt(row.get("created_at"))
        if h2_at is None or link_at is None:
            failures.append(f"{row.get('hermes_task_id')} dispatch timing unverifiable")
            continue
        ok = link_at > h2_at
        timing_flags.append(ok)
        if not ok:
            failures.append(f"{row.get('hermes_task_id')} link created before H2 approval")
    evidence["links_created_after_h2"] = (
        all(timing_flags) if timing_flags and len(timing_flags) == len(links) else None
    )

    return _check(
        "C5", failures, evidence,
        "6 unique KanbanTaskLink ids exist on board with matching title/assignee; "
        "created after H2 approval",
    )


def check_c6(drafts: list[dict[str, Any]],
             feature: dict[str, Any] | None) -> CheckResult:
    statuses = [str(d.get("dispatch_status")) for d in drafts]
    evidence: dict[str, Any] = {
        "dispatch_statuses": sorted(set(statuses)),
        "approved_by_human_count": sum(
            1 for d in drafts if bool(d.get("approved_by_human"))
        ),
        "feature_status": feature.get("status") if feature else None,
    }
    failures: list[str] = []
    for row in drafts:
        if str(row.get("dispatch_status")) != DISPATCH_REAL:
            failures.append(
                f"{row.get('role_code')} dispatch_status={row.get('dispatch_status')!r}"
                f" != {DISPATCH_REAL}"
            )
        if not bool(row.get("approved_by_human")):
            failures.append(f"{row.get('role_code')} approved_by_human=false")
        if str(row.get("reviewer_name") or "").strip() == "":
            failures.append(f"{row.get('role_code')} reviewer_name empty")
    if feature is None or feature.get("status") != FEATURE_STATUS_ACTIVE:
        failures.append(
            f"feature status={evidence['feature_status']!r} != {FEATURE_STATUS_ACTIVE!r}"
        )
    return _check(
        "C6", failures, evidence,
        f"all 6 drafts {DISPATCH_REAL} and feature status={FEATURE_STATUS_ACTIVE}",
    )


def check_c7(drafts: list[dict[str, Any]], gates: list[dict[str, Any]],
             document_count: int,
             phantom_task_ids: list[str]) -> tuple[CheckResult, list[Finding]]:
    evidence: dict[str, Any] = {
        "gate_state_by_role": [
            {"role_code": d.get("role_code"), "gate_state": d.get("gate_state")}
            for d in drafts
        ],
        "document_registry_count": document_count,
        "phantom_task_ids": phantom_task_ids,
    }
    findings: list[Finding] = []
    stale_roles = [
        str(d.get("role_code"))
        for d in drafts
        if "pending" in str(d.get("gate_state") or "") and gates
    ]
    evidence["stale_gate_state_roles"] = stale_roles
    if stale_roles:
        findings.append(
            Finding(
                "warn",
                "gate_state_stale",
                "featuretaskdraft.gate_state=h1_pending_h2_pending while H1/H2 "
                "decisions are approved; dispatch-real reads decisions, not gate_state",
            )
        )
    if document_count == 0:
        findings.append(
            Finding(
                "info",
                "docs_registry_empty",
                "document registry is empty; repo docs are present but owner "
                "registry publish remains pending (visibility 404)",
            )
        )

    failures: list[str] = []
    if phantom_task_ids:
        failures.append(f"phantom task ids not on board: {phantom_task_ids!r}")

    if failures:
        status = "fail"
    elif stale_roles:
        status = "warn"
    else:
        status = "pass"
    detail = (
        "; ".join(failures)
        if failures
        else ("stale gate_state warn; dispatch reads decisions" if stale_roles
              else "honesty/stale findings only (no fabricated ids)")
    )
    findings.sort(key=lambda f: f.code)
    return CheckResult("C7", status, evidence, detail), findings


def evaluate(docs: DocsInventory, project_dir: str,
             project: dict[str, Any] | None,
             feature: dict[str, Any] | None,
             drafts: list[dict[str, Any]],
             gates: list[dict[str, Any]],
             auditlogs: list[dict[str, Any]],
             links: list[dict[str, Any]],
             tasks: dict[str, dict[str, Any]],
             document_count: int) -> tuple[list[CheckResult], list[Finding]]:
    checks = [
        check_c1(project_dir, project, feature),
        check_c2(docs),
        check_c3(drafts),
        check_c4(gates, auditlogs),
        check_c5(links, tasks, gates),
        check_c6(drafts, feature),
    ]
    c7, findings = check_c7(drafts, gates, document_count,
                            check_c5_phantom(links, tasks))
    checks.append(c7)
    return checks, findings


def check_c5_phantom(links: list[dict[str, Any]],
                     tasks: dict[str, dict[str, Any]]) -> list[str]:
    return [str(r.get("hermes_task_id")) for r in links
            if str(r.get("hermes_task_id")) not in tasks]
