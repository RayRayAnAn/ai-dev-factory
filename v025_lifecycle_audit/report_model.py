"""Report model (M4 output contract) per 02-03 API schema.

`AuditReport.to_dict()` emits the frozen JSON shape; `exit_code` is 0 for ok
(warn findings allowed) and 2 for failed. No fabricated pass is representable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CheckResult:
    id: str
    status: str  # pass | fail | warn
    evidence: dict[str, Any]
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "evidence": dict(self.evidence),
            "detail": self.detail,
        }


@dataclass(frozen=True)
class Finding:
    severity: str  # warn | info
    code: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "detail": self.detail,
        }


@dataclass
class AuditReport:
    status: str  # ok | failed
    generated_at: str
    checks: list[CheckResult] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    error_class: str | None = None
    project: dict[str, Any] | None = None
    feature: dict[str, Any] | None = None
    plan_key: str | None = None
    plan_version: int | None = None

    @property
    def exit_code(self) -> int:
        return 0 if self.status == "ok" else 2

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"status": self.status}
        if self.status == "failed":
            data["error_class"] = self.error_class or "contract_violation"
        else:
            if self.project is not None:
                data["project"] = dict(self.project)
            if self.feature is not None:
                data["feature"] = dict(self.feature)
            data["plan_key"] = self.plan_key
            data["plan_version"] = self.plan_version
        data["checks"] = [c.to_dict() for c in self.checks]
        data["findings"] = [f.to_dict() for f in self.findings]
        data["generated_at"] = self.generated_at
        return data


def utc_timestamp() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
