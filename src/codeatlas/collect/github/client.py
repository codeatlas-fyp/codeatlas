"""Read-only GitHub REST client (spec §6 `collect.github`, step-9).

Fetches the three resources CodeAtlas needs for one pull request:
  - the pull request itself (base + head SHAs, title, body, labels, author),
  - its commits (sha, author email, login, committed_at, message),
  - its reviews (reviewer, state, commit_id, submitted_at).

Also pulls the base-commit `CODEOWNERS` as raw text — the governance snapshot
in Branch 3 parses it. No other side effects: GET only, no writes.

Rate-limit handling: on `X-RateLimit-Remaining: 0`, sleep until
`X-RateLimit-Reset`. On 429, honour a valid `Retry-After` (seconds or an HTTP
date, capped at 60 s); without one, back off exponentially (1 s, 2 s, 4 s). On
5xx, retry with the same exponential backoff. After `MAX_5XX_RETRIES` retries
the call raises `CollectionError`; a paginated call never returns the pages it
had already read, so partial evidence is never stored.

Pagination: GitHub returns up to 100 items per page; we page until the `Link`
header has no `rel="next"`.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, cast
from urllib.parse import urlencode, urlsplit

import httpx

from codeatlas.errors import CollectionError

DEFAULT_API_BASE = "https://api.github.com"
DEFAULT_TIMEOUT_S = 30.0
PER_PAGE = 100
MAX_PAGES = 100  # 10,000 items; nothing in our sandbox will approach this
MAX_5XX_RETRIES = 3
BACKOFF_BASE_S = 1.0
MAX_WAIT_S = 60.0
_sleep = time.sleep  # replaced in tests


@dataclass(frozen=True)
class GitHubClientConfig:
    """Immutable client config. Pass this instead of positional args."""

    token: str
    api_base: str = DEFAULT_API_BASE
    timeout_s: float = DEFAULT_TIMEOUT_S
    user_agent: str = "codeatlas/0.1 (+https://github.com/codeatlas-fyp/codeatlas)"


class GitHubClient:
    """Thin read-only wrapper around GitHub REST v3.

    All methods return the raw JSON GitHub sent — the recorder sanitises it, and
    `analyze/` turns it into `Commit`, `Review`, `WorkItemRef` evidence objects.
    """

    def __init__(self, config: GitHubClientConfig) -> None:
        self._config = config
        self._session: httpx.Client | None = None

    # ---- public surface --------------------------------------------------

    def pull_request(self, repo: str, number: int) -> dict[str, Any]:
        """GET /repos/{repo}/pulls/{number} — PR metadata (base/head SHAs, title, body)."""
        data = self._get_json(f"/repos/{repo}/pulls/{number}")
        if not isinstance(data, dict):
            raise CollectionError(
                source="github",
                status=None,
                retryable=False,
                detail="GitHub pull-request response was not a JSON object",
            )
        return cast("dict[str, Any]", data)

    def authenticated_user(self) -> dict[str, Any]:
        """Validate the token and return the account's public profile fields."""
        data = self._get_json("/user")
        if not isinstance(data, dict):
            raise CollectionError(
                "github", status=None, retryable=False, detail="invalid user response"
            )
        return cast("dict[str, Any]", data)

    def repositories(self) -> list[dict[str, Any]]:
        """Repositories visible to the authenticated user."""
        return self._get_paged("/user/repos?sort=updated&per_page=100")

    def pull_requests(self, repo: str) -> list[dict[str, Any]]:
        """Open pull requests for a repository selected from the account catalog."""
        _checked_repo(repo)
        return self._get_paged(f"/repos/{repo}/pulls?state=open&per_page=100")

    def commits(self, repo: str, number: int) -> list[dict[str, Any]]:
        """GET /repos/{repo}/pulls/{number}/commits — all commits, oldest first."""
        return self._get_paged(f"/repos/{repo}/pulls/{number}/commits")

    def reviews(self, repo: str, number: int) -> list[dict[str, Any]]:
        """GET /repos/{repo}/pulls/{number}/reviews. Includes `commit_id` per review for C5."""
        return self._get_paged(f"/repos/{repo}/pulls/{number}/reviews")

    def file_at_commit(self, repo: str, path: str, ref: str) -> str | None:
        """GET /repos/{repo}/contents/{path}?ref={ref} — raw file text at a commit.

        Returns None if the file is absent at that ref (404), which is how a
        missing CODEOWNERS at the base commit is signalled.
        """
        url = f"/repos/{repo}/contents/{path}?{urlencode({'ref': ref})}"
        try:
            data = self._get_json(url, accept="application/vnd.github.raw")
        except CollectionError as error:
            if error.status == 404:
                return None
            raise
        return data if isinstance(data, str) else None

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None

    def __enter__(self) -> GitHubClient:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    # ---- plumbing --------------------------------------------------------

    def _session_(self) -> httpx.Client:
        if self._session is None:
            headers = {
                "Authorization": f"Bearer {self._config.token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": self._config.user_agent,
                "X-GitHub-Api-Version": "2022-11-28",
            }
            self._session = httpx.Client(
                base_url=self._config.api_base,
                headers=headers,
                timeout=self._config.timeout_s,
            )
        return self._session

    def _get_json(self, path: str, *, accept: str | None = None) -> Any:
        """One GET with retry on 5xx, honour on 429, sleep on rate exhaustion."""
        headers: dict[str, str] = {}
        if accept is not None:
            headers["Accept"] = accept

        for attempt in range(MAX_5XX_RETRIES + 1):
            resp = self._session_().get(path, headers=headers)

            # Rate-limit prevention: GitHub tells us how many requests remain.
            remaining = resp.headers.get("X-RateLimit-Remaining")
            if remaining == "0" and resp.status_code != 200:
                reset = int(resp.headers.get("X-RateLimit-Reset", "0"))
                wait = max(0, reset - int(time.time())) + 1
                _sleep(min(wait, MAX_WAIT_S))

            if resp.status_code == 429:
                if attempt == MAX_5XX_RETRIES:
                    break
                _sleep(_retry_wait(resp.headers.get("Retry-After"), attempt))
                continue

            if 500 <= resp.status_code < 600 and attempt < MAX_5XX_RETRIES:
                _sleep(BACKOFF_BASE_S * 2**attempt)
                continue

            if resp.status_code >= 400:
                raise CollectionError(
                    source="github",
                    status=resp.status_code,
                    retryable=resp.status_code in (502, 503, 504),
                    detail=f"GitHub request returned HTTP {resp.status_code}",
                )

            if accept == "application/vnd.github.raw":
                return resp.text
            return resp.json()

        raise CollectionError(
            source="github",
            status=None,
            retryable=True,
            detail=f"GET {path} exceeded retries",
        )

    def _get_paged(self, path: str) -> list[dict[str, Any]]:
        """Follow `Link: rel=next` until exhausted."""
        results: list[dict[str, Any]] = []
        first = path
        if "per_page=" not in first:
            first += ("&" if "?" in first else "?") + f"per_page={PER_PAGE}"
        next_path: str | None = first
        pages = 0
        while next_path is not None and pages < MAX_PAGES:
            resp = self._paged_response(next_path)
            if resp.status_code >= 400:
                # A page whose retries ran out on 429 or a gateway error is a temporary failure
                # like the same error on a single request; other errors are final (TECH-019).
                raise CollectionError(
                    source="github",
                    status=resp.status_code,
                    retryable=resp.status_code in (429, 502, 503, 504),
                    detail=f"GET {next_path} -> {resp.status_code}",
                )
            page = resp.json()
            if not isinstance(page, list):
                raise CollectionError(
                    source="github",
                    status=resp.status_code,
                    retryable=False,
                    detail="GitHub paginated response was not a list",
                )
            results.extend(page)
            next_path = _next_link(resp.headers.get("Link", ""))
            pages += 1
        if next_path is not None:
            raise CollectionError(
                source="github",
                status=None,
                retryable=False,
                detail=f"pagination exceeded the {MAX_PAGES}-page safety limit",
            )
        return results

    def _paged_response(self, path: str) -> httpx.Response:
        for attempt in range(MAX_5XX_RETRIES + 1):
            try:
                response = self._session_().get(path)
            except httpx.TransportError as error:
                if attempt == MAX_5XX_RETRIES:
                    raise CollectionError(
                        "github", status=None, retryable=True, detail="request transport failed"
                    ) from error
                _sleep(BACKOFF_BASE_S * 2**attempt)
                continue
            if response.status_code == 429:
                if attempt == MAX_5XX_RETRIES:
                    return response
                _sleep(_retry_wait(response.headers.get("Retry-After"), attempt))
                continue
            if 500 <= response.status_code < 600 and attempt < MAX_5XX_RETRIES:
                _sleep(BACKOFF_BASE_S * 2**attempt)
                continue
            return response
        raise CollectionError(
            "github", status=None, retryable=True, detail="page retries exhausted"
        )


