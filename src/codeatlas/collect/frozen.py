"""Strict, offline adapters for a checksummed evaluation-repository case.

Legacy cases require historical status-category evidence. Contract v4 stores cutoff
snapshots and treats unavailable lifecycle information conservatively.
"""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pygit2
import yaml

from codeatlas.analyze.keys import find_keys
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.collect.jira.client import status_categories
from codeatlas.config import load_identity_map, load_policy
from codeatlas.errors import CollectionError, ConfigError
from codeatlas.schema import IdentityMap, Policy

_KEY = re.compile(r"[A-Z][A-Z0-9_]*-\d+\Z")
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")


# Frozen issue copies whose history the loader can rebuild; any other source is unavailable.
_HISTORY_SOURCES = frozenset({"apache_mail_archive", "jira_rest", "jira_rest_cache"})


def _time(value: object) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ConfigError("Frozen case timestamps must include a timezone.")
        return value.astimezone(UTC)
    if not isinstance(value, str):
        raise ConfigError("Frozen case has an invalid timestamp.")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as error:
        raise ConfigError("Frozen case has an invalid timestamp.") from error
    if result.tzinfo is None:
        raise ConfigError("Frozen case timestamps must include a timezone.")
    return result.astimezone(UTC)


def _json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ConfigError("Frozen case contains missing or invalid JSON evidence.") from error


_TEXT_FIELDS = ("summary", "description")


class FrozenHistoryUnavailable(Exception):
    """The requirement history at the cutoff cannot be rebuilt; the message says why."""


def _cutoff_texts(summary: str, description: str) -> set[str]:
    """The text `jira_<KEY>_at_cutoff.txt` would hold for this summary and description.

    The freeze tool writes `summary, blank line, description` in text mode and the loader reads
    it back with universal newlines. Written on Windows, a CRLF inside Jira text becomes CR CR LF
    and reads back as two line breaks, so both platforms' forms are exact matches.
    """
    text = f"{summary}\n\n{description}".rstrip()
    written = (text, text.replace("\n", "\r\n"))
    return {w.replace("\r\n", "\n").replace("\r", "\n").rstrip() for w in written}


def _entry(
    index: int,
    history: dict[str, Any],
    field: str,
    old: str | None,
    new: str | None,
    *,
    archived: bool,
) -> dict[str, Any]:
    """One changelog entry for the lifecycle reconstruction (no author: none is verified)."""
    identity = history.get("archive_mid") if archived else history.get("id")
    return {
        "id": str(identity or f"frozen-{index}"),
        "created": history["created"],
        "items": [{"field": field, "fromString": old, "toString": new}],
    }


