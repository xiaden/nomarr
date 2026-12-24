# Test Structure and Guidelines

How tests are organized in Nomarr, which pytest markers exist, and what a new test must carry.

## Policy

Every test exists to evidence a governance record in Large Luigi, or it does not exist. There are three kinds:

- A requirement (ASR) binds the whole application.
- An intent (CSR) is a requirement on code that exists only because this is Nomarr.
- A specification (SPEC) is a way of meeting one of these that a good developer would not guess, or might undo by mistake. What a requirement already implies needs no specification.

A test whose specification goes away quotes the requirement above it, or is deleted when it proves none.

The rules are record `20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement`:

- No spec, but there should be one: settle the spec with the maintainer first, then the test evidences it.
- No spec, and it only proves how the code happens to work: delete the test.
- A test proves both sides of its spec: what must be accepted, and every way input must be refused (look-alikes, wrong types, boundaries, hostile input).
- A regression strengthens the existing test of its spec; it does not add a new one.
- Refactor-safety tests are removed after the refactor; TDD tests stay only if they prove a spec.
- When a record changes, the tests that evidence it change with it.

### Naming the record

Mark the test, its class or its module with the record's stable id:

```python
@pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
@pytest.mark.proves("read back in the order they were written")
def test_single_and_batch_reads_keep_write_order(...): ...
```

`proves` quotes the sentence of that record the test proves: the test must fail when that sentence stops being true. If you cannot find the sentence, the test proves nothing recorded: settle the rule first, or delete the test.

UI tests do the same in two comment lines right above the test: `// Spec: <stable id>` and `// Proves: <sentence>`.

The run checks this before any test starts (`tests/spec_check.py`): a test that names no record, or a record that is not in `tests/specs.json`, fails the run, and so does a quote its record does not contain. A record that changes therefore stops the tests that quoted the old text. `tests/specs.json` is a snapshot of the records the tests name, so the check works offline (in the image too); refresh it, and the readable copy of every record in `docs/specifications/`, after naming a new record:

```bash
LUIGI_SERVICE_URL=http://<luigi>:3000 LUIGI_AGENT_ACCESS_TOKEN_FILE=<key file> python3 scripts/tools/export_specs.py
```

## Directory structure

```
tests/
├── unit/                    # Fast, no real database; mirrors the nomarr/ layers
│   ├── components/ facades/ helpers/ interfaces/ persistence/ services/ workflows/
│   ├── scripts/             # tests of scripts/ helpers
│   └── test_app.py, test_transaction_guard.py
├── characterization/        # PostgreSQL contract tests
├── integration/             # Multi-component tests against a real PostgreSQL (including the concurrent VRAM release test)
├── sabotage/                # Tests that fail if a forbidden pattern appears (for example facades opening transactions)
├── fixtures/                # library/good (one short track in each audio format), probe audio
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
| `checkout_only` | Reads files only the source checkout has (`scripts/`, `build_resources/`, `ui/`) | yes; the image test stage deselects it |
| `code_smell` | Architecture/style gates in `tests/test_architecture_qc.py` | **no**; own CI job |
| `characterization` | Behaviour against a real PostgreSQL | yes unless also `requires_database` |
| `mocked` | Informational: uses mocked dependencies | yes |
| `hnsw_build` | Heavy HNSW index build; skip locally with `-m 'not hnsw_build'` | yes |

Use `container_only` for anything that needs a GPU or the container. Do not invent a `gpu_required` marker.

## Database tests

Tests marked `requires_database` share the fixtures in `tests/conftest.py` (`postgres_container`, `run_alembic_migrations`, `db`, `pg_engine` and the rolled-back `pg_session`); `tests/characterization/conftest.py` adds the seed data. A test session starts one `pgvector/pgvector:pg17` container with testcontainers (Docker required), applies the Alembic baseline once, and cleans up. Each `pg_session` test runs in a transaction that is rolled back, so tests must create the parent rows their foreign keys need and must not rely on sequence values or on rows left by other tests; a test that needs committed data (a concurrent connection, `CREATE INDEX CONCURRENTLY`) commits through its own session and deletes what it wrote. To use an already-running PostgreSQL instead, set `NOMARR_TEST_DATABASE_URL`. Never point it at a database you care about.

## Running tests

These match the CI jobs in `.github/workflows/backend-tests.yml`:

```bash
# Backend tests (job `test`)
.venv/bin/pytest tests/ -v -m "not container_only and not requires_database and not code_smell"

# Architecture gates (job `architecture-qc`)
.venv/bin/pytest tests/test_architecture_qc.py -v -m code_smell

# PostgreSQL-backed tests (job `database-tests`; needs Docker)
.venv/bin/pytest tests/ -v -m requires_database

# The shipped image (not a CI job yet): prod plus tests/ and the dev group, dockerfile stage `test`.
# The only run with Essentia; checkout_only tests are deselected there.
docker build --target test -t nomarr:test . && docker run --rm --network none nomarr:test

# One file or one test while developing
.venv/bin/pytest tests/unit/helpers/test_thread_name_helper.py -k name
```

UI tests are separate: `npm run test --prefix ui` (Vitest). End-to-end browser checks live in `e2e/` (see `e2e/README.md`).

## Guidelines

1. **Prove a recorded rule.** Name its record and quote its sentence (see Policy). Who asked for it, and when, belongs in the record, not in a docstring or comment.
2. **Prefer unit tests** with external dependencies (database, filesystem, ML models) mocked; use `requires_database` tests when the behavior lives in SQL or transactions.
3. **Keep tests deterministic.** No reliance on wall-clock time or the network; use fixtures and temp directories, and clean up.
4. **Never use a real music library.** Tag writes modify files; use `tests/fixtures/library/good` or a temp copy.
5. **Mark honestly.** Add a resource marker (`requires_*`, `slow`, `container_only`) whenever the test needs one, so the default run stays fast and green on a plain `uv sync --locked` environment.
