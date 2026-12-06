"""Managed repository snapshots: the origin remote is reused on a second evaluation."""

import pygit2

from codeatlas.integrations.repositories import set_origin


def test_set_origin_creates_the_remote_on_first_use(tmp_path) -> None:
    repo = pygit2.init_repository(str(tmp_path / "snap"), bare=True)
    remote = set_origin(repo, "https://github.com/acme/one.git")
    assert remote.name == "origin"
    assert repo.remotes["origin"].url == "https://github.com/acme/one.git"


def test_set_origin_updates_an_existing_remote_instead_of_failing(tmp_path) -> None:
    # Regression: a cached snapshot already has "origin", and Remote.url has no setter.
    repo = pygit2.init_repository(str(tmp_path / "snap"), bare=True)
    set_origin(repo, "https://github.com/acme/one.git")
    remote = set_origin(repo, "https://github.com/acme/two.git")
    assert remote.url == "https://github.com/acme/two.git"
    assert [item.name for item in repo.remotes] == ["origin"]


# --- base branch moved on (live mode): accept a base that is still on the branch ---------------

import pytest  # noqa: E402

from codeatlas.api.settings import WebSettings  # noqa: E402
from codeatlas.integrations.repositories import (  # noqa: E402
    PreparedRepo,
    RepositoryManager,
    RepositoryPreparationError,
    base_branch_note,
)

PR = 6


def _commit(repo: pygit2.Repository, ref: str | None, parents: list, text: str) -> str:
    blob = repo.create_blob(text.encode())
    builder = repo.TreeBuilder()
    builder.insert("app.py", blob, pygit2.GIT_FILEMODE_BLOB)
    sig = pygit2.Signature("t", "t@example.invalid", 1_700_000_000, 0)
    oid = repo.create_commit(ref, sig, sig, text, builder.write(), parents)
    return str(oid)


@pytest.fixture
def source(tmp_path):
    """A source repository: main at m1, the PR branched from m1 (head p1)."""
    repo = pygit2.init_repository(str(tmp_path / "source"), bare=True)
    m1 = _commit(repo, "refs/heads/main", [], "m1")
    p1 = _commit(repo, f"refs/pull/{PR}/head", [pygit2.Oid(hex=m1)], "p1")
    return repo, m1, p1


def _manager(tmp_path, monkeypatch, source_repo: pygit2.Repository) -> RepositoryManager:
    """The real manager; only the network fetch is replaced by a fetch from the local source."""

    def fetch(self, repo, repository, pr_number, base_ref, token):  # type: ignore[no-untyped-def]
        remote = set_origin(repo, source_repo.path)
        remote.fetch(
            [
                f"+refs/heads/{base_ref}:refs/codeatlas/base-{pr_number}",
                f"+refs/pull/{pr_number}/head:refs/codeatlas/pr-{pr_number}",
            ]
        )

    monkeypatch.setattr(RepositoryManager, "_fetch", fetch)
    return RepositoryManager(
        WebSettings(bundle_dir=tmp_path / "bundles", repo_cache_dir=tmp_path / "cache")
    )


def _prepare(manager: RepositoryManager, base: str, head: str) -> PreparedRepo:
    return manager.prepare("acme/sandbox", PR, "main", base, head, "token")


def test_base_tip_equal_to_the_pr_base_is_accepted_without_a_note(
    tmp_path, monkeypatch, source
) -> None:
    repo, m1, p1 = source
    prepared = _prepare(_manager(tmp_path, monkeypatch, repo), m1, p1)
    assert prepared.notes == []
    assert prepared.merge_base(m1, p1) == m1


def test_base_branch_moved_ahead_is_accepted_and_evaluated_at_the_pr_base(
    tmp_path, monkeypatch, source
) -> None:
    repo, m1, p1 = source
    m2 = _commit(repo, "refs/heads/main", [pygit2.Oid(hex=m1)], "m2")
    _commit(repo, "refs/heads/main", [pygit2.Oid(hex=m2)], "m3")
    prepared = _prepare(_manager(tmp_path, monkeypatch, repo), m1, p1)
    assert prepared.notes == [base_branch_note(2, "main", m1)]
    assert prepared.notes[0] == (
        f"Base branch main has 2 newer commits than the pull request's base; "
        f"evaluated against the PR's recorded base {m1}."
    )
    assert prepared.merge_base(m1, p1) == m1  # the recorded base, not the moved tip


def test_a_base_no_longer_on_the_branch_is_refused(tmp_path, monkeypatch, source) -> None:
    repo, m1, p1 = source
    # Rewritten history: main is force-pushed to an unrelated root, so m1 is not on it.
    _commit(repo, None, [], "orphan")
    rewritten = _commit(repo, None, [], "rewritten main")
    repo.references["refs/heads/main"].set_target(rewritten)
    with pytest.raises(RepositoryPreparationError) as error:
        _prepare(_manager(tmp_path, monkeypatch, repo), m1, p1)
    assert error.value.code == "base_not_in_history"
    assert error.value.public_message == (
        "The pull request's base commit is no longer on main. "
        "Update the branch on GitHub and refresh."
    )


def test_a_base_that_was_never_fetched_is_refused(tmp_path, monkeypatch, source) -> None:
    repo, _m1, p1 = source
    with pytest.raises(RepositoryPreparationError) as error:
        _prepare(_manager(tmp_path, monkeypatch, repo), "f" * 40, p1)
    assert error.value.code == "base_not_in_history"


def test_a_changed_head_is_still_sha_mismatch(tmp_path, monkeypatch, source) -> None:
    repo, m1, p1 = source
    _commit(repo, f"refs/pull/{PR}/head", [pygit2.Oid(hex=p1)], "p2")  # pushed after submit
    with pytest.raises(RepositoryPreparationError) as error:
        _prepare(_manager(tmp_path, monkeypatch, repo), m1, p1)
    assert error.value.code == "sha_mismatch"


def test_new_code_has_a_message_and_an_action() -> None:
    from codeatlas.api.views import FAILURE_ACTIONS
    from codeatlas.jobs.service import _safe_failure_message

    assert FAILURE_ACTIONS["base_not_in_history"] == "refresh_prs"
    assert "no longer on its base branch" in _safe_failure_message("base_not_in_history")
