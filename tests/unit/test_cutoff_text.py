"""The cutoff-text adapter: records, the v4 wrapper and criteria with provenance (synthetic)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from pathlib import Path

import pytest

from codeatlas.analyze.criteria import EXTRACTOR_VERSION, WIKI_EXTRACTOR_VERSION, split_criteria
from codeatlas.collect.cutoff_text import (
    ALLOWED_TEXT_STATUSES,
    CUTOFF_SOURCE,
    CUTOFF_VERSION_NO,
    CutoffRequirementText,
    CutoffTextSource,
    cutoff_criteria,
    from_v4_snapshot,
    text_fingerprint,
)
from codeatlas.collect.frozen import FrozenJira
from tests.frozen_cutoff_builder import CUTOFF, WIKI_TEXT, snapshot, write_cutoff_evidence


def record(**changes: object) -> CutoffRequirementText:
    base = CutoffRequirementText(
        ticket_key="SBX-7",
        cutoff=CUTOFF,
        text=WIKI_TEXT,
        text_sha256=text_fingerprint(WIKI_TEXT),
        text_status="reconstructed",
        provenance="synthetic",
        validated=True,
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def test_provisional_constants() -> None:
    assert CUTOFF_VERSION_NO == 1  # Q1: ":v1:" joins the packets and labels
    assert ALLOWED_TEXT_STATUSES == frozenset({"reconstructed"})  # Q2
    assert CUTOFF_SOURCE == "frozen_cutoff_snapshot"


def test_record_is_immutable_and_never_claims_a_complete_timeline() -> None:
    r = record()
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.text = "changed"  # type: ignore[misc]
    with pytest.raises(ValueError, match="complete edit timeline"):
        record(timeline_complete=True)


@pytest.mark.parametrize(
    "changes",
    [
        {"text_sha256": "0" * 64},
        {"text": None},
        {"cutoff": datetime(2026, 10, 12, 12, 0)},  # noqa: DTZ001 - the naive time is the point
    ],
)
def test_inconsistent_records_are_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        record(**changes)


def test_from_v4_snapshot_wraps_the_real_loader_output(tmp_path: Path) -> None:
    snap = snapshot(tmp_path, "SBX-7")
    r = from_v4_snapshot(snap)
    assert (r.ticket_key, r.cutoff, r.text, r.text_status) == (
        "SBX-7",
        CUTOFF,
        WIKI_TEXT,
        "reconstructed",
    )
    assert r.text_sha256 == text_fingerprint(WIKI_TEXT)  # computed here: a fingerprint
    assert r.validated is True and r.timeline_complete is False
    assert r.provenance == "freeze_case.py 4; source=synthetic"


def test_v4_loader_records_source_and_text_fingerprint(tmp_path: Path) -> None:
    snap = snapshot(tmp_path, "SBX-7")
    assert snap["text_source"] == "synthetic"
    assert snap["text_sha256"] == text_fingerprint(snap["text"])
    unavailable = snapshot(tmp_path / "u", "SBX-7", status="unverifiable")
    assert unavailable["text"] is None and unavailable["text_sha256"] is None


def test_v4_loader_does_not_fail_without_a_source_line(tmp_path: Path) -> None:
    write_cutoff_evidence(tmp_path, "SBX-7")
    path = tmp_path / "sources" / "jira_SBX-7_at_cutoff.txt"
    path.write_text(path.read_text("utf-8").replace("source: synthetic\n", ""), "utf-8")
    listed = {"sources/jira_SBX-7_at_cutoff.txt", "sources/jira_SBX-7_state_at_cutoff.json"}
    snap = FrozenJira(tmp_path, listed, CUTOFF, contract_v4=True).fetch_cutoff_snapshot("SBX-7")
    assert snap["text_source"] is None
    assert from_v4_snapshot(snap).provenance == "freeze_case.py 4; source=not recorded"


def test_v4_loader_treats_an_empty_source_line_as_not_recorded(tmp_path: Path) -> None:
    write_cutoff_evidence(tmp_path, "SBX-7")
    path = tmp_path / "sources" / "jira_SBX-7_at_cutoff.txt"
    path.write_text(path.read_text("utf-8").replace("source: synthetic\n", "source:\n"), "utf-8")
    listed = {"sources/jira_SBX-7_at_cutoff.txt", "sources/jira_SBX-7_state_at_cutoff.json"}
    snap = FrozenJira(tmp_path, listed, CUTOFF, contract_v4=True).fetch_cutoff_snapshot("SBX-7")
    assert snap["text_source"] is None and "source" not in snap
    assert from_v4_snapshot(snap).provenance == "freeze_case.py 4; source=not recorded"


def test_adapter_reads_text_source_only(tmp_path: Path) -> None:
    snap = snapshot(tmp_path, "SBX-7")
    renamed = {k: v for k, v in snap.items() if k != "text_source"} | {"source": "synthetic"}
    assert from_v4_snapshot(renamed).provenance == "freeze_case.py 4; source=not recorded"
    assert from_v4_snapshot(snap | {"text_source": ""}).provenance.endswith("not recorded")


def test_snapshot_without_the_new_keys_works_as_before(tmp_path: Path) -> None:
    snap = snapshot(tmp_path, "SBX-7")
    old = {k: v for k, v in snap.items() if k not in {"text_source", "text_sha256"}}
    r = from_v4_snapshot(old)
    assert r.validated is True and r.text == WIKI_TEXT
    assert r.text_sha256 == text_fingerprint(WIKI_TEXT)  # computed here when absent
    assert r.provenance == "freeze_case.py 4; source=not recorded"
    new = from_v4_snapshot(snap)
    assert (r.text, r.text_sha256, r.text_status) == (new.text, new.text_sha256, new.text_status)


def test_from_v4_snapshot_ignores_a_later_history_marker(tmp_path: Path) -> None:
    snap = snapshot(tmp_path, "SBX-7")
    with_marker = snap | {"history": {"schema": 6, "status": "rebuilt"}}
    assert from_v4_snapshot(with_marker) == from_v4_snapshot(snap)


def test_malformed_snapshot_is_not_validated(tmp_path: Path) -> None:
    snap = snapshot(tmp_path, "SBX-7") | {"text": 42}
    r = from_v4_snapshot(snap)
    assert r.validated is False and r.text is None


def test_criteria_carry_provenance_and_reproduce_the_plain_split() -> None:
    result = cutoff_criteria([record()])
    plain = split_criteria(requirement_key="SBX-7", version_no=1, description=WIKI_TEXT)
    assert [(c.criterion_id, c.text) for c in result.criteria] == [
        (c.criterion_id, c.text) for c in plain
    ]
    assert all(c.criterion_id.startswith("SBX-7:v1:") for c in result.criteria)
    for c in result.criteria:
        assert c.source == CUTOFF_SOURCE
        assert c.cutoff == CUTOFF and c.cutoff.tzinfo == UTC
        assert c.text_sha256 == text_fingerprint(WIKI_TEXT)
        assert c.timeline_complete is False
        assert c.provenance == "synthetic; text_status=reconstructed"
    assert list(result.used) == ["SBX-7"] and result.skipped == {}


def test_extractor_version_is_passed_through() -> None:
    v1 = cutoff_criteria([record()], extractor_version=EXTRACTOR_VERSION).criteria
    v2 = cutoff_criteria([record()], extractor_version=WIKI_EXTRACTOR_VERSION).criteria
    assert len(v1) == 1  # 0.1.0 collapses the wiki list (TECH-017)
    assert [c.text for c in v2][-3:] == ["pkg.mod.alpha", "pkg.mod.beta", "pkg.mod.gamma"]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"validated": False}, "not validated"),
        ({"text_status": "created_text_only"}, "status is created_text_only"),
        ({"text_status": "unverifiable", "text": None, "text_sha256": None}, "unverifiable"),
        ({"text": "", "text_sha256": text_fingerprint("")}, "cutoff text is empty"),
        ({"text": "  \n", "text_sha256": text_fingerprint("  \n")}, "cutoff text is empty"),
    ],
)
def test_unusable_records_give_no_criteria_and_a_reason(
    changes: dict[str, object], reason: str
) -> None:
    result = cutoff_criteria([record(**changes)])
    assert result.criteria == [] and result.used == {}
    assert reason in result.skipped["SBX-7"]


def test_keys_are_handled_independently_and_in_order() -> None:
    other = record(ticket_key="SBX-8", text_status="created_text_only")
    result = cutoff_criteria([other, record()])
    assert {c.key for c in result.criteria} == {"SBX-7"}
    assert list(result.skipped) == ["SBX-8"]


def test_a_loader_can_implement_the_protocol() -> None:
    class Loader:
        def cutoff_requirement_text(self, key: str) -> CutoffRequirementText:
            return record(ticket_key=key)

    source: CutoffTextSource = Loader()
    assert source.cutoff_requirement_text("SBX-9").ticket_key == "SBX-9"


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"text_sha256": "0" * 64}, "text_sha256 does not match the text"),
        ({"text": 42}, "text is not a string"),
        ({"text_status": None}, "text_status is not a string"),
        ({"text_sha256": 7}, "text_sha256 is not a string"),
        ({"text": None}, "text_sha256 is set but there is no text"),
    ],
    ids=["hash_mismatch", "text_not_str", "status_not_str", "hash_not_str", "hash_without_text"],
)
def test_malformed_snapshot_fields_give_an_invalid_record(
    tmp_path: Path, change: dict[str, object], problem: str
) -> None:
    r = from_v4_snapshot(snapshot(tmp_path, "SBX-7") | change)
    assert (r.validated, r.text, r.text_sha256) == (False, None, None)
    assert r.invalid_reason == f"malformed snapshot ({problem})"
    result = cutoff_criteria([r])
    assert result.criteria == [] and result.skipped == {"SBX-7": r.invalid_reason}


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"cutoff": None}, "cutoff is missing"),
        ({"cutoff": "2026-10-12T12:00:00"}, "cutoff has no timezone"),
        ({"cutoff": "not a time"}, "cutoff cannot be parsed"),
        ({"key": None}, "cutoff snapshot has no key"),
    ],
    ids=["missing_cutoff", "naive_cutoff", "garbled_cutoff", "missing_key"],
)
def test_snapshot_without_key_or_cutoff_raises_value_error(
    tmp_path: Path, change: dict[str, object], problem: str
) -> None:
    with pytest.raises(ValueError, match=problem):
        from_v4_snapshot(snapshot(tmp_path, "SBX-7") | change)


def test_a_record_with_an_invalid_reason_cannot_be_validated() -> None:
    with pytest.raises(ValueError, match="invalid_reason"):
        record(invalid_reason="malformed snapshot (x)")
