"""frozen6 (TECH-006): frozen C1/C6 judged per Jira key from rebuilt text history.

Real C1/C6 rules throughout (no stub), so evidence attribution is tested, not assumed.
Commits are at minutes 10 and 20; the cutoff is minute 100 (helpers from test_rules).
"""

from typing import Any

import pytest

from codeatlas.api.cases import evaluate_stored
from codeatlas.evaluate.rules import default_rules, has_frozen_history, ruleset_version
from codeatlas.evaluate.rules.c1_changed_after_impl import ChangedAfterImplementation
from codeatlas.evaluate.rules.c3_not_approved import NotApproved
from codeatlas.evaluate.rules.c6_superseded_version import SupersededVersion
from codeatlas.evaluate.rules.frozen_cutoff import FrozenCutoffRule
from codeatlas.evaluate.rules.frozen_history import ARCHIVE_SOURCE, FrozenHistoryRule
from codeatlas.pipeline import evaluate_bundle
from codeatlas.schema import ChangeEvent, CheckResult, EvidenceBundle
from tests.unit.test_rules import bundle, edit, facts, t, version

A, B = "SBX-A", "SBX-B"
CUTOFF = t(100).isoformat()
RULES = {"C1": ChangedAfterImplementation, "C6": SupersededVersion}


def marker(
    *,
    source: str = "jira_rest_cache",
    complete: bool | None = True,
    edits: int = 0,
    status: str = "rebuilt",
    chain: bool = True,
) -> dict[str, Any]:
    if status != "rebuilt":
        return {"schema": 6, "status": status, "reason": "cutoff text is unverifiable"}
    return {
        "schema": 6,
        "status": "rebuilt",
        "source": source,
        "changelog_complete": complete,
        "text_edits": edits,
        "chain_resolved": chain,
    }


def frozen(
    edits: list[ChangeEvent],
    histories: dict[str, dict[str, Any] | None],
    *,
    commits: list[int] | None = None,
) -> EvidenceBundle:
    """A frozen bundle as collected with --frozen-history: edits and markers, no versions/facts."""
    keys = tuple(sorted(histories))
    b = bundle(keys=keys, edits=edits, commits=[10, 20] if commits is None else commits)
    snapshots: dict[str, dict[str, Any]] = {}
    for key, history in histories.items():
        snapshots[key] = {"key": key, "cutoff": CUTOFF, "text_status": "reconstructed"}
        if history is not None:
            snapshots[key]["history"] = history
    return b.model_copy(
        update={
            "frozen_jira_cutoff": snapshots,
            "versions": [],
            "lifecycle": [],
        }
    )


def run(case: str, b: EvidenceBundle) -> CheckResult:
    return FrozenHistoryRule(RULES[case]()).check(b, [], b.policy)


# --- complete history ------------------------------------------------------------------------


@pytest.mark.parametrize("case", ["C1", "C6"])
def test_complete_history_without_edits_is_satisfied(case: str) -> None:
    result = run(case, frozen([], {A: marker()}))
    assert result.outcome == "SATISFIED"
    assert "complete rebuilt history" in result.message


# --- edits before, during and after the implementation -----------------------------------------


@pytest.mark.parametrize(
    ("minute", "c1", "c6"),
    [
        (5, "SATISFIED", "SATISFIED"),  # before the first commit
        (10, "SATISFIED", "SATISFIED"),  # at the first commit: not after it
        (15, "VIOLATED", "SATISFIED"),  # between the commits: C1 only
        (30, "VIOLATED", "VIOLATED"),  # after the last commit, before the cutoff
    ],
)
def test_edit_timing(minute: int, c1: str, c6: str) -> None:
    b = frozen([edit(minute, key=A)], {A: marker(edits=1)})
    assert run("C1", b).outcome == c1
    assert run("C6", b).outcome == c6


def test_violation_cites_the_commit_and_only_the_keys_edit() -> None:
    result = run("C6", frozen([edit(30, key=A)], {A: marker(edits=1)}))
    assert result.evidence_ids == [
        "git:commit:0000000000000000000000000000000000000020",
        f"jira:{A}:history:30:description",
    ]
    assert "after the last commit (rebuilt history)" in result.message


# --- changes after the historical cutoff ------------------------------------------------------


@pytest.mark.parametrize("case", ["C1", "C6"])
def test_edit_after_the_cutoff_makes_the_key_unknown(case: str) -> None:
    result = run(case, frozen([edit(150, key=A)], {A: marker(edits=1)}))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "after the cutoff" in result.message


# --- several keys with mixed completeness ------------------------------------------------------


