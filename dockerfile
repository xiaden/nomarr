# ----------------------------------------------------------------------
#  Nomarr - Audio auto-tagging (GPU-enabled)
#  Fast build using pre-built base image
# ----------------------------------------------------------------------
# Use pre-built base image with all heavy dependencies
# Build base with: docker build -f dockerfile.base -t ghcr.io/xiaden/nomarr-base:latest .
ARG BASE_TAG=latest

# ----------------------------------------------------------------------
#  Web UI builder stage (Node 24)
#  Reproducible: npm ci from the committed lockfile, then a production
#  build of ui/ (type-check + vite build to ui/dist), copied into the
#  runtime image below so built output is never committed to git.
#  Mirrors the frontend-checks.yml CI gate.
# ----------------------------------------------------------------------
FROM node:26 AS ui-builder

WORKDIR /build/ui

# Install from the lockfile first (layer-cached unless the lockfile changes)
COPY ui/package.json ui/package-lock.json ./
RUN npm ci

# The rest of the source for `npm run build`, which first generates the API
# types (src/lib/api-schema.d.ts) from the committed openapi.json, so no
# backend is needed here.
COPY ui/index.html ui/tsconfig.json ui/vite.config.ts ui/openapi.json ./
COPY ui/src ./src

RUN npm run build

# ----------------------------------------------------------------------
#  Fused pipeline graphs (build stage)
#  build_resources/models/{effnet,musicnn}/pipeline/ are derived from the
#  committed Essentia models, so they are made here and never committed
#  (scripts/tools/build_pipeline_models.py). The `build` dependency group
#  (onnx) is installed only in this stage; prod copies the finished graphs
#  and carries no onnx.
# ----------------------------------------------------------------------
FROM ghcr.io/xiaden/nomarr-base:${BASE_TAG} AS pipelines
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/build:/usr/local/lib/python3/dist-packages
WORKDIR /build
COPY uv.lock pyproject.toml .python-version /build/
RUN uv export --locked --no-default-groups --only-group build --no-emit-project -o /tmp/build-requirements.txt && \
    uv pip install --system --break-system-packages -r /tmp/build-requirements.txt
# Only the two modules the build imports; their package __init__ files stay
# empty so the build does not pull in the whole app (or rebuild on every
# unrelated code change).
RUN mkdir -p nomarr/components/ml/audio nomarr/components/ml/onnx && \
    touch nomarr/__init__.py nomarr/components/__init__.py nomarr/components/ml/__init__.py \
          nomarr/components/ml/audio/__init__.py nomarr/components/ml/onnx/__init__.py
COPY nomarr/components/ml/audio/ml_preprocess_comp.py nomarr/components/ml/audio/
COPY nomarr/components/ml/onnx/ml_pipeline_manifest.py nomarr/components/ml/onnx/
COPY scripts/tools/build_pipeline_models.py scripts/tools/build_mel_frontend.py scripts/tools/onnx_rewrites.py scripts/tools/
COPY build_resources/models/ /build/models/
RUN python3 scripts/tools/build_pipeline_models.py /build/models

# ----------------------------------------------------------------------
#  Text search's model (vibe-embed v1.2, Apache-2.0): fetched from one pinned Hugging
#  Face revision, every file checked against its SHA-256 (scripts/tools/fetch_vibe_model.py).
#  About 0.9 GB; its own stage so the download is cached until the script changes.
# ----------------------------------------------------------------------
FROM ghcr.io/xiaden/nomarr-base:${BASE_TAG} AS vibe-model
COPY scripts/tools/fetch_vibe_model.py /build/fetch_vibe_model.py
RUN python3 /build/fetch_vibe_model.py /build/models

# ----------------------------------------------------------------------
#  The same model's audio graph, made GPU-ready: its STFT node has no CUDA kernel and
#  would run on one CPU thread, so scripts/tools/build_vibe_graph.py rewrites it as a Conv
#  and checks the result against the original (the build fails on a mismatch). It runs
#  on the pipelines stage for onnx (and onnxruntime and numpy from the base image). Only the
#  vibe folder is copied in, from the cached download stage, and prod takes it from here,
#  so the model is in the image once.
# ----------------------------------------------------------------------
FROM pipelines AS vibe-graph
COPY --from=vibe-model /build/models/vibe/ /build/vibe-models/vibe/
COPY scripts/tools/build_vibe_graph.py scripts/tools/
RUN python3 scripts/tools/build_vibe_graph.py /build/vibe-models

