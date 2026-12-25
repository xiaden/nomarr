# Contributing to Nomarr

Thank you for your interest in contributing to Nomarr! This document provides guidelines for contributing.

## Project Status

**Nomarr is beta software.** From 1.0.0 it follows Semantic Versioning ([docs/dev/versioning.md](docs/dev/versioning.md)): a breaking change needs a new major version, and a database change needs a migration.

## How to Contribute

### Reporting Bugs

1. Check [existing issues](https://github.com/xiaden/nomarr/issues) to avoid duplicates
2. Use the bug report template when creating a new issue
3. Include:
   - Nomarr version (the image tag you run, or the commit hash if built from source)
   - Docker/system environment details
   - Steps to reproduce
   - Expected vs actual behavior
   - Relevant logs (from `docker compose logs nomarr`)

### Suggesting Features

1. Check the [existing issues](https://github.com/xiaden/nomarr/issues)
2. Use the feature request template
3. Describe the use case and why it fits Nomarr's goals (music library auto-tagging for self-hosted systems)

### Submitting Pull Requests

> **Nomarr uses a three-tier GitFlow-lite branching strategy** (see [ADR-029](artifacts/decisions/ADR-029-adopt-gitflow-lite-branching-strategy.md)):
>
> - **`feat/*`, `fix/*`, `chore/*`, `refactor/*`, `docs/*`** — short-lived work branches. Squash-merged into `develop` via PR.
> - **`develop`** — integration branch. Working at every commit. PR-only, no direct push. Merged into `main` via PR.
> - **`main`** — stable releases only. PR-only, no direct push.
>
> **Your PR targets `develop`.** Open your branch from `develop`, do your work, then open a PR back to `develop`.

**Before starting work on a PR:**

1. **Discuss first** - For anything beyond trivial fixes, open an issue or discussion first
2. **Understand the architecture** - Read [docs/dev/architecture.md](docs/dev/architecture.md) and [.github/copilot-instructions.md](.github/copilot-instructions.md)
3. **Check the layer structure** - Nomarr uses clean architecture with strict layer boundaries

**PR Requirements:**

- Code follows the existing architecture patterns (see below)
- Pull requests target `develop` (hotfixes targeting `main` require explicit coordination)
- CI must pass before merge on `develop` or `main`. Checks run in **independent workflows** that each report their own result (no monolithic chain):
  - **Backend quality** (`.github/workflows/backend-quality.yml`): `ruff check .`, `ruff format --check .`, `mypy nomarr/ --config-file pyproject.toml`, `lint-imports`, `deptry . --known-first-party nomarr`
  - **Backend tests** (`.github/workflows/backend-tests.yml`): `pytest tests/ -v -m "not container_only and not requires_database and not code_smell"`, plus the ADR-042 architecture-QC suite (`pytest tests/test_architecture_qc.py -v -m code_smell`)
  - **Database tests** (`.github/workflows/backend-tests.yml`, `database-tests` job): `pytest tests/ -v -m requires_database` (requires Docker; testcontainers starts `pgvector/pgvector:pg17`)
  - **Frontend checks** (`.github/workflows/frontend-checks.yml`, for `ui/`): `npm ci`, API types current against `ui/openapi.json`, `npm run typecheck`, `npm run test`, and `npm run build`
  - **Docs check** (`.github/workflows/docs-check.yml`, pull requests to `main`/`develop`, non-draft): if the PR changes a `.py` file under `nomarr/{interfaces,services,workflows,components,persistence,helpers}/` or a `build_resources/models/*.json`, it must also change `readme.md` (or `API_REFERENCE.md`, which does not exist), or the check fails
  - **Docker publish** (`.github/workflows/docker-publish.yml`): runs on `v*` tag pushes (needs exact-commit CI) and manual dispatch (promotes only the `preview` or `develop` alias). Contributors do not trigger it
  - **CodeQL** (`.github/workflows/codeql.yml`) on push to `main`, pull requests to `main`, and on a weekly schedule
- Python code passes `ruff` linting and `mypy` type checking (zero errors)
- UI code type-checks and its tests pass (`npm run typecheck --prefix ui`, `npm run test --prefix ui`)
- **There is no `pre-commit` hook.** Enforcement is CI-owned; run the gates locally before pushing (see [Running Tests](#running-tests)).
- **The web UI bundle is built by CI/Docker, not committed.** The generated tree under `nomarr/public_html/` is gitignored and produced inside the Docker image by the `dockerfile`'s Node builder stage. Do not commit UI build output.
- All relevant tests pass locally before you open or update the PR
- Commit messages are descriptive
- PR description explains what changed and why

**Branch Naming:**

- `feat/<name>` for new features, for example `feat/library-health-panel`
- `fix/<name>` for bug fixes, for example `fix/calibration-status-count`
- `chore/<name>` for maintenance work, for example `chore/update-ci-docs`
- `refactor/<name>` for internal code restructuring, for example `refactor/tagging-workflow-split`
- `docs/<name>` for documentation-only changes, for example `docs/update-branching-guide`

Keep names short, lowercase, and descriptive.

**For ML model contributions:**

**Consult with Music Technology Group, Universitat Pompeu Fabra** before submitting PRs that:

- Modify model processing logic
- Create derivative works of Essentia models
- Change how model outputs are interpreted or normalized

Essentia models are licensed under CC BY-NC-SA 4.0 with ShareAlike requirements.

## Architecture Guidelines

Nomarr uses a **layered clean architecture** with strict dependency rules:

```
interfaces → facades → services → workflows → components → (persistence / helpers)
```

**Key Rules:**

1. **Layer boundaries are enforced** by `import-linter` - violations will fail CI
2. **Dependency injection** is used for major resources (database, config, ML backends)
3. **No global state** - config is loaded once and passed via parameters
4. **Type annotations are mandatory** - all Python code must be fully typed
5. **Essentia is isolated** — only `components/ml/audio/ml_audio_comp.py` (audio loading) and `components/ml/audio/ml_preprocess_comp.py` (mel spectrogram) import essentia. Essentia is not the ML backend — ONNX Runtime is.
6. **Only persistence touches storage internals** — SQL, repositories and ORM models stay inside `nomarr/persistence/`. Higher layers use the injected `Database` intent facade, and only for thin calls (ADR-046); `lint-imports` enforces the boundary.
7. **Discovery-based workers** — a single worker type claims files from the `songs` table. There is no queue-based processing.
8. **Schema changes edit the single baseline** — change `alembic/versions/001_current_schema_baseline.py` and the ORM model together; do not add stacked revisions before 1.0 ([migrations](docs/dev/migrations.md)).
9. **Python is managed by `uv` only** — `uv sync --locked`; never `pip install`. Dependency changes go through `pyproject.toml` and `uv.lock`.
10. **Algorithms are not up for casual change** — search, calibration and nom-tagging behavior changes need maintainer sign-off first (open an issue).

**Layer-specific instructions:**

- `nomarr/interfaces/` - FastAPI routes, request/response models, CLI commands
- `nomarr/facades/` - One domain API per area (library, tagging, calibration, ...); what interfaces call
- `nomarr/services/` - Service layer, orchestrates workflows and components
- `nomarr/workflows/` - Multi-step business logic, calls components
- `nomarr/components/` - Reusable domain logic, calls persistence/helpers
- `nomarr/persistence/` - Database access, SQL queries
- `nomarr/helpers/` - DTOs, exceptions and pure utilities; imports nothing from `nomarr`

See [docs/dev/architecture.md](docs/dev/architecture.md) for the full layering rules (`facades/` sits between interfaces and services; `lint-imports` is the authority).

## Development Setup

All development targets the `develop` branch. Clone the repository and switch to `develop` before making changes.

### Prerequisites

- Python 3.14 (`requires-python >= 3.14`; uv selects it via the committed `.python-version`)
- [uv](https://docs.astral.sh/uv/) 0.12.13 or newer (the version CI pins) — Nomarr's sole Python package/environment manager.
- Node.js 26 (for the web UI; CI and the dockerfile use `node:26`)
- Docker + Docker Compose (PostgreSQL for local runs; testcontainers for the database tests)
- NVIDIA GPU with CUDA (only to run the full app against real audio; the dev environment, unit tests and CI use the CPU build and need none)

### Local Setup

1. **Clone the repository:**

   ```bash
   git clone https://github.com/xiaden/nomarr.git
   cd nomarr
   git checkout develop
   ```

2. **Backend setup:**

   ```bash
   # Create/update .venv and install the locked dev + CPU dependency set.
   uv sync --locked

   # Activate it, or call tools as .venv/bin/<tool> as the commands below do.
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate

   # The dev venv has no Essentia (audio decode/mel code needs the Docker image);
   # tests that need it call pytest.importorskip("essentia") and skip themselves.
   ```

   `pip install .`, `uv pip install .` and `uv pip install -r pyproject.toml` are not supported: they skip uv's
   default dependency group, so the result has no ONNX runtime.

3. **Web UI setup:**

   ```bash
   cd ui
   npm ci
   ```

4. **Start development environment:**

   ```bash
   # From repo root
   docker compose -f docker/compose.yaml -f docker/compose.dev.yaml up -d nomarr-postgres  # Start database only

   # In one terminal - backend. It needs a database URL; compose.dev.yaml publishes
   # PostgreSQL on localhost:5432 and docker/nomarr-postgres.env holds the credentials
   # (the default URL is in docker/nomarr.env.example, with host nomarr-postgres -> localhost).
   source .venv/bin/activate
   export PG_DATABASE_URL='postgresql+psycopg2://<user>:<password>@localhost:5432/<db>'
   python -m nomarr.start   # what the image runs; applies Alembic migrations, starts workers and the API on port 8356

   # In another terminal - web UI (proxies /api to NOMARR_API, default http://127.0.0.1:8356)
   cd ui
   npm run dev
   ```

   **Source-mode UI behavior:** when running the backend from the checkout
   (source mode), it serves the SPA from `nomarr/public_html/` only. That tree is
   gitignored and absent from a fresh checkout, so the backend returns a JSON
   `` "Web UI not found" `` 404 for `/` unless it has been populated. **The
   backend does NOT serve `ui/dist`** — running `npm run build` is not
   enough to make the UI show up through the backend. Two supported ways to view
   the UI while developing:

   - **Vite dev server (recommended):** `cd ui && npm run dev`, then open
     the URL Vite prints (default `http://localhost:5173`). Vite hot-reloads and
     proxies API calls to the backend. This is the intended source-mode workflow.
   - **Mirror what Docker does:** `cd ui && npm run build` and copy the
     result into the package path the backend serves:
     `rm -rf nomarr/public_html && cp -r ui/dist nomarr/public_html`
     (remember `nomarr/public_html/` is gitignored — do not commit it).

   Production always ships via Docker, which builds `ui/` in a Node stage
   and copies `ui/dist` into the image at `/app/nomarr/public_html/` — see
   the `dockerfile`.

### Running Tests

These commands mirror the independent CI gates. Run them locally before pushing — CI enforces the same commands, but does not run on your machine, and there is no pre-commit hook to do it for you. Create `.venv` with `uv sync --locked` first if it does not exist yet.

```bash
# Backend quality (matches backend-quality.yml)
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy nomarr/ --config-file pyproject.toml
.venv/bin/lint-imports  # Check layer boundaries
.venv/bin/deptry . --known-first-party nomarr  # dependency audit

# Backend tests (matches backend-tests.yml)
.venv/bin/pytest tests/ -v -m "not container_only and not requires_database and not code_smell"
# ADR-042 architecture/quality enforcement is excluded by the `not code_smell`
# expression above (and by the default `-m` in pyproject.toml), so run it explicitly as CI does:
.venv/bin/pytest tests/test_architecture_qc.py -v -m code_smell
# PostgreSQL/pgvector-backed tests (matches backend-tests.yml `database-tests`
# job). Requires Docker: the fixtures use testcontainers, which starts its own
# pgvector/pgvector:pg17 container (or set NOMARR_TEST_DATABASE_URL).
.venv/bin/pytest tests/ -v -m requires_database

# Web UI checks (matches frontend-checks.yml; run from ui/)
cd ui
npm ci
npm run typecheck     # TypeScript
npm run test          # Vitest
npm run build         # production build -> ui/dist
cd ..
# After changing an API route or type, regenerate the UI's API types:
.venv/bin/python scripts/dump_openapi.py && npm run api:types --prefix ui

# End-to-end tests need a running Nomarr image; see e2e/README.md (CI runs them manually only)
```

**The docs website** ([xiaden.github.io/nomarr](https://xiaden.github.io/nomarr/)) is built from `docs/` and `mkdocs.yml` on each release tag (`.github/workflows/docs-site.yml`). Look at it with `uv run --only-group docs mkdocs serve`; a new page needs a line under `nav`, and a dead link fails the build.

**E2E, docs, and security are independent workflows.** E2E (`.github/workflows/e2e.yml`) is manual-only (`workflow_dispatch`) and by default runs against the immutable image tagged `sha-<full-commit-sha>` for the commit under test. Docs consistency (`.github/workflows/docs-check.yml`) runs on pull requests. CodeQL (`.github/workflows/codeql.yml`) is the security gate, run weekly and on pushes and PRs to `main`.

### Writing a Test

- Put it under `tests/`, mirroring the `nomarr/` path (for example `nomarr/components/tagging/x_comp.py` -> `tests/unit/components/tagging/test_x_comp.py`); files are `test_*.py`. Mark tests that need PostgreSQL with `@pytest.mark.requires_database` (fixtures in `tests/characterization/conftest.py` and `tests/integration/conftest.py` start a pgvector container with testcontainers, or use `NOMARR_TEST_DATABASE_URL`). Markers are listed in `pyproject.toml` (`--strict-markers`); see [tests/TEST_STRUCTURE.md](tests/TEST_STRUCTURE.md).
- Every test evidences a recorded spec or requirement and names it with `@pytest.mark.spec("<stable id>")`; the test run fails otherwise. A test that only proves how the code happens to work is not accepted. See `tests/TEST_STRUCTURE.md`.
- Every non-public API route must require a session or API key; `tests/unit/interfaces/test_route_authentication.py` enforces it.

### Building the Docker image

`dockerfile.base` builds the heavy base (CUDA, Essentia, locked Python deps) and needs the `build_resources/essentia` git submodule (`git submodule update --init`); `dockerfile` builds the app on top of it. Only rebuild the base when dependencies or the base change:

```bash
docker build -f dockerfile.base -t ghcr.io/xiaden/nomarr-base:local .
docker build --build-arg BASE_TAG=local -t nomarr-dev:local -f dockerfile .
```

Never point a test run at a real music library: tag writes modify files.

### Validating CI Completion for an Exact Commit

Before pushing a branch, verify that every required CI gate completed **and**
passed for the **exact** commit you are about to push, using the local validator:

```bash
.venv/bin/python scripts/validate_commit.py "$(git rev-parse HEAD)"
```

This is a **read-only, local** check against the GitHub API. It **never re-runs,
repairs, merges, or pushes** anything, and it never alters GitHub state — it only
tells you whether the required checks for that exact SHA are done. Pass a full
40-character SHA or a sufficiently-unique short SHA; a short SHA is resolved to
its canonical full SHA via a read-only `gh api` commit lookup before validation.

**Prerequisites:** the [GitHub CLI](https://cli.github.com) (`gh`) installed and
authenticated (`gh auth status` must report a logged-in account with `repo`
scope). The validator only issues read-only `gh api` GET calls.

**Required-check semantics:** the contract is defined in `REQUIRED_CHECKS`
inside `scripts/validate_commit.py` (see [docs/dev/validate-commit.md](docs/dev/validate-commit.md)).
Checks are keyed on the GitHub check-run *job* names: `lint`, `deptry`, `test`,
`architecture-qc` (ADR-042), `database-tests` (PostgreSQL/pgvector), `frontend-checks`, `build-and-push`, `promote`,
`e2e`, `docs-check`, and `analyze` (CodeQL). Which checks are required depends on
the trigger context (`--trigger push|pr|manual`, default `push`); checks that are
documented as not applicable to the context are reported as `NOT-APPLICABLE`,
never silently treated as success. `docs-check` is PR-only (`docs-check.yml` has
no `workflow_dispatch` trigger), so a `--trigger manual` run does not falsely
require it; `promote` is also NOT-APPLICABLE for manual validation unless
explicitly requested with `--require promote`. CodeQL is main-target only, so a main-target commit must be validated
with `--require analyze`. `analyze` is the one exception to the exact job-name
rule: the `codeql.yml` job is a matrix (`name: Analyze (${{ matrix.language }})`),
so the real check runs are `Analyze (actions)`, `Analyze (go)`, and so on. The
validator uses a prefix-aware matcher that consumes and requires every leg whose
name starts with `Analyze (` — see
[docs/dev/validate-commit.md](docs/dev/validate-commit.md).

`docker-publish.yml` runs only for release tags, so for a branch commit add `--skip build-and-push --skip promote` (details in [docs/dev/validate-commit.md](docs/dev/validate-commit.md)).

**Exit codes:** `0` = every required check present, completed, and successful.
`1` = a required check is missing, pending, or unsuccessful (failure/skipped/
cancelled/neutral/etc.), or the API returned runs for a different `head_sha`
(exact-commit violation). `2` = could not validate (`gh` missing/unauth'd,
network/auth error, malformed response, or bad arguments). Diagnostics name
exactly which checks failed and why.

**Scope limits:** validation only. There is no self-hosted runner automation and
no automatic repair or rerun of failed checks — a non-zero exit means "do not
consider this commit done", not "go fix it for me".

## Code Style

### Python

- **Formatter:** `ruff format` (CI runs `ruff format --check .`; nothing applies it for you)
- **Linter:** `ruff check` (must pass with zero errors)
- **Type checker:** `mypy` (must pass with zero errors, config in `pyproject.toml`)
- **Line length:** 120 characters (`pyproject.toml`)
- **Imports:** Sorted with `ruff` (groups: stdlib, third-party, local)

### TypeScript/React

- **Checks:** `tsc` (`npm run typecheck`) and Vitest; there is no ESLint
- **Style:** Functional components with hooks
- **Naming:** PascalCase for components, camelCase for functions/variables

### Commit Messages

- Use present tense ("Add feature" not "Added feature")
- Be descriptive but concise
- Reference issues when applicable (`Fixes #123`)

Examples:

```
Fix calibration calculation for edge case with zero variance
Add file watcher polling mode for network mounts
Refactor service layer to use workflow orchestration
```

## What We're Not Accepting (Yet)

- Stacked Alembic revisions: before 1.0 the schema is one baseline that is edited in place (see [docs/dev/migrations.md](docs/dev/migrations.md))
- Alternative ML backends without discussion first
- UI framework changes
- Major architectural changes without RFC

## Resources

- [Architecture Documentation](docs/dev/architecture.md)
- [Copilot Instructions](.github/copilot-instructions.md) (developer context)
- [Test conventions](tests/TEST_STRUCTURE.md)

## License

By contributing, you agree that your contributions will be licensed under the [GNU Affero General Public License v3.0 or later](LICENSE) (same as the project). The Essentia models keep their own licence (see [NOTICE](NOTICE)).

## Questions?

- Open an [issue](https://github.com/xiaden/nomarr/issues)
- Ask in an existing issue thread
- Check the [documentation](docs/)

---

**Thank you for helping make Nomarr better!**
