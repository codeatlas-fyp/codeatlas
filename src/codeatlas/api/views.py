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
from codeatlas.jobs.service import STAGES, _safe_failure_message, _stage_message
from codeatlas.schema import CheckResult
from codeatlas.schema.types import CaseId, LinkState, Outcome, VerdictValue
from codeatlas.views import (
    LINK_LABELS,
    VERDICT_RULES,
    CheckView,
    EvidenceChip,
    case_detail,
    history_provenance,
    links_view,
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
    # Whether the newest version is approved, as the page shows it. null ("approval unknown")
    # for a frozen key with a cutoff snapshot and no rebuilt versions (UI audit 2.4, GAP-V1).
    latest_approved: bool | None
    versions_label: str  # e.g. "2 versions" or "cutoff snapshot · versions not rebuilt"
    approval_label: str  # "latest approved", "latest not approved" or "approval unknown"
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
    c9_rule_version: Literal["3", "4", "5", "6"] | None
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
                key=r.key,
                versions=r.versions,
                latest_approved=r.latest_approved,
                versions_label=r.versions_label,
                approval_label=r.approval_label,
                frozen_history=frozen_history(bundle, r.key) is not None,
            )
            for r in view.requirements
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


# --- G3: links view ------------------------------------------------------------------------


class RequirementNodeOut(_Out):
    key: str
    versions_label: str


class EntityNodeOut(_Out):
    entity_id: str
    label: str
    location: str | None


class LinkOut(_Out):
    key: str
    criterion_id: str | None
    entity_id: str
    state: LinkState
    state_label: str
    reasons: list[str]
    evidence: list[EvidenceChipOut]


class CandidateOut(_Out):
    rank: int
    entity_id: str
    label: str
    file: str | None
    start_line: int | None
    end_line: int | None
    bm25_rank: int | None
    dense_rank: int | None
    fused_score: float
    state: LinkState  # UNRESOLVED when no trace link exists, as on the page
    state_label: str


class CriterionSuggestionsOut(_Out):
    criterion_id: str
    key: str
    text: str
    source: Literal["frozen_cutoff_snapshot"] | None
    candidates: list[CandidateOut]


class LinksViewV1(_Out):
    schema_version: Literal["links-view-v1"] = "links-view-v1"
    bundle_hash: str
    requirements: list[RequirementNodeOut]
    entities: list[EntityNodeOut]
    links: list[LinkOut]
    state_counts: dict[LinkState, int]
    state_labels: dict[LinkState, str]
    criteria: list[CriterionSuggestionsOut]
    top_k: int
    model_ids: list[str]
    c9_rule_version: Literal["3", "4", "5", "6"] | None
    c9: CheckOut | None
    # Semantic suggestions are never proof; React must say so wherever it shows them.
    suggestions_are_unverified: Literal[True] = True


@router.get("/cases/{bundle_hash}/links/view", response_model=LinksViewV1)
def get_links_view(bundle_hash: str, store: Store) -> LinksViewV1:
    case, links = store.links(bundle_hash)
    view = links_view(case, links)
    sources = {c.criterion_id: c.source for c in case.bundle.criteria}
    results = _raw_results(case.verdict.results)
    return LinksViewV1.model_validate(
        {
            "bundle_hash": bundle_hash,
            "requirements": [{"key": n.node_id, "versions_label": n.sub} for n in view.left],
            "entities": [
                {"entity_id": n.node_id, "label": n.label, "location": n.sub or None}
                for n in view.right
            ],
            "links": [
                {
                    "key": r.key,
                    "criterion_id": r.criterion_id,
                    "entity_id": r.entity,
                    "state": r.state,
                    "state_label": r.state_label,
                    "reasons": r.reasons,
                    "evidence": [_chip(c) for c in r.evidence],
                }
                for r in view.links
            ],
            "state_counts": view.state_counts,
            "state_labels": LINK_LABELS,
            "criteria": [
                {
                    "criterion_id": c.criterion_id,
                    "key": c.key,
                    "text": c.text,
                    "source": sources.get(c.criterion_id),
                    "candidates": [
                        {
                            "rank": row.rank,
                            "entity_id": row.entity_id,
                            "label": row.entity,
                            "file": row.file,
                            "start_line": row.start_line,
                            "end_line": row.end_line,
                            "bm25_rank": row.bm25_rank,
                            "dense_rank": row.dense_rank,
                            "fused_score": row.fused_score,
                            "state": row.state,
                            "state_label": row.state_label,
                        }
                        for row in c.rows
                    ],
                }
                for c in view.criteria
            ],
            "top_k": view.top_k,
            "model_ids": view.model_ids,
            "c9_rule_version": case.bundle.c9_rule_version,
            "c9": _check(view.c9, results) if view.c9 else None,
        }
    )


# --- G5: evaluation stages -----------------------------------------------------------------


FailureAction = Literal[
    "reconnect_jira", "reconnect_github", "check_repository", "refresh_prs", "submit_again", "none"
]

# What the user can do after each failure code, read from the code's own message in
# jobs.service._safe_failure_message. React renders this; it never maps codes itself.
# "none": worker_lost is terminal, and the evaluation_failed fallback names no single action.
FAILURE_ACTIONS: dict[str, FailureAction] = {
    "jira_auth": "reconnect_jira",
    "github_auth": "reconnect_github",
    "repo_fetch": "check_repository",
    "sha_mismatch": "refresh_prs",
    "missing_ref": "refresh_prs",
    "base_not_in_history": "refresh_prs",
    "worker_lost": "none",
    "historical_source_changed": "submit_again",
    "evaluation_failed": "none",
}

# jobs.service has no label for the first and last stage (plan GAP-S1).
_EDGE_STAGE_LABELS = {"queued": "Queued", "complete": "Completed"}
_PROBE = "\x00"


def stage_label(stage: str) -> str:
    """The stage's label from jobs.service._stage_message, without the status suffix."""
    if stage in _EDGE_STAGE_LABELS:
        return _EDGE_STAGE_LABELS[stage]
    return _stage_message(stage, _PROBE).removesuffix(f" {_PROBE}.")


class StageOut(_Out):
    id: str
    label: str


class FailureCodeOut(_Out):
    code: str
    message: str
    action: FailureAction


class EvaluationStagesV1(_Out):
    schema_version: Literal["evaluation-stages-v1"] = "evaluation-stages-v1"
    stages: list[StageOut]
    job_statuses: list[Literal["queued", "running", "succeeded", "failed"]]
    terminal_job_statuses: list[Literal["succeeded", "failed"]]
    event_statuses: list[Literal["queued", "started", "completed", "failed", "recovered"]]
    failure_codes: list[FailureCodeOut]
    # A job can carry a code missing from failure_codes (e.g. one raised by a connector); it
    # then shows this code's message and action.
    fallback_failure_code: Literal["evaluation_failed"] = "evaluation_failed"


@router.get("/evaluation-stages", response_model=EvaluationStagesV1)
def get_evaluation_stages() -> EvaluationStagesV1:
    return EvaluationStagesV1(
        stages=[StageOut(id=s, label=stage_label(s)) for s in STAGES],
        job_statuses=["queued", "running", "succeeded", "failed"],
        terminal_job_statuses=["succeeded", "failed"],
        event_statuses=["queued", "started", "completed", "failed", "recovered"],
        failure_codes=[
            FailureCodeOut(code=code, message=_safe_failure_message(code), action=action)
            for code, action in FAILURE_ACTIONS.items()
        ],
    )
