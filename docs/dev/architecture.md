# Architecture

Nomarr is one Python process: a FastAPI app and CLI over a set of domain
facades, a few long-lived services that own threads and processes, and a
PostgreSQL + pgvector database. ML inference runs in worker processes on
ONNX Runtime; Essentia only decodes audio.

## Layers

Dependencies point down only. import-linter enforces this
(`pyproject.toml`, run by `tests/test_architecture_qc.py` and CI).

```text
interfaces/   routes and CLI commands: parse, authenticate, call a facade, serialize
    ↓
facades/      one convenience API per domain (library, tagging, calibration, navidrome, ...)
    ↓    ↘
    ↓    services/   stateful machinery: pipeline jobs, workers, file watcher, config cache, health
    ↓    ↙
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

## Background jobs

`services/pipeline_svc.py` (`LibraryPipelineService`) owns every library
background job: scans, tag writes, calibration generation and calibration
apply. It starts and stops them on `BackgroundTaskService`, keeps their
progress, reports their status, and advances each library's four pipeline
axes (`scan_state`, `ml_state`, `calibration_state`, `tag_write_state`) when
they finish. Facades call it; routes never start threads.

Task ids are derived from the library's immutable `library_uuid`
(`helpers/task_ids.py`), so renaming a library never orphans its jobs.

ML inference is separate: `WorkerSystemService` runs discovery workers in
child processes that claim songs needing analysis.

## Persistence

- Reads and writes go through `db.library`, `db.app` and `db.ml`.
- Each repository method runs inside `map_persistence_exceptions(session)`. A
  transaction that a method opens and only reads in is closed when it
  returns, so no connection sits idle in a transaction. Transactions that
  wrote are committed by their owner, as before.
- Embeddings of every backbone share one `halfvec` column. Each backbone gets
  its own partial HNSW index on `embedding::halfvec(dim)` over cold-tier rows,
  created when that backbone is first promoted to cold.

## Schema

Before 1.0 the schema is one flat Alembic baseline
(`alembic/versions/001_current_schema_baseline.py`). Schema changes edit the
baseline; there are no installs to migrate, so a database created from an
older baseline is recreated. Migrations run at startup, before the config
service loads, from the project root whatever the working directory.

## Tests

A test exists to prove a condition someone asked for: a user request, an
issue, or a recorded decision. Each new or materially changed test carries an
`` line naming that source. Tests that only exercise internals, pin the
shape of source or config files, or pad coverage are deleted. See
`out-workshop-ai/skyscow` `config/instructions/validation-mandate.md`.

## Research code

Search, calibration and nom-tagging algorithms are the product of research.
Restructuring may move them, but changing what they compute needs explicit
sign-off.
