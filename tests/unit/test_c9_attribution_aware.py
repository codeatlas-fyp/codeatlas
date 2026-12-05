"""Narrow C9@6 controls; all data are synthetic, no reference labels."""

import pytest

from codeatlas.evaluate.rules.c9_attribution_aware import C9AttributionAware, occurrence_reason
from codeatlas.evaluate.rules.c9_evidence_aware import C9EvidenceAware
from codeatlas.evaluate.rules.c9_unexplained_change import C9LabelledSuggestions
from codeatlas.evaluate.rules.c9_versions import SELECTABLE_VERSIONS
from codeatlas.pipeline import CollectRequest, evaluate_bundle
from tests.unit.test_c9 import _bundle, _cand, _ce, _commit, _ref


def fixture(kind):
    changed = _ce("pkg.mod.f", "pkg/mod.py", [] if kind == "missing" else ["sha1"])
    refs = [_ref("SBX-4", "sha1")] if kind in {"outside", "explained"} else []
    candidates = [_cand("SBX-4:v1:ac1", "pkg.mod.f", 1)] if kind == "explained" else []
    return _bundle(
        changed=[changed],
        commits=[_commit("sha1", "SBX-4" if refs else "no key")],
        work_items=refs,
        candidates=candidates,
    )


@pytest.mark.parametrize(
    "kind,reason,outcome",
    [
        ("missing", "MISSING_COMMIT_ATTRIBUTION", "INSUFFICIENT_EVIDENCE"),
        ("unkeyed", "EXPLICITLY_UNKEYED_COMMIT", "VIOLATED"),
        ("outside", "ABSENT_FROM_TOP5", "VIOLATED"),
        ("explained", "EXPLAINED_PROVISIONAL", "SATISFIED"),
    ],
)
def test_distinct_negative_evidence(kind, reason, outcome):
    b = fixture(kind)
    assert occurrence_reason(b, b.changed[0]) == reason
    result = C9AttributionAware().check(b, [], b.policy)
    assert result.outcome == outcome
    if kind == "missing":
        assert result.required and reason in result.message
    else:
        assert result == C9LabelledSuggestions().check(b, [], b.policy)


@pytest.mark.parametrize("kind", ["unkeyed", "outside", "explained"])
def test_known_attribution_is_byte_equivalent_to_v4_result(kind):
    b = fixture(kind)
    assert (
        C9AttributionAware().check(b, [], b.policy).model_dump_json()
        == C9LabelledSuggestions().check(b, [], b.policy).model_dump_json()
    )


def test_missing_reproducer_changes_only_new_version():
    b = fixture("missing")
    assert C9LabelledSuggestions().check(b, [], b.policy).outcome == "VIOLATED"
    assert C9EvidenceAware().check(b, [], b.policy).outcome == "INSUFFICIENT_EVIDENCE"
    assert C9AttributionAware().check(b, [], b.policy).outcome == "INSUFFICIENT_EVIDENCE"


@pytest.mark.parametrize("kind", ["unkeyed", "outside"])
def test_known_violation_survives_missing_neighbour(kind):
    b = fixture(kind)
    b = b.model_copy(update={"changed": b.changed + [_ce("pkg.mod.other", "pkg/mod.py", [])]})
    result = C9AttributionAware().check(b, [], b.policy)
    assert result.outcome == "VIOLATED"
    assert "MISSING_COMMIT_ATTRIBUTION" in result.message
    assert occurrence_reason(b, b.changed[0]) != occurrence_reason(b, b.changed[1])


def test_missing_neighbour_cannot_clear_a_known_clean_subset():
    b = fixture("explained")
    b = b.model_copy(update={"changed": b.changed + [_ce("pkg.mod.other", "pkg/mod.py", [])]})
    assert C9AttributionAware().check(b, [], b.policy).outcome == "INSUFFICIENT_EVIDENCE"


def test_test_or_unmapped_empty_attribution_is_out_of_scope():
    b = fixture("explained")
    b = b.model_copy(
        update={
            "changed": b.changed
            + [_ce(None, "pkg/mod.py", []), _ce("test.f", "tests/test_mod.py", [])]
        }
    )
    assert C9AttributionAware().check(b, [], b.policy) == C9LabelledSuggestions().check(
        b, [], b.policy
    )


@pytest.mark.parametrize("version", ["4", "5", "6"])
def test_explicit_version_is_recorded_and_offline_deterministic(version):
    b = fixture("missing").model_copy(update={"c9_rule_version": version})
    b = type(b).model_validate(b.model_dump())
    first = evaluate_bundle(b, "0" * 64)
    assert f"C9@{version}" in first.ruleset_version
    assert first == evaluate_bundle(b, "0" * 64)
    assert "6" in SELECTABLE_VERSIONS
    assert CollectRequest.__dataclass_fields__["c9_rule_version"].default == "4"


@pytest.mark.parametrize("version", ["4", "5", "6"])
def test_api_replay_keeps_existing_d2a_policy_and_recorded_rule(version):
    from codeatlas.api.cases import evaluate_stored
    from codeatlas.evaluate.rules.frozen_history import ARCHIVE_SOURCE
    from tests.unit.test_frozen6_rule import A, edit, frozen, marker

    b = frozen([edit(31, key=A)], {A: marker(source=ARCHIVE_SOURCE, complete=None, edits=1)})
    b.frozen_jira_cutoff[A]["history"]["timing_policy"] = "notification-upper-bound-v1"
    b = b.model_copy(update={"c9_rule_version": version})
    pipeline = evaluate_bundle(b, "0" * 64)
    api = evaluate_stored(b, "0" * 64)
    assert api == pipeline
    assert next(x for x in api.results if x.case == "C1").outcome == "INSUFFICIENT_EVIDENCE"
    assert next(x for x in api.results if x.case == "C6").outcome == "INSUFFICIENT_EVIDENCE"
    assert f"C9@{version}" in api.ruleset_version


def test_af_r03_shaped_archive_api_regression_uses_stored_d2a_marker():
    """Synthetic AF-R03 timing shape; no private contributor or reference data."""
    from codeatlas.api.cases import evaluate_stored
    from codeatlas.evaluate.rules import default_rules
    from codeatlas.evaluate.rules.frozen_history import ARCHIVE_SOURCE
    from tests.unit.test_frozen6_rule import A, edit, frozen, marker

    bundle = frozen([edit(31, key=A)], {A: marker(source=ARCHIVE_SOURCE, complete=None, edits=1)})
    bundle.frozen_jira_cutoff[A]["history"]["timing_policy"] = "notification-upper-bound-v1"
    bundle = bundle.model_copy(update={"c9_rule_version": "4"})
    # This was the API selector before it forwarded the existing timing marker.
    before = evaluate_bundle(
        bundle,
        "0" * 64,
        rules=default_rules(frozen_cutoff=True, frozen_history=True, labelled_c9=True),
    )
    assert {r.case: r.outcome for r in before.results if r.case in {"C1", "C6"}} == {
        "C1": "VIOLATED",
        "C6": "VIOLATED",
    }
    stored = evaluate_bundle(bundle, "0" * 64)
    after = evaluate_stored(bundle, "0" * 64)
    assert after == stored
    assert {r.case: r.outcome for r in after.results if r.case in {"C1", "C6"}} == {
        "C1": "INSUFFICIENT_EVIDENCE",
        "C6": "INSUFFICIENT_EVIDENCE",
    }
