"""C9@5 (opt-in): changes whose evidence is missing are undetermined, never passed or flagged.

Synthetic only: a git repository built in tmp_path (key prefix SBX, author `t <t@example.test>`),
a synthetic GitHub source for its commits, and v4 cutoff evidence written by
tests/frozen_cutoff_builder.py and read back by the real v4 loader method. Every bundle comes
from the real collection path (`collect_bundle`: attribution, cutoff criteria, BM25 ranking);
a few tests then remove one piece of evidence from such a bundle.
"""

from __future__ import annotations

import dataclasses
import itertools
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from codeatlas.api.cases import evaluate_stored
from codeatlas.bundle.canonical import canonical_bytes
from codeatlas.bundle.replay import replay
from codeatlas.bundle.store import BundleStore, load_bundle, load_verdict
from codeatlas.cli import app
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.collect.jira.recorder import FixtureJiraSource
from codeatlas.errors import ConfigError, GitEvidenceIncomplete
from codeatlas.evaluate.links import bundle_links
from codeatlas.evaluate.rules import default_rules, ruleset_version
from codeatlas.evaluate.rules.c9_attribution_aware import C9AttributionAware
from codeatlas.evaluate.rules.c9_evidence_aware import C9EvidenceAware
from codeatlas.evaluate.rules.c9_unexplained_change import C9LabelledSuggestions
from codeatlas.evaluate.verdict import decide
from codeatlas.logging import EventLog
from codeatlas.pipeline import ChangeSources, collect_and_evaluate, collect_bundle, evaluate_bundle
from codeatlas.schema import CheckResult, EvidenceBundle
from tests.frozen_cutoff_builder import snapshot
from tests.integration.test_cutoff_criteria import V4Jira, _cli, _FixedUuid
from tests.integration.test_frozen_case import _make_v4
from tests.integration.test_frozen_case import frozen_case as frozen_case  # noqa: F401
from tests.integration.test_frozen_fix_xfail import _commit, _git, _new_repo, _remove_loose_object
from tests.integration.test_git_preflight import _drop_head_fees_blob
from tests.integration.test_pipeline_pr import JIRA, _request, _sources
from tests.integration.test_pipeline_pr import sandbox as sandbox  # noqa: F401
from tests.integration.test_pipeline_pr import sandbox as sandbox_fixture  # noqa: F401

FEES = '''"""Late fees."""


def calculate_late_fee(days_overdue):
    """Return the late fee for the overdue days."""
    return days_overdue * 25


def is_fee_waivable(days_overdue, first_offence):
    """First offenders can waive fees under one week."""
    return first_offence and days_overdue <= 7


def format_receipt(name, title, fee):
    """Format a receipt line for a late fee charge."""
    return f"{name}: {title} {fee}"
'''
# Unrelated functions, so the corpus has more than five entities and top-5 means something.
ZOO = "\n\n".join(
    f'def {name}(x):\n    """{doc}"""\n    return x\n'
    for name, doc in [
        ("compress_audio_frames", "Pack audio frames with a lossless codec."),
        ("parse_weather_station", "Read a weather station record."),
        ("render_star_chart", "Draw a chart of the night sky."),
        ("hash_garden_plot", "Fingerprint a garden plot layout."),
        ("sort_train_timetable", "Order train departures by platform."),
        ("tune_violin_string", "Adjust a violin string pitch."),
        ("count_bird_songs", "Tally bird songs in a recording."),
    ]
)
ROUND = '''

def round_fee_to_cents(fee):
    """Round the late fee to cents for display on receipts."""
    return round(fee, 2)
'''
SBX4_TEXT = "Round the late fee to cents\n\nThe late fee on receipts is rounded to cents."

# name -> (file, old, new); "" as old means append. Each edit changes exactly one function.
EDITS = {
    "round": ("pkg/fees.py", "", ROUND),  # adds pkg.fees.round_fee_to_cents
    "waiver": ("pkg/fees.py", "<= 7", "<= 8"),  # pkg.fees.is_fee_waivable
    "audio": ("pkg/zoo.py", "return x\n", "return x + 1\n"),  # pkg.zoo.compress_audio_frames
    "late": ("pkg/fees.py", "* 25", "* 30"),  # pkg.fees.calculate_late_fee
}
ROUND_FN, WAIVER_FN = "pkg.fees.round_fee_to_cents", "pkg.fees.is_fee_waivable"
AUDIO_FN, LATE_FN = "pkg.zoo.compress_audio_frames", "pkg.fees.calculate_late_fee"


