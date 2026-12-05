"""C9@5: C9@4 plus an "undetermined" state for changes whose evidence is missing (opt-in).

Experimental and not for official runs (pending Areej): bundles get C9@5 only when a collect
request asks for it (`collect-frozen --c9-rule-version 5`, hidden). Every other bundle keeps
its own C9 version, so stored verdicts replay unchanged.

Each changed non-test function (test files as in C9@4, `schema.test_paths.is_test_path`) gets
one state:

- undetermined: no PR commit is attributed to it, or a commit attributed to it is not in the
  bundle; or none of its keys explains it and one of them has no criteria, no ranking rows, or
  top-5 matches whose criterion's provenance is absent. Never a pass, never a flag.
- unexplained (a): its commits are known and none carries a work-item key (as C9@4).
- explained: a commit that touched it carries key K and it is a usable top-5 candidate for a
  criterion of K whose provenance is present (as C9@4, which did not check provenance). A match
  the gate did not accept is still an unverified suggestion (PROVISIONAL).
- unexplained (b): keyed, its keys' criteria have provenance and were ranked, and it is not a
  usable top-5 candidate of any of them (as C9@4).

Outcome: VIOLATED (severity capped at review) if any function is unexplained, even when others
are undetermined; else INSUFFICIENT_EVIDENCE, required, if any is undetermined (so the verdict is
UNKNOWN, never PASS); else SATISFIED. The precedence and `required` are pending Areej.
"""

from __future__ import annotations

from codeatlas.evaluate.links import usable_candidates
from codeatlas.evaluate.rules.base import Severity, severity
from codeatlas.evaluate.rules.c9_unexplained_change import REQUIRED_EVIDENCE, _commit_key_index
from codeatlas.schema import (
    CaseId,
    CheckResult,
    Criterion,
    EvidenceBundle,
    Policy,
    SemanticCandidate,
    TraceLink,
)
from codeatlas.schema.test_paths import is_test_path

CASE: CaseId = "C9"
VERSION = "5"
# The C9 versions a collect request may choose; "4" is the default and the only official one.
SELECTABLE_VERSIONS = ("4", "5")
CUTOFF_SOURCE = "frozen_cutoff_snapshot"
_SHOWN = 3


class C9EvidenceAware:
    case: CaseId = CASE
    version: str = VERSION
    required_evidence: tuple[str, ...] = REQUIRED_EVIDENCE

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        rule_severity: Severity = severity(policy, CASE, "review")
        if rule_severity == "block":  # C9 stays advisory, as C9@3/4
            rule_severity = "review"
        non_test = [
            ce for ce in bundle.changed if ce.entity_id is not None and not is_test_path(ce.file)
        ]
        if not non_test:
            return CheckResult(
                case=CASE,
                outcome="NOT_APPLICABLE",
                severity="none",
                required=False,
                message="No non-test code entities changed in this PR.",
                evidence_ids=[],
            )
        commit_keys = _commit_key_index(bundle.work_items)
        known_commits = {c.sha for c in bundle.commits}
        criteria = {c.criterion_id: c for c in bundle.criteria}

        unexplained: list[tuple[str, str]] = []  # (entity, reason)
        undetermined: list[tuple[str, str]] = []  # (entity, reason)
        explained: list[tuple[str, str]] = []  # (entity, detail with provenance)
        unverified = 0
        evidence: set[str] = set()
        flagged_ids: set[str] = set()
        for ce in non_test:
            entity = ce.entity_id
            if entity is None:
                continue
            if not ce.commit_shas:
                undetermined.append((entity, f"{entity} (no PR commit is attributed to it)"))
                flagged_ids.add(ce.evidence_id)
                continue
            missing = sorted(sha for sha in ce.commit_shas if sha not in known_commits)
            if missing:
                shown = ", ".join(sha[:12] for sha in missing)
                undetermined.append((entity, f"{entity} (commit {shown} is not in the bundle)"))
                flagged_ids.add(ce.evidence_id)
                continue
            sha_keys = {sha: commit_keys.get(sha, set()) for sha in ce.commit_shas}
            keys: set[str] = set().union(*sha_keys.values())
            if not keys:
                unexplained.append(
                    (entity, f"all {len(ce.commit_shas)} commit(s) had no work-item key")
                )
                flagged_ids.add(ce.evidence_id)
                continue
            matches = _top5(bundle, entity, keys)
            backed = [c for c in matches if _provenance(bundle, criteria.get(c.criterion_id))]
            accepted = [c for c in backed if c.gate == "accept"]
            if backed:
                best = min(accepted or backed, key=lambda c: (c.fused_rank, c.criterion_id))
                criterion = criteria[best.criterion_id]
                supporting = sorted(
                    sha for sha, found in sha_keys.items() if criterion.key in found
                )
                evidence.add(ce.evidence_id)
                evidence.update(f"git:commit:{sha}" for sha in supporting)
                if not accepted:
                    unverified += 1
                explained.append(
                    (
                        entity,
                        f"{entity} (criterion {best.criterion_id}, "
                        f"{_provenance(bundle, criterion)}; fused rank {best.fused_rank}, gate "
                        f"{best.gate or 'not recorded'}"
                        + ("" if accepted else ", suggestion not accepted")
                        + f"; commit {', '.join(sha[:12] for sha in supporting)})",
                    )
                )
                continue
            gaps = _evidence_gaps(bundle, sorted(keys), matches)
            if gaps:
                undetermined.append((entity, f"{entity} ({'; '.join(gaps)})"))
            else:
                unexplained.append(
                    (
                        entity,
                        f"entity not in top-5 semantic candidates for any criterion of "
                        f"{sorted(keys)}",
                    )
                )
            flagged_ids.add(ce.evidence_id)

        provenance = _summary("explained", explained)
        if unexplained:
            preview = ", ".join(f"{eid} ({reason[:40]}â€¦)" for eid, reason in unexplained[:_SHOWN])
            more = f" (+{len(unexplained) - _SHOWN} more)" if len(unexplained) > _SHOWN else ""
            return CheckResult(
                case=CASE,
                outcome="VIOLATED",
                severity=rule_severity,
                required=False,
                message=(
                    f"{len(unexplained)} changed entity(ies) flagged by the advisory traceability "
                    f"heuristic: {preview}{more}"
                    + _summary("undetermined (evidence missing)", undetermined)
                    + provenance
                ),
                evidence_ids=sorted(evidence | flagged_ids),
            )
        if undetermined:
            return CheckResult(
                case=CASE,
                outcome="INSUFFICIENT_EVIDENCE",
                severity=rule_severity,
                required=True,
                message=(
                    f"UNDETERMINED: {len(undetermined)} of {len(non_test)} changed non-test "
                    "entities cannot be judged because their evidence is missing or incomplete"
                    + _summary("undetermined", undetermined)
                    + provenance
                ),
                evidence_ids=sorted(evidence | flagged_ids),
            )
        if unverified:
            message = (
                f"PROVISIONAL: all {len(non_test)} changed non-test entities have a ticket key "
                f"AND a semantic match with recorded provenance, but {unverified} rest only on an "
                "unverified semantic suggestion. Suggestions are not confirmed traceability"
            )
        else:
            message = (
                f"All {len(non_test)} changed non-test entities have a ticket key AND an accepted "
                "semantic match with recorded provenance"
            )
        return CheckResult(
            case=CASE,
            outcome="SATISFIED",
            severity="none",
            required=False,
            message=message + provenance,
            evidence_ids=sorted(evidence),
        )


