"""C9 — unexplained change (spec §3 case C9, step-13).

Trigger: a changed non-test function or method where EITHER
  (a) every commit that modified it has no work-item key in its message, OR
  (b) the entity is not in top-5 semantic candidates for any criterion of
      any requirement the PR links to.

Severity: review (configurable).

Versions: C9@1 the rule below; C9@2 the same for bundles with a semantic run; C9@3 caps
severity at review (advisory); C9@4 (`C9LabelledSuggestions`) keeps that decision but says which
explanations rest on an unverified semantic suggestion and uses the shared test-file rule.

Pure. Reads only the bundle + the pre-computed TraceLinks (Branch 5
`evaluate/links.py` produces them).
"""

from __future__ import annotations

from codeatlas.evaluate.links import usable_candidates
from codeatlas.evaluate.rules.base import Severity, severity
from codeatlas.schema import (
    CaseId,
    CheckResult,
    EvidenceBundle,
    Policy,
    SemanticCandidate,
    TraceLink,
    WorkItemRef,
)
from codeatlas.schema.test_paths import is_test_path

CASE: CaseId = "C9"
VERSION = "1"
REQUIRED_EVIDENCE = ("changed", "commits", "work_items", "candidates")

_TEST_PATH_PATTERNS = ("tests/", "test_", "_test.py")


class C9UnexplainedChange:
    case: CaseId = CASE
    version: str = VERSION
    required_evidence: tuple[str, ...] = REQUIRED_EVIDENCE

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        rule_severity: Severity = severity(policy, CASE, "review")

        # Entities we care about: changed functions/methods that AREN'T in tests.
        non_test_changes = [
            ce for ce in bundle.changed if ce.entity_id is not None and not _is_test_path(ce.file)
        ]
        if not non_test_changes:
            return CheckResult(
                case=CASE,
                outcome="NOT_APPLICABLE",
                severity="none",
                required=False,
                message="No non-test code entities changed in this PR.",
                evidence_ids=[],
            )

        # Index: for each changed entity, which commits touched it + which keys they carry.
        commit_keys = _commit_key_index(bundle.work_items)
        req_top5 = _entity_in_top5_index(bundle)

        unexplained: list[tuple[str, str, str]] = []  # (entity_id, file, reason)
        for ce in non_test_changes:
            if ce.entity_id is None:
                continue  # unresolved hunks have no entity, skip
            # (a) only modified by keyless commits
            keys_in_touching_commits: set[str] = set()
            for sha in ce.commit_shas:
                keys_in_touching_commits.update(commit_keys.get(sha, set()))
            if not keys_in_touching_commits:
                unexplained.append(
                    (
                        ce.entity_id,
                        ce.file,
                        f"all {len(ce.commit_shas)} commit(s) had no work-item key",
                    )
                )
                continue

            # (b) not in top-5 semantic candidates for any of those keys' requirements
            matches_any_top5 = any(
                ce.entity_id in req_top5.get(key, set()) for key in keys_in_touching_commits
            )
            if not matches_any_top5:
                unexplained.append(
                    (
                        ce.entity_id,
                        ce.file,
                        (
                            f"entity not in top-5 semantic candidates for any "
                            f"criterion of {sorted(keys_in_touching_commits)}"
                        ),
                    )
                )

        if not unexplained:
            return CheckResult(
                case=CASE,
                outcome="SATISFIED",
                severity="none",
                required=False,
                message=(
                    f"All {len(non_test_changes)} changed non-test entities are "
                    "explained by their commit's ticket or by semantic candidates."
                ),
                evidence_ids=[],
            )

        preview = ", ".join(f"{eid} ({reason[:40]}…)" for eid, _, reason in unexplained[:3])
        return CheckResult(
            case=CASE,
            outcome="VIOLATED",
            severity=rule_severity,
            required=False,
            message=(
                f"{len(unexplained)} changed entity(ies) with no linked requirement: {preview}"
                + (f" (+{len(unexplained) - 3} more)" if len(unexplained) > 3 else "")
            ),
            evidence_ids=sorted(
                {
                    ce.evidence_id
                    for ce in non_test_changes
                    if ce.entity_id in {u[0] for u in unexplained}
                }
            ),
        )