class SyntheticGitHub:
    """GitHub answers for one synthetic PR (base..head, the given commits, no reviews)."""

    def __init__(self, base: str, head: str, commits: list[tuple[str, str]]) -> None:
        self._base, self._head, self._commits = base, head, commits

    def pull_request(self, repo: str, number: int) -> dict[str, Any]:
        return {
            "number": number,
            "title": "Late fee display",
            "body": "",
            "state": "open",
            "base": {"ref": "main", "sha": self._base},
            "head": {"ref": "late-fee", "sha": self._head},
            "merged": False,
            "labels": [],
            "user": {"login": "user-01"},
            "created_at": "2026-10-08T09:00:00Z",
            "updated_at": "2026-10-08T09:30:00Z",
        }

    def commits(self, repo: str, number: int) -> list[dict[str, Any]]:
        person = {"name": "t", "email": "t@example.test", "date": "2026-10-08T09:15:00Z"}
        return [
            {
                "sha": sha,
                "commit": {"message": message, "author": person, "committer": person},
                "author": {"login": "user-01"},
                "committer": {"login": "user-01"},
            }
            for sha, message in self._commits
        ]

    def reviews(self, repo: str, number: int) -> list[dict[str, Any]]:
        return []


def build_pr(
    tmp_path: Path, steps: list[tuple[str, str]]
) -> tuple[Path, str, list[tuple[str, str]]]:
    """A repo with base (fees + zoo) and one commit per (message, edit name)."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    repo = _new_repo(tmp_path)
    files = {"pkg/fees.py": FEES, "pkg/zoo.py": ZOO}
    base = _commit(repo, files, "init", "2026-01-01T00:00:00")
    commits = []
    for day, (message, edit) in enumerate(steps, start=2):
        path, old, new = EDITS[edit]
        files[path] = files[path] + new if not old else files[path].replace(old, new, 1)
        sha = _commit(repo, {path: files[path]}, message, f"2026-01-{day:02d}T00:00:00")
        commits.append((sha, message))
    return repo, base, commits


def snapshots(tmp_path: Path) -> dict[str, dict[str, Any]]:
    """SBX-4: reconstructed cutoff text about rounding; SBX-9: unverifiable (no text)."""
    return {
        "SBX-4": snapshot(tmp_path / "ev4", "SBX-4", text=SBX4_TEXT),
        "SBX-9": snapshot(tmp_path / "ev9", "SBX-9", status="unverifiable"),
    }


def collect(
    tmp_path: Path,
    steps: list[tuple[str, str]],
    *,
    cutoff_criteria: bool = True,
    strict: bool = False,
    drop: tuple[int, str] | None = None,
    **request: Any,
) -> EvidenceBundle:
    """Collect the synthetic PR through the real pipeline; `drop` removes (commit index, path)'s
    blob from the clone first, as a blobless clone that never fetched it would lack it."""
    repo, base, commits = build_pr(tmp_path / "git", steps)
    if drop is not None:
        index, path = drop
        _remove_loose_object(repo, _git(repo, "rev-parse", f"{commits[index][0]}:{path}"))
    req = dataclasses.replace(
        _request(1), cutoff_criteria=cutoff_criteria, strict_git_evidence=strict, **request
    )
    github = SyntheticGitHub(base, commits[-1][0], commits)
    sources = ChangeSources(github=github, git=LocalRepo(repo))
    return collect_bundle(req, V4Jira(snapshots(tmp_path)), EventLog("t"), sources)


def c9(bundle: EvidenceBundle, rule: Any = None) -> CheckResult:
    rule = rule or C9EvidenceAware()
    return rule.check(bundle, bundle_links(bundle), bundle.policy)  # type: ignore[no-any-return]


MIX = [
    ("SBX-4 round the fee", "round"),
    ("tidy waiver", "waiver"),
    ("SBX-4 audio", "audio"),
    ("SBX-9 late fee", "late"),
]


# ---- the four states on one real bundle -----------------------------------------------------


def test_mix_gives_every_state_and_a_flag_wins(tmp_path: Path) -> None:
    bundle = collect(tmp_path, MIX)
    assert sorted(ce.entity_id or "" for ce in bundle.changed) == sorted(
        [AUDIO_FN, LATE_FN, WAIVER_FN, ROUND_FN]
    )
    result = c9(bundle)
    assert (result.outcome, result.severity, result.required) == ("VIOLATED", "review", False)
    assert result.message.startswith("2 changed entity(ies) flagged")
    assert WAIVER_FN in result.message and AUDIO_FN in result.message
    assert (
        f"1 undetermined (evidence missing): {LATE_FN} (SBX-9 has no criteria in the bundle)"
        in result.message
    )
    assert f"1 explained: {ROUND_FN} (criterion SBX-4:v1:ac1, cutoff snapshot" in result.message
    assert result.message.isascii()
    assert decide([result]) == "REVIEW"
    # C9@4 on the same bundle counts the SBX-9 function as unexplained.
    old = c9(bundle, C9LabelledSuggestions())
    assert old.outcome == "VIOLATED" and old.message.startswith("3 changed entity(ies)")


def test_explained_only_is_provisional_and_carries_provenance(tmp_path: Path) -> None:
    bundle = collect(tmp_path, [("SBX-4 round the fee", "round")])
    (criterion,) = bundle.criteria
    result = c9(bundle)
    assert (result.outcome, result.required) == ("SATISFIED", False)
    assert result.message.startswith("PROVISIONAL: all 1 changed non-test entities")
    assert criterion.cutoff is not None and criterion.text_sha256 is not None
    cutoff, sha = criterion.cutoff.isoformat(), criterion.text_sha256[:12]
    provenance = f"cutoff snapshot {cutoff}, text sha256 {sha}, edit timeline incomplete"
    assert f"criterion SBX-4:v1:ac1, {provenance}; fused rank 1" in result.message
    assert "suggestion not accepted" in result.message
    (change,) = bundle.changed
    assert change.evidence_id in result.evidence_ids
    assert f"git:commit:{change.commit_shas[0]}" in result.evidence_ids
    assert decide([result]) == "PASS"
    assert c9(bundle, C9LabelledSuggestions()).outcome == "SATISFIED"  # same meaning as C9@4


def test_undetermined_only_is_required_insufficient_evidence(tmp_path: Path) -> None:
    bundle = collect(tmp_path, [("SBX-9 late fee", "late")])
    result = c9(bundle)
    assert (result.outcome, result.severity, result.required) == (
        "INSUFFICIENT_EVIDENCE",
        "review",
        True,
    )
    assert result.message.startswith("UNDETERMINED: 1 of 1 changed non-test entities")
    assert f"{LATE_FN} (SBX-9 has no criteria in the bundle)" in result.message
    assert decide([result]) == "UNKNOWN"  # never PASS
    assert c9(bundle, C9LabelledSuggestions()).outcome == "VIOLATED"


def test_without_cutoff_criteria_keyed_changes_are_undetermined(tmp_path: Path) -> None:
    """The default frozen run builds no criteria: C9@4 flags every keyed function, C9@5 does not."""
    bundle = collect(
        tmp_path,
        [("SBX-4 round the fee", "round"), ("SBX-4 audio", "audio")],
        cutoff_criteria=False,
    )
    assert bundle.criteria == [] and bundle.candidates == []
    result = c9(bundle)
    assert result.outcome == "INSUFFICIENT_EVIDENCE" and result.required
    assert result.message.count("SBX-4 has no criteria in the bundle") == 2
    assert c9(bundle, C9LabelledSuggestions()).outcome == "VIOLATED"


def test_keyless_change_stays_unexplained(tmp_path: Path) -> None:
    result = c9(collect(tmp_path, [("tidy waiver", "waiver")]))
    assert result.outcome == "VIOLATED"
    assert f"{WAIVER_FN} (all 1 commit(s) had no work-item key" in result.message


# ---- missing git evidence -------------------------------------------------------------------


def test_missing_git_object_in_tolerant_collection_is_undetermined(tmp_path: Path) -> None:
    """Both commits' diffs read the middle state of fees.py; its blob is gone from the clone."""
    steps = [("SBX-4 round the fee", "round"), ("tidy waiver", "waiver")]
    bundle = collect(tmp_path, steps, drop=(0, "pkg/fees.py"))
    assert {ce.entity_id: ce.commit_shas for ce in bundle.changed} == {
        ROUND_FN: [],
        WAIVER_FN: [],
    }
    result = c9(bundle)
    assert result.outcome == "INSUFFICIENT_EVIDENCE" and result.required
    assert result.message.count("(no PR commit is attributed to it)") == 2
    # C9@4 reads the dropped attribution as "no key": a flag, not missing evidence.
    assert c9(bundle, C9LabelledSuggestions()).outcome == "VIOLATED"


