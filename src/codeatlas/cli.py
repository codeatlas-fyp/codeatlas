"""`codeatlas` command line (spec §7.7 as decided in the step-8 spec).

Exit codes (spec §5): 0 PASS, 1 FAIL, 2 REVIEW or UNKNOWN, 3 collection error, 4 invalid
evidence or config, 5 replay mismatch.
"""

import json
import uuid
from pathlib import Path
from typing import Annotated

import typer

from codeatlas import __version__
from codeatlas.analyze.criteria import EXTRACTOR_VERSION as CRITERIA_EXTRACTOR
from codeatlas.analyze.criteria import EXTRACTOR_VERSIONS as CRITERIA_EXTRACTORS
from codeatlas.bundle.replay import replay as replay_bundle
from codeatlas.bundle.store import BundleStore, bundle_folder, load_bundle, load_verdict
from codeatlas.collect.frozen import load_frozen_case
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.collect.github import FixtureSource, client_from_env
from codeatlas.collect.jira.client import JiraClient
from codeatlas.collect.jira.recorder import FixtureJiraSource
from codeatlas.config import Settings, load_change, load_identity_map, load_policy
from codeatlas.errors import CodeAtlasError, ConfigError
from codeatlas.evaluate.rules.c9_evidence_aware import SELECTABLE_VERSIONS as C9_RULE_VERSIONS
from codeatlas.logging import EventLog
from codeatlas.pipeline import (
    ChangeSources,
    CollectRequest,
    GitHubSource,
    JiraSource,
    PullRequestTarget,
    collect_and_evaluate,
    evaluate_bundle,
    now_utc,
)
from codeatlas.schema import Verdict

EXIT_CODES = {"PASS": 0, "FAIL": 1, "REVIEW": 2, "UNKNOWN": 2}

app = typer.Typer(help="CodeAtlas: evaluate a change against the requirement it implements.")


@app.callback()
def main() -> None:
    """CodeAtlas command-line interface."""


def _fail(log: EventLog, error: CodeAtlasError) -> typer.Exit:
    log.event("error", level="ERROR", error=type(error).__name__, message=str(error))
    typer.echo(f"error ({type(error).__name__}): {error}", err=True)
    return typer.Exit(error.exit_code)


def _print_verdict(bundle_hash: str, verdict: Verdict) -> None:
    typer.echo(f"bundle  {bundle_hash}")
    typer.echo(f"verdict {verdict.value}  (verdict_hash {verdict.verdict_hash})")
    for result in verdict.results:
        typer.echo(f"  {result.case}  {result.outcome:<22} {result.severity:<6} {result.message}")


def _change_sources(
    repo_path: Path | None, github_fixtures: Path | None
) -> tuple[GitHubSource, LocalRepo]:
    """GitHub (live, or recorded responses) and the local clone for a pull-request run."""
    if repo_path is None:
        raise ConfigError("--repo-path (a local clone of the evaluated repository) is required")
    try:
        git = LocalRepo(repo_path)
    except Exception as error:  # pygit2 raises its own error types for a missing repo
        raise ConfigError(f"{repo_path} is not a git repository: {error}") from error
    github: GitHubSource = (
        FixtureSource(root=github_fixtures) if github_fixtures is not None else client_from_env()
    )
    return github, git


