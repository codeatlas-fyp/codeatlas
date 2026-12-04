"""Frozen runs with criteria split from the verified cutoff text (frozen fix, B4).

Synthetic only: the recorded sandbox PR, its throwaway git repository, and v4 cutoff evidence
written by tests/frozen_cutoff_builder.py. The collect switch `cutoff_criteria` is off by
default; these tests turn it on explicitly.
"""

from __future__ import annotations

import dataclasses
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from codeatlas.bundle.replay import replay
from codeatlas.bundle.store import BundleStore, load_bundle, load_verdict
from codeatlas.cli import app
from codeatlas.collect.cutoff_text import CUTOFF_SOURCE, text_fingerprint
from codeatlas.collect.frozen import load_frozen_case
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.errors import CodeAtlasError, CollectionError, ConfigError
from codeatlas.logging import EventLog
from codeatlas.pipeline import (
    ChangeSources,
    CollectRequest,
    PullRequestTarget,
    collect_and_evaluate,
    collect_bundle,
    evaluate_bundle,
)
from codeatlas.schema import EvidenceBundle
from tests.frozen_cutoff_builder import WIKI_TEXT, snapshot
from tests.integration.test_frozen_case import _make_v4
from tests.integration.test_frozen_case import frozen_case as frozen_case  # noqa: F401
from tests.integration.test_pipeline_pr import RecordedGitHub, _request
from tests.integration.test_pipeline_pr import sandbox as sandbox  # noqa: F401
from tests.integration.test_pipeline_pr import sandbox as sandbox_fixture  # noqa: F401

# `sandbox_fixture` is the name the imported frozen_case fixture asks for.
LIFECYCLE_RULES = ("C1", "C3", "C4", "C6", "C8")
NO_CRITERIA_NOTE = "no acceptance criteria found in the linked requirements"


class KeyedGitHub(RecordedGitHub):
    """The recorded sandbox PR with its Jira key text replaced (to make multi- and no-key PRs)."""

    def __init__(self, shas: dict[str, str], key_text: str) -> None:
        super().__init__(shas)
        self._key_text = key_text

    def _load(self, number: int, name: str) -> Any:
        data = json.dumps(super()._load(number, name))
        return json.loads(data.replace("SBX-4", self._key_text))


class V4Jira:
    """A contract-v4 Jira source over synthetic cutoff snapshots; never reads current Jira."""

    contract_v4 = True

    def __init__(self, snapshots: dict[str, dict[str, Any]]) -> None:
        self._snapshots = snapshots

    def fetch_cutoff_snapshot(self, key: str) -> dict[str, Any]:
        if key not in self._snapshots:
            raise ConfigError(f"Frozen case lacks required evidence: {key}")
        return deepcopy(self._snapshots[key])

    def group_members(self, group: str) -> set[str]:
        raise CollectionError("jira", status=403, retryable=False, detail="membership unavailable")

    def fetch_issue(self, key: str) -> dict[str, Any]:
        raise AssertionError("a frozen v4 run must not read the as-fetched issue")

    fetch_changelog = fetch_status_categories = fetch_issue


def _collect(
    shas: dict[str, str],
    snapshots: dict[str, dict[str, Any]],
    *,
    key_text: str = "SBX-4",
    on: bool = True,
) -> EvidenceBundle:
    request = dataclasses.replace(_request(1), cutoff_criteria=on)
    sources = ChangeSources(github=KeyedGitHub(shas, key_text), git=LocalRepo(Path(shas["path"])))
    return collect_bundle(request, V4Jira(snapshots), EventLog("t"), sources)


def _assert_no_requirement_history(bundle: EvidenceBundle) -> None:
    assert bundle.versions == [] and bundle.lifecycle == [] and bundle.change_events == []