def test_missing_git_object_in_strict_collection_stops_the_run(tmp_path: Path) -> None:
    steps = [("SBX-4 round the fee", "round"), ("tidy waiver", "waiver")]
    with pytest.raises(GitEvidenceIncomplete) as caught:
        collect(tmp_path, steps, strict=True, drop=(0, "pkg/fees.py"))
    assert caught.value.exit_code == 3


def test_commit_missing_from_the_bundle_is_undetermined(tmp_path: Path) -> None:
    bundle = collect(tmp_path, [("SBX-4 round the fee", "round")])
    result = c9(bundle.model_copy(update={"commits": []}))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert "is not in the bundle)" in result.message


# ---- provenance -----------------------------------------------------------------------------


def _criterion(bundle: EvidenceBundle, **update: Any) -> EvidenceBundle:
    return bundle.model_copy(
        update={"criteria": [c.model_copy(update=update) for c in bundle.criteria]}
    )


@pytest.mark.parametrize(
    "remove",
    [
        lambda b: b.model_copy(update={"criteria": []}),
        lambda b: _criterion(b, text_sha256=None),
        lambda b: _criterion(b, cutoff=None),
        lambda b: _criterion(b, timeline_complete=None),
        lambda b: _criterion(b, source=None),  # claims a requirement version the bundle lacks
        lambda b: b.model_copy(update={"frozen_jira_cutoff": {}}),
    ],
    ids=["no_criterion", "no_sha", "no_cutoff", "no_timeline_flag", "no_source", "no_snapshot"],
)
def test_provenance_absent_is_undetermined(tmp_path: Path, remove: Any) -> None:
    bundle = collect(tmp_path, [("SBX-4 round the fee", "round")])
    assert c9(bundle).outcome == "SATISFIED"  # provenance present
    result = c9(remove(bundle))
    assert result.outcome == "INSUFFICIENT_EVIDENCE" and result.required
    assert ROUND_FN in result.message
    assert (
        "criterion SBX-4:v1:ac1 has no recorded provenance" in result.message
        or "SBX-4 has no criteria in the bundle" in result.message
    )