class C9SemanticRun(C9UnexplainedChange):
    """Version the gate-aware semantic explanation used for newer bundles."""

    version = "2"


class C9Advisory(C9SemanticRun):
    """Keep the explanation heuristic advisory even for an unvalidated policy object."""

    version = "3"

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        result = super().check(bundle, links, policy)
        if result.outcome != "VIOLATED":
            return result
        return result.model_copy(
            update={
                "severity": "review" if result.severity == "block" else result.severity,
                "message": result.message.replace(
                    "changed entity(ies) with no linked requirement",
                    "changed entity(ies) flagged by the advisory traceability heuristic",
                ),
            }
        )


class C9LabelledSuggestions(C9Advisory):
    """C9@4: C9@3's decision with the shared test-file rule, and uncertainty made visible.

    - A changed function counts as explained only if a commit that touched it carries a Jira
      key AND it is a fused top-5 candidate for a criterion of that key (unchanged logic).
    - The gate never auto-accepts, so such a semantic match is an unverified suggestion. The
      SATISFIED message says so and names the functions whose explanation rests on a suggestion
      that was not accepted, with the criterion, fused rank, gate status and the commits that
      support it.
    - Supporting commits are only the touching commits that carry the selected criterion's own
      requirement key, never every keyed commit that touched the function.
    - Evidence ids list every semantically explained function and its supporting commits,
      whether its match was accepted or not.
    - Test files are recognised by `schema.test_paths.is_test_path` (adds conftest.py), the
      same rule `scripts/prepare_case.py` uses for the case packets' is_test column. This is
      the one place C9@4 can decide differently from C9@3: some paths change from test to
      non-test and back (listed in docs/specs/c9-rule-versions.md and pinned by
      `test_v4_test_file_rule_differs_from_v1_to_v3` in tests/unit/test_c9.py).

    Bundles written with C9@1..3 replay with their own rule, so their verdicts never change.
    """

    version = "4"

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        rule_severity: Severity = severity(policy, CASE, "review")
        if rule_severity == "block":  # C9 stays advisory even for an unvalidated policy
            rule_severity = "review"
        non_test_changes = [
            ce for ce in bundle.changed if ce.entity_id is not None and not is_test_path(ce.file)
        ]
        if not non_test_changes:
            return CheckResult(
                case=CASE,
                outcome="NOT_APPLICABLE",
                severity="none",
                required=False,
                message="No non-test code entities changed in this PR.",
                evidence_ids=[],
            )
        commit_keys = _commit_key_index(bundle.work_items)

        unexplained: list[tuple[str, str]] = []  # (entity_id, reason)
        # explained only by a suggestion the gate did not accept: (entity, detail)
        unverified: list[tuple[str, str]] = []
        evidence: set[str] = set()  # explained entities + their supporting commits
        for ce in non_test_changes:
            if ce.entity_id is None:
                continue
            sha_keys = {sha: commit_keys.get(sha, set()) for sha in ce.commit_shas}
            keys: set[str] = set().union(*sha_keys.values()) if sha_keys else set()
            if not keys:
                unexplained.append(
                    (ce.entity_id, f"all {len(ce.commit_shas)} commit(s) had no work-item key")
                )
                continue
            accepted = _best_candidate(bundle, ce.entity_id, keys, accepted_only=True)
            best = accepted or _best_candidate(bundle, ce.entity_id, keys)
            if best is None:
                unexplained.append(
                    (
                        ce.entity_id,
                        f"entity not in top-5 semantic candidates for any criterion of "
                        f"{sorted(keys)}",
                    )
                )
                continue
            req_key = best.criterion_id.split(":")[0]
            supporting = sorted(sha for sha, found in sha_keys.items() if req_key in found)
            evidence.add(ce.evidence_id)
            evidence.update(f"git:commit:{sha}" for sha in supporting)
            if accepted is None:
                commits = ", ".join(sha[:12] for sha in supporting)
                unverified.append(
                    (
                        ce.entity_id,
                        f"{ce.entity_id} (criterion {best.criterion_id}, fused rank "
                        f"{best.fused_rank}, gate {best.gate or 'not recorded'}; "
                        f"commit {commits}; suggestion not accepted)",
                    )
                )

        if not unexplained:
            if unverified:
                details = "; ".join(d for _, d in sorted(unverified)[:3])
                more = f" (+{len(unverified) - 3} more)" if len(unverified) > 3 else ""
                message = (
                    f"PROVISIONAL: all {len(non_test_changes)} changed non-test entities have a "
                    f"ticket key AND a semantic match, but {len(unverified)} rest only on an "
                    f"unverified semantic suggestion: {details}{more}. Suggestions are not "
                    "confirmed traceability."
                )
            else:
                message = (
                    f"All {len(non_test_changes)} changed non-test entities have a ticket key "
                    "AND an accepted semantic match."
                )
            return CheckResult(
                case=CASE,
                outcome="SATISFIED",
                severity="none",
                required=False,
                message=message,
                evidence_ids=sorted(evidence),
            )

        preview = ", ".join(f"{eid} ({reason[:40]}…)" for eid, reason in unexplained[:3])
        flagged = {eid for eid, _ in unexplained}
        return CheckResult(
            case=CASE,
            outcome="VIOLATED",
            severity=rule_severity,
            required=False,
            message=(
                f"{len(unexplained)} changed entity(ies) flagged by the advisory traceability "
                f"heuristic: {preview}"
                + (f" (+{len(unexplained) - 3} more)" if len(unexplained) > 3 else "")
            ),
            evidence_ids=sorted(
                {ce.evidence_id for ce in non_test_changes if ce.entity_id in flagged}
            ),
        )


