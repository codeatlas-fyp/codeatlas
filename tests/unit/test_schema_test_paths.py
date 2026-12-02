"""The shared test-file rule (schema.test_paths), used by C9@4 and the case packets."""

import importlib.util
import sys
from pathlib import Path

import pytest

from codeatlas.schema.test_paths import is_test_path

ROOT = Path(__file__).resolve().parents[2]


def _prepare_case():  # type: ignore[no-untyped-def]
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        spec = importlib.util.spec_from_file_location(
            "prepare_case", ROOT / "scripts" / "prepare_case.py"
        )
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


EXPECTED = [
    ("tests/unit/test_x.py", True),
    ("airflow/tests/models/test_dag.py", True),
    ("pkg/test_fees.py", True),
    ("test_fees.py", True),
    ("pkg/fees_test.py", True),
    ("conftest.py", True),
    ("pkg/conftest.py", True),
    ("pyarrow\\tests\\test_array.py", True),
    ("pkg/fees.py", False),
    ("airflow/models/dag.py", False),
    ("docs/exts/exampleinclude.py", False),
]


@pytest.mark.parametrize(("path", "expected"), EXPECTED)
def test_the_rule_itself(path: str, expected: bool) -> None:
    assert is_test_path(path) is expected


@pytest.mark.parametrize(("path", "expected"), EXPECTED)
def test_case_packets_use_the_same_rule(path: str, expected: bool) -> None:
    """scripts/prepare_case.py delegates to schema.test_paths; it keeps no copy of the markers."""
    prepare = _prepare_case()
    assert prepare.is_test_file(path) is expected
    assert not hasattr(prepare, "TEST_MARKERS")


def test_conftest_and_plain_code() -> None:
    assert is_test_path("python/pyarrow/conftest.py")
    assert not is_test_path("airflow/hooks/dbapi_hook.py")
