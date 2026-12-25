# Search, similarity and the library map

[All specifications](README.md)

<a id="20261223-060105-a-text-query-is-embedded-on-the-cpu-with-the-model-s-instruction-in-fron"></a>

## A description is embedded on the CPU, on the first search

Specification `20261223-060105-a-text-query-is-embedded-on-the-cpu-with-the-model-s-instruction-in-fron`, version 3

The text side is small, and the GPU belongs to analysis. The query carries the instruction the model was trained with in front. The vectors of the most recent queries are kept, so paging and repeating run no model.

Serves:

- [A typed description finds songs by how they sound, not by their tags](explore.md#20261224-131634-a-typed-description-finds-songs-by-how-they-sound-not-by-their-tags)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_vibe_text_comp.py`

<a id="20261225-230746-a-failed-index-build-is-retried-a-bounded-number-of-times"></a>

## A failed index build is retried a bounded number of times

Specification `20261225-230746-a-failed-index-build-is-retried-a-bounded-number-of-times`, version 1

A failed build is retried a bounded number of times with growing pauses.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/unit/services/test_cache_self_maintenance.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261225-230758-a-last-window-is-kept-when-it-is-at-least-2-s-and-is-cut-to-whole-second"></a>

## A last window is kept when it is at least 2 s and is cut to whole seconds

Specification `20261225-230758-a-last-window-is-kept-when-it-is-at-least-2-s-and-is-cut-to-whole-second`, version 1

The GPU sees eight window lengths and not one per song.

Serves:

- [A typed description finds songs by how they sound, not by their tags](explore.md#20261224-131634-a-typed-description-finds-songs-by-how-they-sound-not-by-their-tags)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_vibe_audio_comp.py`

<a id="20261225-230613-a-lock-is-released-only-by-its-holder"></a>

## A lock is released only by its holder

Intent `20261225-230613-a-lock-is-released-only-by-its-holder`, version 1

A lock is released only by its holder.

Serves:

- [A song is worked on by one background worker at a time](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

Proven by:

- `tests/unit/components/platform/test_locks_comp.py`

<a id="20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea"></a>

## A lock is taken over only when it has expired, and only the lock that was read

Specification `20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea`, version 7

Without the second condition a lock renewed between the look and the takeover would be stolen. A worker that died leaves its lock behind; it is removed once it has expired, and a live lock never is.

Serves:

- [A song is worked on by one background worker at a time](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

Proven by:

- `tests/unit/components/platform/test_locks_comp.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/workflows/platform/test_idle_promotion_vectors_wf.py`

<a id="20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-"></a>

## A minimum score is applied after the limit, so a search can return fewer matches than asked for

Specification `20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-`, version 3

The nearest songs are fetched first and the score is checked on them, because a score condition inside the search would stop pgvector from using its index. The minimum is 0 unless the request names one, so songs that point away are left out by default.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/unit/persistence/database/test_vector_repo.py`
- `tests/unit/services/domain/test_vector_search_svc.py`

<a id="20261225-230754-a-new-map-layout-replaces-the-old-one-in-one-step"></a>

## A new map layout replaces the old one in one step

Specification `20261225-230754-a-new-map-layout-replaces-the-old-one-in-one-step`, version 1

The new layout replaces the old one in one step, and the old one answers until then.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)
- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)
- [A stale cache keeps answering while it is rebuilt; only a missing cache makes the feature unavailable](requirements.md#20261225-230638-a-stale-cache-keeps-answering-while-it-is-rebuilt-only-a-missing-cache-m)

Proven by:

- `tests/characterization/pg_schema/test_library_map_pg.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261225-230804-a-search-asks-for-talk-by-its-words"></a>

## A search asks for talk by its words

Specification `20261225-230804-a-search-asks-for-talk-by-its-words`, version 1

Whether a search asks for talk is read from its words, not from its score: a joke can score as close to talk as a request for it does.

Serves:

- [Talk is left out of every playlist, mix and search result Nomarr makes](playlists.md#20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes)
- [Without the text search model nothing is taken for talk](explore.md#20261225-230721-without-the-text-search-model-nothing-is-taken-for-talk)

Proven by:

- `tests/unit/facades/test_text_search.py`

<a id="20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an"></a>

## A search index is built without the statement timeout

Specification `20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an`, version 3

Building an index over the whole library outlasts the 30 s every other statement gets.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)
- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/characterization/pg_schema/test_vector_backbones_pg.py`

<a id="20261225-230703-a-song-is-given-back-when-its-worker-has-too-little-free-ram"></a>

## A song is given back when its worker has too little free RAM

Intent `20261225-230703-a-song-is-given-back-when-its-worker-has-too-little-free-ram`, version 1

A worker with too little free RAM for its models gives the song back and tries again later.

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage"></a>

## A song is marked errored only for its own fault, never for an outage

Intent `20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage`, version 2

When a library folder is unavailable, or the database, the GPU or a model fails, the work waits or its run ends as failed, and the songs in hand are left as they were. Only a file that itself cannot be read or decoded counts against its song.

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/services/test_tag_extraction_batching.py`
- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_text_search_unreadable.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-"></a>

## A song path is smoothed after picking, so its steps are about equally far apart

Specification `20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-`, version 2

Each step has a target on the arc between the two songs' embeddings (spherical interpolation). Taking the nearest song to each target gives uneven hops, because songs are not spread evenly. So the first pick takes the nearest free candidate, and a fixed number of smoothing rounds then revisit each step and rank its candidates by how close their hops to the previous and next song come to the path's average hop, plus a weighted distance from the step's target.

Serves:

- [Song path and song alchemy build playlists by moving through the sound space](playlists.md#20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_song_path_comp.py`

<a id="20261224-131930-a-song-the-vibe-run-cannot-read-is-left-alone-for-a-day"></a>

## A song the vibe run cannot read is left alone for a day

Specification `20261224-131930-a-song-the-vibe-run-cannot-read-is-left-alone-for-a-day`, version 1

Without this the run would try the same broken files forever and never finish. The song is not counted as missing meanwhile, and is tried again after the day or when a person presses Continue.

Serves:

- [Nomarr keeps every song searchable by itself, without getting in the way of analysis](explore.md#20261224-131634-nomarr-keeps-every-song-searchable-by-itself-without-getting-in-the-way-)

Proven by:

- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_text_search_svc.py`
- `tests/unit/services/test_text_search_unreadable.py`

<a id="20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-"></a>

## A song's strongest mood is the one in which it ranks highest in the library

Specification `20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-`, version 7

Some moods score high for every song and would colour the whole map. A song with no mood score has no mood colour.

Serves:

- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)

Proven by:

- `tests/unit/facades/test_library_map.py`
- `ui/src/areas/explore/mapDots.test.ts`

<a id="20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis"></a>

## A song's vibe vector is the normalised mean of its 10 s windows

Specification `20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis`, version 4

The model hears 10 s at a time. Each window vector is normalised before the mean, so loud windows do not count more, and the mean is normalised again.

Serves:

- [A typed description finds songs by how they sound, not by their tags](explore.md#20261224-131634-a-typed-description-finds-songs-by-how-they-sound-not-by-their-tags)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_vibe_audio_comp.py`

<a id="20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-"></a>

## A track counts as talk when its sound is closer to descriptions of talk than to descriptions of music

Specification `20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-`, version 2

The text search model scores each track against five descriptions of talk and five of music. A track is talk when its best talk score is more than 0.03 above its best music score. A track without a vector made by the installed model is never talk. The set is worked out again when the vectors change.

Serves:

- [Talk is left out of every playlist, mix and search result Nomarr makes](playlists.md#20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes)
- [Without the text search model nothing is taken for talk](explore.md#20261225-230721-without-the-text-search-model-nothing-is-taken-for-talk)

Proven by:

- `tests/characterization/pg_schema/test_talk_pg.py`
- `tests/unit/facades/test_text_search.py`
- `tests/unit/services/test_text_search_talk.py`

<a id="20261224-131634-a-typed-description-finds-songs-by-how-they-sound-not-by-their-tags"></a>

## A typed description finds songs by how they sound, not by their tags

Intent `20261224-131634-a-typed-description-finds-songs-by-how-they-sound-not-by-their-tags`, version 2

The result is a suggestion that can be wrong, and the interface says so. Text search never changes a song, a tag or a file.

Served by:

- [A song's vibe vector is the normalised mean of its 10 s windows](explore.md#20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis)
- [A description is embedded on the CPU, on the first search](explore.md#20261223-060105-a-text-query-is-embedded-on-the-cpu-with-the-model-s-instruction-in-fron)
- [The query tokenizer is Nomarr's own Python, checked against the reference](explore.md#20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc)
- [The audio graph's STFT is rewritten as a convolution, because the GPU cannot run the original](explore.md#20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and)
- [A last window is kept when it is at least 2 s and is cut to whole seconds](explore.md#20261225-230758-a-last-window-is-kept-when-it-is-at-least-2-s-and-is-cut-to-whole-second)
- [Text search compares a description with each song's sound in the shared space of one text-and-audio model](explore.md#20261225-230801-text-search-compares-a-description-with-each-song-s-sound-in-the-shared-)

Proven by:

- `ui/src/areas/explore/TextSearch.test.tsx`

<a id="20261225-230750-an-index-in-an-older-format-is-rebuilt-without-being-logged-as-a-fault"></a>

## An index in an older format is rebuilt without being logged as a fault

Specification `20261225-230750-an-index-in-an-older-format-is-rebuilt-without-being-logged-as-a-fault`, version 1

An index in an older format is rebuilt without being logged as a fault.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_sound_neighbour_comp.py`
- `tests/unit/services/test_cache_self_maintenance.py`
- `tests/unit/services/test_sound_neighbour_svc_outdated_cache.py`

<a id="20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba"></a>

## An index knows it is outdated from the count and newest write time of its data

Specification `20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba`, version 5

Comparing the data itself would take as long as building. The signature is read before the build starts, so data written during a build leaves the result outdated and not wrongly current.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/unit/services/test_cache_self_maintenance.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261225-230714-analysis-has-priority-over-the-vibe-vector-run"></a>

## Analysis has priority over the vibe vector run

Intent `20261225-230714-analysis-has-priority-over-the-vibe-vector-run`, version 1

Analysis comes first, for the GPU and for the song: when the vibe model has no room or fails, the song is analysed and tagged as before.

Served by:

- [The vibe run is one process of its own that is ended when analysis has work](explore.md#20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority)
- [The vibe run stays on the CPU only for a limited time](explore.md#20261224-131930-the-vibe-run-stays-on-the-cpu-only-for-a-limited-time)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_vibe.py`
- `tests/unit/components/ml/text_search/test_ml_vibe_text_comp.py`
- `tests/unit/services/test_discovery_worker_vibe_decode.py`
- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261225-230754-by-genre-a-song-has-the-colour-of-the-first-of-its-genres-that-belongs-t"></a>

## By genre, a song has the colour of the first of its genres that belongs to a configured family

Specification `20261225-230754-by-genre-a-song-has-the-colour-of-the-first-of-its-genres-that-belongs-t`, version 1

By genre, a song has the colour of the first of its genres that belongs to a configured family.

Serves:

- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)

Proven by:

- `tests/characterization/pg_schema/test_tag_values_by_song_pg.py`
- `tests/unit/facades/test_library_map.py`

<a id="20261225-230757-details-of-a-map-point-are-sent-only-on-request-and-only-for-the-layout-"></a>

## Details of a map point are sent only on request and only for the layout drawn

Specification `20261225-230757-details-of-a-map-point-are-sent-only-on-request-and-only-for-the-layout-`, version 1

Details are asked for by point index together with the layout they were drawn from, and an outdated layout is refused with 409 so the page reloads the points.

Serves:

- [The map stays smooth with tens of thousands of songs](explore.md#20261225-230708-the-map-stays-smooth-with-tens-of-thousands-of-songs)

Proven by:

- `tests/unit/facades/test_library_map.py`

<a id="20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-"></a>

## Explore shows the whole library as one map where songs that sound alike sit close together

Intent `20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-`, version 2

Every analysed song is a point, and songs that sound alike (by the same backbone the similarity features use) sit near each other.

Served by:

- [A song's strongest mood is the one in which it ranks highest in the library](explore.md#20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-)
- [New songs are placed on the map without moving the others](explore.md#20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild)
- [The map is UMAP on sound alone, with a fixed seed, laid out in the plane and in space](explore.md#20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co)
- [A box on the map gives an even spread of what lies in it](interface.md#20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map)
- [The map on Home turns to the right however it was dragged](interface.md#20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive)
- [A new map layout replaces the old one in one step](explore.md#20261225-230754-a-new-map-layout-replaces-the-old-one-in-one-step)
- [By genre, a song has the colour of the first of its genres that belongs to a configured family](explore.md#20261225-230754-by-genre-a-song-has-the-colour-of-the-first-of-its-genres-that-belongs-t)
- [The extreme tails are clipped so that a few outliers do not squash the rest](explore.md#20261225-230754-the-extreme-tails-are-clipped-so-that-a-few-outliers-do-not-squash-the-r)
- [The map is drawn again only when a tenth of the library has changed](explore.md#20261225-230754-the-map-is-drawn-again-only-when-a-tenth-of-the-library-has-changed)
- [New songs reach the Home map without moving the dots already there](interface.md#20261225-230801-new-songs-reach-the-home-map-without-moving-the-dots-already-there)
- [The points of the map are read again if the map was drawn again](interface.md#20261225-230801-the-points-of-the-map-are-read-again-if-the-map-was-drawn-again)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_library_map_comp.py`

<a id="20261225-230750-invalid-index-copies-from-interrupted-builds-are-dropped-before-a-build-"></a>

## Invalid index copies from interrupted builds are dropped before a build and after a failed one

Specification `20261225-230750-invalid-index-copies-from-interrupted-builds-are-dropped-before-a-build-`, version 1

An interrupted build leaves an invalid copy that PostgreSQL keeps updating on every write, so such copies are dropped before a build and after a failed one.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)
- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/characterization/pg_schema/test_vector_backbones_pg.py`
- `tests/characterization/pg_schema/test_vector_index_validity_pg.py`

<a id="20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild"></a>

## New songs are placed on the map without moving the others

Specification `20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild`, version 6

Computing the map anew moves every point, and nobody could find a song where it was. A new song is placed beside the songs it sounds most like, and one unlike all others at the edge.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)
- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)
- [A stale cache keeps answering while it is rebuilt; only a missing cache makes the feature unavailable](requirements.md#20261225-230638-a-stale-cache-keeps-answering-while-it-is-rebuilt-only-a-missing-cache-m)

Proven by:

- `tests/characterization/pg_schema/test_library_map_pg.py`
- `tests/unit/components/ml/vectors/test_ml_library_map_comp.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261225-230746-new-vectors-are-moved-every-few-minutes-during-analysis-and-once-more-wh"></a>

## New vectors are moved every few minutes during analysis and once more when it ends

Specification `20261225-230746-new-vectors-are-moved-every-few-minutes-during-analysis-and-once-more-wh`, version 1

While songs are analysed this happens every few minutes, and once more when the workers run out of songs: a first analysis runs for hours, and similar songs, the map and search read the indexed part only.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)
- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/unit/services/infrastructure/test_worker_system_analysis_active.py`

<a id="20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks"></a>

## New vectors move to the indexed part in bounded chunks, by one worker per model

Specification `20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks`, version 5

Each chunk is committed by itself, so no lock is held longer than the load limits allow. It runs under a lock per backbone; a backbone another worker is moving is skipped. The vibe vectors move the same way.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)
- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)

Proven by:

- `tests/characterization/pg_schema/test_vector_backbones_pg.py`
- `tests/characterization/pg_schema/test_vibe_vectors_pg.py`
- `tests/unit/components/ml/onnx/test_vibe_model_suite_hash.py`
- `tests/unit/persistence/database/test_vector_repo.py`
- `tests/unit/services/test_text_search_svc.py`
- `tests/unit/workflows/platform/test_idle_promotion_vectors_wf.py`

<a id="20261224-131634-nomarr-keeps-every-song-searchable-by-itself-without-getting-in-the-way-"></a>

## Nomarr keeps every song searchable by itself, without getting in the way of analysis

Intent `20261224-131634-nomarr-keeps-every-song-searchable-by-itself-without-getting-in-the-way-`, version 2

New songs get their vibe vector during analysis. Songs without a current one get it from a background run that Nomarr starts on its own, also after a restart, until a person stops it.

Served by:

- [Stopping the vibe run is a stored decision, and only a person takes it back](explore.md#20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped)
- [A song the vibe run cannot read is left alone for a day](explore.md#20261224-131930-a-song-the-vibe-run-cannot-read-is-left-alone-for-a-day)

Proven by:

- `tests/characterization/pg_schema/test_vibe_missing_among_pg.py`
- `tests/characterization/pg_schema/test_vibe_vectors_pg.py`
- `tests/unit/services/test_text_search_svc.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`
- `ui/src/lib/textSearch.test.ts`

<a id="20261225-230750-one-build-of-an-index-runs-at-a-time-however-it-was-started"></a>

## One build of an index runs at a time, however it was started

Specification `20261225-230750-one-build-of-an-index-runs-at-a-time-however-it-was-started`, version 1

One build of an index runs at a time however it was started.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/unit/services/test_cache_self_maintenance.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261221-061057-cold-only-deterministic-postgresql-vector-retrieval"></a>

## Searches read only the indexed vectors, in strict order

Specification `20261221-061057-cold-only-deterministic-postgresql-vector-retrieval`, version 5

New vectors wait in a part of the table without an index, because keeping the index up to date on every insert slows analysis down. Searches read only the indexed part. pgvector's index can return results out of order, so strict ordering is switched on.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/characterization/pg_schema/test_vector_backbones_pg.py`
- `tests/unit/persistence/database/test_vector_repo.py`

<a id="20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped"></a>

## Stopping the vibe run is a stored decision, and only a person takes it back

Specification `20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped`, version 4

On is the default: the run starts at startup and whenever songs are missing. Stopped survives a restart and a library clear, and no automatic run starts until a person presses Continue. While the database cannot be asked which of the two holds, no run starts.

Serves:

- [Nomarr keeps every song searchable by itself, without getting in the way of analysis](explore.md#20261224-131634-nomarr-keeps-every-song-searchable-by-itself-without-getting-in-the-way-)
- [The vibe run can be watched and controlled on Home](explore.md#20261225-230717-the-vibe-run-can-be-watched-and-controlled-on-home)

Proven by:

- `tests/characterization/pg_schema/test_text_search_mode_store_pg.py`
- `tests/unit/services/test_text_search_backfill_mode.py`
- `tests/unit/services/test_text_search_svc.py`

<a id="20261225-230721-talk-stays-in-the-library-and-is-never-retagged"></a>

## Talk stays in the library and is never retagged

Intent `20261225-230721-talk-stays-in-the-library-and-is-never-retagged`, version 2

Talk stays in the library, in search by name, in Curate and on the map, and no tag or file is changed for it.

<a id="20261225-230801-text-search-compares-a-description-with-each-song-s-sound-in-the-shared-"></a>

## Text search compares a description with each song's sound in the shared space of one text-and-audio model

Specification `20261225-230801-text-search-compares-a-description-with-each-song-s-sound-in-the-shared-`, version 1

The model's weights may be shipped inside an AGPL application.

Serves:

- [A typed description finds songs by how they sound, not by their tags](explore.md#20261224-131634-a-typed-description-finds-songs-by-how-they-sound-not-by-their-tags)

<a id="20261224-131634-text-search-only-uses-vectors-made-by-the-installed-model"></a>

## Text search only uses vectors made by the installed model

Intent `20261224-131634-text-search-only-uses-vectors-made-by-the-installed-model`, version 1

A song's vibe vector counts only if the installed vibe model made it. Any change to the model's files or configuration gives it a new version; vectors of another version are made again and removed, and the vectors of other models are left alone.

Served by:

- [The vibe model is left out of the version that marks songs for analysis](analysis.md#20261223-060106-installing-the-vibe-model-does-not-change-the-model-suite-hash)

Proven by:

- `tests/characterization/pg_schema/test_vibe_vectors_pg.py`
- `tests/characterization/test_vibe_pipeline_pg.py`
- `tests/unit/components/ml/text_search/test_ml_vibe_audio_comp.py`
- `tests/unit/components/ml/text_search/test_ml_vibe_text_comp.py`
- `tests/unit/scripts/test_fetch_vibe_model.py`
- `tests/unit/services/test_discovery_worker_vibe_decode.py`
- `tests/unit/services/test_text_search_backfill_mode.py`

<a id="20261225-230708-text-search-stays-off-until-every-file-of-its-model-is-installed"></a>

## Text search stays off until every file of its model is installed

Intent `20261225-230708-text-search-stays-off-until-every-file-of-its-model-is-installed`, version 1

Search is on only when every file of the model is installed.

Served by:

- [The vibe model is downloaded at image build from one pinned revision and checked by hash](explore.md#20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_vibe_text_comp.py`

<a id="20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and"></a>

## The audio graph's STFT is rewritten as a convolution, because the GPU cannot run the original

Specification `20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and`, version 3

The original ran on one CPU thread and held the GPU up. The image build rewrites it, and fails when the rewritten graph's vectors differ from the original's.

Serves:

- [A typed description finds songs by how they sound, not by their tags](explore.md#20261224-131634-a-typed-description-finds-songs-by-how-they-sound-not-by-their-tags)

Proven by:

- `tests/unit/scripts/test_build_vibe_graph.py`

<a id="20261225-230754-the-extreme-tails-are-clipped-so-that-a-few-outliers-do-not-squash-the-r"></a>

## The extreme tails are clipped so that a few outliers do not squash the rest

Specification `20261225-230754-the-extreme-tails-are-clipped-so-that-a-few-outliers-do-not-squash-the-r`, version 1

The extreme tails are clipped so that a few outliers do not squash the rest.

Serves:

- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_library_map_comp.py`

<a id="20261225-230754-the-map-is-drawn-again-only-when-a-tenth-of-the-library-has-changed"></a>

## The map is drawn again only when a tenth of the library has changed

Specification `20261225-230754-the-map-is-drawn-again-only-when-a-tenth-of-the-library-has-changed`, version 1

The map is drawn again only when a tenth of the library has changed, and at most once an hour once it holds 1,000 songs.

Serves:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)
- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)
- [A stale cache keeps answering while it is rebuilt; only a missing cache makes the feature unavailable](requirements.md#20261225-230638-a-stale-cache-keeps-answering-while-it-is-rebuilt-only-a-missing-cache-m)

Proven by:

- `tests/unit/services/test_library_map_svc.py`

<a id="20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co"></a>

## The map is UMAP on sound alone, with a fixed seed, laid out in the plane and in space

Specification `20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co`, version 7

Moods are left out, so that colouring by mood shows something the layout did not put there. It uses the 49 closest songs by cosine and starts from the widest principal axes, so an unchanged library gives the same map.

Serves:

- [Explore shows the whole library as one map where songs that sound alike sit close together](explore.md#20261224-131634-explore-shows-the-whole-library-as-one-map-where-songs-that-sound-alike-)

Proven by:

- `tests/characterization/pg_schema/test_library_map_pg.py`
- `tests/unit/components/ml/vectors/test_ml_library_map_comp.py`
- `tests/unit/facades/test_library_map.py`

<a id="20261225-230708-the-map-says-plainly-that-its-distances-are-approximate"></a>

## The map says plainly that its distances are approximate

Intent `20261225-230708-the-map-says-plainly-that-its-distances-are-approximate`, version 1

The map says plainly that distances are approximate, because a flat map cannot keep every distance between songs.

<a id="20261225-230708-the-map-stays-smooth-with-tens-of-thousands-of-songs"></a>

## The map stays smooth with tens of thousands of songs

Intent `20261225-230708-the-map-stays-smooth-with-tens-of-thousands-of-songs`, version 1

The map stays smooth with tens of thousands of songs.

Served by:

- [The map's points are sent as packed columns](explore.md#20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click)
- [Details of a map point are sent only on request and only for the layout drawn](explore.md#20261225-230757-details-of-a-map-point-are-sent-only-on-request-and-only-for-the-layout-)

<a id="20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click"></a>

## The map's points are sent as packed columns

Specification `20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click`, version 6

Coordinates are two little-endian uint16 columns, so 46,500 songs cost under 300 KB.

Serves:

- [Web pages answer in under a second when warm](requirements.md#20261221-011205-web-pages-answer-in-under-a-second-when-warm)
- [The map stays smooth with tens of thousands of songs](explore.md#20261225-230708-the-map-stays-smooth-with-tens-of-thousands-of-songs)

Proven by:

- `tests/unit/helpers/test_library_map_codec_helper.py`
- `ui/src/areas/explore/libraryMap.test.ts`

<a id="20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc"></a>

## The query tokenizer is Nomarr's own Python, checked against the reference

Specification `20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc`, version 3

This keeps the compiled `tokenizers` library out of the image, which would be there for one function. The ids equal those of the reference `tokenizers` library for the same text.

Serves:

- [A typed description finds songs by how they sound, not by their tags](explore.md#20261224-131634-a-typed-description-finds-songs-by-how-they-sound-not-by-their-tags)

Proven by:

- `tests/unit/components/ml/text_search/test_ml_qwen_tokenizer_comp.py`

<a id="20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu"></a>

## The vibe model is downloaded at image build from one pinned revision and checked by hash

Specification `20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu`, version 5

A file whose SHA-256 differs fails the build.

Serves:

- [The production image holds only what runs and is built from pinned sources](requirements.md#20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc)
- [Text search stays off until every file of its model is installed](explore.md#20261225-230708-text-search-stays-off-until-every-file-of-its-model-is-installed)

Proven by:

- `tests/unit/scripts/test_fetch_vibe_model.py`

<a id="20261225-230653-the-vibe-model-ships-with-its-licence-and-credits"></a>

## The vibe model ships with its licence and credits

Intent `20261225-230653-the-vibe-model-ships-with-its-licence-and-credits`, version 1

The model's licence and the credits for the music it was trained on ship beside it.

Proven by:

- `tests/unit/scripts/test_fetch_vibe_model.py`
- `ui/src/areas/settings/Licences.test.tsx`

<a id="20261225-230717-the-vibe-run-can-be-watched-and-controlled-on-home"></a>

## The vibe run can be watched and controlled on Home

Intent `20261225-230717-the-vibe-run-can-be-watched-and-controlled-on-home`, version 1

The run shows its progress on Home, can be stopped and continued there, keeps what it made when it ends, and ends with Nomarr.

Served by:

- [Stopping the vibe run is a stored decision, and only a person takes it back](explore.md#20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped)

Proven by:

- `tests/characterization/pg_schema/test_vibe_missing_among_pg.py`
- `tests/unit/services/test_text_search_backfill_mode.py`
- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_vibe_backfill_worker.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority"></a>

## The vibe run is one process of its own that is ended when analysis has work

Specification `20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority`, version 4

Only the end of a process gives all its GPU memory back. It runs at the lowest priority, and is ended while an analysis worker has work, with its progress kept because every vector is stored by itself. Its GPU memory promise is released only after the process has ended. A process whose application has died ends by itself. An analysis worker waits a short, bounded time for it to leave, and then goes on.

Serves:

- [Analysis leaves the host machine usable](workers.md#20261224-131634-analysis-leaves-the-host-machine-usable)
- [Analysis has priority over the vibe vector run](explore.md#20261225-230714-analysis-has-priority-over-the-vibe-vector-run)

Proven by:

- `tests/unit/services/infrastructure/test_worker_system_analysis_active.py`
- `tests/unit/services/test_discovery_worker_vibe_decode.py`
- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_vibe_backfill_worker.py`
- `ui/src/lib/textSearch.test.ts`

<a id="20261224-131930-the-vibe-run-stays-on-the-cpu-only-for-a-limited-time"></a>

## The vibe run stays on the CPU only for a limited time

Specification `20261224-131930-the-vibe-run-stays-on-the-cpu-only-for-a-limited-time`, version 2

Without room on the GPU it works on the CPU, and after a while it ends so that a new process can try the GPU again. A machine without a GPU has no such limit.

Serves:

- [Analysis has priority over the vibe vector run](explore.md#20261225-230714-analysis-has-priority-over-the-vibe-vector-run)

Proven by:

- `tests/unit/services/test_text_search_supervisor.py`
- `tests/unit/services/test_vibe_backfill_worker.py`

<a id="20261225-230750-two-builds-of-the-index-of-one-sound-model-run-one-after-the-other"></a>

## Two builds of the index of one sound model run one after the other

Specification `20261225-230750-two-builds-of-the-index-of-one-sound-model-run-one-after-the-other`, version 1

The builds run one after the other because they would deadlock or drop each other's index.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)
- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/characterization/pg_schema/test_hnsw_build_lock_pg.py`
- `tests/characterization/pg_schema/test_vector_index_validity_pg.py`

<a id="20261225-230721-without-the-text-search-model-nothing-is-taken-for-talk"></a>

## Without the text search model nothing is taken for talk

Intent `20261225-230721-without-the-text-search-model-nothing-is-taken-for-talk`, version 1

Without the text search model nothing is taken for talk.

Served by:

- [A track counts as talk when its sound is closer to descriptions of talk than to descriptions of music](explore.md#20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-)
- [A search asks for talk by its words](explore.md#20261225-230804-a-search-asks-for-talk-by-its-words)
- [Talk is left out inside the vector search](playlists.md#20261225-230804-talk-is-left-out-inside-the-vector-search)

Proven by:

- `tests/unit/services/test_text_search_talk.py`
