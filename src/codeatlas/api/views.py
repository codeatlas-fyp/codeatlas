"""Read-only JSON view models for the React application (plan A1: G1, G2, G3, G5).

Each response is an explicit Pydantic model built from the shared view models in
`codeatlas.views`, the same functions the Jinja pages render. Nothing here decides anything:
grouping, ordering, labels, reasons, the deciding rule and identity resolution all come from
`codeatlas.views`; this module only copies them into a typed, versioned shape. Layout values
(SVG paths, x/y positions, CSS grid columns, bar widths) are left out, links are http(s) only,
and an unknown value is null, never false or "".

Every route is a GET. The module must not import `codeatlas.web` (import contract K6).
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from codeatlas.api.cases import CaseError, CaseSummary, frozen_history
from codeatlas.api.routes import Store
from codeatlas.schema import CheckResult
from codeatlas.schema.types import CaseId, Outcome, VerdictValue
from codeatlas.views import (
    VERDICT_RULES,
    CheckView,
    EvidenceChip,
    case_detail,
    history_provenance,
    requirement_view,
)

router = APIRouter(prefix="/api")


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# --- shared --------------------------------------------------------------------------------


class EvidenceChipOut(_Out):
    evidence_id: str
    kind: Literal["Jira", "Commit", "Review", "File", "Code", "Key", "Ref"]
    ref: str
    note: str
    href: str | None  # only http(s) (views._safe_url); anything else is plain text


class CheckOut(_Out):
    case: CaseId
    name: str
    # Raw rule result. null for a check that did not run in this ruleset ("Not run").
    outcome: Outcome | None
    severity: Literal["block", "review", "none"] | None
    required: bool | None
    group: Literal["violated", "unknown", "satisfied", "not_checked"]
    tone: Literal["fail", "review", "unknown", "pass", "muted"]
    outcome_label: str
    severity_label: str
    message: str
    evidence: list[EvidenceChipOut]


class NamedCount(_Out):
    name: str
    count: int


class NamedValue(_Out):
    name: str
    value: str


def _chip(chip: EvidenceChip) -> EvidenceChipOut:
    return EvidenceChipOut.model_validate(
        {
            "evidence_id": chip.evidence_id,
            "kind": chip.kind,
            "ref": chip.ref,
            "note": chip.note,
            "href": chip.href,
        }
    )


def _raw_results(results: list[CheckResult]) -> dict[str, tuple[str, str, bool]]:
    return {r.case: (r.outcome, r.severity, r.required) for r in results}


def _check(view: CheckView, results: dict[str, tuple[str, str, bool]]) -> CheckOut:
    raw = results.get(view.case)
    return CheckOut.model_validate(
        {
            "case": view.case,
            "name": view.name,
            "outcome": raw[0] if raw else None,
            "severity": raw[1] if raw else None,
            "required": raw[2] if raw else None,
            "group": view.group,
            "tone": view.tone,
            "outcome_label": view.outcome_label,
            "severity_label": view.severity_label,
            "message": view.message,
            "evidence": [_chip(c) for c in view.evidence],
        }
    )


# --- G1: case view -------------------------------------------------------------------------


class ChangeOut(_Out):
    repo: str
    pr_number: int
    base_sha: str
    head_sha: str
    merge_base_sha: str


class VerdictRuleOut(_Out):
    index: int  # 1..4, the rows of the verdict truth table
    text: str
    applied: bool


class RequirementRefOut(_Out):
    key: str
    versions: int
    # The page's "latest approved" value, unchanged. It is false (not null) for a key with no
    # stored versions, e.g. every frozen6 key; plan GAP-V1 proposes null there (Areej decides).
    latest_approved: bool | None
    frozen_history: bool


class CaseViewV1(_Out):
    schema_version: Literal["case-view-v1"] = "case-view-v1"
    bundle_hash: str
    summary: CaseSummary
    change: ChangeOut
    verdict: VerdictValue
    verdict_hash: str
    ruleset_version: str
    deciding_rule: int
    rules: list[VerdictRuleOut]
    reason: str
    counts: dict[Literal["all", "violated", "unknown", "satisfied", "not_checked"], int]
    checks: list[CheckOut]
    evidence_counts: list[NamedCount]
    requirements: list[RequirementRefOut]
    policy_source: str | None
    policy_hash: str | None
    identity_map_source: str | None
    c9_rule_version: Literal["3", "4", "5"] | None
    semantic_criteria_source: (
        Literal["frozen_cutoff_snapshot", "requirement_version", "mixed"] | None
    )
    bundle_schema_version: str
    codeatlas_version: str
    model_ids: list[str]
    extractor_versions: list[NamedValue]
    collection_notes: list[str]


# Row of VERDICT_RULES that each verdict value comes from. The view computes the row from the
# results; the stored verdict must agree, or the API refuses to show an inconsistent page.
_RULE_OF_VERDICT: dict[str, int] = {"FAIL": 1, "REVIEW": 2, "UNKNOWN": 3, "PASS": 4}


@router.get("/cases/{bundle_hash}/view", response_model=CaseViewV1)
def get_case_view(bundle_hash: str, store: Store) -> CaseViewV1:
    case = store.get(bundle_hash)
    bundle, verdict = case.bundle, case.verdict
    view = case_detail(case)
    if _RULE_OF_VERDICT[verdict.value] != view.rule_applied:
        raise CaseError("internal_error", "deciding rule disagrees with the stored verdict")
    results = _raw_results(verdict.results)
    return CaseViewV1(
        bundle_hash=bundle_hash,
        summary=case.summary,
        change=ChangeOut.model_validate(bundle.change.model_dump()),
        verdict=verdict.value,
        verdict_hash=verdict.verdict_hash,
        ruleset_version=verdict.ruleset_version,
        deciding_rule=view.rule_applied,
        rules=[
            VerdictRuleOut(index=i, text=text, applied=i == view.rule_applied)
            for i, text in enumerate(VERDICT_RULES, start=1)
        ],
        reason=view.reason,
        counts=view.counts,  # type: ignore[arg-type]
        checks=[_check(c, results) for c in view.checks],
        evidence_counts=[NamedCount(name=k, count=v) for k, v in view.evidence_counts.items()],
        requirements=[
            RequirementRefOut(
                key=key,
                versions=versions,
                latest_approved=approved,
                frozen_history=frozen_history(bundle, key) is not None,
            )
            for key, versions, approved in view.requirements
        ],
        policy_source=bundle.policy_source,
        policy_hash=bundle.effective_policy_hash,
        identity_map_source=bundle.identity_map_source,
        c9_rule_version=bundle.c9_rule_version,
        semantic_criteria_source=bundle.semantic_run.criteria_source
        if bundle.semantic_run
        else None,
        bundle_schema_version=bundle.schema_version,
        codeatlas_version=bundle.codeatlas_version,
        model_ids=list(bundle.model_ids),
        extractor_versions=[
            NamedValue(name=k, value=v) for k, v in bundle.extractor_versions.items()
        ],
        collection_notes=view.notes,
    )


# --- G2: requirement view ------------------------------------------------------------------


class TimelineEventOut(_Out):
    index: int
    at: datetime  # UTC
    at_label: str  # the page's label, e.g. "2025-10-09 04:00 UTC"
    kind: Literal["edit", "status", "approval", "priority", "assignee", "commit", "review"]
    kind_label: str
    title: str
    detail: str
    evidence_id: str | None
    problem: bool  # behind a violated check


class VersionBandOut(_Out):
    version_no: int
    label: str
    approved: bool
    first_event_index: int  # replaces the page's CSS grid columns
    last_event_index: int


class ImplementerOut(_Out):
    name: str
    resolved: bool  # false: the identity map does not know this author; never guessed


class LifecycleRowOut(_Out):
    version_no: int
    window: str
    current: bool
    requester: str
    approved_by: list[str]
    priority: str
    priority_by: str
    assignee: str
    implementers: list[ImplementerOut]


class DiffLineOut(_Out):
    tag: Literal["same", "removed", "added"]
    text: str


class CriterionProvenanceOut(_Out):
    criterion_id: str
    version_no: int
    text: str
    derived_from_description: bool
    source: Literal["frozen_cutoff_snapshot"] | None
    cutoff: datetime | None
    text_sha256: str | None
    timeline_complete: Literal[False] | None
    provenance: str | None


class HistoryProvenanceOut(_Out):
    partial_history: Literal[True]
    author: Literal["unknown"]
    fields: list[str]
    time: str


class RequirementViewV1(_Out):
    schema_version: Literal["requirement-view-v1"] = "requirement-view-v1"
    bundle_hash: str
    key: str
    events: list[TimelineEventOut]
    bands: list[VersionBandOut]
    rows: list[LifecycleRowOut]
    diff: list[DiffLineOut]
    diff_title: str | None
    criteria_now: list[str]
    criteria: list[CriterionProvenanceOut]
    flagged_cases: dict[CaseId, Literal["fail", "review"]]
    unresolved_note: str | None  # text that could not be rebuilt; shown as unresolved
    history_note: str | None  # frozen6 partial-history note
    history_provenance: HistoryProvenanceOut | None


@router.get("/cases/{bundle_hash}/requirements/{key}/view", response_model=RequirementViewV1)
def get_requirement_view(bundle_hash: str, key: str, store: Store) -> RequirementViewV1:
    case = store.requirement(bundle_hash, key)
    view = requirement_view(case, key)
    provenance = history_provenance(case.bundle, key)
    events = []
    for e in view.events:
        if e.at_utc is None:
            raise CaseError("internal_error", "timeline event without a time")
        events.append(
            TimelineEventOut.model_validate(
                {
                    "index": e.index,
                    "at": e.at_utc,
                    "at_label": e.at,
                    "kind": e.kind,
                    "kind_label": e.kind_label,
                    "title": e.title,
                    "detail": e.detail,
                    "evidence_id": e.evidence_id,
                    "problem": e.problem,
                }
            )
        )
    return RequirementViewV1.model_validate(
        {
            "bundle_hash": bundle_hash,
            "key": key,
            "events": events,
            "bands": [
                {
                    "version_no": b.version_no,
                    "label": b.label,
                    "approved": b.approved,
                    "first_event_index": b.col_start - 1,
                    "last_event_index": b.col_end - 2,
                }
                for b in view.bands
            ],
            "rows": [
                {
                    "version_no": r.version_no,
                    "window": r.window,
                    "current": r.current,
                    "requester": r.requester,
                    "approved_by": r.approved_by,
                    "priority": r.priority,
                    "priority_by": r.priority_by,
                    "assignee": r.assignee,
                    "implementers": [
                        {"name": name, "resolved": resolved} for name, resolved in r.implementers
                    ],
                }
                for r in view.rows
            ],
            "diff": [{"tag": d.tag, "text": d.text} for d in view.diff],
            "diff_title": view.diff_title or None,
            "criteria_now": view.criteria_now,
            "criteria": [
                c.model_dump(
                    include={
                        "criterion_id",
                        "version_no",
                        "text",
                        "derived_from_description",
                        "source",
                        "cutoff",
                        "text_sha256",
                        "timeline_complete",
                        "provenance",
                    }
                )
                for c in sorted(case.bundle.criteria, key=lambda c: c.criterion_id)
                if c.key == key
            ],
            "flagged_cases": view.flagged_cases,
            "unresolved_note": view.unresolved_fields_note,
            "history_note": view.history_note,
            "history_provenance": provenance,
        }
    )
