# Architecture

Nomarr is one Python process: a FastAPI app and CLI over a set of domain
facades, a few long-lived services that own threads and processes, and a
PostgreSQL + pgvector database. ML inference runs in worker processes on
ONNX Runtime; Essentia only decodes audio.

## Layers

Dependencies point down only. import-linter enforces this
(`[tool.importlinter]` in `pyproject.toml`, run by `tests/test_architecture_qc.py` and CI).

```text
interfaces/   routes and CLI commands: parse, authenticate, call a facade, serialize
    ↓
facades/      one convenience API per domain (library, tagging, calibration, navidrome, ...)
    ↓    ↘
    ↓    services/   stateful machinery: pipeline jobs, workers, file watcher, config cache, health
    ↓    ↙   (a service may call workflows; it never imports a facade or interface)
workflows/    task-oriented use cases built from components
    ↓
components/   one responsibility each, tied to one persistence owner or one domain of work
    ↓
persistence/  the Database intent facade (db.library, db.app, db.ml); the only code that knows SQL
helpers/      DTOs, exceptions, pure utilities; imports nothing from nomarr
```

Rules:

- No pass-through modules. A facade may call a component directly when there
  is one step; a workflow exists only when it orders several steps.
- Services never import facades. When a service needs something a facade
  owns (the Navidrome rescan after a tag write), `app.py` injects a callable.
- Only `persistence/` imports SQLAlchemy models, repositories and SQL. Higher
  layers use the injected `Database` and its intent methods, so the storage
  backend can change without touching them.
- `app.py` (and `cli_bootstrap.py` for the CLI) is the composition root: it
  constructs everything and wires it together.
- Tunables and policy numbers (retry bounds, batch sizes, timeouts, research
  thresholds) are named constants in `nomarr/helpers/constants/`, grouped by
  concern (`retry_policy.py`, `pipeline_states.py`, ...), and imported where
  they are used. They are never literals in the file that uses them.

## Background jobs

`services/pipeline_svc.py` (`LibraryPipelineService`) owns every library
background job: scans, tag writes (8 files at a time), calibration generation
and calibration apply, and Curate's format jobs (format conversion and
container-tag clean, which share one per-library task slot and hold the
library's tag-write admission while they rewrite files). It starts and stops them on `BackgroundTaskService`, keeps their
progress, reports their status, and advances each library's four pipeline
axes (`scan_state`, `ml_state`, `calibration_state`, `tag_write_state`) when
they finish. Facades call it; routes never start threads.

Task ids are derived from the library's immutable `library_uuid`
(`helpers/task_ids.py`, e.g. `library-scan-<uuid>`, `library-format_convert-<uuid>`,
`write_tags:<uuid>`), so renaming a library never orphans its jobs.

ML inference is separate: `WorkerSystemService` runs `DiscoveryWorker`
processes that claim songs needing analysis. A single in-process
`TagExtractionWorker` thread reads file tags for newly scanned songs. See
[Workers](workers.md).

## Persistence

- Reads and writes go through `db.library`, `db.app` and `db.ml`.
- Repository methods run inside `map_persistence_exceptions(session)`
  (`persistence/sql/exceptions.py`). A
  transaction that a method opens and only reads in is closed when it
  returns, so no connection sits idle in a transaction. Transactions that
  wrote are committed by their owner, as before.
- Embeddings of every backbone share one `halfvec` column. Each backbone gets
  its own partial HNSW index on `embedding::halfvec(dim)` over cold-tier rows,
  created when that backbone is first promoted to cold. See [Vector Stores](vector-stores.md).

## Schema

Before 1.0 the schema is one flat Alembic baseline
(`alembic/versions/001_current_schema_baseline.py`). Schema changes edit the
baseline; an existing database is brought to it once by hand and restamped
([migrations](migrations.md)). A database created from an older baseline is recreated. Migrations run at startup, before the config
service loads, from the project root whatever the working directory.

## Tests

Every test exists to evidence a governance record in Large Luigi (a SPEC, ASR
or CSR) and names it with a `spec` marker; a test that only proves how the code
happens to work is deleted. The test run fails on a test that names no approved
record. Rules and how-to: `tests/TEST_STRUCTURE.md`.

## Research code

Search, calibration and nom-tagging algorithms are the product of research.
Restructuring may move them, but changing what they compute needs explicit
sign-off.
