"""Pipeline orchestration (spec §5; step-8 spec).

`collect_bundle` runs the online stages and freezes them into an `EvidenceBundle`;
`evaluate_bundle` runs the offline stages (links, rules and verdict) and is also the evaluator
injected into `bundle.replay`.

Two ways to say which change is evaluated:

* a **pull request** (`CollectRequest.target` plus `ChangeSources`): PR metadata, commits and
  reviews come from GitHub; diffs, file contents, CODEOWNERS and ADRs come from a local clone at
  the PR's base and head commits; then governance, code, criteria and semantic analysis run;
* a **change file** (`CollectRequest.change`): the Phase-1 stand-in for GitHub and git. Only the
  Jira stages run, and the bundle says so in `collection_notes`.

Either way the Jira stages are the same, and nothing is stored unless collection completed.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from codeatlas import __version__
from codeatlas.analyze import calls as calls_analysis
from codeatlas.analyze import code as code_analysis
from codeatlas.analyze import criteria as criteria_analysis
from codeatlas.analyze import governance as governance_analysis
from codeatlas.analyze import keys as keys_analysis
from codeatlas.analyze import semantic_run as semantic_run_analysis
from codeatlas.analyze.lifecycle import JiraHistory, LifecycleContext, TextForms, reconstruct
from codeatlas.bundle.hashing import effective_policy_hash, sha256_hex, verdict_hash
from codeatlas.bundle.store import BundleStore, load_bundle
from codeatlas.collect import cutoff_text
from codeatlas.collect.frozen import FrozenHistoryUnavailable
from codeatlas.collect.git.repo import DiffHunk, FileDelta
from codeatlas.collect.jira.adf import adf_to_text, wiki_to_text
from codeatlas.config import ChangeFile
from codeatlas.errors import (
    CollectionError,
    ConfigError,
    EvidenceValidationError,
    GitEvidenceIncomplete,
    HistoricalCutoffUnavailable,
)
from codeatlas.evaluate.links import bundle_links
from codeatlas.evaluate.rules import default_rules, has_frozen_history, ruleset_version
from codeatlas.evaluate.rules.base import NOTE_APPROVERS_UNKNOWN, Rule
from codeatlas.evaluate.rules.c9_versions import SELECTABLE_VERSIONS as C9_RULE_VERSIONS
from codeatlas.evaluate.verdict import decide, run_rules
from codeatlas.logging import EventLog
from codeatlas.schema import (
    ChangedEntity,
    ChangedFile,
    ChangeEvent,
    ChangeRef,
    CodeEdge,
    CodeEntity,
    Commit,
    Criterion,
    EvidenceBundle,
    GovernanceChange,
    GovernanceSnapshot,
    IdentityMap,
    LifecycleFacts,
    Policy,
    RequirementVersion,
    ResolvedPerson,
    Review,
    SemanticCandidate,
    SemanticRunSummary,
    TraceLink,
    Verdict,
    WorkItemRef,
    WorkItemSource,
)

# Change-file mode: every stage after Jira is missing, and the bundle must say so.
NOTE_NOT_COLLECTED = "governance, reviews, code and semantic evidence not collected (steps 9-13)"
TEXT_FORMS = TextForms(current=adf_to_text, history=wiki_to_text)

CODEOWNERS_PATHS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
ADR_FOLDER = "docs/adr"
POLICY_PATH = ".codeatlas/policy.yaml"
REVIEW_STATES = frozenset({"APPROVED", "CHANGES_REQUESTED", "COMMENTED", "DISMISSED"})


class JiraSource(WorkItemSource, Protocol):
    def fetch_status_categories(self, project_key: str) -> dict[str, str]: ...


class GitHubSource(Protocol):
    """Read-only GitHub REST calls; `GitHubClient` and the recorded `FixtureSource` satisfy it."""

    def pull_request(self, repo: str, number: int) -> dict[str, Any]: ...
    def commits(self, repo: str, number: int) -> list[dict[str, Any]]: ...
    def reviews(self, repo: str, number: int) -> list[dict[str, Any]]: ...


class GitSource(Protocol):
    """Read-only local-clone access; `collect.git.LocalRepo` satisfies it."""

    def merge_base(self, base_ref: str, head_sha: str) -> str: ...
    def diff_files(self, base_sha: str, head_sha: str) -> list[FileDelta]: ...
    def diff_hunks(
        self, base_sha: str, head_sha: str, *, context_lines: int = 3
    ) -> list[DiffHunk]: ...
    def file_bytes(self, sha: str, path: str) -> bytes | None: ...
    def list_files(self, sha: str, prefix: str = "") -> list[str]: ...


@dataclass(frozen=True)
class PullRequestTarget:
    repo: str  # "owner/name"
    number: int


@dataclass(frozen=True)
class ChangeSources:
    """Where pull-request evidence comes from (GitHub API and a local clone of the repo)."""

    github: GitHubSource
    git: GitSource


@dataclass(frozen=True)
class CollectRequest:
    change: ChangeFile | None  # change-file mode; None when `target` is a pull request
    change_label: str  # where the change came from, e.g. "pr:owner/name#4" or a file name
    policy: Policy
    identity_map: IdentityMap
    run_id: str
    collected_at: datetime
    notes: list[str] = field(default_factory=list)
    # CA-02: folder that keeps embedding vectors between runs, so a repository is embedded
    # once, not on every collect. None: no cache (vectors are computed every time).
    embedding_cache_dir: Path | None = None
    target: PullRequestTarget | None = None
    embedding_model: str | None = None  # ignored since CA-02: models come from model_registry
    bm25_only: bool = False  # skip the embedding model (offline runs and tests)
    # Frozen runs: split the verified cutoff text into criteria (no RequirementVersion is made).
    # Off by default and set by no command: turning it on changes C9 on frozen cases (pending).
    cutoff_criteria: bool = False
    # Splitter for those cutoff criteria; the bundle records the version actually used.
    criteria_extractor: str = criteria_analysis.EXTRACTOR_VERSION
    # C9 version the bundle records: "4" (the default) or "5" (C9@5, undetermined when evidence
    # is missing). Experimental, only through a hidden collect-frozen option (pending Areej).
    c9_rule_version: str = "4"
    policy_source: str | None = None
    require_unchanged_jira: bool = False
    identity_map_source: str | None = None
    # TECH-006: rebuild each key's frozen summary/description history so C1/C6 can be decided per
    # key (frozen6). Off by default: frozen runs without it keep the frozen4 bundles and verdicts.
    frozen_history: bool = False
    # CF2: check before any analysis that the clone holds every git object the analysis reads,
    # and fail (GitEvidenceIncomplete, exit 3) instead of dropping a commit whose diff cannot be
    # read. collect-frozen sets it; the live default stays tolerant (pending Areej, Q6).
    strict_git_evidence: bool = False


def evaluate_bundle(
    bundle: EvidenceBundle,
    bundle_hash: str,
    rules: Iterable[Rule] | None = None,
    links: list[TraceLink] | None = None,
) -> Verdict:
    """Run the rules over a frozen bundle and seal the verdict with its hash.

    Links default to `bundle_links(bundle)`, computed from the bundle alone, so collect and
    replay always see the same links. A rule that raises is a bug: no verdict is produced and the
    error has exit code 4.
    """
    chosen = tuple(
        default_rules(
            legacy_c5="pr_author_login" not in bundle.model_fields_set,
            complete_file_inventory="changed_files" in bundle.model_fields_set,
            semantic_run=bundle.semantic_run is not None,
            evidence_aware_c9=bundle.c9_rule_version == "5",
            attribution_aware_c9=bundle.c9_rule_version == "6",
            advisory_c9=bundle.c9_rule_version == "3",
            labelled_c9=bundle.c9_rule_version == "4",
            frozen_cutoff=bundle.frozen_jira_cutoff is not None,
            frozen_history=has_frozen_history(bundle),
            conservative_frozen_timing=any(
                isinstance(s, dict)
                and isinstance(s.get("history"), dict)
                and s["history"].get("timing_policy") == "notification-upper-bound-v1"
                for s in (bundle.frozen_jira_cutoff or {}).values()
            ),
        )
        if rules is None
        else rules
    )
    try:
        trace = bundle_links(bundle) if links is None else links
        results = run_rules(chosen, bundle, trace)
    except Exception as error:
        raise EvidenceValidationError(f"rule evaluation failed: {error}") from error
    value = decide(results)
    version = ruleset_version(chosen)
    return Verdict(
        value=value,
        results=results,
        ruleset_version=version,
        bundle_hash=bundle_hash,
        verdict_hash=verdict_hash(bundle_hash, version, results, value),
    )


def _members(
    source: JiraSource, group: str | None, ids: list[str], notes: list[str]
) -> frozenset[str] | None:
    """Account ids from the policy plus readable group members; None when nobody is known."""
    members = set(ids)
    group_readable = False
    if group:
        try:
            members |= source.group_members(group)
            group_readable = True
        except CollectionError as error:
            if error.status not in (403, 404):
                raise
            notes.append(f"group {group} not readable (HTTP {error.status})")
    return frozenset(members) if members or group_readable else None


# ---- change resolution ----------------------------------------------------------------------


@dataclass
class _Change:
    """What the rest of the pipeline needs to know about the change under evaluation."""

    ref: ChangeRef
    work_items: list[WorkItemRef]
    commits: list[Commit]
    reviews: list[Review] = field(default_factory=list)
    raw_commits: list[dict[str, Any]] = field(default_factory=list)
    pr_author_login: str | None = None
    collection_notes: list[str] = field(default_factory=list)


def _from_change_file(change: ChangeFile, label: str, at: datetime) -> _Change:
    ref = f"change-file:{label}"
    return _Change(
        ref=ChangeRef(
            repo=change.repo,
            pr_number=change.pr_number,
            base_sha=change.base_sha,
            head_sha=change.head_sha,
            merge_base_sha=change.merge_base_sha,
        ),
        work_items=[
            WorkItemRef(
                evidence_id=f"github:pr:{change.pr_number}:{item.found_in}:{item.key}",
                source="github",
                source_ref=ref,
                retrieved_at=at,
                extractor_version=__version__,
                key=item.key,
                found_in=item.found_in,
                commit_sha=item.commit_sha,
            )
            for item in change.work_items
        ],
        commits=[
            Commit(
                evidence_id=f"git:commit:{c.sha}",
                source="git",
                source_ref=f"{ref}@{c.sha}",
                retrieved_at=at,
                extractor_version=__version__,
                sha=c.sha,
                author_email=c.author_email,
                author_login=c.author_login,
                committed_at=c.committed_at,
                message=c.message,
            )
            for c in change.commits
        ],
    )


def _missing(source: str, what: str) -> CollectionError:
    return CollectionError(source, status=None, retryable=False, detail=what)


def _text(data: Any, *path: str) -> str | None:
    """`data[path[0]][path[1]]...` as a string, or None when any step is missing."""
    for key in path:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data if isinstance(data, str) and data else None


def _timestamp(value: str | None, what: str) -> datetime:
    if value is None:
        raise _missing("github", f"{what} has no timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise _missing("github", f"{what} has an invalid timestamp {value!r}") from error
    if parsed.tzinfo is None:
        raise _missing("github", f"{what} timestamp {value!r} has no timezone")
    return parsed.astimezone(UTC)


def _from_pull_request(
    target: PullRequestTarget, sources: ChangeSources, policy: Policy, at: datetime
) -> _Change:
    """PR metadata, commits and reviews from GitHub; the merge base from the local clone."""
    repo, number = target.repo, target.number
    try:
        pr = sources.github.pull_request(repo, number)
        raw_commits = sources.github.commits(repo, number)
        raw_reviews = sources.github.reviews(repo, number)
    except (OSError, TypeError, ValueError) as error:  # recorded responses missing or malformed
        raise _missing("github", f"PR {repo}#{number}: {error}") from error
    base_sha = _text(pr, "base", "sha")
    head_sha = _text(pr, "head", "sha")
    if base_sha is None or head_sha is None:
        raise _missing("github", f"PR {repo}#{number} has no base or head commit SHA")
    try:
        merge_base_sha = sources.git.merge_base(base_sha, head_sha)
    except (KeyError, ValueError) as error:
        raise _missing(
            "git",
            f"commits {base_sha[:12]}/{head_sha[:12]} of PR #{number} are not in the local "
            "clone; run `git fetch origin` in the repo path",
        ) from error

    url = f"https://github.com/{repo}"
    commits: list[Commit] = []
    for raw in raw_commits:
        sha = raw.get("sha")
        if not isinstance(sha, str) or not sha:
            raise _missing("github", f"a commit of PR #{number} has no SHA")
        commits.append(
            Commit(
                evidence_id=f"git:commit:{sha}",
                source="github",
                source_ref=f"{url}/commit/{sha}",
                retrieved_at=at,
                extractor_version=__version__,
                sha=sha,
                author_email=_text(raw, "commit", "author", "email") or "",
                author_login=_text(raw, "author", "login"),
                committed_at=_timestamp(
                    _text(raw, "commit", "committer", "date")
                    or _text(raw, "commit", "author", "date"),
                    f"commit {sha[:12]}",
                ),
                message=_text(raw, "commit", "message") or "",
            )
        )

    reviews: list[Review] = []
    excluded_future_reviews = False
    for raw in raw_reviews:
        state = raw.get("state")
        login = _text(raw, "user", "login")
        commit_id = raw.get("commit_id")
        if state not in REVIEW_STATES or login is None:
            continue  # PENDING (unsubmitted) reviews and deleted users carry no decision
        if commit_id is not None and not isinstance(commit_id, str):
            continue  # a review without a commit is kept (commit unknown); a malformed one is not
        review_id = raw.get("id")
        submitted_at = _timestamp(_text(raw, "submitted_at"), f"review {review_id}")
        if submitted_at > at:
            excluded_future_reviews = True
            continue
        reviews.append(
            Review(
                evidence_id=f"github:review:{number}:{review_id}",
                source="github",
                source_ref=f"{url}/pull/{number}#pullrequestreview-{review_id}",
                retrieved_at=at,
                extractor_version=__version__,
                reviewer_login=login,
                state=state,
                commit_id=commit_id,
                submitted_at=submitted_at,
            )
        )

    work_items = keys_analysis.find_keys(
        branch=_text(pr, "head", "ref") or "",
        pr_title=_text(pr, "title") or "",
        pr_body=_text(pr, "body") or "",
        commits=raw_commits,
        pattern=policy.workitem_key_pattern,
        retrieved_at=at,
    )
    return _Change(
        ref=ChangeRef(
            repo=repo,
            pr_number=number,
            base_sha=base_sha,
            head_sha=head_sha,
            merge_base_sha=merge_base_sha,
        ),
        work_items=work_items,
        commits=commits,
        reviews=reviews,
        raw_commits=raw_commits,
        pr_author_login=_text(pr, "user", "login"),
        collection_notes=(
            ["Reviews submitted after the evaluation cutoff were excluded."]
            if excluded_future_reviews
            else []
        )
        + (
            [
                f"{unknown} review(s) have no recorded commit; "
                "they never count as approval of the head"
            ]
            if (unknown := sum(review.commit_id is None for review in reviews))
            else []
        ),
    )


# ---- analysis stages (pull-request mode) ----------------------------------------------------


def _decode(data: bytes | None) -> str | None:
    return None if data is None else data.decode("utf-8", errors="replace")


def _governance(
    change: ChangeRef,
    hunks: list[DiffHunk],
    git: GitSource,
    policy: Policy,
    at: datetime,
    file_deltas: list[FileDelta] | None = None,
) -> tuple[GovernanceSnapshot, list[GovernanceChange], list[str]]:
    """CODEOWNERS, ADRs and the policy file at the base commit; governance files in the diff."""
    notes: list[str] = []
    codeowners_path: str | None = None
    codeowners_text: str | None = None
    for path in CODEOWNERS_PATHS:
        codeowners_text = _decode(git.file_bytes(change.base_sha, path))
        if codeowners_text is not None:
            codeowners_path = path
            break
    if codeowners_text is None:
        notes.append(f"no CODEOWNERS at base {change.base_sha[:12]}")

    adr_files: dict[str, str] = {}
    for path in git.list_files(change.base_sha, ADR_FOLDER):
        text = _decode(git.file_bytes(change.base_sha, path))
        if text is not None and path.endswith(".md"):
            adr_files[path] = text

    policy_bytes = git.file_bytes(change.base_sha, POLICY_PATH)
    policy_blob_sha = None if policy_bytes is None else sha256_hex(policy_bytes)

    snapshot = governance_analysis.build_snapshot(
        base_sha=change.base_sha,
        codeowners_text=codeowners_text,
        adr_files=adr_files,
        policy_blob_sha=policy_blob_sha,
        retrieved_at=at,
        codeowners_path=codeowners_path,
    )
    changed_files: list[tuple[str, str]] = []
    if file_deltas is not None:
        for delta in file_deltas:
            for maybe_path in (delta.old_path, delta.new_path):
                if maybe_path is not None:
                    changed_files.append((maybe_path, delta.change_type))
    else:
        changed_files = [(h.file_path, h.change_type) for h in hunks]
    changed_files = sorted(set(changed_files))
    changes = governance_analysis.governance_changes_in_diff(
        changed_files=changed_files, policy=policy, retrieved_at=at
    )
    return snapshot, changes, notes


def _git_preflight(change: _Change, git: GitSource) -> None:
    """Fail before any analysis if the clone lacks a git object the analysis reads (CF2)."""
    check = getattr(git, "check_git_evidence", None)
    if not callable(check):
        raise ConfigError("strict git evidence needs a local clone that can check its objects")
    result = check(
        commits=[c.sha for c in change.commits],
        base_sha=change.ref.base_sha,
        merge_base_sha=change.ref.merge_base_sha,
        head_sha=change.ref.head_sha,
        codeowners_paths=CODEOWNERS_PATHS,
        adr_folder=ADR_FOLDER,
        policy_path=POLICY_PATH,
    )
    if result.missing:
        raise GitEvidenceIncomplete(result.missing)


def _strict_unreadable(sha: str, git: GitSource, error: Exception, *, root_ok: bool) -> None:
    """Strict git evidence: raise for a PR commit whose own diff or file could not be read.

    The commit's objects are checked without reading a blob; a root commit (no first parent to
    diff against) is not missing evidence and returns when `root_ok`.
    """
    check = getattr(git, "check_commit_diff", None)
    if callable(check):
        result = check(sha)
        if result.missing:
            raise GitEvidenceIncomplete(result.missing) from error
        if root_ok and sha in result.root_commits:
            return
    raise GitEvidenceIncomplete(
        [], detail=f"the first-parent diff of PR commit {sha[:12]} could not be read"
    ) from error


def _commits_by_file(
    commits: list[Commit], git: GitSource, *, strict: bool = False
) -> dict[str, list[str]]:
    """File path -> SHAs of the PR commits that touched it (diff against each first parent).

    With `strict`, a commit whose diff cannot be read raises GitEvidenceIncomplete instead of
    being skipped (a root commit is still skipped).
    """
    touched: dict[str, list[str]] = {}
    for commit in sorted(commits, key=lambda c: (c.committed_at, c.sha)):
        try:
            hunks = git.diff_hunks(f"{commit.sha}^", commit.sha)
        except (KeyError, ValueError) as error:
            if strict:
                _strict_unreadable(commit.sha, git, error, root_ok=True)
            continue  # root commit, or a commit missing from the clone
        for path in sorted({h.file_path for h in hunks}):
            touched.setdefault(path, []).append(commit.sha)
    return touched


def _commits_by_entity(
    commits: list[Commit], git: GitSource, *, strict: bool = False
) -> dict[tuple[str, str], list[str]]:
    """(file, entity id) -> SHAs of the PR commits whose own diff changed that entity.

    Each commit is diffed against its first parent with no context lines, and every hunk is
    mapped to the entity it falls in, on the parent side (lines removed) and on the commit
    side (lines added). Before this, every commit that touched a file was attributed to every
    changed function in it, so a keyed commit to one function could "explain" an unkeyed
    change to another function in the same file and hide a C9 finding (TECH-001, CA-21).

    With `strict`, a commit whose diff cannot be read raises GitEvidenceIncomplete instead of
    being skipped (a root commit is still skipped), and so does a file of it whose objects are
    missing.
    """
    touched: dict[tuple[str, str], list[str]] = {}
    parsed: dict[tuple[str, str], tuple[list[CodeEntity], list[str]] | None] = {}

    def entities_at(sha: str, path: str) -> tuple[list[CodeEntity], list[str]] | None:
        if (sha, path) not in parsed:
            source = git.file_bytes(sha, path)
            if source is None:
                parsed[(sha, path)] = None
            else:
                lines = source.decode("utf-8", errors="replace").splitlines()
                parsed[(sha, path)] = (
                    code_analysis.extract_entities(file_path=path, source=source),
                    lines,
                )
        return parsed[(sha, path)]

    for commit in sorted(commits, key=lambda c: (c.committed_at, c.sha)):
        parent = f"{commit.sha}^"
        try:
            hunks = git.diff_hunks(parent, commit.sha, context_lines=0)
        except (KeyError, ValueError) as error:
            if strict:
                _strict_unreadable(commit.sha, git, error, root_ok=True)
            continue  # root commit, or a commit missing from the clone
        hit: set[tuple[str, str]] = set()
        for hunk in hunks:
            if not hunk.file_path.endswith(".py"):
                continue
            sides = []
            if hunk.old_lines > 0 or hunk.change_type == "deleted":
                sides.append((parent, hunk.old_start, hunk.old_lines))
            if hunk.new_lines > 0 and hunk.change_type != "deleted":
                sides.append((commit.sha, hunk.new_start, hunk.new_lines))
            if not sides:  # a pure deletion: map the point where the text was, on the new side
                sides.append((commit.sha, hunk.new_start, 0))
            for sha, start, count in sides:
                try:
                    found = entities_at(sha, hunk.file_path)
                except (KeyError, ValueError) as error:
                    if strict:
                        _strict_unreadable(commit.sha, git, error, root_ok=False)
                    found = None
                if found is None:
                    continue
                file_entities, lines = found
                first = max(start, 1)
                last = first + max(count, 1) - 1
                while first < last and first <= len(lines) and not lines[first - 1].strip():
                    first += 1
                while last > first and last <= len(lines) and not lines[last - 1].strip():
                    last -= 1
                for part in _split_by_entity((first, last), file_entities):
                    for mapped in code_analysis.map_hunks_to_entities(
                        file_path=hunk.file_path,
                        entities=file_entities,
                        hunk_lines=[part],
                        change_type="modified",
                        commit_shas=[],
                        retrieved_at=commit.committed_at,
                    ):
                        if mapped.entity_id is not None:
                            hit.add((hunk.file_path, mapped.entity_id))
        for key in sorted(hit):
            touched.setdefault(key, []).append(commit.sha)
    return touched


def _attribution_notes(changed: list[ChangedEntity], commits: list[Commit]) -> list[str]:
    """Say which changed functions have no commit attributed (TECH-001: unresolved, not guessed)."""
    if not commits:
        return []
    unresolved = sorted(
        {ce.entity_id for ce in changed if ce.entity_id is not None and not ce.commit_shas}
    )
    if not unresolved:
        return []
    shown = ", ".join(unresolved[:5]) + (
        f" (+{len(unresolved) - 5} more)" if len(unresolved) > 5 else ""
    )
    return [
        f"commit attribution unresolved for {len(unresolved)} changed function(s): no PR "
        f"commit's own diff maps to them, so no commit explains them: {shown}"
    ]


def _hunk_range(hunk: DiffHunk, lines: list[str]) -> tuple[int, int]:
    """Lines the hunk covers: base side for a deleted file, head side otherwise.

    Blank lines at either edge are dropped: a new function arrives with the blank lines that
    separate it from its neighbours, and those must not push the hunk outside the function.
    A pure deletion inside a kept file has no head lines, so it maps to the line where the
    removed text used to be.
    """
    if hunk.change_type == "deleted":
        start, count = hunk.old_start, hunk.old_lines
    else:
        start, count = hunk.new_start, hunk.new_lines
    start = max(start, 1)
    end = start + max(count, 1) - 1
    first, last = start, end
    while first < last and first <= len(lines) and not lines[first - 1].strip():
        first += 1
    while last > first and last <= len(lines) and not lines[last - 1].strip():
        last -= 1
    return first, last


def _split_by_entity(span: tuple[int, int], entities: list[CodeEntity]) -> list[tuple[int, int]]:
    """Split a hunk that adds several whole classes or functions into one range per entity.

    A hunk inside one function stays as it is; so does a hunk no entity fits in (it becomes an
    unresolved change, as before).
    """
    first, last = span
    inside = [
        e for e in entities if e.kind != "module" and first <= e.start_line and e.end_line <= last
    ]
    outermost = [
        e
        for e in inside
        if not any(
            o is not e and o.start_line <= e.start_line and e.end_line <= o.end_line for o in inside
        )
    ]
    if len(outermost) < 2:
        return [span]
    return sorted({(e.start_line, e.end_line) for e in outermost})


def _code(
    change: ChangeRef,
    hunks: list[DiffHunk],
    commits: list[Commit],
    git: GitSource,
    at: datetime,
    *,
    strict: bool = False,
) -> tuple[list[CodeEntity], list[ChangedEntity], list[CodeEdge], dict[str, bytes]]:
    """Entities of every Python file at head, the entity each hunk falls in, imports and calls.

    The last item is the text of every file read at head (deleted files, read at the merge
    base, are left out): the semantic corpus is built from it.

    The whole repository is parsed (not just the changed files) so that semantic ranking picks
    the top candidates out of all the code; ranking only the changed files would put every
    changed function in the top five and C9 could never fire.
    """
    by_file: dict[str, list[DiffHunk]] = {}
    for hunk in hunks:
        if hunk.file_path.endswith(".py"):
            by_file.setdefault(hunk.file_path, []).append(hunk)
    touched = _commits_by_file(commits, git, strict=strict)
    touched_entities = _commits_by_entity(commits, git, strict=strict)

    entities: list[CodeEntity] = []
    changed: list[ChangedEntity] = []
    sources: dict[str, bytes] = {}
    deleted_files: set[str] = set()
    for path in sorted(by_file):
        file_hunks = by_file[path]
        deleted = all(h.change_type == "deleted" for h in file_hunks)
        if deleted:
            deleted_files.add(path)
        sha = change.merge_base_sha if deleted else change.head_sha
        source = git.file_bytes(sha, path)
        if source is None:
            continue
        sources[path] = source
        text_lines = source.decode("utf-8", errors="replace").splitlines()
        file_entities = code_analysis.extract_entities(file_path=path, source=source)
        entities += file_entities
        # Only the commits whose own first-parent diff touched this file (CF1): a file that no
        # listed commit touched gets none, never every PR commit, so its unkeyed change stays
        # unexplained instead of borrowing a keyed commit.
        file_shas = touched.get(path, [])
        for change_type in sorted({h.change_type for h in file_hunks}):
            mapped = code_analysis.map_hunks_to_entities(
                file_path=path,
                entities=file_entities,
                hunk_lines=[
                    part
                    for h in file_hunks
                    if h.change_type == change_type
                    for part in _split_by_entity(_hunk_range(h, text_lines), file_entities)
                ],
                change_type=change_type,
                commit_shas=file_shas,
                retrieved_at=at,
            )
            # Attribute each changed function only to the commits that changed that function.
            # When no commit's own diff maps to it (a commit missing from the clone, a function
            # renamed between commits), its attribution is unresolved: it carries no commits,
            # never the file's commits, so a keyed neighbour cannot explain it (TECH-001).
            # Hunks outside any function keep the file's commits (possibly none, see above).
            changed += [
                item.model_copy(
                    update={"commit_shas": list(touched_entities.get((path, item.entity_id), []))}
                )
                if item.entity_id is not None
                else item
                for item in mapped
            ]
    for path in git.list_files(change.head_sha):
        if not path.endswith(".py") or path in sources:
            continue
        source = git.file_bytes(change.head_sha, path)
        if source is None:
            continue
        sources[path] = source
        entities += code_analysis.extract_entities(file_path=path, source=source)
    entities.sort(key=lambda e: (e.file, e.start_line, e.entity_id))
    edges = code_analysis.build_import_graph(entities=entities, file_sources=sources)
    try:
        code_analysis._parser()
    except ImportError as error:
        raise CollectionError(
            "calls", status=None, retryable=False, detail="CALLS parser is unavailable"
        ) from error
    edges += calls_analysis.build_call_graph(entities=entities, file_sources=sources)
    head_sources = {path: text for path, text in sources.items() if path not in deleted_files}
    return entities, changed, edges, head_sources


def _latest_versions(versions: list[RequirementVersion]) -> list[RequirementVersion]:
    """The newest resolved version of each requirement (what the code should implement now)."""
    latest: dict[str, RequirementVersion] = {}
    for version in versions:
        if not version.content_resolved:
            continue
        current = latest.get(version.key)
        if current is None or version.version_no > current.version_no:
            latest[version.key] = version
    return [latest[key] for key in sorted(latest)]


def _criteria(versions: list[RequirementVersion]) -> list[Criterion]:
    out: list[Criterion] = []
    for version in _latest_versions(versions):
        text = "\n\n".join(t for t in (version.description, version.acceptance_criteria) if t)
        out += criteria_analysis.split_criteria(
            requirement_key=version.key, version_no=version.version_no, description=text
        )
    return out


def _cutoff_criteria(
    source: JiraSource,
    snapshots: dict[str, dict[str, Any]] | None,
    notes: list[str],
    extractor_version: str = criteria_analysis.EXTRACTOR_VERSION,
) -> list[Criterion]:
    """Criteria from each key's verified frozen cutoff text, with provenance.

    Reads the snapshots the frozen skip stored; builds no RequirementVersion and no lifecycle.
    A loader that implements `CutoffTextSource` is asked directly; otherwise the stored v4
    snapshot is wrapped. Every key either gets criteria or a note saying why not.
    """
    if not snapshots:
        return []
    read = getattr(source, "cutoff_requirement_text", None)
    records, malformed = [], {}
    for key, snapshot in sorted(snapshots.items()):
        try:  # a malformed snapshot costs its own key's criteria, never the run
            record = read(key) if callable(read) else cutoff_text.from_v4_snapshot(snapshot)
            if record.ticket_key != key:
                raise ValueError(f"snapshot key is {record.ticket_key}")
            records.append(record)
        except ValueError as error:
            malformed[key] = f"malformed snapshot ({error})"
    result = cutoff_text.cutoff_criteria(records, extractor_version=extractor_version)
    for key, reason in sorted((result.skipped | malformed).items()):
        notes.append(f"{key}: no criteria from the cutoff snapshot: {reason}")
    for key, record in sorted(result.used.items()):
        count = sum(1 for c in result.criteria if c.key == key)
        notes.append(
            f"{key}: {count} criteria split from the verified cutoff snapshot (cutoff "
            f"{record.cutoff.isoformat()}, text sha256 {(record.text_sha256 or '')[:12]}); no "
            "requirement version was built and the Jira edit timeline is incomplete; semantic "
            "candidates for them are ranking suggestions, not proof of implementation; ranking "
            "for this key uses the cutoff-text criteria with BM25 only; the earlier note "
            "'semantic ranking unavailable without a historical version identity' concerns "
            "requirement versions, which are not built"
        )
    return result.criteria


def _people(
    commits: list[Commit], reviews: list[Review], identity: IdentityMap
) -> list[ResolvedPerson]:
    """Every commit author and reviewer, resolved to a Jira account id when the map knows them."""
    by_email = {email.lower(): p for p in identity.people for email in p.git_emails}
    by_login = {p.github_login.lower(): p for p in identity.people if p.github_login}
    seen: set[tuple[str | None, str | None]] = set()
    people: list[ResolvedPerson] = []
    pairs = [(c.author_email or None, c.author_login) for c in commits]
    pairs += [(None, r.reviewer_login) for r in reviews]
    for email, login in pairs:
        if (email, login) in seen:
            continue
        seen.add((email, login))
        entry = (by_email.get(email.lower()) if email else None) or (
            by_login.get(login.lower()) if login else None
        )
        people.append(
            ResolvedPerson(
                git_email=email,
                github_login=login,
                jira_account_id=entry.jira_account_id if entry else None,
            )
        )
    return sorted(people, key=lambda p: (p.github_login or "", p.git_email or ""))


# ---- collect --------------------------------------------------------------------------------


def _frozen_text_history(
    source: JiraSource,
    key: str,
    snapshot: dict[str, Any],
    at: datetime,
    request: CollectRequest,
    log: EventLog,
) -> list[ChangeEvent] | None:
    """One key's frozen summary/description edits up to the cutoff, or None; marks the snapshot.

    Only the dated edits are kept, as change events. No requirement version or lifecycle facts
    are stored: status, approvals, labels and the other fields at the cutoff are unknown, and the
    frozen-v4 rule that a frozen run never fabricates a historical RequirementVersion still
    holds. The schema-6 marker records whether the history was rebuilt, from which source,
    whether the frozen changelog says it is complete and whether every old value matched; the
    frozen6 C1/C6 rules decide only from it and the events.
    """
    read_history = getattr(source, "fetch_cutoff_history", None)
    state = snapshot.get("state") or {}
    complete = state.get("changelog_complete") if isinstance(state, dict) else None
    try:
        if not callable(read_history):
            raise FrozenHistoryUnavailable("no frozen history adapter")
        issue, changelog = read_history(key, snapshot)
    except FrozenHistoryUnavailable as error:
        snapshot["history"] = {
            "schema": 6,
            "status": "unavailable",
            "reason": str(error),
            "timing_policy": "notification-upper-bound-v1",
        }
        return None
    context = LifecycleContext(
        policy=request.policy,
        approvers=frozenset(),
        authorities=None,
        new_statuses=frozenset(),
        retrieved_at=at,
        extractor_version=__version__,
    )
    with log.stage("lifecycle"):
        rebuilt = reconstruct(JiraHistory(issue=issue, changelog=changelog), context, TEXT_FORMS)
    snapshot["history"] = {
        "schema": 6,
        "status": "rebuilt",
        "source": issue.get("source"),
        "changelog_complete": complete if isinstance(complete, bool) else None,
        "text_edits": sum(len(entry["items"]) for entry in changelog),
        "timing_policy": "notification-upper-bound-v1",
        "timing_evidence": [
            {
                "event_id": event.evidence_id,
                "observed_notification_time": event.at.isoformat()
                if issue.get("source") == "apache_mail_archive"
                else None,
                "verified_edit_time": event.at.isoformat()
                if issue.get("source") != "apache_mail_archive"
                else None,
                "inferred_interval": None,
                "ordering_confidence": "unknown"
                if issue.get("source") == "apache_mail_archive"
                else "source-recorded-event-time",
                "time_bound": "edit-not-after-notification"
                if issue.get("source") == "apache_mail_archive"
                else "source-recorded-event-time",
            }
            for event in rebuilt.events
        ],
        # Every old value matched the text before it; only then can "no edit" be trusted. An
        # archive email carries no old value, so for the archive the chain is unknown (None).
        "chain_resolved": None
        if issue.get("source") == "apache_mail_archive"
        else all(version.content_resolved for version in rebuilt.versions),
    }
    return rebuilt.events


def collect_bundle(
    request: CollectRequest,
    source: JiraSource,
    log: EventLog,
    sources: ChangeSources | None = None,
) -> EvidenceBundle:
    """Run every collection stage; raises `CollectionError` (exit 3) if a source fails."""
    if request.c9_rule_version not in C9_RULE_VERSIONS:
        raise ConfigError(f"Unknown C9 rule version: {request.c9_rule_version}")
    at = request.collected_at
    notes = list(request.notes)
    with log.stage("resolve_change"):
        if request.target is not None:
            if sources is None:
                raise ConfigError("a pull-request target needs GitHub and git sources")
            change = _from_pull_request(request.target, sources, request.policy, at)
        elif request.change is not None:
            change = _from_change_file(request.change, request.change_label, at)
            notes.append(NOTE_NOT_COLLECTED)
        else:
            raise ConfigError("give either a change file or a pull request to collect")
        notes.extend(change.collection_notes)
    if request.strict_git_evidence and request.target is not None and sources is not None:
        with log.stage("git_preflight"):
            _git_preflight(change, sources.git)

    events: list[ChangeEvent] = []
    versions: list[RequirementVersion] = []
    lifecycle: list[LifecycleFacts] = []
    frozen_cutoff: dict[str, dict[str, Any]] | None = (
        {} if getattr(source, "contract_v4", False) else None
    )
    keys = sorted({item.key for item in change.work_items})
    if request.target is not None and not keys:
        notes.append("no work-item key found in the branch, PR title, PR body or commits")
    with log.stage("collect_requirements"):
        approval = request.policy.approval
        authority = request.policy.priority_authority
        approvers = _members(source, approval.approver_group, approval.approver_account_ids, notes)
        authorities = _members(source, authority.group, authority.account_ids, notes)
        categories: dict[str, dict[str, str]] = {}
        for key in keys:
            if frozen_cutoff is not None:
                read_cutoff = getattr(source, "fetch_cutoff_snapshot", None)
                if not callable(read_cutoff):
                    raise ConfigError("Frozen cutoff adapter is unavailable.")
                snapshot = read_cutoff(key)
                frozen_cutoff[key] = snapshot
                if request.frozen_history:
                    edits = _frozen_text_history(source, key, snapshot, at, request, log)
                    if edits is not None:
                        events += edits
                        notes.append(
                            f"{key}: {len(edits)} summary/description edit(s) up to the cutoff "
                            "read from frozen evidence for C1/C6; no requirement version or "
                            "lifecycle facts are stored"
                        )
                notes.append(
                    f"{key}: cutoff text and state are snapshots; lifecycle history is incomplete"
                    + (
                        f" ({snapshot['history']['reason']})"
                        if snapshot.get("history", {}).get("status") == "unavailable"
                        else ""
                    )
                )
                notes.append(
                    f"{key}: semantic ranking unavailable without a historical version identity"
                )
                continue
            try:
                issue = source.fetch_issue(key)
            except CollectionError as error:
                if error.status != 404:
                    raise
                notes.append(f"work item {key} not found")
                continue
            project = key.split("-")[0]
            if project not in categories:
                categories[project] = source.fetch_status_categories(project)
            if approvers is None:
                notes.append(f"{NOTE_APPROVERS_UNKNOWN}{key}")
            changelog = source.fetch_changelog(key)
            if request.require_unchanged_jira:
                try:
                    updated = _text(issue, "fields", "updated")
                    if updated is None or _timestamp(updated, "Jira issue") > at:
                        raise HistoricalCutoffUnavailable()
                    if any(
                        _timestamp(_text(entry, "created"), "Jira history") > at
                        for entry in changelog
                    ):
                        raise HistoricalCutoffUnavailable()
                except CollectionError as error:
                    if isinstance(error, HistoricalCutoffUnavailable):
                        raise
                    raise HistoricalCutoffUnavailable() from error
            history = JiraHistory(issue=issue, changelog=changelog)
            context = LifecycleContext(
                policy=request.policy,
                approvers=approvers or frozenset(),
                authorities=authorities,
                new_statuses=frozenset(
                    name for name, kind in categories[project].items() if kind == "new"
                ),
                retrieved_at=at,
                extractor_version=__version__,
            )
            with log.stage("lifecycle"):
                result = reconstruct(history, context, TEXT_FORMS)
            events += result.events
            versions += result.versions
            lifecycle.append(result.facts)

    extractor_versions = {"jira": __version__, "lifecycle": __version__}
    governance = GovernanceSnapshot(
        evidence_id=f"git:governance:{change.ref.base_sha}",
        source="git",
        source_ref=f"change-file:{request.change_label}@{change.ref.base_sha}",
        retrieved_at=at,
        extractor_version=__version__,
        base_sha=change.ref.base_sha,
        codeowners_path=None,
        owner_rules=[],
        adrs=[],
        policy_blob_sha=None,
    )
    governance_changes: list[GovernanceChange] = []
    entities: list[CodeEntity] = []
    changed: list[ChangedEntity] = []
    edges: list[CodeEdge] = []
    criteria: list[Criterion] = []
    candidates: list[SemanticCandidate] = []
    model_ids: list[str] = []
    model_file_hashes: dict[str, str] = {}
    semantic_run: SemanticRunSummary | None = None
    changed_files: list[ChangedFile] | None = None
    people: list[ResolvedPerson] = []

    if request.target is not None and sources is not None:
        extractor_versions |= {
            "github": __version__,
            "keys": keys_analysis.EXTRACTOR_VERSION,
            "governance": governance_analysis.EXTRACTOR_VERSION,
            "code": code_analysis.EXTRACTOR_VERSION,
            "calls": calls_analysis.EXTRACTOR_VERSION,
            "criteria": criteria_analysis.EXTRACTOR_VERSION,
            "semantic": semantic_run_analysis.EXTRACTOR_VERSION,
        }
        with log.stage("diff"):
            file_deltas = sources.git.diff_files(change.ref.merge_base_sha, change.ref.head_sha)
            changed_files = [ChangedFile(**vars(delta)) for delta in file_deltas]
            hunks = sources.git.diff_hunks(
                change.ref.merge_base_sha, change.ref.head_sha, context_lines=0
            )
        with log.stage("governance"):
            governance, governance_changes, governance_notes = _governance(
                change.ref, hunks, sources.git, request.policy, at, file_deltas
            )
            notes += governance_notes
        with log.stage("code"):
            entities, changed, edges, head_sources = _code(
                change.ref,
                hunks,
                change.commits,
                sources.git,
                at,
                strict=request.strict_git_evidence,
            )
            notes += _attribution_notes(changed, change.commits)
        with log.stage("criteria"):
            criteria = _criteria(versions)
            if request.cutoff_criteria:
                if request.criteria_extractor not in criteria_analysis.EXTRACTOR_VERSIONS:
                    raise ConfigError(f"Unknown criteria extractor: {request.criteria_extractor}")
                found = _cutoff_criteria(source, frozen_cutoff, notes, request.criteria_extractor)
                if found:  # record the splitter(s) the bundle's criteria really came from
                    used = {request.criteria_extractor}
                    used |= {criteria_analysis.EXTRACTOR_VERSION} if criteria else set()
                    extractor_versions["criteria"] = ",".join(sorted(used))
                criteria += found
            if keys and not criteria:
                notes.append("no acceptance criteria found in the linked requirements")
        with log.stage("semantic"):
            run = semantic_run_analysis.run_semantic(
                criteria=criteria,
                entities=entities,
                file_sources=head_sources,
                pinned_sha=change.ref.head_sha,
                top_k=request.policy.semantic.top_k,
                bm25_only=request.bm25_only,
                cache_root=request.embedding_cache_dir,
            )
            candidates = run.candidates
            model_ids = run.model_ids
            model_file_hashes = run.model_file_hashes
            semantic_run = run.summary if criteria else None
            if semantic_run is not None and any(c.source for c in criteria):
                semantic_run = semantic_run.model_copy(
                    update={
                        "criteria_source": "frozen_cutoff_snapshot"
                        if all(c.source for c in criteria)
                        else "mixed"
                    }
                )
            notes += [
                f"semantic ranker {ranker.name} {ranker.state}: {ranker.reason}"
                for ranker in run.summary.rankers
                if ranker.state != "ok"
            ]
        people = _people(change.commits, change.reviews, request.identity_map)

    with log.stage("freeze"):
        bundle = EvidenceBundle(
            schema_version="0",
            change=change.ref,
            pr_author_login=change.pr_author_login,
            codeatlas_version=__version__,
            collected_at=at,
            run_id=request.run_id,
            extractor_versions=extractor_versions,
            model_ids=model_ids,
            model_file_hashes=model_file_hashes,
            policy=request.policy,
            effective_policy_hash=effective_policy_hash(request.policy),
            policy_source=request.policy_source,
            identity_map=request.identity_map,
            identity_map_source=request.identity_map_source,
            work_items=change.work_items,
            change_events=events,
            versions=versions,
            lifecycle=lifecycle,
            commits=change.commits,
            reviews=change.reviews,
            people=people,
            governance=governance,
            governance_changes=governance_changes,
            entities=entities,
            changed=changed,
            edges=edges,
            criteria=criteria,
            candidates=candidates,
            collection_notes=sorted(set(notes)),
            changed_files=changed_files,
            semantic_run=semantic_run,
            c9_rule_version="4",
            frozen_jira_cutoff=frozen_cutoff,
        )
    if request.c9_rule_version != "4":  # opt-in only; the default bundle is built above
        bundle = bundle.model_copy(update={"c9_rule_version": request.c9_rule_version})
    return bundle


def collect_and_evaluate(
    request: CollectRequest,
    source: JiraSource,
    store: BundleStore,
    log: EventLog,
    sources: ChangeSources | None = None,
) -> tuple[str, Verdict]:
    """Collect, freeze, store, evaluate. Nothing is stored unless collection completed."""
    bundle = collect_bundle(request, source, log, sources)
    with log.stage("store"):
        bundle_hash = store.save(bundle)
        # Saving sorts every list and trims timestamps and scores. Replay judges the saved file,
        # so collect judges it too; the in-memory bundle could give a different verdict.
        frozen = load_bundle(store.folder(bundle_hash))
    with log.stage("evaluate"):
        verdict = evaluate_bundle(frozen, bundle_hash)
    store.save_verdict(verdict)
    return bundle_hash, verdict


def now_utc() -> datetime:
    """Collection time, to the second (the only clock read in a run)."""
    return datetime.now(UTC).replace(microsecond=0)
