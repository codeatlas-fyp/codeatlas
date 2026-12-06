"""The JSON view API on bundles from the real collection path (plan A1 fixtures).

frozen6 (REST and mail-archive history), C9@5 undetermined, and a two-key PR are built in
tmp_path by the same synthetic fixtures the frozen6 and C9@5 tests use. No real contributor
data is involved, and nothing is committed under tests/fixtures/bundles.
"""

import dataclasses
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from codeatlas.api.app import create_app
from codeatlas.api.cases import CaseStore
from codeatlas.api.settings import WebSettings
from codeatlas.bundle.store import BundleStore
from codeatlas.collect.git.repo import LocalRepo
from codeatlas.logging import EventLog
from codeatlas.pipeline import ChangeSources, collect_and_evaluate
from tests.integration.test_c9_v5 import (
    MIX,
    SyntheticGitHub,
    V4Jira,
    _request,
    build_pr,
    snapshots,
)
from tests.integration.test_frozen6 import AFTER_COMMITS, ARCHIVE, REST, _history, _run
from tests.integration.test_frozen_case import frozen_case as frozen_case  # noqa: F401
from tests.integration.test_pipeline_pr import sandbox as sandbox_fixture  # noqa: F401
from tests.view_parity import assert_case_view, assert_requirement_view, assert_view_parity


def _client(root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(bundle_dir=root)))


def _c9_5_case(
    tmp_path: Path, steps: list[tuple[str, str]], version: str = "5"
) -> tuple[Path, str]:
    repo, base, commits = build_pr(tmp_path / "git", steps)
    request = dataclasses.replace(_request(1), cutoff_criteria=True, c9_rule_version=version)
    sources = ChangeSources(
        github=SyntheticGitHub(base, commits[-1][0], commits), git=LocalRepo(repo)
    )
    store = tmp_path / "store"
    bundle_hash, _ = collect_and_evaluate(
        request, V4Jira(snapshots(tmp_path)), BundleStore(store), EventLog("t"), sources
    )
    return store, bundle_hash


@pytest.mark.parametrize("source", [REST, ARCHIVE])
def test_frozen6_history_is_labelled_and_split(frozen_case, tmp_path, source):
    case, repo = frozen_case
    _history(case, source=source, edit_at=AFTER_COMMITS)
    _, folder, _ = _run(case, repo, tmp_path / "out")
    root, bundle_hash = tmp_path / "out", folder.name
    client, store = _client(root), CaseStore(root)
    assert_view_parity(client, store, bundle_hash)
    overview = assert_case_view(client, store, bundle_hash)
    frozen = {r["key"]: r for r in overview["requirements"]}["SBX-4"]
    assert frozen["frozen_history"] is True
    # GAP-V1 (UI audit 2.4): no rebuilt versions, so approval is unknown, not "not approved".
    assert frozen["latest_approved"] is None
    assert frozen["versions_label"] == "cutoff snapshot · versions not rebuilt"
    assert frozen["approval_label"] == "approval unknown"
    page = client.get(f"/cases/{bundle_hash}").text
    assert "cutoff snapshot · versions not rebuilt · approval unknown" in page
    assert "not approved" not in page
    links = client.get(f"/api/cases/{bundle_hash}/links/view").json()
    assert {r["key"]: r["versions_label"] for r in links["requirements"]}["SBX-4"] == (
        "cutoff snapshot · versions not rebuilt"
    )
    body = assert_requirement_view(client, store, bundle_hash, "SBX-4")
    assert body["history_provenance"]["author"] == "unknown"
    assert body["history_note"].startswith("Partial history")
    assert ("notification email" in body["history_note"]) is (source == ARCHIVE)
    edits = [e for e in body["events"] if e["kind"] == "edit"]
    assert edits and all("(frozen history)" in e["title"] for e in edits)
    assert "Jira automation" not in repr(body)


def test_frozen_case_title_comes_from_the_cutoff_text(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source=REST, edit_at=AFTER_COMMITS)
    bundle, folder, _ = _run(case, repo, tmp_path / "out")
    root, bundle_hash = tmp_path / "out", folder.name
    client, store = _client(root), CaseStore(root)
    key = sorted({w.key for w in bundle.work_items})[0]
    text = (bundle.frozen_jira_cutoff or {})[key]["text"]
    first = next(line.strip() for line in text.splitlines() if line.strip())
    summary = assert_case_view(client, store, bundle_hash)["summary"]
    assert (summary["title"], summary["title_source"]) == (first, "cutoff_text")
    assert summary["title_note"] == "summary at cutoff"
    listed = next(c for c in client.get("/api/cases").json() if c["bundle_hash"] == bundle_hash)
    assert listed == summary
    for page in ("/classic", f"/cases/{bundle_hash}"):  # "/" opens the React app
        html = client.get(page).text
        assert first in html
        assert "· summary at cutoff" in html


