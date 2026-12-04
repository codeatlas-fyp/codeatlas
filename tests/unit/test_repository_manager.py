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
