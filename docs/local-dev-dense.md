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

## Size and first run (measured 6 Dec 2026, Windows Docker Desktop, CPU only)

| | |
|---|---|
| Light worker image (`codeatlas-worker`) | 850 MB |
| Dense worker image (`codeatlas-worker-dense`) | 18.9 GB |
| Dense image build | about 28 minutes |
| Model download into `hf-cache` | 1.3 GB in total |
| First load, MiniLM (download + load) | about 2.5 minutes; 9 s once cached |
| First load, CodeT5+ (download + load) | 68 s |

`uv.lock` resolves torch 2.14.1 from PyPI, which on Linux is the CUDA 13 build: the image holds
about 3.2 GB of `nvidia-*` libraries and 1.2 GB of torch. The worker runs on the CPU
(`torch.cuda.is_available()` is false in the container). The lockfile was not changed to switch
to CPU-only wheels; that needs a team decision.

The models are downloaded on the first live evaluation (or on first load), at the pinned
revisions, and kept in the `hf-cache` volume.