def client_from_env() -> GitHubClient:
    """Build a client from `CODEATLAS_GITHUB_TOKEN`. Raises if the token is missing."""
    token = os.environ.get("CODEATLAS_GITHUB_TOKEN", "")
    if not token:
        raise CollectionError(
            source="github",
            status=None,
            retryable=False,
            detail="CODEATLAS_GITHUB_TOKEN is not set",
        )
    return GitHubClient(GitHubClientConfig(token=token))


def _next_link(link_header: str) -> str | None:
    """Parse the Link header's rel=next URL. Returns the path with query only."""
    if not link_header:
        return None
    for part in link_header.split(","):
        chunks = [c.strip() for c in part.split(";")]
        if 'rel="next"' not in chunks:
            continue
        url_chunk = chunks[0]
        if url_chunk.startswith("<") and url_chunk.endswith(">"):
            url = url_chunk[1:-1]
            try:
                parsed = urlsplit(url)
            except ValueError as error:
                raise CollectionError(
                    "github", status=None, retryable=False, detail="invalid next-page link"
                ) from error
            # Constrain every next-page request to the configured API host.
            if not parsed.path or parsed.scheme not in {"", "http", "https"}:
                raise CollectionError(
                    "github", status=None, retryable=False, detail="invalid next-page link"
                )
            path = "/" + parsed.path.lstrip("/")
            return f"{path}?{parsed.query}" if parsed.query else path
        raise CollectionError(
            "github", status=None, retryable=False, detail="invalid next-page link"
        )
    return None


def _checked_repo(repo: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("repository must be an owner/name identifier")
    return repo


def _retry_wait(retry_after: str | None, attempt: int) -> float:
    """Seconds to wait before retrying a 429 (TECH-019).

    A valid `Retry-After` (non-negative seconds, or an HTTP date) is honoured, capped at
    `MAX_WAIT_S`. Without one (absent, malformed or negative) the wait grows exponentially
    with the attempt: 1 s, 2 s, 4 s, instead of a fixed 5 s.
    """
    seconds: float | None = None
    if retry_after is not None:
        value = retry_after.strip()
        try:
            seconds = float(value)
        except ValueError:
            try:
                when = parsedate_to_datetime(value)
            except (TypeError, ValueError):
                when = None
            if when is not None:
                if when.tzinfo is None:
                    when = when.replace(tzinfo=UTC)
                seconds = (when - datetime.now(UTC)).total_seconds()
                seconds = max(seconds, 0.0)
        if seconds is not None and (seconds != seconds or seconds < 0):  # NaN or negative
            seconds = None
    if seconds is None:
        seconds = BACKOFF_BASE_S * 2**attempt
    return min(seconds, MAX_WAIT_S)
