"""Stdlib unittest suite for v025_lifecycle_audit (pytest-collectible TestCase).

Fixtures are temp SQLite/docs replicas of the frozen schema (DB plan M2); they
never touch production DBs. These tests assert honest exit codes/error classes,
not coverage — coverage artifact is owned by code-reviewer T4.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from v025_lifecycle_audit.audit_core import audit
from v025_lifecycle_audit.cli_report import main as cli_main
from v025_lifecycle_audit.contract import REQUIRED_DOCS, ROLE_CHAIN
from v025_lifecycle_audit.evidence_reader import open_readonly

APP_SCHEMA = {
    "project": (
        "CREATE TABLE project (id INTEGER PRIMARY KEY, name TEXT NOT NULL, "
        "slug TEXT NOT NULL UNIQUE, workspace_root TEXT NOT NULL, board_slug TEXT, "
        "deleted INTEGER NOT NULL DEFAULT 0)"
    ),
    "feature": (
        "CREATE TABLE feature (id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, "
        "title TEXT NOT NULL, module TEXT, priority TEXT NOT NULL, status TEXT NOT NULL, "
        "reviewed_by TEXT)"
    ),
    "featuretaskdraft": (
        "CREATE TABLE featuretaskdraft (id INTEGER PRIMARY KEY, feature_id INTEGER NOT NULL, "
        "plan_key TEXT NOT NULL, plan_version INTEGER NOT NULL, role_code TEXT NOT NULL, "
        "title TEXT NOT NULL, acceptance_criteria_json TEXT NOT NULL, "
        "dependencies_json TEXT NOT NULL, gate_state TEXT NOT NULL, "
        "dispatch_status TEXT NOT NULL, approved_by_human INTEGER NOT NULL, "
        "reviewer_name TEXT)"
    ),
    "kanbantasklink": (
        "CREATE TABLE kanbantasklink (id INTEGER PRIMARY KEY, feature_id INTEGER NOT NULL, "
        "plan_key TEXT NOT NULL, role_code TEXT NOT NULL, hermes_task_id TEXT NOT NULL UNIQUE, "
        "board_slug TEXT, title TEXT NOT NULL, created_at TEXT NOT NULL, assignee_profile TEXT)"
    ),
    "featureplangatedecision": (
        "CREATE TABLE featureplangatedecision (id INTEGER PRIMARY KEY, "
        "feature_id INTEGER NOT NULL, plan_key TEXT NOT NULL, gate_code TEXT NOT NULL, "
        "decision_key TEXT NOT NULL UNIQUE, reviewer_name TEXT NOT NULL, approved_at TEXT NOT NULL)"
    ),
    "auditlog": (
        "CREATE TABLE auditlog (id INTEGER PRIMARY KEY, actor TEXT NOT NULL, role TEXT, "
        "action TEXT NOT NULL, target_type TEXT NOT NULL, target_id INTEGER)"
    ),
    "document": (
        "CREATE TABLE document (id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, "
        "stage TEXT NOT NULL, title TEXT NOT NULL, path TEXT, status TEXT NOT NULL)"
    ),
}

BOARD_SCHEMA = (
    "CREATE TABLE tasks (id TEXT PRIMARY KEY, title TEXT NOT NULL, assignee TEXT)"
)

TASK_IDS = (
    "t_fixture_devray",
    "t_fixture_pm",
    "t_fixture_devmaster",
    "t_fixture_testmaster",
    "t_fixture_reviewer",
    "t_fixture_ci",
)
TASK_TITLES = (
    "复核架构/spec 与 ADR",
    "拆解 Feature 为可验收子任务",
    "实现 Feature 并自编译连通",
    "单元与验收案例验证",
    "规范审查 + 覆盖率门禁",
    "GitHub hosted CI 门禁",
)
PROFILES = (
    "a1p1v025completedevray2",
    "a1p1v025completeproductmanager3",
    "a1p1v025completedevmaster4",
    "a1p1v025completetestmaster5",
    "a1p1v025completecodereviewer6",
    "a1p1v025completecirunner7",
)


class FixtureCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="v025-audit-")
        root = Path(self.tmp.name)
        self.repo_dir = root / "repo"
        self.app_db = root / "app.db"
        self.board_db = root / "board.db"

        docs_root = self.repo_dir / "docs"
        for prefix in [f"{i:02d}阶段" for i in range(9)]:
            (docs_root / prefix).mkdir(parents=True, exist_ok=True)
        for rel in REQUIRED_DOCS:
            path = docs_root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# fixture doc\n", encoding="utf-8")

        self._build_app_db()
        self._build_board_db()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    # --- fixture builders ------------------------------------------------
    def _build_app_db(self) -> None:
        conn = sqlite3.connect(str(self.app_db))
        try:
            for ddl in APP_SCHEMA.values():
                conn.execute(ddl)
            root = str(self.repo_dir.resolve())
            conn.execute(
                "INSERT INTO project VALUES (1,'V025 Complete Lifecycle',"
                "'v025-complete',?,'v025-complete',0)",
                (root,),
            )
            conn.execute(
                "INSERT INTO feature VALUES "
                "(1,1,'V025 Real Lifecycle E2E','lifecycle','H','开发中','v025owner')"
            )
            deps = {"dev-ray": [], "product-manager": ["dev-ray"],
                    "dev-master": ["product-manager"], "test-master": ["dev-master"],
                    "code-reviewer": ["test-master"], "ci-runner": ["code-reviewer"]}
            for idx, role in enumerate(ROLE_CHAIN, start=1):
                conn.execute(
                    "INSERT INTO featuretaskdraft VALUES "
                    "(?,1,'feature-1-v1',1,?,?,'[\"criterion\"]',?,"
                    "'h1_pending_h2_pending','dispatched_real',1,'v025owner')",
                    (idx, role, TASK_TITLES[idx - 1],
                     json.dumps(deps[role], ensure_ascii=False)),
                )
            conn.execute(
                "INSERT INTO featureplangatedecision VALUES "
                "(1,1,'feature-1-v1','H1','feature-1-v1:H1','v025owner',"
                "'2026-12-25 01:27:24.720155')"
            )
            conn.execute(
                "INSERT INTO featureplangatedecision VALUES "
                "(2,1,'feature-1-v1','H2','feature-1-v1:H2','v025owner',"
                "'2026-12-25 01:27:24.723646')"
            )
            conn.execute(
                "INSERT INTO auditlog VALUES "
                "(1,'v025owner','approver','feature_review','feature',1)"
            )
            conn.execute(
                "INSERT INTO auditlog VALUES "
                "(2,'v025owner','approver','plan_gate_H1','feature',1)"
            )
            conn.execute(
                "INSERT INTO auditlog VALUES "
                "(3,'v025owner','approver','plan_gate_H2','feature',1)"
            )
            for idx, role in enumerate(ROLE_CHAIN, start=1):
                created_at = f"2026-12-25 01:27:{26 + idx:02d}.000001"
                conn.execute(
                    "INSERT INTO kanbantasklink VALUES "
                    "(?,1,'feature-1-v1',?,?,'v025-complete',?,?,?)",
                    (idx, role, TASK_IDS[idx - 1], TASK_TITLES[idx - 1],
                     created_at, PROFILES[idx - 1]),
                )
            conn.commit()
        finally:
            conn.close()

    def _build_board_db(self) -> None:
        conn = sqlite3.connect(str(self.board_db))
        try:
            conn.execute(BOARD_SCHEMA)
            for idx, role in enumerate(ROLE_CHAIN):
                conn.execute(
                    "INSERT INTO tasks VALUES (?,?,?)",
                    (TASK_IDS[idx], f"{TASK_TITLES[idx]} [{role}]", PROFILES[idx]),
                )
            conn.execute(
                "INSERT INTO tasks VALUES "
                "('t_fixture_smoke','V025 Worker Completion Smoke [ci-runner]',?)",
                (PROFILES[-1],),
            )
            conn.commit()
        finally:
            conn.close()

    def _run(self):
        return audit(str(self.repo_dir), str(self.app_db), str(self.board_db))

    def _mutate_app(self, sql: str) -> None:
        conn = sqlite3.connect(str(self.app_db))
        try:
            conn.execute(sql)
            conn.commit()
        finally:
            conn.close()

    def _mutate_board(self, sql: str) -> None:
        conn = sqlite3.connect(str(self.board_db))
        try:
            conn.execute(sql)
            conn.commit()
        finally:
            conn.close()

    # --- tests -----------------------------------------------------------
    def test_ok_stale_warn_exit0(self) -> None:
        report = self._run()
        self.assertEqual(report.status, "ok")
        self.assertIsNone(report.error_class)
        self.assertEqual(report.exit_code, 0)
        ids = [c.id for c in report.checks]
        self.assertEqual(ids, ["C1", "C2", "C3", "C4", "C5", "C6", "C7"])
        self.assertEqual(report.checks[6].status, "warn")
        codes = [f.code for f in report.findings]
        self.assertEqual(codes, ["docs_registry_empty", "gate_state_stale"])
        payload = report.to_dict()
        json.dumps(payload, ensure_ascii=False)  # JSON-serializable schema shape
        self.assertEqual(payload["plan_key"], "feature-1-v1")
        self.assertEqual(payload["plan_version"], 1)

    def test_missing_app_db_exit2(self) -> None:
        self.app_db.unlink()
        report = self._run()
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.error_class, "app_db_missing")
        self.assertEqual(report.exit_code, 2)
        self.assertEqual(len(report.checks), 7)

    def test_schema_mismatch_exit2(self) -> None:
        self._mutate_app("DROP TABLE featuretaskdraft")
        report = self._run()
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.error_class, "schema_mismatch")
        self.assertEqual(report.exit_code, 2)

    def test_project_not_found_exit2(self) -> None:
        self._mutate_app("UPDATE project SET slug='other-project'")
        report = self._run()
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.error_class, "project_not_found")
        self.assertEqual(report.exit_code, 2)
        self.assertEqual(report.checks[0].status, "fail")

    def test_phantom_task_id_exit2(self) -> None:
        self._mutate_board("DELETE FROM tasks WHERE id='t_fixture_devmaster'")
        report = self._run()
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.error_class, "contract_violation")
        self.assertEqual(report.exit_code, 2)
        c5 = next(c for c in report.checks if c.id == "C5")
        self.assertEqual(c5.status, "fail")
        self.assertIn("t_fixture_devmaster", c5.evidence["phantom_task_ids"])

    def test_dispatch_partial_exit2(self) -> None:
        self._mutate_app(
            "UPDATE featuretaskdraft SET dispatch_status='dispatch_partial' WHERE id=3"
        )
        report = self._run()
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.error_class, "contract_violation")
        c6 = next(c for c in report.checks if c.id == "C6")
        self.assertEqual(c6.status, "fail")

    def test_missing_required_doc_exit2(self) -> None:
        (self.repo_dir / "docs" /
         REQUIRED_DOCS[0]).unlink()
        report = self._run()
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.error_class, "contract_violation")
        c2 = next(c for c in report.checks if c.id == "C2")
        self.assertEqual(c2.status, "fail")

    # --- T3 test-master additions: acceptance key path + SEC1/SEC2 ----------
    def test_all_c1_to_c6_pass_and_schema_shape(self) -> None:
        report = self._run()
        statuses = {c.id: c.status for c in report.checks}
        self.assertEqual(
            statuses,
            {"C1": "pass", "C2": "pass", "C3": "pass", "C4": "pass",
             "C5": "pass", "C6": "pass", "C7": "warn"},
        )
        payload = report.to_dict()
        self.assertEqual(payload["status"], "ok")
        self.assertNotIn("error_class", payload)
        self.assertEqual(payload["project"]["slug"], "v025-complete")
        self.assertEqual(payload["feature"]["title"], "V025 Real Lifecycle E2E")
        for check in payload["checks"]:
            self.assertIsInstance(check["evidence"], dict)
        json.dumps(payload, ensure_ascii=False)  # serializable frozen shape

    def test_missing_board_db_exit2(self) -> None:
        self.board_db.unlink()
        report = self._run()
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.error_class, "board_db_missing")
        self.assertEqual(report.exit_code, 2)
        self.assertEqual(len(report.checks), 7)

    def test_board_schema_mismatch_exit2(self) -> None:
        self._mutate_board("DROP TABLE tasks")
        report = self._run()
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.error_class, "schema_mismatch")
        self.assertEqual(report.exit_code, 2)

    def test_sec1_readonly_connection_rejects_writes(self) -> None:
        conn = open_readonly(self.app_db, "app_db_missing")
        try:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute(
                    "INSERT INTO auditlog VALUES (99,'x','approver','fake',NULL)"
                )
                conn.commit()
        finally:
            conn.close()

    def test_sec1_audit_leaves_fixture_dbs_unmodified(self) -> None:
        def digest(path: Path) -> str:
            return hashlib.sha256(path.read_bytes()).hexdigest()

        before = (digest(self.app_db), digest(self.board_db))
        self._run()
        after = (digest(self.app_db), digest(self.board_db))
        self.assertEqual(after, before)

    def test_sec2_no_secret_material_read_or_leaked(self) -> None:
        marker = "sk-v025-fake-secret-token"
        (self.repo_dir / ".env").write_text(
            f"OPENAI_API_KEY={marker}\n", encoding="utf-8"
        )
        secrets_dir = self.repo_dir / "vaultsecret"
        secrets_dir.mkdir(parents=True, exist_ok=True)
        (secrets_dir / "token.txt").write_text(marker, encoding="utf-8")
        report = self._run()
        payload = json.dumps(report.to_dict(), ensure_ascii=False)
        self.assertNotIn(marker, payload)
        doc_keys = set(report.checks[1].evidence["required_files"])
        self.assertTrue(doc_keys.issubset(set(REQUIRED_DOCS)))

    def test_cli_exit_codes_0_and_missing_board_db_2(self) -> None:
        argv = [
            "audit", "--project-dir", str(self.repo_dir),
            "--app-db", str(self.app_db), "--board-db", str(self.board_db),
        ]
        self.assertEqual(cli_main(argv), 0)
        self.board_db.unlink()
        self.assertEqual(cli_main(argv), 2)


if __name__ == "__main__":
    unittest.main()
