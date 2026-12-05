"""Build synthetic contract-v4 cutoff evidence in a temporary folder (see
tests/fixtures/frozen_cutoff/README.md). All text is invented."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from codeatlas.collect.frozen import FrozenJira

CUTOFF = datetime(2026, 10, 12, 12, 0, tzinfo=UTC)
WIKI_TEXT = (
    "Tidy the module helpers\n"
    "\n"
    "Rename these helpers and keep the old names as aliases:\n"
    " * pkg.mod.alpha\n"
    " * pkg.mod.beta\n"
    " * pkg.mod.gamma"
)
EMPTY_BODY_STATUSES = frozenset({"unverifiable", "inaccessible"})


def write_cutoff_evidence(
    root: Path,
    key: str,
    *,
    text: str = WIKI_TEXT,
    status: str = "reconstructed",
    cutoff: datetime = CUTOFF,
) -> list[str]:
    """Write the two v4 files for `key` under `root/sources`; return their relative paths."""
    sources = root / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    body = "" if status in EMPTY_BODY_STATUSES else text + "\n"
    (sources / f"jira_{key}_at_cutoff.txt").write_text(
        f"key: {key}\nsource: synthetic\ncutoff: {cutoff.isoformat()}\n"
        f"reconstruction_status: {status}\nreconstruction_note: synthetic fixture\n---\n{body}",
        encoding="utf-8",
    )
    unavailable = {
        "reconstruction": "unavailable",
        "value": None,
        "value_id": None,
        "note": "synthetic fixture: no historical field evidence",
        "changes_up_to_cutoff": [],
    }
    state = {
        "key": key,
        "source": "synthetic",
        "cutoff": cutoff.isoformat(),
        "changelog_complete": False,
        "fields": {f: dict(unavailable) for f in ("status", "priority", "assignee", "resolution")},
        "status_category": {"reconstruction": "unavailable", "value": None, "note": "unknown"},
    }
    (sources / f"jira_{key}_state_at_cutoff.json").write_text(json.dumps(state), encoding="utf-8")
    return [f"sources/jira_{key}_at_cutoff.txt", f"sources/jira_{key}_state_at_cutoff.json"]


def snapshot(
    root: Path,
    key: str,
    *,
    text: str = WIKI_TEXT,
    status: str = "reconstructed",
    cutoff: datetime = CUTOFF,
) -> dict[str, Any]:
    """Write the evidence and read it back through the real v4 loader method."""
    listed = set(write_cutoff_evidence(root, key, text=text, status=status, cutoff=cutoff))
    return FrozenJira(root, listed, cutoff, contract_v4=True).fetch_cutoff_snapshot(key)