@pytest.mark.parametrize("case", ["C1", "C6"])
def test_all_keys_complete_and_clean_is_satisfied(case: str) -> None:
    assert run(case, frozen([], {A: marker(), B: marker()})).outcome == "SATISFIED"


@pytest.mark.parametrize("case", ["C1", "C6"])
def test_one_unavailable_key_makes_a_clean_case_unknown(case: str) -> None:
    result = run(case, frozen([], {A: marker(), B: marker(status="unavailable")}))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert f"{A}: no change after" in result.message
    assert f"{B}: requirement history not rebuilt (cutoff text is unverifiable)" in result.message


@pytest.mark.parametrize("case", ["C1", "C6"])
def test_key_without_any_marker_is_unknown(case: str) -> None:
    result = run(case, frozen([], {A: marker(), B: None}))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert f"{B}: no rebuilt requirement history" in result.message


# --- one verified violation next to an unverifiable key ----------------------------------------


@pytest.mark.parametrize("case", ["C1", "C6"])
def test_verified_violation_stands_next_to_an_unverifiable_key(case: str) -> None:
    b = frozen([edit(30, key=A)], {A: marker(edits=1), B: marker(status="unavailable")})
    result = run(case, b)
    assert result.outcome == "VIOLATED"
    assert f"jira:{A}:history:30:description" in result.evidence_ids
    assert not any(f"jira:{B}:" in i for i in result.evidence_ids)


# --- PR #60 regression: exact scenario of the -frozen5 false VIOLATED --------------------------


@pytest.mark.parametrize("case", ["C1", "C6"])
def test_pr60_unrebuilt_key_edit_never_makes_violated(case: str) -> None:
    """KEY-A rebuilt and clean; KEY-B not rebuilt but the bundle holds an edit after the code.

    frozen5 (PR #60, 94030c7) returned VIOLATED citing jira:SBX-B:history:30:description.
    """
    b = frozen(
        [edit(5, key=A), edit(30, key=B)],
        {A: marker(edits=1), B: marker(status="unavailable")},
    )
    result = run(case, b)
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert not any(f"jira:{B}:" in i for i in result.evidence_ids)


# --- missing, inconsistent or conflicting changelog evidence -----------------------------------


@pytest.mark.parametrize(
    ("history", "reason"),
    [
        (marker(complete=None), "does not record its length"),
        (marker(complete=False), "changelog is incomplete"),
        (marker(source=ARCHIVE_SOURCE, complete=None), "mail archive cannot show"),
        (marker(source="test"), "unknown history source"),
    ],
)
def test_found_nothing_is_satisfied_only_with_a_complete_changelog(
    history: dict[str, Any], reason: str
) -> None:
    for case in ("C1", "C6"):
        result = run(case, frozen([], {A: history}))
        assert result.outcome == "INSUFFICIENT_EVIDENCE" and reason in result.message


def test_violation_needs_no_completeness_proof() -> None:
    """A dated edit after the code is itself evidence, even if other edits might be missing."""
    b = frozen([edit(30, key=A)], {A: marker(complete=None, edits=1)})
    assert run("C1", b).outcome == "VIOLATED"


def test_archived_edit_within_the_margin_is_unknown() -> None:
    b = frozen([edit(25, key=A)], {A: marker(source=ARCHIVE_SOURCE, complete=None, edits=1)})
    result = run("C6", b)  # 5 minutes after the last commit at minute 20
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "within 10 minutes" in result.message


def test_archived_edit_beyond_the_margin_is_violated() -> None:
    b = frozen([edit(31, key=A)], {A: marker(source=ARCHIVE_SOURCE, complete=None, edits=1)})
    assert run("C6", b).outcome == "VIOLATED"


def test_archived_edit_exactly_at_the_margin_is_unknown() -> None:
    b = frozen([edit(30, key=A)], {A: marker(source=ARCHIVE_SOURCE, complete=None, edits=1)})
    assert run("C6", b).outcome == "INSUFFICIENT_EVIDENCE"  # 10 minutes: not more than the margin


def test_rest_edit_inside_the_margin_is_still_violated() -> None:
    """REST changelog times are Jira's own record of the edit, not an email time."""
    b = frozen([edit(25, key=A)], {A: marker(edits=1)})
    assert run("C6", b).outcome == "VIOLATED"


def test_edit_count_must_match_the_rebuilt_history() -> None:
    result = run("C1", frozen([edit(5, key=A)], {A: marker(edits=2)}))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "do not match the rebuilt history" in result.message


def test_non_text_event_in_a_text_only_history_is_conflicting() -> None:
    b = frozen([edit(30, key=A, field="status")], {A: marker(edits=1)})
    result = run("C6", b)
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "other than summary/description" in result.message