def test_keyed_run_splits_the_cutoff_text_with_provenance(
    sandbox: dict[str, str], tmp_path: Path
) -> None:
    bundle = _collect(sandbox, {"SBX-4": snapshot(tmp_path, "SBX-4")})

    assert bundle.criteria
    assert all(c.criterion_id.startswith("SBX-4:v1:ac") for c in bundle.criteria)
    for c in bundle.criteria:
        assert c.source == CUTOFF_SOURCE and c.timeline_complete is False
        assert c.text_sha256 == text_fingerprint(WIKI_TEXT)
    _assert_no_requirement_history(bundle)
    criterion_ids = {c.criterion_id for c in bundle.criteria}
    assert bundle.candidates and {c.criterion_id for c in bundle.candidates} <= criterion_ids
    assert bundle.semantic_run is not None
    assert bundle.semantic_run.criteria_source == "frozen_cutoff_snapshot"
    notes = "\n".join(bundle.collection_notes)
    assert "SBX-4: 1 criteria split from the verified cutoff snapshot" in notes
    assert "not proof of implementation" in notes
    assert (
        "ranking for this key uses the cutoff-text criteria with BM25 only; the earlier note "
        "'semantic ranking unavailable without a historical version identity' concerns "
        "requirement versions, which are not built"
    ) in notes
    assert NO_CRITERIA_NOTE not in notes
    # The skip and its notes are unchanged.
    assert "SBX-4: cutoff text and state are snapshots; lifecycle history is incomplete" in notes
    assert bundle.frozen_jira_cutoff is not None and "SBX-4" in bundle.frozen_jira_cutoff


def test_switch_off_is_the_old_frozen_run(sandbox: dict[str, str], tmp_path: Path) -> None:
    bundle = _collect(sandbox, {"SBX-4": snapshot(tmp_path, "SBX-4")}, on=False)
    assert bundle.criteria == [] and bundle.candidates == [] and bundle.semantic_run is None
    assert NO_CRITERIA_NOTE in bundle.collection_notes
    assert not any("cutoff snapshot" in n for n in bundle.collection_notes)
    _assert_no_requirement_history(bundle)


def test_multi_key_run_handles_each_key_on_its_own(sandbox: dict[str, str], tmp_path: Path) -> None:
    snapshots = {
        "SBX-4": snapshot(tmp_path / "a", "SBX-4"),
        "SBX-7": snapshot(tmp_path / "b", "SBX-7", text="First rule. Second rule."),
        "SBX-8": snapshot(tmp_path / "c", "SBX-8", status="created_text_only"),
    }
    bundle = _collect(sandbox, snapshots, key_text="SBX-4 SBX-7 SBX-8")

    assert {w.key for w in bundle.work_items} == {"SBX-4", "SBX-7", "SBX-8"}
    assert {c.key for c in bundle.criteria} == {"SBX-4", "SBX-7"}
    assert [c.text for c in bundle.criteria if c.key == "SBX-7"] == ["First rule.", "Second rule."]
    assert (
        "SBX-8: no criteria from the cutoff snapshot: cutoff text status is created_text_only "
        "(criteria need: reconstructed)" in bundle.collection_notes
    )
    _assert_no_requirement_history(bundle)


def test_no_key_run_has_no_criteria_and_no_cutoff_notes(
    sandbox: dict[str, str], tmp_path: Path
) -> None:
    bundle = _collect(sandbox, {}, key_text="no key")
    assert bundle.work_items == [] and bundle.criteria == []
    assert bundle.frozen_jira_cutoff == {}
    assert not any("cutoff snapshot" in n for n in bundle.collection_notes)


