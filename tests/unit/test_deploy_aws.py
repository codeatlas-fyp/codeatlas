"""AWS EC2 continuous deployment (docs/deploy-aws.md).

Covers the deploy workflow (CI first, pinned SSH host key, exact commit, live smoke test), the
Compose override the server uses, and scripts/deploy_aws.sh run for real against a throwaway git
remote with a stub `docker` that records what it was asked to do.
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
SCRIPT = ROOT / "scripts" / "deploy_aws.sh"
OVERRIDE = ROOT / "deploy" / "aws" / "docker-compose.aws.yml"

needs_bash = pytest.mark.skipif(
    os.name == "nt" or shutil.which("bash") is None or shutil.which("git") is None,
    reason="runs the bash deploy script; Linux/macOS (CI) only",
)


def _yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _on(workflow: dict[str, Any]) -> Any:
    # PyYAML reads the bare key `on` as the boolean True.
    return workflow.get("on", workflow.get(True))


# --- workflow -----------------------------------------------------------------------------


def test_ci_workflow_can_be_called_by_the_deploy_workflow() -> None:
    triggers = _on(_yaml(WORKFLOWS / "ci.yml"))
    assert "workflow_call" in triggers
    # The existing triggers are unchanged.
    assert triggers["pull_request"] == {"branches": ["develop", "main"]}
    assert triggers["push"] == {"branches": ["develop"]}


def test_deploy_runs_only_after_the_whole_ci_workflow() -> None:
    workflow = _yaml(WORKFLOWS / "deploy-aws.yml")
    jobs = workflow["jobs"]
    assert jobs["ci"]["uses"] == "./.github/workflows/ci.yml"
    assert jobs["deploy"]["needs"] == "ci"
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"] == {"group": "deploy-aws", "cancel-in-progress": False}


def test_deploy_triggers_on_the_configured_branch_or_by_hand() -> None:
    workflow = _yaml(WORKFLOWS / "deploy-aws.yml")
    triggers = _on(workflow)
    assert "workflow_dispatch" in triggers
    assert "feature/react-foundation" in triggers["push"]["branches"]
    condition = workflow["jobs"]["ci"]["if"]
    assert "vars.AWS_DEPLOY_BRANCH" in condition and "workflow_dispatch" in condition


def test_deploy_pins_the_host_key_and_ships_the_exact_commit() -> None:
    steps = _yaml(WORKFLOWS / "deploy-aws.yml")["jobs"]["deploy"]["steps"]
    by_name = {step.get("name"): step for step in steps}
    ssh = by_name["Deploy this commit on the server"]["run"]
    assert "StrictHostKeyChecking=yes" in ssh and "BatchMode=yes" in ssh
    assert '"$GITHUB_SHA" < scripts/deploy_aws.sh' in ssh
    smoke = by_name["Smoke test the live site"]["run"]
    assert '--commit "${{ github.sha }}"' in smoke
    assert by_name["Smoke test the live site"]["env"]["SMOKE_PASSWORD"] == (
        "${{ secrets.AWS_WEB_PASSWORD }}"
    )
    assert by_name["Remove the SSH key"]["if"] == "always()"


def test_deploy_workflow_never_prints_a_secret() -> None:
    text = (WORKFLOWS / "deploy-aws.yml").read_text(encoding="utf-8")
    for line in text.splitlines():
        if "secrets." in line:
            # Secrets only ever reach steps through env:, never inline in a run script.
            assert line.strip().split(":", 1)[0].isupper(), line


# --- compose override ---------------------------------------------------------------------


def test_aws_override_adds_only_commit_label_proxy_trust_and_caddy() -> None:
    override = _yaml(OVERRIDE)
    services = override["services"]
    assert set(services) == {"migrate", "api", "worker", "caddy"}
    for name in ("migrate", "api", "worker"):
        assert services[name]["build"] == {
            "context": ".",
            "args": {"GIT_SHA": "${GIT_SHA:-unknown}"},
        }
    assert services["api"]["environment"] == {"FORWARDED_ALLOW_IPS": "*"}
    assert "environment" not in services["worker"] and "environment" not in services["migrate"]
    caddy = services["caddy"]
    assert caddy["ports"] == ["80:80", "443:443"]
    assert "./deploy/aws/Caddyfile:/etc/caddy/Caddyfile:ro" in caddy["volumes"]
    assert override["volumes"] == {"caddy-data": None, "caddy-config": None}


def test_caddyfile_proxies_the_api_for_the_configured_site() -> None:
    text = (ROOT / "deploy" / "aws" / "Caddyfile").read_text(encoding="utf-8")
    assert "{$CODEATLAS_SITE} {" in text and "reverse_proxy api:8000" in text


def test_env_example_holds_no_values_for_secrets() -> None:
    lines = (ROOT / "deploy" / "aws" / "env.aws.example").read_text(encoding="utf-8").splitlines()
    values = dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))
    for secret in ("POSTGRES_PASSWORD", "CODEATLAS_CREDENTIAL_KEY", "CODEATLAS_WEB_PASSWORD"):
        assert values[secret] == ""


# --- deploy script, run for real ----------------------------------------------------------


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def server(tmp_path: Path) -> dict[str, Any]:
    """A fake server: a git remote with two commits, a clone at the first, an env file, and a
    stub docker on PATH that logs each call with the GIT_SHA it saw."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    _git(origin, "config", "user.email", "t@example.invalid")
    _git(origin, "config", "user.name", "t")
    (origin / "docker-compose.yml").write_text("services: {}\n")
    _git(origin, "add", ".")
    _git(origin, "commit", "-q", "-m", "one")
    first = _git(origin, "rev-parse", "HEAD")
    (origin / "file.txt").write_text("two\n")
    _git(origin, "add", ".")
    _git(origin, "commit", "-q", "-m", "two")
    second = _git(origin, "rev-parse", "HEAD")

    app = tmp_path / "codeatlas"
    subprocess.run(["git", "clone", "-q", str(origin), str(app)], check=True)
    _git(app, "checkout", "-q", "--detach", first)

    env_file = tmp_path / "env.aws"
    env_file.write_text("CODEATLAS_SITE=example.invalid\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "docker.log"
    docker = bin_dir / "docker"
    docker.write_text(f'#!/usr/bin/env bash\necho "GIT_SHA=${{GIT_SHA:-}} $*" >> "{log}"\n')
    docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "CODEATLAS_APP_DIR": str(app),
        "CODEATLAS_ENV_FILE": str(env_file),
    }
    return {
        "app": app,
        "first": first,
        "second": second,
        "env": env,
        "log": log,
        "env_file": env_file,
    }


