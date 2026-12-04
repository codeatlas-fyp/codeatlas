"""Named evaluation profiles can be listed and chosen from the browser (TECH-012)."""

import json

from fastapi.testclient import TestClient

from codeatlas.api.app import create_app
from codeatlas.config import DEFAULT_POLICY
from codeatlas.db import Base
from codeatlas.jobs.worker import run_worker
from tests.unit.test_application import _configured_project, _settings

POLICY = DEFAULT_POLICY.model_dump(mode="json")


def _app_with_profiles(tmp_path):
    profiles = tmp_path / "profiles.json"
    profiles.write_text(
        json.dumps(
            {
                "profiles": {
                    "team-a": {
                        "label": "Team A policy",
                        "policy": POLICY,
                        "identity_map": {
                            "people": [
                                {
                                    "jira_account_id": "acc-1",
                                    "github_login": "owner",
                                    "git_emails": ["owner@example.test"],
                                }
                            ]
                        },
                    },
                    "broken": {"policy": {"cases": "nope"}, "identity_map": {}},
                }
            }
        ),
        encoding="utf-8",
    )
    settings = _settings(tmp_path).model_copy(update={"evaluation_profiles_path": profiles})
    app = create_app(settings)
    Base.metadata.create_all(app.state.engine)
    return app, settings


def test_profiles_are_listed_without_identity_details(tmp_path) -> None:
    app, _ = _app_with_profiles(tmp_path)
    with TestClient(app) as client:
        body = client.get("/api/evaluation-profiles").json()
    assert body["configured"] is True
    by_id = {item["id"]: item for item in body["profiles"]}
    assert by_id[None]["label"].startswith("Built-in default")
    assert by_id["team-a"] == {
        "id": "team-a",
        "label": "Team A policy",
        "policy_hash": by_id["team-a"]["policy_hash"],
        "people": 1,
        "available": True,
    }
    assert by_id["broken"]["available"] is False
    assert "owner@example.test" not in json.dumps(body)
    assert "acc-1" not in json.dumps(body)


def test_without_a_profiles_file_only_the_default_is_offered(tmp_path) -> None:
    app = create_app(_settings(tmp_path))
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as client:
        body = client.get("/api/evaluation-profiles").json()
    assert body["configured"] is False
    assert [item["id"] for item in body["profiles"]] == [None]


def test_selected_profile_is_frozen_into_the_job_and_bundle(tmp_path) -> None:
    app, settings = _app_with_profiles(tmp_path)
    _configured_project(app)
    with TestClient(app) as client:
        accepted = client.post(
            "/api/evaluations", json={"pull_request_number": 1, "profile_id": "team-a"}
        )
        assert accepted.status_code == 202
        job_id = accepted.json()["id"]
        queued = client.get(f"/api/evaluations/{job_id}").json()
        assert queued["policy_source"].startswith("server profile team-a; sha256:")
        assert queued["identity_map_source"] == queued["policy_source"]
        rejected = client.post(
            "/api/evaluations", json={"pull_request_number": 2, "profile_id": "missing"}
        )
        assert rejected.status_code == 422
    run_worker(settings, once=True)
    with TestClient(app) as client:
        case = client.get(f"/api/evaluations/{job_id}/case").json()
    assert case["bundle"]["policy_source"].startswith("server profile team-a")
    assert case["bundle"]["identity_map_source"].startswith("server profile team-a")
    assert [p["github_login"] for p in case["bundle"]["identity_map"]["people"]] == ["owner"]
