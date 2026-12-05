"""Explicit squash contract rejects mismatched content, conflicts and rebase topology."""

from pathlib import Path

import pygit2
import pytest

from codeatlas.collect.frozen import _verified_squash
from codeatlas.collect.git.repo import LocalRepo


def commit(repo, files, parents, message):
    index = pygit2.Index()
    for name, content in files.items():
        oid = repo.create_blob(content.encode())
        index.add(pygit2.IndexEntry(name, oid, pygit2.GIT_FILEMODE_BLOB))
    tree = index.write_tree(repo)
    sig = pygit2.Signature("reviewer", "reviewer@example.test", 1760000000, 0)
    return repo.create_commit(None, sig, sig, message, tree, parents)


@pytest.mark.parametrize(
    "damage",
    ["wrong_closes_number", "content_mismatch", "extra_file", "conflicted_merge", "rebase"],
)
def test_squash_negative_controls(tmp_path: Path, damage: str):
    repo = pygit2.init_repository(str(tmp_path / "repo"))
    ancestor = commit(repo, {"shared.txt": "original\n"}, [], "initial")
    base = ancestor
    head_files = {"shared.txt": "original\n", "feature.txt": "feature\n"}
    if damage == "conflicted_merge":
        base = commit(repo, {"shared.txt": "base edit\n"}, [ancestor], "base change")
        head_files["shared.txt"] = "head edit\n"
    head = commit(repo, head_files, [ancestor], "SBX-1 feature")
    result_files = dict(head_files)
    if damage == "content_mismatch":
        result_files["feature.txt"] = "tampered\n"
    if damage == "extra_file":
        result_files["unexpected.txt"] = "extra\n"
    parent = base
    if damage == "rebase":
        parent = commit(
            repo,
            {"shared.txt": "original\n", "intermediate.txt": "rebased step\n"},
            [base],
            "rebased step",
        )
    number = 999 if damage == "wrong_closes_number" else 7
    merged = commit(repo, result_files, [parent], f"SBX-1\n\nCloses #{number} from owner/topic\n")
    history = {
        "base_at_merge": str(base),
        "head_at_merge": str(head),
        "merge_base_sha": str(ancestor),
    }
    if damage == "conflicted_merge":
        assert (
            repo.merge_trees(repo[ancestor].tree, repo[base].tree, repo[head].tree).conflicts
            is not None
        )
    assert not _verified_squash(
        repo[merged], {"pr_number": 7}, history, LocalRepo(tmp_path / "repo")
    )
