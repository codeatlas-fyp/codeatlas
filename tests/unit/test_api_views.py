"""Read-only JSON view API for the React application (plan A1: G1, G2, G3, G5).

The JSON must equal the view models the Jinja pages render, for every fixture and for synthetic
edge cases (no key, several keys, unsafe links, tampered bundles). Frozen6 and C9@5 bundles,
which need the real collection path, are covered in tests/integration/test_api_views_frozen.py.
"""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from codeatlas.api.app import create_app
from codeatlas.api.cases import CaseStore
from codeatlas.api.settings import WebSettings
from codeatlas.bundle.store import BundleStore
from codeatlas.pipeline import evaluate_bundle
from codeatlas.schema import EvidenceBundle
from tests.samples import BUNDLE, WORK_ITEM
from tests.view_parity import assert_case_view, assert_links_view, assert_view_parity

FIXTURES = Path(__file__).parents[1] / "fixtures" / "bundles"
FIXTURE_HASHES = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())
VIEW_PATHS = ("/api/cases/{h}/view", "/api/cases/{h}/links/view")


def _client(root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(bundle_dir=root)))


def _store(root: Path, bundle: EvidenceBundle) -> str:
    store = BundleStore(root)
    bundle_hash = store.save(bundle)
    store.save_verdict(evaluate_bundle(bundle, bundle_hash))
    return bundle_hash


# --- parity -------------------------------------------------------------------------------------


@pytest.mark.parametrize("bundle_hash", FIXTURE_HASHES)
def test_views_equal_the_page_view_models_for_every_fixture(bundle_hash: str) -> None:
    assert_view_parity(_client(FIXTURES), CaseStore(FIXTURES), bundle_hash)


def test_views_equal_the_page_view_models_for_the_sample(tmp_path: Path) -> None:
    bundle_hash = _store(tmp_path, BUNDLE)
    assert_view_parity(_client(tmp_path), CaseStore(tmp_path), bundle_hash)


def test_no_key_case(tmp_path: Path) -> None:
    bundle_hash = _store(tmp_path, BUNDLE.model_copy(update={"work_items": []}))
    client, store = _client(tmp_path), CaseStore(tmp_path)
    assert_view_parity(client, store, bundle_hash)
    body = assert_case_view(client, store, bundle_hash)
    assert body["requirements"] == []
    assert assert_links_view(client, store, bundle_hash)["requirements"] == []


def test_multi_key_case(tmp_path: Path) -> None:
    second = WORK_ITEM.model_copy(
        update={"key": "SBX-3", "evidence_id": WORK_ITEM.evidence_id.replace("SBX-2", "SBX-3")}
    )
    bundle_hash = _store(tmp_path, BUNDLE.model_copy(update={"work_items": [WORK_ITEM, second]}))
    client, store = _client(tmp_path), CaseStore(tmp_path)
    assert_view_parity(client, store, bundle_hash)
    keys = [r["key"] for r in assert_case_view(client, store, bundle_hash)["requirements"]]
    assert keys == ["SBX-2", "SBX-3"]
    no_versions = client.get(f"/api/cases/{bundle_hash}/requirements/SBX-3/view").json()
    assert no_versions["rows"] == [] and no_versions["bands"] == []


# --- safety -------------------------------------------------------------------------------------


def test_only_http_links_become_hrefs(tmp_path: Path) -> None:
    commits = [c.model_copy(update={"source_ref": "javascript:alert(1)"}) for c in BUNDLE.commits]
    bundle_hash = _store(tmp_path, BUNDLE.model_copy(update={"commits": commits}))
    client, store = _client(tmp_path), CaseStore(tmp_path)
    body = assert_case_view(client, store, bundle_hash)  # asserts every href is http(s)
    chips = [chip for check in body["checks"] for chip in check["evidence"]]
    commit_chips = [chip for chip in chips if chip["kind"] == "Commit"]
    assert commit_chips and all(chip["href"] is None for chip in commit_chips)
    assert "javascript:" not in repr(assert_links_view(client, store, bundle_hash))


def test_script_in_untrusted_text_is_returned_as_plain_text(tmp_path: Path) -> None:
    evil = "<script>alert(1)</script>"
    versions = [v.model_copy(update={"summary": evil}) for v in BUNDLE.versions]
    bundle_hash = _store(tmp_path, BUNDLE.model_copy(update={"versions": versions}))
    body = _client(tmp_path).get(f"/api/cases/{bundle_hash}/view")
    assert body.headers["content-type"].startswith("application/json")
    assert body.json()["summary"]["title"] == evil  # React escapes it; JSON never renders HTML


# --- errors -------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", [*VIEW_PATHS, "/api/cases/{h}/requirements/SBX-2/view"])
def test_tampered_bundle_is_bundle_corrupt(tmp_path: Path, path: str) -> None:
    source = FIXTURES / FIXTURE_HASHES[0]
    bad = tmp_path / ("f" * 64)
    shutil.copytree(source, bad)
    data = (bad / "bundle.json").read_bytes().replace(b'"run_id":"', b'"run_id":"x', 1)
    (bad / "bundle.json").write_bytes(data)
    response = _client(tmp_path).get(path.format(h=bad.name))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "bundle_corrupt"


@pytest.mark.parametrize("path", [*VIEW_PATHS, "/api/cases/{h}/requirements/SBX-2/view"])
@pytest.mark.parametrize("bundle_hash", ["0" * 64, "not-a-hash"])
def test_unknown_case_is_case_not_found(path: str, bundle_hash: str) -> None:
    response = _client(FIXTURES).get(path.format(h=bundle_hash))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "case_not_found"


def test_key_outside_the_case_is_requirement_not_in_case() -> None:
    response = _client(FIXTURES).get(f"/api/cases/{FIXTURE_HASHES[0]}/requirements/NOPE-1/view")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "requirement_not_in_case"


# --- contract -----------------------------------------------------------------------------------


def test_view_routes_are_read_only_and_typed_in_openapi() -> None:
    schema = _client(FIXTURES).get("/openapi.json").json()
    expected = {
        "/api/cases/{bundle_hash}/view": "CaseViewV1",
        "/api/cases/{bundle_hash}/requirements/{key}/view": "RequirementViewV1",
        "/api/cases/{bundle_hash}/links/view": "LinksViewV1",
    }
    for path, model in expected.items():
        assert set(schema["paths"][path]) == {"get"}
        ref = schema["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]
        assert ref["schema"]["$ref"].endswith(f"/{model}")
