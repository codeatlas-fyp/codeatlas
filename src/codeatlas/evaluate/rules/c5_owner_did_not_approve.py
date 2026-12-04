"""C5 — code owner did not approve the head commit (spec §3 case C5, step-10).

Trigger: for each file in the diff, no CODEOWNERS owner has an APPROVED
review whose `commit_id` equals `bundle.change.head_sha`. A stale approval
(APPROVED on an earlier commit, then more commits pushed) does NOT count.

Severity: block (configurable via policy.cases["C5"].severity). This is the
default behaviour — the spec section 3 lists C5 as block.

Edge cases (spec §13 "edge cases"):
    - No CODEOWNERS file at base         → NOT_APPLICABLE
    - CODEOWNERS has no rule for a path  → NOT_APPLICABLE *for that path only*
    - Owner is only the PR author        → INSUFFICIENT_EVIDENCE
    - Owner team can't be expanded       → INSUFFICIENT_EVIDENCE (team expansion
                                           is Saleha's identity map; a bare
                                           team mention we don't recognise
                                           drops to INSUFFICIENT)
    - Owner is an email address          → INSUFFICIENT_EVIDENCE (no GitHub login
                                           to match reviews against)
    - Owner's latest approval has no     → INSUFFICIENT_EVIDENCE, citing that review
      recorded commit (TECH-014)           next to CODEOWNERS

Pure. Reads only the bundle.
"""

from __future__ import annotations

from codeatlas.codeowners import owners_for as _owners_for
from codeatlas.evaluate.rules.base import Severity, severity
from codeatlas.schema import CaseId, CheckResult, EvidenceBundle, Policy, TraceLink

CASE: CaseId = "C5"
VERSION = "2"
REQUIRED_EVIDENCE = ("governance", "reviews", "changed", "commits", "change")


