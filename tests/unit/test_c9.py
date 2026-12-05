"""Tests for C9 (unexplained change)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from codeatlas.bundle.replay import replay
from codeatlas.bundle.store import BundleStore
from codeatlas.evaluate.rules import default_rules, ruleset_version
from codeatlas.evaluate.rules.c9_unexplained_change import (
    C9Advisory,
    C9LabelledSuggestions,
    C9UnexplainedChange,
    _is_test_path,
)
from codeatlas.evaluate.verdict import decide
from codeatlas.pipeline import evaluate_bundle
from codeatlas.schema import (
    ApprovalPolicy,
    AuthorityPolicy,
    CasePolicy,
    ChangedEntity,
    ChangeRef,
    CheckResult,
    Commit,
    EvidenceBundle,
    GovernanceSnapshot,
    IdentityMap,
    Policy,
    SemanticCandidate,
    SemanticPolicy,
    WorkItemRef,
)
from codeatlas.schema.test_paths import is_test_path
from tests.samples import SEMANTIC_RUN

NOW = datetime(2026, 10, 11, 12, 0, 0, tzinfo=UTC)


def _policy() -> Policy:
    return Policy(
        version=1,
        workitem_key_pattern=r"[A-Z]+-\d+",
        requirement_fields=["summary", "description", "acceptance_criteria"],
        governance_paths=[],
        approval=ApprovalPolicy(status="Approved", approver_account_ids=["acct-1"]),
        priority_authority=AuthorityPolicy(account_ids=["acct-1"]),
        cases={},
        semantic=SemanticPolicy(top_k=5),
    )


def _empty_gov() -> GovernanceSnapshot:
    return GovernanceSnapshot(
        evidence_id="governance:base",
        source="analysis",
        source_ref="base@base",
        retrieved_at=NOW,
        extractor_version="governance@0.1.0",
        base_sha="base",
        codeowners_path=None,
        owner_rules=[],
        adrs=[],
        policy_blob_sha=None,
    )


def _bundle(
    *,
    changed: list[ChangedEntity],
    commits: list[Commit],
    work_items: list[WorkItemRef],
    candidates: list[SemanticCandidate],
) -> EvidenceBundle:
    return EvidenceBundle(
        schema_version="0",
        change=ChangeRef(
            repo="x/y", pr_number=1, base_sha="base", head_sha="head", merge_base_sha="base"
        ),
        codeatlas_version="0.1.0",
        collected_at=NOW,
        run_id="r",
        extractor_versions={},
        model_ids=[],
        model_file_hashes={},
        policy=_policy(),
        identity_map=IdentityMap(people=[]),
        work_items=work_items,
        change_events=[],
        versions=[],
        lifecycle=[],
        commits=commits,
        reviews=[],
        people=[],
        governance=_empty_gov(),
        governance_changes=[],
        entities=[],
        changed=changed,
        edges=[],
        criteria=[],
        candidates=candidates,
        collection_notes=[],
    )


def _ce(entity_id: str | None, file: str, commit_shas: list[str]) -> ChangedEntity:
    return ChangedEntity(
        evidence_id=f"changed:{entity_id or file}",
        source="analysis",
        source_ref=f"diff:{file}",
        retrieved_at=NOW,
        extractor_version="code@0.1.0",
        entity_id=entity_id,
        change="modified",
        file=file,
        hunk_lines=(1, 10),
        commit_shas=commit_shas,
    )


def _commit(sha: str, msg: str) -> Commit:
    return Commit(
        evidence_id=f"commit:{sha}",
        source="github",
        source_ref=f"commit:{sha}",
        retrieved_at=NOW,
        extractor_version="github@0.1.0",
        sha=sha,
        author_email="a@b.test",
        author_login="a",
        committed_at=NOW,
        message=msg,
    )


def _ref(key: str, sha: str) -> WorkItemRef:
    return WorkItemRef(
        evidence_id=f"keys:commit:{sha}:{key}",
        source="analysis",
        source_ref=f"commit:{sha}",
        retrieved_at=NOW,
        extractor_version="keys@0.1.0",
        key=key,
        found_in="commit",
        commit_sha=sha,
    )


def _cand(crit: str, entity: str, rank: int) -> SemanticCandidate:
    return SemanticCandidate(
        criterion_id=crit,
        entity_id=entity,
        bm25_rank=rank,
        dense_rank=rank,
        fused_rank=rank,
        fused_score=1.0 / (60 + rank),
        model_id="test@v1",
    )


def test_satisfied_when_entity_commit_carries_a_key() -> None:
    rule = C9UnexplainedChange()
    bundle = _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1"])],
        commits=[_commit("sha1", "SBX-4")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=[_cand("SBX-4:v1:ac1", "pkg.fees.calc", rank=1)],
    )
    assert rule.check(bundle, [], bundle.policy).outcome == "SATISFIED"


def test_violated_when_only_commits_are_keyless() -> None:
    rule = C9UnexplainedChange()
    bundle = _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1"])],
        commits=[_commit("sha1", "cleanup, no key here")],
        work_items=[],  # no keys found
        candidates=[],
    )
    result = rule.check(bundle, [], bundle.policy)
    assert result.outcome == "VIOLATED"
    assert result.severity == "review"
    assert "pkg.fees.calc" in result.message


def test_violated_when_entity_not_in_top5_for_its_key() -> None:
    """SBX-9 scenario: commit says SBX-4 but the function has nothing to do with it."""
    rule = C9UnexplainedChange()
    bundle = _bundle(
        changed=[_ce("pkg.other.format_receipt", "pkg/other.py", ["sha1"])],
        commits=[_commit("sha1", "feat: format receipts (SBX-4)")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=[
            _cand("SBX-4:v1:ac1", "pkg.fees.calc", rank=1),  # SBX-4's top candidate is elsewhere
            _cand("SBX-4:v1:ac1", "pkg.fees.waive", rank=2),
        ],
    )
    result = rule.check(bundle, [], bundle.policy)
    assert result.outcome == "VIOLATED"
    assert "top-5" in result.message


def test_zero_evidence_candidate_does_not_explain_changed_entity() -> None:
    rule = C9UnexplainedChange()
    no_match = SemanticCandidate(
        criterion_id="SBX-4:v1:ac1",
        entity_id="pkg.other.format_receipt",
        bm25_rank=None,
        dense_rank=None,
        fused_rank=1,
        fused_score=0.0,
        model_id="test@bm25-only",
    )
    bundle = _bundle(
        changed=[_ce("pkg.other.format_receipt", "pkg/other.py", ["sha1"])],
        commits=[_commit("sha1", "feat: format receipts (SBX-4)")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=[no_match],
    )

    result = rule.check(bundle, [], bundle.policy)

    assert result.outcome == "VIOLATED"
    assert "top-5" in result.message


def test_missing_semantic_candidate_is_review_not_functional_failure() -> None:
    bundle = _bundle(
        changed=[_ce("pkg.other.format_receipt", "pkg/other.py", ["sha1"])],
        commits=[_commit("sha1", "feat: format receipts (SBX-4)")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=[],
    )
    raw_policy = bundle.policy.model_dump()
    raw_policy["cases"]["C9"] = {"severity": "review"}
    policy = Policy.model_validate(raw_policy)
    result = C9UnexplainedChange().check(bundle, [], policy)
    assert result.severity == "review"
    assert decide([result]) == "REVIEW"


def test_test_files_are_excluded() -> None:
    rule = C9UnexplainedChange()
    bundle = _bundle(
        changed=[_ce("pkg.test_fees.test_calc", "tests/test_fees.py", ["sha1"])],
        commits=[_commit("sha1", "no key")],
        work_items=[],
        candidates=[],
    )
    # Only test files changed → NOT_APPLICABLE, not VIOLATED
    assert rule.check(bundle, [], bundle.policy).outcome == "NOT_APPLICABLE"


def test_unresolved_entities_are_ignored() -> None:
    rule = C9UnexplainedChange()
    bundle = _bundle(
        changed=[_ce(None, "pkg/anything.py", ["sha1"])],
        commits=[_commit("sha1", "no key")],
        work_items=[],
        candidates=[],
    )
    assert rule.check(bundle, [], bundle.policy).outcome == "NOT_APPLICABLE"


def test_message_shows_up_to_three_entities_then_count() -> None:
    rule = C9UnexplainedChange()
    changed = [_ce(f"pkg.m.fn{i}", f"pkg/m{i}.py", [f"sha{i}"]) for i in range(6)]
    commits = [_commit(f"sha{i}", "no key") for i in range(6)]
    bundle = _bundle(changed=changed, commits=commits, work_items=[], candidates=[])
    result = rule.check(bundle, [], bundle.policy)
    assert "+3 more" in result.message


def test_abstained_candidate_does_not_explain_changed_entity() -> None:
    """A top-1 candidate the CA-02 gate abstained on is "no confident match": C9 still fires."""
    rule = C9UnexplainedChange()
    abstained = _cand("SBX-4:v1:ac1", "pkg.fees.calc", rank=1).model_copy(
        update={"gate": "abstain"}
    )
    bundle = _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1"])],
        commits=[_commit("sha1", "feat: fees (SBX-4)")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=[abstained],
    )
    result = rule.check(bundle, [], bundle.policy)
    assert result.outcome == "VIOLATED"


def test_codet5_rank_alone_counts_as_evidence() -> None:
    """With MiniLM off and no BM25 hit, a CodeT5+ rank still explains the entity."""
    rule = C9UnexplainedChange()
    only_codet5 = SemanticCandidate(
        criterion_id="SBX-4:v1:ac1",
        entity_id="pkg.fees.calc",
        bm25_rank=None,
        dense_rank=None,
        codet5_rank=1,
        fused_rank=1,
        fused_score=round(1 / 61, 4),
        model_id="test@codet5p",
        gate="review",
    )
    bundle = _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1"])],
        commits=[_commit("sha1", "feat: fees (SBX-4)")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=[only_codet5],
    )
    result = rule.check(bundle, [], bundle.policy)
    assert result.outcome == "SATISFIED"


@pytest.mark.parametrize("candidate_state", ["missing", "unavailable", "abstained"])
def test_current_c9_cannot_turn_semantic_uncertainty_into_block(candidate_state: str) -> None:
    candidates = []
    if candidate_state == "unavailable":
        candidates = [
            _cand("SBX-4:v1:ac1", "pkg.fees.calc", 1).model_copy(
                update={"bm25_rank": None, "dense_rank": None}
            )
        ]
    elif candidate_state == "abstained":
        candidates = [
            _cand("SBX-4:v1:ac1", "pkg.fees.calc", 1).model_copy(update={"gate": "abstain"})
        ]
    bundle = _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1"])],
        commits=[_commit("sha1", "SBX-4")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=candidates,
    )
    # model_copy bypasses validation: exercise the rule's defensive boundary too.
    policy = bundle.policy.model_copy(update={"cases": {"C9": CasePolicy(severity="block")}})
    result = C9Advisory().check(bundle, [], policy)
    assert (result.outcome, result.severity, decide([result])) == ("VIOLATED", "review", "REVIEW")
    assert "advisory" in result.message
    governance = CheckResult(
        case="C5",
        outcome="VIOLATED",
        severity="block",
        required=True,
        message="owner did not approve",
        evidence_ids=[],
    )
    assert decide([result, governance]) == "FAIL"


def test_blocking_c9_policy_is_rejected_and_legacy_rule_versions_remain_available() -> None:
    raw = _policy().model_dump()
    raw["cases"] = {"C9": {"severity": "block"}}
    with pytest.raises(ValidationError, match="C9 is advisory"):
        Policy.model_validate(raw)
    assert "C9@1" in ruleset_version(default_rules())
    assert "C9@2" in ruleset_version(default_rules(semantic_run=True))
    assert "C9@3" in ruleset_version(default_rules(advisory_c9=True))
    assert "C9@4" in ruleset_version(default_rules(labelled_c9=True))


@pytest.mark.parametrize("version", [1, 2, 3, 4])
def test_c9_version_is_persisted_and_replays(version: int, tmp_path: Path) -> None:
    bundle = _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1"])],
        commits=[_commit("sha1", "SBX-4")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=[],
    )
    if version >= 2:
        bundle = bundle.model_copy(update={"semantic_run": SEMANTIC_RUN})
    if version >= 3:
        bundle = bundle.model_copy(update={"c9_rule_version": str(version)})
    store = BundleStore(tmp_path)
    digest = store.save(bundle)
    verdict = evaluate_bundle(bundle, digest)
    assert f"C9@{version}" in verdict.ruleset_version
    store.save_verdict(verdict)
    assert replay(store.folder(digest), evaluate_bundle).match


# ---- C9@4: unverified suggestions are named, shared test-file rule ----------------------------


def _keyed(entity: str, file: str, candidates: list[SemanticCandidate]) -> EvidenceBundle:
    return _bundle(
        changed=[_ce(entity, file, ["sha1"])],
        commits=[_commit("sha1", "feat: fees (SBX-4)")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=candidates,
    )


@pytest.mark.parametrize("gate", ["review", None])
def test_v4_names_functions_explained_only_by_an_unverified_suggestion(gate: str | None) -> None:
    cand = _cand("SBX-4:v1:ac1", "pkg.fees.calc", 2).model_copy(update={"gate": gate})
    bundle = _keyed("pkg.fees.calc", "pkg/fees.py", [cand])
    result = C9LabelledSuggestions().check(bundle, [], bundle.policy)
    assert result.outcome == "SATISFIED"  # same decision as C9@3 on a non-test file
    assert C9Advisory().check(bundle, [], bundle.policy).outcome == "SATISFIED"
    message = result.message
    assert message.startswith("PROVISIONAL:")
    assert "unverified semantic suggestion" in message and "not confirmed traceability" in message
    assert "AND" in message
    # function, criterion, rank, gate status and commit are all named
    assert "pkg.fees.calc" in message and "criterion SBX-4:v1:ac1" in message
    assert "fused rank 2" in message and "commit sha1" in message
    assert f"gate {gate or 'not recorded'}" in message
    assert result.evidence_ids == ["changed:pkg.fees.calc", "git:commit:sha1"]


def test_v4_known_limitation_a_wrong_top5_match_still_satisfies_c9() -> None:
    """Documented limitation (docs/specs/c9-rule-versions.md), kept as a regression test.

    The commit names SBX-4 and the function has nothing to do with it, but a wrong, unverified
    suggestion puts it in SBX-4's top 5. C9@4 is still SATISFIED, so the overall verdict can
    be PASS. C9@4 only discloses this (PROVISIONAL, names the suggestion); it does not prevent
    it. Requiring verified mappings before C9 can be satisfied is FYP-2 work. If this test
    starts failing, the limitation changed: update the doc and the report with it.
    """
    wrong = _cand("SBX-4:v1:ac1", "pkg.other.format_receipt", 3).model_copy(
        update={"gate": "review"}
    )
    bundle = _keyed("pkg.other.format_receipt", "pkg/other.py", [wrong])
    result = C9LabelledSuggestions().check(bundle, [], bundle.policy)
    assert result.outcome == "SATISFIED"
    assert result.message.startswith("PROVISIONAL:")
    assert decide([result]) == "PASS"


def test_v4_accepted_match_is_not_called_unverified_and_keeps_its_evidence() -> None:
    cand = _cand("SBX-4:v1:ac1", "pkg.fees.calc", 1).model_copy(update={"gate": "accept"})
    bundle = _keyed("pkg.fees.calc", "pkg/fees.py", [cand])
    result = C9LabelledSuggestions().check(bundle, [], bundle.policy)
    assert result.outcome == "SATISFIED"
    assert "unverified" not in result.message and "PROVISIONAL" not in result.message
    assert result.evidence_ids == ["changed:pkg.fees.calc", "git:commit:sha1"]


def _two_keys(candidates: list[SemanticCandidate]) -> EvidenceBundle:
    """One function touched by two keyed commits: sha1 names SBX-4, sha2 names SBX-7."""
    return _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1", "sha2"])],
        commits=[_commit("sha1", "feat: fees (SBX-4)"), _commit("sha2", "fix: totals (SBX-7)")],
        work_items=[_ref("SBX-4", "sha1"), _ref("SBX-7", "sha2")],
        candidates=candidates,
    )


@pytest.mark.parametrize(
    ("key", "own", "other"), [("SBX-7", "sha2", "sha1"), ("SBX-4", "sha1", "sha2")]
)
def test_v4_reports_only_the_commits_of_the_selected_criterions_key(
    key: str, own: str, other: str
) -> None:
    cand = _cand(f"{key}:v1:ac1", "pkg.fees.calc", 2).model_copy(update={"gate": "review"})
    bundle = _two_keys([cand])
    result = C9LabelledSuggestions().check(bundle, [], bundle.policy)
    assert result.outcome == "SATISFIED"
    assert f"criterion {key}:v1:ac1" in result.message
    assert f"commit {own};" in result.message and other not in result.message
    assert result.evidence_ids == ["changed:pkg.fees.calc", f"git:commit:{own}"]


def test_v4_multi_key_accepted_match_wins_and_reports_its_own_commit() -> None:
    accepted = _cand("SBX-7:v1:ac1", "pkg.fees.calc", 4).model_copy(update={"gate": "accept"})
    review = _cand("SBX-4:v1:ac1", "pkg.fees.calc", 1).model_copy(update={"gate": "review"})
    bundle = _two_keys([accepted, review])
    result = C9LabelledSuggestions().check(bundle, [], bundle.policy)
    assert result.outcome == "SATISFIED" and "PROVISIONAL" not in result.message
    assert result.evidence_ids == ["changed:pkg.fees.calc", "git:commit:sha2"]


def test_v4_end_to_end_provisional_c9_alongside_an_overall_pass() -> None:
    """Whole pipeline: every governance rule passes, C9@4 is satisfied only by an unverified
    suggestion, so the verdict is PASS and C9 says PROVISIONAL with its supporting evidence."""
    from tests.unit.test_rules import KEY, approval, edit, facts
    from tests.unit.test_rules import bundle as governed_bundle
    from tests.unit.test_rules import commit as governed_commit

    sha = governed_commit(10).sha
    base = governed_bundle(
        lifecycle=[facts(approvals=[approval(5)], edits=[3])],
        edits=[edit(3)],
        commits=[10],
        governance_changes=[],
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", [sha])],
    )
    suggestion = _cand(f"{KEY}:v1:ac1", "pkg.fees.calc", 2).model_copy(update={"gate": "review"})
    bundle = base.model_copy(
        update={
            "work_items": [*base.work_items, _ref(KEY, sha)],
            "candidates": [suggestion],
            "semantic_run": SEMANTIC_RUN,
            "c9_rule_version": "4",
        }
    )
    verdict = evaluate_bundle(bundle, "0" * 64)
    assert verdict.value == "PASS"
    assert "C9@4" in verdict.ruleset_version
    c9 = next(r for r in verdict.results if r.case == "C9")
    assert c9.outcome == "SATISFIED" and c9.message.startswith("PROVISIONAL:")
    assert f"criterion {KEY}:v1:ac1" in c9.message and "gate review" in c9.message
    assert c9.evidence_ids == ["changed:pkg.fees.calc", f"git:commit:{sha}"]


def test_v4_keeps_the_unrelated_function_check_and_keyless_check() -> None:
    other = _cand("SBX-4:v1:ac1", "pkg.fees.calc", 1).model_copy(update={"gate": "review"})
    unrelated = _keyed("pkg.other.format_receipt", "pkg/other.py", [other])
    result = C9LabelledSuggestions().check(unrelated, [], unrelated.policy)
    assert (result.outcome, result.severity) == ("VIOLATED", "review")
    assert "top-5" in result.message
    keyless = _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1"])],
        commits=[_commit("sha1", "cleanup")],
        work_items=[],
        candidates=[],
    )
    assert C9LabelledSuggestions().check(keyless, [], keyless.policy).outcome == "VIOLATED"


def test_v4_abstained_criterion_never_explains() -> None:
    cand = _cand("SBX-4:v1:ac1", "pkg.fees.calc", 1).model_copy(update={"gate": "abstain"})
    bundle = _keyed("pkg.fees.calc", "pkg/fees.py", [cand])
    assert C9LabelledSuggestions().check(bundle, [], bundle.policy).outcome == "VIOLATED"


def test_v4_treats_conftest_as_a_test_file_and_v3_does_not() -> None:
    bundle = _bundle(
        changed=[_ce("pkg.conftest.db", "pkg/conftest.py", ["sha1"])],
        commits=[_commit("sha1", "cleanup")],
        work_items=[],
        candidates=[],
    )
    assert C9LabelledSuggestions().check(bundle, [], bundle.policy).outcome == "NOT_APPLICABLE"
    assert C9Advisory().check(bundle, [], bundle.policy).outcome == "VIOLATED"  # v3 unchanged


# Every path whose test-file answer differs between C9@1-3 and C9@4, plus unchanged controls.
# Mirrors the table in docs/specs/c9-rule-versions.md: (path, C9@1-3 says test, C9@4 says test).
TEST_RULE_DIFFERENCES = [
    ("airflow/utils/latest_only.py", True, False),  # "test_" inside a word: old false positive
    ("pkg/attest_signer.py", True, False),
    ("pkg/latest_utils/x.py", True, False),
    ("Tests/Foo.py", True, False),  # C9@4 is case-sensitive
    ("pkg/TEST_x.py", True, False),
    ("pkg/Fees_Test.py", True, False),
    ("pkg/test/helpers.py", False, True),  # test/ folder: old false negative
    ("pkg/conftest.py", False, True),  # conftest: old false negative (AR-03)
    ("src/_pytest/fixtures.py", False, True),  # folder ending in "test/": new false positive
    ("airflow/latest/x.py", False, True),
    ("tests/unit/test_x.py", True, True),  # unchanged controls
    ("pkg/test_fees.py", True, True),
    ("pkg/fees_test.py", True, True),
    ("pkg/fees.py", False, False),
]


@pytest.mark.parametrize(("path", "old", "new"), TEST_RULE_DIFFERENCES)
def test_v4_test_file_rule_differs_from_v1_to_v3(path: str, old: bool, new: bool) -> None:
    assert (_is_test_path(path), is_test_path(path)) == (old, new)
    keyless = _bundle(
        changed=[_ce("pkg.mod.fn", path, ["sha1"])],
        commits=[_commit("sha1", "cleanup")],
        work_items=[],
        candidates=[],
    )
    expected = {True: "NOT_APPLICABLE", False: "VIOLATED"}
    assert C9Advisory().check(keyless, [], keyless.policy).outcome == expected[old]
    assert C9LabelledSuggestions().check(keyless, [], keyless.policy).outcome == expected[new]


def test_v4_never_blocks() -> None:
    bundle = _bundle(
        changed=[_ce("pkg.fees.calc", "pkg/fees.py", ["sha1"])],
        commits=[_commit("sha1", "cleanup")],
        work_items=[],
        candidates=[],
    )
    policy = bundle.policy.model_copy(update={"cases": {"C9": CasePolicy(severity="block")}})
    result = C9LabelledSuggestions().check(bundle, [], policy)
    assert (result.outcome, result.severity) == ("VIOLATED", "review")


@pytest.mark.parametrize("version", [None, "3"])
def test_old_bundles_keep_their_own_c9_result(version: str | None) -> None:
    """C9@1-3 bundles replay with their own rule: C9@4 wording and the conftest fix never apply."""
    cand = _cand("SBX-4:v1:ac1", "pkg.fees.calc", 1).model_copy(update={"gate": "review"})
    bundle = _bundle(
        changed=[
            _ce("pkg.fees.calc", "pkg/fees.py", ["sha1"]),
            _ce("pkg.conftest.db", "pkg/conftest.py", ["sha2"]),
        ],
        commits=[_commit("sha1", "feat: fees (SBX-4)"), _commit("sha2", "cleanup")],
        work_items=[_ref("SBX-4", "sha1")],
        candidates=[cand],
    ).model_copy(update={"semantic_run": SEMANTIC_RUN, "c9_rule_version": version})
    verdict = evaluate_bundle(bundle, "0" * 64)
    c9 = next(r for r in verdict.results if r.case == "C9")
    expected_rule = C9Advisory() if version == "3" else C9UnexplainedChange()
    assert c9 == expected_rule.check(bundle, [], bundle.policy)
    assert c9.outcome == "VIOLATED" and "PROVISIONAL" not in c9.message  # conftest still flagged
    assert f"C9@{version or 2}" in verdict.ruleset_version


def test_pr_body_key_cannot_explain_a_commit_or_changed_function():
    ref = _ref("SBX-4", "a" * 40).model_copy(update={"found_in": "pr_body", "commit_sha": None})
    b = _bundle(
        changed=[_ce("pkg.mod.f", "pkg/mod.py", ["a" * 40])],
        commits=[_commit("a" * 40, "No ticket in this commit")],
        work_items=[ref],
        candidates=[_cand("SBX-4:v1:ac1", "pkg.mod.f", 1)],
    )
    result = C9LabelledSuggestions().check(b, [], b.policy)
    assert result.outcome == "VIOLATED"
    assert "no work-item key" in result.message
