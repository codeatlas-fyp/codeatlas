"""Long-running worker process for durable background evaluations."""

import io
import logging
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from codeatlas.api.settings import WebSettings
from codeatlas.bundle.store import BundleStore
from codeatlas.db import make_session_factory
from codeatlas.db_models import EvaluationJob
from codeatlas.errors import CollectionError
from codeatlas.jobs.contract import SubmissionContract
from codeatlas.jobs.service import JobService
from codeatlas.jobs.sources import job_sources
from codeatlas.logging import EventLog
from codeatlas.pipeline import CollectRequest, PullRequestTarget, collect_and_evaluate
from codeatlas.schema import EvidenceBundle

LOGGER = logging.getLogger("codeatlas.worker")


def run_worker(settings: WebSettings | None = None, *, once: bool = False) -> None:
    settings = settings or WebSettings()
    settings.validate_runtime()
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    factory = make_session_factory(engine)
    jobs = JobService(factory, lease_seconds=settings.job_lease_seconds)
    try:
        while True:
            # A fresh token per claim fences an earlier execution even when two
            # processes share the same configured worker name.
            lease_token = uuid.uuid4().hex
            job = jobs.claim(lease_token)
            if job is None:
                if once:
                    return
                time.sleep(1)
                continue
            _execute(job, settings, factory, jobs, lease_token)
            if once:
                return
    finally:
        engine.dispose()


def _execute(
    job: EvaluationJob,
    settings: WebSettings,
    factory: Callable[[], Session],
    jobs: JobService,
    lease_token: str,
) -> None:
    stop_heartbeat = threading.Event()

    def heartbeat() -> None:
        interval = max(1, settings.job_lease_seconds // 3)
        while not stop_heartbeat.wait(interval):
            try:
                if not jobs.heartbeat(job.id, lease_token):
                    LOGGER.warning("worker lease lost for evaluation %s", job.id)
                    return
            except Exception:
                LOGGER.warning("could not refresh worker lease for evaluation %s", job.id)

    heartbeat_thread = threading.Thread(target=heartbeat, daemon=True, name=f"heartbeat-{job.id}")
    heartbeat_thread.start()

    def persist_stage(stage: str, status: str) -> None:
        jobs.stage(job.id, stage, status, worker_id=lease_token)

    # The run id is derived from the job, not random, so every attempt of the same frozen
    # submission builds the same bundle and a retry cannot publish a second, different case.
    log = EventLog(f"evaluation-{job.id}", stream=io.StringIO(), stage_callback=persist_stage)
    # Records every bundle this attempt saves, so a failure after the bundle was written but
    # before its verdict or the job was published (TECH-008, REP-010) leaves no orphan case.
    store = _AttemptStore(settings.bundle_dir)
    try:
        if not job.submission_contract:
            raise ValueError("legacy job has no frozen submission contract")
        contract = SubmissionContract.model_validate_json(job.submission_contract)
        with job_sources(job, settings, factory, contract) as (jira, sources):
            request = CollectRequest(
                change=None,
                change_label=f"pr:{job.repository}#{job.pr_number}",
                policy=contract.policy,
                policy_source=contract.policy_source,
                require_unchanged_jira=True,
                identity_map=contract.identity_map,
                identity_map_source=contract.identity_map_source,
                run_id=log.run_id,
                collected_at=contract.cutoff,
                notes=[
                    f"explicit source mode: {contract.source_mode}",
                    "Submission cutoff is frozen; live source state may have changed "
                    "before collection.",
                    # e.g. the base branch has moved on since the PR's recorded base.
                    *getattr(sources.git, "notes", []),
                ],
                target=PullRequestTarget(repo=job.repository, number=job.pr_number),
                bm25_only=contract.source_mode == "fixtures",
            )
            bundle_hash, verdict = collect_and_evaluate(
                request,
                jira,
                store,
                log,
                sources,
            )
        jobs.complete(
            job.id,
            bundle_hash,
            verdict.value,
            str(BundleStore(settings.bundle_dir).folder(bundle_hash)),
            lease_token,
        )
    except Exception as error:
        code = _failure_code(error)
        # Persist only a safe classification; provider payloads and stack traces stay private.
        jobs.fail(job.id, code, "Evaluation failed", lease_token)
        LOGGER.warning("evaluation %s failed (%s, %s)", job.id, code, type(error).__name__)
        for saved in store.saved:
            _discard_unpublished(job.id, saved, lease_token, settings, jobs)
    finally:
        stop_heartbeat.set()
        heartbeat_thread.join(timeout=2)


class _AttemptStore(BundleStore):
    """A bundle store that remembers which bundles one evaluation attempt saved."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.saved: list[str] = []

    def save(self, bundle: EvidenceBundle) -> str:
        bundle_hash = super().save(bundle)
        self.saved.append(bundle_hash)
        return bundle_hash


def _discard_unpublished(
    job_id: str, bundle_hash: str, worker_id: str, settings: WebSettings, jobs: JobService
) -> None:
    """Remove a bundle this attempt stored but could not publish (TECH-008).

    Without this, a failure after the bundle was stored left an orphan folder that the case
    list showed as a case with no evaluation. A bundle that an evaluation links to, or that a
    newer attempt holding the job's lease may still publish, is kept (see
    `JobService.discard_unpublished`).
    """
    try:
        jobs.discard_unpublished(job_id, bundle_hash, worker_id, BundleStore(settings.bundle_dir))
    except Exception:
        LOGGER.warning("could not clean up unpublished bundle %s", bundle_hash[:12])


def _failure_code(error: Exception) -> str:
    code = getattr(error, "code", None)
    if isinstance(code, str):
        return code
    if isinstance(error, CollectionError):
        if error.source == "jira" and error.status in {401, 403}:
            return "jira_auth"
        if error.source == "github" and error.status in {401, 403}:
            return "github_auth"
        if error.status == 409:
            return "sha_mismatch"
    return "evaluation_failed"


def main() -> None:
    run_worker()


if __name__ == "__main__":
    main()