def _unvalidated(tmp_path: Path) -> dict[str, Any]:
    return snapshot(tmp_path, "SBX-4") | {"text": 42}


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (_unvalidated, "malformed snapshot (text is not a string)"),
        (lambda p: snapshot(p, "SBX-4", text=""), "cutoff text is empty"),
        (
            lambda p: snapshot(p, "SBX-4", status="created_text_only"),
            "cutoff text status is created_text_only",
        ),
        (
            lambda p: snapshot(p, "SBX-4", status="unverifiable"),
            "cutoff text status is unverifiable",
        ),
    ],
    ids=["unvalidated", "empty", "created_text_only", "unverifiable"],
)
def test_incomplete_evidence_gives_no_criteria_and_says_why(
    sandbox: dict[str, str], tmp_path: Path, make: Any, reason: str
) -> None:
    bundle = _collect(sandbox, {"SBX-4": make(tmp_path)})
    assert bundle.criteria == [] and bundle.candidates == []
    assert any(
        n.startswith(f"SBX-4: no criteria from the cutoff snapshot: {reason}")
        for n in (bundle.collection_notes)
    )
    assert NO_CRITERIA_NOTE in bundle.collection_notes
    _assert_no_requirement_history(bundle)


def test_lifecycle_rules_stay_insufficient_and_the_bundle_replays(
    sandbox: dict[str, str], tmp_path: Path
) -> None:
    request = dataclasses.replace(_request(1), cutoff_criteria=True)
    sources = ChangeSources(
        github=KeyedGitHub(sandbox, "SBX-4"), git=LocalRepo(Path(sandbox["path"]))
    )
    store = tmp_path / "store"
    bundle_hash, verdict = collect_and_evaluate(
        request,
        V4Jira({"SBX-4": snapshot(tmp_path / "ev", "SBX-4")}),
        BundleStore(store),
        EventLog("t"),
        sources,
    )
    checks = {r.case: r for r in verdict.results}
    for case in LIFECYCLE_RULES:
        assert checks[case].outcome == "INSUFFICIENT_EVIDENCE", case
        assert f"{case}@1-frozen4" in verdict.ruleset_version
    assert load_bundle(store / bundle_hash).criteria
    assert replay(store / bundle_hash, evaluate_bundle).match


def test_real_v4_loader_end_to_end(frozen_case: tuple[Path, Path], tmp_path: Path) -> None:
    """The checksummed frozen case of the existing fixtures, read by the real loader."""
    case, repo = frozen_case
    _make_v4(case, available=True)
    frozen = load_frozen_case(case, repo)
    request = CollectRequest(
        change=None,
        change_label=f"frozen:{case.name}",
        policy=frozen.policy,
        identity_map=frozen.identity_map,
        policy_source=frozen.policy_source,
        identity_map_source=frozen.identity_map_source,
        run_id="t",
        collected_at=frozen.cutoff,
        notes=[],
        target=PullRequestTarget(repo=frozen.repo, number=frozen.number),
        bm25_only=True,
        require_unchanged_jira=True,
        cutoff_criteria=True,
    )
    store = tmp_path / "store"
    bundle_hash, verdict = collect_and_evaluate(
        request,
        frozen.jira,
        BundleStore(store),
        EventLog("t"),
        ChangeSources(github=frozen.github, git=frozen.git),
    )
    bundle = load_bundle(store / bundle_hash)
    text = "Historical title\n\nHistorical description"  # what _make_v4 writes
    assert [c.text for c in bundle.criteria] == ["Historical title\n\nHistorical description."]
    assert all(c.text_sha256 == text_fingerprint(text) for c in bundle.criteria)
    _assert_no_requirement_history(bundle)
    checks = {r.case: r.outcome for r in load_verdict(store / bundle_hash).results}
    assert all(checks[case] == "INSUFFICIENT_EVIDENCE" for case in LIFECYCLE_RULES)
    assert {r.case: r.outcome for r in verdict.results} == checks
    assert replay(store / bundle_hash, evaluate_bundle).match


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"text_sha256": "0" * 64}, "malformed snapshot (text_sha256 does not match the text)"),
        ({"text": 42}, "malformed snapshot (text is not a string)"),
        ({"text_status": 3}, "malformed snapshot (text_status is not a string)"),
        ({"cutoff": None}, "malformed snapshot (cutoff is missing)"),
        ({"cutoff": "2026-10-12T12:00:00"}, "malformed snapshot (cutoff has no timezone)"),
        ({"cutoff": "yesterday"}, "malformed snapshot (cutoff cannot be parsed)"),
        ({"key": None}, "malformed snapshot (cutoff snapshot has no key)"),
        ({"key": "SBX-99"}, "malformed snapshot (snapshot key is SBX-99)"),
    ],
    ids=[
        "hash_mismatch",
        "text_not_str",
        "status_not_str",
        "missing_cutoff",
        "naive_cutoff",
        "garbled_cutoff",
        "missing_key",
        "wrong_key",
    ],
)
def test_malformed_snapshot_costs_only_its_key(
    sandbox: dict[str, str], tmp_path: Path, change: dict[str, Any], reason: str
) -> None:
    snapshots = {
        "SBX-4": snapshot(tmp_path / "a", "SBX-4") | change,
        "SBX-7": snapshot(tmp_path / "b", "SBX-7"),
    }
    bundle = _collect(sandbox, snapshots, key_text="SBX-4 SBX-7")  # the run completes
    assert {c.key for c in bundle.criteria} == {"SBX-7"}
    assert f"SBX-4: no criteria from the cutoff snapshot: {reason}" in bundle.collection_notes
    _assert_no_requirement_history(bundle)


