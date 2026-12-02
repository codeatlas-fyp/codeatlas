"""Conservative rules for cutoff snapshots without complete lifecycle evidence."""

from typing import Any

from codeatlas.evaluate.rules.base import Rule, Severity, severity
from codeatlas.schema import CheckResult, EvidenceBundle, Policy, TraceLink

_REASONS = {
    "C1": "the cutoff snapshot does not establish the requirement's complete edit timeline",
    "C3": "historical workflow categories and approval identity are unavailable",
    "C4": "historical assignee transitions do not establish stable Jira account identities",
    "C6": "the cutoff snapshot does not establish the requirement's complete edit timeline",
    "C8": "historical workflow categories and approval identity are unavailable",
}
_FIELDS = {"C3": "status", "C4": "assignee", "C8": "priority"}


_TEXT_HISTORY_CASES = frozenset({"C1", "C6"})


def _rebuilt(snapshot: dict[str, Any]) -> bool:
    history = snapshot.get("history")
    return isinstance(history, dict) and history.get("status") == "rebuilt"


def has_text_history(bundle: EvidenceBundle) -> bool:
    """True for frozen bundles that record whether each key's text history was rebuilt."""
    return any("history" in snapshot for snapshot in (bundle.frozen_jira_cutoff or {}).values())


class FrozenCutoffRule:
    """Do not infer a lifecycle verdict from a point-in-time snapshot.

    C1 and C6 need only the requirement's dated text edits. Where the frozen run rebuilt that
    history up to the cutoff (cross-checked against the cutoff text), the ordinary rule decides
    for those keys; every other key stays INSUFFICIENT_EVIDENCE with its reason.
    """

    def __init__(self, original: Rule, *, text_history: bool = False):
        self.original = original
        self.case = original.case
        # Bundles frozen before the text history was rebuilt keep the frozen4 behaviour.
        self.text_history = text_history and original.case in _TEXT_HISTORY_CASES
        self.version = f"{original.version}-{'frozen5' if self.text_history else 'frozen4'}"
        self.required_evidence = original.required_evidence

    def check(self, bundle: EvidenceBundle, links: list[TraceLink], policy: Policy) -> CheckResult:
        if not bundle.frozen_jira_cutoff:
            return self.original.check(bundle, links, policy)
        snapshots = bundle.frozen_jira_cutoff
        if self.text_history and any(_rebuilt(s) for s in snapshots.values()):
            result = self.original.check(bundle, links, policy)
            missing = {key: s for key, s in snapshots.items() if not _rebuilt(s)}
            # A violation on a rebuilt key stands; otherwise any key without history is unknown.
            if result.outcome == "VIOLATED" or not missing:
                return result
            snapshots = missing
        reasons = []
        for key, snapshot in sorted(snapshots.items()):
            reason = _REASONS[self.case]
            history = snapshot.get("history")
            if self.text_history and isinstance(history, dict):
                reason += f" ({history.get('reason')})"
            field = _FIELDS.get(self.case)
            if field:
                state = snapshot.get("state", {}).get("fields", {}).get(field, {})
                if state.get("reconstruction") != "reconstructed" and state.get("note"):
                    reason += f"; {field}: {state['note']}"
            reasons.append(f"{key}: {reason}")
        default: Severity = "block" if self.case == "C3" else "review"
        return CheckResult(
            case=self.case,
            outcome="INSUFFICIENT_EVIDENCE",
            severity=severity(policy, self.case, default),
            required=True,
            message="; ".join(reasons),
            evidence_ids=[],
        )
