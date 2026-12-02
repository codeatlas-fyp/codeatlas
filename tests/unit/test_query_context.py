"""Exploratory title context: each criterion is ranked with its requirement's title in front."""

from codeatlas.analyze.query_context import requirement_titles, with_requirement_title
from codeatlas.schema import Criterion


def _c(cid: str, text: str) -> Criterion:
    key, version, _ = cid.split(":")
    return Criterion(
        criterion_id=cid,
        key=key,
        version_no=int(version[1:]),
        text=text,
        derived_from_description=True,
    )


AC1 = _c("AF-1:v1:ac1", "Use sphinx render in tutorial.rst\n\nRecently we hard code it.")
AC2 = _c("AF-1:v1:ac2", "Use sphinx is a better way.")
OTHER = _c("AF-2:v1:ac2", "No ac1 for this one.")


def test_title_is_first_line_of_ac1() -> None:
    assert requirement_titles([AC1, AC2, OTHER]) == {
        ("AF-1", 1): "Use sphinx render in tutorial.rst"
    }


def test_other_criteria_get_the_title_in_front() -> None:
    out = with_requirement_title([AC1, AC2, OTHER])
    assert out[0] == AC1  # already starts with the title
    assert out[1].text == "Use sphinx render in tutorial.rst\nUse sphinx is a better way."
    assert out[1].criterion_id == AC2.criterion_id
    assert out[2] == OTHER  # no title known: unchanged


def test_input_is_not_changed_and_versions_are_separate() -> None:
    v2 = _c("AF-1:v2:ac2", "Second version text.")
    out = with_requirement_title([AC1, AC2, v2])
    assert AC2.text == "Use sphinx is a better way."
    assert out[2] == v2  # v2 has no ac1 of its own