FIXED_RUN = "0" * 32


class _FixedUuid:
    hex = FIXED_RUN


def _cli(case: Path, repo: Path, store: Path, *extra: str) -> tuple[int, str, Path | None]:
    args = ["collect-frozen", "--case", str(case), "--repo-path", str(repo), "--store", str(store)]
    result = CliRunner().invoke(app, [*args, *extra])
    folders = [p for p in store.iterdir() if p.is_dir()] if store.is_dir() else []
    return result.exit_code, result.output, folders[0] if folders else None


def _legacy_request(case: Path, repo: Path) -> CollectRequest:
    """Exactly the request collect-frozen built before the hidden options existed."""
    frozen = load_frozen_case(case, repo)
    return CollectRequest(
        change=None,
        change_label=f"frozen:{case.name}",
        policy=frozen.policy,
        identity_map=frozen.identity_map,
        policy_source=frozen.policy_source,
        identity_map_source=frozen.identity_map_source,
        run_id=FIXED_RUN,
        collected_at=frozen.cutoff,
        notes=["Offline frozen evidence; status and membership depend on recorded sources."],
        target=PullRequestTarget(repo=frozen.repo, number=frozen.number),
        bm25_only=True,
        require_unchanged_jira=True,
    )


def test_default_cli_run_is_unchanged(
    frozen_case: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case, repo = frozen_case
    _make_v4(case, available=True)
    monkeypatch.setattr("codeatlas.cli.uuid.uuid4", lambda: _FixedUuid())
    code, output, folder = _cli(case, repo, tmp_path / "cli")
    assert folder is not None, output
    frozen = load_frozen_case(case, repo)
    legacy_hash, legacy_verdict = collect_and_evaluate(
        _legacy_request(case, repo),
        frozen.jira,
        BundleStore(tmp_path / "legacy"),
        EventLog(FIXED_RUN),
        ChangeSources(github=frozen.github, git=frozen.git),
    )
    assert folder.name == legacy_hash
    assert load_verdict(folder).model_dump() == legacy_verdict.model_dump()
    bundle = load_bundle(folder)
    assert bundle.criteria == [] and bundle.extractor_versions["criteria"] == "criteria@0.1.0"


@pytest.mark.parametrize("extractor", [None, "criteria@0.1.0", "criteria@0.2.0"])
def test_hidden_cli_options_turn_cutoff_criteria_on(
    frozen_case: tuple[Path, Path], tmp_path: Path, extractor: str | None
) -> None:
    case, repo = frozen_case
    _make_v4(case, available=True)
    extra = ["--cutoff-criteria"] + (["--criteria-extractor", extractor] if extractor else [])
    code, output, folder = _cli(case, repo, tmp_path / "store", *extra)
    assert code in {0, 1, 2} and folder is not None, output
    bundle = load_bundle(folder)
    assert bundle.criteria and all(c.source == CUTOFF_SOURCE for c in bundle.criteria)
    assert bundle.extractor_versions["criteria"] == (extractor or "criteria@0.1.0")
    assert replay(folder, evaluate_bundle).match


def test_unknown_extractor_fails_clearly(frozen_case: tuple[Path, Path], tmp_path: Path) -> None:
    case, repo = frozen_case
    code, output, folder = _cli(
        case, repo, tmp_path / "store", "--cutoff-criteria", "--criteria-extractor", "criteria@9"
    )
    assert code == 2 and folder is None
    assert "unknown criteria extractor" in output and "criteria@9" in output  # wrapped in a box


def test_non_default_extractor_without_the_switch_fails(
    frozen_case: tuple[Path, Path], tmp_path: Path
) -> None:
    case, repo = frozen_case
    _make_v4(case, available=True)
    code, output, folder = _cli(
        case, repo, tmp_path / "store", "--criteria-extractor", "criteria@0.2.0"
    )
    assert code == 2 and folder is None
    flat = " ".join(output.replace(chr(0x2502), " ").split())  # the message is wrapped in a box
    assert "--criteria-extractor has no effect without --cutoff-criteria" in flat


def test_default_extractor_without_the_switch_is_unchanged(
    frozen_case: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case, repo = frozen_case
    _make_v4(case, available=True)
    monkeypatch.setattr("codeatlas.cli.uuid.uuid4", lambda: _FixedUuid())
    plain = _cli(case, repo, tmp_path / "plain")
    explicit = _cli(case, repo, tmp_path / "explicit", "--criteria-extractor", "criteria@0.1.0")
    assert plain[2] is not None and explicit[2] is not None, explicit[1]
    assert (plain[0], plain[2].name) == (explicit[0], explicit[2].name)
    bundle = load_bundle(explicit[2])
    assert bundle.criteria == [] and bundle.extractor_versions["criteria"] == "criteria@0.1.0"


def test_pipeline_refuses_an_unknown_extractor(sandbox: dict[str, str], tmp_path: Path) -> None:
    request = dataclasses.replace(
        _request(1), cutoff_criteria=True, criteria_extractor="criteria@9"
    )
    sources = ChangeSources(
        github=KeyedGitHub(sandbox, "SBX-4"), git=LocalRepo(Path(sandbox["path"]))
    )
    jira = V4Jira({"SBX-4": snapshot(tmp_path, "SBX-4")})
    with pytest.raises(CodeAtlasError, match="Unknown criteria extractor: criteria@9"):
        collect_bundle(request, jira, EventLog("t"), sources)


def test_bundle_records_the_extractor_actually_used(
    sandbox: dict[str, str], tmp_path: Path
) -> None:
    request = dataclasses.replace(
        _request(1), cutoff_criteria=True, criteria_extractor="criteria@0.2.0"
    )
    sources = ChangeSources(
        github=KeyedGitHub(sandbox, "SBX-4"), git=LocalRepo(Path(sandbox["path"]))
    )
    bundle = collect_bundle(
        request, V4Jira({"SBX-4": snapshot(tmp_path, "SBX-4")}), EventLog("t"), sources
    )
    assert [c.text for c in bundle.criteria][-3:] == [
        "pkg.mod.alpha",
        "pkg.mod.beta",
        "pkg.mod.gamma",
    ]
    assert bundle.extractor_versions["criteria"] == "criteria@0.2.0"


def test_hidden_options_are_not_in_the_help() -> None:
    output = CliRunner().invoke(app, ["collect-frozen", "--help"]).output
    assert "--cutoff-criteria" not in output and "--criteria-extractor" not in output
