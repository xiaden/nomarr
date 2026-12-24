# Storage

[All specifications](README.md)

<a id="20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session"></a>

## A failed mood replacement is retried a bounded number of times, each on a fresh session

Specification `20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session`, version 3

A mood replacement batch is one transaction. Any failure, before or at commit, rolls the attempt back, discards the session, logs a warning and retries on a fresh session, up to a bounded number of attempts. The bound is a central retry-policy constant, not a literal in the code that uses it.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/characterization/test_mood_owner_pg_faults.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261223-084721-a-folder-s-direct-members-are-read-through-a-path-prefix-index"></a>

## A folder's direct members are read through a path-prefix index

Specification `20261223-084721-a-folder-s-direct-members-are-read-through-a-path-prefix-index`, version 1

Songs carry a btree index on (library_id, normalized_path) with text_pattern_ops, so the anchored prefix LIKE that selects a folder's direct members is an index range scan under the production collation. One statement reads one folder; names containing %, _ or a backslash match literally, and nested descendants and other libraries' songs are excluded.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/test_scan_persistence_pg.py`

<a id="20261221-102010-any-other-mood-replacement-failure-is-an-infrastructure-failure"></a>

## A mood replacement that cannot complete within its attempts is an infrastructure failure

Specification `20261221-102010-any-other-mood-replacement-failure-is-an-infrastructure-failure`, version 3

When every attempt fails, the result is INFRA_FAILURE and nothing from the batch is stored. A conflict that clears on retry, such as a duplicate edge committed by another writer, completes normally. An infrastructure failure is never reported as a missing locator.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261221-102010-a-mood-replacement-whose-commit-outcome-is-unknown-is-reported-as-ambigu"></a>

## A mood replacement whose commit outcome is unknown is retried, and a write that landed is not repeated

Specification `20261221-102010-a-mood-replacement-whose-commit-outcome-is-unknown-is-reported-as-ambigu`, version 3

A commit whose outcome is unknown (SQLSTATE 40003, or a connection lost or acknowledgement dropped during COMMIT) is retried like any other failure. The retry reads the stored state first, so a write that did land ends as UNCHANGED instead of being applied twice.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/characterization/test_mood_owner_pg_faults.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261221-073411-a-song-has-at-most-one-calibration-marker"></a>

## A song has at most one calibration marker

Specification `20261221-073411-a-song-has-at-most-one-calibration-marker`, version 2

Each song has at most one mood calibration marker (song_id is the primary key) recording the calibration version its derived mood tags were computed against, a string of up to 255 characters constrained to 32 lowercase hex characters; deleting the song deletes its marker; no history or registry tables hold earlier markers.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/migrations/test_current_schema_baseline.py`

<a id="20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song"></a>

## A stored tag is an identity of namespace, name and value with no per-song fields

Specification `20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song`, version 2

A stored tag is a reusable identity of exactly (namespace, name, value): namespace is required (never NULL), the combination is unique, and the tag row carries no source, confidence, tier, parent or created_at; per-song provenance (confidence, source, created_at) lives on the song-tag assignment row.

Serves:

