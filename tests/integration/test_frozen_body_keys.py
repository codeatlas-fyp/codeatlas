"""Frozen loader: keys found only in the PR body count when the merge commit corroborates them.

AR-02's keys ARROW-13798 and ARROW-14596 appear only in the PR body and the merge commit. Ported
from Saleha's PR #60 tests (4960372, section b) onto the frozen sandbox case of
`test_frozen_case.py`.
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
from codeatlas.bundle.store import load_bundle
from codeatlas.cli import app
from codeatlas.evaluate.rules.c9_unexplained_change import _commit_key_index
from codeatlas.pipeline import evaluate_bundle
from codeatlas.schema import EvidenceBundle
from tests.integration.test_frozen_case import frozen_case as frozen_case  # noqa: F401
from tests.integration.test_pipeline_pr import sandbox as sandbox_fixture  # noqa: F401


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


@pytest.mark.parametrize(
    "kind",
    ["wrong_second_parent", "wrong_head", "missing_parent", "unrelated_merge", "tampered_key"],
)
def test_body_key_rejects_inconsistent_merge_evidence(frozen_case, tmp_path, kind):
    case, repo = frozen_case
    _body_only_key(case, repo, in_merge_commit=True)
    metadata_path = case / "case.yaml"
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    git = pygit2.Repository(str(repo))
    base = pygit2.Oid(hex=metadata["base_at_merge"])
    head = git[pygit2.Oid(hex=metadata["head_at_merge"])]
    sig = pygit2.Signature("merger", "merger@example.test", 1_760_000_200, 0)
    if kind == "wrong_head":
        metadata["head_at_merge"] = str(base)
    elif kind == "tampered_key":
        pr_path = case / "sources/pr.json"
        pr = json.loads(pr_path.read_text(encoding="utf-8"))
        pr["body"] = pr["body"].replace("SBX-9", "SBX-10")
        pr_path.write_text(json.dumps(pr), encoding="utf-8")
    else:
        other = git.create_commit(None, sig, sig, "Unrelated change", head.tree_id, [base])
        parents = [base] if kind == "missing_parent" else [base, other]
        merge = git.create_commit(None, sig, sig, "Also fixes SBX-9.\n", head.tree_id, parents)
        metadata["merge_commit_sha"] = str(merge)
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    _refresh_manifest(case)
    result, bundle, _ = _run(case, repo, tmp_path / "out")
    assert result.exit_code == 4, result.output
    assert bundle is None


def test_one_parent_merge_does_not_refuse_independently_keyed_case(frozen_case, tmp_path):
    case, repo = frozen_case
    metadata_path = case / "case.yaml"
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    git = pygit2.Repository(str(repo))
    base = pygit2.Oid(hex=metadata["base_at_merge"])
    head = git[pygit2.Oid(hex=metadata["head_at_merge"])]
    sig = pygit2.Signature("merger", "merger@example.test", 1_760_000_200, 0)
    merge = git.create_commit(None, sig, sig, "Squash SBX-4", head.tree_id, [base])
    metadata["merge_commit_sha"] = str(merge)
    metadata_path.write_text(yaml.safe_dump(metadata), encoding="utf-8")
    _refresh_manifest(case)
    result, bundle, _ = _run(case, repo, tmp_path / "out")
    assert result.exit_code in {0, 1, 2}, result.output
    assert bundle is not None
    assert not any(w.found_in == "pr_body" for w in bundle.work_items)


@pytest.mark.parametrize("damage", [None, "wrong_pr_number", "wrong_tree"])
def test_explicit_squash_corroboration_requires_pr_and_exact_merged_content(
    frozen_case, tmp_path, damage
):
    case, repo = frozen_case
    _body_only_key(case, repo, in_merge_commit=True)
    path = case / "case.yaml"
    m = yaml.safe_load(path.read_text(encoding="utf-8"))
    git = pygit2.Repository(str(repo))
    base = pygit2.Oid(hex=m["base_at_merge"])
    head = git[pygit2.Oid(hex=m["head_at_merge"])]
    sig = pygit2.Signature("merger", "merger@example.test", 1_760_000_200, 0)
    number = 999 if damage == "wrong_pr_number" else m["pr_number"]
    tree = git[base].tree_id if damage == "wrong_tree" else head.tree_id
    sha = git.create_commit(
        None, sig, sig, f"Also fixes SBX-9.\n\nCloses #{number} from merger/topic\n", tree, [base]
    )
    m["merge_commit_sha"] = str(sha)
    path.write_text(yaml.safe_dump(m), encoding="utf-8")
    _refresh_manifest(case)
    result, bundle, _ = _run(case, repo, tmp_path / "out")
    if damage is None:
        assert result.exit_code in {0, 1, 2}, result.output
        assert bundle is not None
        assert any("squash corroboration v1" in n for n in bundle.collection_notes)
        assert all(w.commit_sha is None for w in bundle.work_items if w.found_in == "pr_body")
    else:
        assert result.exit_code == 4 and bundle is None
