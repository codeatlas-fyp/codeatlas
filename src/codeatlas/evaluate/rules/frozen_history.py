"""Frozen C1/C6 decided per requirement key from rebuilt text history (frozen6, TECH-006).

frozen4 (`frozen_cutoff.py`) never decides C1/C6 on a cutoff snapshot. When a frozen run rebuilt a
key's summary/description history (schema-6 marker in `frozen_jira_cutoff[key]["history"]`), this
wrapper runs the unchanged C1/C6 rule on a bundle that holds only that key, then gates the result:

- VIOLATED only when the key's history was rebuilt and a dated edit of that key, after the first
  (C1) or last (C6) commit, is in the evidence. A mail-archive edit must be more than
  `ARCHIVE_MARGIN` after the commit, because the archive time is when the email was sent.
- SATISFIED only when the key's changelog is known to be complete: a REST copy whose frozen state
  says `changelog_complete: true` and whose old values all match (`chain_resolved`). The mail
  archive cannot show that no email was missed.
- The stored bundle holds only the key's dated text edits (change events) and the marker; no
  RequirementVersion or LifecycleFacts is stored for a frozen key (frozen-v4 safeguard).
- INSUFFICIENT_EVIDENCE otherwise, with the reason; the keys are combined last (`combine`).

The C1/C6 definitions and the policy's requirement fields are the original rules' own.
"""

from datetime import datetime, timedelta
from typing import Any

from codeatlas.evaluate.rules.base import (
    KeyResult,
    Rule,
    combine,
    requirement_edits,
    severity,
    work_item_keys,
)
from codeatlas.schema import CheckResult, EvidenceBundle, LifecycleFacts, Policy, TraceLink

D2_OPTION_A = "notification-upper-bound-v1"
HISTORY_SCHEMA = 6
CASES = frozenset({"C1", "C6"})
ARCHIVE_SOURCE = "apache_mail_archive"
REST_SOURCES = frozenset({"jira_rest", "jira_rest_cache"})
# An archived edit is dated by its notification email, which is sent after the edit. Within this
# margin after the commit, the email does not show the edit came after it (D2).
ARCHIVE_MARGIN = timedelta(minutes=10)
_TEXT_FIELDS = frozenset({"summary", "description"})


def history_marker(snapshot: object) -> dict[str, Any] | None:
    """The schema-6 history marker of a cutoff snapshot, or None."""
    if not isinstance(snapshot, dict):
        return None
    history = snapshot.get("history")
    if isinstance(history, dict) and history.get("schema") == HISTORY_SCHEMA:
        return history
    return None


def has_frozen_history(bundle: EvidenceBundle) -> bool:
    """True for frozen bundles collected with the schema-6 text history (frozen6 C1/C6)."""
    snapshots = bundle.frozen_jira_cutoff or {}
    return any(history_marker(snapshot) is not None for snapshot in snapshots.values())


def _key_scoped(bundle: EvidenceBundle, key: str) -> EvidenceBundle:
    """In memory only: one key's work items and text edits, for the unchanged C1/C6 rule.

    The stored bundle holds no RequirementVersion or LifecycleFacts for a frozen key. The rule
    needs a facts entry to know the issue was found, so an empty one is made here and never
    stored: it carries no status, approval or label, and C1/C6 read only its presence. Commits
    are shared.
    """
    edits = [e for e in bundle.change_events if e.key == key]
    found = LifecycleFacts(
        key=key,
        requester_account_id=None,
        approvals=[],
        latest_valid_approval_at=None,
        last_requirement_edit_at=max((e.at for e in edits), default=None),
        priority_changes=[],
        assignee_history=[],
        labels=[],
    )
    return bundle.model_copy(
        update={
            "work_items": [w for w in bundle.work_items if w.key == key],
            "change_events": edits,
            "versions": [],
            "lifecycle": [found],
        }
    )


