"""Requirement text at a frozen case's decision cutoff, as criteria input (frozen fix, TECH-017).

The adapter boundary between a frozen-case loader and criteria extraction. A loader gives one
`CutoffRequirementText` per Jira key: today `from_v4_snapshot` wraps what
`FrozenJira.fetch_cutoff_snapshot` returns (contract v4); a later loader (Frozen 6) can
implement `CutoffTextSource` directly.

`cutoff_criteria` splits each usable record's text into criteria. It never builds a
`RequirementVersion`, never reads a changelog, and never claims a complete edit timeline:
every criterion carries `source="frozen_cutoff_snapshot"`, the cutoff, the text fingerprint
and `timeline_complete=False`. A record that cannot be used yields no criteria and a reason,
so a missing criterion is never silent.

Verification vs fingerprint: a v4 record is `validated` because the loader read it from
checksummed manifest files and checked its key, cutoff and status. `text_sha256` is the SHA-256
of the stored text: the loader's `text_sha256` when the snapshot has one, otherwise computed
here. Either way it is a provenance fingerprint of exactly which text was split, computed by
CodeAtlas; it is NOT an independent verification against a hash recorded by the case's author.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final, Literal, Protocol

from codeatlas.analyze.criteria import EXTRACTOR_VERSION, split_criteria
from codeatlas.schema import Criterion

CUTOFF_SOURCE: Final = "frozen_cutoff_snapshot"
# Open question Q1 (provisional, for Areej): criterion ids of a cutoff snapshot use ":v1:" so they
# join the case packets (`prepare_case.py --version 1`) and the labels. The 1 is not a historical
# Jira version; `source` and `timeline_complete=False` on each criterion say what it is.
CUTOFF_VERSION_NO: Final = 1
# Open question Q2 (provisional, for Areej): only text reconstructed at the cutoff is used.
# "created_text_only" is the creation text with later edits unknown, so it is not cutoff text.
ALLOWED_TEXT_STATUSES: Final = frozenset({"reconstructed"})
V4_PROVENANCE: Final = "freeze_case.py 4; source={source}"
NOT_RECORDED: Final = "not recorded"


def text_fingerprint(text: str) -> str:
    """SHA-256 of the UTF-8 text: what was split, not proof of where it came from."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CutoffRequirementText:
    """One Jira key's requirement text at the decision cutoff, with its provenance."""

    ticket_key: str
    cutoff: datetime
    text: str | None
    text_sha256: str | None
    text_status: str  # "reconstructed" | "created_text_only" | "unverifiable" | "inaccessible"
    provenance: str
    validated: bool
    timeline_complete: Literal[False] = False
    text_source: str | None = None
    invalid_reason: str | None = None  # why the snapshot could not be used (validated=False)

    def __post_init__(self) -> None:
        if self.timeline_complete is not False:
            raise ValueError("a cutoff snapshot never establishes a complete edit timeline")
        if self.invalid_reason is not None and self.validated:
            raise ValueError("a record with an invalid_reason cannot be validated")
        if self.cutoff.tzinfo is None:
            raise ValueError("cutoff must include a timezone")
        if (self.text is None) != (self.text_sha256 is None):
            raise ValueError("text and text_sha256 must both be set or both be None")
        if self.text is not None and self.text_sha256 != text_fingerprint(self.text):
            raise ValueError("text_sha256 does not match the text")


class CutoffTextSource(Protocol):
    """A frozen-case loader that gives the cutoff requirement text of a key."""

    def cutoff_requirement_text(self, key: str) -> CutoffRequirementText: ...


