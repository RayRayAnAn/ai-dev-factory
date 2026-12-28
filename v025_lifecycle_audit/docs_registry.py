"""M1 docs-registry: read repo `docs/` inventory, verify stage dirs and file names.

Static Markdown inputs only; this module never writes to the docs tree (B1).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from .contract import (
    DOC_FILENAME_RE,
    DOCS_ROOT_RELATIVE,
    REQUIRED_DOCS,
    STAGE_PREFIXES,
)


@dataclass
class DocsInventory:
    docs_root: str | None = None
    stage_dirs_present: list[str] = field(default_factory=list)
    missing_stages: list[str] = field(default_factory=list)
    required_files: dict[str, dict[str, object]] = field(default_factory=dict)
    missing_required_files: list[str] = field(default_factory=list)
    bad_filenames: list[str] = field(default_factory=list)

    @property
    def is_complete(self) -> bool:
        return (
            self.docs_root is not None
            and not self.missing_stages
            and not self.missing_required_files
            and not self.bad_filenames
        )

    def evidence(self) -> dict[str, object]:
        return {
            "docs_root": self.docs_root,
            "stage_dirs_present": list(self.stage_dirs_present),
            "missing_stages": list(self.missing_stages),
            "required_files": dict(self.required_files),
            "missing_required_files": list(self.missing_required_files),
            "bad_filenames": list(self.bad_filenames),
        }


def _sha256_and_size(path: Path) -> dict[str, object]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return {"sha256": digest.hexdigest(), "size_bytes": size}


def scan_docs(project_dir: str | Path) -> DocsInventory:
    """Scan `docs/` under project_dir. Pure read; no writes."""
    root = Path(project_dir).expanduser().resolve()
    docs_root = root / DOCS_ROOT_RELATIVE
    inv = DocsInventory()

    if not docs_root.is_dir():
        inv.missing_stages.extend(f"{p}" for p in STAGE_PREFIXES)
        inv.missing_required_files.extend(REQUIRED_DOCS)
        return inv

    inv.docs_root = str(docs_root)

    for prefix in STAGE_PREFIXES:
        matches = sorted(
            p.name
            for p in docs_root.iterdir()
            if p.is_dir() and p.name.startswith(prefix)
        )
        if matches:
            inv.stage_dirs_present.append(matches[0])
        else:
            inv.missing_stages.append(prefix)

    for rel in REQUIRED_DOCS:
        candidate = docs_root / rel
        if not candidate.is_file():
            inv.missing_required_files.append(rel)
            continue
        if not DOC_FILENAME_RE.match(candidate.name):
            inv.bad_filenames.append(rel)
        inv.required_files[rel] = _sha256_and_size(candidate)

    return inv