def _cutoff(snapshot: dict[str, Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(snapshot.get("cutoff")).replace("Z", "+00:00"))
    except ValueError:
        return None


class FrozenHistoryRule:
    """C1 or C6 on frozen evidence, judged key by key (frozen6)."""

    def __init__(self, original: Rule, *, conservative_timing: bool = False):
        if original.case not in CASES:
            raise ValueError(f"frozen6 decides only C1 and C6, not {original.case}")
        self.original = original
        self.conservative_timing = conservative_timing
        self.case = original.case
        self.version = f"{original.version}-frozen6" + ("-d2a" if conservative_timing else "")
        self.required_evidence = original.required_evidence

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        keys = work_item_keys(bundle)
        if not keys or not bundle.commits:
            # No key or no commit: the ordinary rule already answers without any history.
            return self.original.check(bundle, links, policy)
        snapshots = bundle.frozen_jira_cutoff or {}
        results = {key: self._key(bundle, key, snapshots.get(key), policy) for key in keys}
        return combine(self.case, results, severity(policy, self.case, "review"))

    def _key(self, bundle: EvidenceBundle, key: str, snapshot: object, policy: Policy) -> KeyResult:
        history = history_marker(snapshot)
        if history is None or not isinstance(snapshot, dict):
            return _unknown("no rebuilt requirement history for this key")
        if history.get("status") != "rebuilt":
            return _unknown(f"requirement history not rebuilt ({history.get('reason')})")
        problem = _inconsistent(bundle, key, snapshot, history)
        if problem:
            return _unknown(problem)
        if self.conservative_timing and history.get("source") == ARCHIVE_SOURCE:
            # A notification bounds its edit from above only. Frozen archive evidence has
            # no independently verified edit clock or validated lower-bound interval.
            # A late notification therefore cannot prove a post-commit edit (D2 option A).
            return _unknown(
                "archive notification time bounds the edit from above only; "
                "independent edit time and ordering are unknown; archive completeness unproven"
            )
        result = self.original.check(_key_scoped(bundle, key), [], policy).outcome
        if result == "VIOLATED":
            return self._violation(bundle, key, history, policy)
        if result == "SATISFIED":
            gap = _completeness_gap(history)
            if gap:
                return _unknown(f"no edit found, but {gap}")
            return KeyResult("SATISFIED", self._satisfied_reason(), [])
        return _unknown("history incomplete: an unlogged change")

    def _boundary(self, bundle: EvidenceBundle) -> Any:
        pick = min if self.case == "C1" else max
        return pick(bundle.commits, key=lambda c: (c.committed_at, c.sha))

    def _violation(
        self, bundle: EvidenceBundle, key: str, history: dict[str, Any], policy: Policy
    ) -> KeyResult:
        commit = self._boundary(bundle)
        later = [
            e
            for e in requirement_edits(bundle, key, policy)
            if e.at > commit.committed_at and e.evidence_id.startswith(f"jira:{key}:")
        ]
        if history.get("source") == ARCHIVE_SOURCE:
            later = [e for e in later if e.at > commit.committed_at + ARCHIVE_MARGIN]
            if not later:
                return _unknown(
                    "an archived edit email is within "
                    f"{int(ARCHIVE_MARGIN.total_seconds() // 60)} minutes after the commit; the "
                    "email time does not show the edit came after it"
                )
        if not later:  # the scoped rule found an edit this key's evidence does not hold
            return _unknown("the violating edit is not this key's rebuilt history")
        fields = ", ".join(sorted({e.field for e in later}))
        where = "the first commit" if self.case == "C1" else "the last commit"
        return KeyResult(
            "VIOLATED",
            f"{fields} changed {len(later)} time(s) after {where} (rebuilt history)",
            [commit.evidence_id, *(e.evidence_id for e in later)],
        )

    def _satisfied_reason(self) -> str:
        where = "the first commit" if self.case == "C1" else "the last commit"
        return f"no change after {where} in the complete rebuilt history"


def _unknown(reason: str) -> KeyResult:
    return KeyResult("INSUFFICIENT_EVIDENCE", reason, [])


def _inconsistent(
    bundle: EvidenceBundle, key: str, snapshot: dict[str, Any], history: dict[str, Any]
) -> str | None:
    """Why this key's rebuilt evidence contradicts itself, or None."""
    events = [e for e in bundle.change_events if e.key == key]
    source = history.get("source")
    if source != ARCHIVE_SOURCE and source not in REST_SOURCES:
        return f"unknown history source {source!r}"
    if any(v.key == key for v in bundle.versions) or any(f.key == key for f in bundle.lifecycle):
        return "a frozen key must not carry stored requirement versions or lifecycle facts"
    if any(e.field not in _TEXT_FIELDS for e in events):
        return "change events other than summary/description in a text-only history"
    cutoff = _cutoff(snapshot)
    if cutoff is None:
        return "cutoff snapshot has no valid cutoff time"
    if any(e.at > cutoff for e in events):
        return "change events after the cutoff"
    if history.get("text_edits") != len(events):
        return "change events do not match the rebuilt history"
    return None


def _completeness_gap(history: dict[str, Any]) -> str | None:
    """Why a found-nothing result cannot be SATISFIED, or None when the changelog is complete."""
    source = history.get("source")
    if source == ARCHIVE_SOURCE:
        return "the mail archive cannot show that no edit email is missing"
    if source not in REST_SOURCES:
        return f"history source {source!r} does not record completeness"
    complete = history.get("changelog_complete")
    if complete is not True:
        return (
            "the frozen changelog is incomplete"
            if complete is False
            else "the frozen changelog does not record its length"
        )
    if history.get("chain_resolved") is not True:
        return "an old value in the frozen changelog does not match the text before it"
    return None
