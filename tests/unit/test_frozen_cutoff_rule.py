"""FrozenCutoffRule: C1/C6 decided from rebuilt text history, everything else unchanged."""

from types import SimpleNamespace
from typing import Any

import pytest

from codeatlas.config import DEFAULT_POLICY
from codeatlas.evaluate.rules import default_rules, has_text_history
from codeatlas.evaluate.rules.frozen_cutoff import FrozenCutoffRule
from codeatlas.schema import CheckResult

REBUILT = {"history": {"status": "rebuilt", "text_edits": 0}}
MISSING = {"history": {"status": "unavailable", "reason": "cutoff text is created_text_only"}}


class _Original:
    """Stands in for C1 or C6 and returns a fixed outcome."""

    version = "1"
    required_evidence = ("lifecycle",)

    def __init__(self, case: str, outcome: str):
        self.case, self.outcome, self.calls = case, outcome, 0

    def check(self, bundle: Any, links: Any, policy: Any) -> CheckResult:
        self.calls += 1
        return CheckResult(
            case=self.case,  # type: ignore[arg-type]
            outcome=self.outcome,  # type: ignore[arg-type]
            severity="review",
            required=True,
            message="original rule",
            evidence_ids=[],
        )


def _bundle(snapshots: dict[str, dict[str, Any]]) -> Any:
    return SimpleNamespace(frozen_jira_cutoff=snapshots)


@pytest.mark.parametrize("outcome", ["SATISFIED", "VIOLATED", "INSUFFICIENT_EVIDENCE"])
def test_rebuilt_history_lets_the_ordinary_rule_decide(outcome: str) -> None:
    rule = FrozenCutoffRule(_Original("C1", outcome), text_history=True)
    result = rule.check(_bundle({"K-1": REBUILT}), [], DEFAULT_POLICY)
    assert result.outcome == outcome and result.message == "original rule"
    assert rule.version == "1-frozen5"


def test_a_key_without_history_makes_a_non_violation_unknown() -> None:
    rule = FrozenCutoffRule(_Original("C6", "SATISFIED"), text_history=True)
    result = rule.check(_bundle({"K-1": REBUILT, "K-2": MISSING}), [], DEFAULT_POLICY)
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert result.message.startswith("K-2:") and "created_text_only" in result.message
    assert "K-1" not in result.message


def test_a_violation_on_a_rebuilt_key_stands() -> None:
    rule = FrozenCutoffRule(_Original("C1", "VIOLATED"), text_history=True)
    result = rule.check(_bundle({"K-1": REBUILT, "K-2": MISSING}), [], DEFAULT_POLICY)
    assert result.outcome == "VIOLATED"


def test_no_rebuilt_key_keeps_the_conservative_result() -> None:
    original = _Original("C1", "SATISFIED")
    rule = FrozenCutoffRule(original, text_history=True)
    result = rule.check(_bundle({"K-2": MISSING}), [], DEFAULT_POLICY)
    assert result.outcome == "INSUFFICIENT_EVIDENCE" and original.calls == 0


@pytest.mark.parametrize("case", ["C3", "C4", "C8"])
def test_lifecycle_rules_other_than_c1_c6_stay_insufficient(case: str) -> None:
    rule = FrozenCutoffRule(_Original(case, "SATISFIED"), text_history=True)
    result = rule.check(_bundle({"K-1": REBUILT}), [], DEFAULT_POLICY)
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert rule.version == "1-frozen4"


def test_bundles_frozen_before_v2_keep_the_frozen4_rules() -> None:
    """No `history` marker: replay gives the same rules, versions and results as before."""
    old = _bundle({"K-1": {"text_status": "reconstructed"}})
    assert not has_text_history(old)
    assert has_text_history(_bundle({"K-1": REBUILT}))
    rule = FrozenCutoffRule(_Original("C1", "SATISFIED"), text_history=has_text_history(old))
    assert rule.version == "1-frozen4"
    assert rule.check(old, [], DEFAULT_POLICY).outcome == "INSUFFICIENT_EVIDENCE"
    versions = {r.case: r.version for r in default_rules(frozen_cutoff=True)}
    assert versions["C1"] == "1-frozen4" and versions["C6"] == "1-frozen4"
    versions = {
        r.case: r.version for r in default_rules(frozen_cutoff=True, frozen_text_history=True)
    }
    assert versions["C1"] == "1-frozen5" and versions["C3"] == "1-frozen4"