- [The PostgreSQL schema is defined only by its Alembic migrations](requirements.md#20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n)

Proven by:

- `tests/unit/persistence/migrations/test_current_schema_baseline.py`

<a id="20261223-084721-hydrating-songs-as-a-batch-leaves-the-same-rows-as-hydrating-each-song-a"></a>

## Hydrating songs as a batch leaves the same rows as hydrating each song alone

Specification `20261223-084721-hydrating-songs-as-a-batch-leaves-the-same-rows-as-hydrating-each-song-a`, version 1

For any inputs, hydrate_songs_batch leaves the same song tags (values, namespaces, edge order and creation order of new tags), durations, state assignments and kept owner tags as hydrate_song called on each input in order. A song whose input has no tags ends with none but its kept owner tags; a song repeated in a batch ends with the tags of its last input and the duration of its first input that has one.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/test_tag_batch_hydration_pg.py`

<a id="20261221-102010-mood-replacements-for-the-same-song-serialize-on-the-song-row"></a>

## Mood replacements for the same song serialize on the song row

Specification `20261221-102010-mood-replacements-for-the-same-song-serialize-on-the-song-row`, version 3

A mood replacement locks the song rows it writes, in a fixed order, before replacing their mood tags, so an overlapping write for the same song waits and then replaces the result completely; a failed write releases the locks by rolling back.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st"></a>

## Persistence is synchronous with one session per thread and translates storage errors

Specification `20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st`, version 1

Database access is synchronous, each thread has its own session returned to the pool after its unit of work, and every read closes the transaction it opened. Database errors become storage-agnostic persistence exceptions before reaching higher layers.

Serves:

- [Callers speak domain entities; persistence internals stay hidden](requirements.md#20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden)

Proven by:

- `tests/characterization/test_ml_write_typed_aggregate.py`
- `tests/characterization/test_read_transactions_close_pg.py`
- `tests/characterization/test_song_move_atomic_intent.py`
- `tests/unit/components/library/test_library_song_query_comp.py`
- `tests/unit/persistence/api/test_song_recovery_concurrency.py`
- `tests/unit/persistence/database/test_ml_inference_repo_scope.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/persistence/sql/test_exception_mapping.py`

<a id="20261222-023510-relinking-a-tag-is-duplicate-safe-and-reports-moved-skipped-and-orphaned"></a>

## Relinking a tag is duplicate-safe and reports moved, skipped and orphaned counts

Specification `20261222-023510-relinking-a-tag-is-duplicate-safe-and-reports-moved-skipped-and-orphaned`, version 2

Relinking moves song-tag edges from one tag identity to another. It is duplicate-safe: collisions are skipped and reported, non-colliding source edges move, and source orphaning is reported, all as moved, skipped and orphaned counts in the typed result.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/persistence/api/test_facade_regression.py`

<a id="20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl"></a>

## Shutdown finishes local teardown whether or not the database is reachable

Intent `20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl`, version 1

Watchers, workers and monitors stop before database bookkeeping. A database failure during that last step is logged and shutdown completes. The container allows enough graceful-stop time.

Served by:

- [A worker shutting down waits a bounded time for its pending write](workers.md#20261221-073411-a-worker-shutting-down-waits-at-most-30-seconds-for-its-pending-write)
- [Stopping the application cancels running pipeline jobs before it stops the workers](build.md#20261223-194624-stopping-the-application-cancels-running-pipeline-jobs-before-it-stops-t)

Proven by:

- `tests/unit/services/test_file_watcher_svc.py`
- `tests/unit/test_app.py`

<a id="20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits"></a>

## Song hydration is an atomic, idempotent intent with bounded batch commits

Specification `20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits`, version 4

Hydrating a song must verify that it exists, replace its parsed and canonical entity tag relationships, fill duration only when it is not already set, and transition the hydration state while preserving unrelated state axes. A failure must roll back all writes for that song. Batch hydration must process bounded chunks, commit each chunk atomically, skip a failed chunk without counting it, and continue with later chunks; repeated inputs must be harmless.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/integration/test_song_hydration_pg.py`
- `tests/unit/components/metadata/test_entity_seeding_comp.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/persistence/database/test_song_state_repo.py`
- `tests/unit/services/test_tag_extraction_worker.py`

<a id="20261221-102010-song-locators-are-resolved-per-library-in-chunks-of-5-000-against-the-un"></a>

## Song locators are resolved per library in bounded chunks against the unique path index

Specification `20261221-102010-song-locators-are-resolved-per-library-in-chunks-of-5-000-against-the-un`, version 3

Resolving many song locators is done per library, on the normalized path, in chunks of SONG_RESOLVE_BATCH (a constant in nomarr/helpers/constants/db_batches.py) against the unique (library, normalized path) index, so a library-sized resolve stays inside the statement time limit. A locator given twice resolves once, and a locator that does not resolve is left out of the answer.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)

Proven by:

- `tests/characterization/pg_schema/test_resolve_song_ids_pg.py`
- `tests/unit/persistence/database/test_app_repo.py`

<a id="20261221-061019-song-tag-assignments-preserve-complete-domain-provenance"></a>

## Song-tag assignments preserve complete domain provenance

Specification `20261221-061019-song-tag-assignments-preserve-complete-domain-provenance`, version 4

A song-tag assignment is a domain value associated with a SongIdentity and a TagRef. Persistence preserves the tag namespace, value, confidence, and source provenance when reading and replacing assignments. Tag operations resolve natural song and tag identities internally.

Serves:

- [Callers speak domain entities; persistence internals stay hidden](requirements.md#20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/integration/test_song_hydration_pg.py`
- `tests/unit/helpers/dataclasses/test_song_tag_dataclass.py`
- `tests/unit/persistence/api/test_facade_contracts.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_facade_identity_bridge.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/persistence/mappers/test_song_tag_mapper.py`
- `tests/unit/persistence/migrations/test_current_schema_baseline.py`

<a id="20261222-023508-a-revision-on-develop-is-never-edited-and-the-revision-chain-has-one-hea"></a>

## Until 1.0 the schema is one baseline revision; from 1.0 on revisions stack on one head and are never edited

Intent `20261222-023508-a-revision-on-develop-is-never-edited-and-the-revision-chain-has-one-hea`, version 2

Until the 1.0 release the database schema is a single Alembic baseline revision, edited in place: a schema change is folded into it, and existing databases are brought to it once by hand (schema edit plus restamp of alembic_version). From the 1.0 release on, revisions already on develop are never edited, because installations have run them; a schema change is a new revision stacked on develop's head, and a branch adding one rebases onto that head before it merges, so the chain always has one head.

Proven by:

- `tests/unit/persistence/migrations/test_current_schema_baseline.py`
