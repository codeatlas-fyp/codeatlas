"""CF2: the strict git-evidence preflight (frozen fix, Phase C).

All repositories are synthetic and built in tmp_path (key prefix SBX, author
`t <t@example.test>`). Objects are removed one by one, as a blobless clone that never fetched
them would lack them.
"""

from __future__ import annotations

import dataclasses
import subprocess
from pathlib import Path
from typing import Any

import pygit2
import pytest
from typer.testing import CliRunner

from codeatlas import pipeline
from codeatlas.bundle.canonical import canonical_bytes
from codeatlas.bundle.store import BundleStore
from codeatlas.cli import app
from codeatlas.collect.frozen import load_frozen_case
from codeatlas.collect.git.preflight import GitEvidenceCheck
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.collect.jira.recorder import FixtureJiraSource
from codeatlas.errors import CollectionError, GitEvidenceIncomplete
from codeatlas.logging import EventLog
from codeatlas.pipeline import ChangeSources, collect_and_evaluate, collect_bundle
from codeatlas.schema import ChangeRef
from tests.integration.test_cutoff_criteria import _legacy_request
from tests.integration.test_frozen_case import frozen_case as frozen_case  # noqa: F401
from tests.integration.test_frozen_fix_xfail import (
    AT,
    MOD,
    OTHER,
    _commit,
    _evidence,
    _git,
    _new_repo,
    _remove_loose_object,
)
from tests.integration.test_pipeline_pr import JIRA, _request, _sources
from tests.integration.test_pipeline_pr import sandbox as sandbox  # noqa: F401
from tests.integration.test_pipeline_pr import sandbox as sandbox_fixture  # noqa: F401

# `sandbox_fixture` is the name the imported frozen_case fixture asks for.


def _check(repo: Path, commits: list[str], base: str, head: str) -> GitEvidenceCheck:
    return LocalRepo(repo).check_git_evidence(
        commits=commits,
        base_sha=base,
        merge_base_sha=base,
        head_sha=head,
        codeowners_paths=pipeline.CODEOWNERS_PATHS,
        adr_folder=pipeline.ADR_FOLDER,
        policy_path=pipeline.POLICY_PATH,
    )


def _items(check: GitEvidenceCheck) -> set[tuple[str, str, str, str]]:
    return {(m.kind, m.commit, m.path, m.oid) for m in check.missing}


def _three_commits(tmp_path: Path, extra: dict[str, str] | None = None) -> tuple[Path, list[str]]:
    """base -> first (middle state of mod.py) -> head; `extra` files are added at base."""
    repo = _new_repo(tmp_path)
    base = _commit(repo, {"pkg/mod.py": MOD, **(extra or {})}, "init", "2026-01-01T00:00:00")
    first = _commit(
        repo, {"pkg/mod.py": MOD.replace("return 1", "return 2")}, "SBX-7 a", "2026-01-02T00:00:00"
    )
    head = _commit(
        repo, {"pkg/mod.py": MOD.replace("return 1", "return 3")}, "SBX-7 b", "2026-01-03T00:00:00"
    )
    return repo, [base, first, head]


def _blob(repo: Path, sha: str, path: str) -> str:
    return _git(repo, "rev-parse", f"{sha}:{path}")


# ---- the preflight on its own ---------------------------------------------------------------


def test_complete_repo_passes_and_a_root_commit_is_not_missing(tmp_path: Path) -> None:
    repo, (base, first, head) = _three_commits(tmp_path)
    assert _check(repo, [first, head], base, head) == GitEvidenceCheck((), frozenset())
    with_root = _check(repo, [base, first, head], base, head)
    assert with_root.missing == () and with_root.root_commits == {base}


def test_missing_blob_of_a_pr_commit_names_commit_path_and_object(tmp_path: Path) -> None:
    repo, (base, first, head) = _three_commits(tmp_path)
    middle = _blob(repo, first, "pkg/mod.py")
    _remove_loose_object(repo, middle)

    check = _check(repo, [first, head], base, head)
    # The middle state is the new side of `first` and the old side of `head`.
    assert _items(check) == {
        ("blob", first, "pkg/mod.py", middle),
        ("blob", head, "pkg/mod.py", middle),
    }
    message = str(GitEvidenceIncomplete(check.missing))
    assert first[:12] in message and "pkg/mod.py" in message and middle[:12] in message
    assert "return 2" not in message  # names objects, never content


def test_two_missing_blobs_in_different_commits_are_both_listed(tmp_path: Path) -> None:
    repo = _new_repo(tmp_path)
    base = _commit(repo, {"a.py": "A = 0\n", "b.py": "B = 0\n"}, "init", "2026-01-01T00:00:00")
    one = _commit(repo, {"a.py": "A = 1\n"}, "SBX-7 a", "2026-01-02T00:00:00")
    two = _commit(repo, {"b.py": "B = 1\n"}, "SBX-7 b", "2026-01-03T00:00:00")
    head = _commit(repo, {"a.py": "A = 2\n", "b.py": "B = 2\n"}, "SBX-7 c", "2026-01-04T00:00:00")
    a1, b1 = _blob(repo, one, "a.py"), _blob(repo, two, "b.py")
    _remove_loose_object(repo, a1)
    _remove_loose_object(repo, b1)

    check = _check(repo, [one, two, head], base, head)
    # a.py is unchanged in `two`, so `two` does not read a1.
    assert {(m.commit, m.oid) for m in check.missing} == {
        (one, a1),
        (head, a1),
        (two, b1),
        (head, b1),
    }
    message = str(GitEvidenceIncomplete(check.missing))
    assert "4 object(s)" in message and all(x[:12] in message for x in (one, two, a1, b1))


