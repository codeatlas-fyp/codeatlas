"""Failing-first tests for the frozen pipeline fix (TECH-017, CF2, CF1 attribution).

Each test states the behaviour the fix must have and is marked `xfail(strict=True)` so the
suite stays green until the fix lands; strict means an accidental pass is reported too.
When a fix lands, its xfail marker is removed in the same commit.

All fixtures are synthetic: key prefix SBX, author `t <t@example.test>`, invented module
names. Nothing is copied from a case's `sources/`.
"""

from __future__ import annotations

import os
import stat
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from codeatlas import pipeline
from codeatlas.analyze.criteria import WIKI_EXTRACTOR_VERSION, split_criteria
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.errors import CollectionError
from codeatlas.schema import ChangeRef, Commit

# ---- TECH-017: Jira wiki-style bullets without an "Acceptance Criteria" heading -------------

# Modelled on the *shape* of a Jira issue that lists its criteria as wiki bullets (" * ")
# under an intro line ending in ":", with no AC heading. The items are dotted names, so they
# contain no ". Capital" sentence boundary. All text is invented.
WIKI_BULLETS = """\
Rename the widget loaders and their hook

Add a deprecation warning to these classes:
 * sandbox.loaders.widget.OldWidgetCsvLoader
 * sandbox.loaders.widget.OldWidgetJsonLoader
 * sandbox.loaders.widget.OldWidgetXmlLoader
 * sandbox.hooks.widget.OldWidgetHook
"""
BULLETS = [
    "sandbox.loaders.widget.OldWidgetCsvLoader",
    "sandbox.loaders.widget.OldWidgetJsonLoader",
    "sandbox.loaders.widget.OldWidgetXmlLoader",
    "sandbox.hooks.widget.OldWidgetHook",
]


def test_tech017_each_jira_wiki_bullet_is_its_own_criterion() -> None:
    """Fixed in criteria@0.2.0 (opt-in); criteria@0.1.0 still collapses them (pinned below)."""
    criteria = split_criteria(
        requirement_key="SBX-7",
        version_no=1,
        description=WIKI_BULLETS,
        extractor_version=WIKI_EXTRACTOR_VERSION,
    )
    texts = [c.text for c in criteria]
    # One criterion per bullet, in order; whether the intro line is a criterion is not fixed here.
    assert [t for t in texts if t in BULLETS] == BULLETS
    assert all(sum(b in t for b in BULLETS) <= 1 for t in texts), texts


def test_tech017_criteria_0_1_0_is_unchanged() -> None:
    """The default extractor keeps its old behaviour, so existing packets still reproduce."""
    criteria = split_criteria(requirement_key="SBX-7", version_no=1, description=WIKI_BULLETS)
    assert len(criteria) == 1


# ---- helpers: a tiny synthetic git repository -----------------------------------------------

MOD = "LIMIT = 1\n\n\ndef alpha():\n    return 1\n"
OTHER = "def gamma():\n    return 3\n"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str, when: str) -> str:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    stamp = f"{when} +0000"
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-q", "-m", message],
        check=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.test",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.test",
            "GIT_AUTHOR_DATE": stamp,
            "GIT_COMMITTER_DATE": stamp,
        },
    )
    return _git(repo, "rev-parse", "HEAD")


def _evidence(sha: str, message: str, day: int) -> Commit:
    when = datetime(2026, 1, day, tzinfo=UTC)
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


def _new_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "core.autocrlf", "false")
    return repo


def _remove_loose_object(repo: Path, oid: str) -> None:
    """Delete one loose object, as a blobless clone that never fetched it would lack it."""
    path = repo / ".git" / "objects" / oid[:2] / oid[2:]
    assert path.is_file(), "the object must be loose for this fixture"
    path.chmod(stat.S_IWRITE | stat.S_IREAD)  # git writes objects read-only (Windows)
    path.unlink()


AT = datetime(2026, 1, 9, tzinfo=UTC)


# ---- CF2: a PR commit whose blob is missing must fail the case closed -----------------------


