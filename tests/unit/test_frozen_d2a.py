"""Approved D2 A, with legacy notification-margin replay preserved."""

import pytest

from codeatlas.evaluate.rules.c1_changed_after_impl import ChangedAfterImplementation
from codeatlas.evaluate.rules.c6_superseded_version import SupersededVersion
from codeatlas.evaluate.rules.frozen_history import ARCHIVE_SOURCE, FrozenHistoryRule
from codeatlas.pipeline import evaluate_bundle
from tests.unit.test_frozen6_rule import A, B, edit, frozen, marker


@pytest.mark.parametrize("minute", [5, 19, 20, 21, 30, 31, 90])
@pytest.mark.parametrize("rule", [ChangedAfterImplementation, SupersededVersion])
def test_notification_alone_never_proves_order(minute, rule):
    h = marker(source=ARCHIVE_SOURCE, complete=None, edits=1)
    h["chain_resolved"] = None
    b = frozen([edit(minute, key=A)], {A: h})
    result = FrozenHistoryRule(rule(), conservative_timing=True).check(b, [], b.policy)
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "from above only" in result.message


@pytest.mark.parametrize("rule", [ChangedAfterImplementation, SupersededVersion])
def test_rest_is_unchanged(rule):
    b = frozen([edit(31, key=A)], {A: marker(edits=1)})
    assert (
        FrozenHistoryRule(rule(), conservative_timing=True).check(b, [], b.policy).outcome
        == "VIOLATED"
    )


def test_legacy_marker_keeps_previous_d2_replay():
    b = frozen([edit(31, key=A)], {A: marker(source=ARCHIVE_SOURCE, complete=None, edits=1)})
    old = evaluate_bundle(b, "0" * 64)
    assert "C1@1-frozen6," in old.ruleset_version
    b.frozen_jira_cutoff[A]["history"]["timing_policy"] = "notification-upper-bound-v1"
    new = evaluate_bundle(b, "0" * 64)
    assert "C1@1-frozen6-d2a," in new.ruleset_version
    assert next(r for r in new.results if r.case == "C1").outcome == "INSUFFICIENT_EVIDENCE"


def test_mixed_keys_do_not_borrow_archive_ordering():
    b = frozen(
        [edit(31, key=A)], {A: marker(source=ARCHIVE_SOURCE, complete=None, edits=1), B: marker()}
    )
    result = FrozenHistoryRule(ChangedAfterImplementation(), conservative_timing=True).check(
        b, [], b.policy
    )
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