def test_missing_tree_or_commit_is_incomplete(tmp_path: Path) -> None:
    repo, (base, first, head) = _three_commits(tmp_path)
    pkg_tree = _git(repo, "rev-parse", f"{first}:pkg")
    _remove_loose_object(repo, pkg_tree)
    absent = "f" * 40
    check = _check(repo, [first, head, absent], base, head)
    assert ("tree", first, "pkg", pkg_tree) in _items(check)
    assert ("tree", head, "pkg", pkg_tree) in _items(check)
    assert ("commit", absent, "", absent) in _items(check)

    _remove_loose_object(repo, first)  # the commit object itself, and head's first parent
    check = _check(repo, [first, head], base, head)
    assert ("commit", first, "", first) in _items(check)
    assert {m.needed_for for m in check.missing if m.commit == head} == {
        "first parent of PR commit"
    }


def test_non_py_file_read_by_the_analysis_is_required(tmp_path: Path) -> None:
    repo = _new_repo(tmp_path)
    base = _commit(repo, {"pkg/mod.py": MOD, "notes.txt": "a\n"}, "init", "2026-01-01T00:00:00")
    first = _commit(repo, {"notes.txt": "b\n"}, "SBX-7 notes", "2026-01-02T00:00:00")
    head = _commit(repo, {"notes.txt": "c\n"}, "SBX-7 notes again", "2026-01-03T00:00:00")
    middle = _blob(repo, first, "notes.txt")
    _remove_loose_object(repo, middle)
    assert ("blob", first, "notes.txt", middle) in _items(_check(repo, [first, head], base, head))


def test_a_file_the_analysis_never_reads_is_not_required(tmp_path: Path) -> None:
    """An unchanged non-.py file is read by no stage (6a), so a clone may lack it."""
    repo, (base, first, head) = _three_commits(tmp_path, {"README.txt": "hello\n"})
    _remove_loose_object(repo, _blob(repo, head, "README.txt"))
    assert _check(repo, [first, head], base, head).missing == ()

    git = LocalRepo(repo)
    change = ChangeRef(
        repo="sandbox/repo", pr_number=1, base_sha=base, head_sha=head, merge_base_sha=base
    )
    commits = [_evidence(first, "SBX-7 a", 2), _evidence(head, "SBX-7 b", 3)]
    hunks = git.diff_hunks(base, head, context_lines=0)
    _, changed, _, _ = pipeline._code(change, hunks, commits, git, AT, strict=True)
    assert {c.file for c in changed} == {"pkg/mod.py"}


def test_an_unchanged_py_file_at_head_is_required(tmp_path: Path) -> None:
    """Every .py file at head is read for the code corpus, changed or not."""
    repo, (base, first, head) = _three_commits(tmp_path, {"pkg/other.py": OTHER})
    other = _blob(repo, head, "pkg/other.py")
    _remove_loose_object(repo, other)
    check = _check(repo, [first, head], base, head)
    assert {(m.path, m.needed_for) for m in check.missing} == {("pkg/other.py", "code at head")}


def test_governance_files_at_base_are_required(tmp_path: Path) -> None:
    repo = _new_repo(tmp_path)
    base = _commit(
        repo,
        {"pkg/mod.py": MOD, "CODEOWNERS": "* @t\n", "docs/adr/0001.md": "# A\n"},
        "init",
        "2026-01-01T00:00:00",
    )
    head = _commit(repo, {"pkg/mod.py": MOD + "\n"}, "SBX-7", "2026-01-02T00:00:00")
    owners, adr = _blob(repo, base, "CODEOWNERS"), _blob(repo, base, "docs/adr/0001.md")
    _remove_loose_object(repo, owners)
    _remove_loose_object(repo, adr)
    check = _check(repo, [head], base, head)
    assert {(m.path, m.needed_for) for m in check.missing} == {
        ("CODEOWNERS", "governance at base"),
        ("docs/adr/0001.md", "governance at base"),
    }


