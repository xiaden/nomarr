# Search, similarity and the library map

[All specifications](README.md)

<a id="20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"></a>

## A background task makes the vibe vector of every song that lacks a current one

Specification `20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c`, version 5

Songs that have no vibe vector made by the installed model version are embedded by a background task.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)
- [A vibe vector counts only if the installed model made it](requirements.md#20261224-111040-a-vibe-vector-counts-only-if-the-installed-model-made-it)

Proven by:

- `tests/characterization/pg_schema/test_vibe_missing_among_pg.py`
- `tests/characterization/pg_schema/test_vibe_vectors_pg.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261224-111040-a-fault-of-the-model-or-the-database-fails-the-vibe-run-not-song-after-s"></a>

## A fault of the model or the database fails the vibe run, not song after song

Intent `20261224-111040-a-fault-of-the-model-or-the-database-fails-the-vibe-run-not-song-after-s`, version 1

Only a file that cannot be read counts against its song. A fault of the decoder, the model or the database ends the run as failed, and so do several failures of the model in a row.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261224-111040-a-finished-vibe-run-moves-what-it-made-into-search"></a>

## A finished vibe run moves what it made into search

Intent `20261224-111040-a-finished-vibe-run-moves-what-it-made-into-search`, version 1

When a run ends, the vectors it made are moved to the searchable tier.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_svc.py`

<a id="20261224-111040-a-new-map-layout-replaces-the-old-one-in-one-step"></a>

## A new map layout replaces the old one in one step

Intent `20261224-111040-a-new-map-layout-replaces-the-old-one-in-one-step`, version 1

A rebuild replaces the stored layout and all its points in one step.

Serves:

- [Explore shows the whole library as one zoomable map where songs that sound alike sit close together](requirements.md#20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou)

Proven by:

- `tests/characterization/pg_schema/test_library_map_pg.py`

<a id="20261224-111124-a-settled-map-is-rebuilt-at-most-once-an-interval"></a>

## A settled map is rebuilt at most once an interval

Specification `20261224-111124-a-settled-map-is-rebuilt-at-most-once-an-interval`, version 1

Once a map holds enough songs to be settled, a full rebuild starts at most once per interval, and new songs are placed on the current layout meanwhile (constants in nomarr/helpers/constants).

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)
- [Explore shows the whole library as one zoomable map where songs that sound alike sit close together](requirements.md#20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou)

Proven by:

- `tests/unit/services/test_library_map_svc.py`

<a id="20261221-073412-a-similar-tracks-search-refuses-an-unknown-backbone-a-missing-index-and-"></a>

## A similar-tracks search refuses an unknown backbone, a missing index and a missing seed vector distinctly

Specification `20261221-073412-a-similar-tracks-search-refuses-an-unknown-backbone-a-missing-index-and-`, version 2

The similar-tracks search raises ValueError 'Unknown backbone' for an undiscovered backbone before touching the index (mapped to 400, not 503), and VectorIndexUnavailableError when the backbone has no vector index (checked before the seed lookup).

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)

Proven by:

- `tests/unit/services/domain/test_vector_search_svc.py`

<a id="20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1"></a>

## A similarity match names its song and backbone and scores by cosine similarity

Specification `20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1`, version 3

Each match from a similarity search names the song by its token and the backbone it came from, and scores it as cosine similarity, clamped to -1..1 (identical vectors score 1, opposite ones -1). The stored vector is returned only when asked for. No matches gives an empty result.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/unit/persistence/database/test_vector_repo.py`

<a id="20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-"></a>

## A song path interpolates between the two songs' embeddings and evens out the step lengths

Specification `20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-`, version 1

A song path of N songs starts at the start song and ends at the end song. Each step between them has a target: the spherical interpolation, on unit-normalised embeddings of the chosen backbone, between the start and end vectors at fraction i/(N-1). The candidates of a step are the nearest songs to its target in the vector index (a constant in nomarr/helpers/constants/song_mix.py). The first pick takes the nearest free candidate; a fixed number of smoothing rounds then revisit each step and rank its candidates by how close their hops to the previous and next song come to the path's average hop, plus a weighted distance from the step's target, so consecutive steps are about equally far apart. A path built this way has a smaller spread of hop lengths than the plain interpolated pick.

Serves:

- [Song path and song alchemy build playlists by moving through the sound space, interactively](requirements.md#20261223-055551-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_song_path_comp.py`

<a id="20261224-111040-a-song-that-is-analysed-but-not-yet-indexed-can-start-a-path-or-a-mix"></a>

## A song that is analysed but not yet indexed can start a path or a mix

Intent `20261224-111040-a-song-that-is-analysed-but-not-yet-indexed-can-start-a-path-or-a-mix`, version 1

A song whose vector is stored but not yet moved to the search index can be used in a song path or song alchemy.

Serves:

- [Song path and song alchemy build playlists by moving through the sound space, interactively](requirements.md#20261223-055551-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s)

Proven by:

- `tests/characterization/test_vibe_pipeline_pg.py`
- `tests/unit/components/ml/vectors/test_song_mix_hot_seeds.py`

<a id="20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis"></a>

## A song's vibe vector is the normalised mean of its 10 s windows' normalised vectors

Specification `20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis`, version 1

The song's 32 kHz mono waveform is cut into non-overlapping 10 s windows; a last window shorter than 10 s is kept when it is at least 2 s and is cut to whole seconds (so the GPU sees eight window shapes, not one per song); a song under 2 s is one window. Full windows run in a fixed batch of 8 (a short final batch repeats its last row and drops the repeats). Each window vector is normalised, the mean is normalised again, and the result has 512 numbers.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_vibe_audio_comp.py`

<a id="20261223-194624-a-tag-matrix-request-with-more-tags-on-an-axis-than-the-limit-is-refused"></a>

## A tag matrix request with more tags on an axis than the limit is refused, not trimmed

Specification `20261223-194624-a-tag-matrix-request-with-more-tags-on-an-axis-than-the-limit-is-refused`, version 1

Each axis takes at most a fixed number of tags (a constant in nomarr/helpers/constants); the limit is part of the API contract.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/interfaces/web/test_analytics_if.py`

<a id="20261223-060105-a-text-query-is-embedded-on-the-cpu-with-the-model-s-instruction-in-fron"></a>

## A text query is embedded on the CPU with the model's instruction in front, and recent query vectors are reused

Specification `20261223-060105-a-text-query-is-embedded-on-the-cpu-with-the-model-s-instruction-in-fron`, version 1

The query is prefixed with the instruction from the model's config.json, tokenized and run through the 8-bit text encoder on the CPU, loaded on the first search rather than at startup. The vector has 512 numbers and length 1. The vectors of the 64 most recent queries are kept, so a repeated query runs no model.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_vibe_text_comp.py`

<a id="20261224-111124-a-vibe-backfill-process-that-dies-is-reported-and-retried"></a>

## A vibe backfill process that dies is reported and retried

Specification `20261224-111124-a-vibe-backfill-process-that-dies-is-reported-and-retried`, version 1

A process that dies is reported in words a person can read and retried by the same policy.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)
- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_text_search_svc.py`
- `tests/unit/services/test_vibe_backfill_worker.py`

<a id="20261224-111040-a-vibe-backfill-process-whose-application-has-died-ends-by-itself"></a>

## A vibe backfill process whose application has died ends by itself

Intent `20261224-111040-a-vibe-backfill-process-whose-application-has-died-ends-by-itself`, version 1

The process ends its work when the application that started it has gone.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_vibe_backfill_worker.py`

<a id="20261221-012441-an-outdated-or-damaged-index-cache-is-rebuilt-only-a-damaged-one-is-logg"></a>

## An outdated or damaged index cache is rebuilt; only a damaged one is logged as a fault

Specification `20261221-012441-an-outdated-or-damaged-index-cache-is-rebuilt-only-a-damaged-one-is-logg`, version 2

Each saved index (sound neighbours, mood index, mood subspace, section index) records the format it was written in. One written in an older format is rebuilt, and the rebuild is logged as one INFO line with no traceback, because it is the expected path after an upgrade. A damaged index file is rebuilt too, and logged as a warning with its traceback, because damage is a fault worth investigating.

Serves:

- [Telemetry and logs stay low-volume and free of credentials](requirements.md#20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_sound_neighbour_comp.py`
- `tests/unit/services/test_cache_self_maintenance.py`
- `tests/unit/services/test_sound_neighbour_svc_outdated_cache.py`

<a id="20261221-061057-cold-only-deterministic-postgresql-vector-retrieval"></a>

## Cold-only, deterministic PostgreSQL vector retrieval

Specification `20261221-061057-cold-only-deterministic-postgresql-vector-retrieval`, version 3

ANN retrieval queries only cold vectors. An empty cold collection short-circuits to an empty result without issuing an ANN query. PostgreSQL vector searches constrain by backbone and use the pgvector HNSW search configuration with strict ordering; query thoroughness may be selected through the repository's ef_search policy.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/characterization/pg_schema/test_vector_backbones_pg.py`
- `tests/unit/components/ml/vectors/test_ml_vector_retrieve_comp.py`
- `tests/unit/persistence/database/test_vector_repo.py`

<a id="20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea"></a>

## Distributed locks are exclusive, expire and are released only by their owner

Specification `20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea`, version 5

A distributed lock is exclusive, an expired lock is replaced, and release by a non-owner or of a missing lock is refused. Takeover and release act on the lock that was read, so a lock renewed or replaced in between is left alone.

Serves:

- [A song is worked on by one background worker at a time, and pending work survives restarts](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

Proven by:

- `tests/unit/components/platform/test_locks_comp.py`
- `tests/unit/persistence/database/test_app_repo.py`

<a id="20261224-111124-each-vibe-vector-is-stored-on-its-own"></a>

## Each vibe vector is stored on its own

Specification `20261224-111124-each-vibe-vector-is-stored-on-its-own`, version 1

Each vector is stored on its own, so ending the process loses nothing.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

<a id="20261223-060106-every-newly-analysed-song-gets-a-vibe-vector-in-its-analysis-and-a-vibe-"></a>

## Every newly analysed song gets a vibe vector in its analysis, and a vibe failure never fails the analysis

Specification `20261223-060106-every-newly-analysed-song-gets-a-vibe-vector-in-its-analysis-and-a-vibe-`, version 1

When the vibe model is installed, the analysis decodes the song at 32 kHz, embeds it and stores the vector under backbone vibe in the same transaction as the song's other results. If the decode or the model fails, the song is analysed and tagged as if text search did not exist, and the failure is logged.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_vibe.py`
- `tests/unit/components/ml/text_search/test_ml_vibe_text_comp.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks"></a>

## Hot vectors are promoted to the cold tier in bounded chunks

Specification `20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks`, version 1

Newly inserted vectors are hot. Promotion moves them to the cold tier in chunks of VECTOR_DRAIN_BATCH (a constant in nomarr/helpers/constants/db_batches.py), each chunk committed separately, so no statement or row lock exceeds the database load limits.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)
- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)

Proven by:

- `tests/characterization/pg_schema/test_vector_backbones_pg.py`

<a id="20261221-073411-idle-vector-promotion-runs-one-promotion-per-backbone-at-a-time-under-a-"></a>

## Idle vector promotion runs one promotion per backbone at a time under a distributed lock

Specification `20261221-073411-idle-vector-promotion-runs-one-promotion-per-backbone-at-a-time-under-a-`, version 4

Idle workers promote hot vectors for each backbone that has them, but only after taking a per-backbone distributed lock (with a fixed lifetime, a constant in nomarr/helpers/constants); a backbone whose lock is held elsewhere is skipped; the lock is always released, including when promotion fails (that backbone then counts as not promoted); the return value is the number of backbones promoted.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)
- [A song is worked on by one background worker at a time, and pending work survives restarts](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_vector_idle_promotion_comp.py`
- `tests/unit/workflows/platform/test_idle_promotion_vectors_wf.py`

<a id="20261223-060106-installing-the-vibe-model-does-not-change-the-model-suite-hash"></a>

## Installing the vibe model does not change the model suite hash

Specification `20261223-060106-installing-the-vibe-model-does-not-change-the-model-suite-hash`, version 1

The model suite hash that stamps every analysed song covers the head and backbone models only. The files under the vibe model folder are left out, so adding or updating text search never marks the library as needing re-analysis for tags.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)
- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/components/ml/onnx/test_vibe_model_suite_hash.py`

<a id="20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n"></a>

## Mood analysis counts songs per mood in each tier, ordered by count then name

Specification `20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n`, version 2

Mood analysis counts songs (not assignments) per mood in each tier (strict, regular, loose), splits compound values such as (happy,sad), orders moods by count then name, and lists the top 20 per tier and 30 overall in the distribution; it can be limited to one library by UUID.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/pg_schema/test_mood_tier_counts_pg.py`
- `tests/unit/components/analytics/test_analytics_comp.py`
- `tests/unit/components/analytics/test_mood_analysis_comp.py`

<a id="20261221-073412-mood-correlations-are-shares-of-the-songs-carrying-the-first-mood"></a>

## Mood correlations are shares of the songs carrying the first mood

Specification `20261221-073412-mood-correlations-are-shares-of-the-songs-carrying-the-first-mood`, version 3

Mood-to-mood correlation is songs with both over songs with the first mood, rounded to 3 places, for every mood any song carries against every mood including itself (a mood with itself is 1.0); no mood or correlate is left out, so an empty cell in the grid means no song has both. Mood-to-tier correlation is songs with the mood and the tier value over songs with the mood, for every tier value, the tier tags being every name ending _tier.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/components/analytics/test_analytics_comp.py`
- `tests/unit/components/analytics/test_mood_analysis_comp.py`

<a id="20261221-073412-mood-coverage-per-tier-is-the-share-of-songs-carrying-any-mood-of-that-t"></a>

## Mood coverage per tier is the share of songs carrying any mood of that tier

Specification `20261221-073412-mood-coverage-per-tier-is-the-share-of-songs-carrying-any-mood-of-that-t`, version 2

Coverage per tier is the share of the library's songs carrying any mood of that tier, rounded to one decimal, and zero songs gives 0 in every tier.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/components/analytics/test_mood_analysis_comp.py`

<a id="20261224-111040-no-vibe-run-starts-while-its-stored-mode-cannot-be-asked-for"></a>

## No vibe run starts while its stored mode cannot be asked for

Intent `20261224-111040-no-vibe-run-starts-while-its-stored-mode-cannot-be-asked-for`, version 1

While the database cannot be asked for the stored mode, no run starts; it is asked again at the next check.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_backfill_mode.py`

<a id="20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript"></a>

## POST /api/web/text-search returns the library songs closest to a description and answers 503 when search cannot run

Specification `20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript`, version 1

The endpoint takes a query (1 to 500 characters after trimming) and a limit (default 50, at most 500) and returns songs ordered by cosine similarity to the query vector, each with its score. A blank or too long query answers 422. When the vibe model is not installed, or no song has a vibe vector yet, it answers 503 with the reason. It reads only; it never changes a song, a tag or a file.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `tests/unit/facades/test_text_search.py`
- `tests/unit/services/test_text_search_unreadable.py`

<a id="20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an"></a>

## Rebuilding a backbone's HNSW index runs without the statement timeout and leaves no invalid copy

Specification `20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an`, version 1

Building or rebuilding a backbone's cold-tier HNSW index (CREATE INDEX CONCURRENTLY / REINDEX INDEX CONCURRENTLY) runs on its own autocommit connection with statement_timeout = 0 and maintenance_work_mem = HNSW_BUILD_MEMORY, because a whole-library build outlasts the engine's 30 s statement timeout. An interrupted concurrent rebuild leaves an invalid <index>_ccnew* copy that PostgreSQL keeps updating on every write; the rebuild drops such copies before it starts and again if it fails.

Proven by:

- `tests/characterization/pg_schema/test_vector_backbones_pg.py`

<a id="20261223-194624-similar-songs-leave-out-confirmed-seasonal-songs-unless-the-starting-son"></a>

## Similar songs leave out confirmed seasonal songs unless the starting song is seasonal

Specification `20261223-194624-similar-songs-leave-out-confirmed-seasonal-songs-unless-the-starting-son`, version 2

A similar-tracks search from an ordinary song returns no song the user confirmed for a season kept out of everyday mixes; from a confirmed song of such a season it may.

Serves:

- [A holiday's songs appear in that holiday's mix, and the user says for each holiday whether they also stay out of everyday mixes](requirements.md#20261223-055500-seasonal-songs-stay-out-of-everyday-mixes-and-appear-in-their-season-s-m)

Proven by:

- `tests/unit/services/domain/test_vector_search_svc.py`

<a id="20261224-111124-songs-behind-an-unavailable-library-folder-make-the-run-fail-not-the-son"></a>

## Songs behind an unavailable library folder make the run fail, not the songs

Specification `20261224-111124-songs-behind-an-unavailable-library-folder-make-the-run-fail-not-the-son`, version 1

A song whose library folder is unavailable is not remembered that way: the songs of the other libraries are made and the run then counts as failed, so the retry policy decides when to try again.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_unreadable.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261222-023509-stale-promotion-locks-are-reaped-before-each-promotion-pass"></a>

## Stale promotion locks are reaped before each promotion pass

Specification `20261222-023509-stale-promotion-locks-are-reaped-before-each-promotion-pass`, version 3

Before each vector-promotion pass, vector_promotion locks whose lifetime has ended are reaped so a dead worker cannot block promotion; no other lock kind is reaped.

Serves:

- [A song is worked on by one background worker at a time, and pending work survives restarts](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

Proven by:

- `tests/unit/workflows/platform/test_idle_promotion_vectors_wf.py`

<a id="20261224-111040-startup-releases-the-gpu-memory-promise-of-a-crashed-vibe-backfill"></a>

## Startup releases the GPU memory promise of a crashed vibe backfill

Intent `20261224-111040-startup-releases-the-gpu-memory-promise-of-a-crashed-vibe-backfill`, version 1

At startup the GPU memory promise that a crashed run left behind is released.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)
- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_supervisor.py`

<a id="20261224-111040-text-search-is-on-only-when-every-file-of-its-model-is-installed"></a>

## Text search is on only when every file of its model is installed

Intent `20261224-111040-text-search-is-on-only-when-every-file-of-its-model-is-installed`, version 1

Text search is available only when every file of the vibe model is installed.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_vibe_text_comp.py`
- `tests/unit/scripts/test_fetch_vibe_model.py`

<a id="20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild"></a>

## The library map builds itself, places new songs beside their closest match and rebuilds once enough of the library has changed

Specification `20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild`, version 3

With no layout for the playlist backbone and cold vectors to build from, one background build starts (at startup and on any map request); a second trigger during a build starts nothing and a manual Build from the UI shares the same task. A build reports phase and progress and stops after the unit of work in hand when asked. Songs that gained a vector after the build are placed beside the song of the layout they sound most like, in the background, without a rebuild, and a point is never moved by placement. A stored layout drawn by an algorithm Nomarr does not have is rebuilt by itself, and answers until the new one is stored. When the songs placed since the build plus the songs removed since it reach LIBRARY_MAP_REBUILD_FRACTION of the songs it was built from, a full rebuild starts. A failed build retries by the same bounded policy as the other caches (CACHE_BUILD_ATTEMPTS, CACHE_BUILD_RETRY_DELAYS_SECONDS) and a manual Build starts the count again. With nothing to build from, nothing starts.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)
- [Explore shows the whole library as one zoomable map where songs that sound alike sit close together](requirements.md#20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou)

Proven by:

- `tests/characterization/pg_schema/test_library_map_pg.py`
- `tests/unit/components/ml/vectors/test_ml_library_map_comp.py`
- `tests/unit/facades/test_library_map.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co"></a>

## The library map layout is a stored cache computed from one backbone's cold vectors by a replaceable algorithm

Specification `20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co`, version 4

The layout is stored in the database: one row per backbone (algorithm name, parameters, what the algorithm needs to place new songs, the vector signature, counts, build time, a revision) and one row per song (x and y on the flat map, and three coordinates in space). It is computed from the cold-tier vectors of that backbone by a layout algorithm chosen by name from one registry; every algorithm lays vectors out twice, on a plane and in space, and can place further vectors in both afterwards. The algorithm is UMAP on sound alone, without moods: 49 closest songs by cosine, started from the two (in space, three) widest principal axes, with a fixed seed, so an unchanged library gives the same map. Asking how current the layout is does not read what placing needs, which is megabytes. Flat coordinates are scaled to the unit square with the extreme tails clipped so a few outliers do not squash the rest; those in space put nearly all songs in a ball round the middle of the unit cube, so that the map can turn without swinging out of view. The map is built for the backbone the playlist and similarity features use (config pp_backbone_id) unless the power tools ask for another installed backbone. A song whose row is deleted takes its point with it. Magic numbers (tail clip, minimum songs, rebuild fraction) are named constants.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)
- [Explore shows the whole library as one zoomable map where songs that sound alike sit close together](requirements.md#20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou)

Proven by:

- `tests/characterization/pg_schema/test_library_map_pg.py`
- `tests/unit/components/ml/vectors/test_ml_library_map_comp.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click"></a>

## The map's points are served as compact columnar data and hover and click details are resolved against the layout revision

Specification `20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click`, version 3

The points response carries the layout revision, the point count and the x and y of every point as two little-endian uint16 columns in base64, in a fixed song order, so 46,500 songs cost under 300 KB. The places in space are a response of their own, with three such columns in the same order.  Colouring is a separate response: one uint8 per point (a genre family index with the legend of families and their counts; a strongest mood index with the five moods and their counts, 255 for none, with a second uint8 for how pronounced it is; or the strongest tier a song reaches for one mood: 0 none, 1 loose, 2 regular, 3 strict). Titles, artists and song locators are not in the points response: a details request names point indices and the revision it was drawn from and returns the title, artist, album and locator of each, and a revision that no longer matches is refused with 409 so the client reloads the points. At most LIBRARY_MAP_DETAILS_MAX indices are accepted per request. Song storage ids never leave the server.

Serves:

- [Explore shows the whole library as one zoomable map where songs that sound alike sit close together](requirements.md#20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou)

Proven by:

- `tests/unit/facades/test_library_map.py`
- `tests/unit/helpers/test_library_map_codec_helper.py`
- `ui/src/areas/explore/libraryMap.test.ts`

<a id="20261224-111124-the-mode-of-the-vibe-backfill-outlives-a-restart"></a>

## The mode of the vibe backfill outlives a restart

Specification `20261224-111124-the-mode-of-the-vibe-backfill-outlives-a-restart`, version 1

The mode survives a restart and a library clear; a Continue that is refused leaves it unchanged.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/characterization/pg_schema/test_text_search_mode_store_pg.py`
- `tests/unit/services/test_text_search_backfill_mode.py`

<a id="20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba"></a>

## The mood mix and sound neighbour indexes build themselves once, in the background, with bounded retries

Specification `20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba`, version 2

At startup and on each request, the mood mix index and the sound neighbour index compare the signature of the data they were built from (count and newest write time of the musicnn embedding streams, or of the cold vectors) with the signature stored in the index (the mood mix index asks the database at most every CACHE_STALE_CHECK_SECONDS). A missing, old-format or out-of-date index starts exactly one background build; a second trigger during it starts nothing, and a manual Build shares the same task so the two never overlap. The signature is read before the build starts, so data written during a build leaves the result out of date. With nothing to build from, no build starts. A failed build is logged as an error and retried by the next trigger after CACHE_BUILD_RETRY_DELAYS_SECONDS, up to CACHE_BUILD_ATTEMPTS attempts in all (constants in nomarr/helpers/constants/retry_policy.py); after that only a manual Build or a restart starts one, and a manual Build starts the count again.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/unit/services/test_cache_self_maintenance.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261224-111040-the-vibe-backfill-ends-with-nomarr"></a>

## The vibe backfill ends with Nomarr

Intent `20261224-111040-the-vibe-backfill-ends-with-nomarr`, version 1

Shutting down tells the run to stop and waits for it only a bounded time.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_svc.py`

<a id="20261224-111124-the-vibe-backfill-gives-up-its-gpu-memory-promise-only-after-its-process"></a>

## The vibe backfill gives up its GPU memory promise only after its process has ended

Specification `20261224-111124-the-vibe-backfill-gives-up-its-gpu-memory-promise-only-after-its-process`, version 1

Its GPU memory promise is released only after the process has ended.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)
- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_supervisor.py`

<a id="20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped"></a>

## The vibe backfill has two stored modes, on and stopped

Specification `20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped`, version 1

The task has two stored modes. On (nothing stored, a value that cannot be read, or a person pressed Continue): it starts at startup and whenever the regular check finds songs missing, and retries by the shared build-retry policy. Stopped (a person pressed Stop): no automatic run until a person presses Continue.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_backfill_mode.py`
- `tests/unit/services/test_text_search_svc.py`

<a id="20261224-111124-the-vibe-backfill-is-the-prepare-search-step-on-home"></a>

## The vibe backfill is the Prepare search step on Home

Specification `20261224-111124-the-vibe-backfill-is-the-prepare-search-step-on-home`, version 1

It is the Prepare search step of the pipeline: Home shows its progress for each library, and lists it under what needs a person when it was stopped or failed.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)
- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `tests/characterization/pg_schema/test_vibe_missing_among_pg.py`
- `tests/unit/services/test_text_search_backfill_mode.py`
- `ui/src/lib/textSearch.test.ts`

<a id="20261224-111124-the-vibe-backfill-leaves-an-unreadable-song-alone-for-a-day"></a>

## The vibe backfill leaves an unreadable song alone for a day

Specification `20261224-111124-the-vibe-backfill-leaves-an-unreadable-song-alone-for-a-day`, version 1

A song whose file cannot be read is left alone by automatic runs for a day.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_text_search_svc.py`
- `tests/unit/services/test_text_search_unreadable.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261224-111124-the-vibe-backfill-leaves-the-gpu-to-analysis"></a>

## The vibe backfill leaves the GPU to analysis

Specification `20261224-111124-the-vibe-backfill-leaves-the-gpu-to-analysis`, version 1

While an analysis worker has work the process is ended and its GPU memory is given back, and an analysis worker waits a short, bounded time for that before it loads its models; the run says that it is waiting and continues, with its progress kept, when the workers are idle.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/infrastructure/test_worker_system_analysis_active.py`
- `tests/unit/services/test_discovery_worker_vibe_decode.py`
- `tests/unit/services/test_text_search_supervisor.py`
- `ui/src/lib/textSearch.test.ts`

<a id="20261224-111124-the-vibe-backfill-reports-progress-and-stops-within-seconds"></a>

## The vibe backfill reports progress and stops within seconds

Specification `20261224-111124-the-vibe-backfill-reports-progress-and-stops-within-seconds`, version 1

The task reports done and total, and Stop ends it within seconds.

Serves:

- [Every background job can be stopped, and a stopped job ends as cancelled and starts no further work](requirements.md#20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work)
- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_backfill_mode.py`
- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_vibe_backfill_worker.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority"></a>

## The vibe backfill runs in one process of its own at the lowest priority

Specification `20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority`, version 1

The work runs in one process of its own at the lowest priority: a few threads decode songs ahead and one model embeds them, on the GPU when the shared GPU memory accounting has room for it, otherwise on the CPU with a new attempt at the GPU after a while.

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)
- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_vibe_backfill_worker.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu"></a>

## The vibe model is packaged by a pinned, hash-checked download at image build, with its licence and credits shipped beside it

Specification `20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu`, version 2

The image build fetches the vibe model's files from one pinned Hugging Face revision, checks the SHA-256 of every file, and places them under the models directory's vibe folder together with the model's LICENSE and CREDITS.csv. NOTICE and build_resources/models/README.md state that the model files are Apache-2.0 (EfficientAT code MIT, Qwen3-Embedding-0.6B Apache-2.0), that the music it was trained on is CC0, CC BY and public domain with the credit list shipped, and what Nomarr changes in them (the audio graph's STFT step). A file whose hash differs fails the build.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `tests/unit/scripts/test_fetch_vibe_model.py`
- `ui/src/areas/settings/Licences.test.tsx`

<a id="20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and"></a>

## The vibe model's audio graph is rewritten for the GPU at image build, and must give the same vectors

Specification `20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and`, version 1

The image build rewrites the STFT step of the audio graph as a convolution, because the GPU cannot run the original. A rewritten graph whose vectors differ from the original's fails the build.

Serves:

- [The production image holds only what runs and is built from pinned sources](requirements.md#20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc)
- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `tests/unit/scripts/test_build_vibe_graph.py`

<a id="20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc"></a>

## The vibe text side tokenizes in plain Python and reproduces the reference token ids exactly

Specification `20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc`, version 1

The query tokenizer reads the model's own tokenizer.json (NFC, the Qwen2 word pattern, byte-level BPE, end token appended, left padding, at most 256 tokens) in plain Python, so text search adds no dependency to the runtime. Its ids equal those of the reference `tokenizers` library for the same text, and the text encoder's output for the model's parity queries matches parity.json.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_qwen_tokenizer_comp.py`

<a id="20261221-073412-top-mood-pairs-per-tier-count-songs-carrying-both-moods"></a>

## Top mood pairs per tier count songs carrying both moods

Specification `20261221-073412-top-mood-pairs-per-tier-count-songs-carrying-both-moods`, version 2

Top pairs per tier count songs carrying both moods, a looser tier includes the stricter tiers' moods, a mood a song carries twice counts once, ordered by count then names.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/components/analytics/test_mood_analysis_comp.py`

<a id="20261221-061057-vector-deletion-is-a-domain-operation-covering-all-registered-vector-nam"></a>

## Vector deletion is a domain operation covering all registered vector namespaces

Specification `20261221-061057-vector-deletion-is-a-domain-operation-covering-all-registered-vector-nam`, version 2

Deleting vectors for one or more library files must enumerate every registered vector namespace and remove all matching vector documents. The batch form is a no-op for an empty input and reports the total number of removed vector documents.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_vector_registry_comp.py`
- `tests/unit/persistence/api/test_ml_db.py`

<a id="20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-"></a>

## Vector matches below min_score are dropped after the limit and the rest return highest first

Specification `20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-`, version 2

The database applies the result limit first; matches whose score is below min_score (default 0.0, so zero similarity is kept and negatives are dropped; an explicit negative threshold keeps negatives) are dropped afterwards, so fewer than limit results can come back; matches lacking a stored vector are dropped; the rest are returned highest score first.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/unit/persistence/database/test_vector_repo.py`
- `tests/unit/services/domain/test_vector_search_svc.py`

<a id="20261221-073412-vector-statistics-report-hot-and-cold-embedding-counts-per-backbone"></a>

## Vector statistics report hot and cold embedding counts per backbone

Specification `20261221-073412-vector-statistics-report-hot-and-cold-embedding-counts-per-backbone`, version 2

For a backbone Nomarr reports how many embeddings are hot and how many are cold (these feed the vector status API and the idle-promotion decision); a tier with no rows counts as zero, an unknown backbone reports zeros, and counts change as promotion moves vectors from hot to cold.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/unit/persistence/database/test_vector_repo.py`

<a id="20261223-060106-vibe-vectors-are-moved-to-the-cold-tier-and-indexed-like-every-other-bac"></a>

## Vibe vectors are moved to the cold tier and indexed like every other backbone's

Specification `20261223-060106-vibe-vectors-are-moved-to-the-cold-tier-and-indexed-like-every-other-bac`, version 1

Idle promotion and vector statistics include the vibe backbone when its model is installed, so its vectors get the same partial HNSW index and are found by the same vector search.

Serves:

- [A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app](requirements.md#20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te)
- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/characterization/pg_schema/test_vibe_vectors_pg.py`
- `tests/unit/components/ml/onnx/test_vibe_model_suite_hash.py`

<a id="20261224-111124-writing-a-vibe-vector-touches-nothing-else-of-the-song"></a>

## Writing a vibe vector touches nothing else of the song

Specification `20261224-111124-writing-a-vibe-vector-touches-nothing-else-of-the-song`, version 1

Writing a vibe vector replaces only the song's vibe vector, never its output streams.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/characterization/pg_schema/test_vibe_vectors_pg.py`
