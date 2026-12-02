"""The shared test-file rule (schema.test_paths) matches the case packets' is_test column."""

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


SAMPLES = [
    "tests/unit/test_x.py",
    "airflow/tests/models/test_dag.py",
    "pkg/test_fees.py",
    "pkg/fees_test.py",
    "conftest.py",
    "pkg/conftest.py",
    "pyarrow\\\\tests\\\\test_array.py",
    "pkg/fees.py",
    "airflow/models/dag.py",
    "docs/exts/exampleinclude.py",
]


@pytest.mark.parametrize("path", SAMPLES)
def test_same_answer_as_the_packets(path: str) -> None:
    assert is_test_path(path) == _prepare_case().is_test_file(path)


def test_conftest_and_plain_code() -> None:
    assert is_test_path("python/pyarrow/conftest.py")
    assert not is_test_path("airflow/hooks/dbapi_hook.py")
