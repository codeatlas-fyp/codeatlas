"""Publishing a finished evaluation is consistent and idempotent across retries (TECH-008)."""

from fastapi.testclient import TestClient

from codeatlas.jobs.service import JobService
from codeatlas.jobs.worker import run_worker
from tests.unit.test_application import _app, _configured_project, _settings


def _bundle_folders(settings) -> list[str]:
    root = settings.bundle_dir
    return sorted(p.name for p in root.iterdir()) if root.exists() else []


def _submit(app) -> str:
    _configured_project(app)
    with TestClient(app) as client:
        response = client.post("/api/evaluations", json={"pull_request_number": 1})
        assert response.status_code == 202
        return response.json()["id"]


def test_bundle_is_removed_when_the_job_cannot_be_completed(tmp_path, monkeypatch) -> None:
    settings = _settings(tmp_path)
    app = _app(tmp_path, database_url=settings.database_url)
    job_id = _submit(app)

    def lost_lease(self, *args, **kwargs):
        raise RuntimeError("evaluation job is no longer owned by this worker")

    monkeypatch.setattr(JobService, "complete", lost_lease)
    run_worker(settings, once=True)
    assert _bundle_folders(settings) == []  # no orphan case left behind
    with TestClient(app) as client:
        assert client.get(f"/api/evaluations/{job_id}").json()["bundle_hash"] is None


def test_every_attempt_of_a_job_builds_the_same_bundle(tmp_path, monkeypatch) -> None:
    settings = _settings(tmp_path)
    app = _app(tmp_path, database_url=settings.database_url)
    job_id = _submit(app)
    run_worker(settings, once=True)
    first = _bundle_folders(settings)
    with TestClient(app) as client:
        published = client.get(f"/api/evaluations/{job_id}").json()["bundle_hash"]
    assert first == [published]

    # A second execution of the same job (as after a lease expiry) stores the same content.
    with app.state.session_factory() as session, session.begin():
        from codeatlas.db_models import EvaluationJob

        job = session.get(EvaluationJob, job_id)
        job.status = "queued"
        job.stage = "queued"
    monkeypatch.setattr(JobService, "complete", lambda self, *a, **k: None)
    run_worker(settings, once=True)
    assert _bundle_folders(settings) == [published]


def test_completing_twice_with_the_same_bundle_is_harmless(tmp_path) -> None:
    settings = _settings(tmp_path)
    app = _app(tmp_path, database_url=settings.database_url)
    job_id = _submit(app)
    run_worker(settings, once=True)
    jobs: JobService = app.state.jobs
    published = jobs.get(job_id)["bundle_hash"]
    jobs.complete(job_id, published, "PASS", "ignored", "another-worker")  # no error
    assert jobs.bundle_is_published(published)


def test_failed_verdict_write_leaves_no_corrupt_case_and_retry_publishes_one(
    tmp_path, monkeypatch
) -> None:
    """REP-010: the bundle is written, then writing its verdict fails.

    Before, bundle.json stayed without verdict.json: the case list showed a corrupt case and
    its detail was not found. Now the attempt's bundle is removed, the catalog and the job
    agree that nothing was published, and a retry publishes exactly one case.
    """
    from codeatlas.bundle.store import BundleStore

    settings = _settings(tmp_path)
    app = _app(tmp_path, database_url=settings.database_url)
    job_id = _submit(app)

    real_save_verdict = BundleStore.save_verdict

    def disk_full(self, verdict):
        raise OSError("no space left on device")

    monkeypatch.setattr(BundleStore, "save_verdict", disk_full)
    run_worker(settings, once=True)
    assert _bundle_folders(settings) == []
    with TestClient(app) as client:
        status = client.get(f"/api/evaluations/{job_id}").json()
        assert status["status"] == "failed" and status["bundle_hash"] is None
        cases = client.get("/api/cases").json()
        assert all(case.get("verdict") is not None for case in cases)  # none corrupt

    # Retry the same job once storage works again: one authoritative, replayable case.
    monkeypatch.setattr(BundleStore, "save_verdict", real_save_verdict)
    with app.state.session_factory() as session, session.begin():
        from codeatlas.db_models import EvaluationJob

        job = session.get(EvaluationJob, job_id)
        job.status = "queued"
        job.stage = "queued"
    run_worker(settings, once=True)
    with TestClient(app) as client:
        status = client.get(f"/api/evaluations/{job_id}").json()
        assert status["status"] == "succeeded"
        assert _bundle_folders(settings) == [status["bundle_hash"]]
        replay = client.get(f"/api/evaluations/{job_id}/replay").json()
        assert replay["match"] is True


def test_stale_attempt_keeps_the_bundle_a_newer_attempt_may_publish(tmp_path, monkeypatch) -> None:
    """Attempts of one job build the same bundle folder. A stale worker that lost its lease must
    not delete it while the worker now holding the lease has stored it and not yet published."""
    from datetime import UTC, datetime, timedelta

    from codeatlas.db_models import EvaluationJob

    settings = _settings(tmp_path)
    app = _app(tmp_path, database_url=settings.database_url)
    job_id = _submit(app)

    def newer_attempt_takes_over(self, job_id, bundle_hash, verdict, path, worker_id):
        # While this (stale) attempt finishes, another worker claimed the job and stored the
        # same bundle. This attempt's completion is then refused.
        with app.state.session_factory() as session, session.begin():
            job = session.get(EvaluationJob, job_id)
            job.lease_owner = "newer-worker"
            job.lease_expires_at = datetime.now(UTC) + timedelta(minutes=5)
        raise RuntimeError("evaluation job is no longer owned by this worker")

    monkeypatch.setattr(JobService, "complete", newer_attempt_takes_over)
    run_worker(settings, once=True)
    stored = _bundle_folders(settings)
    assert len(stored) == 1  # kept for the newer attempt, not deleted under it

    # The newer attempt publishes that same bundle, and it is a complete, replayable case.
    monkeypatch.undo()
    jobs: JobService = app.state.jobs
    from codeatlas.bundle.store import load_verdict

    verdict = load_verdict(settings.bundle_dir / stored[0])
    jobs.complete(job_id, stored[0], verdict.value, "ignored", "newer-worker")
    with TestClient(app) as client:
        assert client.get(f"/api/evaluations/{job_id}/replay").json()["match"] is True
