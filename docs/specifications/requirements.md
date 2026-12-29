# Requirements

[All specifications](README.md)

<a id="20261225-080749-a-browser-runs-only-nomarr-s-own-scripts-on-nomarr-s-pages"></a>

## A browser runs only Nomarr's own scripts on Nomarr's pages

Requirement `20261225-080749-a-browser-runs-only-nomarr-s-own-scripts-on-nomarr-s-pages`, version 1

Every response tells the browser what it may do. The web interface may load and run only files Nomarr itself serves, an API answer opened as a page may do nothing, and content is never read as another type than the one declared. The API reference page is the one exception: its script comes from outside, in one fixed version whose content the browser checks. Why: the session token is kept in the browser, where any script running on the page could read it, and titles, tags and genre texts come from files and sites Nomarr does not control.

Proven by:

- `tests/unit/interfaces/test_request_guard.py`

<a id="20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu"></a>

## A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI

Requirement `20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu`, version 2

When a user-facing feature depends on a derived cache (an index built from analysis results), Nomarr builds that cache itself when it is missing, outdated or out of date with the data it was built from, without an operator step, and the UI shows the cache's state and offers a rebuild. Caches used only by research tools may stay manual.

Serves:

- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)

Served by:

- [An index knows it is outdated from the count and newest write time of its data](explore.md#20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba)
- [A search index is built without the statement timeout](explore.md#20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an)
- [New songs are placed on the map without moving the others](explore.md#20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild)
- [A failed index build is retried a bounded number of times](explore.md#20261225-230746-a-failed-index-build-is-retried-a-bounded-number-of-times)
- [New vectors are moved every few minutes during analysis and once more when it ends](explore.md#20261225-230746-new-vectors-are-moved-every-few-minutes-during-analysis-and-once-more-wh)
- [An index in an older format is rebuilt without being logged as a fault](explore.md#20261225-230750-an-index-in-an-older-format-is-rebuilt-without-being-logged-as-a-fault)
- [Invalid index copies from interrupted builds are dropped before a build and after a failed one](explore.md#20261225-230750-invalid-index-copies-from-interrupted-builds-are-dropped-before-a-build-)
- [One build of an index runs at a time, however it was started](explore.md#20261225-230750-one-build-of-an-index-runs-at-a-time-however-it-was-started)
- [Two builds of the index of one sound model run one after the other](explore.md#20261225-230750-two-builds-of-the-index-of-one-sound-model-run-one-after-the-other)
- [A new map layout replaces the old one in one step](explore.md#20261225-230754-a-new-map-layout-replaces-the-old-one-in-one-step)
- [The map is drawn again only when a tenth of the library has changed](explore.md#20261225-230754-the-map-is-drawn-again-only-when-a-tenth-of-the-library-has-changed)

Proven by:

- `tests/characterization/pg_schema/test_tag_values_by_song_pg.py`
- `tests/unit/services/test_cache_self_maintenance.py`
- `tests/unit/services/test_sound_neighbour_svc_outdated_cache.py`

<a id="20261225-230618-a-credential-opens-only-the-routes-it-is-meant-for"></a>

## A credential opens only the routes it is meant for

Requirement `20261225-230618-a-credential-opens-only-the-routes-it-is-meant-for`, version 1

Each credential opens only its own part: a web session the web UI routes, the API key all integration routes, and a plugin credential the Navidrome ones.

Proven by:

- `tests/unit/interfaces/test_route_authentication.py`
- `tests/unit/interfaces/v1/test_export_credentials.py`

<a id="20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it"></a>

## A filesystem change comes before the database change that depends on it

Requirement `20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it`, version 1

When a database change depends on a filesystem change, the filesystem change comes first, and the database records it only once it has succeeded.

Served by:

- [A file that cannot be written is tried a few times and then left for a later run](curate.md#20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple)
- [A song is marked analysed only after everything else is stored](workers.md#20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed)
- [A failed mood write is tried again on a fresh session, which first reads what is stored](storage.md#20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [A writer that read an older state never overwrites a newer one](requirements.md#20261225-230639-a-writer-that-read-an-older-state-never-overwrites-a-newer-one)
- [A tag write's backup and temporary files are not ingested by the scanner](curate.md#20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner)
- [A run that leaves files behind ends as partial and delays the Navidrome rescan](curate.md#20261225-230730-a-run-that-leaves-files-behind-ends-as-partial-and-delays-the-navidrome-)

<a id="20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ"></a>

## A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance

Requirement `20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ`, version 4

For one library, incompatible lifecycle work takes turns: a conflicting request is answered with a conflict and the current detail, background work waits and resumes, and a finished or failed operation frees its place, and so does one that was let in but could not be started. Tag writes wait for hydration and scans wait for admitted tag writes. This holds when two requests arrive at once.

Served by:

- [How far a song is processed is kept as independent yes/no states](library.md#20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes)
- [A file write checks for a scan without taking a lock](curate.md#20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock)
- [A dead, stalled or interrupted scan releases its library for the next scan](library.md#20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca)
- [A song whose hydration failed does not hold back tag writing](library.md#20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip)

Proven by:

- `tests/characterization/test_hydration_admission_concurrency.py`
- `tests/characterization/test_issue_192_write_mode_transition.py`
- `tests/characterization/test_pipeline_admission_concurrency.py`
- `tests/characterization/test_tag_batch_hydration_pg.py`
- `tests/unit/interfaces/web/test_library_auto_write_toggle.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/persistence/api/test_issue_162_lifecycle_oracles.py`
- `tests/unit/persistence/api/test_issue_192_write_mode_transition.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/services/test_pipeline_job_endings.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/services/test_tag_extraction_batching.py`
- `tests/unit/workflows/library/test_scan_setup_wf_pipeline.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261225-230622-a-query-lists-at-most-4-000-composite-keys"></a>

## A query lists at most 4,000 composite keys

Requirement `20261225-230622-a-query-lists-at-most-4-000-composite-keys`, version 1

No query matches more than 4,000 composite keys (such as song and tag pairs) in one list.

Served by:

- [Tags are looked up with one condition per tag name](curate.md#20261222-084702-a-batch-of-tag-identities-is-resolved-in-one-query-with-one-condition-pe)
- [A database limit is timed on a production-size copy, never on production](storage.md#20261225-230745-a-database-limit-is-timed-on-a-production-size-copy-never-on-production)
- [The batch sizes that keep the database limits live in one place](storage.md#20261225-230745-the-batch-sizes-that-keep-the-database-limits-live-in-one-place)

<a id="20261225-080632-a-request-may-be-only-so-large-whoever-sends-it"></a>

## A request may be only so large, whoever sends it

Requirement `20261225-080632-a-request-may-be-only-so-large-whoever-sends-it`, version 1

A request body over a fixed size, far above the largest real one, is refused as it arrives. Why: the body is read before the credential is checked, so without a limit anyone who reaches the port could fill the server's memory.

Proven by:

- `tests/unit/interfaces/test_request_guard.py`

<a id="20261221-101950-a-request-naming-a-missing-entity-fails-closed"></a>

## A request naming a missing entity fails closed

Requirement `20261221-101950-a-request-naming-a-missing-entity-fails-closed`, version 1

When a request names a library, song, tag, scan or folder that does not exist (or no longer resolves), it is refused or returns nothing. It changes nothing, no entity is created to stand in for it, and no other identifier is tried instead.

Served by:

- [A tag is addressed by a token of its namespace, name and value, value type included](curate.md#20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-)
- [A song is addressed by a token of its library's UUID and its path](library.md#20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas)
- [A malformed song token is answered with 400 and a missing song with 404](library.md#20261225-230735-a-malformed-song-token-is-answered-with-400-and-a-missing-song-with-404)
- [A malformed tag token is answered with 400 and a vanished tag with 404](curate.md#20261225-230735-a-malformed-tag-token-is-answered-with-400-and-a-vanished-tag-with-404)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/characterization/test_ml_write_typed_aggregate.py`
- `tests/characterization/test_mood_owner_pg.py`
- `tests/characterization/test_scan_persistence_pg.py`
- `tests/unit/components/infrastructure/test_path_comp.py`
- `tests/unit/components/library/test_tag_hydration_comp.py`
- `tests/unit/components/navidrome/test_descriptor_match_comp.py`
- `tests/unit/interfaces/test_song_playback.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/interfaces/web/test_analytics_if.py`
- `tests/unit/interfaces/web/test_fs_if.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/interfaces/web/test_mood_mix_if.py`
- `tests/unit/interfaces/web/test_playlist_import_if.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`
- `tests/unit/persistence/api/test_library_scans_domain.py`
- `tests/unit/persistence/api/test_library_songs_folder_domain.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`
- `tests/unit/persistence/api/test_song_recovery_concurrency.py`
- `tests/unit/persistence/database/test_library_repo.py`
- `tests/unit/persistence/database/test_ml_inference_repo_scope.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/services/domain/test_metadata_svc.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/services/domain/test_tagging_svc_query.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261225-230618-a-request-refused-for-bad-input-changes-nothing"></a>

## A request refused for bad input changes nothing

Requirement `20261225-230618-a-request-refused-for-bad-input-changes-nothing`, version 1

A request refused for bad input changes nothing.

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/integration/test_training_export_pg.py`
- `tests/unit/facades/test_calibration_thresholds.py`
- `tests/unit/facades/test_library_clear.py`
- `tests/unit/facades/test_library_map.py`
- `tests/unit/facades/test_preferences.py`
- `tests/unit/facades/test_research_compare.py`
- `tests/unit/facades/test_research_duels.py`
- `tests/unit/helpers/dataclasses/test_library_domain_contracts.py`
- `tests/unit/helpers/dataclasses/test_worker_claim_dataclass.py`
- `tests/unit/helpers/test_tier_cutoffs_dataclass.py`
- `tests/unit/interfaces/test_route_authentication.py`
- `tests/unit/interfaces/v1/test_navidrome_mood_mix.py`
- `tests/unit/interfaces/v1/test_navidrome_seasonal.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/interfaces/web/test_mood_mix_if.py`
- `tests/unit/interfaces/web/test_research_compare_if.py`
- `tests/unit/interfaces/web/test_research_duels_if.py`
- `tests/unit/interfaces/web/test_research_moods_if.py`
- `tests/unit/interfaces/web/test_song_mix_if.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`
- `tests/unit/services/domain/test_vector_search_svc.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`

<a id="20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is"></a>

## A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success

Requirement `20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is`, version 1

When a request depends on something that is not available (an index not built, a backbone with no vector index, an unconfigured integration user), the answer is an explicit unavailable or misconfigured error carrying a reason, or a response whose own readiness field says it is not ready. It is never an empty result that looks like success.

Served by:

- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)
- [A stale cache keeps answering while it is rebuilt; only a missing cache makes the feature unavailable](requirements.md#20261225-230638-a-stale-cache-keeps-answering-while-it-is-rebuilt-only-a-missing-cache-m)

Proven by:

- `tests/unit/components/tagging/test_tagging_reader_comp.py`
- `tests/unit/facades/test_library_map.py`
- `tests/unit/facades/test_mood_mix.py`
- `tests/unit/facades/test_research_compare.py`
- `tests/unit/facades/test_research_moods.py`
- `tests/unit/facades/test_text_search.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/interfaces/web/test_mood_mix_if.py`
- `tests/unit/interfaces/web/test_research_compare_if.py`
- `tests/unit/interfaces/web/test_research_duels_if.py`
- `tests/unit/interfaces/web/test_vectors_if.py`
- `tests/unit/services/domain/test_navidrome_svc.py`
- `tests/unit/services/domain/test_vector_search_svc.py`
- `tests/unit/services/test_section_index_svc_readiness.py`
- `tests/unit/services/test_text_search_unreadable.py`
- `tests/unit/workflows/mood_mix/test_find_mood_mix_wf.py`
- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`
- `tests/unit/workflows/playlist_import/test_convert_playlist_wf.py`
- `ui/src/areas/playlists/MakeMix.test.tsx`
- `ui/src/ui/NoMusicYet.test.tsx`

<a id="20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi"></a>

## A song keeps one coherent set of tags and derived data through scans, edits and writes

Requirement `20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi`, version 3

Whatever scans, tag edits, hydration, inference saves or mood replacements run, each song holds one consistent set of tags and derived data: removing a song removes only that song's data, a change to one kind of data leaves the others alone, writes land whole, and a rescan keeps what Nomarr already computed.

Serves:

- [Writes are idempotent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A filesystem change comes before the database change that depends on it](requirements.md#20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it)
- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)

Served by:

- [A song's artist, album and the rest are read from its tags, never from a copy on the song](curate.md#20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat)
- [Saving a song's results replaces only the backbone that ran](workers.md#20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an)
- [Songs are hydrated together, and one by one when the batch fails](curate.md#20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits)
- [A rescan re-reads tags but not audio, except for a changed file flagged for a better copy](library.md#20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea)
- [A converted song keeps a record of what it was made from](curate.md#20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-)
- [A song is marked analysed only after everything else is stored](workers.md#20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed)
- [A changed file with other audio becomes a new song](curate.md#20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import)
- [An artist edit in Curate changes the same value in artists too](curate.md#20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-)
- [A semicolon inside a single tag value is part of the text](curate.md#20261224-111040-a-semicolon-inside-a-single-tag-value-is-part-of-the-text)
- [A tag value too long to store is cut](library.md#20261224-111040-a-tag-value-too-long-to-store-is-cut)
- [A conversion writes the Nomarr tags into the new file itself](curate.md#20261224-131930-a-conversion-writes-the-nomarr-tags-into-the-new-file-itself)
- [A song's year is the year it first came out, whatever the file type](curate.md#20261225-042940-a-song-s-year-is-the-year-it-first-came-out-whatever-the-file-type)
- [A batch leaves the same rows as hydrating each song alone](curate.md#20261225-230613-a-batch-leaves-the-same-rows-as-hydrating-each-song-alone)
- [A changed file's length is taken from the file as it is now](storage.md#20261226-115950-a-changed-file-s-length-is-taken-from-the-file-as-it-is-now)
- [A finished save clears only the edits it saved](interface.md#20261227-061835-a-finished-save-clears-only-the-edits-it-saved)

Proven by:

- `tests/characterization/pg_schema/test_vibe_vectors_pg.py`
- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/characterization/test_mood_owner_pg.py`
- `tests/integration/test_song_hydration_pg.py`
- `tests/integration/test_song_upsert_state_boundary_pg.py`
- `tests/unit/components/tagging/test_tag_write_comp.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/persistence/database/test_vector_repo.py`

<a id="20261225-230638-a-stale-cache-keeps-answering-while-it-is-rebuilt-only-a-missing-cache-m"></a>

## A stale cache keeps answering while it is rebuilt; only a missing cache makes the feature unavailable

Requirement `20261225-230638-a-stale-cache-keeps-answering-while-it-is-rebuilt-only-a-missing-cache-m`, version 1

While a stale cache is rebuilt it keeps answering; only a missing cache makes the feature unavailable, with a reason.

Serves:

- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)

Served by:

- [New songs are placed on the map without moving the others](explore.md#20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild)
- [A new map layout replaces the old one in one step](explore.md#20261225-230754-a-new-map-layout-replaces-the-old-one-in-one-step)
- [The map is drawn again only when a tenth of the library has changed](explore.md#20261225-230754-the-map-is-drawn-again-only-when-a-tenth-of-the-library-has-changed)

Proven by:

- `tests/unit/facades/test_library_map.py`
- `tests/unit/services/test_cache_self_maintenance.py`

<a id="20261221-101950-a-write-changes-only-what-differs"></a>

## A write changes only what differs

Requirement `20261221-101950-a-write-changes-only-what-differs`, version 1

A write to tags, files or rows leaves untouched everything whose value would not change: an unchanged file is not rewritten (its modification time stays), an unchanged field stays byte-for-byte, an unchanged song is not marked for rewriting, and publishing the same state again reports no change.

Served by:

- [Container cleanup renames MusicBrainz tags to the file's own format instead of dropping them](curate.md#20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields)
- [A moved file is recognised by its audio fingerprint, and only when there is exactly one candidate](library.md#20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-)
- [A file's own field is rewritten only when its values differ from the database](curate.md#20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change)
- [The audio of a file changed by another app is compared once per change](curate.md#20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-)
- [Container cleanup keeps iTunes' gapless data and leaves MP4 files alone](curate.md#20261225-230726-container-cleanup-keeps-itunes-gapless-data-and-leaves-mp4-files-alone)
- [A file whose fingerprint cannot be computed keeps waiting](curate.md#20261225-230745-a-file-whose-fingerprint-cannot-be-computed-keeps-waiting)

Proven by:

- `tests/unit/components/conversion/test_container_tags_comp.py`
- `tests/unit/persistence/api/test_issue_192_write_mode_transition.py`
- `tests/unit/persistence/api/test_mood_owner.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`

<a id="20261225-230639-a-writer-that-read-an-older-state-never-overwrites-a-newer-one"></a>

## A writer that read an older state never overwrites a newer one

Requirement `20261225-230639-a-writer-that-read-an-older-state-never-overwrites-a-newer-one`, version 1

A writer that read an older state never overwrites a newer one.

Serves:

- [Writes are idempotent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A filesystem change comes before the database change that depends on it](requirements.md#20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it)
- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)

Proven by:

- `tests/unit/persistence/api/test_song_recovery_concurrency.py`

<a id="20261224-111040-the-ui-holds-still-for-people-who-ask-for-less-motion"></a>

## An animation in the interface ends by itself

Requirement `20261224-111040-the-ui-holds-still-for-people-who-ask-for-less-motion`, version 3

Only a small spinner turns for as long as something loads. The turning map on Home is not one of these: it is a picture the user can stop.

Served by:

- [The map on Home rests out of sight and starts still on request](interface.md#20261225-230801-the-map-on-home-rests-out-of-sight-and-starts-still-on-request)

Proven by:

- `ui/src/areas/home/TurningMap.test.tsx`
- `ui/src/lib/theme.test.ts`

<a id="20261225-230613-an-invalid-or-incompatible-schema-stops-startup-with-a-visible-error"></a>

## An invalid or incompatible schema stops startup with a visible error

Requirement `20261225-230613-an-invalid-or-incompatible-schema-stops-startup-with-a-visible-error`, version 2

An invalid or incompatible schema stops startup with a visible error.

<a id="20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden"></a>

## Callers speak domain entities; persistence internals stay hidden

Requirement `20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden`, version 2

Components, services and workflows talk to persistence only in shared domain entities (Song, Library, Tag, Scan), which may be partly filled. Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL, so the database behind it could change without touching a caller.

Served by:

- [A tag is stored once and knows nothing about the songs that carry it](storage.md#20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/sabotage/test_no_facades_begin_transactions.py`
- `tests/unit/helpers/dataclasses/test_song_dataclass.py`
- `tests/unit/helpers/dataclasses/test_song_tag_dataclass.py`
- `tests/unit/helpers/dataclasses/test_vector_dataclass.py`
- `tests/unit/helpers/dataclasses/test_worker_claim_dataclass.py`
- `tests/unit/interfaces/api/test_library_id_codec.py`
- `tests/unit/interfaces/web/test_metadata_if.py`
- `tests/unit/persistence/api/test_facade_contracts.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_facade_identity_bridge.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`
- `tests/unit/persistence/database/test_ml_inference_repo_scope.py`
- `tests/unit/persistence/sql/test_exception_mapping.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite"></a>

## Cryptography in Nomarr follows NSA's CNSA 2.0 suite

Requirement `20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite`, version 1

Cryptography in Nomarr follows NSA's CNSA 2.0 suite. Key exchange Nomarr controls uses ML-KEM-1024; connections to outside services offer ML-KEM-1024 first and use the strongest key exchange the other end supports. Symmetric encryption is AES-256. A hash or MAC that protects a secret is SHA-384 or longer. Password storage uses bcrypt, which CNSA does not cover. Hashes used only for identity, caching or change detection (model file checks, cache names, row keys) are exempt. Why: Nomarr is exposed to the internet for the Navidrome plugin, and data recorded now must stay protected once quantum computers break today's public-key cryptography; CNSA 2.0 is the strictest published list, stricter than CISA's minimum (ML-KEM, ML-DSA, SLH-DSA).

Served by:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)
- [Settings secrets are sealed with AES-256-GCM bound to the setting's name](api.md#20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name)
- [Outbound TLS offers ML-KEM-1024 first, then hybrid ML-KEM-768, then classical groups](build.md#20261223-011011-outbound-tls-offers-ml-kem-1024-first-then-hybrid-ml-kem-768-then-classi)
- [Nomarr signs in to Navidrome with an API key, sent in the body of the request](playlists.md#20261225-080710-nomarr-signs-in-to-navidrome-with-an-api-key-sent-in-the-body-of-the-req)

Proven by:

- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline"></a>

## Each area of the UI has one job, and Home runs the whole pipeline

Requirement `20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline`, version 2

Home shows what the pipeline is doing and what it needs from a person, and has the controls of each step. Explore is for getting to know the library: map, search, charts and moods, with ways to turn what is found into a playlist. Playlists makes mixes and playlists. Curate corrects tags and files. Research is for testing and building better models and searches, and nothing a listener needs lives only there. Settings holds every setting and all maintenance in one place.

Served by:

- [Make a mix is one form for every way to start](playlists.md#20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths)
- [Home shows the pipeline as four steps, and what only a person can solve is listed apart](interface.md#20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls)
- [Every control is found by the words people use for it](interface.md#20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-)
- [A destructive Curate change is sent only when its undo window closes](curate.md#20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes)
- [The page says when it shows, searches or saves only a part](interface.md#20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file)
- [A control used in two areas is the same component in both](interface.md#20261225-230654-a-control-used-in-two-areas-is-the-same-component-in-both)
- [Everyday controls are visible and rare ones are folded away](requirements.md#20261225-230657-everyday-controls-are-visible-and-rare-ones-are-folded-away)

Proven by:

- `ui/src/app/Shell.test.tsx`
- `ui/src/areas/home/Home.test.tsx`
- `ui/src/areas/research/Research.test.tsx`

<a id="20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t"></a>

## Errors shown to users or clients are replaced by a generic message and the details are logged

Requirement `20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t`, version 1

Where an exception is shown to a user or API client its text is replaced by a fixed generic message and the full exception is logged; the visible text never contains file paths, library identifiers, database row ids, SQL or connection strings.

Proven by:

- `tests/unit/interfaces/api/test_api_app_filesystem_error_handler.py`
- `tests/unit/interfaces/test_request_guard.py`
- `tests/unit/interfaces/web/test_library_clear_data_if.py`
- `tests/unit/persistence/api/test_song_recovery_concurrency.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/services/infrastructure/test_background_task_svc.py`
- `tests/unit/services/test_pipeline_job_endings.py`
- `tests/unit/services/test_sound_neighbour_svc_outdated_cache.py`
- `tests/unit/services/test_text_search_svc.py`
- `tests/unit/services/test_vibe_backfill_worker.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`
- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`
- `tests/unit/workflows/library/test_scan_wf_preflight_failure.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work"></a>

## Every background job can be stopped, and a stopped job ends as cancelled and starts no further work

Requirement `20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work`, version 4

Every background job stops when asked; a job that cannot be stopped is a bug. A stop request ends a background job in the terminal state cancelled, not complete. No further item is started, the job's completion hook does not run, and the job's lifecycle state is reset so that new work can start.

Served by:

- [Songs wait for Lidarr in a stored line that stands still when Lidarr cannot answer properly](curate.md#20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_library_map_comp.py`
- `tests/unit/components/ml/vectors/test_ml_sound_neighbour_comp.py`
- `tests/unit/services/infrastructure/test_background_task_svc.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/services/test_library_map_svc.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/services/test_stopping_jobs.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`
- `tests/unit/workflows/library/test_scan_cancellation_terminal.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`

<a id="20261225-230618-every-background-job-ends-as-complete-cancelled-or-failed"></a>

## Every background job ends as complete, cancelled or failed

Requirement `20261225-230618-every-background-job-ends-as-complete-cancelled-or-failed`, version 1

A job reads complete only when the work that follows from it is done, and failed when that work fails.

Proven by:

- `tests/unit/services/infrastructure/test_background_task_svc.py`

<a id="20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked"></a>

## Every library file access stays inside a configured library root, checked on the canonical path

Requirement `20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked`, version 3

Every time Nomarr touches a library file (listing, reading tags, playing, writing tags, converting, moving or deleting) the path first goes through one check: it is made canonical, with symlinks and '..' resolved, and must lie inside a configured library root, or the operation is refused and nothing is touched. This holds for paths from API requests and the CLI and for paths read back from the database, which are checked again against the current root because a root can change after a row was stored. Library roots are canonical, disjoint and non-empty. Why: any path Nomarr is handed can be wrong by accident or on purpose, and the library is usually the owner's only copy of their music, so no feature may open a library path without the check.

Served by:

- [Temporary files of a library live in one work folder that startup empties](curate.md#20261222-073438-every-temp-file-nomarr-makes-in-a-library-goes-in-root-ignore-nomarr-whi)
- [A playlist file is saved only into a library root that exists and holds something](playlists.md#20261223-194624-a-playlist-file-is-saved-only-into-an-existing-library-root-and-whole-or)
- [A playlist file save is whole or not at all](playlists.md#20261225-230653-a-playlist-file-save-is-whole-or-not-at-all)
- [The web filesystem browser cannot reach outside the library root](library.md#20261225-230653-the-web-filesystem-browser-cannot-reach-outside-the-library-root)
- [Reconciling the library never deletes audio files](library.md#20261225-230653-reconciling-the-library-never-deletes-audio-files)

Proven by:

- `tests/characterization/test_path_lookups_pg.py`
- `tests/unit/components/infrastructure/test_path_comp.py`
- `tests/unit/components/infrastructure/test_path_in_library_comp.py`
- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/components/library/test_library_root_comp.py`
- `tests/unit/components/library/test_library_song_mutation_comp.py`
- `tests/unit/components/library/test_move_detection_comp.py`
- `tests/unit/components/library/test_reconcile_paths_comp.py`
- `tests/unit/components/navidrome/test_m3u_comp.py`
- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/helpers/test_files_helper.py`
- `tests/unit/interfaces/test_song_playback.py`
- `tests/unit/interfaces/web/test_library_crud_if.py`
- `tests/unit/interfaces/web/test_tags_if.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`
- `tests/unit/workflows/library/test_file_tags_io_wf.py`
- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261222-023508-every-nomarr-python-installation-path-installs-from-the-locked-uv-projec"></a>

## Every Nomarr Python installation path installs from the locked uv project and fails on lock drift

Requirement `20261222-023508-every-nomarr-python-installation-path-installs-from-the-locked-uv-projec`, version 3

Every active Nomarr-owned Python installation path (local development, CI and the Docker images) uses uv with the project dependency declaration and the shared lockfile as its only dependency authority, and fails when the lockfile no longer matches the declaration instead of resolving a second dependency graph. The CPU and GPU ONNX runtime variants come from the same locked project, each installation selecting its variant without install-then-replace.

<a id="20261221-173300-every-operation-that-changes-data-reports-what-it-changed"></a>

## Every operation that changes data reports what it changed

Requirement `20261221-173300-every-operation-that-changes-data-reports-what-it-changed`, version 4

Every operation that changes data (tag edits, removals, merges and splits, cleanups, clears, scans, tag writes, conversions) reports what it did as whole-number counts, never a yes/no flag or a message alone. Every count an operation can produce is reported, zeros included, so a caller can tell nothing happened from not being told. An operation that starts a background job reports no counts when it starts; the job's result carries them when it ends.

Served by:

- [Counts are named outcome_thing, from a fixed list of outcomes and things](curate.md#20261225-230745-counts-are-named-outcome-thing-from-a-fixed-list-of-outcomes-and-things)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/interfaces/cli/test_cleanup_cli.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/workflows/library/test_cleanup_orphaned_tags_wf.py`

<a id="20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401"></a>

## Every route needs a credential, except the few that must work without one

Requirement `20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401`, version 5

All web UI API routes depend on a valid session and answer 401 when no valid session credential is sent, before touching any service. The integration endpoints for Navidrome need the API key or an enrolled plugin credential. Only the health check, login, changing the password (which takes the current one), plugin enrolment, the page shell, the API reference page and signed play links work without any.

Served by:

- [A web session is valid only while the database says so](api.md#20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa)
- [A response that stays open ends with its session](api.md#20261225-230730-a-response-that-stays-open-ends-with-its-session)

Proven by:

- `tests/unit/interfaces/api/test_auth_helpers.py`
- `tests/unit/interfaces/test_route_authentication.py`
- `tests/unit/interfaces/v1/test_navidrome_mood_mix.py`
- `tests/unit/interfaces/v1/test_navidrome_song_mix.py`
- `tests/unit/interfaces/web/test_api_key_if.py`
- `tests/unit/interfaces/web/test_fs_if.py`
- `tests/unit/interfaces/web/test_info_if.py`
- `tests/unit/interfaces/web/test_song_mix_if.py`

<a id="20261225-230657-everyday-controls-are-visible-and-rare-ones-are-folded-away"></a>

## Everyday controls are visible and rare ones are folded away

Requirement `20261225-230657-everyday-controls-are-visible-and-rare-ones-are-folded-away`, version 1

Everyday controls are visible in Simple mode; controls for rare or expert use are folded or shown in Expert.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `tests/unit/facades/test_preferences.py`
- `ui/src/areas/home/Home.test.tsx`
- `ui/src/areas/research/Research.test.tsx`
- `ui/src/areas/settings/Maintenance.test.tsx`
- `ui/src/ui/Layers.test.tsx`

<a id="20261222-231257-external-programs-run-with-argument-lists-never-through-a-shell"></a>

## External programs run with argument lists, never through a shell

Requirement `20261222-231257-external-programs-run-with-argument-lists-never-through-a-shell`, version 1

Nomarr runs external programs (ffmpeg, ffprobe, nvidia-smi, Alembic) by passing an argument list directly, never through a shell, and passes library files as absolute paths after the option that takes them. Why: file names and tags come from outside Nomarr, and none of them may be read as a command or as an option.

Proven by:

- `tests/test_architecture_qc.py`

<a id="20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r"></a>

## No database operation overloads the database: 1 s per statement, 1 s per row lock

Requirement `20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r`, version 2

Every database operation is split into batches small enough that, on a library the size of production (about 46,000 songs): no single statement runs longer than 1 s; no row lock is held longer than 1 s, with 0.5 s the target.

Served by:

- [Songs are hydrated together, and one by one when the batch fails](curate.md#20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits)
- [New vectors move to the indexed part in bounded chunks, by one worker per model](explore.md#20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks)
- [A search index is built without the statement timeout](explore.md#20261223-030401-rebuilding-a-backbone-s-hnsw-index-runs-without-the-statement-timeout-an)
- [Scan progress is written at most once a second](library.md#20261223-084721-per-folder-scan-progress-is-written-at-most-once-per-interval)
- [A library is removed songs first, in batches, the library last](library.md#20261223-194624-removing-a-library-deletes-its-songs-in-batches-before-the-library-itsel)
- [A batch is written when full, when it has waited, or when nothing more can be claimed](curate.md#20261225-230730-a-batch-is-written-when-full-when-it-has-waited-or-when-nothing-more-can)
- [Invalid index copies from interrupted builds are dropped before a build and after a failed one](explore.md#20261225-230750-invalid-index-copies-from-interrupted-builds-are-dropped-before-a-build-)
- [Two builds of the index of one sound model run one after the other](explore.md#20261225-230750-two-builds-of-the-index-of-one-sound-model-run-one-after-the-other)
- [A database limit is timed on a production-size copy, never on production](storage.md#20261225-230745-a-database-limit-is-timed-on-a-production-size-copy-never-on-production)
- [The batch sizes that keep the database limits live in one place](storage.md#20261225-230745-the-batch-sizes-that-keep-the-database-limits-live-in-one-place)

Proven by:

- `tests/characterization/pg_schema/test_library_reset_pg.py`
- `tests/characterization/pg_schema/test_resolve_song_ids_pg.py`
- `tests/characterization/pg_schema/test_vector_backbones_pg.py`
- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/components/library/test_library_song_state_batches.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`

<a id="20261225-230618-no-failure-is-silent"></a>

## No failure is silent

Requirement `20261225-230618-no-failure-is-silent`, version 1

Database failures are Nomarr's to fix: it retries or repairs them. Filesystem failures are the user's to fix and are reported loudly.

Served by:

- [A file that cannot be written is tried a few times and then left for a later run](curate.md#20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple)
- [A song is marked analysed only after everything else is stored](workers.md#20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed)
- [A failed mood write is tried again on a fresh session, which first reads what is stored](storage.md#20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [A writer that read an older state never overwrites a newer one](requirements.md#20261225-230639-a-writer-that-read-an-older-state-never-overwrites-a-newer-one)
- [A tag write's backup and temporary files are not ingested by the scanner](curate.md#20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner)
- [A run that leaves files behind ends as partial and delays the Navidrome rescan](curate.md#20261225-230730-a-run-that-leaves-files-behind-ends-as-partial-and-delays-the-navidrome-)
- [A request refused because the library is busy says so in a plain sentence](library.md#20261226-060350-a-request-refused-because-the-library-is-busy-says-so-in-a-plain-sentenc)

Proven by:

- `tests/unit/components/library/test_library_admin_comp.py`
- `tests/unit/components/navidrome/test_subsonic_client_comp.py`
- `tests/unit/components/playlist_import/test_deezer_fetcher_comp.py`
- `tests/unit/components/playlist_import/test_spotify_fetcher_comp.py`
- `tests/unit/interfaces/web/test_playlist_import_if.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_scans_domain.py`
- `tests/unit/persistence/api/test_mood_owner.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`
- `tests/unit/persistence/api/test_song_recovery_concurrency.py`
- `tests/unit/services/domain/test_navidrome_svc.py`
- `tests/unit/services/test_file_watcher_svc.py`
- `tests/unit/services/test_sound_neighbour_svc_outdated_cache.py`
- `tests/unit/services/test_text_search_svc.py`
- `tests/unit/services/test_vibe_backfill_worker.py`
- `ui/src/app/ErrorBoundary.test.tsx`
- `ui/src/lib/api.test.ts`

<a id="20261225-080632-nomarr-is-checked-against-level-1-of-owasp-asvs-5-0-0-and-says-where-it-"></a>

## Nomarr is checked against level 1 of OWASP ASVS 5.0.0, and says where it falls short

Requirement `20261225-080632-nomarr-is-checked-against-level-1-of-owasp-asvs-5-0-0-and-says-where-it-`, version 2

docs/dev/asvs.md gives a verdict and its evidence for each level 1 requirement. A requirement that is not met is either fixed or listed there with the reason and what limits the harm; what the user's reverse proxy must do is said in the deployment guide. The list is checked again when sign-in, sessions or outside connections change. Why: people run Nomarr reachable from the internet, and a fixed outside list finds what nobody thought to ask.

<a id="20261223-034941-nomarr-is-free-software-under-agpl-3-0-or-later-so-whoever-runs-it-as-a-"></a>

## Nomarr is free software under AGPL-3.0-or-later, so whoever runs it as a service must share its source

Requirement `20261223-034941-nomarr-is-free-software-under-agpl-3-0-or-later-so-whoever-runs-it-as-a-`, version 2

Nomarr's own code is licensed AGPL-3.0-or-later: LICENSE holds the GNU AGPL v3 text and pyproject.toml declares AGPL-3.0-or-later. The choice is the anti-corporate stance in FOSS form: anyone running Nomarr, changed or not, as a network service must give its users the complete source. A non-commercial clause is not used, because the image includes AGPL and GPL parts (Essentia, mutagen, FFTW, FFmpeg) that forbid further restrictions.

Served by:

- [NOTICE lists every third-party licence in the image](build.md#20261225-230653-notice-lists-every-third-party-licence-in-the-image)
- [The Essentia models keep their own licence](requirements.md#20261225-230653-the-essentia-models-keep-their-own-licence)

Proven by:

- `tests/unit/test_project_license.py`

<a id="20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured"></a>

## Nomarr only contacts fixed known hosts or the hosts the admin configured

Requirement `20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured`, version 1

Every outbound request Nomarr makes goes to a fixed, known host for its source, or to a host the admin configured. Nothing a user submits (a playlist link, a tag value, a genre name) chooses the host a request goes to; a redirect is followed only to a host the source allows.

Served by:

- [A Deezer short link is followed by hand, and only through Deezer hosts](playlists.md#20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts)
- [A link is a Deezer short link only when its host is exactly link.deezer.com](playlists.md#20261225-230746-a-link-is-a-deezer-short-link-only-when-its-host-is-exactly-link-deezer-)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_client_comp.py`
- `tests/unit/components/navidrome/test_subsonic_client_comp.py`
- `tests/unit/components/playlist_import/test_deezer_fetcher_comp.py`
- `tests/unit/components/playlist_import/test_deezer_fetcher_hosts.py`
- `tests/unit/components/tagging/test_genre_wiki_comp.py`
- `tests/unit/helpers/test_telemetry.py`

<a id="20261221-061056-nomarr-preserves-enforced-dependency-layer-boundaries"></a>

## Nomarr preserves enforced dependency-layer boundaries

Requirement `20261221-061056-nomarr-preserves-enforced-dependency-layer-boundaries`, version 3

Nomarr preserves its dependency-layer boundaries, which flow downward from interfaces to facades to services to workflows to components to persistence and helpers: facades must not import interfaces; services must not import facades or interfaces; workflows must not import facades, services or interfaces; components must not import workflows, facades, services or interfaces; persistence may import only helpers; helpers must not import any other Nomarr package; interfaces call facades and services and must not import workflows, components or persistence; and only the persistence package may use its storage internals (database, sql, models and mappers modules). Violations remain detectable by the repository's import-linter contracts.

Proven by:

- `tests/test_architecture_qc.py`

<a id="20261225-230619-nomarr-refuses-to-start-when-its-configuration-database-is-not-configure"></a>

## Nomarr refuses to start when its configuration database is not configured or unreachable

Requirement `20261225-230619-nomarr-refuses-to-start-when-its-configuration-database-is-not-configure`, version 1

Nomarr reads its configuration from the database at startup; if the database is not configured or cannot be reached, Nomarr refuses to start instead of running on file or environment values.

Served by:

- [File and environment values fill stored settings on the first start only](api.md#20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`
- `tests/unit/test_app.py`

<a id="20261222-063127-nomarr-ships-only-code-that-something-runs-checked-by-vulture-in-ci"></a>

## Nomarr ships only code that something runs

Requirement `20261222-063127-nomarr-ships-only-code-that-something-runs-checked-by-vulture-in-ci`, version 3

Every definition in nomarr/ is reached by the application, its scripts or its migrations.

Served by:

- [Dead code is found by vulture as a CI check](build.md#20261225-230750-dead-code-is-found-by-vulture-as-a-ci-check)

<a id="20261225-230623-one-user-intent-is-one-persistence-call-that-completes-or-fails-as-a-who"></a>

## One user intent is one persistence call that completes or fails as a whole

Requirement `20261225-230623-one-user-intent-is-one-persistence-call-that-completes-or-fails-as-a-who`, version 1

Callers never assemble table writes or transactions themselves.

Proven by:

- `tests/characterization/pg_schema/test_library_reset_pg.py`
- `tests/characterization/test_issue_192_write_mode_transition.py`
- `tests/characterization/test_song_typed_boundary_failure_safety.py`
- `tests/integration/test_song_hydration_pg.py`
- `tests/integration/test_song_upsert_state_boundary_pg.py`
- `tests/unit/persistence/api/test_issue_192_write_mode_transition.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`
- `tests/unit/persistence/database/test_ml_inference_repo_scope.py`
- `tests/unit/persistence/database/test_song_repo.py`

<a id="20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record"></a>

## Only a scan that proves a file absent removes its library record

Requirement `20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record`, version 1

Every other operation keeps the record when a file is missing or the result is inconclusive.

Served by:

- [A moved file is recognised by its audio fingerprint, and only when there is exactly one candidate](library.md#20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-)
- [One unreadable entry is a failed file](library.md#20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file)
- [A missing file counts as gone only when a listing proves it; errors are classified by errno alone](library.md#20261222-023510-an-oserror-is-classified-by-errno-alone)
- [A folder that lists empty is not proof that its songs are gone](library.md#20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone)
- [A directory named like audio is walked as a folder](library.md#20261225-230735-a-directory-named-like-audio-is-walked-as-a-folder)
- [A failing mount makes the folder uninspected](library.md#20261225-230735-a-failing-mount-makes-the-folder-uninspected)

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/components/library/test_reconcile_paths_comp.py`
- `tests/unit/workflows/library/test_reconcile_paths_wf.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261225-230618-only-one-run-of-a-background-job-goes-on-at-a-time"></a>

## Only one run of a background job goes on at a time

Requirement `20261225-230618-only-one-run-of-a-background-job-goes-on-at-a-time`, version 1

For every background job, only one run of it goes on at a time.

Proven by:

- `tests/unit/interfaces/web/test_calibration_if.py`
- `tests/unit/services/infrastructure/test_background_task_svc.py`
- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261225-230622-page-batch-and-result-sizes-are-bounded-and-the-work-ends-inside-the-sta"></a>

## Page, batch and result sizes are bounded and the work ends inside the statement timeout

Requirement `20261225-230622-page-batch-and-result-sizes-are-bounded-and-the-work-ends-inside-the-sta`, version 1

Page, batch and result sizes have fixed upper bounds. Work over a library finishes well inside the database statement timeout on the production library.

Served by:

- [Tag writing works on a fixed number of files at once](analysis.md#20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once)
- [A folder's songs are found through an index that ignores the collation](storage.md#20261223-084721-a-folder-s-direct-members-are-read-through-a-path-prefix-index)

Proven by:

- `tests/unit/interfaces/web/test_analytics_if.py`
- `tests/unit/persistence/api/test_library_songs_folder_domain.py`
- `tests/unit/persistence/api/test_mood_contract.py`
- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261221-061056-persistence-binds-values-as-sql-parameters-and-does-not-interpolate-call"></a>

## Persistence binds values as SQL parameters and does not interpolate caller-controlled SQL

Requirement `20261221-061056-persistence-binds-values-as-sql-parameters-and-does-not-interpolate-call`, version 3

The database layer builds its queries with parameter binding, so caller-supplied values (including list membership values, filters and limits) are bound as SQL parameters, and caller-controlled operators or values are never interpolated as unrestricted SQL. Any value that has to be written into a SQL statement text (such as a search-width setting) is first coerced to an integer.

<a id="20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to"></a>

## PostgreSQL with pgvector is the only database Nomarr persists to

Requirement `20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to`, version 1

Nomarr stores its state in PostgreSQL, using pgvector for embeddings. There are no other databases, adapters, or dual-read/dual-write compatibility layers; files on disk hold only caches that can be rebuilt from the database.

Served by:

- [Searches read only the indexed vectors, in strict order](explore.md#20261221-061057-cold-only-deterministic-postgresql-vector-retrieval)
- [The command line finds the database through the secret file as well](workers.md#20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil)
- [A minimum score is applied after the limit, so a search can return fewer matches than asked for](explore.md#20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-)
- [New vectors move to the indexed part in bounded chunks, by one worker per model](explore.md#20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks)
- [New vectors are moved every few minutes during analysis and once more when it ends](explore.md#20261225-230746-new-vectors-are-moved-every-few-minutes-during-analysis-and-once-more-wh)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-"></a>

## Removing or clearing library data leaves nothing built from the removed songs

Requirement `20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-`, version 4

Removing a library and adding it back, or clearing library data, never leaves Nomarr producing incorrect information: nothing computed from the removed songs (indexes, remembered verdicts or job results) is served afterwards. Research votes and the genres kept in Curate are not derived data and are kept. Season marks and duplicates kept belong to the songs and go with them. A re-acquire flag goes too, and comes back only from the file itself.

Proven by:

- `tests/characterization/pg_schema/test_library_map_pg.py`
- `tests/characterization/pg_schema/test_library_reset_pg.py`
- `tests/unit/components/ml/vectors/test_ml_vector_registry_comp.py`
- `tests/unit/facades/test_library_clear.py`
- `tests/unit/facades/test_research_compare.py`
- `tests/unit/facades/test_research_duels.py`
- `tests/unit/services/test_stopping_jobs.py`
- `tests/unit/services/test_text_search_unreadable.py`

<a id="20261225-230622-requests-read-only-the-columns-they-need"></a>

## Requests read only the columns they need

Requirement `20261225-230622-requests-read-only-the-columns-they-need`, version 1

Requests read only the columns they need.

Proven by:

- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/services/test_library_map_svc.py`

<a id="20261225-230618-routine-polling-worker-noise-and-idle-progress-stay-out-of-traces-and-lo"></a>

## Routine polling, worker noise and idle progress stay out of traces and logs

Requirement `20261225-230618-routine-polling-worker-noise-and-idle-progress-stay-out-of-traces-and-lo`, version 1

Routine polling and worker noise are not traced, and an idle system writes no progress logs.

Proven by:

- `tests/unit/helpers/test_telemetry.py`

<a id="20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi"></a>

## Settings secrets Nomarr must use are stored encrypted, with the key outside the database

Requirement `20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi`, version 3

A secret Nomarr has to send to another service (the Navidrome API key, the Spotify client secret, the Lidarr API key) is stored only encrypted, under a key kept outside the database that Nomarr makes itself on first start. Why: these secrets cannot be stored as verifiers, because Nomarr must present them, and a database dump or backup must still not hand them over.

Served by:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)
- [Settings secrets are sealed with AES-256-GCM bound to the setting's name](api.md#20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name)
- [A secret that fails to decrypt is never used](api.md#20261225-230653-a-secret-that-fails-to-decrypt-is-never-used)
- [The key for sealed settings is a 32-byte file that startup protects](api.md#20261225-230750-the-key-for-sealed-settings-is-a-32-byte-file-that-startup-protects)

Proven by:

- `tests/unit/facades/test_lidarr.py`
- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261222-231257-sign-in-secrets-are-stored-only-as-verifiers"></a>

## Sign-in secrets are stored only as verifiers

Requirement `20261222-231257-sign-in-secrets-are-stored-only-as-verifiers`, version 3

Nomarr stores the admin password as a bcrypt hash, and the integration API key, web session tokens, Navidrome plugin credentials and enrolment codes as SHA-384 digests, in the database and in memory, never the secret itself. A presented secret is checked by hashing it and comparing digests in constant time. The API key is shown once, when it is made, and can only be replaced, never read back. Why: a database dump, backup or log of rows must not let anyone sign in. (The Navidrome API key and the Spotify secret must be sent to those services, so they are stored encrypted instead.)

Serves:

- [Cryptography in Nomarr follows NSA's CNSA 2.0 suite](requirements.md#20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite)
- [Settings secrets Nomarr must use are stored encrypted, with the key outside the database](requirements.md#20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi)

Served by:

- [A plugin signs in once with a short-lived single-use code and gets a credential of its own](playlists.md#20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues)
- [A web session is valid only while the database says so](api.md#20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa)
- [A password is at most 72 bytes, and a longer one is refused with a message that says so](api.md#20261223-194624-a-password-is-at-most-72-bytes-and-a-longer-one-is-refused-with-a-messag)
- [A password a person chooses has at least 8 characters and is not one of the 10,000 most used](build.md#20261225-080632-a-password-a-person-chooses-has-at-least-8-characters-and-is-not-one-of-)
- [The password Nomarr generates only serves to choose another one](interface.md#20261225-080822-the-password-nomarr-generates-only-serves-to-choose-another-one)

Proven by:

- `tests/unit/interfaces/web/test_api_key_if.py`
- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261222-030520-slow-work-never-holds-a-database-transaction-open"></a>

## Slow work never holds a database transaction open

Requirement `20261222-030520-slow-work-never-holds-a-database-transaction-open`, version 1

Work that can take longer than a database round trip (audio decoding, fingerprinting, model loading and inference, reading or writing audio files, folder walks, format conversion, network calls, index builds, retry waits) runs with no open transaction and no row lock on the session doing it. The database work around it happens in short transactions that commit or roll back before the slow step starts, so other sessions never queue behind a file, a model or a remote host, and no connection sits idle in a transaction.

Served by:

- [A file write checks for a scan without taking a lock](curate.md#20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock)
- [Changed folders wait in a stored queue and are sent to Lidarr in the background](curate.md#20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-)

Proven by:

- `tests/characterization/test_read_transactions_close_pg.py`

<a id="20261221-101950-storage-identifiers-never-leave-persistence"></a>

## Storage identifiers never leave persistence

Requirement `20261221-101950-storage-identifiers-never-leave-persistence`, version 1

Generated database identifiers (row ids, primary and foreign keys, edge ids, storage-key encodings) and raw rows stay inside the persistence layer. Everything above it, and every API response, export, token and handle, identifies a library by its unique name or its UUID, a song by its library UUID plus normalized path, a tag by namespace, name and value, and a scan by its library. A storage identifier is never used as fallback addressing.

Served by:

- [A tag is addressed by a token of its namespace, name and value, value type included](curate.md#20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-)
- [A song is addressed by a token of its library's UUID and its path](library.md#20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas)
- [A track described by a plugin is found by title first, then narrowed in widening steps](playlists.md#20261221-073412-a-seed-descriptor-resolves-deterministically-to-one-library-song)
- [A malformed song token is answered with 400 and a missing song with 404](library.md#20261225-230735-a-malformed-song-token-is-answered-with-400-and-a-missing-song-with-404)
- [A malformed tag token is answered with 400 and a vanished tag with 404](curate.md#20261225-230735-a-malformed-tag-token-is-answered-with-400-and-a-vanished-tag-with-404)

Proven by:

- `tests/characterization/test_public_facade_semantic_concurrency.py`
- `tests/integration/test_library_uuid_locator_identity_pg.py`
- `tests/integration/test_training_export_pg.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/helpers/test_tag_handle_codec.py`
- `tests/unit/persistence/api/test_facade_contracts.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`
- `tests/unit/persistence/database/test_library_repo.py`

<a id="20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable"></a>

## Tags in the nom namespace belong to Nomarr and are not user-editable

Requirement `20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable`, version 2

Tags whose name starts with nom: are written only by Nomarr: its tagging, calibration and maintenance operations. Tag curation (rename, merge, split, add, remove) rejects them (ADR-009).

Served by:

- [Nomarr's tags use each format's native way to hold several values](curate.md#20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain)
- [Cleaning Nomarr's tags drops only what Nomarr no longer writes](curate.md#20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate)
- [Moods and scores are never read back from a file](curate.md#20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-)
- [Writing Nomarr's tags touches only its own namespace and never doubles it](curate.md#20261225-230726-writing-nomarr-s-tags-touches-only-its-own-namespace-and-never-doubles-i)

Proven by:

- `tests/unit/components/library/test_tag_mapping_comp.py`
- `tests/unit/components/tagging/test_tagging_reader_comp.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials"></a>

## Telemetry never carries credentials

Requirement `20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials`, version 2

Traces and log lines never carry credentials such as a play link's signature.

Proven by:

- `tests/unit/components/lidarr/test_lidarr_client_comp.py`
- `tests/unit/components/navidrome/test_subsonic_client_comp.py`
- `tests/unit/helpers/test_telemetry.py`

<a id="20261224-111040-text-and-control-edges-in-the-ui-meet-wcag-contrast"></a>

## Text and control edges in the UI meet WCAG contrast

Requirement `20261224-111040-text-and-control-edges-in-the-ui-meet-wcag-contrast`, version 1

In every theme, text has a contrast of at least 4.5:1 against each background it is used on, and the edges of controls at least 3:1.

Proven by:

- `ui/src/lib/theme.test.ts`

<a id="20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value"></a>

## The configuration value in effect is the last durably stored one

Requirement `20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value`, version 4

A change takes effect only after it is stored, a failed store leaves the live value unchanged, and values changed through the web survive restarts.

Served by:

- [File and environment values fill stored settings on the first start only](api.md#20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261225-230622-the-database-computes-counts-and-statistics"></a>

## The database computes counts and statistics

Requirement `20261225-230622-the-database-computes-counts-and-statistics`, version 1

Counts and statistics are computed by the database.

Proven by:

- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/components/library/test_library_song_query_comp.py`

<a id="20261225-230653-the-essentia-models-keep-their-own-licence"></a>

## The Essentia models keep their own licence

Requirement `20261225-230653-the-essentia-models-keep-their-own-licence`, version 1

The Essentia models keep their own CC BY-NC-SA 4.0 licence, so commercial use of the models needs a licence from the MTG.

Serves:

- [Nomarr is free software under AGPL-3.0-or-later, so whoever runs it as a service must share its source](requirements.md#20261223-034941-nomarr-is-free-software-under-agpl-3-0-or-later-so-whoever-runs-it-as-a-)

<a id="20261222-235345-the-image-runs-nomarr-unprivileged-unable-to-change-its-own-code-or-gain"></a>

## The image runs Nomarr unprivileged, unable to change its own code or gain privileges

Requirement `20261222-235345-the-image-runs-nomarr-unprivileged-unable-to-change-its-own-code-or-gain`, version 2

The Nomarr image runs as an unprivileged user that owns only its config directory (settings file, caches, secret key) and its log directory; the code, models and web UI belong to root and are read-only to it. No file in the image keeps a setuid or setgid bit, and nothing runs as root at runtime (no cron or other root daemon); scheduled upkeep runs inside Nomarr. Why: Nomarr is reachable from the internet, so a compromised process must not be able to rewrite Nomarr, persist inside the container or become root.

<a id="20261225-230658-the-interface-holds-still-for-people-who-ask-for-less-motion"></a>

## The interface holds still for people who ask for less motion

Requirement `20261225-230658-the-interface-holds-still-for-people-who-ask-for-less-motion`, version 1

The durations of all interface animations come from shared values, which shrink to almost nothing when the system asks for reduced motion.

Served by:

- [The map on Home rests out of sight and starts still on request](interface.md#20261225-230801-the-map-on-home-rests-out-of-sight-and-starts-still-on-request)

Proven by:

- `ui/src/lib/theme.test.ts`

<a id="20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n"></a>

## The PostgreSQL schema is defined only by its Alembic migrations

Requirement `20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n`, version 3

Every PostgreSQL schema change is an Alembic migration in version control, applied by Alembic at startup. A model change is never a substitute for a migration.

Proven by:

- `tests/unit/persistence/migrations/test_current_schema_baseline.py`

<a id="20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc"></a>

## The production image holds only what runs and is built from pinned sources

Requirement `20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc`, version 2

Nomarr ships as a production image built from pinned, locked sources that holds only what Nomarr needs to run: no tests, no development dependencies, no build tooling.

Served by:

- [The vibe model is downloaded at image build from one pinned revision and checked by hash](explore.md#20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu)
- [Essentia is built from source with only the algorithms Nomarr uses](analysis.md#20261221-061056-the-production-ml-base-image-builds-a-minimal-essentia-from-pinned-sourc)

<a id="20261225-230623-the-python-version-is-chosen-explicitly-and-is-the-same-on-every-install"></a>

## The Python version is chosen explicitly and is the same on every installation path

Requirement `20261225-230623-the-python-version-is-chosen-explicitly-and-is-the-same-on-every-install`, version 1

The Python version is chosen explicitly and the same on every path.

<a id="20261225-230623-the-test-suite-runs-in-the-production-image-plus-test-only-additions"></a>

## The test suite runs in the production image plus test-only additions

Requirement `20261225-230623-the-test-suite-runs-in-the-production-image-plus-test-only-additions`, version 2

The test suite runs in that same image plus test-only additions, never in a different build.

<a id="20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa"></a>

## Unauthenticated credential endpoints throttle a client after repeated failures

Requirement `20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa`, version 3

Every endpoint that accepts a credential without a session (the web login, changing the password and Navidrome plugin enrolment) refuses a client for a while after repeated failures, counting each client by its real address: forwarded addresses are believed only from proxies the admin configured, and the memory used for counting is bounded. Why: the admin password and enrolment codes are guessable secrets reachable without a session, and Nomarr may sit behind a reverse proxy where every request arrives from the proxy's address.

Served by:

- [A client is counted by its real address, and forwarded addresses are believed only from known proxies](api.md#20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at)
- [One IPv6 /64 network counts as one client for sign-in throttling](api.md#20261224-111124-one-ipv6-64-network-counts-as-one-client-for-sign-in-throttling)
- [The refusal (429) ends when the oldest counted failure expires](api.md#20261225-230730-the-refusal-429-ends-when-the-oldest-counted-failure-expires)
- [Tracking of failed attempts stays bounded under a flood of distinct clients](api.md#20261225-230613-tracking-of-failed-attempts-stays-bounded-under-a-flood-of-distinct-clie)

Proven by:

- `tests/unit/helpers/test_request_throttle.py`
- `tests/unit/interfaces/test_route_authentication.py`

<a id="20261221-011205-web-pages-answer-in-under-a-second-when-warm"></a>

## Web pages answer in under a second when warm

Requirement `20261221-011205-web-pages-answer-in-under-a-second-when-warm`, version 2

Every request a web page makes to show itself answers in under one second when warm on the production library (about 46,000 songs), where possible. A page that cannot meet the target is reported with its measured time instead of silently missing it.

Served by:

- [Curate answers from its last reading, which is refreshed in the background](curate.md#20261221-042037-curate-answers-from-its-last-reading-and-checks-each-page-against-the-ta)
- [The map's points are sent as packed columns](explore.md#20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click)

<a id="20261224-111054-the-open-tab-is-in-the-address"></a>

## What a page shows is in its address, so any area can link to it

Requirement `20261224-111054-the-open-tab-is-in-the-address`, version 2

The tab, section or filled-in form shown on a page is part of its address, so that other pages can link to it. A link to a folded control opens its fold.

Served by:

- [Make a mix is one form for every way to start](playlists.md#20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths)
- [Every control is found by the words people use for it](interface.md#20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-)

Proven by:

- `ui/src/areas/Settings.test.tsx`
- `ui/src/lib/settingsSearch.test.ts`
- `ui/src/ui/Tabs.test.tsx`

<a id="20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded"></a>

## Work over a library or a result page runs a fixed number of queries and holds one batch in memory

Requirement `20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded`, version 3

Work over a whole library or a page of results runs a fixed number of queries, never one per song, and holds at most one batch of songs in memory at a time.

Served by:

- [Large index arrays are mapped from disk, not read into memory](workers.md#20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped)
- [A play history is resolved with one title query, because Navidrome ends a plugin call after 30 s](playlists.md#20261221-073412-a-play-history-request-resolves-all-its-descriptors-with-one-title-query)
- [Tag writing works on a fixed number of files at once](analysis.md#20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once)
- [Song and tag listings return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)
- [Tags are looked up with one condition per tag name](curate.md#20261222-084702-a-batch-of-tag-identities-is-resolved-in-one-query-with-one-condition-pe)
- [A folder's songs are found through an index that ignores the collation](storage.md#20261223-084721-a-folder-s-direct-members-are-read-through-a-path-prefix-index)

Proven by:

- `tests/characterization/pg_schema/test_uncalibrated_paths_pg.py`
- `tests/characterization/test_navidrome_descriptor_batch_pg.py`
- `tests/characterization/test_path_lookups_pg.py`
- `tests/characterization/test_scan_persistence_pg.py`
- `tests/unit/persistence/api/test_facade_contracts.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/domain/test_tagging_svc_search.py`
- `tests/unit/workflows/processing/test_backfill_vibe_vectors_wf.py`

<a id="20261221-101950-a-refused-or-failed-write-changes-nothing"></a>

## Writes are idempotent

Requirement `20261221-101950-a-refused-or-failed-write-changes-nothing`, version 3

Writes are idempotent: repeating one is safe and ends in the same state.

Served by:

- [A song is marked analysed only after everything else is stored](workers.md#20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed)
- [A failed mood write is tried again on a fresh session, which first reads what is stored](storage.md#20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [A writer that read an older state never overwrites a newer one](requirements.md#20261225-230639-a-writer-that-read-an-older-state-never-overwrites-a-newer-one)

Proven by:

- `tests/characterization/pg_schema/test_library_reset_pg.py`
- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/characterization/test_song_typed_boundary_failure_safety.py`
- `tests/characterization/test_vibe_pipeline_pg.py`
- `tests/unit/components/tagging/test_tag_write_comp.py`
- `tests/unit/persistence/api/test_facade_contracts.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
