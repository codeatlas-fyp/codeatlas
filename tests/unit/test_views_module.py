"""The view models moved from `codeatlas.web.views` to `codeatlas.views` (plan A1).

The Jinja pages must render exactly what they rendered before, so the old module re-exports the
very same objects, and the new package never imports the Jinja layer.
"""

import ast
from pathlib import Path

import codeatlas.views as shared
import codeatlas.web.views as legacy

SRC = Path(__file__).parents[2] / "src" / "codeatlas"


def test_web_views_reexports_the_same_objects() -> None:
    assert legacy.__all__ == shared.__all__
    for name in shared.__all__:
        assert getattr(legacy, name) is getattr(shared, name), name


def test_shared_views_never_import_web() -> None:
    for path in (SRC / "views").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("codeatlas.web"), path
            elif isinstance(node, ast.Import):
                assert not any(a.name.startswith("codeatlas.web") for a in node.names), path
