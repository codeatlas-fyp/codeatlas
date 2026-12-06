"""The case-list summary cache (UI audit 2.1): fast on the second call, never stale on change."""

import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from codeatlas.api import cases as cases_module
from codeatlas.api.cases import CaseError, CaseStore, clear_summary_cache
from codeatlas.bundle.store import BundleStore
from codeatlas.pipeline import evaluate_bundle
from tests.samples import BUNDLE

FIXTURES = Path(__file__).parents[1] / "fixtures" / "bundles"
FIXTURE_HASHES = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())


@pytest.fixture(autouse=True)
def _fresh_cache() -> Iterator[None]:
    clear_summary_cache()
    yield
    clear_summary_cache()


@pytest.fixture
def loads(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Every bundle the store loads (and so hash-checks)."""
    seen: list[Path] = []
    real = cases_module.load_bundle

    def counting(folder: Path):  # type: ignore[no-untyped-def]
        seen.append(folder)
        return real(folder)

    monkeypatch.setattr(cases_module, "load_bundle", counting)
    return seen


def _copy(tmp_path: Path) -> Path:
    for name in FIXTURE_HASHES:
        shutil.copytree(FIXTURES / name, tmp_path / name)
    return tmp_path


def _sample(root: Path) -> str:
    bundle = BUNDLE.model_copy(update={"run_id": "another-run"})  # not the fixture's hash
    store = BundleStore(root)
    bundle_hash = store.save(bundle)
    store.save_verdict(evaluate_bundle(bundle, bundle_hash))
    return str(bundle_hash)


def _tamper(path: Path) -> None:
    """Change one byte and keep the size; the write is given a later modification time."""
    data = path.read_bytes()
    # In verdict.json the bundle_hash: the store refuses a verdict of another bundle.
    marker = b'"run_id":"' if path.name == "bundle.json" else b'"bundle_hash":"'
    at = data.index(marker) + len(marker)
    flipped = b"0" if data[at : at + 1] != b"0" else b"1"
    before = path.stat()
    path.write_bytes(data[:at] + flipped + data[at + 1 :])
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000_000))
    assert path.stat().st_size == before.st_size


def test_second_call_loads_no_bundle(tmp_path: Path, loads: list[Path]) -> None:
    root = _copy(tmp_path)
    first = CaseStore(root).list_cases()
    assert len(loads) == len(FIXTURE_HASHES)
    loads.clear()
    # A new store per request (as the routes create them) still uses the cache.
    assert CaseStore(root).list_cases() == first
    assert loads == []


def test_summaries_from_the_cache_equal_fresh_ones(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    cached = (CaseStore(root).list_cases(), CaseStore(root).list_cases())[1]
    clear_summary_cache()
    assert cached == CaseStore(root).list_cases()
    assert all(not c.corrupt for c in cached)


@pytest.mark.parametrize("file", ["bundle.json", "verdict.json"])
def test_a_changed_byte_misses_the_cache_and_is_corrupt_again(tmp_path: Path, file: str) -> None:
    root = _copy(tmp_path)
    target = FIXTURE_HASHES[0]
    assert not {c.bundle_hash: c for c in CaseStore(root).list_cases()}[target].corrupt
    _tamper(root / target / file)
    summary = {c.bundle_hash: c for c in CaseStore(root).list_cases()}[target]
    assert summary.corrupt
    assert summary.verdict is None


def test_a_repaired_bundle_is_verified_again(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    target = root / FIXTURE_HASHES[0] / "bundle.json"
    original = target.read_bytes()
    _tamper(target)
    assert {c.bundle_hash: c for c in CaseStore(root).list_cases()}[FIXTURE_HASHES[0]].corrupt
    target.write_bytes(original)
    os.utime(target, ns=(target.stat().st_atime_ns, target.stat().st_mtime_ns + 2_000_000_000))
    assert not {c.bundle_hash: c for c in CaseStore(root).list_cases()}[FIXTURE_HASHES[0]].corrupt


def test_added_and_removed_folders_are_seen(tmp_path: Path, loads: list[Path]) -> None:
    root = tmp_path
    shutil.copytree(FIXTURES / FIXTURE_HASHES[0], root / FIXTURE_HASHES[0])
    assert [c.bundle_hash for c in CaseStore(root).list_cases()] == [FIXTURE_HASHES[0]]
    added = _sample(root)
    loads.clear()
    listed = {c.bundle_hash for c in CaseStore(root).list_cases()}
    assert listed == {FIXTURE_HASHES[0], added}
    assert [p.name for p in loads] == [added]
    shutil.rmtree(root / FIXTURE_HASHES[0])
    assert [c.bundle_hash for c in CaseStore(root).list_cases()] == [added]


def test_stores_do_not_share_summaries(tmp_path: Path) -> None:
    good = _copy(tmp_path / "good")
    bad = tmp_path / "bad"
    shutil.copytree(good / FIXTURE_HASHES[0], bad / FIXTURE_HASHES[0])
    CaseStore(good).list_cases()
    _tamper(bad / FIXTURE_HASHES[0] / "bundle.json")
    assert CaseStore(bad).list_cases()[0].corrupt


# --- loaded cases (UI audit 4b) -----------------------------------------------------------------


def test_a_loaded_case_is_reused_while_its_files_are_unchanged(
    tmp_path: Path, loads: list[Path]
) -> None:
    root = _copy(tmp_path)
    first = CaseStore(root).get(FIXTURE_HASHES[0])
    assert CaseStore(root).get(FIXTURE_HASHES[0]) is first
    assert len(loads) == 1


@pytest.mark.parametrize("file", ["bundle.json", "verdict.json"])
def test_a_changed_byte_after_loading_is_refused(tmp_path: Path, file: str) -> None:
    root = _copy(tmp_path)
    CaseStore(root).get(FIXTURE_HASHES[0])
    _tamper(root / FIXTURE_HASHES[0] / file)
    with pytest.raises(CaseError) as error:
        CaseStore(root).get(FIXTURE_HASHES[0])
    assert error.value.code == "bundle_corrupt"


def test_replay_reads_the_files_even_when_the_case_is_cached(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    CaseStore(root).get(FIXTURE_HASHES[0])
    _tamper(root / FIXTURE_HASHES[0] / "bundle.json")
    assert CaseStore(root).replay(FIXTURE_HASHES[0]).refused


def test_only_a_few_loaded_cases_are_kept(tmp_path: Path, loads: list[Path]) -> None:
    hashes = []
    for i in range(cases_module._CASE_LIMIT + 1):
        bundle = BUNDLE.model_copy(update={"run_id": f"run-{i}"})
        store = BundleStore(tmp_path)
        bundle_hash = store.save(bundle)
        store.save_verdict(evaluate_bundle(bundle, bundle_hash))
        hashes.append(str(bundle_hash))
    for bundle_hash in hashes:
        CaseStore(tmp_path).get(bundle_hash)
    assert len(cases_module._CASES) == cases_module._CASE_LIMIT
    loads.clear()
    CaseStore(tmp_path).get(hashes[-1])  # still kept
    CaseStore(tmp_path).get(hashes[0])  # the oldest was dropped
    assert [p.name for p in loads] == [hashes[0]]