def test_broken_old_value_chain_blocks_satisfied() -> None:
    result = run("C1", frozen([], {A: marker(chain=False)}))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "old value" in result.message


def test_broken_chain_does_not_hide_a_dated_violation() -> None:
    result = run("C1", frozen([edit(15, key=A)], {A: marker(edits=1, chain=False)}))
    assert result.outcome == "VIOLATED"


@pytest.mark.parametrize("stored", ["versions", "lifecycle"])
def test_stored_versions_or_facts_for_a_frozen_key_are_refused(stored: str) -> None:
    """frozen-v4 safeguard: a frozen key never carries a fabricated RequirementVersion/facts."""
    extra = {"versions": [version(A)]} if stored == "versions" else {"lifecycle": [facts(A)]}
    result = run("C1", frozen([], {A: marker()}).model_copy(update=extra))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "must not carry stored" in result.message


@pytest.mark.parametrize("source", ["jira_web", None])
def test_unknown_history_source_is_unknown_even_with_a_late_edit(source: str | None) -> None:
    b = frozen([edit(30, key=A)], {A: {**marker(edits=1), "source": source}})
    result = run("C6", b)
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "unknown history source" in result.message


def test_in_memory_facts_are_not_stored() -> None:
    b = frozen([edit(30, key=A)], {A: marker(edits=1)})
    run("C6", b)
    assert b.versions == [] and b.lifecycle == []


def test_invalid_cutoff_is_unknown() -> None:
    b = frozen([], {A: marker()})
    snapshots = {A: {**b.frozen_jira_cutoff[A], "cutoff": "not a time"}}  # type: ignore[index]
    result = run("C1", b.model_copy(update={"frozen_jira_cutoff": snapshots}))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"


def test_no_commits_keeps_the_ordinary_answer() -> None:
    result = run("C1", frozen([], {A: marker()}, commits=[]))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "no commits" in result.message


def test_only_c1_and_c6_can_be_wrapped() -> None:
    with pytest.raises(ValueError, match="only C1 and C6"):
        FrozenHistoryRule(NotApproved())


# --- selection, determinism and backward compatibility -----------------------------------------


def test_selection_needs_the_schema6_marker() -> None:
    assert has_frozen_history(frozen([], {A: marker()}))
    # PR #60's frozen5 marker carried no schema: it does not select frozen6.
    legacy = frozen([], {A: {"status": "rebuilt", "text_edits": 0}})
    assert not has_frozen_history(legacy)
    assert not has_frozen_history(frozen([], {A: None}))
    assert not has_frozen_history(bundle())


def test_frozen4_rules_are_unchanged_without_the_marker() -> None:
    rules = default_rules(frozen_cutoff=True)
    wrapped = {r.case: r for r in rules if isinstance(r, FrozenCutoffRule)}
    assert set(wrapped) == {"C1", "C3", "C4", "C6", "C8"}
    assert ruleset_version(rules).count("-frozen4") == 6  # five wrapped rules + the C7 stub


def test_frozen6_replaces_only_c1_and_c6() -> None:
    rules = {r.case: r for r in default_rules(frozen_cutoff=True, frozen_history=True)}
    assert rules["C1"].version == "1-frozen6" and rules["C6"].version == "1-frozen6"
    assert all(rules[c].version.endswith("-frozen4") for c in ("C3", "C4", "C8"))
    # The flag means nothing outside a frozen run.
    plain = default_rules(frozen_history=True)
    assert {r.case: r.version for r in plain} == {r.case: r.version for r in default_rules()}


def test_frozen6_verdict_is_deterministic_and_matches_the_api_replay() -> None:
    b = frozen([edit(30, key=A)], {A: marker(edits=1), B: marker(status="unavailable")})
    first = evaluate_bundle(b, "f" * 64)
    assert first == evaluate_bundle(b, "f" * 64)
    assert first == evaluate_stored(b, "f" * 64)
    assert "C1@1-frozen6" in first.ruleset_version and "C3@1-frozen4" in first.ruleset_version


def test_frozen4_bundle_verdict_is_unchanged() -> None:
    """A frozen bundle without the marker gets exactly the frozen4 rules and results."""
    b = frozen([edit(30, key=A)], {A: None})
    verdict = evaluate_bundle(b, "e" * 64)
    assert "frozen6" not in verdict.ruleset_version
    assert "C1@1-frozen4" in verdict.ruleset_version
    assert "C6@1-frozen4" in verdict.ruleset_version
    by_case = {r.case: r for r in verdict.results}
    for case in ("C1", "C6"):
        assert by_case[case].outcome == "INSUFFICIENT_EVIDENCE"
        assert "cutoff snapshot does not establish" in by_case[case].message
