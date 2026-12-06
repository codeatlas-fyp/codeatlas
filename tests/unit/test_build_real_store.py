"""scripts/build-real-store.ps1: the demo store stays out of the repo and off official runs."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "build-real-store.ps1"
SHELL = shutil.which("pwsh") or shutil.which("powershell")


def _text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_c9_version_is_required_with_no_default() -> None:
    assert "[Parameter(Mandatory = $true)][string]$C9Version," in _text()


def test_readme_says_it_is_not_the_official_run() -> None:
    assert (
        "Demo/readiness store for the UI only. NOT the official V2 run. "
        "Must not feed any run record, score or decision."
    ) in _text()


def test_collect_frozen_flags() -> None:
    text = _text()
    for flag in (
        "--frozen-history",
        "--cutoff-criteria",
        "--criteria-extractor $CriteriaExtractor",
        "--c9-rule-version $C9Version",
    ):
        assert flag in text
    assert "[string]$CriteriaExtractor = 'criteria@0.2.1'" in text
    assert "$_.Name -ne 'AF-D01'" in text


def test_cli_stderr_does_not_stop_the_build() -> None:
    text = _text()
    call = text.index("$output = & uv run codeatlas collect-frozen")
    assert text.rfind("$ErrorActionPreference = 'Continue'", 0, call) > text.rfind(
        "$ErrorActionPreference = 'Stop'", 0, call
    )


def test_copy_to_compose_uses_the_compose_env_file() -> None:
    assert 'docker compose --env-file .env.compose cp $folder.FullName "api:/data/bundles/' in (
        _text()
    )


def test_paths_do_not_depend_on_a_windows_drive() -> None:
    # The -EvalRepo default is on D:\; Join-Path on a missing drive aborts before the -Out checks
    # (Linux CI runners have PowerShell but no D: drive), and the inside-repo check must compare
    # with one separator style.
    text = _text()
    assert "Join-Path $EvalRepo" not in text
    assert "[System.IO.Path]::Combine($EvalRepo, 'eval', 'cases')" in text
    assert ".Replace('\\', '/') + '/'" in text


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    assert SHELL is not None
    return subprocess.run(
        [SHELL, "-NoProfile", "-NonInteractive", "-File", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


@pytest.mark.skipif(SHELL is None, reason="PowerShell is not installed")
@pytest.mark.parametrize(
    ("out", "reason"),
    [
        (str(ROOT / "demo-store"), "inside the codeatlas repository"),
        ("{tmp}/runs/demo", "'runs' folder in its path"),
        ("{tmp}/run/demo", "'run' folder in its path"),
        ("{tmp}/stores", "'stores' folder in its path"),
    ],
)
def test_refuses_an_out_path_used_by_official_runs(tmp_path: Path, out: str, reason: str) -> None:
    result = _run("-C9Version", "6", "-Out", out.format(tmp=tmp_path))
    assert result.returncode == 3
    assert reason in result.stdout
    assert not (Path(out.format(tmp=tmp_path)) / "DEMO_STORE_README.txt").exists()


@pytest.mark.skipif(SHELL is None, reason="PowerShell is not installed")
def test_refuses_a_store_that_holds_a_stores_folder(tmp_path: Path) -> None:
    (tmp_path / "demo" / "stores").mkdir(parents=True)
    result = _run("-C9Version", "6", "-Out", str(tmp_path / "demo"))
    assert result.returncode == 3
    assert "contains a 'stores' folder" in result.stdout


@pytest.mark.skipif(SHELL is None, reason="PowerShell is not installed")
def test_refuses_to_build_into_a_store_that_holds_bundles(tmp_path: Path) -> None:
    (tmp_path / "out" / ("a" * 64)).mkdir(parents=True)
    result = _run("-C9Version", "6", "-Out", str(tmp_path / "out"))
    assert result.returncode == 3
    assert "already holds 1 bundle folder(s)" in result.stdout
    assert not (tmp_path / "out" / "DEMO_STORE_README.txt").exists()


@pytest.mark.skipif(SHELL is None, reason="PowerShell is not installed")
def test_stops_on_a_case_without_sources(tmp_path: Path) -> None:
    (tmp_path / "eval" / "eval" / "cases" / "AF-01").mkdir(parents=True)
    result = _run(
        "-C9Version", "6", "-EvalRepo", str(tmp_path / "eval"), "-Out", str(tmp_path / "out")
    )
    assert result.returncode == 3
    assert "AF-01 has no sources\\ folder" in result.stdout
