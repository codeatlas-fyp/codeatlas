"""Case titles (UI audit 2.2): a frozen bundle's title comes from its cutoff text, and says so."""

from typing import Any

import pytest

from codeatlas.api.cases import TITLE_NOTES, _title
from tests.samples import BUNDLE

KEY = BUNDLE.work_items[0].key


def _frozen(text: Any) -> Any:
    return BUNDLE.model_copy(
        update={"versions": [], "frozen_jira_cutoff": {KEY: {"key": KEY, "text": text}}}
    )


def test_a_requirement_version_summary_wins() -> None:
    newest = max((v for v in BUNDLE.versions if v.key == KEY), key=lambda v: v.version_no)
    with_snapshot = BUNDLE.model_copy(
        update={"frozen_jira_cutoff": {KEY: {"key": KEY, "text": "Cutoff title"}}}
    )
    assert _title(BUNDLE) == (newest.summary, "requirement_version")
    assert _title(with_snapshot) == (newest.summary, "requirement_version")


def test_a_frozen_bundle_falls_back_to_the_first_non_empty_cutoff_line() -> None:
    assert _title(_frozen("\n  \n  Historical title  \n\nHistorical description")) == (
        "Historical title",
        "cutoff_text",
    )


@pytest.mark.parametrize("text", [None, "", "\n \n", 42])
def test_no_usable_cutoff_text_means_no_title(text: Any) -> None:
    assert _title(_frozen(text)) == (None, None)


def test_only_the_first_key_is_used_for_the_cutoff_title() -> None:
    other = BUNDLE.work_items[0].model_copy(update={"key": "AAA-1"})
    bundle = BUNDLE.model_copy(
        update={
            "versions": [],
            "work_items": [BUNDLE.work_items[0], other],
            "frozen_jira_cutoff": {KEY: {"key": KEY, "text": "Second key title"}},
        }
    )
    assert _title(bundle) == (None, None)  # AAA-1 sorts first and has no snapshot


def test_no_versions_and_no_snapshot() -> None:
    assert _title(BUNDLE.model_copy(update={"versions": []})) == (None, None)


def test_the_cutoff_note_text() -> None:
    assert TITLE_NOTES == {"cutoff_text": "summary at cutoff"}