def _best_candidate(
    bundle: EvidenceBundle, entity_id: str, keys: set[str], *, accepted_only: bool = False
) -> SemanticCandidate | None:
    """The usable top-5 candidate for `entity_id` under one of `keys` with the best fused rank.

    Uses the same eligibility as `_entity_in_top5_index` (usable, fused rank <= 5, at least one
    ranker placed it), so it is None exactly when that index would not explain the entity.
    `accepted_only` keeps only candidates whose criterion the gate accepted."""
    matches = [
        c
        for c in usable_candidates(bundle.candidates)
        if c.entity_id == entity_id
        and c.fused_rank <= 5
        and not all(r is None for r in (c.bm25_rank, c.dense_rank, c.codet5_rank))
        and c.criterion_id.split(":")[0] in keys
        and (not accepted_only or c.gate == "accept")
    ]
    return min(matches, key=lambda c: (c.fused_rank, c.criterion_id), default=None)


def _is_test_path(path: str) -> bool:
    lower = path.lower()
    return any(p in lower for p in _TEST_PATH_PATTERNS)


def _commit_key_index(refs: list[WorkItemRef]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for ref in refs:
        if ref.commit_sha:
            out.setdefault(ref.commit_sha, set()).add(ref.key)
    return out


def _entity_in_top5_index(bundle: EvidenceBundle) -> dict[str, set[str]]:
    """For each requirement key, the set of entity_ids that are top-5 for one of its criteria."""
    out: dict[str, set[str]] = {}
    for cand in usable_candidates(bundle.candidates):  # gate "abstain" never explains code
        ranks = (cand.bm25_rank, cand.dense_rank, cand.codet5_rank)
        if cand.fused_rank > 5 or all(r is None for r in ranks):
            continue
        req_key = cand.criterion_id.split(":")[0]
        out.setdefault(req_key, set()).add(cand.entity_id)
    return out
