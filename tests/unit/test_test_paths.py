"""One shared "is this a test file" rule (semantic corpus option, case packets)."""

import pytest

from codeatlas.analyze.test_paths import is_test_path


@pytest.mark.parametrize(
    "path",
    [
        "tests/unit/test_x.py",
        "airflow/tests/models/test_dag.py",
        "pkg/test_fees.py",
        "pkg/fees_test.py",
        "conftest.py",
        "tests/conftest.py",
        "pkg/conftest.py",
        "pyarrow\\tests\\test_array.py",
    ],
)
def test_test_files(path: str) -> None:
    assert is_test_path(path)


@pytest.mark.parametrize("path", ["pkg/fees.py", "airflow/models/dag.py", "library/loans.py"])
def test_non_test_files(path: str) -> None:
    assert not is_test_path(path)
