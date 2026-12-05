"""frozen6 (TECH-006) end to end: collect-frozen --frozen-history on a synthetic v4 case.

The case is the frozen sandbox case of `test_frozen_case.py` turned into contract v4, with a
frozen issue that holds SBX-4's text history. No real dataset file is used.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from codeatlas.api.app import create_app
from codeatlas.api.settings import WebSettings
from codeatlas.bundle.replay import replay
from codeatlas.bundle.store import load_bundle, load_verdict
from codeatlas.cli import app
from codeatlas.pipeline import evaluate_bundle
from codeatlas.schema import EvidenceBundle
from tests.integration.test_frozen_case import _make_v4
from tests.integration.test_frozen_case import frozen_case as frozen_case  # noqa: F401
from tests.integration.test_pipeline_pr import sandbox as sandbox_fixture  # noqa: F401

CREATED = "2024-01-01T00:00:00.000+0000"
BEFORE_COMMITS = "2025-01-01T00:00:00.000+0000"  # the sandbox commits are dated 2025-10-09
AFTER_COMMITS = "2026-01-01T00:00:00.000+0000"  # after every commit, before the cutoff
AFTER_CUTOFF = "2099-01-01T00:00:00.000+0000"
DESCRIPTION = "Round the late fee to cents for display"
REST, ARCHIVE = "jira_rest_cache", "apache_mail_archive"


def _refresh_manifest(case: Path) -> None:
    manifest_path = case / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"] = {
        p.relative_to(case).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in case.rglob("*")
        if p.is_file() and p != manifest_path
    }
    manifest["mandatory_files"] = sorted(manifest["files"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _history(
    case: Path,
    *,
    source: str,
    edit_at: str,
    complete: bool | None = True,
    text_status: str = "reconstructed",
) -> None:
    """At the cutoff SBX-4 reads "Historical title" / DESCRIPTION; the description was edited
    at `edit_at`. A REST copy also has a post-cutoff title edit that must be undone."""
    _make_v4(case, available=False)
    sources = case / "sources"
    cutoff_path = sources / "jira_SBX-4_at_cutoff.txt"
    header = cutoff_path.read_text(encoding="utf-8").split("---\n")[0]
    header = header.replace(
        "reconstruction_status: created_text_only", f"reconstruction_status: {text_status}"
    )
    body = f"Historical title\n\n{DESCRIPTION}\n" if text_status == "reconstructed" else ""
    cutoff_path.write_text(header + "---\n" + body, encoding="utf-8")
    state_path = sources / "jira_SBX-4_state_at_cutoff.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["changelog_complete"] = complete if source == REST else None
    state["source"] = source
    state_path.write_text(json.dumps(state), encoding="utf-8")
    if source == ARCHIVE:
        fields: dict[str, Any] = {
            "created": CREATED,
            "summary": "Historical title",
            "description": "Draft",
        }
        histories: list[dict[str, Any]] = [
            {
                "created": edit_at,
                "archive_mid": "mid-1",
                "items": [{"field": "description", "toString": DESCRIPTION}],
            }
        ]
    else:
        fields = {
            "created": CREATED,
            "summary": "CURRENT TITLE",
            "description": DESCRIPTION,
            "status": {"name": "CURRENT STATUS MUST NOT BE USED"},
        }
        histories = [
            {
                "id": "101",
                "created": edit_at,
                "items": [
                    {"field": "description", "fromString": "Draft", "toString": DESCRIPTION},
                    {"field": "status", "fromString": "Open", "toString": "Done"},
                ],
            },
            {
                "id": "102",
                "created": AFTER_CUTOFF,
                "items": [
                    {
                        "field": "summary",
                        "fromString": "Historical title",
                        "toString": "CURRENT TITLE",
                    }
                ],
            },
        ]
    issue = {
        "key": "SBX-4",
        "source": source,
        "fields": fields,
        "changelog": {"histories": histories},
    }
    (sources / "jira_SBX-4.json").write_text(json.dumps(issue), encoding="utf-8")
    _refresh_manifest(case)


def _run(
    case: Path, repo: Path, store: Path, *, history: bool = True
) -> tuple[EvidenceBundle, Path, dict[str, Any]]:
    args = ["collect-frozen", "--case", str(case), "--repo-path", str(repo), "--store", str(store)]
    result = CliRunner().invoke(app, args + (["--frozen-history"] if history else []))
    assert result.exit_code in {0, 1, 2}, result.output
    folder = next(path for path in store.iterdir() if path.is_dir())
    checks = {check.case: check for check in load_verdict(folder).results}
    return load_bundle(folder), folder, checks


def test_complete_rest_history_without_late_edits_satisfies_c1_and_c6(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source=REST, edit_at=BEFORE_COMMITS)
    bundle, folder, checks = _run(case, repo, tmp_path / "out")
    history = bundle.frozen_jira_cutoff["SBX-4"]["history"]  # type: ignore[index]
    assert {
        k: history[k]
        for k in (
            "schema",
            "status",
            "source",
            "changelog_complete",
            "text_edits",
            "chain_resolved",
        )
    } == {
        "schema": 6,
        "status": "rebuilt",
        "source": REST,
        "changelog_complete": True,
        "text_edits": 1,
        "chain_resolved": True,
    }
    assert history["timing_policy"] == "notification-upper-bound-v1"
    assert history["timing_evidence"][0]["observed_notification_time"] is None
    assert history["timing_evidence"][0]["verified_edit_time"] is not None
    # No fabricated history: only the dated edit is stored, no RequirementVersion or facts.
    assert not bundle.versions and not bundle.lifecycle
    [event] = bundle.change_events
    assert (event.from_value, event.to_value) == ("Draft", DESCRIPTION)
    text = (folder / "bundle.json").read_text(encoding="utf-8")
    assert "CURRENT TITLE" not in text and "CURRENT STATUS MUST NOT BE USED" not in text
    assert {event.field for event in bundle.change_events} == {"description"}
    assert checks["C1"].outcome == "SATISFIED" and checks["C6"].outcome == "SATISFIED"
    for name in ("C3", "C4", "C8"):
        assert checks[name].outcome == "INSUFFICIENT_EVIDENCE"
    verdict = load_verdict(folder)
    assert "C1@1-frozen6" in verdict.ruleset_version
    assert "C6@1-frozen6" in verdict.ruleset_version
    assert "C3@1-frozen4" in verdict.ruleset_version
    assert replay(folder, evaluate_bundle).match


@pytest.mark.parametrize("source", [REST, ARCHIVE])
def test_edit_after_the_commits_violates_c1_and_c6(frozen_case, tmp_path, source):
    case, repo = frozen_case
    _history(case, source=source, edit_at=AFTER_COMMITS)
    bundle, folder, checks = _run(case, repo, tmp_path / "out")
    expected = "INSUFFICIENT_EVIDENCE" if source == ARCHIVE else "VIOLATED"
    assert checks["C1"].outcome == expected and checks["C6"].outcome == expected
    if source == REST:
        assert any(i.startswith("jira:SBX-4:history:") for i in checks["C6"].evidence_ids)
    else:
        history = bundle.frozen_jira_cutoff["SBX-4"]["history"]
        assert history["chain_resolved"] is None
        assert history["timing_evidence"][0]["verified_edit_time"] is None
        assert history["timing_evidence"][0]["ordering_confidence"] == "unknown"
    assert not bundle.versions and not bundle.lifecycle
    if source == ARCHIVE:  # the email has the new text only; the old one is never filled in
        assert [event.from_value for event in bundle.change_events] == [None]
    assert replay(folder, evaluate_bundle).match


@pytest.mark.parametrize("issue_source", ["jira_web", None, ARCHIVE])
def test_unknown_or_mismatched_history_source_is_unavailable(frozen_case, tmp_path, issue_source):
    """The frozen issue's source must be a known one and match the cutoff state's source."""
    case, repo = frozen_case
    _history(case, source=REST, edit_at=AFTER_COMMITS)
    path = case / "sources/jira_SBX-4.json"
    issue = json.loads(path.read_text(encoding="utf-8"))
    issue["source"] = issue_source
    path.write_text(json.dumps(issue), encoding="utf-8")
    _refresh_manifest(case)
    bundle, _, checks = _run(case, repo, tmp_path / "out")
    history = bundle.frozen_jira_cutoff["SBX-4"]["history"]  # type: ignore[index]
    assert history["status"] == "unavailable"
    assert not bundle.change_events
    for name in ("C1", "C6"):
        assert checks[name].outcome == "INSUFFICIENT_EVIDENCE"


def test_archive_history_never_proves_no_edit(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source=ARCHIVE, edit_at=BEFORE_COMMITS)
    _, _, checks = _run(case, repo, tmp_path / "out")
    for name in ("C1", "C6"):
        assert checks[name].outcome == "INSUFFICIENT_EVIDENCE"
        assert "ordering are unknown" in checks[name].message


@pytest.mark.parametrize("complete", [None, False])
def test_rest_history_without_a_known_complete_changelog_is_unknown(
    frozen_case, tmp_path, complete
):
    case, repo = frozen_case
    _history(case, source=REST, edit_at=BEFORE_COMMITS, complete=complete)
    _, _, checks = _run(case, repo, tmp_path / "out")
    assert checks["C1"].outcome == "INSUFFICIENT_EVIDENCE"


def test_rebuilt_text_must_match_the_frozen_cutoff_text(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source=REST, edit_at=BEFORE_COMMITS)
    path = case / "sources/jira_SBX-4.json"
    issue = json.loads(path.read_text(encoding="utf-8"))
    issue["changelog"]["histories"][1]["items"][0]["fromString"] = "Some other title"
    path.write_text(json.dumps(issue), encoding="utf-8")
    _refresh_manifest(case)
    bundle, _, checks = _run(case, repo, tmp_path / "out")
    history = bundle.frozen_jira_cutoff["SBX-4"]["history"]  # type: ignore[index]
    assert history["status"] == "unavailable" and "does not match" in history["reason"]
    assert not bundle.versions and not bundle.change_events
    assert checks["C1"].outcome == "INSUFFICIENT_EVIDENCE"
    assert "does not match the frozen cutoff text" in checks["C1"].message


def test_unverifiable_cutoff_text_stays_unknown(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source=ARCHIVE, edit_at=BEFORE_COMMITS, text_status="unverifiable")
    bundle, _, checks = _run(case, repo, tmp_path / "out")
    assert bundle.frozen_jira_cutoff["SBX-4"]["history"]["status"] == "unavailable"  # type: ignore[index]
    for name in ("C1", "C6"):
        assert checks[name].outcome == "INSUFFICIENT_EVIDENCE"
        assert "unverifiable" in checks[name].message


def test_without_the_flag_the_run_is_the_frozen4_run(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source=REST, edit_at=BEFORE_COMMITS)
    bundle, folder, checks = _run(case, repo, tmp_path / "out", history=False)
    assert "history" not in bundle.frozen_jira_cutoff["SBX-4"]  # type: ignore[index]
    assert not bundle.versions and not bundle.change_events
    assert "frozen6" not in load_verdict(folder).ruleset_version
    assert checks["C1"].outcome == "INSUFFICIENT_EVIDENCE"
    assert replay(folder, evaluate_bundle).match


def test_frozen6_changes_only_c1_and_c6(frozen_case, tmp_path):
    """Criteria, semantic ranking and every rule but C1/C6 are those of the frozen4 run."""
    case, repo = frozen_case
    _history(case, source=REST, edit_at=BEFORE_COMMITS)
    old, _, old_checks = _run(case, repo, tmp_path / "frozen4", history=False)
    new, _, new_checks = _run(case, repo, tmp_path / "frozen6")
    assert new.criteria == old.criteria and new.candidates == old.candidates
    assert new.semantic_run == old.semantic_run
    for name in set(old_checks) - {"C1", "C6"}:
        assert new_checks[name] == old_checks[name], name


def test_frozen6_collection_is_deterministic(frozen_case, tmp_path):
    """Two runs differ only in their run id, so they reach the same results and ruleset."""
    case, repo = frozen_case
    _history(case, source=REST, edit_at=AFTER_COMMITS)
    one, first, _ = _run(case, repo, tmp_path / "one")
    two, second, _ = _run(case, repo, tmp_path / "two")
    assert one.model_copy(update={"run_id": ""}) == two.model_copy(update={"run_id": ""})
    a, b = load_verdict(first), load_verdict(second)
    assert (a.value, a.ruleset_version, a.results) == (b.value, b.ruleset_version, b.results)


@pytest.mark.parametrize("source", [REST, ARCHIVE])
def test_pages_label_frozen_edits_as_unknown_author_partial_history(frozen_case, tmp_path, source):
    """Frozen edits have no verified author: never shown as Jira automation or as full history."""
    case, repo = frozen_case
    _history(case, source=source, edit_at=AFTER_COMMITS)
    bundle, folder, _ = _run(case, repo, tmp_path / "out")
    marker = bundle.frozen_jira_cutoff["SBX-4"]["history"]  # type: ignore[index]
    assert marker["chain_resolved"] is (None if source == ARCHIVE else True)
    client = TestClient(create_app(WebSettings(bundle_dir=tmp_path / "out")))
    page = client.get(f"/cases/{folder.name}/requirements/SBX-4").text
    assert "Jira automation" not in page
    assert "author unknown" in page and "Partial history" in page
    assert ("notification email" in page) is (source == ARCHIVE)
    api = client.get(f"/api/cases/{folder.name}/requirements/SBX-4").json()
    assert api["change_events_provenance"]["author"] == "unknown"
    assert api["change_events_provenance"]["partial_history"] is True


def test_pages_without_the_flag_have_no_frozen_history_label(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source=REST, edit_at=AFTER_COMMITS)
    _, folder, _ = _run(case, repo, tmp_path / "out", history=False)
    client = TestClient(create_app(WebSettings(bundle_dir=tmp_path / "out")))
    assert "Partial history" not in client.get(f"/cases/{folder.name}/requirements/SBX-4").text
    api = client.get(f"/api/cases/{folder.name}/requirements/SBX-4").json()
    assert "change_events_provenance" not in api
