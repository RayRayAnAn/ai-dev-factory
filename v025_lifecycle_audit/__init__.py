"""v025_lifecycle_audit — read-only evidence audit CLI for feature-1-v1.

Contract: architecture §3 C1–C7, API schema (02-03), ADR-0002 read-only DB.
The package uses Python stdlib only (ADR-0001).
"""

from .audit_core import audit
from .report_model import AuditReport

__all__ = ["AuditReport", "audit"]
__version__ = "0.1.0"
