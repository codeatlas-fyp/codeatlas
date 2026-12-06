"""Requirement labels on the case page (UI audit 2.4, GAP-V1)."""

from codeatlas.views.models import (
    APPROVAL_LABELS,
    FROZEN_VERSIONS_LABEL,
    requirement_ref,
    versions_label,
)
from tests.samples import BUNDLE

KEY = BUNDLE.work_items[0].key


def test_labels() -> None:
    assert FROZEN_VERSIONS_LABEL == "cutoff snapshot · versions not rebuilt"
    assert APPROVAL_LABELS == {
        True: "latest approved",
        False: "latest not approved",
        None: "approval unknown",
    }


def test_a_key_with_versions_keeps_its_count_and_approval() -> None:
    ref = requirement_ref(BUNDLE, KEY)
    n = len([v for v in BUNDLE.versions if v.key == KEY])
    assert (ref.versions, ref.versions_label) == (n, f"{n} version" + ("" if n == 1 else "s"))
    assert isinstance(ref.latest_approved, bool)
    assert ref.approval_label == APPROVAL_LABELS[ref.latest_approved]


def test_a_cutoff_snapshot_beside_rebuilt_versions_changes_nothing() -> None:
    frozen = BUNDLE.model_copy(update={"frozen_jira_cutoff": {KEY: {"key": KEY}}})
    assert requirement_ref(frozen, KEY) == requirement_ref(BUNDLE, KEY)


def test_a_frozen_key_without_versions_has_unknown_approval() -> None:
    frozen = BUNDLE.model_copy(update={"versions": [], "frozen_jira_cutoff": {KEY: {"key": KEY}}})
    ref = requirement_ref(frozen, KEY)
    assert (ref.versions, ref.latest_approved) == (0, None)
    assert ref.versions_label == "cutoff snapshot · versions not rebuilt"
    assert ref.approval_label == "approval unknown"
    assert versions_label(frozen, KEY) == ref.versions_label


def test_a_key_without_versions_and_without_snapshot_is_unchanged() -> None:
    # Not frozen: the page keeps its "0 versions · latest not approved" (no decision to change it).
    ref = requirement_ref(BUNDLE.model_copy(update={"versions": []}), KEY)
    assert (ref.versions_label, ref.latest_approved, ref.approval_label) == (
        "0 versions",
        False,
        "latest not approved",
    )
