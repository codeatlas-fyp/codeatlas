"""Unit tests for the GitHub client. All HTTP mocked with respx — no network."""

from __future__ import annotations

import pytest
import respx
from httpx import Response

from codeatlas.collect.github import GitHubClient, GitHubClientConfig
from codeatlas.errors import CollectionError


def _client() -> GitHubClient:
    return GitHubClient(GitHubClientConfig(token="fake-token"))


@respx.mock
def test_pull_request_returns_json() -> None:
    route = respx.get("https://api.github.com/repos/x/y/pulls/1").mock(
        return_value=Response(200, json={"number": 1, "title": "SBX-4: late fee"})
    )
    with _client() as client:
        pr = client.pull_request("x/y", 1)
    assert route.called
    assert pr["title"] == "SBX-4: late fee"


@respx.mock
def test_commits_paginates_until_no_next_link() -> None:
    first_page = [{"sha": f"c{i}", "commit": {"message": f"msg {i}"}} for i in range(100)]
    second_page = [{"sha": "c100", "commit": {"message": "msg 100"}}]
    respx.get("https://api.github.com/repos/x/y/pulls/1/commits?per_page=100").mock(
        return_value=Response(
            200,
            json=first_page,
            headers={
                "Link": (
                    "<https://api.github.com/repos/x/y/pulls/1/commits"
                    '?per_page=100&page=2>; rel="next"'
                )
            },
        )
    )
    respx.get("https://api.github.com/repos/x/y/pulls/1/commits?per_page=100&page=2").mock(
        return_value=Response(200, json=second_page)
    )
    with _client() as client:
        commits = client.commits("x/y", 1)
    assert len(commits) == 101
    assert commits[-1]["sha"] == "c100"


@respx.mock
def test_reviews_includes_commit_id_which_c5_depends_on() -> None:
    respx.get("https://api.github.com/repos/x/y/pulls/1/reviews?per_page=100").mock(
        return_value=Response(
            200,
            json=[
                {
                    "id": 42,
                    "user": {"login": "areej8"},
                    "state": "APPROVED",
                    "commit_id": "abc123",
                    "submitted_at": "2026-10-05T12:00:00Z",
                },
            ],
        )
    )
    with _client() as client:
        reviews = client.reviews("x/y", 1)
    assert reviews[0]["commit_id"] == "abc123"


@respx.mock
def test_404_on_file_returns_none_not_raise() -> None:
    respx.get("https://api.github.com/repos/x/y/contents/CODEOWNERS?ref=abc").mock(
        return_value=Response(404, json={"message": "Not Found"})
    )
    with _client() as client:
        assert client.file_at_commit("x/y", "CODEOWNERS", "abc") is None


@respx.mock
def test_non_404_error_raises_collection_error() -> None:
    respx.get("https://api.github.com/repos/x/y/pulls/1").mock(
        return_value=Response(401, json={"message": "Bad credentials"})
    )
    with _client() as client, pytest.raises(CollectionError) as exc:
        client.pull_request("x/y", 1)
    assert exc.value.status == 401
    assert exc.value.retryable is False


@respx.mock
def test_pagination_network_path_cannot_redirect_token_to_another_host() -> None:
    respx.get("https://api.github.com/repos/x/y/pulls/1/commits?per_page=100").mock(
        return_value=Response(
            200,
            json=[{"sha": "first"}],
            headers={"Link": '<//attacker.example/next?page=2>; rel="next"'},
        )
    )
    same_host = respx.get("https://api.github.com/next?page=2").mock(
        return_value=Response(200, json=[{"sha": "second"}])
    )
    with _client() as client:
        assert [item["sha"] for item in client.commits("x/y", 1)] == ["first", "second"]
    assert same_host.called


@respx.mock
def test_provider_error_body_is_not_exposed() -> None:
    respx.get("https://api.github.com/repos/x/y/pulls/1").mock(
        return_value=Response(401, text="fake-token private provider content")
    )
    with _client() as client, pytest.raises(CollectionError) as exc:
        client.pull_request("x/y", 1)
    assert "fake-token" not in str(exc.value)
    assert "private provider content" not in str(exc.value)


