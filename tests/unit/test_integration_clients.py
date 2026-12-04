"""The shared helper that reads nested GitHub objects without trusting their shape."""

from codeatlas.integrations.clients import ref_of


def test_ref_of_returns_the_nested_object() -> None:
    assert ref_of({"base": {"sha": "a" * 40}}, "base") == {"sha": "a" * 40}


def test_ref_of_returns_empty_for_missing_or_malformed_values() -> None:
    assert ref_of({}, "head") == {}
    assert ref_of({"head": None}, "head") == {}
    assert ref_of({"head": "main"}, "head") == {}
