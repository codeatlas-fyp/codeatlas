"""Optional provenance on criteria (frozen cutoff snapshot) keeps old bundles byte-identical."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from codeatlas.bundle.canonical import canonical_bytes
from codeatlas.bundle.hashing import bundle_hash
from codeatlas.schema import Criterion, EvidenceBundle, SemanticRunSummary

ROOT = Path(__file__).resolve().parents[2]
STORED = sorted(
    p
    for folder in (ROOT / "deploy" / "bundles", ROOT / "tests" / "fixtures" / "bundles")
    if folder.is_dir()
    for p in folder.iterdir()
    if (p / "bundle.json").is_file()
)
NEW_FIELDS = (b'"source"', b'"cutoff"', b'"text_sha256"', b'"timeline_complete"', b'"provenance"')


def test_there_are_stored_bundles_with_criteria() -> None:
    assert STORED
    assert any(EvidenceBundle.model_validate_json(_raw(p)).criteria for p in STORED)


def _raw(folder: Path) -> bytes:
    return (folder / "bundle.json").read_bytes()


@pytest.mark.parametrize("folder", STORED, ids=lambda p: p.name[:12])
def test_stored_bundle_reserialises_byte_for_byte_and_keeps_its_hash(folder: Path) -> None:
    bundle = EvidenceBundle.model_validate_json(_raw(folder))
    assert canonical_bytes(bundle) == _raw(folder)
    assert bundle_hash(bundle) == folder.name


def test_criterion_without_provenance_has_the_old_canonical_form() -> None:
    old = Criterion(
        criterion_id="SBX-1:v1:ac1",
        key="SBX-1",
        version_no=1,
        text="Fee shown to cents",
        derived_from_description=True,
    )
    data = canonical_bytes(old)
    assert data == (
        b'{"criterion_id":"SBX-1:v1:ac1","derived_from_description":true,'
        b'"key":"SBX-1","text":"Fee shown to cents","version_no":1}'
    )
    assert not any(name in data for name in NEW_FIELDS)


def test_criterion_with_provenance_is_serialised() -> None:
    c = Criterion(
        criterion_id="SBX-1:v1:ac1",
        key="SBX-1",
        version_no=1,
        text="Fee shown to cents",
        derived_from_description=True,
        source="frozen_cutoff_snapshot",
        cutoff=datetime(2026, 1, 5, tzinfo=UTC),
        text_sha256="0" * 64,
        timeline_complete=False,
        provenance="synthetic",
    )
    data = canonical_bytes(c)
    assert all(name in data for name in NEW_FIELDS)
    assert b'"timeline_complete":false' in data


def test_timeline_complete_can_never_be_true() -> None:
    with pytest.raises(ValidationError):
        Criterion(
            criterion_id="SBX-1:v1:ac1",
            key="SBX-1",
            version_no=1,
            text="x",
            derived_from_description=True,
            timeline_complete=True,  # type: ignore[arg-type]
        )


def test_semantic_run_summary_without_criteria_source_has_the_old_canonical_form() -> None:
    summary = SemanticRunSummary(
        schema_id="semantic-run-v1",
        pinned_sha="a" * 40,
        corpus_hash="b" * 64,
        chunker_version="chunker@test",
        rankers=[],
        calibration_id="gate@test",
        accept_threshold=None,
        review_threshold=None,
        gates=[],
    )
    assert b"criteria_source" not in canonical_bytes(summary)
    tagged = summary.model_copy(update={"criteria_source": "frozen_cutoff_snapshot"})
    assert b'"criteria_source":"frozen_cutoff_snapshot"' in canonical_bytes(tagged)