def test_the_preflight_never_reads_a_blob(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, (base, first, head) = _three_commits(tmp_path, {"README.txt": "hello\n"})
    listing = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch-all-objects", "--batch-check"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    blobs = {parts[0] for parts in map(str.split, listing) if parts[1:2] == ["blob"]}
    assert len(blobs) >= 4

    def guard(read: Any) -> Any:
        def wrapper(self: pygit2.Repository, key: Any, *args: Any) -> Any:
            if str(key) in blobs:
                raise AssertionError(f"the preflight read blob {key}")
            return read(self, key, *args)

        return wrapper

    monkeypatch.setattr(pygit2.Repository, "get", guard(pygit2.Repository.get))
    monkeypatch.setattr(pygit2.Repository, "__getitem__", guard(pygit2.Repository.__getitem__))
    with pytest.raises(AssertionError):  # the guard is live: an ordinary read trips it
        LocalRepo(repo).file_bytes(head, "pkg/mod.py")

    assert _check(repo, [first, head], base, head).missing == ()
    middle = _blob(repo, first, "pkg/mod.py")
    _remove_loose_object(repo, middle)
    assert {m.oid for m in _check(repo, [first, head], base, head).missing} == {middle}


# ---- strict and tolerant analysis -----------------------------------------------------------


def _missing_middle(tmp_path: Path) -> tuple[LocalRepo, ChangeRef, list[Any], str, str]:
    repo, (base, first, head) = _three_commits(tmp_path)
    middle = _blob(repo, first, "pkg/mod.py")
    _remove_loose_object(repo, middle)
    change = ChangeRef(
        repo="sandbox/repo", pr_number=1, base_sha=base, head_sha=head, merge_base_sha=base
    )
    commits = [_evidence(first, "SBX-7 a", 2), _evidence(head, "SBX-7 b", 3)]
    return LocalRepo(repo), change, commits, first, middle


def test_tolerant_mode_is_unchanged(tmp_path: Path) -> None:
    """Default (tolerant): the commits whose diff cannot be read are skipped, as before."""
    git, change, commits, first, _ = _missing_middle(tmp_path)
    hunks = git.diff_hunks(change.base_sha, change.head_sha, context_lines=0)
    _, changed, _, _ = pipeline._code(change, hunks, commits, git, AT)
    # Both commits' diffs read the missing blob, so both are dropped without an error.
    assert {(c.file, c.entity_id): c.commit_shas for c in changed} == {
        ("pkg/mod.py", "pkg.mod.alpha"): []
    }
    assert pipeline._commits_by_file(commits, git) == {}
    assert pipeline._commits_by_entity(commits, git) == {}


def test_strict_attribution_names_every_missing_object(tmp_path: Path) -> None:
    git, change, commits, first, middle = _missing_middle(tmp_path)
    with pytest.raises(GitEvidenceIncomplete) as caught:
        pipeline._commits_by_file(commits, git, strict=True)
    assert {(m.commit, m.oid) for m in caught.value.missing} == {(first, middle)}
    assert caught.value.exit_code == 3 and isinstance(caught.value, CollectionError)


def test_strict_mode_still_skips_a_root_commit(tmp_path: Path) -> None:
    repo, (base, first, head) = _three_commits(tmp_path)
    git = LocalRepo(repo)
    commits = [_evidence(base, "init", 1), _evidence(first, "SBX-7 a", 2)]
    assert pipeline._commits_by_file(commits, git, strict=True) == {"pkg/mod.py": [first]}


# ---- whole runs: nothing is stored ----------------------------------------------------------


def test_complete_frozen_case_gives_the_same_bundle_in_strict_mode(
    frozen_case: tuple[Path, Path],
) -> None:
    case, repo = frozen_case
    frozen = load_frozen_case(case, repo)
    request = _legacy_request(case, repo)
    bundles = [
        collect_bundle(
            dataclasses.replace(request, strict_git_evidence=strict),
            frozen.jira,
            EventLog("t"),
            ChangeSources(github=frozen.github, git=frozen.git),
        )
        for strict in (False, True)
    ]
    assert canonical_bytes(bundles[0]) == canonical_bytes(bundles[1])


def _drop_head_fees_blob(sandbox: dict[str, str]) -> tuple[str, str]:
    repo = Path(sandbox["path"])
    head = sandbox["headsha0000000000000000000000000000000001"]
    blob = str(pygit2.Repository(str(repo)).revparse_single(f"{head}:payments/fees.py").id)
    _remove_loose_object(repo, blob)
    return head, blob


def test_strict_collection_stores_nothing(sandbox: dict[str, str], tmp_path: Path) -> None:
    head, blob = _drop_head_fees_blob(sandbox)
    store = tmp_path / "store"
    request = dataclasses.replace(_request(1), strict_git_evidence=True)
    with pytest.raises(GitEvidenceIncomplete) as caught:
        collect_and_evaluate(
            request, FixtureJiraSource(JIRA), BundleStore(store), EventLog("t"), _sources(sandbox)
        )
    assert {(m.commit, m.path, m.oid) for m in caught.value.missing} >= {
        (head, "payments/fees.py", blob)
    }
    assert not store.exists()


def test_collect_frozen_exits_3_and_writes_no_bundle(
    frozen_case: tuple[Path, Path], request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    case, repo = frozen_case
    _, blob = _drop_head_fees_blob(request.getfixturevalue("sandbox_fixture"))
    store = tmp_path / "store"
    args = ["collect-frozen", "--case", str(case), "--repo-path", str(repo), "--store", str(store)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 3, result.output
    assert "GitEvidenceIncomplete" in result.output and blob[:12] in result.output
    assert not store.exists()
