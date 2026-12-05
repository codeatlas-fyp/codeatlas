"""C9@6: C9@4 with only empty touching-commit attribution made unknown.

Explicit opt-in. Ranking/suggestion semantics are delegated unchanged to C9@4.
Known violations dominate missing-attribution occurrences; otherwise missing evidence
is required/insufficient, so it cannot silently clear the advisory finding.
"""

from codeatlas.evaluate.rules.base import severity
from codeatlas.evaluate.rules.c9_unexplained_change import (
    C9LabelledSuggestions,
    _best_candidate,
    _commit_key_index,
)
from codeatlas.schema import ChangedEntity, CheckResult, EvidenceBundle, Policy, TraceLink
from codeatlas.schema.test_paths import is_test_path

MISSING_COMMIT_ATTRIBUTION = "MISSING_COMMIT_ATTRIBUTION"
EXPLICITLY_UNKEYED_COMMIT = "EXPLICITLY_UNKEYED_COMMIT"
ABSENT_FROM_TOP5 = "ABSENT_FROM_TOP5"


class C9AttributionAware(C9LabelledSuggestions):
    version = "6"

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        missing = [
            ce
            for ce in bundle.changed
            if ce.entity_id is not None and not is_test_path(ce.file) and not ce.commit_shas
        ]
        if not missing:
            return super().check(bundle, links, policy)
        known = bundle.model_copy(
            update={"changed": [ce for ce in bundle.changed if ce not in missing]}
        )
        result = super().check(known, links, policy)
        ids = sorted({ce.evidence_id for ce in missing})
        detail = (
            f"{MISSING_COMMIT_ATTRIBUTION}: {len(missing)} changed-entity occurrence(s) "
            "have no attributed PR commit; undetermined, not explicitly unkeyed"
        )
        if result.outcome == "VIOLATED":
            return result.model_copy(
                update={
                    "message": result.message + "; " + detail,
                    "evidence_ids": sorted(set(result.evidence_ids) | set(ids)),
                }
            )
        return CheckResult(
            case="C9",
            outcome="INSUFFICIENT_EVIDENCE",
            required=True,
            severity="review"
            if severity(policy, "C9", "review") == "block"
            else severity(policy, "C9", "review"),
            message=detail + ". Known-attribution subset: " + result.message,
            evidence_ids=sorted(set(result.evidence_ids) | set(ids)),
        )


def occurrence_reason(bundle: EvidenceBundle, ce: ChangedEntity) -> str:
    """Diagnostic only; an occurrence is not an independent unique function."""
    if ce.entity_id is None or is_test_path(ce.file):
        return "OUT_OF_SCOPE"
    if not ce.commit_shas:
        return MISSING_COMMIT_ATTRIBUTION
    index = _commit_key_index(bundle.work_items)
    keys = set().union(*(index.get(sha, set()) for sha in ce.commit_shas))
    if not keys:
        return EXPLICITLY_UNKEYED_COMMIT
    best = _best_candidate(bundle, ce.entity_id, keys, accepted_only=True)
    if best is not None:
        return "EXPLAINED_ACCEPTED"
    if _best_candidate(bundle, ce.entity_id, keys) is None:
        return ABSENT_FROM_TOP5
    return "EXPLAINED_PROVISIONAL"
