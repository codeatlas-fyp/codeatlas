"""A GitHub review with no recorded commit is kept, not dropped (TECH-014).

Dropping it removed real owner approvals, so C5 reported "code owner did not approve" for
pull requests the owner did approve. The review is now kept with `commit_id=None`, which C5
never counts as approval of the head (it gives INSUFFICIENT_EVIDENCE where it is decisive).
"""

from datetime import UTC, datetime

from codeatlas import pipeline
from codeatlas.config import load_policy

AT = datetime(2026, 12, 1, tzinfo=UTC)
HEAD = "b" * 40


class _GitHub:
    def pull_request(self, repo, number):
        return {
            "base": {"sha": "a" * 40, "ref": "main"},
            "head": {"sha": HEAD, "ref": "feature/x"},
            "title": "SBX-1 change",
            "body": "",
            "user": {"login": "author"},
        }

    def commits(self, repo, number):
        return []

    def reviews(self, repo, number):
        base = {"submitted_at": "2026-11-30T10:00:00Z", "state": "APPROVED"}
        return [
            {**base, "id": 1, "user": {"login": "owner"}, "commit_id": None},
            {**base, "id": 2, "user": {"login": "other"}, "commit_id": HEAD},
            {**base, "id": 3, "user": {"login": "odd"}, "commit_id": 42},
        ]


class _Git:
    def merge_base(self, base, head):
        return "a" * 40


def test_review_without_commit_is_kept_as_unknown_and_noted() -> None:
    policy, _ = load_policy(None)
    change = pipeline._from_pull_request(
        pipeline.PullRequestTarget(repo="acme/repo", number=1),
        pipeline.ChangeSources(github=_GitHub(), git=_Git()),  # type: ignore[arg-type]
        policy,
        AT,
    )
    by_login = {review.reviewer_login: review.commit_id for review in change.reviews}
    assert by_login == {"owner": None, "other": HEAD}  # the malformed commit id is still dropped
    assert any("no recorded commit" in note for note in change.collection_notes)
