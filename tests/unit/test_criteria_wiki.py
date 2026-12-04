"""criteria@0.2.0: Jira wiki / markdown lists without an AC heading (TECH-017).

All texts are synthetic. criteria@0.1.0 must stay exactly as it was.
"""

from __future__ import annotations

import pytest

from codeatlas.analyze.criteria import (
    EXTRACTOR_VERSION,
    WIKI_EXTRACTOR_VERSION,
    split_criteria,
)


def v2(text: str) -> list[tuple[str, str]]:
    return [
        (c.criterion_id, c.text)
        for c in split_criteria(
            requirement_key="SBX-9",
            version_no=1,
            description=text,
            extractor_version=WIKI_EXTRACTOR_VERSION,
        )
    ]


def v1(text: str) -> list[tuple[str, str]]:
    return [
        (c.criterion_id, c.text)
        for c in split_criteria(requirement_key="SBX-9", version_no=1, description=text)
    ]


def test_default_is_0_1_0_and_unknown_versions_are_refused() -> None:
    assert EXTRACTOR_VERSION == "criteria@0.1.0"
    assert WIKI_EXTRACTOR_VERSION == "criteria@0.2.0"
    with pytest.raises(ValueError, match="unknown criteria extractor"):
        split_criteria(
            requirement_key="SBX-9", version_no=1, description="x", extractor_version="nope"
        )


def test_single_list_gives_one_criterion_per_item_with_exact_text() -> None:
    text = " * pkg.alpha.Reader\n * pkg.alpha.Writer\n * pkg.beta.Store"
    assert v2(text) == [
        ("SBX-9:v1:ac1", "pkg.alpha.Reader"),
        ("SBX-9:v1:ac2", "pkg.alpha.Writer"),
        ("SBX-9:v1:ac3", "pkg.beta.Store"),
    ]


def test_item_text_matches_the_ac_heading_path() -> None:
    """Same items under an AC heading (0.1.0 path) and as a bare wiki list (0.2.0 path)."""
    items = ["Fees shown to two decimal places", "Fees capped at ten units."]
    under_heading = "Acceptance Criteria:\n" + "\n".join(f"- {i}" for i in items)
    bare = "\n".join(f"* {i}" for i in items)
    assert [t for _, t in v1(under_heading)] == items
    assert [t for _, t in v2(bare)] == items  # no "." added or removed


def test_nested_items_are_each_a_criterion() -> None:
    text = "* Parent item\n** Child one\n** Child two\n  - indented child\n* Second parent"
    assert [t for _, t in v2(text)] == [
        "Parent item",
        "Child one",
        "Child two",
        "indented child",
        "Second parent",
    ]


def test_prose_around_the_list_keeps_the_sentence_rule() -> None:
    text = (
        "Rename the loaders. Keep the old names working.\n"
        "\n"
        "Deprecate these:\n"
        " * pkg.OldLoader\n"
        " * pkg.OldHook\n"
        "\n"
        "Remove them in the next major release."
    )
    assert [t for _, t in v2(text)] == [
        "Rename the loaders.",
        "Keep the old names working.",
        "Deprecate these:.",  # 0.1.0 sentence rule, unchanged
        "pkg.OldLoader",
        "pkg.OldHook",
        "Remove them in the next major release.",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "1. First step\n2. Second step\n3) Third step",
        "# First step\n# Second step\n# Third step",
    ],
)
def test_numbered_lists(text: str) -> None:
    assert [t for _, t in v2(text)] == ["First step", "Second step", "Third step"]


def test_continuation_lines_join_their_item_until_a_blank_line() -> None:
    text = " * pkg.Alpha\npkg.Beta\npkg.Gamma\n * pkg.Delta\n\nClosing remark here."
    assert [t for _, t in v2(text)] == [
        "pkg.Alpha\npkg.Beta\npkg.Gamma",
        "pkg.Delta",
        "Closing remark here.",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   \n",
        "One sentence only",
        "First sentence. Second sentence! Third one? yes.",
        "A title line\n\nA description paragraph that wraps\nonto a second line.",
        "Only one item:\n * pkg.Lonely",  # fewer than MIN_LIST_ITEMS items
        "**bold** words at the start of a line\n**more** bold",  # no space after the marker
        "Acceptance Criteria:\n- Fee shown\n- Fee capped\n\nNotes:\n* extra one\n* extra two",
    ],
)
def test_text_without_a_wiki_list_is_identical_to_0_1_0(text: str) -> None:
    assert v2(text) == v1(text)


def test_all_0_2_0_list_criteria_are_marked_derived_from_description() -> None:
    criteria = split_criteria(
        requirement_key="SBX-9",
        version_no=1,
        description="* one\n* two",
        extractor_version=WIKI_EXTRACTOR_VERSION,
    )
    assert all(c.derived_from_description for c in criteria)


def texts(text: str) -> list[str]:
    return [t for _, t in v2(text)]


@pytest.mark.parametrize("open_token", ["{code}", "{code:java}", "{noformat}", "{quote}"])
def test_lines_inside_a_jira_block_are_never_items(open_token: str) -> None:
    close = "{" + open_token[1:].split(":")[0].rstrip("}") + "}"
    text = f"Steps\n* alpha\n* beta\n\n{open_token}\n* not an item\n- also not\n{close}\n"
    got = texts(text)
    assert "alpha" in got and "beta" in got
    assert "not an item" not in got and "also not" not in got


def test_an_unclosed_block_runs_to_the_end() -> None:
    got = texts("* alpha\n* beta\n{noformat}\n* gamma\n* delta")
    assert got[:2] == ["alpha", "beta"]
    assert "gamma" not in got and "delta" not in got


def test_a_list_only_inside_a_block_gives_the_0_1_0_result() -> None:
    text = "Intro text.\n{quote}\n* one\n* two\n{quote}"
    assert v2(text) == v1(text)


def test_an_item_with_an_inline_closed_block_stays_an_item() -> None:
    assert texts("* run {code}make{code} first\n* then test") == [
        "run {code}make{code} first",
        "then test",
    ]


def test_only_the_matching_token_closes_a_block() -> None:
    got = texts("{code}\n{quote}\n* x\n{code}\n* a\n* b")
    assert got[-2:] == ["a", "b"] and "x" not in got


def test_was_and_quote_lines_get_no_rule() -> None:  # mail-archive quoting is Q4
    assert texts("* a\n* b\nwas:\n* c")[-1] == "c"