# ----------------------------------------------------------------------
#  Runtime stage (pre-built base image)
# ----------------------------------------------------------------------
FROM ghcr.io/xiaden/nomarr-base:${BASE_TAG} AS prod

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# ----------------------------------------------------------------------
#  User and working directory
# ----------------------------------------------------------------------
# Ubuntu CUDA images already have a user at UID 1000 ('ubuntu'),
# so reuse it or create appuser only if UID is free
RUN if id -nu 1000 >/dev/null 2>&1; then \
        OLD_USER=$(id -nu 1000) && \
        usermod -l appuser -d /home/appuser -m "$OLD_USER" && \
        OLD_GROUP=$(id -gn 1000) && \
        groupmod -n appuser "$OLD_GROUP"; \
    else \
        useradd -m -u 1000 appuser; \
    fi
WORKDIR /app

# ----------------------------------------------------------------------
#  Copy in project files (fast - no Python package installs; the base image is
#  uv-managed and already carries the production dependency set)
# ----------------------------------------------------------------------
# Copy directories preserving structure
COPY nomarr/ /app/nomarr/
COPY build_resources/models/ /app/models/
# The fused graphs and their manifests (licence included) come from the pipelines stage.
COPY --from=pipelines /build/models/effnet/pipeline/ /app/models/effnet/pipeline/
COPY --from=pipelines /build/models/musicnn/pipeline/ /app/models/musicnn/pipeline/
# Text search's model, its audio graph rewritten for the GPU (vibe-graph stage).
COPY --from=vibe-graph /build/vibe-models/vibe/ /app/models/vibe/
# Mood mixes read the six musicnn mood heads' dense weights from a NumPy file,
# derived here from the heads this image ships (with its licence notice beside
# it), never committed. Standard library and numpy only.
COPY scripts/tools/extract_mood_head_weights.py /tmp/extract_mood_head_weights.py
RUN PYTHONPATH=/app python3 /tmp/extract_mood_head_weights.py /app/models/musicnn/heads/softmax && \
    rm /tmp/extract_mood_head_weights.py
COPY build_resources/config/ /app/config/
COPY build_resources/scripts/ /app/scripts/
COPY docs/ /app/docs/
# Copy individual files in one layer
COPY readme.md pyproject.toml alembic.ini LICENSE NOTICE /app/
COPY alembic/ /app/alembic/
COPY build_resources/scripts/*.sh /app/docker/
RUN cp /app/docker/nom-cli.sh /usr/local/bin/nom

# The web UI is built in the ui-builder stage; nomarr/public_html/ is
# gitignored and only ever filled here.
COPY --from=ui-builder /build/ui/dist/ /app/nomarr/public_html/

# The code belongs to root and the app user can only read it, so a compromised
# process cannot rewrite Nomarr. The app user writes only its config (settings
# file, caches, secret key) and its logs. No file keeps a setuid or setgid bit:
# nothing in the container may gain privileges.
RUN chmod +x /usr/local/bin/nom && \
    mkdir -p /app/config /app/logs && \
    chown -R root:root /app && chmod -R go-w /app && \
    chown -R appuser:appuser /app/config /app/logs && \
    find / -xdev -perm /6000 -type f -exec chmod ug-s {} +

# ----------------------------------------------------------------------
#  Environment variables
# ----------------------------------------------------------------------
ENV NOMARR_MODELS=/app/models \
    NOMARR_CONFIG=/app/config/config.yaml \
    PYTHONPATH=/app:/usr/local/lib/python3/dist-packages \
    PORT=8356 \
    ORT_DISABLE_TELEMETRY=1

# ----------------------------------------------------------------------
#  Healthcheck (internal)
# ----------------------------------------------------------------------
EXPOSE 8356

HEALTHCHECK --interval=60s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/info || exit 1

# drop privileges for runtime
USER 1000:1000

# ----------------------------------------------------------------------
#  Entrypoint and graceful shutdown
# ----------------------------------------------------------------------
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python3", "-m", "nomarr.start"]

# ----------------------------------------------------------------------
#  test: the exact production image plus tests/ and the dev dependencies.
#  Build it with `--target test`; a plain build still produces prod (the
#  last stage below). The dev set comes from the same uv.lock, so it only
#  adds packages and never changes a version prod uses.
#    docker build --target test -t nomarr:test .
#    docker run --rm --network none nomarr:test
# ----------------------------------------------------------------------
FROM prod AS test
USER root
COPY uv.lock .python-version /app/
RUN cd /app && uv export --locked --no-default-groups --only-group dev --no-emit-project \
        -o /tmp/nomarr-dev-requirements.txt && \
    uv pip install --system --break-system-packages -r /tmp/nomarr-dev-requirements.txt && \
    rm /tmp/nomarr-dev-requirements.txt
COPY tests/ /app/tests/
USER 1000:1000
CMD ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", \
     "-m", "not requires_database and not code_smell and not checkout_only"]

# The default build target: production, unchanged.
FROM prod
