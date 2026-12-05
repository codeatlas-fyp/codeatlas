"""Synthetic regression for retained Jira mail previous-value text."""

from codeatlas.analyze.criteria import split_criteria
from codeatlas.bundle.canonical import canonical_bytes

ACTIVE = "Rename widgets\n\nUse these:\n * widgets.Alpha\n * widgets.Beta\n"
NOTICE = (
    "  was:\nUse these instead:\n * widgets.OldAlpha\n * widgets.OldBeta\n"
    "\n> Widget request\n> --------------\n> Key: SBX-7\n"
)


def split(text, version):
    return split_criteria(
        requirement_key="SBX-7", version_no=1, description=text, extractor_version=version
    )


def test_previous_value_notice_is_excluded_only_in_new_version():
    old = split(ACTIVE + NOTICE, "criteria@0.2.0")
    new = split(ACTIVE + NOTICE, "criteria@0.2.1")
    assert any("OldAlpha" in c.text for c in old)
    assert not any("OldAlpha" in c.text or "was:" in c.text for c in new)
    assert canonical_bytes(new) == canonical_bytes(split(ACTIVE.rstrip(), "criteria@0.2.0"))


def test_was_inside_legitimate_list_item_stays():
    text = "* value was: previously empty\n* keep this value"
    assert canonical_bytes(split(text, "criteria@0.2.1")) == canonical_bytes(
        split(text, "criteria@0.2.0")
    )


def test_without_notice_marker_is_unchanged():
    assert canonical_bytes(split(ACTIVE, "criteria@0.2.1")) == canonical_bytes(
        split(ACTIVE, "criteria@0.2.0")
    )


def test_legacy_sentence_extractor_remains_byte_identical():
    text = ACTIVE + NOTICE
    expected = (
        b'{"criterion_id":"SBX-7:v1:ac1","derived_from_description":true,"key":"SBX-7","text":'
    )
    assert canonical_bytes(split(text, "criteria@0.1.0")[0]).startswith(expected)
    assert split(text, "criteria@0.1.0")[0].text == text.strip().rstrip(".") + "."


def test_standalone_was_without_quoted_notice_is_not_removed():
    text = ACTIVE + "  was:\nHistorical prose still relevant."
    assert canonical_bytes(split(text, "criteria@0.2.1")) == canonical_bytes(
        split(text, "criteria@0.2.0")
    )


def test_marker_inside_code_block_is_literal():
    text = ACTIVE + "{code}\n" + NOTICE + "{code}\n"
    assert canonical_bytes(split(text, "criteria@0.2.1")) == canonical_bytes(
        split(text, "criteria@0.2.0")
    )