@app.command()
def collect(
    change: Annotated[
        Path | None, typer.Option(help="Change file standing in for GitHub/git evidence.")
    ] = None,
    repo: Annotated[
        str | None, typer.Option(help="Evaluated repository, owner/name (with --pr).")
    ] = None,
    pr: Annotated[int | None, typer.Option(help="Pull request number to evaluate.")] = None,
    repo_path: Annotated[
        Path | None, typer.Option(help="Local clone of --repo (diffs, CODEOWNERS, ADRs).")
    ] = None,
    github_fixtures: Annotated[
        Path | None, typer.Option(help="Read recorded GitHub responses instead of live GitHub.")
    ] = None,
    bm25_only: Annotated[
        bool, typer.Option(help="Rank criteria with BM25 only (no embedding model).")
    ] = False,
    embedding_cache: Annotated[
        Path | None,
        typer.Option(help="Folder that keeps embedding vectors between runs (default: none)."),
    ] = None,
    policy: Annotated[Path | None, typer.Option(help="Policy YAML (default: built-in).")] = None,
    identity_map: Annotated[Path | None, typer.Option(help="Identity map YAML.")] = None,
    fixtures: Annotated[
        Path | None, typer.Option(help="Read recorded Jira responses instead of live Jira.")
    ] = None,
    store: Annotated[Path | None, typer.Option(help="Bundle store folder.")] = None,
) -> None:
    """Collect evidence for a pull request (or a change file), evaluate it and store the result.

    Pull request: --repo owner/name --pr N --repo-path ./clone. Change file: --change file.json.
    """
    settings = Settings()
    log = EventLog(uuid.uuid4().hex, level=settings.log_level)
    try:
        by_pr = repo is not None or pr is not None
        if by_pr == (change is not None):
            raise ConfigError("give either --change, or --repo with --pr (not both)")
        if by_pr and (repo is None or pr is None):
            raise ConfigError("--repo and --pr must be given together")
        loaded_policy, notes = load_policy(policy)
        sources: ChangeSources | None = None
        target: PullRequestTarget | None = None
        if repo is not None and pr is not None:
            target = PullRequestTarget(repo=repo, number=pr)
            github, git = _change_sources(repo_path, github_fixtures)
            sources = ChangeSources(github=github, git=git)
        request = CollectRequest(
            change=load_change(change) if change is not None else None,
            change_label=change.name if change is not None else f"pr:{repo}#{pr}",
            policy=loaded_policy,
            policy_source="caller-supplied local policy" if policy else "built-in default",
            identity_map=load_identity_map(identity_map),
            run_id=log.run_id,
            collected_at=now_utc(),
            notes=notes,
            embedding_cache_dir=embedding_cache,
            target=target,
            embedding_model=settings.embedding_model,
            bm25_only=bm25_only,
        )
        source: JiraSource
        if fixtures is not None:
            source = FixtureJiraSource(fixtures)
        else:
            base_url, email, token = settings.jira()
            source = JiraClient(base_url, email, token, max_retries=settings.jira_max_retries)
        bundle_hash, verdict = collect_and_evaluate(
            request, source, BundleStore(store or settings.bundle_dir), log, sources
        )
    except CodeAtlasError as error:
        raise _fail(log, error) from error
    _print_verdict(bundle_hash, verdict)
    raise typer.Exit(EXIT_CODES[verdict.value])