def _deploy(server: dict[str, Any], sha: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), sha], env=server["env"], capture_output=True, text=True
    )


@needs_bash
def test_deploy_script_checks_out_the_commit_and_rebuilds_with_its_sha(
    server: dict[str, Any],
) -> None:
    result = _deploy(server, server["second"])
    assert result.returncode == 0, result.stderr
    assert _git(server["app"], "rev-parse", "HEAD") == server["second"]
    calls = server["log"].read_text().splitlines()
    up = (
        f"GIT_SHA={server['second']} compose --env-file {server['env_file']} "
        "-f docker-compose.yml -f deploy/aws/docker-compose.aws.yml up -d --build --remove-orphans"
    )
    assert calls[0] == up
    assert calls[1] == f"GIT_SHA={server['second']} image prune -f"
    assert calls[2].endswith(" ps")
    # Nothing that could delete data.
    assert not any("volume" in c or " down" in c or "system prune" in c for c in calls)
    assert f"previous {server['first']}" in result.stdout


@needs_bash
@pytest.mark.parametrize("bad", ["", "main", "abc123", "A" * 40, "0" * 39])
def test_deploy_script_refuses_anything_but_a_full_sha(server: dict[str, Any], bad: str) -> None:
    result = _deploy(server, bad)
    assert result.returncode == 2
    assert not server["log"].exists()
    assert _git(server["app"], "rev-parse", "HEAD") == server["first"]


@needs_bash
def test_deploy_script_refuses_a_commit_that_is_not_on_origin(server: dict[str, Any]) -> None:
    result = _deploy(server, "1" * 40)
    assert result.returncode == 3 and "not on origin" in result.stderr
    assert not server["log"].exists()


@needs_bash
def test_deploy_script_refuses_when_tracked_files_were_edited(server: dict[str, Any]) -> None:
    (server["app"] / "docker-compose.yml").write_text("services: {edited: {}}\n")
    result = _deploy(server, server["second"])
    assert result.returncode == 3 and "changed on the server" in result.stderr
    assert not server["log"].exists()
    assert _git(server["app"], "rev-parse", "HEAD") == server["first"]


@needs_bash
def test_deploy_script_needs_the_env_file(server: dict[str, Any]) -> None:
    server["env_file"].unlink()
    result = _deploy(server, server["second"])
    assert result.returncode == 2 and "no env file" in result.stderr