class C5OwnerDidNotApprove:
    case: CaseId = CASE
    version: str = VERSION
    required_evidence: tuple[str, ...] = REQUIRED_EVIDENCE

    def changed_paths(self, bundle: EvidenceBundle) -> list[str]:
        return sorted({ce.file for ce in bundle.changed})

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        rule_severity: Severity = severity(policy, CASE, "block")

        # No CODEOWNERS at base → NOT_APPLICABLE
        if bundle.governance.codeowners_path is None or not bundle.governance.owner_rules:
            return CheckResult(
                case=CASE,
                outcome="NOT_APPLICABLE",
                severity="none",
                required=False,
                message="No CODEOWNERS file at the base commit.",
                evidence_ids=[bundle.governance.evidence_id],
            )

        head_sha = bundle.change.head_sha
        latest_reviews = {}
        for review in sorted(
            bundle.reviews, key=lambda item: (item.submitted_at, item.evidence_id)
        ):
            if review.state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
                latest_reviews[review.reviewer_login.casefold()] = review
        approvers_at_head = {
            login
            for login, review in latest_reviews.items()
            if review.state == "APPROVED" and review.commit_id == head_sha
        }
        # An approval whose commit GitHub did not record may or may not be of the head: it never
        # counts as approval, and where it would decide a path the result is unknown.
        approvers_commit_unknown = {
            login
            for login, review in latest_reviews.items()
            if review.state == "APPROVED" and review.commit_id is None
        }

        pr_author = bundle.pr_author_login.casefold() if bundle.pr_author_login else None

        changed_paths = self.changed_paths(bundle)
        missing: list[tuple[str, list[str]]] = []
        insufficient_reasons: list[str] = []
        # Reviews that decide an INSUFFICIENT_EVIDENCE outcome, cited next to the CODEOWNERS file.
        deciding_review_ids: set[str] = set()
        owned_paths = 0

        for path in changed_paths:
            owners = _owners_for(path, bundle.governance.owner_rules)
            if not owners:
                continue  # NOT_APPLICABLE for this path; keep checking the rest
            owned_paths += 1

            # Author-is-sole-owner → INSUFFICIENT (can't self-approve)
            owner_logins = {
                o.lstrip("@").casefold() for o in owners if o.startswith("@") and "/" not in o
            }
            team_owners = [o for o in owners if o.startswith("@") and "/" in o]
            if pr_author is None:
                insufficient_reasons.append(f"{path}: pull request author is unavailable")
                continue
            # A confirmed independent owner approval satisfies the path even if
            # another listed owner is an unresolved team or email address.
            if (owner_logins & approvers_at_head) - {pr_author}:
                continue
            if team_owners:
                # Team ownership requires identity-map expansion (Saleha's work).
                # Until that lands, teams are always unresolved.
                insufficient_reasons.append(
                    f"{path}: owner team {team_owners[0]} not resolved in identity map"
                )
                continue
            # An email owner has no GitHub login to compare reviews against, so it is
            # unresolved like a team: missing evidence, never a violation.
            email_owners = [o for o in owners if not o.startswith("@")]
            if email_owners:
                insufficient_reasons.append(
                    f"{path}: owner {email_owners[0]} is an email, not resolved to a GitHub login"
                )
                continue
            if owner_logins and owner_logins <= {pr_author}:
                insufficient_reasons.append(
                    f"{path}: only owner(s) {sorted(owner_logins)} authored the PR"
                )
                continue

            # An owner's latest decision is an approval of an unknown commit: decisive, unknown.
            unknown = sorted((owner_logins & approvers_commit_unknown) - {pr_author})
            if unknown:
                deciding_review_ids.update(latest_reviews[login].evidence_id for login in unknown)
                insufficient_reasons.append(
                    f"{path}: approval by {unknown} has no recorded commit, so approval of the "
                    "head is unknown"
                )
                continue

            # Finally, the real check.
            if not (owner_logins & approvers_at_head - {pr_author}):
                missing.append((path, sorted(owner_logins)))

        if missing:
            paths_part = ", ".join(f"{p} (needs one of {owners})" for p, owners in missing[:3])
            evidence_ids = sorted(
                {bundle.governance.evidence_id, *(r.evidence_id for r in bundle.reviews)}
            )
            return CheckResult(
                case=CASE,
                outcome="VIOLATED",
                severity=rule_severity,
                required=False,
                message=(
                    f"Code owner did not approve head {head_sha[:12]} for "
                    f"{len(missing)} path(s): {paths_part}"
                    + (f" (+{len(missing) - 3} more)" if len(missing) > 3 else "")
                ),
                evidence_ids=evidence_ids,
            )

        if insufficient_reasons:
            return CheckResult(
                case=CASE,
                outcome="INSUFFICIENT_EVIDENCE",
                severity="none",
                required=True,
                message="; ".join(insufficient_reasons[:3]),
                evidence_ids=sorted({bundle.governance.evidence_id, *deciding_review_ids}),
            )

        if not owned_paths:
            return CheckResult(
                case=CASE,
                outcome="NOT_APPLICABLE",
                severity="none",
                required=False,
                message="No changed paths have a CODEOWNERS owner.",
                evidence_ids=[bundle.governance.evidence_id],
            )

        return CheckResult(
            case=CASE,
            outcome="SATISFIED",
            severity="none",
            required=False,
            message=f"All owned paths have an owner APPROVED review at head {head_sha[:12]}.",
            evidence_ids=sorted({r.evidence_id for r in bundle.reviews if r.state == "APPROVED"}),
        )


class C5CompleteFileInventory(C5OwnerDidNotApprove):
    """C5 v3 uses the complete Git delta inventory frozen in newer bundles."""

    version = "3"
    required_evidence = (*REQUIRED_EVIDENCE, "changed_files")

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        if bundle.changed_files is None:
            return CheckResult(
                case=CASE,
                outcome="INSUFFICIENT_EVIDENCE",
                severity="none",
                required=True,
                message="Complete changed-file evidence was not collected.",
                evidence_ids=[],
            )
        return super().check(bundle, links, policy)

    def changed_paths(self, bundle: EvidenceBundle) -> list[str]:
        if bundle.changed_files is None:
            raise ValueError("C5 v3 requires a complete changed-file inventory")
        return sorted(
            {path for delta in bundle.changed_files if (path := delta.new_path or delta.old_path)}
        )
