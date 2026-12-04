"""Provider clients for the application layer.

The API routes start evaluations and validate connections, so they need the GitHub and Jira
clients. They import them from here rather than from `codeatlas.collect`, so the import
contracts can check that `codeatlas.api` never imports a collector or a network library
directly (contract K5 in `.importlinter`).
"""

from typing import Any

from codeatlas.collect.github.client import GitHubClient, GitHubClientConfig
from codeatlas.collect.jira.client import JiraClient

__all__ = ["GitHubClient", "GitHubClientConfig", "JiraClient", "ref_of"]


def ref_of(payload: dict[str, Any], key: str) -> dict[str, Any]:
    """Return a nested GitHub object such as a PR's `base`, `head` or `user`, or {} if absent."""
    value = payload.get(key)
    return value if isinstance(value, dict) else {}