def from_v4_snapshot(snapshot: Mapping[str, Any]) -> CutoffRequirementText:
    """Wrap one `frozen_jira_cutoff[key]` entry (as `fetch_cutoff_snapshot` returns it).

    Only call it with that loader's output: `validated=True` rests on the loader's checks.
    Extra entries in the mapping (for example a later `history` marker) are ignored.

    Never raises for a malformed text, status or hash: it returns a record with
    `validated=False`, no text and an `invalid_reason`. It raises ValueError only when the
    snapshot has no key or no usable cutoff, because a record cannot exist without them; the
    pipeline turns that into a per-key note.
    """
    key = snapshot.get("key")
    if not isinstance(key, str) or not key:
        raise ValueError("cutoff snapshot has no key")
    cutoff = _cutoff(snapshot.get("cutoff"))
    text = snapshot.get("text")
    status = snapshot.get("text_status")
    source = snapshot.get("text_source")  # the header's `source:` line, when recorded
    recorded_hash = snapshot.get("text_sha256")  # the loader's fingerprint, when present
    provenance = V4_PROVENANCE.format(
        source=source if isinstance(source, str) and source else NOT_RECORDED
    )
    problem = None
    if text is not None and not isinstance(text, str):
        problem = "text is not a string"
    elif not isinstance(status, str):
        problem = "text_status is not a string"
    elif recorded_hash is not None and not isinstance(recorded_hash, str):
        problem = "text_sha256 is not a string"
    elif text is None and recorded_hash is not None:
        problem = "text_sha256 is set but there is no text"
    if problem is None:
        try:
            return CutoffRequirementText(
                ticket_key=key,
                cutoff=cutoff,
                text=text,
                text_sha256=None
                if text is None
                else recorded_hash
                if isinstance(recorded_hash, str)
                else text_fingerprint(text),
                text_status=str(status),
                provenance=provenance,
                validated=True,
                text_source=source if isinstance(source, str) else None,
            )
        except ValueError as error:  # e.g. the stored hash does not match the text
            problem = str(error)
    return CutoffRequirementText(
        ticket_key=key,
        cutoff=cutoff,
        text=None,
        text_sha256=None,
        text_status=status if isinstance(status, str) else "invalid",
        provenance=provenance,
        validated=False,
        invalid_reason=f"malformed snapshot ({problem})",
    )


def _cutoff(value: object) -> datetime:
    """The snapshot's cutoff as an aware datetime; ValueError when missing, garbled or naive."""
    if not isinstance(value, str) or not value:
        raise ValueError("cutoff is missing")
    try:
        cutoff = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("cutoff cannot be parsed") from error
    if cutoff.tzinfo is None:
        raise ValueError("cutoff has no timezone")
    return cutoff


@dataclass(frozen=True)
class CutoffCriteria:
    criteria: list[Criterion] = field(default_factory=list)
    used: dict[str, CutoffRequirementText] = field(default_factory=dict)  # key -> record split
    skipped: dict[str, str] = field(default_factory=dict)  # key -> why it gave no criteria


def unusable_reason(record: CutoffRequirementText) -> str | None:
    """Why a record must not yield criteria, or None."""
    if record.invalid_reason is not None:
        return record.invalid_reason
    if not record.validated:
        return "cutoff text was not validated by the frozen loader"
    if record.text_status not in ALLOWED_TEXT_STATUSES:
        allowed = ", ".join(sorted(ALLOWED_TEXT_STATUSES))
        return f"cutoff text status is {record.text_status} (criteria need: {allowed})"
    if record.text is None or not record.text.strip():
        return "cutoff text is empty"
    return None


def cutoff_criteria(
    records: Iterable[CutoffRequirementText], *, extractor_version: str = EXTRACTOR_VERSION
) -> CutoffCriteria:
    """Split each usable record's text into criteria with provenance; no RequirementVersion."""
    result = CutoffCriteria()
    for record in sorted(records, key=lambda r: r.ticket_key):
        key = record.ticket_key
        reason = unusable_reason(record)
        split: list[Criterion] = []
        if reason is None:
            split = split_criteria(
                requirement_key=key,
                version_no=CUTOFF_VERSION_NO,
                description=record.text or "",
                extractor_version=extractor_version,
                text_source=record.text_source,
            )
            if not split:
                reason = "cutoff text gave no criteria"
        if reason is not None:
            result.skipped[key] = reason
            continue
        result.used[key] = record
        provenance = f"{record.provenance}; text_status={record.text_status}"
        result.criteria.extend(
            Criterion.model_validate(  # validated, so the cutoff is normalised to UTC
                c.model_dump()
                | {
                    "source": CUTOFF_SOURCE,
                    "cutoff": record.cutoff,
                    "text_sha256": record.text_sha256,
                    "timeline_complete": False,
                    "provenance": provenance,
                }
            )
            for c in split
        )
    return result
