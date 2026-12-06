"""GET /api/evaluation-stages (plan A1, G5): stages, statuses and failure actions for React.

React renders the stepper and the failure action from this response; it never hard-codes the
13 stages or maps failure codes itself.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from codeatlas.api.app import create_app
from codeatlas.api.settings import WebSettings
from codeatlas.api.views import FAILURE_ACTIONS, stage_label
from codeatlas.jobs.service import STAGES, _safe_failure_message

FIXTURES = Path(__file__).parents[1] / "fixtures" / "bundles"


def _client() -> TestClient:
    return TestClient(create_app(WebSettings(bundle_dir=FIXTURES)))


def test_stages_come_from_the_job_service_in_order() -> None:
    body = _client().get("/api/evaluation-stages").json()
    assert body["schema_version"] == "evaluation-stages-v1"
    assert [s["id"] for s in body["stages"]] == list(STAGES)
    assert len(body["stages"]) == 13
    labels = [s["label"] for s in body["stages"]]
    assert all(labels) and "Evaluation stage" not in labels
    assert labels[0] == "Queued" and labels[-1] == "Completed"
    assert stage_label("freeze") == "Freezing evidence bundle"


def test_every_failure_code_has_its_service_message_and_an_action() -> None:
    body = _client().get("/api/evaluation-stages").json()
    codes = {f["code"]: f for f in body["failure_codes"]}
    assert set(codes) == {
        "jira_auth",
        "github_auth",
        "repo_fetch",
        "sha_mismatch",
        "missing_ref",
        "base_not_in_history",
        "worker_lost",
        "historical_source_changed",
        "evaluation_failed",
    }
    fallback = _safe_failure_message("evaluation_failed")
    for code, item in codes.items():
        assert item["message"] == _safe_failure_message(code)
        # Each listed code other than the fallback has its own message in jobs.service.
        assert (item["message"] == fallback) is (code == "evaluation_failed")
        assert item["action"] == FAILURE_ACTIONS[code]
    assert codes["worker_lost"]["action"] == "none"
    assert codes["historical_source_changed"]["action"] == "submit_again"
    assert body["fallback_failure_code"] == "evaluation_failed"
    assert body["job_statuses"] == ["queued", "running", "succeeded", "failed"]
    assert body["terminal_job_statuses"] == ["succeeded", "failed"]
    assert body["event_statuses"] == ["queued", "started", "completed", "failed", "recovered"]


def test_stages_route_is_read_only_and_typed_in_openapi() -> None:
    path = _client().get("/openapi.json").json()["paths"]["/api/evaluation-stages"]
    assert set(path) == {"get"}
    ref = path["get"]["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    assert ref.endswith("/EvaluationStagesV1")
