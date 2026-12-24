# Requirements

[All specifications](README.md)

<a id="20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu"></a>

## A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI

Requirement `20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu`, version 1

When a user-facing feature depends on a derived cache (an index built from analysis results), Nomarr builds that cache itself when it is missing, outdated or out of date with the data it was built from, without an operator step, and the UI shows the cache's state and offers a rebuild. While a stale cache is rebuilt it keeps answering; only a missing cache makes the feature unavailable, with a reason. Caches used only by research tools may stay manual.

Serves:

- [A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success](requirements.md#20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is)

Served by:

- [The mood mix and sound neighbour indexes build themselves once, in the background, with bounded retries](explore.md#20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba)
- [The library map builds itself, places new songs beside their closest match and rebuilds once enough of the library has changed](explore.md#20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild)
- [The library map layout is a stored cache computed from one backbone's cold vectors by a replaceable algorithm](explore.md#20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co)
- [A settled map is rebuilt at most once an interval](explore.md#20261224-111124-a-settled-map-is-rebuilt-at-most-once-an-interval)

<a id="20261224-111040-a-failed-calibration-releases-its-libraries"></a>

## A failed calibration releases its libraries

Requirement `20261224-111040-a-failed-calibration-releases-its-libraries`, version 1

A calibration that fails, or yields nothing, hands its libraries back as not calibrated and applies nothing.

Proven by:

- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261224-111039-a-file-replaced-while-nomarr-compares-its-audio-is-not-overwritten"></a>

## A file replaced while Nomarr compares its audio is not overwritten

Requirement `20261224-111039-a-file-replaced-while-nomarr-compares-its-audio-is-not-overwritten`, version 1

A file that is replaced while its audio fingerprint is being compared is refused as changed and not overwritten.

Proven by:

- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261224-111039-a-file-that-cannot-be-read-is-an-error-never-a-song-without-tags"></a>

## A file that cannot be read is an error, never a song without tags

Requirement `20261224-111039-a-file-that-cannot-be-read-is-an-error-never-a-song-without-tags`, version 1

A file that cannot be read is an error for that song and is never stored as a song with no tags.

Proven by:

- `tests/unit/components/library/test_metadata_extraction_reads.py`

<a id="20261224-111040-a-gpu-that-cannot-be-read-gets-no-model"></a>

## A GPU that cannot be read gets no model

Requirement `20261224-111040-a-gpu-that-cannot-be-read-gets-no-model`, version 1

When the memory of the GPU cannot be read, no model is loaded on it.

Served by:

- [Without memory use per process the lower estimate of free GPU memory counts](analysis.md#20261224-111124-without-memory-use-per-process-the-lower-estimate-of-free-gpu-memory-cou)

Proven by:

- `tests/unit/components/ml/resources/test_ml_vram_coordinator_comp.py`

<a id="20261223-055500-seasonal-songs-stay-out-of-everyday-mixes-and-appear-in-their-season-s-m"></a>

## A holiday's songs appear in that holiday's mix, and the user says for each holiday whether they also stay out of everyday mixes

Requirement `20261223-055500-seasonal-songs-stay-out-of-everyday-mixes-and-appear-in-their-season-s-m`, version 2

Nomarr knows the holidays radio plays music for and builds a mix for each while it is on. A song belongs to a holiday only when the user confirmed it; evidence only suggests. For each holiday the user chooses whether its confirmed songs stay out of everyday mixes and the taste profile, or play all year too, because many holidays' songs are ordinary good songs the rest of the year. Christmas and Halloween start kept out; the others start in the pool. Which holidays and dates: the calendar of radio's seasonal channels, changeable by the user.

Served by:

- [Confirmed songs of a kept-out season are left out of every list that is not their season's own mix, applied in one place per route](playlists.md#20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se)
- [The Navidrome API takes seasonal_songs (exclude by default, or include) on similar-track, mood-mix and playlist/generate, and a season for seasonal playlists](playlists.md#20261223-055921-the-navidrome-api-takes-seasonal-songs-exclude-by-default-or-include-on-)
- [The seasonal mix is built from the user's own taste restricted to confirmed songs of one season, named Your <Season> Mix](playlists.md#20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir)
- [Similar songs leave out confirmed seasonal songs unless the starting song is seasonal](explore.md#20261223-194624-similar-songs-leave-out-confirmed-seasonal-songs-unless-the-starting-son)
- [Each season has a switch in Curate that says whether its confirmed songs stay out of everyday mixes](playlists.md#20261224-080632-each-season-has-a-switch-in-curate-that-says-whether-its-confirmed-songs)

<a id="20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi"></a>

## A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work

Requirement `20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi`, version 1

A library scan walks folders and records what changed on disk. Reading audio tags, seeding entities and ML tagging are separate background work that the scan only makes pending, so a scan never waits on them and a modified file is picked up again by that background work.

Served by:

- [Modified files return to pending metadata extraction and unchanged files are left alone](library.md#20261221-061018-keep-library-scans-fast-and-decouple-metadata-extraction-from-ml-work)
- [Folder scan records are stored per library path and stale ones are removed after a scan](library.md#20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov)
- [Rescanning a library never resets the processing state of songs it already knows, except a flagged song whose audio was replaced](library.md#20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea)
- [Configured library watchers trigger bounded scans without tagging](library.md#20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging)
- [Library scanning supports cached quick and full scans per library and preserves tagged files on moves](library.md#20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr)
- [A discovered file whose stored row cannot be rebased in place is added as a new file, never dropped](library.md#20261221-073410-a-discovered-file-whose-stored-row-cannot-be-rebased-in-place-is-added-a)
- [A file counts as audio for scanning by its lower-cased extension](library.md#20261221-073410-a-file-counts-as-audio-for-scanning-by-its-lower-cased-extension)
- [A folder scan refreshes an existing song when its modification time or file size differs from the stored values](library.md#20261221-073410-a-folder-scan-refreshes-an-existing-song-when-its-modification-time-or-f)
- [A scan retries a failed folder read once](library.md#20261221-073410-a-scan-retries-a-failed-folder-read-once)
- [A library with no ML work left is completed by an idle worker and queues calibration](library.md#20261221-073411-a-library-with-no-ml-work-left-is-completed-by-an-idle-worker-and-queues)
- [Idle workers find libraries whose ML tagging has finished](library.md#20261221-073411-idle-workers-find-libraries-whose-ml-tagging-has-finished)
- [Folder discovery measures a fixed number of folders at once and returns them in walk order](library.md#20261221-102010-folder-discovery-measures-up-to-8-folders-at-once-and-returns-them-in-wa)
- [A library watcher retries a refused scan and is restarted when it is not running](library.md#20261223-194624-a-library-watcher-retries-a-refused-scan-and-is-restarted-when-it-is-not)
- [A quick scan remembers a folder only after its missing songs are removed](library.md#20261224-111040-a-quick-scan-remembers-a-folder-only-after-its-missing-songs-are-removed)
- [A scan the file watcher is refused is tried again](library.md#20261224-111040-a-scan-the-file-watcher-is-refused-is-tried-again)
- [Moving a library folder makes the next quick scan check everything](library.md#20261224-111040-moving-a-library-folder-makes-the-next-quick-scan-check-everything)

<a id="20261224-111040-a-paused-background-worker-claims-nothing-until-it-is-resumed"></a>

## A paused background worker claims nothing until it is resumed

Requirement `20261224-111040-a-paused-background-worker-claims-nothing-until-it-is-resumed`, version 1

A background worker that is paused finishes the song in hand, claims nothing more while it is paused, and goes on when it is resumed.

Proven by:

- `tests/unit/services/test_stopping_jobs.py`

<a id="20261221-101950-a-request-naming-a-missing-entity-fails-closed"></a>

## A request naming a missing entity fails closed

Requirement `20261221-101950-a-request-naming-a-missing-entity-fails-closed`, version 1

When a request names a library, song, tag, scan or folder that does not exist (or no longer resolves), it is refused or returns nothing. It changes nothing, no entity is created to stand in for it, and no other identifier is tried instead.

Served by:

- [A tag is addressed by a token of its namespace, name and value](curate.md#20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-)
- [A mood batch publishes the songs it can find and reports the rest as missing](curate.md#20261221-073410-a-mood-replacement-for-a-locator-that-no-longer-resolves-reports-missing)
- [A song is addressed by a token of its library UUID and path](library.md#20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas)
- [Finding a song by bare path across all libraries returns it only when exactly one library holds that path](library.md#20261221-073410-finding-a-song-by-bare-path-across-all-libraries-returns-it-only-when-ex)
- [Rename, merge and split on a tag that does not exist raise not-found](curate.md#20261221-073410-rename-merge-and-split-on-a-tag-that-does-not-exist-raise-not-found-and-)
- [A mood mix for an unknown mood is refused](playlists.md#20261221-073412-a-mood-mix-for-an-unknown-mood-is-refused)
- [A mood mix whose seed song is absent from the mood index is refused](playlists.md#20261221-073412-a-mood-mix-whose-seed-song-is-absent-from-the-mood-index-is-refused)
- [A similar-tracks request is refused when the seed does not resolve or has no stored vector](playlists.md#20261221-073412-a-similar-tracks-request-is-refused-when-the-seed-does-not-resolve-or-ha)
- [A similar-tracks search refuses an unknown backbone, a missing index and a missing seed vector distinctly](explore.md#20261221-073412-a-similar-tracks-search-refuses-an-unknown-backbone-a-missing-index-and-)
- [Resolving song tokens to track descriptors reports the tokens it could not resolve](playlists.md#20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-)

Proven by:

- `tests/unit/components/infrastructure/test_path_comp.py`
- `tests/unit/interfaces/test_song_playback.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`
- `tests/unit/persistence/api/test_library_scans_domain.py`
- `tests/unit/persistence/api/test_library_songs_folder_domain.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`
- `tests/unit/persistence/database/test_ml_inference_repo_scope.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/services/domain/test_tagging_svc_query.py`

<a id="20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is"></a>

## A request that cannot be served because something it needs is missing is answered with an explicit error, never an empty success

Requirement `20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is`, version 1

When a request depends on something that is not available (an index not built, a backbone with no vector index, an unconfigured integration user), the answer is an explicit unavailable or misconfigured error carrying a reason, or a response whose own readiness field says it is not ready. It is never an empty result that looks like success.

Served by:

- [Mood mixes rank mood carriers by the similarity of their mood-head contribution medoids](playlists.md#20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr)
- [A trial offers one seed and two playlists, one built by each method](research.md#20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden)
- [A misconfigured Navidrome API user answers 422](playlists.md#20261221-073412-a-misconfigured-navidrome-api-user-answers-422-instead-of-empty-playlist)
- [A mood mix requested before the mood index is built answers 503](playlists.md#20261221-073412-a-mood-mix-requested-before-the-mood-index-is-built-answers-503)
- [A similar-tracks request is refused when the seed does not resolve or has no stored vector](playlists.md#20261221-073412-a-similar-tracks-request-is-refused-when-the-seed-does-not-resolve-or-ha)
- [A similar-tracks search refuses an unknown backbone, a missing index and a missing seed vector distinctly](explore.md#20261221-073412-a-similar-tracks-search-refuses-an-unknown-backbone-a-missing-index-and-)
- [A vector search for a backbone with no vector index answers 503](playlists.md#20261221-073412-a-vector-search-for-a-backbone-with-no-vector-index-answers-503)
- [A cache a feature needs is kept current by Nomarr itself and can be rebuilt from the UI](requirements.md#20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu)

Proven by:

- `tests/unit/facades/test_research_moods.py`
- `tests/unit/services/test_cache_self_maintenance.py`
- `tests/unit/services/test_section_index_svc_readiness.py`

<a id="20261224-111040-a-search-index-broken-by-an-interrupted-build-is-replaced"></a>

## A search index broken by an interrupted build is replaced

Requirement `20261224-111040-a-search-index-broken-by-an-interrupted-build-is-replaced`, version 1

A vector index that an interrupted build left invalid or missing is built again by the application.

Proven by:

- `tests/characterization/pg_schema/test_vector_index_validity_pg.py`

<a id="20261223-055551-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with"></a>

## A song flagged for re-acquiring can be sent to Lidarr in one action, without loosening Lidarr's profiles

Requirement `20261223-055551-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with`, version 2

With the Lidarr connection on, each song on Curate's re-acquire list can be sent to Lidarr to fetch a better copy, one song or a whole list at a time, and the list shows which songs were already sent and what came of it. Nomarr asks for the song's whole album, picks a lossless release itself, and tells Lidarr to grab that release; Lidarr's quality profiles are left as they are. A song leaves the list through the existing rules (its file is replaced and rescanned, or it is dismissed), not when it is sent.

Served by:

- [Re-acquire asks Lidarr for the song's album, grabs one lossless release, and leaves quality profiles alone](curate.md#20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a)
- [A song is matched to its Lidarr album by path, through the path map or Lidarr's root folders](curate.md#20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li)
- [Sending a song to Lidarr can add its missing artist, unmonitored, on one exact name match](curate.md#20261224-024428-sending-a-song-to-lidarr-can-add-its-missing-artist-unmonitored-on-one-e)
- [Songs sent to Lidarr wait in a stored line that is worked off one album at a time, with its state shown and a stop](curate.md#20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-)
- [Sending a song Lidarr has not matched confirms Lidarr's own guess when title and length say it is the same song](curate.md#20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t)

<a id="20261223-055500-a-song-is-seasonal-on-the-user-s-word-inferred-seasonal-marks-are-sugges"></a>

## A song is seasonal on the user's word; inferred seasonal marks are suggestions the user reviews first

Requirement `20261223-055500-a-song-is-seasonal-on-the-user-s-word-inferred-seasonal-marks-are-sugges`, version 1

A song counts as seasonal only when someone marked it for a season in Nomarr or accepted a suggestion. Evidence Nomarr can read without new models produces suggestions, never marks: a seasonal genre tag in the file, then a seasonal word in the title or album, then sound similarity to songs already marked. Each suggestion shows its source and reason. A suggestion that was rejected is remembered and not made again. Suggestions change no mix until accepted.

Served by:

- [Evidence for a season is read in a fixed order of trust and only ever produces suggestions: a genre the title or album backs, the list of well-known songs, title and album words, and last a genre alone](playlists.md#20261223-055921-evidence-for-a-season-is-read-in-a-fixed-order-of-trust-and-only-ever-pr)
- [Seasonal suggestions are reviewed in Curate: accept, reject, mark yourself or mark all, and nothing affects a mix until a mark is confirmed](playlists.md#20261223-055921-seasonal-suggestions-are-reviewed-in-curate-accept-reject-mark-yourself-)
- [A duplicate is not deleted when its season decision cannot be passed on](curate.md#20261224-111039-a-duplicate-is-not-deleted-when-its-season-decision-cannot-be-passed-on)
- [A season mark a person decided or made stays when the file is replaced by another recording](library.md#20261224-111039-a-season-mark-a-person-decided-or-made-stays-when-the-file-is-replaced-b)
- [A season mark a person made is never erased by a later seasonal scan](playlists.md#20261224-111039-a-season-mark-a-person-made-is-never-erased-by-a-later-seasonal-scan)
- [Removing a duplicate passes its season decision to the kept song](playlists.md#20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song)

<a id="20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi"></a>

## A song keeps one coherent set of tags and derived data through scans, edits and writes

Requirement `20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi`, version 1

Whatever scans, tag edits, hydration, inference saves or mood replacements run, each song holds one consistent set of tags and derived data: removing a song removes only that song's data, writes land whole, and a rescan keeps what Nomarr already computed.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)

Served by:

- [Song tags read back in the order they were written](curate.md#20261221-011205-song-tags-read-back-in-the-order-they-were-written)
- [Saving a song's inference result replaces it whole and touches only that backbone's vectors](analysis.md#20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an)
- [Song hydration is an atomic, idempotent intent with bounded batch commits](storage.md#20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits)
- [Song-tag assignments preserve complete domain provenance](curate.md#20261221-061019-song-tag-assignments-preserve-complete-domain-provenance)
- [Rescanning a library never resets the processing state of songs it already knows, except a flagged song whose audio was replaced](library.md#20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea)
- [Removing a song by locator deletes only that song and its derived data](library.md#20261221-073410-removing-a-song-by-locator-deletes-only-that-song-and-its-derived-data)
- [A song's inference results are durable before it is marked processed](workers.md#20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed)
- [A failed mood replacement is retried a bounded number of times, each on a fresh session](storage.md#20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session)
- [A mood replacement whose commit outcome is unknown is retried, and a write that landed is not repeated](storage.md#20261221-102010-a-mood-replacement-whose-commit-outcome-is-unknown-is-reported-as-ambigu)
- [A mood replacement that cannot complete within its attempts is an infrastructure failure](storage.md#20261221-102010-any-other-mood-replacement-failure-is-an-infrastructure-failure)
- [Mood replacements for the same song serialize on the song row](build.md#20261221-102010-mood-replacements-for-the-same-song-serialize-on-the-song-row)
- [Relinking a tag is duplicate-safe and reports moved, skipped and orphaned counts](storage.md#20261222-023510-relinking-a-tag-is-duplicate-safe-and-reports-moved-skipped-and-orphaned)
- [Hydrating songs as a batch leaves the same rows as hydrating each song alone](storage.md#20261223-084721-hydrating-songs-as-a-batch-leaves-the-same-rows-as-hydrating-each-song-a)
- [Renaming, merging, splitting or removing an artist in Curate also changes the same value of artists](curate.md#20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-)
- [Track and disc numbers are read from every container as number or number/total](curate.md#20261223-194624-track-and-disc-numbers-are-read-from-every-container-as-number-or-number)
- [A season mark a person decided or made stays when the file is replaced by another recording](library.md#20261224-111039-a-season-mark-a-person-decided-or-made-stays-when-the-file-is-replaced-b)
- [A song edited while its file is being written is written again](library.md#20261224-111039-a-song-edited-while-its-file-is-being-written-is-written-again)
- [A semicolon inside a single tag value is part of the text](curate.md#20261224-111040-a-semicolon-inside-a-single-tag-value-is-part-of-the-text)
- [A tag value too long to store is cut](library.md#20261224-111040-a-tag-value-too-long-to-store-is-cut)
- [A Curate decision hides a row only in the view where it was made, and a merge uses only the values on screen](curate.md#20261223-194624-a-curate-decision-hides-a-row-only-in-the-view-where-it-was-made-and-a-m)

<a id="20261224-111040-a-song-path-between-exact-opposites-is-refused"></a>

## A song path between exact opposites is refused

Requirement `20261224-111040-a-song-path-between-exact-opposites-is-refused`, version 1

A song path between two songs whose vectors point in exactly opposite directions is refused.

Proven by:

- `tests/unit/components/ml/vectors/test_song_mix_edge_cases.py`

<a id="20261224-111040-a-song-path-is-refused-rather-than-returned-shorter"></a>

## A song path is refused rather than returned shorter

Requirement `20261224-111040-a-song-path-is-refused-rather-than-returned-shorter`, version 1

A song path that has lost one of its songs is refused as an error and never returned as a shorter path.

Proven by:

- `tests/characterization/test_song_mix_requests_pg.py`

<a id="20261223-054046-a-song-s-musicbrainz-ids-are-source-metadata-read-from-its-own-file"></a>

## A song's MusicBrainz IDs are source metadata read from its own file

Requirement `20261223-054046-a-song-s-musicbrainz-ids-are-source-metadata-read-from-its-own-file`, version 1

The MusicBrainz identifiers a file already carries (recording, artist, release, release group, work) are read into Nomarr as the file's own source metadata, the same way artist, album and ISRC are: they are stored as ordinary tags on the song, they identify the song to other tools, and Nomarr never looks them up, creates or rewrites them. They are not Nomarr-owned nom: tags.

Served by:

- [A file's MusicBrainz IDs are read from every container into five canonical source tags](library.md#20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic)
- [Hydration stores a file's MusicBrainz IDs as ordinary source tags and tag writes leave them alone](library.md#20261223-054122-hydration-stores-a-file-s-musicbrainz-ids-as-ordinary-source-tags-and-ta)
- [The song panel lists a song's MusicBrainz IDs, each linking to musicbrainz.org](interface.md#20261223-054122-the-song-panel-lists-a-song-s-musicbrainz-ids-each-linking-to-musicbrain)

<a id="20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te"></a>

## A typed description finds library songs by how they sound, through one text-and-audio model whose weights may ship in an AGPL app

Requirement `20261223-055921-a-typed-description-finds-library-songs-by-how-they-sound-through-one-te`, version 1

Text search turns a typed description ("rainy late-night jazz") into a list of library songs. It does this by comparing the description's vector with each song's vector in a shared space made by one text-and-audio model, so a song is matched on its sound, not on its tags. The model's weights are licensed for redistribution inside an AGPL-3.0-or-later application, and the licence and the model's changes are recorded where the model ships (NOTICE and build_resources/models/README.md). The result is a suggestion that can be wrong, and the interface says so in plain words. Search never changes a song, a tag or a file.

Served by:

- [A song's vibe vector is the normalised mean of its 10 s windows' normalised vectors](explore.md#20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis)
- [A text query is embedded on the CPU with the model's instruction in front, and recent query vectors are reused](explore.md#20261223-060105-a-text-query-is-embedded-on-the-cpu-with-the-model-s-instruction-in-fron)
- [The vibe text side tokenizes in plain Python and reproduces the reference token ids exactly](explore.md#20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc)
- [Installing the vibe model does not change the model suite hash](explore.md#20261223-060106-installing-the-vibe-model-does-not-change-the-model-suite-hash)
- [POST /api/web/text-search returns the library songs closest to a description and answers 503 when search cannot run](explore.md#20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript)
- [The Explore text search takes a description, lists matching songs, and makes a playlist from them, in three depths](interface.md#20261223-060106-the-explore-text-search-takes-a-description-lists-matching-songs-and-mak)
- [The vibe model is packaged by a pinned, hash-checked download at image build, with its licence and credits shipped beside it](explore.md#20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu)
- [Vibe vectors are moved to the cold tier and indexed like every other backbone's](explore.md#20261223-060106-vibe-vectors-are-moved-to-the-cold-tier-and-indexed-like-every-other-bac)
- [Text search is on only when every file of its model is installed](explore.md#20261224-111040-text-search-is-on-only-when-every-file-of-its-model-is-installed)
- [Explore says when a search covers only part of the library](interface.md#20261224-111054-explore-says-when-a-search-covers-only-part-of-the-library)
- [The vibe model's audio graph is rewritten for the GPU at image build, and must give the same vectors](explore.md#20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and)

<a id="20261224-111040-a-vibe-vector-counts-only-if-the-installed-model-made-it"></a>

## A vibe vector counts only if the installed model made it

Requirement `20261224-111040-a-vibe-vector-counts-only-if-the-installed-model-made-it`, version 1

A song's vibe vector is current only if the installed vibe model made it; otherwise it is made again.

Served by:

- [A background task makes the vibe vector of every song that lacks a current one](explore.md#20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c)

Proven by:

- `tests/characterization/test_vibe_pipeline_pg.py`
- `tests/unit/services/test_discovery_worker_vibe_decode.py`

<a id="20261221-101950-a-write-changes-only-what-differs"></a>

## A write changes only what differs

Requirement `20261221-101950-a-write-changes-only-what-differs`, version 1

A write to tags, files or rows leaves untouched everything whose value would not change: an unchanged file is not rewritten (its modification time stays), an unchanged field stays byte-for-byte, an unchanged song is not marked for rewriting, and publishing the same state again reports no change.

Served by:

- [Container metadata cleanup removes only known foreign-container fields and gives MusicBrainz tags the names of the file's own format](curate.md#20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields)
- [Orphaned tag cleanup deletes only tag definitions no song uses](curate.md#20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation)
- [Library move detection uses stored audio fingerprints and never deletes source files](library.md#20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-)
- [A mood replacement deletes and inserts only the tags that differ](curate.md#20261221-073410-a-mood-replacement-writes-only-the-difference)
- [A scoped relink moves only the given songs' edges](curate.md#20261221-073410-relinking-can-be-limited-to-given-songs)
- [Split and rename report whether a target tag was created or merged into an existing one](curate.md#20261221-073410-split-and-rename-report-whether-a-target-tag-was-created-or-merged-into-)
- [Adding a tag value to chosen songs keeps existing values](curate.md#20261221-073411-adding-a-tag-value-to-chosen-songs-keeps-existing-values-and-changes-onl)
- [Removing a tag value from chosen songs keeps the other values](curate.md#20261221-073411-removing-a-tag-value-from-chosen-songs-keeps-the-other-values-and-rewrit)
- [Removing song tags deletes tag definitions that no song references](curate.md#20261221-073411-removing-song-tags-deletes-tag-definitions-that-no-song-references)
- [The ML worker computes a chromaprint only for a song with no stored one](analysis.md#20261221-073411-the-ml-worker-computes-a-chromaprint-only-for-a-song-with-no-stored-one)
- [Curated standard tags are written back into the file's own fields](curate.md#20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change)
- [The audio fingerprint of a file changed by another app is compared once per change](curate.md#20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-)
- [With a different fingerprint the song is replaced by a re-import](curate.md#20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import)
- [When another app changed only a file's tags, the external-change setting decides what happens](curate.md#20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-)
- [Relinking a tag is duplicate-safe and reports moved, skipped and orphaned counts](storage.md#20261222-023510-relinking-a-tag-is-duplicate-safe-and-reports-moved-skipped-and-orphaned)

Proven by:

- `tests/unit/persistence/api/test_issue_192_write_mode_transition.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261224-111040-an-unfinished-calibration-carries-on-after-a-restart"></a>

## An unfinished calibration carries on after a restart

Requirement `20261224-111040-an-unfinished-calibration-carries-on-after-a-restart`, version 1

A library counts as calibrating until the calibration has been applied to its songs, so a restart in between carries on.

Proven by:

- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261224-111040-any-change-to-the-vibe-model-gives-it-a-new-version"></a>

## Any change to the vibe model gives it a new version

Requirement `20261224-111040-any-change-to-the-vibe-model-gives-it-a-new-version`, version 1

The version of the vibe model changes whenever any of its files or its configuration changes.

Proven by:

- `tests/unit/components/ml/text_search/test_ml_vibe_audio_comp.py`
- `tests/unit/components/ml/text_search/test_ml_vibe_text_comp.py`
- `tests/unit/scripts/test_fetch_vibe_model.py`

<a id="20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea"></a>

## Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference

Requirement `20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea`, version 1

Calibration is stored state derived from the stored raw scores. It can be generated, applied, exported, imported and cleared as separate operations, none of which reruns model inference, and long operations return at once and report their status.

Served by:

- [Bulk calibration apply is non-blocking and reports progress](analysis.md#20261221-061020-bulk-calibration-apply-is-non-blocking-and-reports-progress)
- [Calibration state is derived from bounded database histograms and supports idempotent recalculation](analysis.md#20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor)
- [Calibration rescales a raw score linearly between p5 and p95](analysis.md#20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95)
- [Clearing all calibration data resets every song to not-calibrated](analysis.md#20261221-073411-clearing-all-calibration-data-resets-every-song-to-not-calibrated)
- [Starting histogram generation returns immediately and its status is exposed](analysis.md#20261221-073411-starting-histogram-generation-returns-immediately-and-its-status-is-expo)
- [The calibration reconciliation report lists libraries with a writable mode and outdated files](analysis.md#20261221-073411-the-calibration-reconciliation-report-lists-libraries-with-a-writable-mo)
- [A library counts as calibrated only when none of its analysed songs waits for calibration](workers.md#20261223-194624-a-library-counts-as-calibrated-only-when-none-of-its-analysed-songs-wait)
- [Generating calibration and applying it do not run at the same time](workers.md#20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time)
- [Reading why a song has its moods leaves the song unchanged](analysis.md#20261223-194624-reading-why-a-song-has-its-moods-leaves-the-song-unchanged)
- [A failed calibration is shown as failed, with its reason](interface.md#20261224-111054-a-failed-calibration-is-shown-as-failed-with-its-reason)
- [Calibration import matches entries to registered models and skips unmatched or unchanged ones](analysis.md#20261221-073411-calibration-import-matches-entries-to-registered-models-and-skips-unmatc)
- [The calibration export is a version 2 envelope with one entry per stored state](analysis.md#20261221-073411-the-calibration-export-is-a-version-2-envelope-with-one-entry-per-state-)
- [Calibration history snapshots are stored per model, head and label and trimmed to the newest N](analysis.md#20261221-073411-calibration-history-snapshots-are-stored-per-model-head-and-label-and-tr)

<a id="20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden"></a>

## Callers speak domain entities; persistence internals stay hidden

Requirement `20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden`, version 1

Components, services and workflows talk to persistence only in shared domain entities (Song, Library, Tag, Scan), which may be partly filled. Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL, so the database behind it could change without touching a caller. One user intent is one persistence call that completes or fails as a whole; callers never assemble table writes or transactions themselves.

Served by:

- [Audio metadata is derived from source tags without embedded song metadata-cache columns](curate.md#20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat)
- [Song-tag assignments preserve complete domain provenance](curate.md#20261221-061019-song-tag-assignments-preserve-complete-domain-provenance)
- [Tag values use one canonical domain representation with explicit empty state](curate.md#20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s)
- [A song's artists, display artist, album artist and genre come from its file fields by fixed rules](curate.md#20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs)
- [ML persistence uses canonical output and embedding stream intents](analysis.md#20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents)
- [Persistence is synchronous with one session per thread and translates storage errors](storage.md#20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st)

Proven by:

- `tests/characterization/test_song_typed_boundary_failure_safety.py`
- `tests/integration/test_song_upsert_state_boundary_pg.py`
- `tests/sabotage/test_no_facades_begin_transactions.py`
- `tests/unit/helpers/dataclasses/test_song_dataclass.py`
- `tests/unit/helpers/dataclasses/test_song_tag_dataclass.py`
- `tests/unit/helpers/dataclasses/test_vector_dataclass.py`
- `tests/unit/helpers/dataclasses/test_worker_claim_dataclass.py`
- `tests/unit/interfaces/api/test_library_id_codec.py`
- `tests/unit/persistence/api/test_facade_contracts.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_facade_identity_bridge.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`

<a id="20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite"></a>

## Cryptography in Nomarr follows NSA's CNSA 2.0 suite

Requirement `20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite`, version 1

Cryptography in Nomarr follows NSA's CNSA 2.0 suite. Key exchange Nomarr controls uses ML-KEM-1024; connections to outside services offer ML-KEM-1024 first and use the strongest key exchange the other end supports. Symmetric encryption is AES-256. A hash or MAC that protects a secret is SHA-384 or longer. Password storage uses bcrypt, which CNSA does not cover. Hashes used only for identity, caching or change detection (model file checks, cache names, row keys) are exempt. Why: Nomarr is exposed to the internet for the Navidrome plugin, and data recorded now must stay protected once quantum computers break today's public-key cryptography; CNSA 2.0 is the strictest published list, stricter than CISA's minimum (ML-KEM, ML-DSA, SLH-DSA).

Served by:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)
- [Settings secrets are sealed with AES-256-GCM bound to the setting's name](api.md#20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name)
- [Outbound TLS offers ML-KEM-1024 first, then hybrid ML-KEM-768, then classical groups](build.md#20261223-011011-outbound-tls-offers-ml-kem-1024-first-then-hybrid-ml-kem-768-then-classi)

Proven by:

- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c"></a>

## Duplicate songs are found from evidence and removed only by the user's choice

Requirement `20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c`, version 1

Nomarr finds songs that are the same recording held more than once, from evidence it can show: a shared MusicBrainz recording ID, an identical audio fingerprint, or a near-identical sound with the same length. Nomarr never removes, hides or merges a song because it looks like a duplicate: the user sees the group, the evidence and the differences between its files, and chooses which file to keep.

Served by:

- [A duplicate group shows how its files differ and only suggests which to keep](curate.md#20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-)
- [Curate's Duplicates tab lists groups with their evidence and asks before removing](curate.md#20261223-054122-curate-s-duplicates-tab-lists-groups-with-their-evidence-and-asks-before)
- [Duplicate groups are tied by evidence in a fixed order of trust and shown strongest first](curate.md#20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show)
- [Keeping both copies is remembered per pair and a new copy brings the group back](curate.md#20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro)
- [Removing duplicates deletes only the files the user named from a group that still stands](curate.md#20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t)
- [A duplicate is not deleted when its season decision cannot be passed on](curate.md#20261224-111039-a-duplicate-is-not-deleted-when-its-season-decision-cannot-be-passed-on)
- [Duplicate removals run one at a time](curate.md#20261224-111039-duplicate-removals-run-one-at-a-time)
- [Removing a duplicate passes its season decision to the kept song](playlists.md#20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song)
- [Removing duplicates never deletes the last copy](curate.md#20261224-111039-removing-duplicates-never-deletes-the-last-copy)
- [Lidarr is told about each file that removing duplicates deletes](curate.md#20261224-111040-lidarr-is-told-about-each-file-that-removing-duplicates-deletes)
- [A duplicate group lists at most 50 songs](curate.md#20261224-111124-a-duplicate-group-lists-at-most-50-songs)

<a id="20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline"></a>

## Each area of the UI has one job, and Home runs the whole pipeline

Requirement `20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline`, version 1

Home shows what the pipeline is doing and what it needs from a person, and has the controls of each step. Explore is for getting to know the library: map, search, charts and moods, with ways to turn what is found into a playlist. Playlists makes mixes and playlists. Curate corrects tags and files. Research is for testing and building better models and searches, and nothing a listener needs lives only there. Settings holds every setting and all maintenance in one place. A control that helps in two places may appear in both, as the same component with the same words. Everyday controls are visible in Simple mode; controls for rare or expert use are folded or shown in Expert.

Served by:

- [Home shows the pipeline as five steps that each open to their controls](interface.md#20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls)
- [A playlist can be made from a box or a line drawn on the library map](interface.md#20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map)
- [Every song list offers the same Download playlist](interface.md#20261223-224409-every-song-list-offers-the-same-download-playlist)
- [Research lists only experiments and work on models](research.md#20261223-224409-research-lists-only-experiments-and-work-on-models)
- [Settings has one address for each section and a search that finds every control](interface.md#20261223-224409-settings-has-one-address-for-each-section-and-a-search-that-finds-every-)
- [The live map on Home shows songs as they arrive](interface.md#20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive)
- [An area with no songs to work with says why it is empty and links to Home](interface.md#20261224-001016-an-area-with-no-songs-to-work-with-says-why-it-is-empty-and-links-to-hom)
- [A destructive Curate change is sent only when its undo window closes](curate.md#20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes)
- [Changing a library's write mode asks first](interface.md#20261224-111040-changing-a-library-s-write-mode-asks-first)
- [Leaving Curate sends a change that waits in its undo window](curate.md#20261224-111040-leaving-curate-sends-a-change-that-waits-in-its-undo-window)
- [A failed calibration is shown as failed, with its reason](interface.md#20261224-111054-a-failed-calibration-is-shown-as-failed-with-its-reason)
- [A page part that fails shows a Reload button](interface.md#20261224-111054-a-page-part-that-fails-shows-a-reload-button)
- [The page says when songs were left out of a playlist file](interface.md#20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file)
- [The vibe backfill is the Prepare search step on Home](explore.md#20261224-111124-the-vibe-backfill-is-the-prepare-search-step-on-home)

Proven by:

- `ui/src/areas/home/Home.test.tsx`
- `ui/src/areas/settings/Maintenance.test.tsx`
- `ui/src/ui/Layers.test.tsx`

<a id="20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t"></a>

## Errors shown to users or clients are replaced by a generic message and the details are logged

Requirement `20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t`, version 1

Where an exception is shown to a user or API client its text is replaced by a fixed generic message and the full exception is logged; the visible text never contains file paths, library identifiers, database row ids, SQL or connection strings.

Served by:

- [A tag is addressed by a token of its namespace, name and value](curate.md#20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-)
- [Curation edits the service refuses are answered 400 with the service's reason](curate.md#20261221-073411-curation-edits-the-service-refuses-are-answered-400-with-the-service-s-r)
- [Filesystem failures map to a client-safe status per kind with a generic body](api.md#20261221-073411-filesystem-failures-map-to-a-client-safe-status-per-kind-with-a-generic-)

Proven by:

- `tests/unit/interfaces/api/test_api_app_filesystem_error_handler.py`
- `tests/unit/persistence/api/test_song_recovery_concurrency.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work"></a>

## Every background job can be stopped, and a stopped job ends as cancelled and starts no further work

Requirement `20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work`, version 2

Every background job stops when asked; a job that cannot be stopped is a bug. A stop request ends a background job in the terminal state cancelled, not complete. No further item is started, the job's completion hook does not run, and the job's lifecycle state is reset so that new work can start.

Served by:

- [Tag-write reconciliation uses bounded retries and reports partial completion](library.md#20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple)
- [Clearing library data stops all library work first and never reports success for a failed clear](library.md#20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r)
- [Deleting a library first stops its watcher and quiesces its tasks, and is refused if a task does not stop](library.md#20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is)
- [Building and loading a mood index preserves its identity, rejects incompatible data and cancels without publishing](research.md#20261222-023511-building-and-loading-a-mood-index-preserves-its-identity-rejects-incompa)
- [The vibe backfill reports progress and stops within seconds](explore.md#20261224-111124-the-vibe-backfill-reports-progress-and-stops-within-seconds)
- [A background task ends complete, cancelled or errored, with one run per task id](workers.md#20261222-034755-a-background-task-ends-complete-cancelled-or-errored-with-one-run-per-ta)

Proven by:

- `tests/unit/services/infrastructure/test_background_task_svc.py`
- `tests/unit/services/test_pipeline_job_endings.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/services/test_stopping_jobs.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`
- `tests/unit/workflows/calibration/test_generate_calibration_wf.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`
- `tests/unit/workflows/library/test_scan_cancellation_terminal.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`

<a id="20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked"></a>

## Every library file access stays inside a configured library root, checked on the canonical path

Requirement `20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked`, version 1

Every time Nomarr touches a library file (listing, reading tags, playing, writing tags, converting, moving or deleting) the path first goes through one check: it is made canonical, with symlinks and '..' resolved, and must lie inside a configured library root, or the operation is refused and nothing is touched. This holds for paths from API requests and the CLI and for paths read back from the database, which are checked again against the current root because a root can change after a row was stored. Library roots are canonical, disjoint and non-empty. Nomarr's own temporary files go only in <root>/.ignore/nomarr, and reconciling the library never deletes audio files. The web filesystem browser only lists, beneath the root, returns names relative to it, and refuses traversal and symlinks that escape; with no library configured it is an error. Why: any path Nomarr is handed can be wrong by accident or on purpose, and the library is usually the owner's only copy of their music, so no feature may open a library path without the check.

Served by:

- [A playlist file is saved only into an existing library root, and whole or not at all](playlists.md#20261223-194624-a-playlist-file-is-saved-only-into-an-existing-library-root-and-whole-or)

Proven by:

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
- `tests/unit/interfaces/web/test_fs_if.py`
- `tests/unit/interfaces/web/test_library_crud_if.py`
- `tests/unit/interfaces/web/test_tags_if.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`
- `tests/unit/workflows/library/test_reconcile_paths_wf.py`
- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261222-023508-every-nomarr-python-installation-path-installs-from-the-locked-uv-projec"></a>

## Every Nomarr Python installation path installs from the locked uv project and fails on lock drift

Requirement `20261222-023508-every-nomarr-python-installation-path-installs-from-the-locked-uv-projec`, version 2

Every active Nomarr-owned Python installation path (local development, CI and the Docker images) uses uv with the project dependency declaration and the shared lockfile as its only dependency authority, and fails when the lockfile no longer matches the declaration instead of resolving a second dependency graph. The CPU and GPU ONNX runtime variants come from the same locked project, each installation selecting its variant without install-then-replace, and the Python version is chosen explicitly and the same on every path.

<a id="20261221-173300-every-operation-that-changes-data-reports-what-it-changed"></a>

## Every operation that changes data reports what it changed

Requirement `20261221-173300-every-operation-that-changes-data-reports-what-it-changed`, version 3

Every operation that changes data (tag edits, removals, merges and splits, cleanups, clears, scans, tag writes, conversions) reports what it did as whole-number counts, never a yes/no flag or a message alone. Each count is named outcome_thing, where the outcome is one of: added, changed, removed, missing (asked for but not found), unchanged (found already in the asked-for state, so nothing was done), refused (found but declined by a rule, such as a busy file or a lossy-to-lossy conversion) and failed (tried and went wrong), and the thing is a plural noun with one meaning everywhere: songs (library rows), files (audio files on disk), tags (name and value pairs), song_tags (a song carrying a tag), libraries, vectors, playlists. For example removed_song_tags, missing_files, failed_files. Every count an operation can produce is reported, zeros included, so a caller can tell nothing happened from not being told. An operation that starts a background job reports no counts when it starts; the job's result carries them when it ends.

Served by:

- [Orphaned tag cleanup deletes only tag definitions no song uses](curate.md#20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation)
- [A playlist request's plays resolve to songs in request order and report the ones that match none](playlists.md#20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un)
- [Resolving song tokens to track descriptors reports the tokens it could not resolve](playlists.md#20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/components/ml/calibration/test_ml_calibration_state_comp.py`
- `tests/unit/facades/test_genre_sound.py`
- `tests/unit/interfaces/cli/test_cleanup_cli.py`
- `tests/unit/interfaces/v1/test_navidrome_v1_if.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/services/domain/test_library_svc_songs.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/workflows/library/test_cleanup_orphaned_tags_wf.py`

<a id="20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401"></a>

## Every session-facing web route rejects unauthenticated requests with 401

Requirement `20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401`, version 2

All web UI API routes (info, library scan and write, clear-data, mood mix, tag curation, admin restart and the rest of the session-authenticated surface) depend on a valid session and answer 401 when no valid session credential is sent, before touching any service; only the health check, login, enrolment and shell routes are public.

Served by:

- [Tag analytics computes bounded arbitrary-tag co-occurrence matrices](curate.md#20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices)
- [Failed credential attempts are counted per client in a rolling window and refused with 429, with trusted-proxy attribution](api.md#20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at)
- [Web UI sessions are persisted with an expiry and revoked by logout or password reset](api.md#20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa)
- [Analytics must expose collection and mood insights through a stable service/API contract](curate.md#20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv)
- [Metadata browsing exposes bounded read-only entity and relationship navigation](library.md#20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi)
- [Streaming playlist imports produce reviewable, library-scoped M3U playlists](playlists.md#20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis)
- [Song play links are signed per song and expire](library.md#20261221-073410-song-play-links-are-signed-per-song-and-expire)
- [The admin restart endpoint stops the application before re-executing the process](api.md#20261221-073411-the-admin-restart-endpoint-needs-a-web-session-and-stops-the-application)
- [Static playlists are bounded, ordered M3U exports of song tokens with explicit missing-song reporting](playlists.md#20261221-061019-static-vector-result-playlists-are-bounded-ordered-m3u-exports-with-expl)

Proven by:

- `tests/unit/interfaces/test_route_authentication.py`
- `tests/unit/interfaces/web/test_fs_if.py`
- `tests/unit/interfaces/web/test_info_if.py`

<a id="20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou"></a>

## Explore shows the whole library as one zoomable map where songs that sound alike sit close together

Requirement `20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou`, version 2

Explore offers a map of the whole library: every analysed song is a point, and songs that sound alike (by the same backbone the similarity features use) sit near each other. The listener can zoom and pan it, colour it by strongest mood (how it opens), by genre family or by one mood, see which song a point is by pointing at it, open the song, and start a mix from it. It stays smooth with tens of thousands of songs, and it says plainly that distances are approximate, because a flat map cannot keep every distance between songs.

Served by:

- [Map colours follow the genre family list setting and the strongest mood tier a song carries](interface.md#20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-)
- [The library map builds itself, places new songs beside their closest match and rebuilds once enough of the library has changed](explore.md#20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild)
- [The library map layout is a stored cache computed from one backbone's cold vectors by a replaceable algorithm](explore.md#20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co)
- [The Library map screen draws on a canvas and discloses its layers: map, plain explanation, power tools](library.md#20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl)
- [The map's points are served as compact columnar data and hover and click details are resolved against the layout revision](explore.md#20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click)
- [A new map layout replaces the old one in one step](explore.md#20261224-111040-a-new-map-layout-replaces-the-old-one-in-one-step)
- [A settled map is rebuilt at most once an interval](explore.md#20261224-111124-a-settled-map-is-rebuilt-at-most-once-an-interval)

<a id="20261222-231257-external-programs-run-with-argument-lists-never-through-a-shell"></a>

## External programs run with argument lists, never through a shell

Requirement `20261222-231257-external-programs-run-with-argument-lists-never-through-a-shell`, version 1

Nomarr runs external programs (ffmpeg, ffprobe, nvidia-smi, Alembic) by passing an argument list directly, never through a shell, and passes library files as absolute paths after the option that takes them. Why: file names and tags come from outside Nomarr, and none of them may be read as a command or as an option.

Proven by:

- `tests/test_architecture_qc.py`

<a id="20261223-055551-files-nomarr-renames-or-replaces-are-reported-to-lidarr-and-a-lidarr-out"></a>

## Files Nomarr renames or replaces are reported to Lidarr, and a Lidarr outage never holds a conversion

Requirement `20261223-055551-files-nomarr-renames-or-replaces-are-reported-to-lidarr-and-a-lidarr-out`, version 1

When the Lidarr connection is on, every file Nomarr's format conversion renames or replaces under a folder Lidarr manages is reported to Lidarr, so Lidarr rescans it instead of finding files missing under it and searching again. A report that cannot be delivered (Lidarr down, wrong key) is kept and retried; the conversion itself never waits for Lidarr, never fails because of it, and never loses a report across a restart.

Served by:

- [Conversions queue the folders they changed and Lidarr is told to rescan them, retrying while it is away](curate.md#20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-)
- [A song is matched to its Lidarr album by path, through the path map or Lidarr's root folders](curate.md#20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li)
- [A folder changed again while Lidarr is being told stays queued](curate.md#20261224-111040-a-folder-changed-again-while-lidarr-is-being-told-stays-queued)
- [Lidarr is told about each file that removing duplicates deletes](curate.md#20261224-111040-lidarr-is-told-about-each-file-that-removing-duplicates-deletes)
- [Lidarr is told folders by the path it sees them under](curate.md#20261224-111124-lidarr-is-told-folders-by-the-path-it-sees-them-under)

<a id="20261224-111040-index-builds-for-one-sound-model-wait-for-each-other"></a>

## Index builds for one sound model wait for each other

Requirement `20261224-111040-index-builds-for-one-sound-model-wait-for-each-other`, version 1

Two builds of the index of one sound model run one after the other: they do not deadlock, and neither drops the index the other is finishing.

Proven by:

- `tests/characterization/pg_schema/test_hnsw_build_lock_pg.py`
- `tests/characterization/pg_schema/test_vector_index_validity_pg.py`

<a id="20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-"></a>

## Integration endpoints require the API key bearer, while the health check stays public

Requirement `20261221-061019-integration-endpoints-require-the-api-key-bearer-while-the-health-check-`, version 2

Nomarr's external integration endpoints (Navidrome similarity, mood-mix, playlist generation, and system info) require a valid bearer API key or an enrolled plugin credential and return an authentication error when the header is absent or the credential is wrong. The plain health endpoint may stay public for container health checks. The API key may be read and regenerated only through session-authenticated web endpoints.

Served by:

- [The Navidrome page creates plugin enrolment codes and signs out plugins](playlists.md#20261221-011205-the-navidrome-page-creates-plugin-enrolment-codes-and-signs-out-plugins)
- [Navidrome plugin enrolment uses a short-lived single-use code and issues a revocable per-client credential](playlists.md#20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues)
- [The Navidrome mood-mix endpoint requires exactly one of seed or history and a count of 1 to 100](playlists.md#20261221-073412-the-navidrome-mood-mix-endpoint-requires-exactly-one-of-seed-or-history-)
- [The Navidrome playlist endpoint requires positive sizes and a named track per play](playlists.md#20261221-073412-the-navidrome-playlist-endpoint-requires-positive-sizes-and-a-named-trac)

Proven by:

- `tests/unit/interfaces/api/test_auth_helpers.py`
- `tests/unit/interfaces/test_route_authentication.py`
- `tests/unit/interfaces/v1/test_navidrome_mood_mix.py`
- `tests/unit/interfaces/web/test_api_key_if.py`

<a id="20261223-055551-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on"></a>

## Lidarr is an optional connection that is off until the user turns it on

Requirement `20261223-055551-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on`, version 1

Nomarr talks to Lidarr only when the user has turned the connection on in Settings and entered Lidarr's address and API key. With it off Nomarr opens no connection to Lidarr, queues nothing for it, and the UI mentions Lidarr only on the Settings card where it is turned on. The API key is a settings secret: stored sealed, never returned to the UI in clear and never written to a log. Lidarr's own settings (quality profiles, cutoffs, indexers) are never changed by Nomarr.

Served by:

- [Lidarr settings: five keys, a sealed and redacted API key, an address checked before use, and a connection test](curate.md#20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check)
- [With the Lidarr connection off nothing in the UI mentions Lidarr except Settings; with it on, Curate offers Send to Lidarr](curate.md#20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except-)

Proven by:

- `tests/unit/facades/test_lidarr.py`

<a id="20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores"></a>

## Mood tiers are derived from stored raw scores

Requirement `20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores`, version 2

Mood tiers are derived from the raw per-patch output scores stored in the database, so a change to calibration or to a head's thresholds re-decides every affected song without loading models or audio. Raw scores are never replaced by derived values.

Served by:

- [Research mood rankings use stored calibrated patch scores and section-aware coverage](research.md#20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw)
- [Bulk calibration apply is non-blocking and reports progress](analysis.md#20261221-061020-bulk-calibration-apply-is-non-blocking-and-reports-progress)
- [Recalibration updates the database only; writing to audio files is a separate reconcile step](analysis.md#20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa)
- [Calibration freshness is tracked by a global calibration hash and null state is treated as outdated](analysis.md#20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s)
- [A mood publication records whether the song's moods are calibrated, and against which calibration](curate.md#20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-)
- [Mood labels are stored in three inclusive tiers](curate.md#20261221-073410-mood-labels-are-stored-in-three-inclusive-tiers)
- [A head's tier is decided by its own cut-offs and limited by its own stability caps](analysis.md#20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab)
- [A head threshold set with out-of-range, unordered or unknown fields is refused](analysis.md#20261221-073411-a-head-threshold-set-with-out-of-range-unordered-or-unknown-fields-is-re)
- [A label's share of a song (research) is the fraction of audible song it covers, cut by the head's measured mode](library.md#20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-)
- [A song has at most one calibration marker](storage.md#20261221-073411-a-song-has-at-most-one-calibration-marker)
- [A song's patch stream is segmented into sections by a similarity threshold](research.md#20261221-073411-a-song-s-patch-stream-is-segmented-into-sections-by-a-similarity-thresho)
- [Calibration rescales a raw score linearly between p5 and p95](analysis.md#20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95)
- [Setting a head's thresholds sends every song back to calibration and starts an apply](analysis.md#20261221-073411-setting-a-head-s-thresholds-sends-every-song-back-to-calibration-and-sta)
- [Starting histogram generation returns immediately and its status is exposed](analysis.md#20261221-073411-starting-histogram-generation-returns-immediately-and-its-status-is-expo)
- [The histogram API returns one flat item per calibration state](analysis.md#20261221-073411-the-histogram-api-returns-one-flat-item-per-calibration-state-without-st)
- [A song carries at most one side of each opposing mood pair](curate.md#20261222-034755-a-song-carries-at-most-one-side-of-each-opposing-mood-pair)

Proven by:

- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`
- `tests/unit/workflows/calibration/test_write_calibrated_tags_wf.py`

<a id="20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re"></a>

## Navidrome data remains owned by the plugin and crosses Nomarr only as request data

Requirement `20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re`, version 2

Nomarr must not persist Navidrome track identifiers, mappings, or play history in its own database. The Navidrome plugin owns Navidrome-to-song resolution and play data; backend features receive the needed descriptors or play history at the request boundary and may use them transiently, but must not recreate local Navidrome tables, repositories, or synchronization state.

Served by:

- [A personal taste profile is a bounded set of recency-weighted, L2-normalized genre centroids built from the user's played tracks](playlists.md#20261221-061020-a-personal-taste-profile-is-a-bounded-set-of-recency-weighted-l2-normali)
- [History-based mood mixes pick their seed from the user's weighted recent plays](playlists.md#20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent)
- [Personal playlists search every taste cluster and select songs by playlist role](playlists.md#20261221-061020-personal-playlists-search-every-taste-cluster-and-interleave-results-by-)
- [Nomarr's Navidrome API exchanges portable track descriptors with an opaque song locator token](playlists.md#20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa)
- [A play-history request resolves all its descriptors with one title query](playlists.md#20261221-073412-a-play-history-request-resolves-all-its-descriptors-with-one-title-query)
- [A seed descriptor resolves deterministically to one library song](playlists.md#20261221-073412-a-seed-descriptor-resolves-deterministically-to-one-library-song)
- [A playlist request's plays resolve to songs in request order and report the ones that match none](playlists.md#20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un)
- [Navidrome smart-playlist tag names are derived from Nomarr tag keys](playlists.md#20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys)
- [The default personal-playlist backbone names a backbone Nomarr stores](playlists.md#20261221-073412-the-default-personal-playlist-backbone-names-a-backbone-nomarr-stores)
- [The taste profile is absent when no cluster forms](playlists.md#20261221-073412-the-taste-profile-is-absent-when-no-cluster-forms)
- [With no taste profile no personal playlists are generated, and playlists under min_songs are dropped](playlists.md#20261221-073412-with-no-taste-profile-no-personal-playlists-are-generated-and-playlists-)
- [The Navidrome plugin routes for song path and song alchemy exchange portable descriptors](playlists.md#20261223-055551-the-navidrome-plugin-routes-for-song-path-and-song-alchemy-exchange-port)
- [The song path and song alchemy web routes take song locator tokens and require a session](playlists.md#20261223-055551-the-song-path-and-song-alchemy-web-routes-take-song-locator-tokens-and-r)

Proven by:

- `tests/unit/workflows/navidrome/test_find_similar_tracks_wf.py`

<a id="20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r"></a>

## No database operation overloads the database: 1 s per statement, 1 s per row lock

Requirement `20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r`, version 1

Every database operation is split into batches small enough that, on a library the size of production (about 46,000 songs): no single statement runs longer than 1 s; no row lock is held longer than 1 s, with 0.5 s the target; and no query matches more than 4,000 composite keys (such as song and tag pairs) in one list. The batch sizes that keep these limits live in one place, with the measurement behind each. A limit is checked by timing the operation on a production-size copy of the database, never on production.

Served by:

- [A mood replacement batch holds a bounded number of commands for distinct songs and is rejected whole otherwise](curate.md#20261221-073410-a-mood-replacement-batch-holds-at-most-1-000-commands-for-distinct-songs)
- [Song locators are resolved per library in bounded chunks against the unique path index](storage.md#20261221-102010-song-locators-are-resolved-per-library-in-chunks-of-5-000-against-the-un)
- [Hot vectors are promoted to the cold tier in bounded chunks](explore.md#20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks)
- [Removing a library deletes its songs in batches before the library itself](library.md#20261223-194624-removing-a-library-deletes-its-songs-in-batches-before-the-library-itsel)
- [New songs are inserted in bounded transactions](build.md#20261222-023511-new-songs-are-inserted-in-bounded-transactions)

Proven by:

- `tests/characterization/pg_schema/test_library_reset_pg.py`
- `tests/unit/components/library/test_library_song_state_batches.py`

<a id="20261224-111054-no-interface-animation-repeats-forever"></a>

## No interface animation repeats forever

Requirement `20261224-111054-no-interface-animation-repeats-forever`, version 1

An animation in the interface ends by itself, also when it shows progress of unknown length. The turning map on Home is not one of these: it is a picture the user can stop.

Proven by:

- `ui/src/lib/theme.test.ts`

<a id="20261223-055333-a-song-s-mood-share-is-read-from-the-head-s-continuous-per-patch-scores-"></a>

## Nomarr gives each song whole-song mood tiers only; per-song mood shares are not offered until one beats them on playlists

Requirement `20261223-055333-a-song-s-mood-share-is-read-from-the-head-s-continuous-per-patch-scores-`, version 3

A song's moods are its whole-song mood tiers. Nomarr does not store or show per-song mood shares ("this song is 38% happy"). A share reading may be added only after it beats the whole-song mood on playlist outcomes, in every mood it is offered for. If one is ever added, it is computed from a mood head's raw per-patch scores over the song's audible patches, at analysis time, with no threshold, tier cut-off or calibration scale deciding what counts.

<a id="20261223-034941-nomarr-is-free-software-under-agpl-3-0-or-later-so-whoever-runs-it-as-a-"></a>

## Nomarr is free software under AGPL-3.0-or-later, so whoever runs it as a service must share its source

Requirement `20261223-034941-nomarr-is-free-software-under-agpl-3-0-or-later-so-whoever-runs-it-as-a-`, version 1

Nomarr's own code is licensed AGPL-3.0-or-later: LICENSE holds the GNU AGPL v3 text and pyproject.toml declares AGPL-3.0-or-later. The choice is the anti-corporate stance in FOSS form: anyone running Nomarr, changed or not, as a network service must give its users the complete source. A non-commercial clause is not used, because the image includes AGPL and GPL parts (Essentia, mutagen, FFTW, FFmpeg) that forbid further restrictions. The Essentia models keep their own CC BY-NC-SA 4.0 licence, so commercial use of the models needs a licence from the MTG. NOTICE lists every third-party licence in the image.

Proven by:

- `tests/unit/test_project_license.py`

<a id="20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured"></a>

## Nomarr only contacts fixed known hosts or the hosts the admin configured

Requirement `20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured`, version 1

Every outbound request Nomarr makes goes to a fixed, known host for its source, or to a host the admin configured. Nothing a user submits (a playlist link, a tag value, a genre name) chooses the host a request goes to; a redirect is followed only to a host the source allows.

Served by:

- [Subsonic requests carry the standard parameters and a salted MD5 token](playlists.md#20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token)
- [A Deezer short link is resolved only through Deezer hosts](playlists.md#20261222-014954-a-deezer-short-link-is-resolved-only-through-deezer-hosts)
- [Spotify playlists are read only through the Spotify Web API](playlists.md#20261222-014954-spotify-playlists-are-read-only-through-the-spotify-web-api)

Proven by:

- `tests/unit/components/navidrome/test_subsonic_client_comp.py`
- `tests/unit/components/playlist_import/test_deezer_fetcher_comp.py`
- `tests/unit/components/playlist_import/test_deezer_fetcher_hosts.py`
- `tests/unit/components/tagging/test_genre_wiki_comp.py`

<a id="20261221-061056-nomarr-preserves-enforced-dependency-layer-boundaries"></a>

## Nomarr preserves enforced dependency-layer boundaries

Requirement `20261221-061056-nomarr-preserves-enforced-dependency-layer-boundaries`, version 3

Nomarr preserves its dependency-layer boundaries, which flow downward from interfaces to facades to services to workflows to components to persistence and helpers: facades must not import interfaces; services must not import facades or interfaces; workflows must not import facades, services or interfaces; components must not import workflows, facades, services or interfaces; persistence may import only helpers; helpers must not import any other Nomarr package; interfaces call facades and services and must not import workflows, components or persistence; and only the persistence package may use its storage internals (database, sql, models and mappers modules). Violations remain detectable by the repository's import-linter contracts.

Proven by:

- `tests/test_architecture_qc.py`

<a id="20261222-063127-nomarr-ships-only-code-that-something-runs-checked-by-vulture-in-ci"></a>

## Nomarr ships only code that something runs, checked by vulture in CI

Requirement `20261222-063127-nomarr-ships-only-code-that-something-runs-checked-by-vulture-in-ci`, version 1

Every definition in nomarr/ is reached by the application, its scripts or its migrations. Vulture runs as a CI check with the settings in pyproject.toml and must report nothing. Names only a framework reaches (route decorators, serialised fields, library callbacks) are covered by patterns, or listed in vulture_allowlist.py with one line saying who uses them.

Proven by:

- `tests/test_architecture_qc.py`

<a id="20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record"></a>

## Only a scan that proves a file absent removes its library record

Requirement `20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record`, version 1

Every other operation keeps the record when a file is missing or the result is inconclusive.

Served by:

- [A scan removes songs whose files are no longer on disk, only within the scanned library](storage.md#20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s)
- [Library move detection uses stored audio fingerprints and never deletes source files](library.md#20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-)
- [Library scanning supports cached quick and full scans per library and preserves tagged files on moves](library.md#20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr)
- [A discovered file whose stored row cannot be rebased in place is added as a new file, never dropped](library.md#20261221-073410-a-discovered-file-whose-stored-row-cannot-be-rebased-in-place-is-added-a)
- [A folder scan refreshes an existing song when its modification time or file size differs from the stored values](library.md#20261221-073410-a-folder-scan-refreshes-an-existing-song-when-its-modification-time-or-f)
- [A per-file stat failure that is not mount-level is isolated to that file](library.md#20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file)
- [A scan retries a failed folder read once](library.md#20261221-073410-a-scan-retries-a-failed-folder-read-once)
- [A scan skips a directory named like audio and counts any other non-regular audio-named entry as a failed file](library.md#20261221-073410-a-scan-skips-a-directory-named-like-audio-and-counts-any-other-non-regul)
- [Filesystem failures map to a client-safe status per kind with a generic body](api.md#20261221-073411-filesystem-failures-map-to-a-client-safe-status-per-kind-with-a-generic-)
- [An OSError is classified by errno alone](library.md#20261222-023510-an-oserror-is-classified-by-errno-alone)
- [Filesystem outcomes use one typed vocabulary](library.md#20261222-034800-filesystem-outcomes-use-one-typed-vocabulary)
- [A folder that lists empty is not proof that its songs are gone](library.md#20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone)

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/components/library/test_reconcile_paths_comp.py`
- `tests/unit/workflows/library/test_reconcile_paths_wf.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261221-061056-persistence-binds-values-as-sql-parameters-and-does-not-interpolate-call"></a>

## Persistence binds values as SQL parameters and does not interpolate caller-controlled SQL

Requirement `20261221-061056-persistence-binds-values-as-sql-parameters-and-does-not-interpolate-call`, version 2

The database layer builds its queries with parameter binding, so caller-supplied values (including list membership values, filters and limits) are bound as SQL parameters, and caller-controlled operators or values are never interpolated as unrestricted SQL. Any value that has to be written into a SQL statement text (such as a search-width setting) is first coerced to an integer.

Served by:

- [Tag comparison operators are evaluated in application code over a fixed set](curate.md#20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-)

<a id="20261221-101950-playing-a-song-never-changes-the-library-audio"></a>

## Playing a song never changes the library audio

Requirement `20261221-101950-playing-a-song-never-changes-the-library-audio`, version 1

Playback never modifies, replaces or removes a library audio file; anything the browser needs in another form is served from a separate copy.

Served by:

- [Browser playback transcodes ALAC to a cached AAC copy](library.md#20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio)

<a id="20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to"></a>

## PostgreSQL with pgvector is the only database Nomarr persists to

Requirement `20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to`, version 1

Nomarr stores its state in PostgreSQL, using pgvector for embeddings. There are no other databases, adapters, or dual-read/dual-write compatibility layers; files on disk hold only caches that can be rebuilt from the database.

Served by:

- [Cold-only, deterministic PostgreSQL vector retrieval](explore.md#20261221-061057-cold-only-deterministic-postgresql-vector-retrieval)
- [Vector deletion is a domain operation covering all registered vector namespaces](explore.md#20261221-061057-vector-deletion-is-a-domain-operation-covering-all-registered-vector-nam)
- [A worker accepts only a PostgreSQL URL with a database name](workers.md#20261221-073411-a-worker-accepts-only-a-postgresql-url-with-a-database-name)
- [Application startup exits with a critical message when PG_DATABASE_URL is missing or empty](workers.md#20261221-073411-application-startup-exits-with-a-critical-message-when-pg-database-url-i)
- [Idle vector promotion runs one promotion per backbone at a time under a distributed lock](explore.md#20261221-073411-idle-vector-promotion-runs-one-promotion-per-backbone-at-a-time-under-a-)
- [The CLI reaches the database through PG_DATABASE_URL, then the secret file, then a default](workers.md#20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil)
- [A similarity match names its song and backbone and scores by cosine similarity](explore.md#20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1)
- [Vector matches below min_score are dropped after the limit and the rest return highest first](explore.md#20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-)
- [Vector statistics report hot and cold embedding counts per backbone](explore.md#20261221-073412-vector-statistics-report-hot-and-cold-embedding-counts-per-backbone)
- [Hot vectors are promoted to the cold tier in bounded chunks](explore.md#20261222-023509-hot-vectors-are-promoted-to-the-cold-tier-in-bounded-chunks)

<a id="20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-"></a>

## Removing or clearing library data leaves nothing built from the removed songs

Requirement `20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-`, version 2

Removing a library and adding it back, or clearing library data, never leaves Nomarr producing incorrect information: nothing computed from the removed songs (indexes, calibration, remembered verdicts or job results) is served afterwards. Research votes and the genres kept in Curate are not derived data and are kept. Season marks, duplicates kept and re-acquire flags belong to the songs and go with them.

Served by:

- [A scan removes songs whose files are no longer on disk, only within the scanned library](storage.md#20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s)
- [Clearing library data stops all library work first and never reports success for a failed clear](library.md#20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r)
- [Deleting a library first stops its watcher and quiesces its tasks, and is refused if a task does not stop](library.md#20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is)
- [The library data reset clears derived library data and calibration, and keeps configuration](library.md#20261221-073410-the-library-data-reset-is-all-or-nothing)
- [Clearing all calibration data resets every song to not-calibrated](analysis.md#20261221-073411-clearing-all-calibration-data-resets-every-song-to-not-calibrated)
- [Pruning orphaned songs deletes songs without an owning library and returns the count](library.md#20261221-073411-pruning-orphaned-songs-deletes-songs-without-an-owning-library-and-retur)

Proven by:

- `tests/unit/facades/test_library_clear.py`
- `tests/unit/services/test_stopping_jobs.py`
- `tests/unit/services/test_text_search_unreadable.py`

<a id="20261221-145533-research-data-and-library-data-are-cleared-separately"></a>

## Research data and library data are cleared separately

Requirement `20261221-145533-research-data-and-library-data-are-cleared-separately`, version 1

Research votes and library data have different roles: clearing library data keeps research votes and Curate's kept results, and research has its own clear that deletes research data and nothing else.

Served by:

- [The library data reset clears derived library data and calibration, and keeps configuration](library.md#20261221-073410-the-library-data-reset-is-all-or-nothing)
- [Clearing research deletes every experiment, its votes and its history, and nothing else](research.md#20261221-145533-clearing-research-deletes-every-experiment-its-votes-and-its-history-and)

<a id="20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi"></a>

## Settings secrets Nomarr must use are stored encrypted, with the key outside the database

Requirement `20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi`, version 1

A secret Nomarr has to send to another service (the Navidrome password, the Spotify client secret) is stored only encrypted, under a key kept outside the database that Nomarr makes itself on first start. A stored value that does not decrypt is dropped and the admin sets it again; it is never used as if it were plaintext. Why: these secrets cannot be stored as verifiers, because Nomarr must present them, and a database dump or backup must still not hand them over.

Served by:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)
- [Settings secrets are sealed with AES-256-GCM bound to the setting's name](api.md#20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name)
- [Lidarr settings: five keys, a sealed and redacted API key, an address checked before use, and a connection test](curate.md#20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check)

Proven by:

- `tests/unit/facades/test_lidarr.py`
- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261222-231257-sign-in-secrets-are-stored-only-as-verifiers"></a>

## Sign-in secrets are stored only as verifiers

Requirement `20261222-231257-sign-in-secrets-are-stored-only-as-verifiers`, version 2

Nomarr stores the admin password as a bcrypt hash, and the integration API key, web session tokens, Navidrome plugin credentials and enrolment codes as SHA-384 digests, in the database and in memory, never the secret itself. A presented secret is checked by hashing it and comparing digests in constant time. The API key is shown once, when it is made, and can only be replaced, never read back. Why: a database dump, backup or log of rows must not let anyone sign in. (The Navidrome password and the Spotify secret must be sent to those services, so they are stored encrypted instead.)

Serves:

- [Cryptography in Nomarr follows NSA's CNSA 2.0 suite](requirements.md#20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite)
- [Settings secrets Nomarr must use are stored encrypted, with the key outside the database](requirements.md#20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi)

Served by:

- [A password is at most 72 bytes, and a longer one is refused with a message that says so](build.md#20261223-194624-a-password-is-at-most-72-bytes-and-a-longer-one-is-refused-with-a-messag)

Proven by:

- `tests/unit/interfaces/web/test_api_key_if.py`
- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261222-030520-slow-work-never-holds-a-database-transaction-open"></a>

## Slow work never holds a database transaction open

Requirement `20261222-030520-slow-work-never-holds-a-database-transaction-open`, version 1

Work that can take longer than a database round trip (audio decoding, fingerprinting, model loading and inference, reading or writing audio files, folder walks, format conversion, network calls, index builds, retry waits) runs with no open transaction and no row lock on the session doing it. The database work around it happens in short transactions that commit or roll back before the slow step starts, so other sessions never queue behind a file, a model or a remote host, and no connection sits idle in a transaction.

Served by:

- [Format conversion follows a probe-verified, loss-aware policy and preserves library safety](curate.md#20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv)
- [A per-file tag write reads the scan state without taking a lock](build.md#20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock)
- [Conversions queue the folders they changed and Lidarr is told to rescan them, retrying while it is away](curate.md#20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-)

<a id="20261223-055551-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s"></a>

## Song path and song alchemy build playlists by moving through the sound space, interactively

Requirement `20261223-055551-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s`, version 1

A user can ask for a playlist that walks smoothly from a start song to an end song (song path), or for a mix steered toward songs to add and away from songs to subtract, each with a weight (song alchemy). Both are computed from the stored per-song embeddings of one chosen backbone, answer a request on a library of tens of thousands of songs in well under a second, and produce an ordinary playlist the user can save the same way as other generated playlists.

Served by:

- [A path or alchemy request on a 46,000-song library answers in under a second](playlists.md#20261223-055921-a-path-or-alchemy-request-on-a-46-000-song-library-answers-in-under-a-se)
- [A song path interpolates between the two songs' embeddings and evens out the step lengths](explore.md#20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-)
- [A song path or alchemy mix is refused when its songs, backbone or length cannot be used](playlists.md#20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-)
- [Make a mix starts from a song, a mood, song to song, or a blend, on one form in three depths](playlists.md#20261223-055921-the-playlists-area-offers-song-path-and-song-alchemy-in-three-depths)
- [A song that is analysed but not yet indexed can start a path or a mix](explore.md#20261224-111040-a-song-that-is-analysed-but-not-yet-indexed-can-start-a-path-or-a-mix)

<a id="20261224-111040-stopped-analysis-workers-stay-stopped"></a>

## Stopped analysis workers stay stopped

Requirement `20261224-111040-stopped-analysis-workers-stay-stopped`, version 1

Analysis workers that were stopped are started again neither by the regular check nor by a new worker limit.

Proven by:

- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`

<a id="20261221-101950-storage-identifiers-never-leave-persistence"></a>

## Storage identifiers never leave persistence

Requirement `20261221-101950-storage-identifiers-never-leave-persistence`, version 1

Generated database identifiers (row ids, primary and foreign keys, edge ids, storage-key encodings) and raw rows stay inside the persistence layer. Everything above it, and every API response, export, token and handle, identifies a library by its unique name or its UUID, a song by its library UUID plus normalized path, a tag by namespace, name and value, and a scan by its library. A storage identifier is never used as fallback addressing.

Served by:

- [Saving a song's inference result replaces it whole and touches only that backbone's vectors](analysis.md#20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an)
- [Every library has a unique, unchanging UUID that song tokens are built from](library.md#20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-)
- [ML persistence uses canonical output and embedding stream intents](analysis.md#20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents)
- [Nomarr's Navidrome API exchanges portable track descriptors with an opaque song locator token](playlists.md#20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa)
- [A tag is addressed by a token of its namespace, name and value](curate.md#20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-)
- [A song is addressed by a token of its library UUID and path](library.md#20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas)
- [Library names travel in URLs as percent-encoded UTF-8 and round-trip exactly](api.md#20261221-073410-library-names-travel-in-urls-as-percent-encoded-utf-8-and-round-trip-exa)
- [A seed descriptor resolves deterministically to one library song](playlists.md#20261221-073412-a-seed-descriptor-resolves-deterministically-to-one-library-song)
- [A similarity match names its song and backbone and scores by cosine similarity](explore.md#20261221-073412-a-vector-match-s-score-is-cosine-similarity-clamped-to-1-1)
- [A playlist request's plays resolve to songs in request order and report the ones that match none](playlists.md#20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un)
- [Resolving song tokens to track descriptors reports the tokens it could not resolve](playlists.md#20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-)
- [Smart-playlist preview shows how many songs match and a few to play](playlists.md#20261221-073412-smart-playlist-preview-counts-every-match-and-returns-playable-sample-tr)

<a id="20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa"></a>

## Tag writeback SHALL be explicit, observable, and separate from tag computation

Requirement `20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa`, version 1

Nomarr SHALL model file tag writeback as a distinct pipeline stage after tag computation and calibration. Libraries SHALL expose a configurable write mode and auto-write policy; automatic writeback SHALL occur only when both policy and mode permit it. Manual/background write operations SHALL return a task identifier or completion result, expose progress and pending counts through the pipeline status contract, and update file states so pending, written, and current/stale conditions remain queryable. Tag curation SHALL protect Nomarr-managed tags from unsupported direct edits while permitting the documented curation workflow.

Served by:

- [Nomarr writes namespaced tags in the native format of each audio container](curate.md#20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain)
- [Library automation settings have explicit watch and file-write modes](library.md#20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes)
- [Library tag files are projections reconciled from database truth by an explicit write mode](curate.md#20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e)
- [Tag-write reconciliation uses bounded retries and reports partial completion](library.md#20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple)
- [Recalibration updates the database only; writing to audio files is a separate reconcile step](analysis.md#20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa)
- [Song tag activity timestamps support recent-tag status and velocity queries](library.md#20261221-061057-song-tag-activity-timestamps-support-recent-tag-status-and-velocity-quer)
- [Curation queues the affected songs for file rewrite before relinking tag edges](curate.md#20261221-073410-affected-songs-are-queued-for-file-rewrite-before-tag-edges-move)
- [Changing a library's auto-write setting reacts only to a real change](curate.md#20261221-073410-changing-a-library-s-auto-write-setting-reacts-only-to-a-real-change)
- [Cleaning Nomarr-namespace tags removes only tags Nomarr did not generate and queues a rewrite](curate.md#20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate)
- [The calibration reconciliation report lists libraries with a writable mode and outdated files](analysis.md#20261221-073411-the-calibration-reconciliation-report-lists-libraries-with-a-writable-mo)
- [A song's ISRC is read from every container into one canonical isrc tag](curate.md#20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag)
- [Curated standard tags are written back into the file's own fields](curate.md#20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change)
- [Files changed by another app count as waiting until written and the curation pending count reports them](curate.md#20261221-073412-files-changed-by-another-app-count-as-waiting-until-written-and-the-cura)
- [Manual tag writes take an explicit overwrite decision of none, files or database in the JSON body only](curate.md#20261221-073412-manual-tag-writes-take-an-explicit-overwrite-decision-of-none-files-or-d)
- [With a different fingerprint the song is replaced by a re-import](curate.md#20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import)
- [When another app changed only a file's tags, the external-change setting decides what happens](curate.md#20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-)
- [Work status gives each library one pipeline state](library.md#20261221-073412-work-status-gives-each-library-one-pipeline-state)
- [Work status is busy when any library has stage work in progress or pending](library.md#20261221-073412-work-status-is-busy-when-any-library-has-stage-work-in-progress-or-pendi)
- [Work status velocity is files per minute over the recent-tag window](library.md#20261221-073412-work-status-velocity-is-files-per-minute-over-the-recent-tag-window)
- [A tag-reconciliation batch writes a fixed number of files at once](analysis.md#20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once)
- [Changing a library's file-write mode is refused during a tag write, otherwise atomic and counted](library.md#20261222-023510-changing-a-library-s-file-write-mode-is-refused-during-a-tag-write-other)
- [A file another app changed keeps that app's edits unless the request's overwrite decision chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)
- [Nomarr's file tags use short names that other music apps can show and filter on](curate.md#20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi)
- [Hydration reads nothing from a file's Nomarr namespace, and keeps the tags Nomarr's owners wrote](curate.md#20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-)
- [A song edited while its file is being written is written again](library.md#20261224-111039-a-song-edited-while-its-file-is-being-written-is-written-again)
- [Changing a library's write mode asks first](interface.md#20261224-111040-changing-a-library-s-write-mode-asks-first)
- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [A curation edit queues every affected song's file for rewrite before the tag change lands](curate.md#20261222-034755-a-curation-edit-queues-every-affected-song-s-file-for-rewrite-before-the)
- [Choosing whose tags win names the winner and asks before files are written over](build.md#20261223-194624-choosing-whose-tags-win-names-the-winner-and-asks-before-files-are-writt)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/components/library/test_reconciliation_comp.py`
- `tests/unit/components/library/test_work_status_comp.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/interfaces/web/test_ml_if.py`
- `tests/unit/interfaces/web/test_pipeline_endpoint.py`
- `tests/unit/services/domain/test_library_svc_query.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/services/infrastructure/test_background_task_svc.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261224-111040-tagging-goes-on-when-the-gpu-has-no-room-for-the-vibe-model"></a>

## Tagging goes on when the GPU has no room for the vibe model

Requirement `20261224-111040-tagging-goes-on-when-the-gpu-has-no-room-for-the-vibe-model`, version 1

When the GPU has no room for the vibe model, it stays unloaded and tagging goes on as before.

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_vibe.py`

<a id="20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable"></a>

## Tags in the nom namespace belong to Nomarr and are not user-editable

Requirement `20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable`, version 1

Tags whose name starts with nom: are written only by Nomarr: its tagging, calibration and maintenance operations, and hydration from the file's own nom: tags. Tag curation (rename, merge, split, add, remove) rejects them (ADR-009).

Served by:

- [Adding a tag value to chosen songs keeps existing values](curate.md#20261221-073411-adding-a-tag-value-to-chosen-songs-keeps-existing-values-and-changes-onl)
- [Cleaning Nomarr-namespace tags removes only tags Nomarr did not generate and queues a rewrite](curate.md#20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate)
- [Curation edits the service refuses are answered 400 with the service's reason](curate.md#20261221-073411-curation-edits-the-service-refuses-are-answered-400-with-the-service-s-r)
- [Removing a tag value from chosen songs keeps the other values](curate.md#20261221-073411-removing-a-tag-value-from-chosen-songs-keeps-the-other-values-and-rewrit)
- [Each tag value is projected with its type and a Nomarr flag](curate.md#20261221-073412-each-tag-value-is-projected-with-its-type-and-a-nomarr-flag)
- [Reading, removing or writing Nomarr tags on an unusable file is refused](curate.md#20261221-073412-reading-removing-or-writing-nomarr-tags-on-an-unusable-file-is-refused)
- [A tag is Nomarr's by its nom namespace in every file format](curate.md#20261222-034800-a-tag-is-nomarr-s-by-its-nom-namespace-in-every-file-format)

Proven by:

- `tests/unit/components/tagging/test_tagging_reader_comp.py`

<a id="20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials"></a>

## Telemetry and logs stay low-volume and free of credentials

Requirement `20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials`, version 1

Traces and log lines never carry credentials such as a play link's signature, routine polling and worker noise are not traced, and an idle system writes no progress logs.

Served by:

- [An outdated or damaged index cache is rebuilt; only a damaged one is logged as a fault](explore.md#20261221-012441-an-outdated-or-damaged-index-cache-is-rebuilt-only-a-damaged-one-is-logg)
- [A trace starts at an HTTP request and SQL outside any request is dropped](build.md#20261221-073412-a-trace-starts-at-an-http-request-and-sql-outside-any-request-is-dropped)
- [Health polls and static assets are not traced while API calls are](workers.md#20261221-073412-health-polls-and-static-assets-are-not-traced-while-api-calls-are)
- [Tracing starts only when an OTLP endpoint is configured and OTEL is not disabled](api.md#20261221-073412-tracing-starts-only-when-an-otlp-endpoint-is-configured-and-otel-is-not-)
- [Busy workers log one INFO progress line per minute](workers.md#20261221-102010-busy-workers-log-one-info-progress-line-per-minute)

Proven by:

- `tests/unit/helpers/test_telemetry.py`

<a id="20261224-111040-text-and-control-edges-in-the-ui-meet-wcag-contrast"></a>

## Text and control edges in the UI meet WCAG contrast

Requirement `20261224-111040-text-and-control-edges-in-the-ui-meet-wcag-contrast`, version 1

In every theme, text has a contrast of at least 4.5:1 against each background it is used on, and the edges of controls at least 3:1.

Proven by:

- `ui/src/lib/theme.test.ts`

<a id="20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i"></a>

## The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI

Requirement `20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i`, version 4

Every analysed song can have a vibe vector made by the model currently shipped. New songs get it during normal analysis, always. Songs analysed before, or by an older model, get it from a background backfill that the application starts on its own whenever it finds songs without a current vector, also after a restart, until a person stops it. Song analysis comes first: the backfill gives up the GPU while songs are being analysed. It is a step of the pipeline on Home, so everyone sees it, and it reports progress and retries by the shared retry policy instead of in a tight loop. A failure of the vibe model never fails a song's analysis.

Served by:

- [A background task makes the vibe vector of every song that lacks a current one](explore.md#20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c)
- [Every newly analysed song gets a vibe vector in its analysis, and a vibe failure never fails the analysis](explore.md#20261223-060106-every-newly-analysed-song-gets-a-vibe-vector-in-its-analysis-and-a-vibe-)
- [Installing the vibe model does not change the model suite hash](explore.md#20261223-060106-installing-the-vibe-model-does-not-change-the-model-suite-hash)
- [Vibe vectors are moved to the cold tier and indexed like every other backbone's](explore.md#20261223-060106-vibe-vectors-are-moved-to-the-cold-tier-and-indexed-like-every-other-bac)
- [A fault of the model or the database fails the vibe run, not song after song](explore.md#20261224-111040-a-fault-of-the-model-or-the-database-fails-the-vibe-run-not-song-after-s)
- [A finished vibe run moves what it made into search](explore.md#20261224-111040-a-finished-vibe-run-moves-what-it-made-into-search)
- [A vibe backfill process whose application has died ends by itself](explore.md#20261224-111040-a-vibe-backfill-process-whose-application-has-died-ends-by-itself)
- [No vibe run starts while its stored mode cannot be asked for](explore.md#20261224-111040-no-vibe-run-starts-while-its-stored-mode-cannot-be-asked-for)
- [Startup releases the GPU memory promise of a crashed vibe backfill](explore.md#20261224-111040-startup-releases-the-gpu-memory-promise-of-a-crashed-vibe-backfill)
- [The vibe backfill ends with Nomarr](explore.md#20261224-111040-the-vibe-backfill-ends-with-nomarr)
- [The vibe run and an analysis worker can store the same song's vector at once](analysis.md#20261224-111040-the-vibe-run-and-an-analysis-worker-can-store-the-same-song-s-vector-at-)
- [A vibe backfill process that dies is reported and retried](explore.md#20261224-111124-a-vibe-backfill-process-that-dies-is-reported-and-retried)
- [Songs behind an unavailable library folder make the run fail, not the songs](explore.md#20261224-111124-songs-behind-an-unavailable-library-folder-make-the-run-fail-not-the-son)
- [The mode of the vibe backfill outlives a restart](explore.md#20261224-111124-the-mode-of-the-vibe-backfill-outlives-a-restart)
- [The vibe backfill gives up its GPU memory promise only after its process has ended](explore.md#20261224-111124-the-vibe-backfill-gives-up-its-gpu-memory-promise-only-after-its-process)
- [The vibe backfill has two stored modes, on and stopped](explore.md#20261224-111124-the-vibe-backfill-has-two-stored-modes-on-and-stopped)
- [The vibe backfill is the Prepare search step on Home](explore.md#20261224-111124-the-vibe-backfill-is-the-prepare-search-step-on-home)
- [The vibe backfill leaves an unreadable song alone for a day](explore.md#20261224-111124-the-vibe-backfill-leaves-an-unreadable-song-alone-for-a-day)
- [The vibe backfill leaves the GPU to analysis](explore.md#20261224-111124-the-vibe-backfill-leaves-the-gpu-to-analysis)
- [The vibe backfill reports progress and stops within seconds](explore.md#20261224-111124-the-vibe-backfill-reports-progress-and-stops-within-seconds)
- [The vibe backfill runs in one process of its own at the lowest priority](explore.md#20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority)
- [Writing a vibe vector touches nothing else of the song](explore.md#20261224-111124-writing-a-vibe-vector-touches-nothing-else-of-the-song)
- [Each vibe vector is stored on its own](explore.md#20261224-111124-each-vibe-vector-is-stored-on-its-own)

<a id="20261222-231257-the-browser-plays-songs-through-short-lived-signed-links-not-the-session"></a>

## The browser plays songs through short-lived signed links, not the session

Requirement `20261222-231257-the-browser-plays-songs-through-short-lived-signed-links-not-the-session`, version 2

The web UI streams a song only through a link it asks for with its session; the link is signed by the server for that one song, expires within hours, and stops working when Nomarr restarts. Why: an <audio> element cannot send the session header, and a play link must not become a lasting credential or work for any other song.

Served by:

- [Song play links are signed per song and expire](library.md#20261221-073410-song-play-links-are-signed-per-song-and-expire)

<a id="20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value"></a>

## The configuration in effect is the last durably stored value

Requirement `20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value`, version 2

The configuration value in effect is the last durably stored one: a change takes effect only after it is stored, a failed store leaves the live value unchanged, and values changed through the web survive restarts. Nomarr reads its configuration from the database at startup; if the database cannot be reached, Nomarr refuses to start instead of running on file or environment values.

Served by:

- [File and environment values fill stored settings on the first start only](api.md#20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261223-055500-the-dates-of-each-season-are-settings-the-user-can-change"></a>

## The dates of each season are settings the user can change

Requirement `20261223-055500-the-dates-of-each-season-are-settings-the-user-can-change`, version 1

Each season has a start and an end date (month and day, the end may fall in the next year) with a default in code. The user can change them in Settings; a value that cannot be read is refused with the reason and the defaults stay in force. Nomarr reports each season's dates and whether it is in season today, so a client builds a season's mix only in its window.

Served by:

- [Season dates are one setting of season, start and end per season; a date may move with Easter, an end before the start runs over New Year, and an unreadable value falls back to the defaults](playlists.md#20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b)
- [The Navidrome API takes seasonal_songs (exclude by default, or include) on similar-track, mood-mix and playlist/generate, and a season for seasonal playlists](playlists.md#20261223-055921-the-navidrome-api-takes-seasonal-songs-exclude-by-default-or-include-on-)

<a id="20261222-235345-the-image-runs-nomarr-unprivileged-unable-to-change-its-own-code-or-gain"></a>

## The image runs Nomarr unprivileged, unable to change its own code or gain privileges

Requirement `20261222-235345-the-image-runs-nomarr-unprivileged-unable-to-change-its-own-code-or-gain`, version 2

The Nomarr image runs as an unprivileged user that owns only its config directory (settings file, caches, secret key) and its log directory; the code, models and web UI belong to root and are read-only to it. No file in the image keeps a setuid or setgid bit, and nothing runs as root at runtime (no cron or other root daemon); scheduled upkeep runs inside Nomarr. Why: Nomarr is reachable from the internet, so a compromised process must not be able to rewrite Nomarr, persist inside the container or become root.

<a id="20261224-111040-the-lock-of-a-dead-worker-is-cleared-once-it-expires"></a>

## The lock of a dead worker is cleared once it expires

Requirement `20261224-111040-the-lock-of-a-dead-worker-is-cleared-once-it-expires`, version 1

A lock that a dead worker left behind is removed once it has expired; a live lock never is.

Proven by:

- `tests/unit/components/platform/test_locks_comp.py`

<a id="20261223-050832-the-mood-heads-stay-on-musicnn-unless-a-pre-registered-held-out-test-on-"></a>

## The mood heads stay on musicnn unless a pre-registered held-out test on labelled playlists says otherwise

Requirement `20261223-050832-the-mood-heads-stay-on-musicnn-unless-a-pre-registered-held-out-test-on-`, version 1

Nomarr's mood heads (happy, sad, aggressive, relaxed, party, danceable) run on the musicnn backbone. A switch of backbone needs a pre-registered held-out test on independently labelled songs (Deezer mood playlists or better) with a paired bootstrap per mood, decided by the rule written before the run; a single accuracy figure, a vendor's reported accuracy or a library-wide agreement number is not grounds to switch. The 2026-12-23 test (7,006 labelled songs, 5-fold out-of-fold ROC-AUC, 10,000 paired resamples, seed 20261223; switch only if effnet wins >=3 moods and musicnn wins none) gave effnet 0 wins, musicnn 2 (sad -0.012, danceable -0.047), 4 ties.

<a id="20261224-111054-the-open-tab-is-in-the-address"></a>

## The open tab is in the address

Requirement `20261224-111054-the-open-tab-is-in-the-address`, version 1

The tab shown on a page is part of its address, so that other pages can link to it.

Proven by:

- `ui/src/ui/Tabs.test.tsx`

<a id="20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n"></a>

## The PostgreSQL schema is defined only by its Alembic migrations

Requirement `20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n`, version 2

Every PostgreSQL schema change is an Alembic migration in version control, applied by Alembic at startup. An invalid or incompatible schema stops startup with a visible error. A model change is never a substitute for a migration.

Served by:

- [A stored tag is an identity of namespace, name and value with no per-song fields](storage.md#20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song)

Proven by:

- `tests/unit/persistence/migrations/test_current_schema_baseline.py`

<a id="20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc"></a>

## The production image holds only what runs and is built from pinned sources

Requirement `20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc`, version 1

Nomarr ships as a production image built from pinned, locked sources that holds only what Nomarr needs to run: no tests, no development dependencies, no build tooling. The test suite runs in that same image plus test-only additions, never in a different build.

Served by:

- [The vibe model's audio graph is rewritten for the GPU at image build, and must give the same vectors](explore.md#20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and)
- [The production ML base image builds a minimal Essentia from pinned source and keeps build tooling out of the final image](analysis.md#20261221-061056-the-production-ml-base-image-builds-a-minimal-essentia-from-pinned-sourc)
- [UI code is formatted by Prettier and linted by ESLint, both dev-only](build.md#20261222-023510-ui-code-is-formatted-by-prettier-and-linted-by-eslint-both-dev-only)

<a id="20261224-111040-the-restart-button-restarts-nomarr-even-when-stopping-fails"></a>

## The restart button restarts Nomarr even when stopping fails

Requirement `20261224-111040-the-restart-button-restarts-nomarr-even-when-stopping-fails`, version 1

A restart asked for by an admin replaces the process even when stopping the application raises an error.

Proven by:

- `tests/unit/interfaces/web/test_admin_if.py`

<a id="20261224-111040-the-ui-holds-still-for-people-who-ask-for-less-motion"></a>

## The UI holds still for people who ask for less motion

Requirement `20261224-111040-the-ui-holds-still-for-people-who-ask-for-less-motion`, version 1

The durations of all interface animations come from shared values, which shrink to almost nothing when the system asks for reduced motion.

Proven by:

- `ui/src/lib/theme.test.ts`

<a id="20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa"></a>

## Unauthenticated credential endpoints throttle a client after repeated failures

Requirement `20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa`, version 2

Every endpoint that accepts a credential without a session (the web login and Navidrome plugin enrolment) refuses a client for a while after repeated failures, counting each client by its real address: forwarded addresses are believed only from proxies the admin configured, and the memory used for counting is bounded. Why: the admin password and enrolment codes are guessable secrets reachable without a session, and Nomarr may sit behind a reverse proxy where every request arrives from the proxy's address.

Served by:

- [Failed credential attempts are counted per client in a rolling window and refused with 429, with trusted-proxy attribution](api.md#20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at)
- [One IPv6 /64 network counts as one client for sign-in throttling](api.md#20261224-111124-one-ipv6-64-network-counts-as-one-client-for-sign-in-throttling)

Proven by:

- `tests/unit/helpers/test_request_throttle.py`

<a id="20261224-111040-vibe-vectors-of-another-model-version-are-removed"></a>

## Vibe vectors of another model version are removed

Requirement `20261224-111040-vibe-vectors-of-another-model-version-are-removed`, version 1

Vibe vectors made by another version of the model are removed, and the vectors of other models are left alone.

Proven by:

- `tests/characterization/pg_schema/test_vibe_vectors_pg.py`

<a id="20261221-011205-web-pages-answer-in-under-a-second-when-warm"></a>

## Web pages answer in under a second when warm

Requirement `20261221-011205-web-pages-answer-in-under-a-second-when-warm`, version 2

Every request a web page makes to show itself answers in under one second when warm on the production library (about 46,000 songs), where possible. A page that cannot meet the target is reported with its measured time instead of silently missing it.

Served by:

- [Curate answers from its last reading and checks each page against the tags as they are now](curate.md#20261221-042037-curate-answers-from-its-last-reading-and-checks-each-page-against-the-ta)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded"></a>

## Work over a library or a result page is set-based and bounded

Requirement `20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded`, version 2

Work over a whole library or a page of results runs a fixed number of queries, never one per song, and holds at most one batch of songs in memory at a time. Counts and statistics are computed by the database, requests read only the columns they need, and page, batch and result sizes have fixed upper bounds. It finishes well inside the database statement timeout on the production library.

Served by:

- [Tag-value lists are returned most-used first, ordered before pagination](curate.md#20261221-061005-tag-value-lists-are-returned-most-used-first-ordered-before-pagination)
- [Library song search exposes bounded paginated metadata and tag filters](library.md#20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters)
- [Song hydration is an atomic, idempotent intent with bounded batch commits](storage.md#20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits)
- [Tag analytics computes bounded arbitrary-tag co-occurrence matrices](curate.md#20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices)
- [Analytics must expose collection and mood insights through a stable service/API contract](curate.md#20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv)
- [Calibration state is derived from bounded database histograms and supports idempotent recalculation](analysis.md#20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor)
- [Metadata browsing exposes bounded read-only entity and relationship navigation](library.md#20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi)
- [A mood replacement batch holds a bounded number of commands for distinct songs and is rejected whole otherwise](curate.md#20261221-073410-a-mood-replacement-batch-holds-at-most-1-000-commands-for-distinct-songs)
- [Numeric tag search orders songs by closeness to a target value](curate.md#20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value)
- [Tag search returns songs by exact value or substring with a count](curate.md#20261221-073410-tag-search-returns-songs-by-exact-value-or-substring-with-a-count)
- [A batch tag read returns one entry per requested resolvable song](library.md#20261221-073411-a-batch-tag-read-returns-one-entry-per-requested-resolvable-song)
- [Cached index arrays are memory-mapped, not read into RAM](workers.md#20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped)
- [Long conversion and curation jobs list a library's songs without fingerprints](workers.md#20261221-073411-long-conversion-and-curation-jobs-list-a-library-s-songs-without-fingerp)
- [Pruning orphaned songs deletes songs without an owning library and returns the count](library.md#20261221-073411-pruning-orphaned-songs-deletes-songs-without-an-owning-library-and-retur)
- [Reading the songs in a state is library-scoped, deterministic and bounded](library.md#20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded)
- [A play-history request resolves all its descriptors with one title query](playlists.md#20261221-073412-a-play-history-request-resolves-all-its-descriptors-with-one-title-query)
- [A playlist request's plays resolve to songs in request order and report the ones that match none](playlists.md#20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un)
- [Mood analysis counts songs per mood in each tier, ordered by count then name](explore.md#20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n)
- [Mood correlations are shares of the songs carrying the first mood](explore.md#20261221-073412-mood-correlations-are-shares-of-the-songs-carrying-the-first-mood)
- [Mood coverage per tier is the share of songs carrying any mood of that tier](explore.md#20261221-073412-mood-coverage-per-tier-is-the-share-of-songs-carrying-any-mood-of-that-t)
- [The errored listing reports the true errored count as its total](library.md#20261221-073412-the-errored-listing-reports-the-true-errored-count-as-its-total)
- [Top mood pairs per tier count songs carrying both moods](explore.md#20261221-073412-top-mood-pairs-per-tier-count-songs-carrying-both-moods)
- [A result page resolves its songs' locators with one call, one batch per library](curate.md#20261221-102010-a-result-page-resolves-its-songs-locators-with-one-call-one-batch-per-li)
- [A tag-reconciliation batch writes a fixed number of files at once](analysis.md#20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once)
- [Library list counts and scoped library statistics are database aggregates](library.md#20261221-102010-library-list-counts-and-scoped-library-statistics-are-database-aggregate)
- [Song locators are resolved per library in bounded chunks against the unique path index](storage.md#20261221-102010-song-locators-are-resolved-per-library-in-chunks-of-5-000-against-the-un)
- [Folder listing returns a folder's subtree or its direct members, scoped to one library](library.md#20261222-023509-folder-listing-returns-a-folder-s-subtree-or-its-direct-members-scoped-t)
- [Song listings and tag searches return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)
- [A folder's direct members are read through a path-prefix index](storage.md#20261223-084721-a-folder-s-direct-members-are-read-through-a-path-prefix-index)
- [A scan deletes missing songs with one statement per bounded chunk](library.md#20261223-084721-a-scan-deletes-missing-songs-with-one-statement-per-bounded-chunk)
- [Calibration apply finds the paths of the songs awaiting calibration in one statement](library.md#20261223-084721-calibration-apply-finds-the-paths-of-the-songs-awaiting-calibration-in-o)
- [Per-folder scan progress is written at most once per interval](library.md#20261223-084721-per-folder-scan-progress-is-written-at-most-once-per-interval)
- [Recording scan progress is one guarded statement](library.md#20261223-084721-recording-scan-progress-is-one-guarded-statement)
- [The file watcher debounces events with one thread however many events arrive](library.md#20261223-084721-the-file-watcher-debounces-events-with-one-thread-however-many-events-ar)
- [The tag extraction worker hydrates the songs it extracted together, in bounded batches](curate.md#20261223-084721-the-tag-extraction-worker-hydrates-the-songs-it-extracted-together-in-bo)
- [Validating a scanned or claimed file's path against its own library reads no library list from the database](curate.md#20261223-084721-validating-a-scanned-or-claimed-file-s-path-against-its-own-library-read)
- [Resolving many locator tokens to descriptors issues the same number of SQL statements however many tokens there are](playlists.md#20261223-084722-resolving-many-locator-tokens-to-descriptors-issues-the-same-number-of-s)
- [A tag matrix request with more tags on an axis than the limit is refused, not trimmed](explore.md#20261223-194624-a-tag-matrix-request-with-more-tags-on-an-axis-than-the-limit-is-refused)
- [Removing a library deletes its songs in batches before the library itself](library.md#20261223-194624-removing-a-library-deletes-its-songs-in-batches-before-the-library-itsel)
- [Static playlists are bounded, ordered M3U exports of song tokens with explicit missing-song reporting](playlists.md#20261221-061019-static-vector-result-playlists-are-bounded-ordered-m3u-exports-with-expl)
- [New songs are inserted in bounded transactions](build.md#20261222-023511-new-songs-are-inserted-in-bounded-transactions)

Proven by:

- `tests/unit/persistence/database/test_output_repo.py`

<a id="20261221-101950-worker-processes-are-supervised"></a>

## Worker processes are supervised

Requirement `20261221-101950-worker-processes-are-supervised`, version 2

A worker's death is answered by a restart after a bounded backoff or by an explicit failed state, the number of workers follows the room the machine has, up to the configured limit, and stopping a worker or the pool always ends in a cleaned-up pool.

Served by:

- [A changed worker limit takes effect while Nomarr runs](workers.md#20261221-073411-a-changed-tagger-worker-count-adds-or-removes-the-difference-while-nomar)
- [A library with no ML work left is completed by an idle worker and queues calibration](library.md#20261221-073411-a-library-with-no-ml-work-left-is-completed-by-an-idle-worker-and-queues)
- [A worker death schedules a restart after a backoff, or marks the worker failed](workers.md#20261221-073411-a-worker-death-schedules-a-restart-after-a-backoff-or-marks-the-worker-f)
- [Stopping a worker waits, then terminates, then kills](workers.md#20261221-073411-stopping-a-worker-waits-then-terminates-then-kills)
- [Stopping all workers cancels pending restart timers](workers.md#20261221-073411-stopping-all-workers-cancels-pending-restart-timers)
- [The persisted worker restart count is incremented atomically per component](workers.md#20261221-073411-the-persisted-worker-restart-count-is-incremented-atomically-per-compone)
- [The configured number of analysis workers is the most that may run, and an empty setting lets Nomarr choose](workers.md#20261221-073411-the-tagger-worker-count-is-the-configured-value-clamped-to-1-8)
- [An analysis worker does not blame a song when its library folder is unavailable](workers.md#20261223-194624-an-analysis-worker-does-not-blame-a-song-when-its-library-folder-is-unav)
- [Tag extraction waits out database and library outages and marks a song errored only for the song's own fault](curate.md#20261223-194624-tag-extraction-waits-out-database-and-library-outages-and-marks-a-song-e)
- [Free RAM is the smaller of what the host and the container have left, with reclaimable file cache counted as free](build.md#20261223-201016-free-ram-is-the-smaller-of-what-the-host-and-the-container-have-left-wit)
- [The number of analysis workers is as many as fit into free RAM, GPU memory and CPU cores](analysis.md#20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor)
- [While songs are analysed the pool is checked regularly and changes by one worker at a time](workers.md#20261223-201016-while-songs-are-analysed-the-pool-is-checked-regularly-and-changes-by-on)
- [A vibe backfill process that dies is reported and retried](explore.md#20261224-111124-a-vibe-backfill-process-that-dies-is-reported-and-retried)
- [A worker's reported health matches its real state](workers.md#20261222-034755-a-worker-s-reported-health-matches-its-real-state)

Proven by:

- `tests/unit/components/ml/resources/test_ml_worker_pool_size_comp.py`
- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`

<a id="20261222-023508-worker-processes-stay-inside-the-host-resource-budget"></a>

## Worker processes stay inside the host resource budget

Requirement `20261222-023508-worker-processes-stay-inside-the-host-resource-budget`, version 1

A worker process uses the host's memory, BLAS threads and CPU scheduling priority modestly: freed thread memory goes back to the system, BLAS threads default to one per process, I/O threads can be niced by the operator, and pool threads are named so the host can see them.

Served by:

- [A background heap trimmer returns freed thread-arena memory to the system](workers.md#20261221-073411-a-background-heap-trimmer-returns-freed-thread-arena-memory-to-the-syste)
- [A worker idle past the cache timeout drops its ONNX cache](workers.md#20261221-073411-a-worker-idle-for-more-than-40-seconds-drops-its-onnx-cache)
- [Decode and write threads take an operator-set nice value, clamped to the OS range](workers.md#20261221-073411-decode-and-write-threads-use-nomarr-io-thread-nice-clamped-to-20-19)
- [Spawned workers start with OPENBLAS_NUM_THREADS=1 unless the operator set it](workers.md#20261221-073411-spawned-workers-start-with-openblas-num-threads-1-unless-the-operator-se)
- [Worker pool threads take a kernel-visible name and may set their own nice value](workers.md#20261221-073411-worker-pool-threads-take-a-kernel-visible-name-and-may-set-their-own-nic)
- [A song decode does not stop the worker's other threads, and several decodes run at once](analysis.md#20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod)
- [Decoding a song leaves no memory behind, whatever other streams the file holds](analysis.md#20261222-024306-decoding-a-song-leaves-no-memory-behind-whatever-other-streams-the-file-)
- [Inference runs on bounded long-lived thread pools](workers.md#20261222-034800-inference-runs-on-bounded-long-lived-thread-pools)
- [The vibe backfill runs in one process of its own at the lowest priority](explore.md#20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority)

<a id="20261224-111040-workers-that-failed-for-good-are-not-started-again-by-themselves"></a>

## Workers that failed for good are not started again by themselves

Requirement `20261224-111040-workers-that-failed-for-good-are-not-started-again-by-themselves`, version 1

When every analysis worker has failed for good, the regular check starts no more.

Proven by:

- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`

<a id="20261221-101950-a-refused-or-failed-write-changes-nothing"></a>

## Writes are idempotent and no failure is silent

Requirement `20261221-101950-a-refused-or-failed-write-changes-nothing`, version 2

Writes are idempotent: repeating one is safe and ends in the same state. No failure is silent. Database failures are Nomarr's to fix: it retries or repairs them. Filesystem failures are the user's to fix and are reported loudly. When a database change depends on a filesystem change, the filesystem change comes first, and the database records it only once it has succeeded. A request refused for bad input changes nothing.

Served by:

- [A mood replacement batch holds a bounded number of commands for distinct songs and is rejected whole otherwise](curate.md#20261221-073410-a-mood-replacement-batch-holds-at-most-1-000-commands-for-distinct-songs)
- [A mood batch publishes the songs it can find and reports the rest as missing](curate.md#20261221-073410-a-mood-replacement-for-a-locator-that-no-longer-resolves-reports-missing)
- [Adding songs initialises their state in one transaction or adds nothing](library.md#20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing)
- [Curation queues the affected songs for file rewrite before relinking tag edges](curate.md#20261221-073410-affected-songs-are-queued-for-file-rewrite-before-tag-edges-move)
- [Concurrent merges and renames into one tag never duplicate an edge](curate.md#20261221-073410-concurrent-merges-and-renames-into-one-tag-never-duplicate-an-edge)
- [Rename, merge and split on a tag that does not exist raise not-found](curate.md#20261221-073410-rename-merge-and-split-on-a-tag-that-does-not-exist-raise-not-found-and-)
- [Song timestamp and fingerprint writes return a typed outcome](library.md#20261221-073410-song-timestamp-and-fingerprint-writes-return-a-typed-outcome)
- [A head threshold set with out-of-range, unordered or unknown fields is refused](analysis.md#20261221-073411-a-head-threshold-set-with-out-of-range-unordered-or-unknown-fields-is-re)
- [A song's inference results are durable before it is marked processed](workers.md#20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed)
- [Setting a head's thresholds sends every song back to calibration and starts an apply](analysis.md#20261221-073411-setting-a-head-s-thresholds-sends-every-song-back-to-calibration-and-sta)
- [Trial votes and settings outside their allowed values are refused](research.md#20261221-073411-trial-votes-and-settings-outside-their-allowed-values-are-refused)
- [Manual tag writes take an explicit overwrite decision of none, files or database in the JSON body only](curate.md#20261221-073412-manual-tag-writes-take-an-explicit-overwrite-decision-of-none-files-or-d)
- [Reading, removing or writing Nomarr tags on an unusable file is refused](curate.md#20261221-073412-reading-removing-or-writing-nomarr-tags-on-an-unusable-file-is-refused)
- [The Subsonic client answers ping with a boolean and raises SubsonicApiError for other API errors](playlists.md#20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier)
- [UI preferences start Simple, update partially and refuse malformed values](api.md#20261221-073412-ui-preferences-start-simple-update-partially-and-refuse-malformed-values)
- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`