@app.command("collect-frozen")
def collect_frozen(
    case: Annotated[Path, typer.Option(help="Directory containing the checksummed frozen case.")],
    repo_path: Annotated[
        Path, typer.Option(help="Offline local Git repository with pinned commits.")
    ],
    store: Annotated[Path, typer.Option(help="Output bundle store.")],
    frozen_history: Annotated[
        bool,
        typer.Option(
            "--frozen-history",
            help="Rebuild each key's text history and decide C1/C6 per key (frozen6, TECH-006). "
            "Off: the frozen4 bundle and verdict, unchanged.",
        ),
    ] = False,
    # Experimental, hidden, not for official runs (pending Areej): criteria from cutoff text.
    cutoff_criteria: Annotated[bool, typer.Option(hidden=True)] = False,
    criteria_extractor: Annotated[str, typer.Option(hidden=True)] = CRITERIA_EXTRACTOR,
    # Experimental, hidden, not for official runs (pending Areej): C9@5 marks changes whose
    # evidence is missing as undetermined. The default stays C9@4.
    c9_rule_version: Annotated[str, typer.Option(hidden=True)] = "4",
) -> None:
    """Evaluate verified historical evidence without live Jira or GitHub calls."""
    if criteria_extractor not in CRITERIA_EXTRACTORS:
        known = ", ".join(sorted(CRITERIA_EXTRACTORS))
        raise typer.BadParameter(
            f"unknown criteria extractor {criteria_extractor!r} (known: {known})",
            param_hint="--criteria-extractor",
        )
    if criteria_extractor != CRITERIA_EXTRACTOR and not cutoff_criteria:
        raise typer.BadParameter(
            "--criteria-extractor has no effect without --cutoff-criteria",
            param_hint="--criteria-extractor",
        )
    if c9_rule_version not in C9_RULE_VERSIONS:
        known = ", ".join(C9_RULE_VERSIONS)
        raise typer.BadParameter(
            f"unknown C9 rule version {c9_rule_version!r} (known: {known})",
            param_hint="--c9-rule-version",
        )
    log = EventLog(uuid.uuid4().hex)
    try:
        frozen = load_frozen_case(case, repo_path)
        request = CollectRequest(
            change=None,
            change_label=f"frozen:{case.name}",
            policy=frozen.policy,
            identity_map=frozen.identity_map,
            policy_source=frozen.policy_source,
            identity_map_source=frozen.identity_map_source,
            run_id=log.run_id,
            collected_at=frozen.cutoff,
            notes=[
                "Offline frozen evidence; status and membership depend on recorded sources.",
                *frozen.notes,
            ],
            target=PullRequestTarget(repo=frozen.repo, number=frozen.number),
            bm25_only=True,
            require_unchanged_jira=True,
            frozen_history=frozen_history,
            cutoff_criteria=cutoff_criteria,
            criteria_extractor=criteria_extractor,
            c9_rule_version=c9_rule_version,
            strict_git_evidence=True,
        )
        bundle_hash, verdict = collect_and_evaluate(
            request,
            frozen.jira,
            BundleStore(store),
            log,
            ChangeSources(github=frozen.github, git=frozen.git),
        )
    except CodeAtlasError as error:
        raise _fail(log, error) from error
    _print_verdict(bundle_hash, verdict)
    raise typer.Exit(EXIT_CODES[verdict.value])


@app.command()
def evaluate(
    bundle: Annotated[Path, typer.Option(help="Stored bundle folder or its bundle.json.")],
) -> None:
    """Evaluate a stored bundle offline and store its verdict."""
    log = EventLog(uuid.uuid4().hex)
    folder = bundle_folder(bundle)
    try:
        frozen = load_bundle(folder)
        verdict = evaluate_bundle(frozen, folder.name)
        BundleStore(folder.parent).save_verdict(verdict)
    except CodeAtlasError as error:
        raise _fail(log, error) from error
    _print_verdict(folder.name, verdict)
    raise typer.Exit(EXIT_CODES[verdict.value])


@app.command()
def replay(path: Path) -> None:
    """Recompute a stored verdict and prove it is identical (exit 5 if not)."""
    log = EventLog(uuid.uuid4().hex)
    try:
        result = replay_bundle(path, evaluate_bundle)
    except CodeAtlasError as error:
        raise _fail(log, error) from error
    typer.echo(f"bundle      {result.bundle_hash}")
    typer.echo(f"stored      {result.stored_verdict_hash}")
    typer.echo(f"recomputed  {result.recomputed_verdict_hash}")
    typer.echo("match       yes")


@app.command()
def show(
    path: Path,
    as_json: Annotated[bool, typer.Option("--json", help="Print the stored verdict JSON.")] = False,
) -> None:
    """Print a stored bundle's verdict and case results."""
    log = EventLog(uuid.uuid4().hex)
    folder = bundle_folder(path)
    try:
        load_bundle(folder)
        verdict = load_verdict(folder)
    except CodeAtlasError as error:
        raise _fail(log, error) from error
    if as_json:
        typer.echo(json.dumps(verdict.model_dump(mode="json"), indent=2))
    else:
        _print_verdict(folder.name, verdict)


@app.command()
def version() -> None:
    """Print the CodeAtlas version."""
    typer.echo(__version__)
