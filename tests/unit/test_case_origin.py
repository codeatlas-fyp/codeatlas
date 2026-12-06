"""Case origin (UI audit 2.3): read from the bundle, never guessed from the repository."""

import shutil
from pathlib import Path

import pytest

from codeatlas.api.cases import (
    ORIGIN_LABELS,
    CaseStore,
    clear_summary_cache,
    origin,
    source_mode,
)
from codeatlas.bundle.store import BundleStore
from codeatlas.pipeline import evaluate_bundle
from tests.samples import BUNDLE

FIXTURES = Path(__file__).parents[1] / "fixtures" / "bundles"
LIVE, FIXTURE = "explicit source mode: live", "explicit source mode: fixtures"


def _notes(*notes: str):  # type: ignore[no-untyped-def]
    return BUNDLE.model_copy(update={"collection_notes": [*BUNDLE.collection_notes, *notes]})


@pytest.mark.parametrize(
    ("notes", "expected"),
    [((LIVE,), "live"), ((FIXTURE,), "fixture"), ((), "unknown"), ((LIVE, FIXTURE), "unknown")],
)
def test_origin_from_the_recorded_source_mode(notes: tuple[str, ...], expected: str) -> None:
    assert origin(_notes(*notes)) == expected


def test_a_frozen_cutoff_snapshot_means_frozen_even_with_a_mode_note() -> None:
    assert origin(BUNDLE.model_copy(update={"frozen_jira_cutoff": {}})) == "frozen"
    frozen_live = _notes(LIVE).model_copy(update={"frozen_jira_cutoff": {}})
    assert origin(frozen_live) == "frozen"


def test_the_repository_name_is_not_used() -> None:
    sandbox = BUNDLE.model_copy(
        update={"change": BUNDLE.change.model_copy(update={"repo": "codeatlas-fyp/sandbox"})}
    )
    assert origin(sandbox) == "unknown"


def test_source_mode_ignores_other_values() -> None:
    assert source_mode(_notes("explicit source mode: replay")) is None
    assert source_mode(_notes(LIVE, LIVE)) == "live"


def test_labels() -> None:
    assert ORIGIN_LABELS == {
        "frozen": "Frozen historical (offline)",
        "live": "Live",
        "fixture": "Fixture (sandbox)",
        "unknown": "Origin not recorded",
    }


def test_summary_and_corrupt_summary_carry_the_origin(tmp_path: Path) -> None:
    clear_summary_cache()
    bundle = _notes(FIXTURE)
    store = BundleStore(tmp_path)
    bundle_hash = store.save(bundle)
    store.save_verdict(evaluate_bundle(bundle, bundle_hash))
    bad = tmp_path / ("f" * 64)
    shutil.copytree(next(p for p in FIXTURES.iterdir() if p.is_dir()), bad)
    listed = {c.bundle_hash: c for c in CaseStore(tmp_path).list_cases()}
    assert (listed[bundle_hash].origin, listed[bundle_hash].origin_label) == (
        "fixture",
        "Fixture (sandbox)",
    )
    assert listed[bad.name].corrupt
    assert (listed[bad.name].origin, listed[bad.name].origin_label) == (
        "unknown",
        "Origin not recorded",
    )