def _top5(bundle: EvidenceBundle, entity_id: str, keys: set[str]) -> list[SemanticCandidate]:
    """Usable top-5 candidates for `entity_id` under `keys` (the eligibility of C9@4)."""
    return [
        c
        for c in usable_candidates(bundle.candidates)
        if c.entity_id == entity_id
        and c.fused_rank <= 5
        and not all(r is None for r in (c.bm25_rank, c.dense_rank, c.codet5_rank))
        and c.criterion_id.split(":")[0] in keys
    ]


def _provenance(bundle: EvidenceBundle, criterion: Criterion | None) -> str | None:
    """Where the criterion's text came from, or None if that is not recorded in the bundle."""
    if criterion is None:
        return None
    if criterion.source == CUTOFF_SOURCE:
        snapshots = bundle.frozen_jira_cutoff or {}
        if (
            criterion.cutoff is None
            or not criterion.text_sha256
            or criterion.timeline_complete is not False
            or criterion.key not in snapshots
        ):
            return None
        return (
            f"cutoff snapshot {criterion.cutoff.isoformat()}, text sha256 "
            f"{criterion.text_sha256[:12]}, edit timeline incomplete"
        )
    if criterion.source is None and any(
        v.key == criterion.key and v.version_no == criterion.version_no for v in bundle.versions
    ):
        return f"requirement version v{criterion.version_no}"
    return None


def _evidence_gaps(
    bundle: EvidenceBundle, keys: list[str], matches: list[SemanticCandidate]
) -> list[str]:
    """Why a keyed entity that nothing explains cannot be called unexplained (empty: it can)."""
    gaps = []
    for key in keys:
        own = {c.criterion_id for c in bundle.criteria if c.key == key}
        if not own:
            gaps.append(f"{key} has no criteria in the bundle")
        elif not any(c.criterion_id in own for c in bundle.candidates):
            gaps.append(f"{key}'s criteria were not ranked")
    for match in matches:  # a top-5 match that only lacks provenance
        gaps.append(f"criterion {match.criterion_id} has no recorded provenance")
    return sorted(set(gaps))


def _summary(label: str, items: list[tuple[str, str]]) -> str:
    """`. N label: first three details (+M more)`, or "" when there are none."""
    if not items:
        return ""
    shown = "; ".join(detail for _, detail in sorted(items)[:_SHOWN])
    more = f" (+{len(items) - _SHOWN} more)" if len(items) > _SHOWN else ""
    return f". {len(items)} {label}: {shown}{more}"
