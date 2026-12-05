"""Synthetic regression for retained Jira mail previous-value text."""

from codeatlas.analyze.criteria import split_criteria
from codeatlas.bundle.canonical import canonical_bytes

ACTIVE = "Rename widgets\n\nUse these:\n * widgets.Alpha\n * widgets.Beta\n\n"
NOTICE = (
    "  was:\nUse these instead:\n * widgets.OldAlpha\n * widgets.OldBeta\n"
    "\n> Widget request\n> --------------\n>\n> Key: SBX-7\n"
    "> URL: https://issues.apache.org/jira/browse/SBX-7\n> Project: Sandbox\n>\n> Current widgets\n"
)


def split(text, version, source="apache_mail_archive"):
    return split_criteria(
        requirement_key="SBX-7",
        version_no=1,
        description=text,
        extractor_version=version,
        text_source=source,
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


def test_rest_text_is_untouched_even_with_archive_notice_layout():
    text = ACTIVE + NOTICE
    assert canonical_bytes(split(text, "criteria@0.2.1", "jira_rest_cache")) == canonical_bytes(
        split(text, "criteria@0.2.0")
    )


def test_unknown_source_is_not_cleaned():
    text = ACTIVE + NOTICE
    assert canonical_bytes(split(text, "criteria@0.2.1", None)) == canonical_bytes(
        split(text, "criteria@0.2.0")
    )


def test_bounded_notice_preserves_following_unquoted_criterion():
    from codeatlas.analyze.criteria import _active_notice_text

    assert _active_notice_text(
        ACTIVE + NOTICE + "\nKeep later criterion.", requirement_key="SBX-7"
    ).endswith("Keep later criterion.")


def test_malformed_unbounded_or_wrong_key_notice_is_not_cleaned():
    for text in [
        ACTIVE + NOTICE.replace("> Project: Sandbox\n>\n> Current widgets\n", ""),
        ACTIVE + NOTICE.replace("SBX-7", "SBX-8"),
    ]:
        assert canonical_bytes(split(text, "criteria@0.2.1")) == canonical_bytes(
            split(text, "criteria@0.2.0")
        )
