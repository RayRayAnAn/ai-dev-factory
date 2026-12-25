"""M4 CLI report: argparse surface, JSON/human output, exit code 0/2.

CLI contract (API schema §1):
python -m v025_lifecycle_audit audit --project-dir <repo> \
    --app-db <db> --board-db <db> [--json]
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Sequence
from pathlib import Path

from .audit_core import audit
from .contract import PROJECT_SLUG
from .evidence_reader import EvidenceError, open_readonly
from .report_model import AuditReport


def resolve_board_db(explicit: str | None, app_db_path: str) -> str:
    """Explicit flag > env var > board slug resolved from app DB (API schema §1)."""
    if explicit:
        return str(Path(explicit).expanduser().resolve())
    env_db = os.environ.get("HERMES_KANBAN_DB") or os.environ.get(
        "V025_BOARD_DB"
    )
    if env_db:
        return str(Path(env_db).expanduser().resolve())
    # Derive from the app DB project.board_slug; failures fall through to the
    # audit's honest board_db_missing error_class.
    try:
        conn = open_readonly(app_db_path, "app_db_missing")
        row = conn.execute(
            "select board_slug from project where slug=? and deleted=0 limit 1",
            (PROJECT_SLUG,),
        ).fetchone()
        conn.close()
    except EvidenceError:
        return ""
    if not row or not row[0]:
        return ""
    slug = str(row[0])
    candidate = (
        Path.home() / ".hermes" / "kanban" / "boards" / slug / "kanban.db"
    )
    return str(candidate)


def resolve_app_db(explicit: str | None) -> str:
    """App DB must be explicit or env-provided; never hardcode a fabricated path."""
    if explicit:
        return str(Path(explicit).expanduser().resolve())
    env_db = os.environ.get("APP_DB_PATH") or os.environ.get(
        "V025_APP_DB"
    )
    if env_db:
        return str(Path(env_db).expanduser().resolve())
    return ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="v025_lifecycle_audit",
        description="Read-only evidence audit for feature-1-v1 lifecycle E2E.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    audit_cmd = sub.add_parser(
        "audit",
        help="verify C1-C7 over repo docs + app e2e DB + Hermes board DB",
    )
    audit_cmd.add_argument(
        "--project-dir", default=".", help="repo root (default: current directory)"
    )
    audit_cmd.add_argument(
        "--app-db",
        default=None,
        help="e2e app SQLite path (required; explicit or APP_DB_PATH env)",
    )
    audit_cmd.add_argument(
        "--board-db",
        default=None,
        help="Hermes board SQLite path (explicit > env > project.board_slug)",
    )
    audit_cmd.add_argument(
        "--json", action="store_true", help="emit the frozen JSON report to stdout"
    )
    return parser


def _human_output(report: AuditReport) -> None:
    print(f"status: {report.status}")
    if report.error_class:
        print(f"error_class: {report.error_class}")
    for check in report.checks:
        print(f"[{check.id}] {check.status}: {check.detail}")
    for finding in report.findings:
        print(f"finding [{finding.severity}] {finding.code}: {finding.detail}")
    print(f"generated_at: {report.generated_at}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    app_db_path = resolve_app_db(args.app_db)
    board_db_path = resolve_board_db(args.board_db, app_db_path)
    report = audit(
        project_dir=str(Path(args.project_dir).expanduser().resolve()),
        app_db_path=app_db_path,
        board_db_path=board_db_path,
    )
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        _human_output(report)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
