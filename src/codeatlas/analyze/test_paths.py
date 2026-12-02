"""One definition of "this file is a test file", shared by semantic retrieval and the packets.

Before this module the rule lived in `scripts/prepare_case.py` (`is_test_file`, which wrote the
`is_test` column of every case packet's entities.csv) and, in a looser form, in
`evaluate/rules/c9_unexplained_change.py` (`_TEST_PATH_PATTERNS`). The semantic corpus option
`exclude_tests` uses this function, so the entities it drops are exactly the rows the packets
already mark `is_test = 1`, and conftest.py is a test file in both.

Pure: string in, bool out.
"""

from __future__ import annotations

TEST_MARKERS = ("tests/", "test/", "/test_", "_test.py", "conftest.py")


def is_test_path(path: str) -> bool:
    """True for a file under a tests/ or test/ folder, or named test_*.py, *_test.py or
    conftest.py. Matching is by substring, as in the packets, so the result is identical to the
    `is_test` column that labellers saw."""
    name = "/" + path.replace("\\", "/")
    return name.rsplit("/", 1)[-1].startswith("test_") or any(m in name for m in TEST_MARKERS)


__all__ = ["TEST_MARKERS", "is_test_path"]