def test_frozen_case_origin_is_frozen(frozen_case, tmp_path):
    case, repo = frozen_case
    _history(case, source=REST, edit_at=AFTER_COMMITS)  # contract v4: a cutoff snapshot
    _, folder, _ = _run(case, repo, tmp_path / "out")
    root, bundle_hash = tmp_path / "out", folder.name
    client, store = _client(root), CaseStore(root)
    summary = assert_case_view(client, store, bundle_hash)["summary"]
    assert (summary["origin"], summary["origin_label"]) == ("frozen", "Frozen historical (offline)")
    for page in ("/classic", f"/cases/{bundle_hash}"):  # "/" opens the React app
        assert "Frozen historical (offline)" in client.get(page).text


def test_a_frozen_bundle_without_a_cutoff_snapshot_has_no_recorded_origin(frozen_case, tmp_path):
    # Before contract v4 a frozen bundle stores no cutoff snapshot and no source mode, so its
    # origin is not recorded; it is never guessed.
    case, repo = frozen_case
    bundle, folder, _ = _run(case, repo, tmp_path / "out")
    assert bundle.frozen_jira_cutoff is None
    summary = CaseStore(tmp_path / "out").get(folder.name).summary
    assert (summary.origin, summary.origin_label) == ("unknown", "Origin not recorded")


def test_c9_5_undetermined_case(tmp_path: Path) -> None:
    store_root, bundle_hash = _c9_5_case(tmp_path, [("SBX-9 late fee", "late")])
    client, store = _client(store_root), CaseStore(store_root)
    assert_view_parity(client, store, bundle_hash)
    body = assert_case_view(client, store, bundle_hash)
    assert body["c9_rule_version"] == "5"
    assert body["verdict"] != "PASS"
    c9 = next(c for c in body["checks"] if c["case"] == "C9")
    assert (c9["outcome"], c9["required"]) == ("INSUFFICIENT_EVIDENCE", True)
    assert c9["message"].startswith("UNDETERMINED:")
    # GAP-W1 (UI audit 2.5): from C9@4 on, C9 can stop a PASS and is not called advisory.
    assert c9["name"] == "Changed functions without a requirement link"


def test_c9_6_case_view_carries_the_version(tmp_path: Path) -> None:
    store_root, bundle_hash = _c9_5_case(tmp_path, [("SBX-9 late fee", "late")], version="6")
    client, store = _client(store_root), CaseStore(store_root)
    assert_view_parity(client, store, bundle_hash)
    body = assert_case_view(client, store, bundle_hash)
    assert body["c9_rule_version"] == "6"
    assert "C9@6" in body["ruleset_version"].split(",")
    c9 = next(c for c in body["checks"] if c["case"] == "C9")
    assert c9["name"] == "Changed functions without a requirement link"
    links = client.get(f"/api/cases/{bundle_hash}/links/view").json()
    if links["c9"] is not None:
        assert links["c9"]["name"] == c9["name"]
    page = client.get(f"/cases/{bundle_hash}").text
    assert "Changed functions without a requirement link" in page
    assert "Advisory: changed functions" not in page
    assert "C9@6" in client.get(f"/cases/{bundle_hash}/replay").text


def test_c9_5_mixed_two_key_case_carries_criterion_provenance(tmp_path: Path) -> None:
    store_root, bundle_hash = _c9_5_case(tmp_path, MIX)
    client, store = _client(store_root), CaseStore(store_root)
    assert_view_parity(client, store, bundle_hash)
    overview = assert_case_view(client, store, bundle_hash)
    assert [r["key"] for r in overview["requirements"]] == ["SBX-4", "SBX-9"]
    assert overview["semantic_criteria_source"] in {"frozen_cutoff_snapshot", "mixed"}
    criteria = assert_requirement_view(client, store, bundle_hash, "SBX-4")["criteria"]
    assert criteria
    for criterion in criteria:
        assert criterion["source"] == "frozen_cutoff_snapshot"
        assert criterion["timeline_complete"] is False
        assert len(criterion["text_sha256"]) == 64
    links = client.get(f"/api/cases/{bundle_hash}/links/view").json()
    assert {c["source"] for c in links["criteria"]} == {"frozen_cutoff_snapshot"}
