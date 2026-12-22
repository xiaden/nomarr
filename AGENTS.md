# Nomarr agent guide

Nomarr is an alpha, Docker-deployed music-library analyzer: it scans a
library, runs ONNX models on the GPU, calibrates their outputs, and writes
portable `nom:` tags back into the audio files. Backend: Python / FastAPI /
PostgreSQL + pgvector. Web UI: React + TypeScript + Tailwind (`ui/`, design in
`docs/dev/ui-design.md`).

Read `docs/dev/architecture.md` first: it is the one page on layering,
background jobs, persistence, schema and test policy.

## Map

| Path | What lives there |
|---|---|
| `nomarr/interfaces/` | FastAPI routes (`api/web`, `api/v1`) and CLI commands |
| `nomarr/facades/` | One domain API each: library, tagging, calibration, navidrome, analytics, vectors, ml, keys |
| `nomarr/services/` | Stateful machinery: `pipeline_svc` (all library jobs), workers, file watcher, config, health |
| `nomarr/workflows/` | Multi-step use cases (scans, tag reconciliation, calibration, playlists) |
| `nomarr/components/` | Single-responsibility domain logic, ML runtime, tagging I/O |
| `nomarr/persistence/` | `Database` intent facade and everything SQL |
| `nomarr/helpers/` | DTOs, exceptions, pure utilities |
| `nomarr/app.py` | Composition root |
| `alembic/versions/` | The single flat schema baseline |
| `ui/` | Web UI; built into the image, never committed. API types are generated from `ui/openapi.json` |
| `e2e/` | Playwright checks of a running image (manual workflow) |
| `dockerfile`, `dockerfile.base` | App image; GPU base image (CUDA, Essentia, Python deps from `uv.lock`) |

## Rules

- Dependencies point down only (`interfaces → facades → services → workflows → components → persistence/helpers`); services never import facades. `lint-imports` enforces it.
- No pass-through layers: don't add a module whose only job is to forward a call.
- Library background jobs start, stop and report through `LibraryPipelineService`.
- Schema changes edit `001_current_schema_baseline.py` and the ORM model together (no stacked revisions before 1.0).
- Don't change search, calibration or nom-tagging algorithms without the user's sign-off.
- `uv` manages Python (`uv sync --locked`); never `pip install`.
- PRs target `develop` from `feat/*`, `fix/*`, `chore/*`, `refactor/*` or `docs/*` branches; CI details are in `CONTRIBUTING.md`. A PR that changes `.py` files under `nomarr/` must also touch `readme.md` (docs-check).
- Essentia is imported only in `components/ml/audio/ml_audio_comp.py` and `ml_preprocess_comp.py`; the dev venv doesn't have it.

## Checks

```bash
uv sync --locked
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/mypy nomarr/ --config-file pyproject.toml
.venv/bin/lint-imports
.venv/bin/pytest tests/ -m "not container_only and not requires_database and not code_smell"
.venv/bin/pytest tests/ -m requires_database        # needs Docker (testcontainers)
.venv/bin/pytest tests/test_architecture_qc.py -m code_smell

npm ci --prefix ui && npm run typecheck --prefix ui && npm run test --prefix ui && npm run build --prefix ui
# after changing an API route or type (commit ui/openapi.json; the .d.ts is generated, never committed):
.venv/bin/python scripts/dump_openapi.py && npm run api:types --prefix ui
```

Every test evidences a Large Luigi record and names it with
`@pytest.mark.spec("<stable id>")`; the run fails otherwise. No spec but there
should be one: settle it with the maintainer first. Only proves how the code works:
delete it. Rules and how-to: `tests/TEST_STRUCTURE.md`.

## Running it for real

Unit tests don't prove the app works. Build and run the image against a
throwaway database and a copy of some music:

```bash
docker build -f dockerfile.base -t ghcr.io/xiaden/nomarr-base:local .   # only when deps/base change
docker build --build-arg BASE_TAG=local -t nomarr-dev:local -f dockerfile .
```

The app needs `PG_DATABASE_URL`; set `NOMARR_ADMIN_PASSWORD` and
`NOMARR_LIBRARY_ROOT` for a test run, and give the container the GPU. Never
point a test run at a real library: tag writes modify files.

## Safety

Alpha software: never expose it to the public internet. Don't commit
credentials. Treat the music library as user data. Every non-public route
requires a session or API key (`tests/unit/interfaces/test_route_authentication.py`).
