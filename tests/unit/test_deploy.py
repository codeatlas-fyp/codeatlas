"""CD helpers (spec §12): the smoke test used after every deploy, and the image slimming list.

The smoke test runs here against a real uvicorn server on 127.0.0.1, so the exact script CD
uses on the live site is proven to pass on a good build and to fail on a bad one.
"""

import importlib.util
import json
import shutil
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest
import uvicorn
from pydantic import SecretStr

from codeatlas import __version__
from codeatlas.api.app import create_app
from codeatlas.api.settings import WebSettings

ROOT = Path(__file__).parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "bundles"


def _load(name: str) -> ModuleType:
    # scripts/ is not a package, so load the file directly.
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


smoke = _load("smoke_test")
excludes = _load("docker_excludes")


def _serve(settings: WebSettings) -> Iterator[str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(settings), log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started, "uvicorn did not start"
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()


@pytest.fixture
def react_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A stand-in React index, so /app answers as it does in the built image."""
    from codeatlas.web import pages

    static = tmp_path / "static"
    (static / "application").mkdir(parents=True)
    (static / "application" / "index.html").write_text(
        '<!doctype html><title>CodeAtlas</title><div id="root"></div>', encoding="utf-8"
    )
    monkeypatch.setattr(pages, "STATIC_DIR", static)


@pytest.fixture
def live_url(react_build: None) -> Iterator[str]:
    yield from _serve(WebSettings(bundle_dir=FIXTURES, commit="abc1234"))


@pytest.fixture
def auth_url(react_build: None) -> Iterator[str]:
    yield from _serve(
        WebSettings(bundle_dir=FIXTURES, web_user="demo", web_password=SecretStr("demo-pass-123"))
    )


def test_smoke_passes_on_a_good_build(live_url: str) -> None:
    passed = smoke.run(smoke.Client(live_url), __version__, "abc1234", attempts=3, delay=0.1)
    assert any("replay" in line for line in passed)
    assert any("/health ok" in line for line in passed)
    assert "/ redirects to the application" in passed
    assert "/app serves the React application" in passed
    assert "classic case list page renders with security headers" in passed


def test_smoke_main_exit_codes(live_url: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert smoke.main([live_url, "--version", __version__, "--attempts", "3"]) == 0
    assert "Smoke test passed" in capsys.readouterr().out
    assert smoke.main([live_url, "--version", "9.9.9", "--attempts", "3"]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_smoke_fails_when_commit_differs(live_url: str) -> None:
    with pytest.raises(smoke.SmokeError, match="commit"):
        smoke.run(smoke.Client(live_url), expect_commit="someothersha", attempts=3, delay=0.1)


def test_smoke_with_basic_auth(auth_url: str) -> None:
    good = smoke.Client(auth_url, user="demo", password="demo-pass-123")
    passed = smoke.run(good, attempts=3, delay=0.1)
    assert any("401" in line for line in passed)
    bad = smoke.Client(auth_url, user="demo", password="wrong")
    with pytest.raises(smoke.SmokeError, match="/api/cases gave HTTP 401"):
        smoke.run(bad, attempts=3, delay=0.1)


def test_smoke_fails_on_tampered_bundle(tmp_path: Path) -> None:
    root = tmp_path / "bundles"
    shutil.copytree(FIXTURES, root)
    for bundle_dir in root.iterdir():
        bundle_file = bundle_dir / "bundle.json"
        bundle_file.write_bytes(bundle_file.read_bytes().replace(b'"', b"'", 1))
    for url in _serve(WebSettings(bundle_dir=root)):
        with pytest.raises(smoke.SmokeError, match="integrity"):
            smoke.run(smoke.Client(url), attempts=3, delay=0.1)


def test_smoke_reports_unreachable_server(capsys: pytest.CaptureFixture[str]) -> None:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()  # nothing listens on this port now
    code = smoke.main([f"http://127.0.0.1:{port}", "--attempts", "2", "--delay", "0.05"])
    assert code == 1
    assert "never returned 200" in capsys.readouterr().out


def test_smoke_refuses_non_http_urls() -> None:
    with pytest.raises(smoke.SmokeError, match="non-HTTP"):
        smoke.Client("file:///etc").get("/passwd")


def test_image_leaves_out_only_the_embedding_stack() -> None:
    names = set(excludes.excluded_packages(ROOT / "uv.lock"))
    assert {"sentence-transformers", "torch"} <= names
    # Everything the web service imports must stay in the image.
    for needed in ("fastapi", "uvicorn", "jinja2", "pydantic", "numpy", "rank-bm25", "orjson"):
        assert needed not in names, needed


def test_excludes_cli_prints_uv_flags(capsys: pytest.CaptureFixture[str]) -> None:
    assert excludes.main(["docker_excludes.py", str(ROOT / "uv.lock")]) == 0
    out = capsys.readouterr().out
    assert "--no-install-package torch" in out
    assert "jinja2" not in out


class _FakeEvaluationClient:
    """Stands in for the HTTP client: records requests and answers like the API and worker."""

    def __init__(self, final: str = "succeeded", match: bool = True) -> None:
        self.final = final
        self.match = match
        self.sent: list[tuple[str, str]] = []
        self.polls = 0

    def send(self, method: str, path: str, body: object = None, auth: bool = True) -> object:
        self.sent.append((method, path))
        if path == "/api/project-config":
            return smoke.Response(200, {}, b"{}")
        return smoke.Response(202, {}, b'{"id": "job-1", "status": "queued"}')

    def get(self, path: str, auth: bool = True) -> object:
        self.sent.append(("GET", path))
        if path.endswith("/replay"):
            body = {"match": self.match, "refused": False, "message": "differs"}
            return smoke.Response(200, {}, json.dumps(body).encode())
        self.polls += 1
        status = "running" if self.polls < 2 else self.final
        body = {
            "status": status,
            "stage": "evaluate",
            "verdict": "UNKNOWN",
            "bundle_hash": "ab" * 32,
        }
        return smoke.Response(200, {}, json.dumps(body).encode())


def test_smoke_evaluation_waits_for_the_worker_and_replays_the_new_bundle() -> None:
    client = _FakeEvaluationClient()
    passed = smoke.evaluate(client, 1, fixture_project=True, timeout=5, poll=0)
    assert client.sent[:2] == [("PUT", "/api/project-config"), ("POST", "/api/evaluations")]
    assert ("GET", "/api/evaluations/job-1/replay") in client.sent
    assert client.polls == 2
    assert any("worker completed job-1" in line for line in passed)
    assert any("reproduces verdict UNKNOWN" in line for line in passed)


def test_smoke_evaluation_fails_when_the_worker_fails() -> None:
    with pytest.raises(smoke.SmokeError, match="worker running"):
        smoke.evaluate(_FakeEvaluationClient(final="failed"), 1, timeout=5, poll=0)


def test_smoke_evaluation_fails_when_the_new_bundle_does_not_replay() -> None:
    with pytest.raises(smoke.SmokeError, match="did not match"):
        smoke.evaluate(_FakeEvaluationClient(match=False), 1, timeout=5, poll=0)


def test_image_context_keeps_the_example_config_the_dockerfile_copies() -> None:
    # The Dockerfile copies config/ for the example evaluation profiles; .dockerignore must
    # leave the example files in the build context or `COPY config ./config` fails.
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "COPY config ./config" in (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "config" not in lines
    assert "!config/*.example.*" in lines
    assert (ROOT / "config" / "evaluation_profiles.example.json").is_file()


# --- opt-in dense worker (UI audit Part 5) -----------------------------------------------------

DEFAULT_SYNCS = (
    "uv sync --locked --no-dev --no-install-project $(python scripts/docker_excludes.py uv.lock)",
    "uv sync --locked --no-dev $(python scripts/docker_excludes.py uv.lock)",
)


def _run_blocks() -> list[str]:
    """Each RUN instruction of the Dockerfile, continuation lines joined."""
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8").replace("\\\n", " ")
    return [" ".join(line.split()) for line in text.splitlines() if line.startswith("RUN ")]


def _command(block: str, dense: str) -> str:
    """The shell command a RUN block runs for a CODEATLAS_DENSE value (its if/else branch)."""
    prefix = 'RUN if [ "$CODEATLAS_DENSE" = "true" ]; then '
    if not block.startswith(prefix):
        return block.removeprefix("RUN ")
    then, _, rest = block.removeprefix(prefix).partition("; else ")
    then = then.removesuffix("; fi")  # a block without an else branch
    other = rest.removesuffix("; fi") if rest else ""
    return (then if dense == "true" else other).strip().rstrip(";")


def test_dense_build_argument_defaults_to_off() -> None:
    lines = (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
    assert "ARG CODEATLAS_DENSE=false" in lines


@pytest.mark.parametrize("value", ["false", "", "yes", "TRUE"])
def test_default_build_runs_exactly_the_default_uv_sync_commands(value: str) -> None:
    syncs = [_command(b, value) for b in _run_blocks() if "uv sync" in b]
    assert syncs == list(DEFAULT_SYNCS)  # docker_excludes keeps the embedding stack out
    assert all("hf-cache" not in _command(b, value) for b in _run_blocks())


CPU_EXCLUDES = "$(python scripts/docker_excludes.py --cpu-torch uv.lock)"


def test_dense_build_installs_the_embedding_stack_with_cpu_torch_and_no_cache() -> None:
    blocks = _run_blocks()
    syncs = [_command(b, "true") for b in blocks if "uv sync" in b]
    assert syncs[0] == (
        f"UV_NO_CACHE=1 uv sync --locked --no-dev --no-install-project {CPU_EXCLUDES}"
    )
    # The pinned CPU wheel goes in after the last sync, so no later sync puts the CUDA build back.
    assert syncs[1] == (
        f"UV_NO_CACHE=1 uv sync --locked --no-dev {CPU_EXCLUDES} "
        '&& printf \'torch @ %s --hash=sha256:%s\\n\' "$TORCH_CPU_WHEEL" "$TORCH_CPU_SHA256" '
        "> /tmp/torch-cpu.txt "
        "&& UV_NO_CACHE=1 uv pip install --no-deps --require-hashes -r /tmp/torch-cpu.txt "
        "&& rm /tmp/torch-cpu.txt"
    )
    assert "mkdir -p /data/hf-cache && chown codeatlas:codeatlas /data/hf-cache" in [
        _command(b, "true") for b in blocks
    ]


def test_dense_torch_wheel_is_the_cpu_build_of_the_locked_version_pinned_by_hash() -> None:
    import re
    import tomllib

    lines = (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
    wheel = next(x for x in lines if x.startswith("ARG TORCH_CPU_WHEEL=")).split("=", 1)[1]
    digest = next(x for x in lines if x.startswith("ARG TORCH_CPU_SHA256=")).split("=", 1)[1]
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked = next(p["version"] for p in lock["package"] if p["name"] == "torch")
    assert wheel == (
        "https://download-r2.pytorch.org/whl/cpu/"
        f"torch-{locked}%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl"
    )
    assert re.fullmatch(r"[0-9a-f]{64}", digest)


def test_cpu_torch_excludes_only_torch_and_its_cuda_packages() -> None:
    names = excludes.cpu_torch_excludes(ROOT / "uv.lock")
    assert "torch" in names
    assert all(n == "torch" or excludes.is_cuda(n) for n in names)
    assert {"triton", "nvidia-cublas", "nvidia-cudnn-cu13", "cuda-toolkit"} <= set(names)
    # torch's own dependencies stay installed from the lockfile.
    for kept in ("sympy", "networkx", "filelock", "jinja2", "fsspec", "typing-extensions"):
        assert kept not in names
    assert "sentence-transformers" not in names and "transformers" not in names


def test_excludes_cli_cpu_torch_mode(capsys: pytest.CaptureFixture[str]) -> None:
    assert excludes.main(["docker_excludes.py", "--cpu-torch", str(ROOT / "uv.lock")]) == 0
    printed = capsys.readouterr().out.split()
    assert printed[::2] == ["--no-install-package"] * (len(printed) // 2)
    assert printed[1::2] == excludes.cpu_torch_excludes(ROOT / "uv.lock")


def test_dense_compose_override_changes_only_the_worker() -> None:
    import yaml

    base = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    dense = yaml.safe_load((ROOT / "docker-compose.dense.yml").read_text(encoding="utf-8"))
    assert set(dense) == {"services", "volumes"}
    assert set(dense["services"]) == {"worker"}
    worker = dense["services"]["worker"]
    assert worker == {
        "build": {"context": ".", "args": {"CODEATLAS_DENSE": "true"}},
        "image": "codeatlas-worker-dense",
        "environment": {"HF_HOME": "/data/hf-cache"},
        "volumes": ["hf-cache:/data/hf-cache"],
    }
    assert dense["volumes"] == {"hf-cache": None}
    # The default stack is untouched: no dense argument, cache or HF_HOME anywhere in it.
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "CODEATLAS_DENSE" not in text and "hf-cache" not in text and "HF_HOME" not in text
    assert base["services"]["api"]["build"] == "."


def test_smoke_timeout_option_sets_the_per_request_timeout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[float] = []

    def fake_run(client: object, *args: object) -> list[str]:
        seen.append(client.timeout)  # type: ignore[attr-defined]
        return ["ok"]

    monkeypatch.setattr(smoke, "run", fake_run)
    assert smoke.main(["http://127.0.0.1:9", "--timeout", "60"]) == 0
    assert smoke.main(["http://127.0.0.1:9"]) == 0
    assert seen == [60.0, 15.0]