@respx.mock
def test_malformed_next_link_fails_instead_of_silently_truncating() -> None:
    respx.get("https://api.github.com/repos/x/y/pulls/1/commits?per_page=100").mock(
        return_value=Response(
            200, json=[{"sha": "first"}], headers={"Link": '<http://[bad/>; rel="next"'}
        )
    )
    with _client() as client, pytest.raises(CollectionError, match="invalid next-page link"):
        client.commits("x/y", 1)


@respx.mock
def test_500_retries_then_raises() -> None:
    respx.get("https://api.github.com/repos/x/y/pulls/1").mock(
        return_value=Response(503, json={"message": "Service Unavailable"})
    )
    with _client() as client, pytest.raises(CollectionError) as exc:
        client.pull_request("x/y", 1)
    assert exc.value.status == 503
    assert exc.value.retryable is True


# --- TECH-019: 429 backoff --------------------------------------------------------------------


def test_retry_wait_honours_valid_retry_after_and_backs_off_without_it() -> None:
    from codeatlas.collect.github.client import _retry_wait

    assert _retry_wait("7", 0) == 7.0
    assert _retry_wait("600", 0) == 60.0  # capped
    assert [_retry_wait(None, attempt) for attempt in range(3)] == [1.0, 2.0, 4.0]
    assert _retry_wait("soon", 2) == 4.0  # malformed: exponential, not a fixed 5 s
    assert _retry_wait("-3", 1) == 2.0  # negative: exponential
    assert _retry_wait("Wed, 21 Oct 2015 07:28:00 GMT", 1) == 0.0  # a date in the past


@respx.mock
def test_429_without_retry_after_backs_off_exponentially_then_succeeds(monkeypatch) -> None:
    from codeatlas.collect.github import client as client_module

    waits: list[float] = []
    monkeypatch.setattr(client_module, "_sleep", waits.append)
    respx.get("https://api.github.com/repos/x/y/pulls/1").mock(
        side_effect=[Response(429), Response(429), Response(200, json={"number": 1})]
    )
    with _client() as client:
        assert client.pull_request("x/y", 1)["number"] == 1
    assert waits == [1.0, 2.0]


@respx.mock
def test_429_retry_exhaustion_on_a_later_page_returns_no_partial_list(monkeypatch) -> None:
    from codeatlas.collect.github import client as client_module

    waits: list[float] = []
    monkeypatch.setattr(client_module, "_sleep", waits.append)
    next_link = '<https://api.github.com/repos/x/y/pulls/1/commits?page=2>; rel="next"'
    respx.get("https://api.github.com/repos/x/y/pulls/1/commits", params={"page": "2"}).mock(
        return_value=Response(429)
    )
    respx.get("https://api.github.com/repos/x/y/pulls/1/commits").mock(
        return_value=Response(200, json=[{"sha": "a"}], headers={"Link": next_link})
    )
    with _client() as client, pytest.raises(CollectionError) as exc:
        client.commits("x/y", 1)
    assert exc.value.status == 429
    assert exc.value.retryable is True  # temporary: the caller may retry the whole collection
    assert waits == [1.0, 2.0, 4.0]


@respx.mock
def test_paged_retry_after_is_respected_and_503_exhaustion_is_retryable(monkeypatch) -> None:
    from codeatlas.collect.github import client as client_module

    waits: list[float] = []
    monkeypatch.setattr(client_module, "_sleep", waits.append)
    respx.get("https://api.github.com/repos/x/y/pulls/1/reviews").mock(
        side_effect=[Response(429, headers={"Retry-After": "3"}), Response(200, json=[])]
    )
    respx.get("https://api.github.com/repos/x/y/pulls/1/commits").mock(return_value=Response(503))
    with _client() as client:
        assert client.reviews("x/y", 1) == []
        assert waits == [3.0]  # the server's valid delay, not the fallback
        with pytest.raises(CollectionError) as exc:
            client.commits("x/y", 1)
    assert exc.value.status == 503 and exc.value.retryable is True
    assert waits[1:] == [1.0, 2.0, 4.0]


@respx.mock
def test_paged_404_is_not_retryable(monkeypatch) -> None:
    from codeatlas.collect.github import client as client_module

    monkeypatch.setattr(client_module, "_sleep", lambda _s: None)
    respx.get("https://api.github.com/repos/x/y/pulls/1/commits").mock(return_value=Response(404))
    with _client() as client, pytest.raises(CollectionError) as exc:
        client.commits("x/y", 1)
    assert exc.value.status == 404 and exc.value.retryable is False