def test_requirement_version_provenance(sandbox: dict[str, str]) -> None:
    """A live run: criteria come from a RequirementVersion, which is the provenance."""
    bundle = collect_bundle(_request(1), FixtureJiraSource(JIRA), EventLog("t"), _sources(sandbox))
    assert bundle.versions and all(c.source is None for c in bundle.criteria)
    result = c9(bundle)
    assert result.outcome == "SATISFIED"
    assert "payments.fees.round_fee_to_cents (criterion SBX-4:v" in result.message
    assert ", requirement version v" in result.message
    missing = c9(bundle.model_copy(update={"versions": []}))
    assert missing.outcome == "INSUFFICIENT_EVIDENCE"
    assert "has no recorded provenance" in missing.message


# ---- ranking and multi-candidate mixes ------------------------------------------------------


def test_unranked_criteria_are_undetermined_but_abstained_ones_still_flag(tmp_path: Path) -> None:
    bundle = collect(tmp_path, [("SBX-4 round the fee", "round")])
    unranked = c9(bundle.model_copy(update={"candidates": []}))
    assert unranked.outcome == "INSUFFICIENT_EVIDENCE"
    assert "SBX-4's criteria were not ranked" in unranked.message
    abstained = [c.model_copy(update={"gate": "abstain"}) for c in bundle.candidates]
    flagged = c9(bundle.model_copy(update={"candidates": abstained}))
    assert flagged.outcome == "VIOLATED"  # as C9@4: abstained criteria never explain code
    assert "entity not in top-5 semantic candidates" in flagged.message


def test_two_keys_one_explains(tmp_path: Path) -> None:
    result = c9(collect(tmp_path, [("SBX-4 SBX-9 round the fee", "round")]))
    assert result.outcome == "SATISFIED"
    assert f"{ROUND_FN} (criterion SBX-4:v1:ac1" in result.message


def test_two_keys_one_without_criteria_is_undetermined_not_unexplained(tmp_path: Path) -> None:
    """SBX-4 ranks other code for the audio change; SBX-9 could not be checked at all."""
    result = c9(collect(tmp_path, [("SBX-4 SBX-9 audio", "audio")]))
    assert result.outcome == "INSUFFICIENT_EVIDENCE"
    assert f"{AUDIO_FN} (SBX-9 has no criteria in the bundle)" in result.message
    only_sbx4 = c9(collect(tmp_path / "b", [("SBX-4 audio", "audio")]))
    assert only_sbx4.outcome == "VIOLATED"


