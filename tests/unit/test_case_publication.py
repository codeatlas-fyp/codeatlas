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
