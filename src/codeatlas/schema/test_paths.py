"""One definition of "this file is a test file", importable by every layer.

It lives in `schema` because `evaluate` may import only `schema` (import contract K1), and
both the C9 rule and semantic retrieval need the same answer. The rule is the one the case
packets already use for their `is_test` column (`scripts/prepare_case.py`): a file under a
tests/ or test/ folder, or named test_*.py, *_test.py or conftest.py.

Pure: string in, bool out.
"""

from __future__ import annotations

TEST_MARKERS = ("tests/", "test/", "/test_", "_test.py", "conftest.py")


def is_test_path(path: str) -> bool:
    """True for a test file, matched by substring exactly as the packets match it."""
    name = "/" + path.replace("\\", "/")
    return name.rsplit("/", 1)[-1].startswith("test_") or any(m in name for m in TEST_MARKERS)


__all__ = ["TEST_MARKERS", "is_test_path"]