def test_explained_and_undetermined_mix_is_insufficient(tmp_path: Path) -> None:
    bundle = collect(tmp_path, [("SBX-4 round the fee", "round"), ("SBX-9 late fee", "late")])
    result = c9(bundle)
    assert result.outcome == "INSUFFICIENT_EVIDENCE" and result.required
    assert "1 undetermined:" in result.message and "1 explained:" in result.message
    explained = next(ce for ce in bundle.changed if ce.entity_id == ROUND_FN)
    late = next(ce for ce in bundle.changed if ce.entity_id == LATE_FN)
    assert {explained.evidence_id, late.evidence_id} <= set(result.evidence_ids)


def test_no_non_test_change_is_not_applicable(tmp_path: Path) -> None:
    bundle = collect(tmp_path, [("SBX-4 round the fee", "round")])
    result = c9(bundle.model_copy(update={"changed": []}))
    assert (result.outcome, result.required) == ("NOT_APPLICABLE", False)


# ---- registration: only a bundle that says "5" is judged by C9@5 ----------------------------


def _expected_ruleset(flags: dict[str, bool]) -> str:
    """The ruleset string every flag combination gave before C9@5 existed."""
    c5 = "1" if flags["legacy_c5"] else ("3" if flags["complete_file_inventory"] else "2")
    c9 = (
        "4"
        if flags["labelled_c9"]
        else "3"
        if flags["advisory_c9"]
        else ("2" if flags["semantic_run"] else "1")
    )
    f = "-frozen4" if flags["frozen_cutoff"] else ""
    return f"C1@1{f},C2@1,C3@1{f},C4@1{f},C5@{c5},C6@1{f},C7@0-stub{f},C8@1{f},C9@{c9}"


def test_default_rules_are_unchanged_for_every_existing_flag_combination() -> None:
    names = [
        "legacy_c5",
        "complete_file_inventory",
        "semantic_run",
        "advisory_c9",
        "labelled_c9",
        "frozen_cutoff",
    ]
    for values in itertools.product([False, True], repeat=len(names)):
        flags = dict(zip(names, values, strict=True))
        assert ruleset_version(default_rules(**flags)) == _expected_ruleset(flags), flags
    assert ruleset_version(default_rules()) == "C1@1,C2@1,C3@1,C4@1,C5@2,C6@1,C7@0-stub,C8@1,C9@1"


def test_c9_5_replaces_only_c9_and_keeps_the_frozen_wrappers() -> None:
    for frozen in (False, True):
        old = ruleset_version(default_rules(labelled_c9=True, frozen_cutoff=frozen))
        new = ruleset_version(
            default_rules(labelled_c9=True, frozen_cutoff=frozen, evidence_aware_c9=True)
        )
        assert new == old.replace("C9@4", "C9@5")


@pytest.mark.parametrize("version", ["4", "5", "6"])
def test_stored_bundle_is_judged_by_its_own_c9_version(tmp_path: Path, version: str) -> None:
    bundle = collect(tmp_path, MIX).model_copy(update={"c9_rule_version": version})
    store = BundleStore(tmp_path / "store")
    bundle_hash = store.save(bundle)
    stored = load_bundle(store.folder(bundle_hash))
    verdict = evaluate_bundle(stored, bundle_hash)
    assert verdict.ruleset_version.endswith(f",C9@{version}")
    assert evaluate_stored(stored, bundle_hash).model_dump() == verdict.model_dump()
    rule = {"4": C9LabelledSuggestions, "5": C9EvidenceAware, "6": C9AttributionAware}[version]()
    assert next(r for r in verdict.results if r.case == "C9") == c9(stored, rule)
    store.save_verdict(verdict)
    assert replay(store.folder(bundle_hash), evaluate_bundle).match


# ---- the collect request chooses the version ------------------------------------------------


def test_request_for_c9_5_records_it_and_collect_and_evaluate_uses_it(tmp_path: Path) -> None:
    repo, base, commits = build_pr(tmp_path / "git", MIX)
    request = dataclasses.replace(_request(1), cutoff_criteria=True, c9_rule_version="5")
    sources = ChangeSources(
        github=SyntheticGitHub(base, commits[-1][0], commits), git=LocalRepo(repo)
    )
    store = tmp_path / "store"
    bundle_hash, verdict = collect_and_evaluate(
        request, V4Jira(snapshots(tmp_path)), BundleStore(store), EventLog("t"), sources
    )
    assert load_bundle(store / bundle_hash).c9_rule_version == "5"
    assert verdict.ruleset_version.endswith(",C9@5")
    c9_result = next(r for r in verdict.results if r.case == "C9")
    assert c9_result.outcome == "VIOLATED" and "1 undetermined" in c9_result.message
    assert replay(store / bundle_hash, evaluate_bundle).match


