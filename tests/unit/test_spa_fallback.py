"""The React application's deep links survive a refresh (plan A1, SPA fallback)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from codeatlas.api.app import create_app
from codeatlas.api.settings import WebSettings

FIXTURES = Path(__file__).parents[1] / "fixtures" / "bundles"
HASH = "a" * 64


@pytest.fixture
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from codeatlas.web import pages

    static = tmp_path / "static"
    (static / "application").mkdir(parents=True)
    (static / "application" / "index.html").write_text(
        "<!doctype html><title>React index</title>", encoding="utf-8"
    )
    monkeypatch.setattr(pages, "STATIC_DIR", static)
    return TestClient(create_app(WebSettings(bundle_dir=FIXTURES)))


@pytest.mark.parametrize(
    "path",
    [
        "/app/",
        "/app/connections",
        "/app/evaluations/123",
        f"/app/cases/{HASH}",
        f"/app/cases/{HASH}/requirements/SBX-1",
        f"/app/cases/{HASH}/links",
        f"/app/cases/{HASH}/graph",
        f"/app/cases/{HASH}/replay",
        "/app/compare?before=1&after=2",
        "/app/no/such/screen",
    ],
)
def test_every_app_route_serves_the_react_index(built: TestClient, path: str) -> None:
    response = built.get(path)
    assert response.status_code == 200
    assert "React index" in response.text
    assert response.headers["content-type"].startswith("text/html")
    assert "script-src 'self'" in response.headers["content-security-policy"]


def test_fallback_reports_a_missing_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from codeatlas.web import pages

    monkeypatch.setattr(pages, "STATIC_DIR", tmp_path)
    client = TestClient(create_app(WebSettings(bundle_dir=FIXTURES)))
    assert client.get("/app/cases").status_code == 503


def test_unknown_api_paths_stay_json(built: TestClient) -> None:
    response = built.get("/api/app/cases")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert "React index" not in response.text


def test_fallback_is_not_in_the_openapi_schema(built: TestClient) -> None:
    paths = built.get("/openapi.json").json()["paths"]
    assert not any(p.startswith("/app") for p in paths)
