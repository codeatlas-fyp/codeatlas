"""Every non-case /api error reaches the client as `error.code` (plan GAP-E1).

Before A1 a route's `HTTPException(detail={"code", "message"})` arrived as
`{"error": {"code": "request_rejected", "message": {"code", "message"}}}`, so a client could
not tell `pull_request_not_open` from `idempotency_conflict` without digging into `message`.
"""

from pathlib import Path

import pytest
import respx
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from codeatlas.api.app import _flat_error, create_app
from codeatlas.api.settings import WebSettings
from codeatlas.db import Base
from codeatlas.db_models import Connection, ProjectConfig

FIXTURES = Path(__file__).parents[1] / "fixtures"
REPO = "codeatlas-fyp/codeatlas-sandbox"
PULL = f"https://api.github.com/repos/{REPO}/pulls/7"
SHA_A, SHA_B = "a" * 40, "b" * 40


def _app(tmp_path: Path, mode: str = "fixtures") -> FastAPI:
    application = create_app(
        WebSettings(
            database_url=f"sqlite:///{(tmp_path / 'app.db').as_posix()}",
            bundle_dir=tmp_path / "bundles",
            repo_cache_dir=tmp_path / "repo-cache",
            credential_key=Fernet.generate_key().decode(),
            source_mode=mode,
            jira_fixture_dir=FIXTURES / "jira",
            github_fixture_dir=FIXTURES / "github",
        )
    )
    Base.metadata.create_all(application.state.engine)
    return application


def _assert_error(response: Response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert isinstance(error["details"], dict)


def _configure_fixture_project(client: TestClient) -> None:
    saved = client.put(
        "/api/project-config", json={"jira_project": "SBX", "github_repository": REPO}
    )
    assert saved.status_code == 200


def _submit(client: TestClient, number: int, key: str = "k1", **body: object) -> Response:
    return client.post(
        "/api/evaluations",
        json={"pull_request_number": number, **body},
        headers={"Idempotency-Key": key},
    )


# --- the shape itself --------------------------------------------------------------------------


def test_flat_error_lifts_the_specific_code() -> None:
    assert _flat_error({"code": "pull_request_not_open", "message": "Only open."}) == {
        "error": {"code": "pull_request_not_open", "message": "Only open.", "details": {}}
    }


def test_flat_error_keeps_details_and_fills_a_missing_message() -> None:
    body = _flat_error({"code": "evaluation_not_found", "details": {"id": "x"}})
    assert body["error"] == {
        "code": "evaluation_not_found",
        "message": "The request was rejected.",
        "details": {"id": "x"},
    }


@pytest.mark.parametrize("detail", ["Not Found", None, {"message": "no code"}, {"code": ""}])
def test_flat_error_without_a_code_stays_request_rejected(detail: object) -> None:
    assert _flat_error(detail)["error"]["code"] == "request_rejected"  # type: ignore[index]


def test_unknown_api_path_is_json_not_html(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path)) as client:
        response = client.get("/api/no-such-route")
    _assert_error(response, 404, "request_rejected")
    assert response.headers["content-type"].startswith("application/json")


# --- submit errors in fixture mode -------------------------------------------------------------


def test_project_not_configured(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path)) as client:
        _assert_error(_submit(client, 1), 409, "project_not_configured")


def test_fixture_pull_request_not_found(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path)) as client:
        _configure_fixture_project(client)
        _assert_error(_submit(client, 999), 404, "pull_request_not_found")


def test_idempotency_conflict(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path)) as client:
        _configure_fixture_project(client)
        assert _submit(client, 1, key="same").status_code == 202
        _assert_error(_submit(client, 2, key="same"), 409, "idempotency_conflict")


def test_invalid_evaluation_profile(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path)) as client:
        _configure_fixture_project(client)
        response = _submit(client, 1, profile_id="no-such-profile")
        _assert_error(response, 422, "invalid_evaluation_profile")


def test_invalid_idempotency_key(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path)) as client:
        _configure_fixture_project(client)
        _assert_error(_submit(client, 1, key="x" * 201), 422, "invalid_idempotency_key")


def test_evaluation_not_found_without_a_message(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path)) as client:
        _assert_error(client.get("/api/evaluations/missing"), 404, "evaluation_not_found")


# --- submit errors in live mode (GitHub mocked) ------------------------------------------------


def _live_project(app: FastAPI) -> None:
    respx.get("https://api.github.com/user").mock(
        return_value=Response(200, json={"login": "demo-user"})
    )
    respx.get("https://jira.example/rest/api/3/myself").mock(
        return_value=Response(200, json={"displayName": "Jira Demo"})
    )
    with TestClient(app) as client:
        jira = {"base_url": "https://jira.example", "email": "d@example.test", "api_token": "t"}
        assert client.post("/api/connections/jira", json=jira).status_code == 201
        github = {"personal_access_token": "t"}
        assert client.post("/api/connections/github", json=github).status_code == 201
    with app.state.session_factory() as session, session.begin():
        ids = {c.provider: c.id for c in session.scalars(select(Connection))}
        session.add(
            ProjectConfig(
                jira_project="SBX",
                github_repository=REPO,
                jira_connection_id=ids["jira"],
                github_connection_id=ids["github"],
            )
        )


@respx.mock
def test_github_connection_required(tmp_path: Path) -> None:
    app = _app(tmp_path, mode="live")
    _live_project(app)
    with app.state.session_factory() as session, session.begin():
        project = session.scalar(select(ProjectConfig))
        assert project is not None
        session.delete(project)
        for connection in session.scalars(select(Connection)):
            if connection.provider == "github":
                session.delete(connection)
    with app.state.session_factory() as session, session.begin():
        jira = session.scalar(select(Connection))
        assert jira is not None
        session.add(
            ProjectConfig(
                jira_project="SBX",
                github_repository=REPO,
                jira_connection_id=jira.id,
                github_connection_id=jira.id,
            )
        )
    with TestClient(app) as client:
        _assert_error(_submit(client, 7), 409, "github_connection_required")


@respx.mock
@pytest.mark.parametrize(
    ("reply", "status", "code"),
    [
        (Response(404, json={}), 404, "pull_request_not_found"),
        (Response(403, json={}), 502, "github_unavailable"),
        (
            Response(200, json={"state": "open", "base": {"sha": "x"}, "head": {"sha": "y"}}),
            502,
            "invalid_pull_request_metadata",
        ),
        (
            Response(
                200,
                json={"state": "closed", "base": {"sha": SHA_A}, "head": {"sha": SHA_B}},
            ),
            422,
            "pull_request_not_open",
        ),
    ],
)
def test_live_submit_errors(tmp_path: Path, reply: Response, status: int, code: str) -> None:
    app = _app(tmp_path, mode="live")
    _live_project(app)
    respx.get(PULL).mock(return_value=reply)
    with TestClient(app) as client:
        _assert_error(_submit(client, 7), status, code)
