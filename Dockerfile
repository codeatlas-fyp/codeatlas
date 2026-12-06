# Build the application separately so the runtime contains no Node toolchain.
FROM node:24-alpine AS application-build
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# CodeAtlas API, worker, and web application image.
# Built and pushed by .github/workflows/cd.yml; built and smoke-tested on every PR by ci.yml.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

# Set by the workflow: the commit SHA this image was built from (shown on /health).
ARG GIT_SHA=unknown
# Opt-in, demo only (docker-compose.dense.yml): "true" also installs sentence-transformers and
# torch so a live evaluation can run MiniLM and CodeT5+. Any other value builds the default image
# with exactly the default commands below. Frozen and official runs stay BM25 only either way.
ARG CODEATLAS_DENSE=false
# Dense image only: the CPU build of the locked torch version, pinned by URL and SHA-256. uv.lock
# resolves torch from PyPI, which on Linux is the CUDA build (about 5 GB of nvidia-* libraries).
ARG TORCH_CPU_WHEEL=https://download-r2.pytorch.org/whl/cpu/torch-2.14.1%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl
ARG TORCH_CPU_SHA256=5a6363570c753812540a05eb82380e329469cbe668643e88111414c12627711f

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# Dependencies first so this layer stays cached across code changes. Dense model
# dependencies are excluded; the worker reports their unavailability and uses the
# configured semantic fallback rather than producing dense-model results.
COPY pyproject.toml uv.lock README.md ./
COPY scripts/docker_excludes.py ./scripts/
RUN if [ "$CODEATLAS_DENSE" = "true" ]; then \
        UV_NO_CACHE=1 uv sync --locked --no-dev --no-install-project $(python scripts/docker_excludes.py --cpu-torch uv.lock); \
    else \
        uv sync --locked --no-dev --no-install-project $(python scripts/docker_excludes.py uv.lock); \
    fi

COPY src ./src
COPY --from=application-build /frontend/dist ./src/codeatlas/web/static/application
COPY migrations ./migrations
COPY alembic.ini ./
COPY tests/fixtures ./tests/fixtures
COPY config ./config
RUN if [ "$CODEATLAS_DENSE" = "true" ]; then \
        UV_NO_CACHE=1 uv sync --locked --no-dev $(python scripts/docker_excludes.py --cpu-torch uv.lock) \
        && printf 'torch @ %s --hash=sha256:%s\n' "$TORCH_CPU_WHEEL" "$TORCH_CPU_SHA256" > /tmp/torch-cpu.txt \
        && UV_NO_CACHE=1 uv pip install --no-deps --require-hashes -r /tmp/torch-cpu.txt \
        && rm /tmp/torch-cpu.txt; \
    else \
        uv sync --locked --no-dev $(python scripts/docker_excludes.py uv.lock); \
    fi

# Seed the default store with the bundled sandbox evaluations. A mounted volume
# can replace this directory; an existing volume must be seeded separately.
COPY deploy/bundles /data/bundles

# Run as a non-root user; the data directory remains writable for new bundles.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin codeatlas
RUN mkdir -p /data/bundles /data/repo-cache && chown -R codeatlas:codeatlas /data
# Dense image only: the Hugging Face cache volume mounts here and must belong to uid 10001.
RUN if [ "$CODEATLAS_DENSE" = "true" ]; then \
        mkdir -p /data/hf-cache && chown codeatlas:codeatlas /data/hf-cache; \
    fi

ENV PATH="/app/.venv/bin:$PATH" \
    CODEATLAS_BUNDLE_DIR=/data/bundles \
    CODEATLAS_REPO_CACHE_DIR=/data/repo-cache \
    CODEATLAS_COMMIT=$GIT_SHA \
    PORT=8000

LABEL org.opencontainers.image.title="codeatlas" \
      org.opencontainers.image.description="CodeAtlas: Jira-to-GitHub traceability web service" \
      org.opencontainers.image.source="https://github.com/codeatlas-fyp/codeatlas" \
      org.opencontainers.image.revision=$GIT_SHA

USER codeatlas
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT', '8000')}/health\", timeout=4)"]

# Hosts such as Render pass the port in $PORT, so the shell form expands it.
CMD ["sh", "-c", "exec uvicorn codeatlas.api.app:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