def test_default_and_explicit_c9_4_requests_give_the_same_bytes(tmp_path: Path) -> None:
    default = collect(tmp_path / "a", MIX)
    explicit = collect(tmp_path / "b", MIX, c9_rule_version="4")
    assert default.c9_rule_version == "4"
    assert canonical_bytes(default) == canonical_bytes(explicit)


def test_unknown_c9_version_is_refused_before_collection(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="Unknown C9 rule version: 99"):
        collect(tmp_path, MIX, c9_rule_version="99")


# ---- collect-frozen: hidden --c9-rule-version -----------------------------------------------


def test_c9_option_is_hidden_from_the_help() -> None:
    output = CliRunner().invoke(app, ["collect-frozen", "--help"]).output
    assert "--c9-rule-version" not in output


def test_unknown_c9_option_fails_clearly(frozen_case: tuple[Path, Path], tmp_path: Path) -> None:
    case, repo = frozen_case
    code, output, folder = _cli(case, repo, tmp_path / "store", "--c9-rule-version", "99")
    assert code == 2 and folder is None
    flat = " ".join(output.replace(chr(0x2502), " ").split())  # the message is wrapped in a box
    assert "unknown C9 rule version '99' (known: 4, 5, 6)" in flat


def test_explicit_c9_4_option_is_the_default_run(
    frozen_case: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case, repo = frozen_case
    _make_v4(case, available=True)
    monkeypatch.setattr("codeatlas.cli.uuid.uuid4", lambda: _FixedUuid())
    plain = _cli(case, repo, tmp_path / "plain")
    explicit = _cli(case, repo, tmp_path / "explicit", "--c9-rule-version", "4")
    assert plain[2] is not None and explicit[2] is not None, explicit[1]
    assert (plain[0], plain[2].name) == (explicit[0], explicit[2].name)
    assert load_bundle(plain[2]).c9_rule_version == "4"
    assert load_verdict(plain[2]).ruleset_version.endswith(",C9@4")


@pytest.mark.parametrize("cutoff", [False, True])
def test_c9_5_option_runs_and_replays(
    frozen_case: tuple[Path, Path], tmp_path: Path, cutoff: bool
) -> None:
    case, repo = frozen_case
    _make_v4(case, available=True)
    extra = ["--c9-rule-version", "5"] + (["--cutoff-criteria"] if cutoff else [])
    code, output, folder = _cli(case, repo, tmp_path / "store", *extra)
    assert folder is not None, output
    bundle, verdict = load_bundle(folder), load_verdict(folder)
    assert bundle.c9_rule_version == "5" and verdict.ruleset_version.endswith(",C9@5")
    assert verdict.ruleset_version.startswith("C1@1-frozen4,")  # lifecycle rules unchanged
    result = next(r for r in verdict.results if r.case == "C9")
    assert result == c9(bundle)
    if not cutoff:  # no criteria: the keyed change cannot be judged
        assert result.outcome == "INSUFFICIENT_EVIDENCE" and "has no criteria" in result.message
    assert replay(folder, evaluate_bundle).match
    assert evaluate_stored(bundle, folder.name).model_dump() == verdict.model_dump()


def test_c9_5_option_with_a_missing_git_object_exits_3(
    frozen_case: tuple[Path, Path], request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    case, repo = frozen_case
    _, blob = _drop_head_fees_blob(request.getfixturevalue("sandbox_fixture"))
    store = tmp_path / "store"
    code, output, folder = _cli(case, repo, store, "--c9-rule-version", "5")
    assert code == 3 and folder is None, output
    assert "GitEvidenceIncomplete" in output and blob[:12] in output
    assert not store.exists()


def test_explicit_c9_6_option_records_new_rule(frozen_case, tmp_path):
    case, repo = frozen_case
    _make_v4(case, available=True)
    code, output, folder = _cli(case, repo, tmp_path / "store6", "--c9-rule-version", "6")
    assert code in {0, 1, 2}, output
    assert folder is not None
    assert load_bundle(folder).c9_rule_version == "6"
    assert load_verdict(folder).ruleset_version.endswith(",C9@6")
    assert replay(folder, evaluate_bundle).match