def test_cf2_missing_blob_of_a_pr_commit_fails_closed(tmp_path) -> None:
    """Fixed by strict git evidence (CF2, Phase C); the default stays tolerant (pending Q6)."""
    repo = _new_repo(tmp_path)
    base = _commit(repo, {"pkg/mod.py": MOD}, "init", "2026-01-01T00:00:00")
    # The middle state of mod.py exists only in this commit; its blob is then removed.
    middle_text = MOD.replace("return 1", "return 2")
    first = _commit(repo, {"pkg/mod.py": middle_text}, "SBX-7 first step", "2026-01-02T00:00:00")
    head = _commit(
        repo,
        {"pkg/mod.py": MOD.replace("return 1", "return 3")},
        "SBX-7 done",
        "2026-01-03T00:00:00",
    )
    middle_blob = _git(repo, "rev-parse", f"{first}:pkg/mod.py")
    _remove_loose_object(repo, middle_blob)

    git = LocalRepo(repo)
    commits = [_evidence(first, "SBX-7 first step", 2), _evidence(head, "SBX-7 done", 3)]
    change = ChangeRef(
        repo="sandbox/repo", pr_number=1, base_sha=base, head_sha=head, merge_base_sha=base
    )
    hunks = git.diff_hunks(base, head, context_lines=0)  # base and head blobs are present

    with pytest.raises(CollectionError) as caught:
        pipeline._code(change, hunks, commits, git, AT, strict=True)
    # The error names objects by prefix (never content): the commit, the path and the blob.
    message = str(caught.value)
    assert first[:12] in message and "pkg/mod.py" in message and middle_blob[:12] in message


# ---- CF1: a commit that did not touch a file is never attributed to it ----------------------


def _attribution_repo(tmp_path: Path) -> tuple[Path, str, str, str]:
    repo = _new_repo(tmp_path)
    base = _commit(repo, {"pkg/mod.py": MOD, "pkg/other.py": OTHER}, "init", "2026-01-01T00:00:00")
    touches_mod = _commit(
        repo,
        {"pkg/mod.py": MOD.replace("LIMIT = 1", "LIMIT = 2")},  # module level, outside alpha()
        "SBX-7 raise the limit",
        "2026-01-02T00:00:00",
    )
    touches_other = _commit(
        repo,
        {"pkg/other.py": OTHER.replace("return 3", "return 4")},
        "tweak gamma",
        "2026-01-03T00:00:00",
    )
    return repo, base, touches_mod, touches_other


def test_attribution_with_complete_commits_lists_only_the_touching_commit(tmp_path) -> None:
    """Guard for the fix: with every commit available the module-level change in mod.py lists
    only the commit that made it (passes today)."""
    repo, base, touches_mod, touches_other = _attribution_repo(tmp_path)
    git = LocalRepo(repo)
    change = ChangeRef(
        repo="sandbox/repo", pr_number=1, base_sha=base, head_sha=touches_other, merge_base_sha=base
    )
    commits = [
        _evidence(touches_mod, "SBX-7 raise the limit", 2),
        _evidence(touches_other, "tweak gamma", 3),
    ]
    hunks = git.diff_hunks(base, touches_other, context_lines=0)
    _, changed, _, _ = pipeline._code(change, hunks, commits, git, AT)
    by_file = {(c.file, c.entity_id): c.commit_shas for c in changed}
    assert by_file[("pkg/mod.py", None)] == [touches_mod]
    assert by_file[("pkg/other.py", "pkg.other.gamma")] == [touches_other]


@pytest.mark.xfail(
    strict=True,
    reason="CF1: when no listed commit's own diff touches a file, _code falls back to every "
    "PR commit (`touched.get(path, all_shas)`, pipeline.py:639), so a commit that never "
    "touched mod.py is attributed to its module-level change",
)
def test_cf1_no_silent_fallback_to_all_commits_for_an_untouched_file(tmp_path) -> None:
    repo, base, touches_mod, touches_other = _attribution_repo(tmp_path)
    git = LocalRepo(repo)
    change = ChangeRef(
        repo="sandbox/repo", pr_number=1, base_sha=base, head_sha=touches_other, merge_base_sha=base
    )
    # The commit that changed mod.py is not among the commits given (for example a truncated
    # commit list); the only listed commit touched other.py alone.
    commits = [_evidence(touches_other, "tweak gamma", 3)]
    hunks = git.diff_hunks(base, touches_other, context_lines=0)
    _, changed, _, _ = pipeline._code(change, hunks, commits, git, AT)
    mod_items = [c for c in changed if c.file == "pkg/mod.py"]
    assert mod_items, "the module-level change in mod.py must still be reported"
    for item in mod_items:
        assert touches_other not in item.commit_shas, (
            f"{touches_other[:12]} never touched pkg/mod.py but is attributed to it"
        )
