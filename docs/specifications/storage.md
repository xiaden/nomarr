# Storage

[All specifications](README.md)

<a id="20261226-115950-a-changed-file-s-length-is-taken-from-the-file-as-it-is-now"></a>

## A changed file's length is taken from the file as it is now

Specification `20261226-115950-a-changed-file-s-length-is-taken-from-the-file-as-it-is-now`, version 1

The stored length belongs to the file it was read from. A scan that finds another size or modified time drops it unless it measured the new file itself, and reading the tags fills it in again. A file scanned while it was still being copied would otherwise keep the length of the first part. An unchanged file keeps its length.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/persistence/database/test_song_repo.py`

<a id="20261225-230745-a-database-limit-is-timed-on-a-production-size-copy-never-on-production"></a>

## A database limit is timed on a production-size copy, never on production

Specification `20261225-230745-a-database-limit-is-timed-on-a-production-size-copy-never-on-production`, version 1

A limit is checked by timing the operation on a production-size copy of the database, never on production.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)
- [A query lists at most 4,000 composite keys](requirements.md#20261225-230622-a-query-lists-at-most-4-000-composite-keys)

<a id="20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session"></a>

## A failed mood write is tried again on a fresh session, which first reads what is stored

Specification `20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session`, version 6

After a lost connection nobody knows whether the write landed. The next attempt reads the stored state first, so a write that did land ends as unchanged instead of being applied twice. The number of attempts is bounded, and when all fail nothing of the batch is stored.

Serves:

- [Writes are idempotent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A filesystem change comes before the database change that depends on it](requirements.md#20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it)
- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/characterization/test_mood_owner_pg_faults.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261226-060352-a-finished-request-is-kept-until-the-new-files-of-its-folder-are-measure"></a>

## A finished request is kept until the new files of its folder are measured

Specification `20261226-060352-a-finished-request-is-kept-until-the-new-files-of-its-folder-are-measure`, version 1

The scan that takes in a new file clears the song's flag, and the analysis that judges the file can come hours later. The request is the only sign that the file came from Lidarr.

Serves:

- [A song leaves the re-acquire list when Lidarr's lossless copy is no better](curate.md#20261226-060350-a-song-leaves-the-re-acquire-list-when-lidarr-s-lossless-copy-is-no-bett)

Proven by:

- `tests/characterization/pg_schema/test_reacquire_albums_pg.py`

<a id="20261223-084721-a-folder-s-direct-members-are-read-through-a-path-prefix-index"></a>

## A folder's songs are found through an index that ignores the collation

Specification `20261223-084721-a-folder-s-direct-members-are-read-through-a-path-prefix-index`, version 3

Under the production collation PostgreSQL does not use an ordinary index for a prefix search. The path index is made with text_pattern_ops.

Serves:

- [Work over a library or a result page runs a fixed number of queries and holds one batch in memory](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Page, batch and result sizes are bounded and the work ends inside the statement timeout](requirements.md#20261225-230622-page-batch-and-result-sizes-are-bounded-and-the-work-ends-inside-the-sta)

Proven by:

- `tests/characterization/test_scan_persistence_pg.py`

<a id="20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song"></a>

## A tag is stored once and knows nothing about the songs that carry it

Specification `20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song`, version 4

A tag is exactly namespace, name and value. Where a song's tag came from and how sure it is belongs to the link between them, so two songs with the same tag share one row.

Serves:

- [Callers speak domain entities; persistence internals stay hidden](requirements.md#20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden)

Proven by:

- `tests/integration/test_song_hydration_pg.py`
- `tests/unit/components/tagging/test_tag_write_comp.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/persistence/mappers/test_song_tag_mapper.py`
- `tests/unit/persistence/migrations/test_current_schema_baseline.py`

<a id="20261225-230623-from-the-1-0-release-on-revisions-on-develop-are-never-edited-and-stack-"></a>

## From the 1.0 release on, revisions on develop are never edited and stack on one head

Intent `20261225-230623-from-the-1-0-release-on-revisions-on-develop-are-never-edited-and-stack-`, version 1

Revisions already on develop are never edited, because installations have run them; a schema change is a new revision stacked on develop's head, and a branch adding one rebases onto that head before it merges, so the chain always has one head.

Proven by:

- `tests/unit/persistence/migrations/test_current_schema_baseline.py`

<a id="20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl"></a>

## Shutdown and restart finish whether or not everything else works

Intent `20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl`, version 2

Watchers, workers, jobs and monitors are told to stop and are waited for only a bounded time, before the database bookkeeping. A failure during any of it is logged and the shutdown or restart completes. The container allows enough graceful-stop time.

Served by:

- [The restart button replaces the process in place](api.md#20261221-073411-the-admin-restart-endpoint-needs-a-web-session-and-stops-the-application)

Proven by:

- `tests/unit/interfaces/web/test_admin_if.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/services/test_text_search_svc.py`
- `tests/unit/test_app.py`

<a id="20261225-230745-the-batch-sizes-that-keep-the-database-limits-live-in-one-place"></a>

## The batch sizes that keep the database limits live in one place

Specification `20261225-230745-the-batch-sizes-that-keep-the-database-limits-live-in-one-place`, version 1

The batch sizes that keep these limits live in one place, with the measurement behind each.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)
- [A query lists at most 4,000 composite keys](requirements.md#20261225-230622-a-query-lists-at-most-4-000-composite-keys)

<a id="20261222-023508-a-revision-on-develop-is-never-edited-and-the-revision-chain-has-one-hea"></a>

## Until the 1.0 release the schema is one baseline revision, edited in place

Intent `20261222-023508-a-revision-on-develop-is-never-edited-and-the-revision-chain-has-one-hea`, version 4

The database schema is a single Alembic baseline revision, edited in place: a schema change is folded into it, and existing databases are brought to it once by hand (schema edit plus restamp of alembic_version).
