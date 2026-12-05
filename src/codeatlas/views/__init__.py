"""View models shared by the JSON API and the Jinja pages.

`codeatlas.views.models` holds the authoritative explanation logic (check grouping, deciding
rule, reasons, timeline order, lifecycle identities, trace-link reasons). It was moved here from
`codeatlas.web.views` so that `codeatlas.api` can serialise it without importing `codeatlas.web`.
Nothing in this package may import `codeatlas.web` (import contract K6).
"""

from codeatlas.views.models import (
    CASE_NAMES,
    LINK_LABELS,
    VERDICT_RULES,
    CandidateRow,
    CaseDetailView,
    CheckView,
    CriterionView,
    DiffLine,
    EvidenceChip,
    GraphEdge,
    GraphNode,
    HashGroup,
    LifecycleRow,
    LinkRow,
    LinksView,
    ReplayView,
    RequirementView,
    TimelineEvent,
    VersionBand,
    case_detail,
    chips,
    evidence_index,
    fmt_time,
    hash_groups,
    links_view,
    replay_view,
    requirement_view,
    short,
)

__all__ = [
    "CASE_NAMES",
    "VERDICT_RULES",
    "LINK_LABELS",
    "fmt_time",
    "short",
    "EvidenceChip",
    "evidence_index",
    "chips",
    "CheckView",
    "CaseDetailView",
    "case_detail",
    "TimelineEvent",
    "VersionBand",
    "LifecycleRow",
    "DiffLine",
    "RequirementView",
    "requirement_view",
    "GraphNode",
    "GraphEdge",
    "CandidateRow",
    "CriterionView",
    "LinkRow",
    "LinksView",
    "links_view",
    "HashGroup",
    "hash_groups",
    "ReplayView",
    "replay_view",
]
