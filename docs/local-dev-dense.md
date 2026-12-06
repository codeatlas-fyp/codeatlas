# Full semantic engine (opt-in, demo only)

This section belongs in `docs/local-dev.md` (branch `docs/local-dev-setup`); it is a separate
file only so the two branches do not both add that file. Move it there once both are merged.

> Demo configuration: not the evaluated V2 configuration (BM25 only). Gate profile provisional.

By default the worker image leaves out sentence-transformers and torch
(`scripts/docker_excludes.py`), so every evaluation ranks with BM25 only. The override
`docker-compose.dense.yml` builds a second worker image that includes them, so a **live**
sandbox evaluation can run the full semantic engine: BM25 + MiniLM + CodeT5+, fused with RRF
(k = 60), then the gate.

```powershell
docker compose --env-file .env.compose -f docker-compose.yml -f docker-compose.dense.yml up -d --build
```

Back to the default stack (the light worker image is used again):

```powershell
docker compose --env-file .env.compose up -d --build
```

## What it changes

- Only the worker: it is built with `CODEATLAS_DENSE=true` as image `codeatlas-worker-dense`,
  with `HF_HOME=/data/hf-cache` on a new `hf-cache` volume (owned by uid 10001). The api service
  keeps the light image.
- With `CODEATLAS_DENSE` unset or anything but `true`, the Dockerfile runs exactly the default
  `uv sync` commands (with `docker_excludes.py`); `tests/unit/test_deploy.py` pins this.
- Nothing else: model revisions (`analyze/model_registry.py`: MiniLM `1110a243...`, CodeT5+
  `d9f3a534...`), thresholds, the gate calibration and the fusion are unchanged.

## What stays BM25 only

- **Fixture mode.** The worker forces `bm25_only` for fixture evaluations, so the dense rankers
  only run for live evaluations (`tests/unit/test_worker_semantic_mode.py`).
- **Frozen and official runs.** `codeatlas collect-frozen` always runs BM25 only and is not
  changed. Frozen real cases keep showing "BM25 only: dense rankers did not run".

When a case's semantic run has a dense ranker in state `ok`, Trace links shows the note above.

## The one deviation from the lockfile (dense image only)

> Dense image only: torch 2.14.1+cpu from the PyTorch CPU index instead of the locked CUDA build
> of the same version; CPU-only inference, same model revisions.

`uv.lock` resolves torch 2.14.1 from PyPI, which on Linux is the CUDA 13 build (about 3.2 GB of
`nvidia-*` libraries plus 0.9 GB of `triton`). The dense build therefore:

1. syncs the lockfile without torch and the packages only torch's CUDA build needs
   (`scripts/docker_excludes.py --cpu-torch`: `torch`, `triton`, every `nvidia-*` and `cuda-*`);
   torch's own dependencies (sympy, networkx, filelock, jinja2, fsspec, setuptools,
   typing-extensions) are still installed from the lockfile;
2. installs the CPU wheel of the same torch version, pinned by URL and SHA-256 with
   `uv pip install --no-deps --require-hashes` (build args `TORCH_CPU_WHEEL`, `TORCH_CPU_SHA256`):
   - URL: `https://download-r2.pytorch.org/whl/cpu/torch-2.14.1%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl`
   - SHA-256: `5a6363570c753812540a05eb82380e329469cbe668643e88111414c12627711f`
3. runs uv with `UV_NO_CACHE=1`, so no download cache is left in the image.

The lockfile, the default image's commands, model revisions, thresholds, the gate calibration and
the fusion are unchanged. `tests/unit/test_deploy.py` pins the default commands, the excludes, and
that the wheel URL is the CPU build of the version in `uv.lock`.

## Size and first run (measured 6 Dec 2026, Windows Docker Desktop, CPU only)

| | |
|---|---|
| Light worker image (`codeatlas-worker`) | 850 MB |
| Dense worker image (`codeatlas-worker-dense`) | 2.24 GB (18.9 GB with the locked CUDA build and the uv cache) |
| Dense image build | about 15 minutes (mostly downloads) |
| Model download into `hf-cache` | 1.3 GB in total |
| First load, MiniLM (download + load) | about 2.5 minutes; 8 s once cached |
| First load, CodeT5+ (download + load) | 68 s; 5 s once cached |

In the image: `torch.__version__` is `2.14.1+cpu`, `torch.cuda.is_available()` is false, and no
`nvidia-*`, `cuda-*` or `triton` package is installed.

The models are downloaded on the first live evaluation (or on first load), at the pinned
revisions, and kept in the `hf-cache` volume.
