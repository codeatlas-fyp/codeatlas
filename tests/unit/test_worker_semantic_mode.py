"""The worker runs the full semantic engine in live mode and BM25 only in fixture mode (Part 5.4).

Fixture mode forces `bm25_only=True`, so a fixture evaluation can never prove the dense
rankers ran. This pins the live-mode request instead: `bm25_only=False`, so with the dense
image (docker-compose.dense.yml) BM25, MiniLM and CodeT5+ all run.
"""

from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from codeatlas.jobs import worker
from codeatlas.jobs.contract import SubmissionContract
from codeatlas.pipeline import CollectRequest
from tests.samples import BUNDLE


class _Stop(Exception):
    """Ends the run right after the request is built; nothing is collected."""


class _Jobs:
    def __init__(self) -> None:
        self.failed: list[str] = []

    def heartbeat(self, job_id: str, token: str) -> bool:
        return True

    def stage(self, *args: object, **kwargs: object) -> None:
        return None

    def fail(self, job_id: str, code: str, message: str, token: str) -> None:
        self.failed.append(code)


def _contract(mode: str) -> str:
    return SubmissionContract(
        source_mode=mode,  # type: ignore[arg-type]
        jira_connection_id="jira-1",
        github_connection_id="github-1",
        jira_connection_hash="a" * 64,
        github_connection_hash="b" * 64,
        jira_project="SBX",
        policy=BUNDLE.policy,
        policy_source="default",
        identity_map=BUNDLE.identity_map,
        identity_map_source="default",
        cutoff=datetime(2026, 12, 6, tzinfo=UTC),
    ).model_dump_json()


@pytest.mark.parametrize(("mode", "bm25_only"), [("live", False), ("fixtures", True)])
def test_worker_request_uses_dense_rankers_only_in_live_mode(
    tmp_path, monkeypatch: pytest.MonkeyPatch, mode: str, bm25_only: bool
) -> None:
    seen: list[CollectRequest] = []

    @contextmanager
    def sources(job, settings, factory, contract):  # type: ignore[no-untyped-def]
        yield object(), SimpleNamespace(git=SimpleNamespace(notes=["base branch note"]))

    def collect(request, *args, **kwargs):  # type: ignore[no-untyped-def]
        seen.append(request)
        raise _Stop

    monkeypatch.setattr(worker, "job_sources", sources)
    monkeypatch.setattr(worker, "collect_and_evaluate", collect)
    job = SimpleNamespace(
        id="job-1", repository="o/r", pr_number=1, submission_contract=_contract(mode)
    )
    settings = SimpleNamespace(job_lease_seconds=30, bundle_dir=tmp_path)
    jobs = _Jobs()
    worker._execute(job, settings, lambda: None, jobs, "token")  # type: ignore[arg-type]
    assert [r.bm25_only for r in seen] == [bm25_only]
    assert f"explicit source mode: {mode}" in seen[0].notes
    assert "base branch note" in seen[0].notes  # the prepared repository's notes are kept
    assert jobs.failed  # the stopped run is reported as failed, not published
