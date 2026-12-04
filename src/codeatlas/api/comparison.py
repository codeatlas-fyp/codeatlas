"""Compare persisted evaluations without interpreting missing evidence as resolution."""

from typing import Any

from codeatlas.api.cases import Case
from codeatlas.bundle.canonical import canonical_bytes
from codeatlas.bundle.hashing import effective_policy_hash, sha256_hex
from codeatlas.schema import CheckResult


def _finding_change(left: CheckResult | None, right: CheckResult | None) -> str:
    if left is None or right is None:
        return "not_comparable"
    if left.outcome == "INSUFFICIENT_EVIDENCE" or right.outcome == "INSUFFICIENT_EVIDENCE":
        return "not_comparable"
    if left.outcome == "VIOLATED" and right.outcome == "SATISFIED":
        return "resolved"
    if left.outcome == "SATISFIED" and right.outcome == "VIOLATED":
        return "new"
    if left.outcome == right.outcome == "VIOLATED" and left.severity != right.severity:
        return "severity_changed"
    if (
        left.outcome == right.outcome
        and left.severity == right.severity
        and left.required == right.required
        and left.message == right.message
        and sorted(left.evidence_ids) == sorted(right.evidence_ids)
    ):
        return "unchanged"
    return "changed"


def identity_hash(case: Case) -> str:
    """Hash of the identity map the evaluation used (who is who across Jira, git and GitHub)."""
    return sha256_hex(canonical_bytes(case.bundle.identity_map))


def compare_cases(left: Case, right: Case, left_id: str, right_id: str) -> dict[str, Any]:
    a, b = left.bundle, right.bundle
    reasons: list[str] = []

    def source_mode(case: Case) -> str | None:
        prefix = "explicit source mode: "
        modes = {
            note.removeprefix(prefix)
            for note in case.bundle.collection_notes
            if note.startswith(prefix) and note.removeprefix(prefix) in {"live", "fixtures"}
        }
        return next(iter(modes)) if len(modes) == 1 else None

    same_target = (a.change.repo, a.change.pr_number) == (b.change.repo, b.change.pr_number)
    if not same_target:
        reasons.append("Different repository or pull request.")
    if (a.change.base_sha, a.change.head_sha) != (b.change.base_sha, b.change.head_sha):
        reasons.append("Different base or head revision.")
    if a.change.merge_base_sha != b.change.merge_base_sha:
        reasons.append("Different merge-base revision.")
    same_issues = {item.key for item in a.work_items} == {item.key for item in b.work_items}
    if not same_issues:
        reasons.append("Different linked Jira issues.")
    left_mode, right_mode = source_mode(left), source_mode(right)
    if left_mode is None or right_mode is None:
        reasons.append("Source mode is missing or ambiguous for at least one evaluation.")
    elif left_mode != right_mode:
        reasons.append("Different source modes.")
    if effective_policy_hash(a.policy) != effective_policy_hash(b.policy):
        reasons.append("Different effective policy content.")
    if not a.policy_source or not b.policy_source:
        reasons.append("Policy source is missing for at least one evaluation.")
    elif a.policy_source != b.policy_source:
        reasons.append("Different policy sources.")
    if left.verdict.ruleset_version != right.verdict.ruleset_version:
        reasons.append("Different rule versions.")
    # Rules such as C4 and C8 read the identity map, so two evaluations that resolved people
    # differently are not directly comparable even when everything else matches (TECH-015).
    same_identity = identity_hash(left) == identity_hash(right)
    if not same_identity:
        reasons.append("Different identity map content.")
    if not a.identity_map_source or not b.identity_map_source:
        reasons.append("Identity map source is missing for at least one evaluation.")
    elif a.identity_map_source != b.identity_map_source:
        reasons.append("Different identity map sources.")
    if a.collected_at != b.collected_at:
        reasons.append("Different collection cutoffs; external source states may differ.")
    first = {result.case: result for result in left.verdict.results}
    second = {result.case: result for result in right.verdict.results}
    findings = []
    for case in sorted(first.keys() | second.keys()):
        old, new = first.get(case), second.get(case)
        findings.append(
            {
                "case": case,
                "change": (
                    _finding_change(old, new)
                    if (
                        same_target
                        and same_issues
                        and left_mode is not None
                        and left_mode == right_mode
                        and left.verdict.ruleset_version == right.verdict.ruleset_version
                        and same_identity
                    )
                    else "not_comparable"
                ),
                "before": old.model_dump(mode="json") if old else None,
                "after": new.model_dump(mode="json") if new else None,
            }
        )

    def side(case: Case, evaluation_id: str) -> dict[str, Any]:
        bundle = case.bundle
        return {
            "evaluation_id": evaluation_id,
            "bundle_hash": case.summary.bundle_hash,
            "repo": bundle.change.repo,
            "pr_number": bundle.change.pr_number,
            "base_sha": bundle.change.base_sha,
            "head_sha": bundle.change.head_sha,
            "cutoff": bundle.collected_at.isoformat(),
            "source_mode": source_mode(case),
            "merge_base_sha": bundle.change.merge_base_sha,
            "verdict": case.verdict.value,
            "policy_source": bundle.policy_source,
            "policy_hash": effective_policy_hash(bundle.policy),
            "identity_map_source": bundle.identity_map_source,
            "identity_hash": identity_hash(case),
            "ruleset_version": case.verdict.ruleset_version,
            "graph": {"entities": len(bundle.entities), "edges": len(bundle.edges)},
            "semantic": {"criteria": len(bundle.criteria), "candidates": len(bundle.candidates)},
        }

    return {
        "before": side(left, left_id),
        "after": side(right, right_id),
        "directly_comparable": not reasons,
        "limitations": reasons,
        "findings": findings,
        "graph_note": (
            "Legacy graph counts are shown; missing edge provenance prevents "
            "a reliable graph difference."
        ),
        "semantic_note": (
            "Legacy rankings lack gate and corpus provenance; "
            "semantic decisions cannot be compared."
        ),
    }