class FrozenJira:
    """Read only the issue, history, categories and memberships covered by a manifest."""

    def __init__(
        self, root: Path, listed: set[str], cutoff: datetime, *, contract_v4: bool = False
    ):
        self.root = root
        self.listed = listed
        self.cutoff = cutoff
        self.contract_v4 = contract_v4

    def _read(self, relative: str) -> Any:
        if relative not in self.listed:
            raise ConfigError(f"Frozen case lacks required evidence: {relative}")
        return _json(self.root / relative)

    def fetch_issue(self, key: str) -> dict[str, Any]:
        if not _KEY.fullmatch(key):
            raise ConfigError("Frozen case has an invalid Jira key.")
        issue = self._read(f"sources/jira_{key}.json")
        if not isinstance(issue, dict) or issue.get("key") != key:
            raise ConfigError("Frozen Jira issue does not match its key.")
        fields = issue.get("fields")
        if not isinstance(fields, dict):
            raise ConfigError("Frozen Jira issue fields are missing.")
        updated = fields.get("updated")
        if not isinstance(updated, str) or _time(updated) > self.cutoff:
            raise ConfigError("Frozen Jira issue cannot be verified at the decision cutoff.")
        return issue

    def fetch_changelog(self, key: str) -> list[dict[str, Any]]:
        issue = self.fetch_issue(key)
        changelog = issue.get("changelog")
        if not isinstance(changelog, dict):
            raise ConfigError("Frozen Jira changelog is missing.")
        history = changelog.get("histories")
        if not isinstance(history, list) or any(
            not isinstance(item, dict)
            or not isinstance(item.get("created"), str)
            or _time(item["created"]) > self.cutoff
            for item in history
        ):
            raise ConfigError("Frozen Jira changelog is missing or extends beyond the cutoff.")
        return history

    def fetch_status_categories(self, project_key: str) -> dict[str, str]:
        data = self._read(f"sources/{project_key}.statuses.json")
        if not isinstance(data, list):
            raise ConfigError("Frozen Jira status categories are invalid.")
        categories = status_categories(data)
        if not categories:
            raise ConfigError("Frozen Jira status categories are empty.")
        return categories

    def fetch_cutoff_snapshot(self, key: str) -> dict[str, Any]:
        """Read v4 cutoff evidence, without consulting the as-fetched issue."""
        if not self.contract_v4 or not _KEY.fullmatch(key):
            raise ConfigError("Frozen cutoff evidence is unavailable.")
        relative = f"sources/jira_{key}_at_cutoff.txt"
        if relative not in self.listed:
            raise ConfigError(f"Frozen case lacks required evidence: {relative}")
        try:
            raw = (self.root / relative).read_text(encoding="utf-8")
        except OSError as error:
            raise ConfigError("Frozen cutoff text cannot be read.") from error
        header, separator, body = raw.partition("\n---\n")
        if not separator:
            raise ConfigError("Frozen cutoff text is invalid.")
        fields = dict(line.split(": ", 1) for line in header.splitlines() if ": " in line)
        status = fields.get("reconstruction_status")
        if fields.get("key") != key or _time(fields.get("cutoff")) != self.cutoff:
            raise ConfigError("Frozen cutoff text does not match the case.")
        if status not in {"reconstructed", "created_text_only", "unverifiable", "inaccessible"}:
            raise ConfigError("Frozen cutoff text reconstruction status is invalid.")
        if status in {"unverifiable", "inaccessible"} and body.strip():
            raise ConfigError("Unavailable frozen cutoff text must be empty.")
        state = self._read(f"sources/jira_{key}_state_at_cutoff.json")
        if not isinstance(state, dict) or state.get("key") != key:
            raise ConfigError("Frozen Jira cutoff state does not match its key.")
        if _time(state.get("cutoff")) != self.cutoff:
            raise ConfigError("Frozen Jira cutoff state has the wrong cutoff.")
        states = state.get("fields")
        category = state.get("status_category")
        if not isinstance(states, dict) or not isinstance(category, dict):
            raise ConfigError("Frozen Jira cutoff state is incomplete.")
        if category.get("reconstruction") != "unavailable" or category.get("value") is not None:
            raise ConfigError("Frozen status category must be unavailable.")
        for name in ("status", "priority", "assignee", "resolution"):
            entry = states.get(name)
            if not isinstance(entry, dict) or entry.get("reconstruction") not in {
                "reconstructed",
                "unverifiable",
                "unavailable",
            }:
                raise ConfigError("Frozen Jira cutoff field status is invalid.")
            if (
                state.get("changelog_complete") is False
                and entry["reconstruction"] == "reconstructed"
            ):
                raise ConfigError("Frozen Jira cutoff state has an incomplete changelog.")
            if entry["reconstruction"] != "reconstructed" and (
                entry.get("value") is not None or entry.get("value_id") is not None
            ):
                raise ConfigError("Unavailable frozen Jira state must not contain a value.")
            changes = entry.get("changes_up_to_cutoff")
            if not isinstance(changes, list) or any(
                not isinstance(change, dict) or _time(change.get("at")) > self.cutoff
                for change in changes
            ):
                raise ConfigError("Frozen Jira transitions are invalid or after the cutoff.")
        text = body.rstrip("\n") if status in {"reconstructed", "created_text_only"} else None
        return {
            "key": key,
            "cutoff": self.cutoff.isoformat(),
            "text": text,
            "text_status": status,
            "text_note": fields.get("reconstruction_note", ""),
            "state": state,
            # Provenance (frozen fix B3b): `text_source` is the header's `source:` line (None if
            # absent or empty), and `text_sha256` the SHA-256 of `text` as stored here. The hash
            # is a fingerprint of what was read, computed by CodeAtlas; it is not checked
            # against an independently recorded hash.
            "text_source": fields.get("source") or None,
            "text_sha256": None if text is None else hashlib.sha256(text.encode()).hexdigest(),
        }

    def fetch_cutoff_history(
        self, key: str, snapshot: dict[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """The requirement text history up to the cutoff, as an issue and a changelog.

        Only summary and description are rebuilt, from the frozen issue: an archived issue is
        replayed forward from its created text, a cached REST issue is rolled back from its
        fetched text with the old values of later edits. The text at the cutoff must equal
        `jira_<KEY>_at_cutoff.txt`. Status, priority, assignee, labels and every other field
        are left out: their values as fetched are not their values at the cutoff. Raises
        `FrozenHistoryUnavailable` with the reason when the history cannot be rebuilt.
        """
        if snapshot.get("text_status") != "reconstructed":
            raise FrozenHistoryUnavailable(
                f"cutoff text is {snapshot.get('text_status')}"
                + (f" ({snapshot['text_note']})" if snapshot.get("text_note") else "")
            )
        relative = f"sources/jira_{key}.json"
        if relative not in self.listed:
            raise FrozenHistoryUnavailable("no frozen issue history")
        issue = _json(self.root / relative)
        fields = issue.get("fields") if isinstance(issue, dict) else None
        changelog = issue.get("changelog") if isinstance(issue, dict) else None
        histories = changelog.get("histories") if isinstance(changelog, dict) else None
        if (
            not isinstance(issue, dict)
            or issue.get("key") != key
            or not isinstance(fields, dict)
            or not isinstance(fields.get("created"), str)
            or not isinstance(histories, list)
            or not all(
                isinstance(h, dict)
                and isinstance(h.get("created"), str)
                and isinstance(h.get("items"), list)
                for h in histories
            )
        ):
            raise FrozenHistoryUnavailable("frozen issue history is incomplete")
        source = issue.get("source")
        if source not in _HISTORY_SOURCES:
            raise FrozenHistoryUnavailable(f"unknown frozen history source {source!r}")
        state = snapshot.get("state")
        if not isinstance(state, dict) or state.get("source") != source:
            raise FrozenHistoryUnavailable("frozen issue and cutoff state name different sources")
        # A malformed timestamp in the frozen issue stops the whole case (ConfigError from
        # `_time`), as for every other frozen file: a corrupt frozen source is never evaluated.
        if _time(fields["created"]) > self.cutoff:
            raise FrozenHistoryUnavailable("issue created after the cutoff")
        text = {name: fields.get(name) or "" for name in _TEXT_FIELDS}
        if not all(isinstance(value, str) for value in text.values()):
            raise FrozenHistoryUnavailable("frozen issue text is not plain text")
        ordered = sorted(
            enumerate(histories), key=lambda pair: (_time(pair[1]["created"]), pair[0])
        )
        edits = [
            (index, history, item)
            for index, history in ordered
            for item in history["items"]
            if isinstance(item, dict) and item.get("field") in _TEXT_FIELDS
        ]
        before = [edit for edit in edits if _time(edit[1]["created"]) <= self.cutoff]
        archived = source == "apache_mail_archive"
        if archived:
            # The created text, then each archived edit, up to the cutoff. The email carries the
            # new value only, so the old value stays None (unknown) and is never filled in from
            # the text before it.
            entries = []
            for index, history, item in before:
                field = item["field"]
                if not isinstance(item.get("toString"), str):
                    raise FrozenHistoryUnavailable(f"archived {field} edit has no new text")
                entries.append(_entry(index, history, field, None, item["toString"], archived=True))
                text[field] = item["toString"]
        else:
            # Undo every edit after the cutoff, newest first, with its recorded old value.
            for _, history, item in reversed(edits):
                if _time(history["created"]) <= self.cutoff:
                    break
                if not isinstance(item.get("fromString"), str):
                    raise FrozenHistoryUnavailable(
                        f"{item['field']} edit at {history['created']} has no old text"
                    )
                text[item["field"]] = item["fromString"]
            entries = [
                _entry(
                    index,
                    history,
                    item["field"],
                    item.get("fromString"),
                    item.get("toString"),
                    archived=False,
                )
                for index, history, item in before
            ]
        recorded = (snapshot.get("text") or "").rstrip()
        if recorded not in _cutoff_texts(text["summary"], text["description"]):
            raise FrozenHistoryUnavailable(
                "rebuilt text at the cutoff does not match the frozen cutoff text"
            )
        bounded = {
            "key": key,
            "source": source,  # provenance for the frozen6 completeness gate
            "fields": {"created": fields["created"], **text},
        }
        return bounded, entries

    def group_members(self, group: str) -> set[str]:
        if not re.fullmatch(r"[\w.-]+", group):
            raise ConfigError("Frozen case has an invalid group name.")
        relative = f"sources/groups/{group}.json"
        if relative not in self.listed:
            raise CollectionError(
                "jira", status=403, retryable=False, detail="membership unavailable"
            )
        members = self._read(relative)
        if not isinstance(members, list) or not all(isinstance(item, str) for item in members):
            raise ConfigError("Frozen group membership is invalid.")
        return set(members)


class FrozenGitHub:
    def __init__(
        self,
        repo: str,
        number: int,
        pr: dict[str, Any],
        commits: list[dict[str, Any]],
        reviews: list[dict[str, Any]],
    ):
        self.repo, self.number, self.pr = repo, number, pr
        self._commits, self._reviews = commits, reviews

    def _check(self, repo: str, number: int) -> None:
        if (repo, number) != (self.repo, self.number):
            raise ConfigError("Frozen case does not match the requested pull request.")

    def pull_request(self, repo: str, number: int) -> dict[str, Any]:
        self._check(repo, number)
        return deepcopy(self.pr)

    def commits(self, repo: str, number: int) -> list[dict[str, Any]]:
        self._check(repo, number)
        return deepcopy(self._commits)

    def reviews(self, repo: str, number: int) -> list[dict[str, Any]]:
        self._check(repo, number)
        return deepcopy(self._reviews)


def _verified_squash(
    merge: object, metadata: dict[str, Any], history: dict[str, Any], git: LocalRepo
) -> bool:
    """Explicit squash contract: PR closing identity plus exact reconstructed merged content.

    A one-parent commit is never treated as an ordinary merge. Rebase sequences and
    conflicted/re-edited squash results are unsupported. Compare every index entry
    against the recorded merge tree, including path, blob/gitlink id and mode.
    """
    if not isinstance(merge, pygit2.Commit) or len(merge.parent_ids) != 1:
        return False
    if str(merge.parent_ids[0]) != history["base_at_merge"]:
        return False
    number = metadata.get("pr_number")
    if not isinstance(number, int) or not re.search(
        rf"(?m)^Closes #{number} from [A-Za-z0-9_.-]+/[^\s]+[ \t]*$", merge.message
    ):
        return False
    try:
        base = git._repo[pygit2.Oid(hex=history["base_at_merge"])]
        head = git._repo[pygit2.Oid(hex=history["head_at_merge"])]
        ancestor = git._repo[pygit2.Oid(hex=history["merge_base_sha"])]
        if not all(isinstance(c, pygit2.Commit) for c in (base, head, ancestor)):
            return False
        index = git._repo.merge_trees(ancestor.tree, base.tree, head.tree)
        if index.conflicts is not None:
            return False
        expected = {(e.path, str(e.id), e.mode) for e in index}
        actual: set[tuple[str, str, int]] = set()
        stack = [("", merge.tree)]
        while stack:
            prefix, tree = stack.pop()
            for entry in tree:
                if not isinstance(entry.name, str):
                    return False
                path = prefix + entry.name
                if entry.type_str == "tree":
                    child = git._repo[entry.id]
                    if not isinstance(child, pygit2.Tree):
                        return False
                    stack.append((path + "/", child))
                else:
                    actual.add((path, str(entry.id), int(entry.filemode)))
        return expected == actual
    except (KeyError, ValueError, pygit2.GitError):
        return False


def _corroborated_body_keys(
    body: object,
    metadata: dict[str, Any],
    history: dict[str, Any],
    git: LocalRepo,
    policy: Policy,
    notes: list[str],
) -> list[str]:
    """Keys in the frozen PR body that the merge commit message also contains, sorted.

    The merge commit is read from the local repository and must sit on the base branch at the
    merge (first parent `base_at_merge`, second parent `head_at_merge`). Exactly two
    parents are required; squash/rebase corroboration is not supported. Without a recorded
    merge commit no body key counts.
    """
    merge_sha = metadata.get("merge_commit_sha")
    if not isinstance(body, str) or not body or not isinstance(merge_sha, str):
        return []
    try:
        merge = git._repo[pygit2.Oid(hex=merge_sha)]
    except (KeyError, ValueError, pygit2.GitError) as error:
        raise ConfigError("Frozen merge commit is unavailable in the local repository.") from error
    if not isinstance(merge, pygit2.Commit):
        return []
    ordinary = (
        len(merge.parent_ids) == 2
        and str(merge.parent_ids[0]) == history["base_at_merge"]
        and str(merge.parent_ids[1]) == history["head_at_merge"]
    )
    squash = _verified_squash(merge, metadata, history, git)
    if not ordinary and not squash:
        notes.append(
            "PR-body keys ignored: merge commit does not follow the historical base "
            "and head topology; "
            "no independently corroborated squash relationship"
        )
        return []
    if squash:
        notes.append(
            "PR-body squash corroboration v1: exact base parent, recorded PR closing number, "
            "and conflict-free three-way merge tree equality; no second parent claimed"
        )
    pattern = re.compile(policy.workitem_key_pattern)
    in_body = set(pattern.findall(body))
    keys = sorted(in_body & set(pattern.findall(merge.message)))
    if keys:
        notes.append(
            f"PR-level key(s) {', '.join(keys)} taken from the PR body, corroborated by merge "
            f"commit {merge_sha[:12]}; they link the PR but no commit"
        )
    if in_body - set(keys):
        notes.append(
            f"PR body key(s) {', '.join(sorted(in_body - set(keys)))} ignored: not in the "
            "merge commit message"
        )
    return keys


@dataclass(frozen=True)
class FrozenCase:
    repo: str
    number: int
    cutoff: datetime
    policy: Policy
    identity_map: IdentityMap
    policy_source: str
    identity_map_source: str
    jira: FrozenJira
    github: FrozenGitHub
    git: LocalRepo
    notes: tuple[str, ...] = ()


def load_frozen_case(case_dir: Path, repo_path: Path) -> FrozenCase:
    """Verify a manifest and its historical sources; never contact a network service."""
    root = case_dir.resolve()
    manifest = _json(root / "manifest.json")
    if not isinstance(manifest, dict) or manifest.get("freeze_status") != "complete":
        raise ConfigError("Frozen case manifest is incomplete.")
    files = manifest.get("files")
    mandatory = manifest.get("mandatory_files")
    refs = manifest.get("refs")
    if not isinstance(files, dict) or not isinstance(mandatory, list) or not isinstance(refs, dict):
        raise ConfigError("Frozen case manifest is invalid.")
    required = {
        "case.yaml",
        "sources/pr.json",
        "sources/commits.json",
        "sources/reviews.json",
        "sources/files.json",
        "sources/history.json",
        "sources/jira_links.json",
        "sources/CODEOWNERS_at_base.txt",
        "sources/effective_policy.yaml",
    }
    if not required.issubset(files) or any(
        not isinstance(item, str) or item not in files for item in mandatory
    ):
        raise ConfigError("Frozen case is missing mandatory checksummed evidence.")
    for relative, expected in files.items():
        if not isinstance(relative, str) or not isinstance(expected, str):
            raise ConfigError("Frozen case manifest contains an invalid file entry.")
        path = root / relative
        if not path.resolve().is_relative_to(root) or path.is_symlink() or not path.is_file():
            raise ConfigError("Frozen case contains an invalid evidence path.")
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as error:
            raise ConfigError("Frozen case evidence cannot be read.") from error
        if digest != expected:
            raise ConfigError(f"Frozen case checksum mismatch: {relative}")
    try:
        metadata = yaml.safe_load((root / "case.yaml").read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ConfigError("Frozen case metadata is invalid.") from error
    if not isinstance(metadata, dict):
        raise ConfigError("Frozen case metadata is invalid.")
    repo, number = metadata.get("repo"), metadata.get("pr_number")
    if not isinstance(repo, str) or not _REPO.fullmatch(repo) or not isinstance(number, int):
        raise ConfigError("Frozen case repository or pull request is invalid.")
    cutoff = _time(metadata.get("decision_cutoff_utc"))
    contract_v4 = manifest.get("freeze_tool_version") == "freeze_case.py 4"
    if not contract_v4 and metadata.get("status_categories_at_cutoff") is not True:
        raise ConfigError("Frozen case lacks verified historical status-category evidence.")
    if (
        any(path.startswith("sources/groups/") for path in files)
        and metadata.get("group_membership_at_cutoff") is not True
    ):
        raise ConfigError("Frozen group membership is not verified at the cutoff.")
    history = _json(root / "sources/history.json")
    if not isinstance(history, dict) or history.get("historical_diff_status") != "verified":
        raise ConfigError("Frozen case historical diff is not verified.")
    if history.get("historical_content_status") != "identical":
        raise ConfigError("Frozen case historical content is not verified identical.")
    for name in ("base_at_merge", "head_at_merge", "merge_base_sha"):
        if (
            not isinstance(history.get(name), str)
            or metadata.get(name) != history[name]
            or refs.get(name) != history[name]
        ):
            raise ConfigError("Frozen case historical revisions are inconsistent.")
    if refs.get("policy_sha256") != files["sources/effective_policy.yaml"]:
        raise ConfigError("Frozen case policy hash does not match the manifest.")
    policy, _ = load_policy(root / "sources/effective_policy.yaml")
    identity_path = "sources/identity_map.yaml"
    identity = (
        load_identity_map(root / identity_path)
        if identity_path in files
        else IdentityMap(people=[])
    )
    try:
        git = LocalRepo(repo_path)
    except (OSError, ValueError, pygit2.GitError) as error:
        raise ConfigError("Frozen case local repository is unavailable.") from error
    try:
        if (
            git.merge_base(history["base_at_merge"], history["head_at_merge"])
            != history["merge_base_sha"]
        ):
            raise ConfigError("Frozen case merge base does not match the local repository.")
        deltas = git.diff_files(history["merge_base_sha"], history["head_at_merge"])
    except (KeyError, ValueError, pygit2.GitError) as error:
        raise ConfigError(
            "Frozen case revisions are unavailable in the local repository."
        ) from error
    file_records = _json(root / "sources/files.json")
    if not isinstance(file_records, list) or any(
        not isinstance(f, dict) or not isinstance(f.get("filename"), str) for f in file_records
    ):
        raise ConfigError("Frozen case changed-file list is invalid.")
    if {d.new_path or d.old_path for d in deltas} != {f["filename"] for f in file_records}:
        raise ConfigError("Frozen case changed files do not match the local repository.")
    recorded_owner = (root / "sources/CODEOWNERS_at_base.txt").read_bytes()
    actual_owner = next(
        (
            content
            for path in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
            if (content := git.file_bytes(history["base_at_merge"], path)) is not None
        ),
        None,
    )
    expected_owner = actual_owner if actual_owner is not None else b"NO CODEOWNERS FILE AT BASE\n"
    # Evidence frozen on Windows may carry CRLF line endings; compare line content only.
    if recorded_owner.replace(b"\r\n", b"\n") != expected_owner.replace(b"\r\n", b"\n"):
        raise ConfigError("Frozen CODEOWNERS evidence does not match the base revision.")
    pr = _json(root / "sources/pr.json")
    commits, reviews = _json(root / "sources/commits.json"), _json(root / "sources/reviews.json")
    links = _json(root / "sources/jira_links.json")
    if (
        not isinstance(pr, dict)
        or not isinstance(commits, list)
        or not isinstance(reviews, list)
        or not isinstance(links, dict)
        or not isinstance(links.get("links"), list)
    ):
        raise ConfigError("Frozen GitHub or link evidence is invalid.")
    if any(
        not isinstance(item, dict) or item.get("status") != "verified" for item in links["links"]
    ):
        raise ConfigError("Frozen case has uncertain requirement links.")
    if any(
        not isinstance(review, dict)
        or not isinstance(review.get("submitted_at"), str)
        or _time(review["submitted_at"]) > cutoff
        for review in reviews
    ):
        raise ConfigError("Frozen review evidence is invalid or after the cutoff.")
    for review in reviews:
        if review.get("state") in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            if not isinstance(review.get("user"), dict) or not isinstance(
                review["user"].get("login"), str
            ):
                raise ConfigError("Frozen decision review is missing its actor.")
            # GitHub returns no commit for some historical reviews. The review is kept with
            # its commit unknown (never invented); C5 cannot count it as approval of the head.
            if review.get("commit_id") is not None and not isinstance(review["commit_id"], str):
                raise ConfigError("Frozen decision review has an invalid commit.")
    if not isinstance(pr.get("base"), dict) or not isinstance(pr.get("head"), dict):
        raise ConfigError("Frozen pull request metadata is incomplete.")
    recorded_commits = [commit.get("sha") for commit in commits if isinstance(commit, dict)]
    try:
        walker = git._repo.walk(pygit2.Oid(hex=history["head_at_merge"]))
        walker.hide(pygit2.Oid(hex=history["base_at_merge"]))
        expected_commits = {str(commit.id) for commit in walker}
    except (KeyError, ValueError, pygit2.GitError) as error:
        raise ConfigError("Frozen commit history is unavailable locally.") from error
    if (
        len(recorded_commits) != len(commits)
        or not all(isinstance(sha, str) for sha in recorded_commits)
        or len(set(recorded_commits)) != len(recorded_commits)
        or set(recorded_commits) != expected_commits
        or not expected_commits
    ):
        raise ConfigError("Frozen commit evidence does not match the historical Git history.")
    for commit in commits:
        if not isinstance(commit, dict) or not isinstance(commit.get("sha"), str):
            raise ConfigError("Frozen commit evidence is invalid.")
        details = commit.get("commit")
        if not isinstance(details, dict) or not isinstance(details.get("committer"), dict):
            raise ConfigError("Frozen commit metadata is invalid.")
        date = details["committer"].get("date")
        if not isinstance(date, str) or _time(date) > cutoff:
            raise ConfigError("Frozen commit evidence is invalid or after the cutoff.")
        try:
            head = pygit2.Oid(hex=history["head_at_merge"])
            oid = pygit2.Oid(hex=commit["sha"])
            if oid != head and not git._repo.descendant_of(head, oid):
                raise ConfigError("Frozen commit is not an ancestor of the historical head.")
            actual = git._repo[oid]
            if (
                not isinstance(actual, pygit2.Commit)
                or not isinstance(details.get("message"), str)
                # The GitHub API and the Git object differ in the final newline of a message.
                or details["message"].rstrip("\r\n") != actual.message.rstrip("\r\n")
                or _time(date) != datetime.fromtimestamp(actual.commit_time, UTC)
            ):
                raise ConfigError("Frozen commit metadata does not match the local Git object.")
        except (ValueError, KeyError, pygit2.GitError) as error:
            raise ConfigError("Frozen commit is unavailable in the local repository.") from error
    pr["base"]["sha"], pr["head"]["sha"] = history["base_at_merge"], history["head_at_merge"]
    notes: list[str] = []
    body_keys = _corroborated_body_keys(pr.get("body"), metadata, history, git, policy, notes)
    # The body as fetched may have been edited after the merge, so only keys the historical
    # merge commit also carries are kept. They are PR-level links (no commit), so they never
    # explain a commit for C9.
    pr["title"], pr["body"] = links.get("title_at_merge") or "", "\n".join(body_keys)
    found = find_keys(
        branch=pr["head"].get("ref"),
        pr_title=pr["title"],
        pr_body=pr["body"],
        commits=commits,
        pattern=policy.workitem_key_pattern,
        retrieved_at=cutoff,
    )
    if {item.key for item in found} != {item.get("key") for item in links["links"]}:
        raise ConfigError(
            "Frozen requirement links cannot be reproduced from historical sources. "
            + "; ".join(notes)
        )
    jira = FrozenJira(root, set(files), cutoff, contract_v4=contract_v4)
    for key in {item.key for item in found}:
        if contract_v4:
            jira.fetch_cutoff_snapshot(key)
        else:
            jira.fetch_issue(key)
            jira.fetch_changelog(key)
            jira.fetch_status_categories(key.split("-")[0])
    digest = hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest()
    return FrozenCase(
        repo,
        number,
        cutoff,
        policy,
        identity,
        f"frozen manifest sha256:{digest}",
        f"frozen manifest sha256:{digest}"
        if identity_path in files
        else "identity map not provided",
        jira,
        FrozenGitHub(repo, number, pr, commits, reviews),
        git,
        tuple(notes),
    )
