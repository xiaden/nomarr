# Test Structure and Guidelines

How tests are organized in Nomarr, which pytest markers exist, and what a new test must carry.

## Policy

A test exists to prove a condition someone asked for: a user request, an issue, or a recorded decision. Each new or materially changed test carries an `` line (usually in the module or test docstring) naming that source. Tests that only exercise internals, pin the shape of source or config files, or pad coverage are not accepted. See `docs/dev/architecture.md` and `tests/test_architecture_qc.py` for examples of the form.

## Directory structure

```
tests/
├── unit/                    # Fast, no real database; mirrors the nomarr/ layers
│   ├── components/ facades/ helpers/ interfaces/ persistence/ services/ workflows/
│   ├── scripts/             # tests of scripts/ helpers
│   └── test_app.py, test_transaction_guard.py
├── characterization/        # Facade/service behavior snapshots and PostgreSQL contract tests
├── integration/             # Multi-component tests against a real PostgreSQL (and one VRAM test)
├── sabotage/                # Tests that fail if a forbidden pattern appears (for example facades opening transactions)
├── fixtures/                # library/good (sample library), probe audio, a tiny ONNX warm-up model
├── test_architecture_qc.py  # ADR-042 gates: import-linter contracts + Essentia isolation (code_smell)
└── conftest.py              # Repo-wide fixtures
```

Place a unit test where the module lives: `nomarr/components/tagging/x_comp.py` is tested by `tests/unit/components/tagging/test_x_comp.py`.

### Naming

- Files: `test_<module>.py`; classes `Test<Name>`; functions `test_<behavior>` (these are what pytest collects, per `pyproject.toml`).

## Markers

Markers are declared in `pyproject.toml` and `--strict-markers` is on, so an unregistered marker fails collection.

The default selection (`addopts`) is `-m "not container_only and not requires_database and not code_smell"`. A `-m` on the command line replaces it, so say what you want explicitly.

| Marker | Meaning | Run by default? |
|---|---|---|
| `unit` | Minimal mocking, fast | yes |
| `integration` | Multiple components, real DB | yes unless also `requires_database` |
| `e2e` | Full pipeline | yes |
| `slow` | Model loading, heavy computation | yes |
| `requires_models`, `requires_audio`, `requires_essentia`, `requires_tensorflow` | Needs model files, real audio, Essentia, TensorFlow | yes (tests skip themselves when the dependency is missing, for example `pytest.importorskip("essentia")`; the dev venv has no Essentia) |
| `requires_database` | Needs PostgreSQL + pgvector | **no**; own CI job |
| `container_only` | Needs the Docker image (GPU, packaged models) | **no** |
| `code_smell` | Architecture/style gates in `tests/test_architecture_qc.py` | **no**; own CI job |
| `characterization` | Facade and service behavior snapshots | yes unless also `requires_database` |
| `mocked` | Informational: uses mocked dependencies | yes |
| `hnsw_build` | Heavy HNSW index build; skip locally with `-m 'not hnsw_build'` | yes |
| `serial` | Must not run in parallel | yes |

Use `container_only` for anything that needs a GPU or the container. Do not invent a `gpu_required` marker.

## Database tests

Tests marked `requires_database` use fixtures in `tests/characterization/conftest.py` and `tests/integration/conftest.py`. They start a `pgvector/pgvector:pg17` container with testcontainers (Docker required), apply the Alembic baseline, and clean up. To use an already-running PostgreSQL instead, set `NOMARR_TEST_DATABASE_URL`. Never point it at a database you care about.

## Running tests

These match the CI jobs in `.github/workflows/backend-tests.yml`:

```bash
# Backend tests (job `test`)
.venv/bin/pytest tests/ -v -m "not container_only and not requires_database and not code_smell"

# Architecture gates (job `architecture-qc`)
.venv/bin/pytest tests/test_architecture_qc.py -v -m code_smell

# PostgreSQL-backed tests (job `database-tests`; needs Docker)
.venv/bin/pytest tests/ -v -m requires_database

# One file or one test while developing
.venv/bin/pytest tests/unit/helpers/test_thread_name_helper.py -k name
```

UI tests are separate: `npm run test --prefix ui` (Vitest). End-to-end browser checks live in `e2e/` (see `e2e/README.md`).

## Guidelines

1. **Prove a requested condition.** Name it in the `` line; if you cannot, the test probably should not exist.
2. **Prefer unit tests** with external dependencies (database, filesystem, ML models) mocked; use `requires_database` tests when the behavior lives in SQL or transactions.
3. **Keep tests deterministic.** No reliance on wall-clock time or the network; use fixtures and temp directories, and clean up.
4. **Never use a real music library.** Tag writes modify files; use `tests/fixtures/library/good` or a temp copy.
5. **Mark honestly.** Add a resource marker (`requires_*`, `slow`, `container_only`) whenever the test needs one, so the default run stays fast and green on a plain `uv sync --locked` environment.
