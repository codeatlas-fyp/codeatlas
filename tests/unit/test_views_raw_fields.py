"""Raw values kept next to the display strings of the view models (plan A1, G2/G3).

The pages print the strings; the JSON view API needs the raw values. Each raw value must say
exactly what its display string says, so the two can never disagree.
"""

from pathlib import Path

import pytest

from codeatlas.api.cases import CaseStore
from codeatlas.views import fmt_time, links_view, requirement_view

FIXTURES = Path(__file__).parents[1] / "fixtures" / "bundles"
HASHES = sorted(p.name for p in FIXTURES.iterdir() if p.is_dir())
STORE = CaseStore(FIXTURES)


@pytest.mark.parametrize("bundle_hash", HASHES)
def test_timeline_raw_time_matches_the_label(bundle_hash: str) -> None:
    case = STORE.get(bundle_hash)
    for key in case.summary.keys:
        for event in requirement_view(case, key).events:
            assert event.at_utc is not None
            assert fmt_time(event.at_utc) == event.at
            assert event.at_utc.strftime("%m-%d %H:%M") == event.at_short


@pytest.mark.parametrize("bundle_hash", HASHES)
def test_notes_split_without_changing_the_page_note(bundle_hash: str) -> None:
    case = STORE.get(bundle_hash)
    for key in case.summary.keys:
        view = requirement_view(case, key)
        assert view.unresolved_note == (view.history_note or view.unresolved_fields_note)


@pytest.mark.parametrize("bundle_hash", HASHES)
def test_candidate_raw_values_match_the_printed_values(bundle_hash: str) -> None:
    case, links = STORE.links(bundle_hash)
    entities = {e.entity_id: e for e in case.bundle.entities}
    view = links_view(case, links)
    for criterion in view.criteria:
        assert criterion.key in case.summary.keys
        for row in criterion.rows:
            assert row.score == f"{row.fused_score:.4f}"
            assert row.bm25 == (f"#{row.bm25_rank}" if row.bm25_rank else "—")
            assert row.dense == (f"#{row.dense_rank}" if row.dense_rank else "—")
            entity = entities.get(row.entity_id)
            assert row.file == (entity.file if entity else None)
            if entity:
                assert row.location == f"{entity.file}:{entity.start_line}–{entity.end_line}"
    assert [r.criterion_id for r in view.links] == [link.criterion_id for link in links]
