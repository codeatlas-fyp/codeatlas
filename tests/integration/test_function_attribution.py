"""Changed functions are attributed only to the commits that changed them (TECH-003, CA-21).

Before the fix, every commit that touched a file was listed on every changed function in that
file, so a keyed commit to one function made an unkeyed change to its neighbour look explained
and C9 could not flag it.
"""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

from codeatlas import pipeline
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.schema import ChangeRef, Commit

BASE = "def alpha():\n    return 1\n\n\ndef beta():\n    return 2\n"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, text: str, message: str, when: str) -> str:
    (repo / "pkg").mkdir(exist_ok=True)
    (repo / "pkg" / "mod.py").write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    env_date = f"{when} +0000"
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-q", "-m", message],
        check=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.test",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.test",
            "GIT_AUTHOR_DATE": env_date,
            "GIT_COMMITTER_DATE": env_date,
            "PATH": "/usr/bin:/bin:/usr/local/bin",
        },
    )
    return _git(repo, "rev-parse", "HEAD")


def _evidence(sha: str, message: str, when: datetime) -> Commit:
    return Commit(
        evidence_id=f"git:commit:{sha}",
        source="git",
        source_ref=sha,
        retrieved_at=when,
        extractor_version="test",
        sha=sha,
        author_email="t@example.test",
        author_login=None,
        committed_at=when,
        message=message,
    )


def test_each_function_lists_only_the_commits_that_changed_it(tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    base = _commit(repo, BASE, "init", "2026-01-01T00:00:00")
    keyed = _commit(
        repo, BASE.replace("return 1", "return 10"), "SBX-1 change alpha", "2026-01-02T00:00:00"
    )
    unkeyed = _commit(
        repo,
        BASE.replace("return 1", "return 10").replace("return 2", "return 20"),
        "tweak beta",
        "2026-01-03T00:00:00",
    )
    git = LocalRepo(repo)
    commits = [
        _evidence(keyed, "SBX-1 change alpha", datetime(2026, 1, 2, tzinfo=UTC)),
        _evidence(unkeyed, "tweak beta", datetime(2026, 1, 3, tzinfo=UTC)),
    ]
    change = ChangeRef(
        repo="acme/repo",
        pr_number=1,
        base_sha=base,
        head_sha=unkeyed,
        merge_base_sha=base,
    )
    hunks = git.diff_hunks(base, unkeyed, context_lines=0)
    _, changed, _, _ = pipeline._code(change, hunks, commits, git, datetime(2026, 1, 4, tzinfo=UTC))

    by_entity = {item.entity_id: item.commit_shas for item in changed}
    assert by_entity["pkg.mod.alpha"] == [keyed]
    assert by_entity["pkg.mod.beta"] == [unkeyed]


def test_commits_by_entity_ignores_commits_that_only_touch_other_functions(tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, BASE, "init", "2026-01-01T00:00:00")
    only_beta = _commit(
        repo, BASE.replace("return 2", "return 3"), "beta only", "2026-01-02T00:00:00"
    )
    touched = pipeline._commits_by_entity(
        [_evidence(only_beta, "beta only", datetime(2026, 1, 2, tzinfo=UTC))], LocalRepo(repo)
    )
    assert touched == {("pkg/mod.py", "pkg.mod.beta"): [only_beta]}


def test_missing_commit_diff_leaves_the_function_unresolved_not_file_attributed(tmp_path) -> None:
    """TECH-001: when a commit's own diff is unavailable, its function gets no commit.

    The keyed commit to alpha is known; the commit that changed beta is not in the clone, so
    beta's attribution cannot be established. It must not inherit the keyed commit from the
    same file (that would let a keyed neighbour explain it), and the bundle says so.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    base = _commit(repo, BASE, "init", "2026-01-01T00:00:00")
    head = _commit(
        repo,
        BASE.replace("return 1", "return 10").replace("return 2", "return 20"),
        "SBX-1 change alpha and beta",
        "2026-01-02T00:00:00",
    )
    git = LocalRepo(repo)
    # The PR reports the head commit plus one that the clone does not have.
    missing = "f" * 40
    commits = [
        _evidence(head, "SBX-1 change alpha and beta", datetime(2026, 1, 2, tzinfo=UTC)),
        _evidence(missing, "tweak", datetime(2026, 1, 3, tzinfo=UTC)),
    ]
    change = ChangeRef(
        repo="acme/repo", pr_number=1, base_sha=base, head_sha=head, merge_base_sha=base
    )
    hunks = git.diff_hunks(base, head, context_lines=0)
    _, changed, _, _ = pipeline._code(change, hunks, commits, git, datetime(2026, 1, 4, tzinfo=UTC))
    by_entity = {item.entity_id: item.commit_shas for item in changed}
    assert by_entity == {"pkg.mod.alpha": [head], "pkg.mod.beta": [head]}

    # Now hide the head commit too: no commit's diff maps to either function.
    _, changed, _, _ = pipeline._code(
        change, hunks, [commits[1]], git, datetime(2026, 1, 4, tzinfo=UTC)
    )
    assert {item.entity_id: item.commit_shas for item in changed} == {
        "pkg.mod.alpha": [],
        "pkg.mod.beta": [],
    }
    notes = pipeline._attribution_notes(changed, [commits[1]])
    assert len(notes) == 1 and "unresolved for 2 changed function(s)" in notes[0]
    assert pipeline._attribution_notes(changed, []) == []


def test_keyed_neighbour_gives_no_work_item_key_to_the_unkeyed_function(tmp_path) -> None:
    """TECH-001 acceptance: the keyed commit to alpha carries no key to beta's change.

    C9 explains a function only through the work-item keys of the commits on it, so beta,
    with only the unkeyed commit, stays unexplained.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    base = _commit(repo, BASE, "init", "2026-01-01T00:00:00")
    keyed = _commit(
        repo, BASE.replace("return 1", "return 10"), "SBX-1 change alpha", "2026-01-02T00:00:00"
    )
    unkeyed = _commit(
        repo,
        BASE.replace("return 1", "return 10").replace("return 2", "return 20"),
        "tweak beta",
        "2026-01-03T00:00:00",
    )
    git = LocalRepo(repo)
    commits = [
        _evidence(keyed, "SBX-1 change alpha", datetime(2026, 1, 2, tzinfo=UTC)),
        _evidence(unkeyed, "tweak beta", datetime(2026, 1, 3, tzinfo=UTC)),
    ]
    change = ChangeRef(
        repo="acme/repo", pr_number=1, base_sha=base, head_sha=unkeyed, merge_base_sha=base
    )
    hunks = git.diff_hunks(base, unkeyed, context_lines=0)
    _, changed, _, _ = pipeline._code(change, hunks, commits, git, datetime(2026, 1, 4, tzinfo=UTC))
    keys = {keyed: {"SBX-1"}}
    explained_by_key = {
        ce.entity_id: bool(set().union(*(keys.get(s, set()) for s in ce.commit_shas)))
        for ce in changed
    }
    assert explained_by_key == {"pkg.mod.alpha": True, "pkg.mod.beta": False}
