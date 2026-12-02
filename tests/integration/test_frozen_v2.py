"""Frozen runner v2: null-commit reviews, PR-level keys and rebuilt requirement text history.

Builds on the frozen sandbox case of `test_frozen_case.py`.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

import pygit2
import pytest
import yaml
from typer.testing import CliRunner

from codeatlas.bundle.replay import replay
from codeatlas.bundle.store import load_bundle, load_verdict
from codeatlas.cli import app
from codeatlas.evaluate.rules.c9_unexplained_change import _commit_key_index
from codeatlas.pipeline import evaluate_bundle
from codeatlas.schema import EvidenceBundle, Verdict
from tests.integration.test_frozen_case import _make_v4
from tests.integration.test_frozen_case import frozen_case as frozen_case  # noqa: F401
from tests.integration.test_pipeline_pr import sandbox as sandbox_fixture  # noqa: F401

CREATED = "2024-01-01T00:00:00.000+0000"
BEFORE_COMMITS = "2025-01-01T00:00:00.000+0000"  # the sandbox commits are dated 2025-10-09
AFTER_COMMITS = "2026-01-01T00:00:00.000+0000"  # after every commit, before the cutoff
AFTER_CUTOFF = "2099-01-01T00:00:00.000+0000"
DESCRIPTION = "Round the late fee to cents for display"  # words BM25 finds in payments/fees.py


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


def _run(case: Path, repo: Path, store: Path) -> tuple[Any, EvidenceBundle | None, Path | None]:
    result = CliRunner().invoke(
        app,
        ["collect-frozen", "--case", str(case), "--repo-path", str(repo), "--store", str(store)],
    )
    if not store.is_dir():
        return result, None, None
    folder = next(path for path in store.iterdir() if path.is_dir())
    return result, load_bundle(folder), folder


def _checks(folder: Path) -> dict[str, Any]:
    verdict: Verdict = load_verdict(folder)
    return {check.case: check for check in verdict.results}


# ---- a. decision reviews without a recorded commit ---------------------------------------------


def test_null_commit_decision_review_keeps_the_case_and_the_review(frozen_case, tmp_path):
    case, repo = frozen_case
    path = case / "sources/reviews.json"
    reviews = json.loads(path.read_text(encoding="utf-8"))
    decisions = [r for r in reviews if r.get("state") in {"APPROVED", "CHANGES_REQUESTED"}]
    assert decisions
    for review in decisions:
        review["commit_id"] = None
    path.write_text(json.dumps(reviews), encoding="utf-8")
    _refresh_manifest(case)
    result, bundle, folder = _run(case, repo, tmp_path / "out")
    assert result.exit_code in {0, 1, 2}, result.output
    assert bundle is not None and folder is not None
    kept = [r for r in bundle.reviews if r.commit_id is None]
    assert len(kept) == len(decisions)
    assert any("no recorded commit" in note for note in bundle.collection_notes)
    # The owner of payments/fees.py (user-02) approved, but the approval's commit is unknown:
    # it is decisive, so C5 cannot say whether the head was approved.
    c5 = _checks(folder)["C5"]
    assert c5.outcome == "INSUFFICIENT_EVIDENCE"
    assert "no recorded commit" in c5.message
    assert replay(folder, evaluate_bundle).match


def test_decision_review_without_an_actor_is_still_refused(frozen_case, tmp_path):
    case, repo = frozen_case
    path = case / "sources/reviews.json"
    reviews = json.loads(path.read_text(encoding="utf-8"))
    decision = next(r for r in reviews if r.get("state") == "APPROVED")
    decision["user"] = None
    decision["commit_id"] = None
    path.write_text(json.dumps(reviews), encoding="utf-8")
    _refresh_manifest(case)
    result, _, _ = _run(case, repo, tmp_path / "out")
    assert result.exit_code == 4
    assert "missing its actor" in result.output


# ---- b. keys only in the PR body and the merge commit ------------------------------------------


def _body_only_key(case: Path, repo: Path, *, in_merge_commit: bool) -> None:
    """Add SBX-9, found only in the PR body (and, optionally, the merge commit message)."""
    metadata_path = case / "case.yaml"
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    git = pygit2.Repository(str(repo))
    base = pygit2.Oid(hex=metadata["base_at_merge"])
    head = git[pygit2.Oid(hex=metadata["head_at_merge"])]
    message = "Merge pull request #1\n\n" + ("Also fixes SBX-9.\n" if in_merge_commit else "\n")
    sig = pygit2.Signature("merger", "merger@example.test", 1_760_000_100, 0)
    merge = git.create_commit(None, sig, sig, message, head.tree_id, [base, head.id])
    metadata["merge_commit_sha"] = str(merge)
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    sources = case / "sources"
    pr = json.loads((sources / "pr.json").read_text(encoding="utf-8"))
    pr["body"] = (pr.get("body") or "") + "\n\nAlso fixes SBX-9."
    (sources / "pr.json").write_text(json.dumps(pr), encoding="utf-8")
    links = json.loads((sources / "jira_links.json").read_text(encoding="utf-8"))
    links["links"].append({"key": "SBX-9", "status": "verified"})
    (sources / "jira_links.json").write_text(json.dumps(links), encoding="utf-8")
    issue = json.loads((sources / "jira_SBX-4.json").read_text(encoding="utf-8"))
    issue["key"] = "SBX-9"
    (sources / "jira_SBX-9.json").write_text(json.dumps(issue), encoding="utf-8")
    _refresh_manifest(case)


def test_body_only_key_links_the_pr_but_explains_no_commit(frozen_case, tmp_path):
    case, repo = frozen_case
    _body_only_key(case, repo, in_merge_commit=True)
    result, bundle, folder = _run(case, repo, tmp_path / "out")
    assert result.exit_code in {0, 1, 2}, result.output
    assert bundle is not None and folder is not None
    refs = [ref for ref in bundle.work_items if ref.key == "SBX-9"]
    assert refs and all(ref.found_in == "pr_body" and ref.commit_sha is None for ref in refs)
    # C9 attributes commits only through commit messages: SBX-9 explains no commit.
    assert all("SBX-9" not in keys for keys in _commit_key_index(bundle.work_items).values())
    assert any("corroborated by merge commit" in note for note in bundle.collection_notes)
    assert replay(folder, evaluate_bundle).match


def test_body_only_key_without_merge_commit_corroboration_is_refused(frozen_case, tmp_path):
    case, repo = frozen_case
    _body_only_key(case, repo, in_merge_commit=False)
    result, _, _ = _run(case, repo, tmp_path / "out")
    assert result.exit_code == 4
    assert "cannot be reproduced" in result.output


def test_merge_commit_off_the_historical_base_is_refused(frozen_case, tmp_path):
    case, repo = frozen_case
    _body_only_key(case, repo, in_merge_commit=True)
    metadata_path = case / "case.yaml"
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    git = pygit2.Repository(str(repo))
    head = git[pygit2.Oid(hex=metadata["head_at_merge"])]
    sig = pygit2.Signature("merger", "merger@example.test", 1_760_000_200, 0)
    # Mentions SBX-9, but its first parent is the PR head, not the base branch at the merge.
    off_base = git.create_commit(None, sig, sig, "Also fixes SBX-9.\n", head.tree_id, [head.id])
    metadata["merge_commit_sha"] = str(off_base)
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    _refresh_manifest(case)
    result, _, _ = _run(case, repo, tmp_path / "out")
    assert result.exit_code == 4
    assert "merge commit does not follow" in result.output


# ---- c. requirement text history rebuilt up to the cutoff --------------------------------------


def _history(case: Path, *, source: str, edit_at: str, text_status: str = "reconstructed") -> None:
    """A v4 case whose frozen issue holds the text history of SBX-4.

    At the cutoff the text is "Historical title" / DESCRIPTION; the description
    was edited at `edit_at`. A REST copy also has a later, post-cutoff title edit to undo.
    """
    _make_v4(case, available=False)
    sources = case / "sources"
    cutoff_path = sources / "jira_SBX-4_at_cutoff.txt"
    cutoff_text = cutoff_path.read_text(encoding="utf-8")
    header = cutoff_text.split("---\n")[0].replace(
        "reconstruction_status: created_text_only", f"reconstruction_status: {text_status}"
    )
    cutoff_path.write_text(header + f"---\nHistorical title\n\n{DESCRIPTION}\n", encoding="utf-8")
    if source == "apache_mail_archive":
        fields = {"created": CREATED, "summary": "Historical title", "description": "Draft"}
        histories = [
            {
                "created": edit_at,
                "archive_mid": "mid-1",
                "items": [{"field": "description", "toString": DESCRIPTION}],
            }
        ]
    else:
        fields = {
            "created": CREATED,
            "updated": AFTER_CUTOFF,
            "summary": "CURRENT TITLE",
            "description": DESCRIPTION,
            "status": {"name": "CURRENT STATUS MUST NOT BE USED"},
            "labels": ["tests"],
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


@pytest.mark.parametrize("source", ["apache_mail_archive", "jira_rest_cache"])
def test_rebuilt_history_gives_versions_criteria_candidates(frozen_case, tmp_path, source):
    case, repo = frozen_case
    _history(case, source=source, edit_at=BEFORE_COMMITS)
    result, bundle, folder = _run(case, repo, tmp_path / "out")
    assert result.exit_code in {0, 1, 2}, result.output
    assert bundle is not None and folder is not None
    assert [v.version_no for v in bundle.versions] == [1, 2]
    latest = bundle.versions[-1]
    assert (latest.summary, latest.description) == ("Historical title", DESCRIPTION)
    assert bundle.criteria and bundle.candidates
    assert bundle.frozen_jira_cutoff["SBX-4"]["history"] == {"status": "rebuilt", "text_edits": 1}
    text = (folder / "bundle.json").read_text(encoding="utf-8")
    assert "CURRENT TITLE" not in text and "CURRENT STATUS MUST NOT BE USED" not in text
    # Only text edits are taken: no status, priority or assignee history, no labels.
    assert {event.field for event in bundle.change_events} == {"description"}
    assert bundle.lifecycle[0].labels == [] and bundle.lifecycle[0].approvals == []
    checks = _checks(folder)
    assert checks["C1"].outcome == "SATISFIED" and checks["C6"].outcome == "SATISFIED"
    for name in ("C3", "C4", "C8"):
        assert checks[name].outcome == "INSUFFICIENT_EVIDENCE"
    verdict = load_verdict(folder)
    assert "C1@1-frozen5" in verdict.ruleset_version and "C3@1-frozen4" in verdict.ruleset_version
    assert replay(folder, evaluate_bundle).match


@pytest.mark.parametrize("source", ["apache_mail_archive", "jira_rest_cache"])
def test_edit_after_the_commits_violates_c1_and_c6(frozen_case, tmp_path, source):
    case, repo = frozen_case
    _history(case, source=source, edit_at=AFTER_COMMITS)
    result, _, folder = _run(case, repo, tmp_path / "out")
    assert result.exit_code in {0, 1, 2}, result.output
    assert folder is not None
    checks = _checks(folder)
    assert checks["C1"].outcome == "VIOLATED"
    assert checks["C6"].outcome == "VIOLATED"


def test_rebuilt_text_must_match_the_frozen_cutoff_text(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source="jira_rest_cache", edit_at=BEFORE_COMMITS)
    path = case / "sources/jira_SBX-4.json"
    issue = json.loads(path.read_text(encoding="utf-8"))
    issue["changelog"]["histories"][1]["items"][0]["fromString"] = "Some other title"
    path.write_text(json.dumps(issue), encoding="utf-8")
    _refresh_manifest(case)
    result, bundle, folder = _run(case, repo, tmp_path / "out")
    assert result.exit_code in {0, 1, 2}, result.output
    assert bundle is not None and folder is not None
    history = bundle.frozen_jira_cutoff["SBX-4"]["history"]
    assert history["status"] == "unavailable" and "does not match" in history["reason"]
    assert not bundle.versions and not bundle.criteria
    checks = _checks(folder)
    assert checks["C1"].outcome == "INSUFFICIENT_EVIDENCE"
    assert "does not match the frozen cutoff text" in checks["C1"].message


@pytest.mark.parametrize("status", ["created_text_only", "unverifiable"])
def test_unavailable_text_history_stays_insufficient(frozen_case, tmp_path, status):
    case, repo = frozen_case
    _history(case, source="apache_mail_archive", edit_at=BEFORE_COMMITS, text_status=status)
    if status == "unverifiable":  # an unverifiable cutoff file carries no text
        path = case / "sources/jira_SBX-4_at_cutoff.txt"
        header = path.read_text(encoding="utf-8").split("---\n")[0]
        path.write_text(header + "---\n", encoding="utf-8")
        _refresh_manifest(case)
    result, bundle, folder = _run(case, repo, tmp_path / "out")
    assert result.exit_code in {0, 1, 2}, result.output
    assert bundle is not None and folder is not None
    assert bundle.frozen_jira_cutoff["SBX-4"]["history"]["status"] == "unavailable"
    assert not bundle.criteria
    checks = _checks(folder)
    for name in ("C1", "C6"):
        assert checks[name].outcome == "INSUFFICIENT_EVIDENCE"
        assert status in checks[name].message


def test_cutoff_text_written_on_windows_still_matches(frozen_case, tmp_path):
    """CRLF inside Jira text, written in text mode on Windows, reads back as two line breaks."""
    case, repo = frozen_case
    _history(case, source="jira_rest_cache", edit_at=BEFORE_COMMITS)
    path = case / "sources/jira_SBX-4.json"
    issue = json.loads(path.read_text(encoding="utf-8"))
    issue["fields"]["description"] = "Round the late fee\r\nto cents for display"
    issue["changelog"]["histories"][0]["items"][0]["toString"] = (
        "Round the late fee\r\nto cents for display"
    )
    path.write_text(json.dumps(issue), encoding="utf-8")
    cutoff_path = case / "sources/jira_SBX-4_at_cutoff.txt"
    header = cutoff_path.read_text(encoding="utf-8").split("---\n")[0]
    cutoff_path.write_bytes(
        (header + "---\n").encode()
        + b"Historical title\r\n\r\nRound the late fee\r\r\nto cents for display\r\n"
    )
    _refresh_manifest(case)
    _, bundle, _ = _run(case, repo, tmp_path / "out")
    assert bundle is not None
    assert bundle.frozen_jira_cutoff["SBX-4"]["history"]["status"] == "rebuilt"
