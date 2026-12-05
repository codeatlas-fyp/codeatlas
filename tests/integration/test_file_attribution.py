"""CF1: a change is attributed only to the PR commits whose own diff touched its file.

Before the fix, a file that no listed commit touched fell back to every PR commit, so a keyed
commit that only changed another file could explain its module-level change. All repositories
are synthetic (key prefix SBX, author `t <t@example.test>`).
"""

from __future__ import annotations

from pathlib import Path

from codeatlas import pipeline
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.schema import ChangedEntity, ChangeRef, Commit
from tests.integration.test_frozen_fix_xfail import AT, MOD, OTHER, _commit, _evidence, _new_repo

LIMIT_2 = MOD.replace("LIMIT = 1", "LIMIT = 2")  # module level, outside alpha()
LIMIT_3 = MOD.replace("LIMIT = 1", "LIMIT = 3")
GAMMA_4 = OTHER.replace("return 3", "return 4")


def _changed(repo: Path, base: str, head: str, commits: list[Commit]) -> list[ChangedEntity]:
    git = LocalRepo(repo)
    change = ChangeRef(
        repo="sandbox/repo", pr_number=1, base_sha=base, head_sha=head, merge_base_sha=base
    )
    hunks = git.diff_hunks(base, head, context_lines=0)
    return pipeline._code(change, hunks, commits, git, AT)[1]


def _by_item(changed: list[ChangedEntity]) -> dict[tuple[str, str | None], list[str]]:
    return {(c.file, c.entity_id): c.commit_shas for c in changed}


def _base(tmp_path: Path) -> tuple[Path, str]:
    repo = _new_repo(tmp_path)
    return repo, _commit(
        repo, {"pkg/mod.py": MOD, "pkg/other.py": OTHER}, "init", "2026-01-01T00:00:00"
    )


def test_a_commit_touching_only_other_py_is_not_attributed_to_mod_py(tmp_path: Path) -> None:
    repo, base = _base(tmp_path)
    _commit(repo, {"pkg/mod.py": LIMIT_2}, "untracked change", "2026-01-02T00:00:00")
    other = _commit(repo, {"pkg/other.py": GAMMA_4}, "SBX-7 gamma", "2026-01-03T00:00:00")
    # Only the keyed commit is listed; it never touched mod.py.
    items = _by_item(_changed(repo, base, other, [_evidence(other, "SBX-7 gamma", 3)]))
    assert items == {
        ("pkg/mod.py", None): [],  # unexplained, not borrowed from the keyed commit
        ("pkg/other.py", "pkg.other.gamma"): [other],
    }


def test_a_commit_touching_both_files_is_attributed_to_both(tmp_path: Path) -> None:
    repo, base = _base(tmp_path)
    both = _commit(
        repo, {"pkg/mod.py": LIMIT_2, "pkg/other.py": GAMMA_4}, "SBX-7 both", "2026-01-02T00:00:00"
    )
    items = _by_item(_changed(repo, base, both, [_evidence(both, "SBX-7 both", 2)]))
    assert items == {
        ("pkg/mod.py", None): [both],
        ("pkg/other.py", "pkg.other.gamma"): [both],
    }


def test_module_level_hunks_use_only_the_commits_touching_that_file(tmp_path: Path) -> None:
    repo, base = _base(tmp_path)
    first = _commit(repo, {"pkg/mod.py": LIMIT_2}, "SBX-7 limit", "2026-01-02T00:00:00")
    other = _commit(repo, {"pkg/other.py": GAMMA_4}, "SBX-8 gamma", "2026-01-03T00:00:00")
    last = _commit(repo, {"pkg/mod.py": LIMIT_3}, "SBX-7 limit again", "2026-01-04T00:00:00")
    commits = [
        _evidence(first, "SBX-7 limit", 2),
        _evidence(other, "SBX-8 gamma", 3),
        _evidence(last, "SBX-7 limit again", 4),
    ]
    items = _by_item(_changed(repo, base, last, commits))
    assert items[("pkg/mod.py", None)] == [first, last]
    assert items[("pkg/other.py", "pkg.other.gamma")] == [other]
