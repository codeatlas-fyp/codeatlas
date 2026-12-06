"""Print the `uv sync` flags that leave sentence-transformers and its stack out of the image.

The web server only reads stored bundles: semantic scores are frozen inside them, so the
server never loads an embedding model. sentence-transformers pulls torch and the CUDA
libraries (several GB). This script reads uv.lock and prints `--no-install-package X` for
every package that is needed *only* through sentence-transformers, so the list stays
correct when teammates add or upgrade dependencies. The lockfile itself is never changed.

Usage (inside the Dockerfile):  uv sync --locked --no-dev $(python scripts/docker_excludes.py)
"""

import sys
import tomllib
from pathlib import Path

PROJECT = "codeatlas"
HEAVY = "sentence-transformers"


def dependency_graph(lock: dict[str, object]) -> dict[str, set[str]]:
    """Package name -> names it depends on, including the packages behind requested extras."""
    packages = {p["name"]: p for p in lock["package"]}  # type: ignore[attr-defined]
    graph: dict[str, set[str]] = {}
    for name, package in packages.items():
        edges: set[str] = set()
        for dep in package.get("dependencies", []):
            edges.add(dep["name"])
            optional = packages.get(dep["name"], {}).get("optional-dependencies", {})
            for extra in dep.get("extra", []):
                edges.update(d["name"] for d in optional.get(extra, []))
        graph[name] = edges
    return graph


def reachable(graph: dict[str, set[str]], start: str, skip: str | None = None) -> set[str]:
    seen: set[str] = set()
    stack = [start]
    while stack:
        for dep in graph.get(stack.pop(), set()):
            if dep != skip and dep not in seen:
                seen.add(dep)
                stack.append(dep)
    return seen


def excluded_packages(lock_path: Path) -> list[str]:
    graph = dependency_graph(tomllib.loads(lock_path.read_text(encoding="utf-8")))
    return sorted(reachable(graph, PROJECT) - reachable(graph, PROJECT, skip=HEAVY))


TORCH = "torch"
CUDA_PREFIXES = ("nvidia-", "cuda-")
CUDA_NAMES = ("triton",)


def is_cuda(name: str) -> bool:
    return name.startswith(CUDA_PREFIXES) or name in CUDA_NAMES


def cpu_torch_excludes(lock_path: Path) -> list[str]:
    """torch and every package needed only through torch's CUDA dependencies.

    For the opt-in dense image, which installs the CPU build of the same torch version from the
    PyTorch CPU index instead. torch's other dependencies (sympy, networkx, filelock, jinja2,
    fsspec, ...) are still installed from the lockfile.
    """
    graph = dependency_graph(tomllib.loads(lock_path.read_text(encoding="utf-8")))
    everything = reachable(graph, PROJECT)
    without_cuda = {**graph, TORCH: {d for d in graph.get(TORCH, set()) if not is_cuda(d)}}
    kept = reachable(without_cuda, PROJECT)
    return sorted((everything - kept) | {TORCH})


def main(argv: list[str]) -> int:
    """`docker_excludes.py [uv.lock]`: the default image's excludes (sentence-transformers stack).

    `docker_excludes.py --cpu-torch [uv.lock]`: the dense image's excludes (torch's CUDA build).
    """
    args = [a for a in argv[1:] if not a.startswith("--")]
    lock_path = Path(args[0]) if args else Path("uv.lock")
    names = (
        cpu_torch_excludes(lock_path) if "--cpu-torch" in argv[1:] else excluded_packages(lock_path)
    )
    print(" ".join(f"--no-install-package {name}" for name in names))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
