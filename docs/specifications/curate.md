# Curate: tags, formats, duplicates, Lidarr

[All specifications](README.md)

<a id="20261222-084702-a-batch-of-tag-identities-is-resolved-in-one-query-with-one-condition-pe"></a>

## A batch of tag identities is resolved in one query with one condition per tag name

Specification `20261222-084702-a-batch-of-tag-identities-is-resolved-in-one-query-with-one-condition-pe`, version 1

TagRepository resolves (namespace, name, value) identities, for get-or-create and for plain lookup, in one query whose conditions are grouped by (namespace, name), each with the list of wanted values. A full calibration Apply chunk (1,000 songs, 22 head-score names, about 22,000 identities) resolves inside the 30 s statement timeout every Nomarr connection runs with.

Proven by:

- `tests/integration/test_tag_lookup_scale_pg.py`

<a id="20261223-194624-a-curate-decision-hides-a-row-only-in-the-view-where-it-was-made-and-a-m"></a>

## A Curate decision hides a row only in the view where it was made, and a merge uses only the values on screen

Specification `20261223-194624-a-curate-decision-hides-a-row-only-in-the-view-where-it-was-made-and-a-m`, version 1

Dismissing or deciding a row in one Curate view leaves the same row in the other views. A merge acts on the values that are both ticked and currently listed, so a value hidden by a filter or a refetch is not merged.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

<a id="20261222-034755-a-curation-edit-queues-every-affected-song-s-file-for-rewrite-before-the"></a>

## A curation edit queues every affected song's file for rewrite before the tag change lands

Intent `20261222-034755-a-curation-edit-queues-every-affected-song-s-file-for-rewrite-before-the`, version 1

When curation changes which tags a song carries, the song is queued for a file rewrite first, so a failure can leave an extra pending write but never an unwritten change. A tag exists only while a song carries it.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Served by:

- [Curation queues the affected songs for file rewrite before relinking tag edges](curate.md#20261221-073410-affected-songs-are-queued-for-file-rewrite-before-tag-edges-move)

<a id="20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes"></a>

## A destructive Curate change is sent only when its undo window closes

Intent `20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes`, version 1

The row leaves the list at once, but the change is sent only when the undo window closes. Undo means it is never sent.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/areas/curate/undo.test.tsx`

<a id="20261224-111124-a-duplicate-group-lists-at-most-50-songs"></a>

## A duplicate group lists at most 50 songs

Specification `20261224-111124-a-duplicate-group-lists-at-most-50-songs`, version 1

A group lists at most 50 songs and says how many it left out.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/unit/components/library/test_duplicate_groups_comp.py`

<a id="20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-"></a>

## A duplicate group shows how its files differ and only suggests which to keep

Specification `20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-`, version 1

Each member shows title, artist, album, path, size, length and recording ID. One member is marked as the suggested copy to keep: lossless before lossy, then higher bitrate, larger file, then path. Other members show their length difference to it and their vector similarity to it when known; a member below 0.95 similarity is flagged as possibly a different recording. The suggestion changes nothing by itself.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/unit/components/library/test_duplicate_groups_comp.py`

<a id="20261224-111039-a-duplicate-is-not-deleted-when-its-season-decision-cannot-be-passed-on"></a>

## A duplicate is not deleted when its season decision cannot be passed on

Intent `20261224-111039-a-duplicate-is-not-deleted-when-its-season-decision-cannot-be-passed-on`, version 1

When passing on a season decision fails, that is reported and no file is deleted.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)
- [A song is seasonal on the user's word; inferred seasonal marks are suggestions the user reviews first](requirements.md#20261223-055500-a-song-is-seasonal-on-the-user-s-word-inferred-seasonal-marks-are-sugges)

Proven by:

- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261224-111039-a-failed-conversion-leaves-no-temporary-file-behind"></a>

## A failed conversion leaves no temporary file behind

Intent `20261224-111039-a-failed-conversion-leaves-no-temporary-file-behind`, version 1

A conversion that fails leaves no temporary file in the library folder.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o"></a>

## A file another app changed keeps that app's edits unless the request's overwrite decision chooses otherwise

Intent `20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o`, version 2

Edits another app made to an audio file are kept unless the request's explicit overwrite decision (none, files or database) says otherwise; the default keeps the file. The decision comes from the request body only. The decision applies until the library is scanned: a scan takes the tags of every changed file, and Curate edits not yet written to it are dropped. That is the safest default without a rule per field; someone who edits tags in several apps keeps watching off and scans by hand.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Served by:

- [Files changed by another app count as waiting until written and the curation pending count reports them](curate.md#20261221-073412-files-changed-by-another-app-count-as-waiting-until-written-and-the-cura)
- [Manual tag writes take an explicit overwrite decision of none, files or database in the JSON body only](curate.md#20261221-073412-manual-tag-writes-take-an-explicit-overwrite-decision-of-none-files-or-d)
- [The audio fingerprint of a file changed by another app is compared once per change](curate.md#20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-)
- [With a different fingerprint the song is replaced by a re-import](curate.md#20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import)
- [When another app changed only a file's tags, the external-change setting decides what happens](curate.md#20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-)

Proven by:

- `tests/integration/test_song_hydration_pg.py`

<a id="20261224-111040-a-folder-changed-again-while-lidarr-is-being-told-stays-queued"></a>

## A folder changed again while Lidarr is being told stays queued

Intent `20261224-111040-a-folder-changed-again-while-lidarr-is-being-told-stays-queued`, version 1

A folder that is changed again while its notice is being sent stays queued.

Serves:

- [Files Nomarr renames or replaces are reported to Lidarr, and a Lidarr outage never holds a conversion](requirements.md#20261223-055551-files-nomarr-renames-or-replaces-are-reported-to-lidarr-and-a-lidarr-out)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`

<a id="20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music"></a>

## A genre's article is the first Wikidata result described as music

Specification `20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music`, version 3

The genre popover's article is the first Wikidata search result described as music (so "Rock" is the genre, not the stone). If the bare name finds nothing musical the lookup asks again for "<name> music"; with still nothing the answer is no article; a rate limit or outage raises GenreWikiUnavailableError (retry later) instead of answering no article.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_wiki_comp.py`

<a id="20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append"></a>

## A head's score is written to files as nom:{label}, with the backbone appended only when two registered heads share a label

Specification `20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append`, version 1

The database keeps each head score under its versioned key ({label}_{build}_{backbone}{date}_{model}). The file writer maps it to nom:{label} (Vorbis NOM_{LABEL}, ID3 TXXX nom:{label}, MP4 ----:com.apple.iTunes:nom:{label}). When two registered heads share a label, both get nom:{label}_{backbone}. The Navidrome configuration lists each file name once with its three format aliases and a numeric type for scores.

Serves:

- [Nomarr's file tags use short names that other music apps can show and filter on](curate.md#20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi)

Proven by:

- `tests/unit/components/tagging/test_file_tag_names_comp.py`
- `tests/unit/components/tagging/test_head_scores_from_outputs.py`
- `tests/unit/components/tagging/test_tag_write_plan_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/helpers/test_tag_key_mapping.py`
- `tests/unit/workflows/calibration/test_write_calibrated_tags_wf.py`
- `tests/unit/workflows/navidrome/test_generate_navidrome_config_wf.py`

<a id="20261221-073410-a-mood-replacement-for-a-locator-that-no-longer-resolves-reports-missing"></a>

## A mood batch publishes the songs it can find and reports the rest as missing

Specification `20261221-073410-a-mood-replacement-for-a-locator-that-no-longer-resolves-reports-missing`, version 4

Songs whose locator no longer resolves are skipped and listed in the result's missing_songs; the rest of the batch is published. When no song in the batch resolves, the result is MISSING_LOCATOR. The calibration flush logs the missing songs as errors and records no calibration hash for them.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`

<a id="20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-"></a>

## A mood publication records whether the song's moods are calibrated, and against which calibration

Specification `20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-`, version 5

Each song's mood publication records whether its moods are calibrated and, when they are, against which calibration version. Publishing no moods while uncalibrated clears the song's moods and that record. A song with no record is unproven, never assumed calibrated. A change to the record alone is still saved.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)
- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261221-073410-a-mood-replacement-batch-holds-at-most-1-000-commands-for-distinct-songs"></a>

## A mood replacement batch holds a bounded number of commands for distinct songs and is rejected whole otherwise

Specification `20261221-073410-a-mood-replacement-batch-holds-at-most-1-000-commands-for-distinct-songs`, version 4

A mood replacement batch holds at most MOOD_WRITE_BATCH commands (a constant in nomarr/helpers/constants/db_batches.py, sized so one batch stays inside the database load limits) and at most one command per song. A repeated song (identical or conflicting), a batch over the bound, or a non-command is rejected as INVALID_VALUE before any SQL, with nothing written; an empty batch is UNCHANGED.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)
- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_contract.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261221-073410-a-mood-replacement-writes-only-the-difference"></a>

## A mood replacement deletes and inserts only the tags that differ

Specification `20261221-073410-a-mood-replacement-writes-only-the-difference`, version 3

A mood replacement deletes and inserts only the tags that differ and reports UNCHANGED when the published state is the stored state.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261221-073410-a-mood-replacement-owns-only-the-three-mood-tiers-and-the-share-tags"></a>

## A mood replacement owns the three mood tiers and the head scores

Specification `20261221-073410-a-mood-replacement-owns-only-the-three-mood-tiers-and-the-share-tags`, version 6

The mood owner writes the three mood tiers and every head score, and replaces the song's whole set of them each time, so outdated scores (old model builds, heads no longer registered) are removed. Unrelated tags, including source metadata such as nom:isrc, are untouched. This is the database publication; which tags reach a file is the library's write mode.

Serves:

- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted"></a>

## A restarted format conversion leaves out songs an earlier run converted

Specification `20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted`, version 3

Before a conversion run opens any file, it leaves out every song an earlier run already converted: its file is in the target format and it is recorded as converted. Those songs are counted as skipped, and the progress total counts only the songs still to look at. A file that is in the target format but was never assessed is still looked at once.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261221-102010-a-result-page-resolves-its-songs-locators-with-one-call-one-batch-per-li"></a>

## A result page resolves its songs' locators with one call, one batch per library

Specification `20261221-102010-a-result-page-resolves-its-songs-locators-with-one-call-one-batch-per-li`, version 1

A result page resolves the locators of all its songs with one call, which issues one batch query per library on the page.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/services/domain/test_tagging_svc_search.py`

<a id="20261221-073410-relinking-can-be-limited-to-given-songs"></a>

## A scoped relink moves only the given songs' edges

Specification `20261221-073410-relinking-can-be-limited-to-given-songs`, version 3

Relinking moves song-tag edges from one tag identity to another; when limited to given songs it moves only those songs' edges and every other song stays on the source tag.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)

Proven by:

- `tests/unit/persistence/api/test_facade_regression.py`

<a id="20261224-111040-a-semicolon-inside-a-single-tag-value-is-part-of-the-text"></a>

## A semicolon inside a single tag value is part of the text

Intent `20261224-111040-a-semicolon-inside-a-single-tag-value-is-part-of-the-text`, version 1

Editing a song keeps a semicolon inside a tag that holds one value, such as the title, and inside a value that already contained one. In other tags a semicolon separates values.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `ui/src/areas/curate/EditSong.test.ts`

<a id="20261222-034755-a-song-carries-at-most-one-side-of-each-opposing-mood-pair"></a>

## A song carries at most one side of each opposing mood pair

Intent `20261222-034755-a-song-carries-at-most-one-side-of-each-opposing-mood-pair`, version 1

When both labels of an opposing pair of one known head would be written for a song, the stronger one is kept.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Served by:

- [Opposing mood labels are derived from the known-models table and the weaker side is suppressed](curate.md#20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table)

<a id="20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li"></a>

## A song is matched to its Lidarr album by path, through the path map or Lidarr's root folders

Specification `20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li`, version 1

To find a song in Lidarr, Nomarr translates the song's path to the path Lidarr would hold it under: through lidarr_path_map when one of its Nomarr prefixes covers the path, otherwise by placing the library-relative path under each of Lidarr's root folders. The artist is the Lidarr artist whose folder is the longest prefix of that path, and the song matches the artist's track file whose path equals it (compared in Unicode NFC, so a name stored decomposed still matches). The match is by path. No match leaves the song unmatched: it is reported as not in Lidarr and nothing is sent for it. An artist's track files are read once per batch.

Serves:

- [A song flagged for re-acquiring can be sent to Lidarr in one action, without loosening Lidarr's profiles](requirements.md#20261223-055551-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)
- [Files Nomarr renames or replaces are reported to Lidarr, and a Lidarr outage never holds a conversion](requirements.md#20261223-055551-files-nomarr-renames-or-replaces-are-reported-to-lidarr-and-a-lidarr-out)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_match_comp.py`

<a id="20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-"></a>

## A song is worked on by one background worker at a time, and pending work survives restarts

Intent `20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-`, version 1

A song's claim is held by one worker, released on success and failure, and left for a later run when busy. Pending work stays discoverable after a restart.

Served by:

- [A worker that has too little RAM to load its models releases its song and backs off](workers.md#20261221-073411-a-worker-whose-vram-and-ram-headroom-checks-both-fail-releases-its-claim)
- [Distributed locks are exclusive, expire and are released only by their owner](explore.md#20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea)
- [Idle vector promotion runs one promotion per backbone at a time under a distributed lock](explore.md#20261221-073411-idle-vector-promotion-runs-one-promotion-per-backbone-at-a-time-under-a-)
- [Retrying errored songs resets their error and processed state](library.md#20261221-073412-retrying-errored-songs-resets-their-error-and-processed-state)
- [Stale promotion locks are reaped before each promotion pass](explore.md#20261222-023509-stale-promotion-locks-are-reaped-before-each-promotion-pass)
- [Workers take deterministic unique claims with a filtered release](workers.md#20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release)
- [A worker stops after a bounded number of consecutive failures](workers.md#20261222-023509-a-worker-stops-after-a-bounded-number-of-consecutive-failures)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261224-111039-a-song-that-cannot-be-converted-fails-alone"></a>

## A song that cannot be converted fails alone

Intent `20261224-111039-a-song-that-cannot-be-converted-fails-alone`, version 1

A song that cannot be prepared for conversion fails alone with its reason, and the other songs are converted.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261221-073412-a-song-whose-voters-lack-a-genre-family-gets-every-genre-of-that-family-"></a>

## A song whose voters lack a genre family gets every genre of that family as a remove fix

Specification `20261221-073412-a-song-whose-voters-lack-a-genre-family-gets-every-genre-of-that-family-`, version 3

A song whose voters carry a genre family less often than a random song would gets every genre of that family as a remove fix, and a family its voters do carry is never offered for removal.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs"></a>

## A song's artists, display artist, album artist and genre come from its file fields by fixed rules

Specification `20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs`, version 5

A song's artists are every value of its ARTISTS field, or its single ARTIST value when it has no ARTISTS field; grouping, matching and playlists use all of them. Its display artist is the ARTIST string as the file has it. Its album artist is ALBUMARTIST when present, otherwise its first artist. Genre is one many-valued field, genre; 'genres' is only the plural the API uses for it. Non-text values read as text and year as a whole number. Hydrating many songs returns them in the order asked, each with the metadata of its own tags; a song with no tags, or one that no longer resolves, hydrates to empty metadata rather than an error.

Serves:

- [Callers speak domain entities; persistence internals stay hidden](requirements.md#20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden)

Proven by:

- `tests/unit/components/library/test_tag_hydration_comp.py`

<a id="20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag"></a>

## A song's ISRC is read from every container into one canonical isrc tag

Specification `20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag`, version 4

A song's ISRC is read from ID3 TSRC, the MP4 freeform ISRC atom and the Vorbis ISRC comment into the same canonical isrc tag (a one-element list), so the playlist importer's exact-ISRC match works for every container.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Imported playlists match library songs on canonical song data in any file format](playlists.md#20261222-034755-imported-playlists-match-library-songs-on-canonical-song-data-in-any-fil)

Proven by:

- `tests/unit/components/tagging/test_isrc_source_metadata.py`
- `tests/unit/components/tagging/test_tag_normalization_comp.py`

<a id="20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set"></a>

## A song's mood tags are replaced as one set

Intent `20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set`, version 1

The three mood tiers and the calibration marker are published together and replace the previous set whole, so a song carries one publication.

Served by:

- [A mood replacement batch holds a bounded number of commands for distinct songs and is rejected whole otherwise](curate.md#20261221-073410-a-mood-replacement-batch-holds-at-most-1-000-commands-for-distinct-songs)
- [A mood publication records whether the song's moods are calibrated, and against which calibration](curate.md#20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-)
- [A mood batch publishes the songs it can find and reports the rest as missing](curate.md#20261221-073410-a-mood-replacement-for-a-locator-that-no-longer-resolves-reports-missing)
- [A mood replacement owns the three mood tiers and the head scores](curate.md#20261221-073410-a-mood-replacement-owns-only-the-three-mood-tiers-and-the-share-tags)
- [A mood replacement deletes and inserts only the tags that differ](curate.md#20261221-073410-a-mood-replacement-writes-only-the-difference)
- [Mood labels are stored in three inclusive tiers](curate.md#20261221-073410-mood-labels-are-stored-in-three-inclusive-tiers)
- [Mood tier values are trimmed, deduplicated and always fully represented](curate.md#20261221-073410-mood-tier-values-are-trimmed-deduplicated-and-always-fully-represented)
- [A failed mood replacement is retried a bounded number of times, each on a fresh session](storage.md#20261221-102010-a-mood-replacement-is-attempted-at-most-3-times-each-on-a-fresh-session)
- [A mood replacement whose commit outcome is unknown is retried, and a write that landed is not repeated](storage.md#20261221-102010-a-mood-replacement-whose-commit-outcome-is-unknown-is-reported-as-ambigu)
- [A mood replacement that cannot complete within its attempts is an infrastructure failure](storage.md#20261221-102010-any-other-mood-replacement-failure-is-an-infrastructure-failure)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/workflows/calibration/test_write_calibrated_tags_wf.py`

<a id="20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-"></a>

## A tag is addressed by a token of its namespace, name and value

Specification `20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-`, version 3

Outside persistence a tag is addressed only by an opaque token encoding its namespace, name and value, value type included (the text '120' and the number 120 are different tags). The same tag always gets the same token, across restarts, pages and repeat reads, and different tags get different tokens. A token drives lookup, rename, merge and split of exactly that tag. A malformed token is the caller's error (400) and changes nothing; a well-formed token for a tag that no longer exists is 404. After a rename the old token finds no tag and no songs.

Serves:

- [Errors shown to users or clients are replaced by a generic message and the details are logged](requirements.md#20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t)
- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/helpers/test_tag_handle_codec.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`

<a id="20261222-034800-a-tag-is-nomarr-s-by-its-nom-namespace-in-every-file-format"></a>

## A tag is Nomarr's by its nom namespace in every file format

Specification `20261222-034800-a-tag-is-nomarr-s-by-its-nom-namespace-in-every-file-format`, version 1

The nom namespace marks a tag as Nomarr's; in Vorbis-family files the key starts with the namespace and an underscore in any letter case. Reads for Nomarr tags return only those, and each shown tag value carries a Nomarr flag.

Serves:

- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/unit/components/tagging/test_tag_write_plan_comp.py`

<a id="20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt"></a>

## A tag write removes its backup link and every work-folder folder it emptied, and a parallel write that loses its folder retries

Specification `20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt`, version 1

After a tag write finishes, successfully or not, and its backup link is removed, the folders under <root>/.ignore/nomarr/bak that held only that link are removed too, from the link's folder up to bak/ itself, stopping at the first folder that still holds anything. So a finished write leaves the work folder as it found it, and startup does not walk folders left by earlier writes. Writes run in parallel: when linking a backup fails because another write removed the freshly made folder, and the original still exists, the folder is made again and the link retried, up to BACKUP_LINK_ATTEMPTS times. A missing original still fails the write as before.

Proven by:

- `tests/unit/components/library/test_work_dir_backup_prune.py`

<a id="20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original"></a>

## A tag write replaces the audio file whole or keeps the original

Intent `20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original`, version 1

A failed or refused tag write leaves the original file intact and reports the failure, and a file that changed since it was read is left as it is. Backup and temporary files use names the scanner does not ingest, and existing ones are kept.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)

Served by:

- [Tag writes go through a temporary copy that is probed for audio properties and swapped in with an atomic rename](curate.md#20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely)

<a id="20261223-053001-a-tag-write-stores-the-rewritten-file-s-modified-time-and-size-together"></a>

## A tag write stores the rewritten file's modified time and size together

Specification `20261223-053001-a-tag-write-stores-the-rewritten-file-s-modified-time-and-size-together`, version 1

After a successful tag write the song row holds the rewritten file's modified time and its size, written in one transaction (the size is never written with a stale time). The scanner treats a file as unchanged only when both match, so a write that changes the file's size must not make the next scan re-read it.

Proven by:

- `tests/characterization/pg_schema/test_tag_write_size_pg.py`
- `tests/characterization/test_quick_scan_in_place_edit_pg.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-073412-add-fixes-are-genres-the-voters-tell-that-the-song-lacks-never-respellin"></a>

## Add fixes are genres the voters tell that the song lacks, never respellings

Specification `20261221-073412-add-fixes-are-genres-the-voters-tell-that-the-song-lacks-never-respellin`, version 4

Add fixes are genres its voters tell that the song lacks, never a respelling of one it carries (Hip Hop versus Hip-Hop); adds and removes share one scale (-log10 chance) and fixes within a song are ordered by it. Scores stay finite when the chance underflows to 0.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261221-073411-adding-a-tag-value-to-chosen-songs-keeps-existing-values-and-changes-onl"></a>

## Adding a tag value to chosen songs keeps existing values

Specification `20261221-073411-adding-a-tag-value-to-chosen-songs-keeps-existing-values-and-changes-onl`, version 2

Curate's add appends one value to each chosen song and keeps existing values; the result counts songs added to.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv"></a>

## Analytics must expose collection and mood insights through a stable service/API contract

Specification `20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv`, version 4

The analytics capability keeps domain computations in the analytics service/workflows and exposes collection overview, mood analysis, tag frequencies, mood distribution, tag correlations, and tag co-occurrence through web API contracts. The API response shapes remain explicit and typed, and the frontend consumes those contracts through its generated typed client rather than reimplementing repository queries. Collection overview, mood analysis, mood distribution and tag co-occurrence may be filtered by library; tag frequencies and tag correlations are computed across the whole collection. An analytics request that names a library that matches no library is answered 404 and the service is not run; only an omitted library means the whole collection. The collection overview lists genres by song count, highest first, ties by genre name (case-insensitive), cut to a limit (the default is a constant in nomarr/helpers/constants), only text genre values with at least one song; and lists years newest first (numeric years by value, non-numeric after) with their song counts, leaving out years with no songs; when a library is chosen the counts are those of its songs only.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)
- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/pg_schema/test_tag_co_occurrence_pg.py`
- `tests/characterization/test_analytics_read_queries_pg.py`
- `tests/characterization/test_public_facade_semantic_concurrency.py`
- `tests/unit/components/tagging/test_tag_stats_comp.py`
- `tests/unit/interfaces/web/test_analytics_if.py`

<a id="20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat"></a>

## Audio metadata is derived from source tags without embedded song metadata-cache columns

Specification `20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat`, version 3

Parsed source tags are the authoritative metadata for artist, album, label, genre, year and related browse fields. Hydration persists the canonical tag relationships and derives metadata for reads; song rows carry no embedded metadata cache. Replacing one tag provenance preserves unrelated provenance, and malformed or absent derived values never create fabricated metadata.

Serves:

- [Callers speak domain entities; persistence internals stay hidden](requirements.md#20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden)

Proven by:

- `tests/unit/components/library/test_tag_hydration_comp.py`
- `tests/unit/components/metadata/test_entity_seeding_comp.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261222-034755-caller-text-in-folder-and-tag-searches-matches-literally"></a>

## Caller text in folder and tag searches matches literally

Intent `20261222-034755-caller-text-in-folder-and-tag-searches-matches-literally`, version 1

Percent, underscore and backslash are ordinary characters in folder and tag searches.

Proven by:

- `tests/characterization/pg_schema/test_song_search_pg.py`
- `tests/characterization/test_song_tag_literal_search_pg.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261221-073410-changing-a-library-s-auto-write-setting-reacts-only-to-a-real-change"></a>

## Changing a library's auto-write setting reacts only to a real change

Specification `20261221-073410-changing-a-library-s-auto-write-setting-reacts-only-to-a-real-change`, version 2

When a library update changes auto-write from off to on, the write pipeline is told to start writing for that library immediately (if files wait for writing); from on to off, a write in progress is asked to cancel. Updates that do not change auto-write (rename, other fields) never touch the write pipeline.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/unit/interfaces/web/test_library_auto_write_toggle.py`

<a id="20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate"></a>

## Cleaning Nomarr-namespace tags removes only tags Nomarr did not generate and queues a rewrite

Specification `20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate`, version 6

The clean-nom-tags maintenance action counts and removes assignments in the nom namespace that Nomarr does not write itself (the mood tiers and head scores are kept; anything else, such as keys left by older versions, is dropped), reports assignments removed, tags removed and songs affected, and moves each affected song from tags-current to tags-not-fresh so the next write rebuilds its file.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/characterization/pg_schema/test_clean_nom_tags_pg.py`

<a id="20261221-073410-concurrent-merges-and-renames-into-one-tag-never-duplicate-an-edge"></a>

## Concurrent merges and renames into one tag never duplicate an edge

Specification `20261221-073410-concurrent-merges-and-renames-into-one-tag-never-duplicate-an-edge`, version 2

Concurrent merges of disjoint sources into one canonical tag, or renames of different sources into one target, never leave a song with two edges to the same tag (the unique constraint rejects duplicates), land every source edge on the target exactly once and drain the sources; an operation rejected by the constraint converges on retry.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`

<a id="20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields"></a>

## Container metadata cleanup removes only known foreign-container fields and gives MusicBrainz tags the names of the file's own format

Specification `20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields`, version 5

Container-tag cleanup must remove only recognized container or encoding metadata that is inappropriate for the file's current container, including known MP4/iTunes fields copied into non-MP4 formats and an undetermined language marker. It also gives MusicBrainz, AcoustID and original-release tags in Vorbis comments (Opus, Ogg, FLAC) the names Picard's tag mapping gives them there, when they carry the MP4 or ID3 name. A tag whose right name already holds a different value keeps its old name, so that no value is lost. It must leave unrelated tags and native MP4 container metadata untouched. A dry run reports the fields that would be removed or renamed without writing; normal cleanup reports removal, renaming and write status, and failures remain visible rather than being silently treated as successful cleanup.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)

Proven by:

- `tests/unit/components/conversion/test_container_tags_comp.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`

<a id="20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-"></a>

## Conversion records preserve original source and explicit re-acquisition status

Specification `20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-`, version 5

Format conversion must record the original source description once and preserve it across later conversions. A source judged below the configured quality bars must be marked for re-acquisition with a reason; clearing that status removes only the re-acquisition marker, not the original source record. The record describes the file it was made for: when a scan finds that a flagged song's file changed and its audio fingerprint differs from the stored one, the song is re-imported (see the re-import spec) and starts without a record, so the replaced song leaves the re-acquire list and the next conversion assesses the new file. With the same fingerprint, or when either fingerprint is missing, the record and the flag stay. The conversion record belongs to the song itself and is Nomarr bookkeeping: it is never written into the audio file or stored as tag assignments, and it follows the song when it is converted or moved.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `tests/characterization/test_scan_replaced_reacquire_pg.py`
- `tests/unit/components/conversion/test_format_policy_comp.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-"></a>

## Conversions queue the folders they changed and Lidarr is told to rescan them, retrying while it is away

Specification `20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-`, version 2

While the connection is on, each file a format conversion puts in place adds its folder to a durable queue (one entry per folder, bounded at 100,000). Adding never waits for Lidarr, never raises into the conversion, and does nothing while the connection is off. A background pass every 30 seconds, and POST /api/web/lidarr/flush, sends due folders to Lidarr as RescanFolders commands (filter known, no new artists), 50 folders per command, only for folders inside an artist folder Lidarr manages; other folders are dropped as nothing to tell. A folder Lidarr did not take (down, key refused, error) stays queued with its attempt count and error and is retried after 60 seconds doubling up to one hour. Reported folders leave the queue; the queue survives restarts.

Serves:

- [Slow work never holds a database transaction open](requirements.md#20261222-030520-slow-work-never-holds-a-database-transaction-open)
- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)
- [Files Nomarr renames or replaces are reported to Lidarr, and a Lidarr outage never holds a conversion](requirements.md#20261223-055551-files-nomarr-renames-or-replaces-are-reported-to-lidarr-and-a-lidarr-out)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`
- `tests/unit/components/lidarr/test_lidarr_notice_comp.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c"></a>

## Converting or relocating audio keeps each file and its database record consistent

Intent `20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c`, version 1

A converted output is complete before the library path changes. A path collision or a file changed during conversion leaves the original in place, and a failed database update is reported.

Served by:

- [A restarted format conversion leaves out songs an earlier run converted](curate.md#20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted)
- [Format conversion follows a probe-verified, loss-aware policy and preserves library safety](curate.md#20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv)
- [Format curation offers a bounded dry-run plan and explicit conversion control](curate.md#20261221-061019-format-curation-offers-a-bounded-dry-run-plan-and-explicit-conversion-co)
- [Conversion records preserve original source and explicit re-acquisition status](curate.md#20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-)
- [Conversions queue the folders they changed and Lidarr is told to rescan them, retrying while it is away](curate.md#20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-)
- [A failed conversion leaves no temporary file behind](curate.md#20261224-111039-a-failed-conversion-leaves-no-temporary-file-behind)
- [A song that cannot be converted fails alone](curate.md#20261224-111039-a-song-that-cannot-be-converted-fails-alone)

Proven by:

- `tests/characterization/test_song_move_atomic_intent.py`
- `tests/unit/components/conversion/test_transcode_comp.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261221-042037-curate-answers-from-its-last-reading-and-checks-each-page-against-the-ta"></a>

## Curate answers from its last reading and checks each page against the tags as they are now

Specification `20261221-042037-curate-answers-from-its-last-reading-and-checks-each-page-against-the-ta`, version 3

Once Curate has read the library, its pages answer from that reading. Changed tags or a newer sound index are read in the background, one read at a time and, while tags keep changing, at most one every 5 minutes; a changed family setting is read at once. Before a page of suggestions is shown, its songs are checked against their current tags, so a fix already made, or a song renamed since the reading, is not offered again.

Serves:

- [Web pages answer in under a second when warm](requirements.md#20261221-011205-web-pages-answer-in-under-a-second-when-warm)
- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261223-054122-curate-s-duplicates-tab-lists-groups-with-their-evidence-and-asks-before"></a>

## Curate's Duplicates tab lists groups with their evidence and asks before removing

Specification `20261223-054122-curate-s-duplicates-tab-lists-groups-with-their-evidence-and-asks-before`, version 1

Curate has a Duplicates tab listing groups strongest first with an evidence label per group, each member's details, the suggested keeper preselected, and the choices Keep both and Remove the others. Remove names how many files are deleted and that it cannot be undone, and waits for a confirmation. The tab explains the evidence in plain words, pages through the groups and says plainly when the sound index is still being built.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `ui/src/areas/curate/Duplicates.test.tsx`

<a id="20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change"></a>

## Curated standard tags are written back into the file's own fields

Specification `20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change`, version 5

On a tag write, edits made in Curate to genre, artist, artists, album and title go back into the file's native fields. A field is rewritten only when its values (as Nomarr's reader reads the file now) differ from the database, so strings such as "Rock; Artcore" or artists such as "Earth, Wind & Fire" that nobody edited are never split. Multi-valued fields compare in order, so a reorder made in Curate reaches the file; repeated values are not changes. A rewritten multi-valued field takes the database's order. Removing the last value deletes the field from the file, leaving no empty field; artist and artists are written together; afterwards the file reads back as the database for MP3, M4A, FLAC and Opus; no other tag is written back, so Curate offers edits to these tags only, and an edit to any other is refused.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)

Proven by:

- `tests/unit/components/tagging/test_standard_tags_comp.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261221-073411-curation-edits-the-service-refuses-are-answered-400-with-the-service-s-r"></a>

## Curation edits the service refuses are answered 400 with the service's reason

Specification `20261221-073411-curation-edits-the-service-refuses-are-answered-400-with-the-service-s-r`, version 3

Edits the service refuses (unknown tag, invalid ids) are answered 400 with the service's validation message, a fixed client-safe text that never carries ids or paths, and never return success.

Serves:

- [Errors shown to users or clients are replaced by a generic message and the details are logged](requirements.md#20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t)
- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261221-073410-affected-songs-are-queued-for-file-rewrite-before-tag-edges-move"></a>

## Curation queues the affected songs for file rewrite before relinking tag edges

Specification `20261221-073410-affected-songs-are-queued-for-file-rewrite-before-tag-edges-move`, version 3

The affected songs are queued for file rewrite before the edges move, so if the relink fails the error propagates, the source tag is intact, the songs stay queued and a retry completes both steps.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A curation edit queues every affected song's file for rewrite before the tag change lands](curate.md#20261222-034755-a-curation-edit-queues-every-affected-song-s-file-for-rewrite-before-the)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261221-073412-dismissing-a-suggestion-removes-it-from-the-list-into-a-dismissed-view-a"></a>

## Dismissing a suggestion removes it from the list into a dismissed view and undo restores it

Specification `20261221-073412-dismissing-a-suggestion-removes-it-from-the-list-into-a-dismissed-view-a`, version 3

Dismissing a suggestion for a song or album takes it off the list and into a dismissed view with a count; undo brings it back.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show"></a>

## Duplicate groups are tied by evidence in a fixed order of trust and shown strongest first

Specification `20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show`, version 3

Two songs are tied when they share a MusicBrainz recording ID, when their audio fingerprints are identical, or when their stored vectors have cosine similarity of at least 0.995. A fingerprint or vector match counts only when both lengths are known and differ by at most 2 seconds: the fingerprint covers the first minute, which a radio edit and an extended mix of one song can share. A match by vectors alone also needs the same title, compared by letters and digits only and ignoring case; songs without a title do not match this way: the vectors do not hear language or lyrics. A group is every song tied to each other directly or through others; its strength is its most trusted evidence (recording, then fingerprint, then sound) and the list shows the strongest groups first. A song that is gone, or a fingerprint or sound match with an unknown length, ties nothing. Without a sound index only recording and fingerprint evidence are used and the response says so.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/characterization/test_duplicates_pg.py`
- `tests/unit/components/library/test_duplicate_groups_comp.py`

<a id="20261224-111039-duplicate-removals-run-one-at-a-time"></a>

## Duplicate removals run one at a time

Intent `20261224-111039-duplicate-removals-run-one-at-a-time`, version 1

Removals run one at a time, so two opposite choices can never each delete the copy the other keeps.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/unit/facades/test_duplicates_facade.py`

<a id="20261221-073412-each-tag-value-is-projected-with-its-type-and-a-nomarr-flag"></a>

## Each tag value is projected with its type and a Nomarr flag

Specification `20261221-073412-each-tag-value-is-projected-with-its-type-and-a-nomarr-flag`, version 4

Each tag value is projected as key, value text, tag_type and an is_nomarr flag: integer and float values have tag_type "float", text and boolean values "string" (boolean "True"/"False"; booleans are never numeric); a tag is Nomarr's only when its namespace is "nom", and no namespace means not Nomarr.

Serves:

- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/unit/components/library/test_tag_mapping_comp.py`

<a id="20261223-050026-every-song-flagged-for-re-acquiring-can-be-reached-by-paging-its-reason-"></a>

## Every song flagged for re-acquiring can be reached by paging its reason's list

Specification `20261223-050026-every-song-flagged-for-re-acquiring-can-be-reached-by-paging-its-reason-`, version 3

The re-acquire listing returns, per reason, the songs after an offset up to a page size, ordered by normalized path, with the reason's full count; it can be narrowed to one reason. There is no ceiling on how far a reason can be paged, so a reason of any size can be walked to its last song. The page size alone is bounded. A search box above the list narrows it to the flagged songs that hold every typed word, matched as typed and without regard to case in the song's path, title, artist or album; the groups, their counts, their pages and Send all to Lidarr then cover only those songs.

Proven by:

- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `ui/src/areas/curate/Lidarr.test.tsx`

<a id="20261222-073438-every-temp-file-nomarr-makes-in-a-library-goes-in-root-ignore-nomarr-whi"></a>

## Every temp file Nomarr makes in a library goes in <root>/.ignore/nomarr, which startup empties

Specification `20261222-073438-every-temp-file-nomarr-makes-in-a-library-goes-in-root-ignore-nomarr-whi`, version 1

Tag-write temp copies, backup links (under bak/<library-relative path>), hardlink probes and conversion temps are created in the library's work folder .ignore/nomarr. Only a song on a different filesystem from the work folder gets its temp file beside it, because a rename cannot cross filesystems. At startup, before any write can start, Nomarr deletes everything in each library's work folder except a backup whose original file is missing (the only copy; kept and logged). Nomarr never deletes anything in .ignore outside its own nomarr folder.

Proven by:

- `tests/unit/components/library/test_work_dir_comp.py`

<a id="20261221-073412-files-changed-by-another-app-count-as-waiting-until-written-and-the-cura"></a>

## Files changed by another app count as waiting until written and the curation pending count reports them

Specification `20261221-073412-files-changed-by-another-app-count-as-waiting-until-written-and-the-cura`, version 3

The curation pending count also reports changed_on_disk, how many pending files wait on this decision; an external change counts as waiting until written, and a successful write stops counting it; the curation commit can write over files another app changed.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [A file another app changed keeps that app's edits unless the request's overwrite decision chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-073412-fixes-shared-by-songs-of-an-album-are-offered-once-for-the-album"></a>

## Fixes shared by songs of an album are offered once for the album

Specification `20261221-073412-fixes-shared-by-songs-of-an-album-are-offered-once-for-the-album`, version 3

Fixes two or more songs of an album share are offered once for the album (songs keep only fixes they alone have); a dismissed fix leaves the list and a shared fix one song dismissed is no longer shared; albums rank by mean surprise per song, not song count, while vote support is summed.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv"></a>

## Format conversion follows a probe-verified, loss-aware policy and preserves library safety

Specification `20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv`, version 9

A format-conversion run assesses each source audio stream before acting and applies the configured policy: do not re-encode files already in the target codec, do not convert lossy sources to a lossless target, and respect the configured lossless/lossy conversion and low-bitrate skip choices. Lowpass-based re-acquisition warnings are advisory and do not block conversion. A file already in the target codec, when that codec varies its bitrate (Opus), is flagged for its bitrate only when its average is under 0.7 of the target bitrate (or under the codec's own bar when that is lower), because an encode at the target bitrate often averages below it. Conversion uses the configured target codec/bitrate and channel/rate limits, verifies that the result has the expected codec, remains within duration tolerance, and decodes cleanly before replacing the source; the decode check fails a converted file for any ffmpeg error output except the duplicate-timestamp muxer note ("non monotonically increasing dts to muxer"), which does not fail a file that decodes in full. Failed probing, encoding, verification, or replacement leave the original available and report failure. A converted file is stored in the same folder under the same name with the target format's extension (both the stored and the library-relative path). Standard tags and cover art are retained where supported, and stale source-container and encoding fields are removed from converted output. In Opus and FLAC output, MusicBrainz, AcoustID and original-release tags get the Vorbis names of Picard's tag mapping. Nomarr-managed tags are removed by the transcode, then the conversion workflow writes the song's nom: tags into the converted file itself and marks the song written so no second tag write is queued; the conversion record (source, re-acquire reason) is never written into the file. If the song's tags changed while it converted, the file holds stale tags, so the song is marked not-written and queued for a tag write instead. A library whose write mode is none is not converted. A source whose cover art cannot be read fails for that song and keeps its original file.

Serves:

- [Slow work never holds a database transaction open](requirements.md#20261222-030520-slow-work-never-holds-a-database-transaction-open)
- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/unit/components/conversion/test_format_policy_comp.py`
- `tests/unit/components/conversion/test_transcode_comp.py`
- `tests/unit/facades/test_format_conversion_facade.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261221-061019-format-curation-offers-a-bounded-dry-run-plan-and-explicit-conversion-co"></a>

## Format curation offers a bounded dry-run plan and explicit conversion control

Specification `20261221-061019-format-curation-offers-a-bounded-dry-run-plan-and-explicit-conversion-co`, version 4

The format-curation interface must let an administrator inspect a library or folder-scoped conversion plan before execution, including aggregate counts/size estimates, grouped source/action reasons, and a bounded list of example files with truncation indicated. Starting conversion must be an explicit background operation, and the UI must expose progress and terminal status rather than implying completion from request acceptance. Planning must not open or modify audio files.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/unit/components/conversion/test_format_policy_comp.py`

<a id="20261221-012441-genre-curation-lists-unanimous-fixes-first-with-60-voters-on-both-sides"></a>

## Genre curation lists unanimous fixes first

Specification `20261221-012441-genre-curation-lists-unanimous-fixes-first-with-60-voters-on-both-sides`, version 4

The genre sound check lets each song's nearest sound neighbours that carry genres vote: a fixed number of voters (a constant in nomarr/helpers/constants) for adding a genre and the same number for removing one, found among a fixed number of nearest neighbours (also a constant). A fix is unanimous when all voters exist and agree completely: none of them keep a genre being removed, or all of them carry a genre being added (for an album, every song's voters). Unanimous fixes list before all others, however few songs they touch; the rest keep their previous order.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce"></a>

## Genre curation suggests fixes and changes genres only when the user accepts one

Intent `20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce`, version 1

Accepted fixes go through the normal tag-write path.

Served by:

- [Genre curation lists unanimous fixes first](curate.md#20261221-012441-genre-curation-lists-unanimous-fixes-first-with-60-voters-on-both-sides)
- [Curate answers from its last reading and checks each page against the tags as they are now](curate.md#20261221-042037-curate-answers-from-its-last-reading-and-checks-each-page-against-the-ta)
- [Genre tags are grouped into configured families deterministically](playlists.md#20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically)
- [Sound-based genre curation derives ranked suggestions from stored neighbours](curate.md#20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb)
- [A genre's article is the first Wikidata result described as music](curate.md#20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music)
- [A song whose voters lack a genre family gets every genre of that family as a remove fix](curate.md#20261221-073412-a-song-whose-voters-lack-a-genre-family-gets-every-genre-of-that-family-)
- [Add fixes are genres the voters tell that the song lacks, never respellings](curate.md#20261221-073412-add-fixes-are-genres-the-voters-tell-that-the-song-lacks-never-respellin)
- [Dismissing a suggestion removes it from the list into a dismissed view and undo restores it](curate.md#20261221-073412-dismissing-a-suggestion-removes-it-from-the-list-into-a-dismissed-view-a)
- [Fixes shared by songs of an album are offered once for the album](curate.md#20261221-073412-fixes-shared-by-songs-of-an-album-are-offered-once-for-the-album)
- [Keep is stored per family, value or song and is reversible](curate.md#20261221-073412-keep-is-stored-per-family-value-or-song-and-is-reversible)
- [The explanation is cached and an unreachable answer is retried later](curate.md#20261221-073412-the-explanation-is-cached-and-an-unreachable-answer-is-retried-after-ten)
- [The genre sound check lists small genres fewest songs first with the genres their voters tell](curate.md#20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen)
- [One genre suggestion list holds adds and removes and filters by direction and family](curate.md#20261221-102103-one-genre-suggestion-list-holds-adds-and-removes-and-filters-by-directio)
- [Songs without an album never share a genre fix](curate.md#20261224-111124-songs-without-an-album-never-share-a-genre-fix)

<a id="20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-"></a>

## Hydration reads nothing from a file's Nomarr namespace, and keeps the tags Nomarr's owners wrote

Specification `20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-`, version 2

Reading a file into the database imports its external tags (artist, album, ISRC and the rest) as ordinary tags and nothing from the file's Nomarr namespace: mood tiers, head scores and the version tag are projections and are never read back. Rehydrating a song replaces its external tags and leaves the mood tiers and head scores the owner wrote in place.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/integration/test_song_hydration_pg.py`
- `tests/unit/components/tagging/test_isrc_source_metadata.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/services/test_tag_extraction_worker.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-073412-keep-is-stored-per-family-value-or-song-and-is-reversible"></a>

## Keep is stored per family, value or song and is reversible

Specification `20261221-073412-keep-is-stored-per-family-value-or-song-and-is-reversible`, version 3

"Keep" is stored per family, per value or per song (a whole small genre value can be kept without listing songs), reports how many keys changed (already-kept ones count zero) and is reversible; an older per-family keep still hides that family's removals until dismissal is undone, which drops those keeps.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro"></a>

## Keeping both copies is remembered per pair and a new copy brings the group back

Specification `20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro`, version 1

When the user keeps all songs of a group, every pair among them is stored as reviewed; a group whose every pair is reviewed is not listed and is counted as reviewed. A song added to the group has unreviewed pairs, so the group is listed again. Pairs go with either song when it is removed, and show again can forget them.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/characterization/test_duplicates_pg.py`
- `tests/unit/components/library/test_duplicate_groups_comp.py`

<a id="20261224-111040-leaving-curate-sends-a-change-that-waits-in-its-undo-window"></a>

## Leaving Curate sends a change that waits in its undo window

Intent `20261224-111040-leaving-curate-sends-a-change-that-waits-in-its-undo-window`, version 1

Leaving Curate while a change waits in its undo window sends it.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Proven by:

- `ui/src/areas/curate/undo.test.tsx`

<a id="20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e"></a>

## Library tag files are projections reconciled from database truth by an explicit write mode

Specification `20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e`, version 5

The database's Nomarr tags are the source of truth and audio-file tags are projections controlled per library. User curation edits (rename, merge, split, and per-file relation replacement) must update the database graph first and remain pending until an explicit commit operation reconciles affected files; curation must relink existing song edges idempotently, avoid duplicate target edges, preserve unaffected relations, and remove source tag definitions only when orphaned. A reconciliation operation must claim only files whose recorded projection state differs from the library's requested mode or current calibration state, then write one of three observable projections: `none` removes the Nomarr namespace, `minimal` writes only calibrated mood-tier tags, and `full` writes all available Nomarr tags. Without calibration, mood-tier tags and head scores are omitted rather than written as valid derived output. Successful writes record the mode and calibration state; failed writes release the claim, leave the file eligible for retry, and report failure without claiming reconciliation completed. Path validation and safe writing must prevent writes outside the owning library or partial audio replacement. The web curation surface must expose bounded tag-value and song pagination, and pending work must be observable and committable without blocking the request.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/characterization/test_issue_192_write_mode_transition.py`
- `tests/characterization/test_tag_write_terminal_failure.py`
- `tests/unit/components/library/test_reconciliation_comp.py`
- `tests/unit/components/tagging/test_tag_write_comp.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/services/domain/test_tagging_svc_query.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261224-111040-lidarr-is-told-about-each-file-that-removing-duplicates-deletes"></a>

## Lidarr is told about each file that removing duplicates deletes

Intent `20261224-111040-lidarr-is-told-about-each-file-that-removing-duplicates-deletes`, version 1

Lidarr is told about each file that removing duplicates really deleted, and about no other.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)
- [Files Nomarr renames or replaces are reported to Lidarr, and a Lidarr outage never holds a conversion](requirements.md#20261223-055551-files-nomarr-renames-or-replaces-are-reported-to-lidarr-and-a-lidarr-out)

Proven by:

- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261224-111124-lidarr-is-told-folders-by-the-path-it-sees-them-under"></a>

## Lidarr is told folders by the path it sees them under

Specification `20261224-111124-lidarr-is-told-folders-by-the-path-it-sees-them-under`, version 1

A folder is sent to Lidarr under Lidarr's own path for it, translated by the configured path map.

Serves:

- [Files Nomarr renames or replaces are reported to Lidarr, and a Lidarr outage never holds a conversion](requirements.md#20261223-055551-files-nomarr-renames-or-replaces-are-reported-to-lidarr-and-a-lidarr-out)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_notice_comp.py`

<a id="20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check"></a>

## Lidarr settings: five keys, a sealed and redacted API key, an address checked before use, and a connection test

Specification `20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check`, version 3

Settings holds five keys for the connection: lidarr_enabled (false by default), lidarr_url, lidarr_api_key, lidarr_path_map and lidarr_add_artists (false by default). lidarr_api_key is a sensitive setting: stored sealed like Nomarr's other secrets, returned to the web as null, and sent to Lidarr only in the X-Api-Key header, never in a URL, a log line or an error message. The address must be a plain http(s) URL without credentials. lidarr_path_map is a comma-separated list of lidarr:nomarr absolute path prefix pairs, and an entry that is not such a pair is refused with the entry named. POST /api/web/lidarr/test asks Lidarr for its status and root folders with the saved values and answers ok or a message that names the cause (not reachable, key refused, no root folder) without the key. GET /api/web/lidarr/status says whether the connection is on and complete, how many changed folders wait, and the last error.

Serves:

- [Settings secrets Nomarr must use are stored encrypted, with the key outside the database](requirements.md#20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi)
- [Lidarr is an optional connection that is off until the user turns it on](requirements.md#20261223-055551-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_client_comp.py`
- `tests/unit/facades/test_lidarr.py`

<a id="20261221-073412-manual-tag-writes-take-an-explicit-overwrite-decision-of-none-files-or-d"></a>

## Manual tag writes take an explicit overwrite decision of none, files or database in the JSON body only

Specification `20261221-073412-manual-tag-writes-take-an-explicit-overwrite-decision-of-none-files-or-d`, version 3

Manual tag writes (the write-tag endpoint and the curation commit) take an explicit overwrite decision of none, files or database in the JSON body only; absent means none; a value outside those three, a non-object, null or malformed body, a query-string overwrite, or a body that conflicts with the query is refused with 422 before the library is resolved or any write is dispatched; the accepted mode is echoed as requested_mode and passed to the writer.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A file another app changed keeps that app's edits unless the request's overwrite decision chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`

<a id="20261221-073410-mood-labels-are-stored-in-three-inclusive-tiers"></a>

## Mood labels are stored in three inclusive tiers

Specification `20261221-073410-mood-labels-are-stored-in-three-inclusive-tiers`, version 3

Mood labels are stored in three Nomarr-namespace tags, nom:mood-strict, nom:mood-regular and nom:mood-loose, each a sorted list. A high-tier output goes into strict, regular and loose; a medium-tier output into regular and loose only (each looser tier contains every stronger one). Head outputs without a tier contribute nothing; with no tiered output there are no mood tags (none, not an empty set), and no mood tags at all clears all three; a tier with no moods is stored empty.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)
- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/components/tagging/test_tagging_aggregation_comp.py`

<a id="20261221-073410-mood-tier-values-are-trimmed-deduplicated-and-always-fully-represented"></a>

## Mood tier values are trimmed, deduplicated and always fully represented

Specification `20261221-073410-mood-tier-values-are-trimmed-deduplicated-and-always-fully-represented`, version 3

A mood replacement takes the song locator and three tier lists (nom:mood-strict, nom:mood-regular, nom:mood-loose). Tier values are trimmed, blanks rejected, repeats collapsed, and all three tiers are always represented (an empty or absent tier clears its prior values).

Serves:

- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_contract.py`

<a id="20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain"></a>

## Nomarr writes namespaced tags in the native format of each audio container

Specification `20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain`, version 2

When tagging succeeds, Nomarr must write every generated key under exactly one configured namespace and preserve numeric precision and structured/list values. MP3 output uses ID3 text frames, MP4-family output uses iTunes freeform atoms, and FLAC/OGG/Opus output uses native Vorbis comments. Overwrite mode removes only existing tags in Nomarr's namespace; it must not remove unrelated metadata. Multi-value string tags remain multiple native values where the container supports them, and a key already carrying the namespace must not receive it twice. Unsupported audio extensions and metadata write failures must be reported as failures rather than silently producing partial success.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/unit/components/tagging/test_tagging_reader_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/workflows/library/test_file_tags_io_wf.py`

<a id="20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi"></a>

## Nomarr's file tags use short names that other music apps can show and filter on

Intent `20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi`, version 1

Every tag Nomarr writes into an audio file is named for what it means (a head's label, a mood tier, the ISRC), not for the model build that produced it. Navidrome's custom-tag configuration and smart-playlist fields use the same names, so the file, the configuration and the playlists agree.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Served by:

- [A head's score is written to files as nom:{label}, with the backbone appended only when two registered heads share a label](curate.md#20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append)
- [A head score is the head output's calibrated score, and a head output without calibration gets no score](analysis.md#20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit)

Proven by:

- `tests/unit/components/tagging/test_tag_write_plan_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/helpers/test_tag_key_mapping.py`
- `tests/unit/workflows/navidrome/test_filter_engine_wf.py`
- `tests/unit/workflows/navidrome/test_generate_navidrome_config_wf.py`
- `tests/unit/workflows/navidrome/test_generate_smart_playlist_wf.py`

<a id="20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value"></a>

## Numeric tag search orders songs by closeness to a target value

Specification `20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value`, version 3

With a numeric target the search orders songs by the absolute distance of their tag value to the target: one result per song using its closest tag (ties by tag id, then songs by song id), values that are not numeric are never matched or coerced, paging happens in SQL and is stable, an offset past the end gives an empty page, and the separate count is the number of distinct songs with a numeric value for that key, uncapped (matches beyond 1,000 are all found and counted).

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Song listings and tag searches return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)

Proven by:

- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261221-102103-one-genre-suggestion-list-holds-adds-and-removes-and-filters-by-directio"></a>

## One genre suggestion list holds adds and removes and filters by direction and family

Specification `20261221-102103-one-genre-suggestion-list-holds-adds-and-removes-and-filters-by-directio`, version 2

The genre suggestion list holds genres to add and genres to remove together. The direction filter keeps only adds or only removes; the family filter keeps only suggestions whose genre belongs to that family.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table"></a>

## Opposing mood labels are derived from the known-models table and the weaker side is suppressed

Specification `20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table`, version 3

Labels that are the two classes of one known head ("Has vocals"/"Instrumental only", "Atmospheric"/"Captivating") are opponents derived from the known-models table (OPPONENT_MAP); aggregation suppresses the weaker side of each opposing pair.

Serves:

- [A song carries at most one side of each opposing mood pair](curate.md#20261222-034755-a-song-carries-at-most-one-side-of-each-opposing-mood-pair)
- [Only fully configured, registered ML heads tag songs](analysis.md#20261222-034755-only-fully-configured-registered-ml-heads-tag-songs)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_known_models_comp.py`

<a id="20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation"></a>

## Orphaned tag cleanup deletes only tag definitions no song uses

Specification `20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation`, version 5

The maintenance action deletes every tag definition that no song carries and reports how many it found and deleted. A definition any song still carries is never deleted, so the cleanup is safe by design and has no preview mode.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [Every operation that changes data reports what it changed](requirements.md#20261221-173300-every-operation-that-changes-data-reports-what-it-changed)

Proven by:

- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/workflows/library/test_cleanup_orphaned_tags_wf.py`

<a id="20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a"></a>

## Re-acquire asks Lidarr for the song's album, grabs one lossless release, and leaves quality profiles alone

Specification `20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a`, version 7

Songs sent from Curate's re-acquire list are worked on in the background, from a stored line. Songs are grouped by Lidarr album. For each album not already queued in Lidarr or already grabbed by an earlier request, Nomarr runs Lidarr's interactive search, picks the usable lossless release that is the edition on disk (a release is usable when it is FLAC, FLAC 24bit, ALAC or ALAC 24bit, is downloadable, is not a discography, and its only rejections are 'the profile does not allow upgrades' or 'existing files'), and posts the grab by guid and indexer, as Lidarr's own 'download anyway' does. The edition on disk is the one selected in Lidarr; when its playing time is missing there, that of an edition with as many tracks is used. A release's playing time is worked out from the size of its MP3-320 (else MP3-128) listing on the same release page. A release is that edition when its album title contains or is contained in the album's title and its playing time is within 20 seconds of the edition's. Only when no release fits by playing time is one taken whose playing time, or the edition's, is not known. Among several, the title closest to 'artist - edition' wins, then the smaller one. When usable lossless releases exist but none is that edition, nothing is grabbed. Searches are 15 seconds apart. Each song records one outcome: grabbed (with the release title), queued, no_lossless, other_edition (with the number of lossless releases found and the edition wanted), not_in_lidarr, artist_added, matched (Lidarr was told which song the file is), dropped (Lidarr no longer has the download and the file is unchanged), changed (the file is no longer the one last scanned) or failed (with the reason). no_lossless says whether the search found nothing, only other albums or only lossy releases, or why Lidarr ruled the lossless one out. not_in_lidarr says whether Lidarr lacks the artist or why the file is not matched, and that nothing was searched. The song stays on the re-acquire list until its file is replaced and rescanned or it is dismissed; a request whose song is no longer flagged is forgotten.

Serves:

- [A song flagged for re-acquiring can be sent to Lidarr in one action, without loosening Lidarr's profiles](requirements.md#20261223-055551-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`
- `tests/unit/components/lidarr/test_lidarr_release_comp.py`
- `tests/unit/facades/test_lidarr.py`
- `tests/unit/services/test_lidarr_svc.py`

<a id="20261221-073412-reading-removing-or-writing-nomarr-tags-on-an-unusable-file-is-refused"></a>

## Reading, removing or writing Nomarr tags on an unusable file is refused

Specification `20261221-073412-reading-removing-or-writing-nomarr-tags-on-an-unusable-file-is-refused`, version 3

Reading, removing or writing Nomarr-namespace tags on a file whose path is not valid (missing on disk) is refused with a ValueError; a file with an unsupported extension, or one the tag library cannot load, is refused with a RuntimeError, never reported as "no tags".

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/unit/components/tagging/test_tagging_reader_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/workflows/library/test_file_tags_io_wf.py`

<a id="20261221-073411-removing-a-tag-value-from-chosen-songs-keeps-the-other-values-and-rewrit"></a>

## Removing a tag value from chosen songs keeps the other values

Specification `20261221-073411-removing-a-tag-value-from-chosen-songs-keeps-the-other-values-and-rewrit`, version 2

Remove takes one value off each chosen song and keeps the others; the result counts songs removed from.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t"></a>

## Removing duplicates deletes only the files the user named from a group that still stands

Specification `20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t`, version 4

A removal names the song to keep and the songs to remove. It is refused unless the kept song is not among those removed and all of them are in one duplicate group with it at that moment; refused when a library involved is set not to change files; and refused with a conflict while that library scans or writes tags. For each song the file is deleted and then its record. A file that cannot be deleted keeps its record and is reported with the reason; so is a file that is already gone, whose record the next scan removes. The kept song is never touched. A fingerprint match ties a file to the kept one only when their lengths are known and differ by at most 2 seconds, the same rule the list uses; a match by vectors alone also needs the same title, as in the list.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/characterization/test_duplicates_pg.py`
- `tests/unit/facades/test_duplicates_facade.py`
- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261224-111039-removing-duplicates-never-deletes-the-last-copy"></a>

## Removing duplicates never deletes the last copy

Intent `20261224-111039-removing-duplicates-never-deletes-the-last-copy`, version 1

A duplicate is deleted only while the kept file still exists; this is checked again before each deletion.

Serves:

- [Duplicate songs are found from evidence and removed only by the user's choice](requirements.md#20261223-054046-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261221-073411-removing-song-tags-deletes-tag-definitions-that-no-song-references"></a>

## Removing song tags deletes tag definitions that no song references

Specification `20261221-073411-removing-song-tags-deletes-tag-definitions-that-no-song-references`, version 2

Removing song tags (all of a song's tags, or specific tag identities including ones that do not resolve) removes the assignments and then runs orphan cleanup, so a tag definition that no song references is deleted.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)

Proven by:

- `tests/unit/persistence/api/test_facade_regression.py`

<a id="20261221-073410-rename-merge-and-split-on-a-tag-that-does-not-exist-raise-not-found-and-"></a>

## Rename, merge and split on a tag that does not exist raise not-found

Specification `20261221-073410-rename-merge-and-split-on-a-tag-that-does-not-exist-raise-not-found-and-`, version 2

Rename, merge and split on a tag that does not exist raise a not-found error (ValueError at the facade) before creating the target or relinking. Relinking when the source tag is absent moves 0, skips 0, orphans 0 and creates no target.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-"></a>

## Renaming, merging, splitting or removing an artist in Curate also changes the same value of artists

Specification `20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-`, version 1

A file carries both artist and artists. The four Curate operations on an artist apply to the same value of artists on the same songs, so a tag write does not put the old name back.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t"></a>

## Sending a song Lidarr has not matched confirms Lidarr's own guess when title and length say it is the same song

Specification `20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t`, version 1

When a sent song's artist is in Lidarr and has no scan pending, but Lidarr has no track file for the song, Nomarr asks Lidarr's manual import what it takes the unmatched files of the song's folder for. The guess for a file is confirmed when it names one song of the folder's artist that has no file in Lidarr yet, the song's title is the same, and its length is within 5 seconds. Text in brackets, guests ('feat.') and text after a spaced dash don't count in the title comparison; when either length is unknown the whole titles have to agree. The album may be another one than the file's tags name: a wrong album costs an extra download, a wrong song would replace the file with something else. A guess is not confirmed when Lidarr has files of that album from another edition, because confirming would switch the edition. The other files of the folder are confirmed too when their guesses pass the same test and belong to the same album and edition, so that the download replaces them as well; each song gets one file. Confirming changes Lidarr's record only: Nomarr never asks it to replace the files it has, and a file in the artist's folder is not moved. The song waits as matched, also across a restart, until Lidarr has no manual import queued or running, then goes back in line and is searched as usual. If Lidarr still has no file for it, the outcome is not_in_lidarr, and the guess is not confirmed again until songs are sent again. In every other case the outcome is not_in_lidarr with the reason: no album found, what Lidarr takes the file for, a second copy, or another edition.

Serves:

- [A song flagged for re-acquiring can be sent to Lidarr in one action, without loosening Lidarr's profiles](requirements.md#20261223-055551-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261224-024428-sending-a-song-to-lidarr-can-add-its-missing-artist-unmonitored-on-one-e"></a>

## Sending a song to Lidarr can add its missing artist, unmonitored, on one exact name match

Specification `20261224-024428-sending-a-song-to-lidarr-can-add-its-missing-artist-unmonitored-on-one-e`, version 3

With lidarr_add_artists on (off by default), sending a song whose artist Lidarr lacks adds that artist. The artist is the one the song's top folder under Lidarr's root folder is named after, compared without regard to case, accents' encoding or look-alike punctuation. It is added only when Lidarr's lookup gives exactly one artist of that name, Lidarr does not have that artist in another folder, and the folder is not shared by many artists (a compilations folder, or one Lidarr keeps artists inside). It is added at that folder with the root folder's default quality and metadata profiles, unmonitored, with no new releases monitored and no search for missing albums. In every other case nothing is added and the song's outcome says why. A busy lookup is tried three times; an artist that cannot be added fails only its own songs. The song then waits as artist_added, also across a restart, until Lidarr has no refresh of a new artist and no scan of that folder queued or running. After that the song goes back in line and is sent as usual, without adding an artist again: a lossless release is grabbed when Lidarr matched the file; when it did not, its guess is confirmed where that is possible. A song of an artist someone added in Lidarr by hand waits for the same scan, whatever the setting.

Serves:

- [A song flagged for re-acquiring can be sent to Lidarr in one action, without loosening Lidarr's profiles](requirements.md#20261223-055551-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261223-075510-setting-a-tag-on-a-song-replaces-that-tag-name-s-values-and-keeps-the-so"></a>

## Setting a tag on a song replaces that tag name's values and keeps the song's other tags

Specification `20261223-075510-setting-a-tag-on-a-song-replaces-that-tag-name-s-values-and-keeps-the-so`, version 1

Setting a song's tag (single or batch) writes exactly the requested values under that name, in the entry's own namespace; an empty value list removes only that name; every other tag the song has is kept as it was.

Proven by:

- `tests/unit/components/tagging/test_tag_write_comp.py`

<a id="20261221-011205-song-tags-read-back-in-the-order-they-were-written"></a>

## Song tags read back in the order they were written

Specification `20261221-011205-song-tags-read-back-in-the-order-they-were-written`, version 5

Reading a song's tags returns them in the order they were written, whether the song is read alone or in a batch with others. Two reads of the same unchanged song always list its tags in the same order.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/test_song_tag_order_pg.py`
- `tests/unit/components/library/test_song_tags_comp.py`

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
- `tests/unit/persistence/api/test_facade_contracts.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_facade_identity_bridge.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/persistence/mappers/test_song_tag_mapper.py`

<a id="20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-"></a>

## Songs sent to Lidarr wait in a stored line that is worked off one album at a time, with its state shown and a stop

Specification `20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-`, version 4

A whole re-acquire reason, or the songs of it matching the search, can be sent to Lidarr at once: every such song never sent, or whose last try did not work, is put in line; the button names that number and asks for confirmation. The line is stored, so it survives a restart, and songs a restart interrupted are taken up again first. It is worked off one album folder at a time: songs sent by hand first, then songs whose new artist Lidarr has scanned or whose match it has taken in, then the rest in the order sent, by path. The line stands still, with its songs left in it and the reason shown, while the connection is off or unusable, Lidarr cannot be asked, Lidarr has 40 or more albums in its download queue (a song sent by hand does not wait for that), or a search finds nothing because Lidarr has paused all its indexers; it is tried again after 60 seconds and goes on by itself. When a search finds nothing though no pause is reported, albums that should be found are searched too: the last album a search found something for, then the biggest album of each of the three artists with the most files in Lidarr, shared folders such as Various Artists left out. As soon as one is found, the song's album counts as not found; when none is, the line stands still for 15 minutes and says that the indexers and their logins need checking. Every search keeps the pause between searches. A song whose file is gone or differs in size or time from the last scan is not sent; its outcome is changed. Lidarr's list of artists is read at most every 15 minutes, and again after something was sent, an artist was added or a new artist's folder was scanned. A song recorded as grabbed or queued is checked against Lidarr's download queue every 2 minutes: when its album has been missing from the queue for an hour and none of the album's sent songs has a changed file, its outcome becomes dropped and it can be sent again; it is not sent again by itself. Time during which Lidarr could not be asked does not count towards the hour. Curate's re-acquire page shows how many songs and albums wait, the album being worked on, why the line stands still, how many songs have each outcome, and each song's outcome in its row, and updates while anything waits. Stop takes every waiting song out of line, including those waiting for Lidarr to scan a new artist or take in a match; the album being worked on is finished and downloads Lidarr has started go on.

Serves:

- [A song flagged for re-acquiring can be sent to Lidarr in one action, without loosening Lidarr's profiles](requirements.md#20261223-055551-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`
- `tests/unit/facades/test_lidarr.py`
- `tests/unit/services/test_lidarr_svc.py`
- `ui/src/areas/curate/Lidarr.test.tsx`

<a id="20261224-111124-songs-without-an-album-never-share-a-genre-fix"></a>

## Songs without an album never share a genre fix

Specification `20261224-111124-songs-without-an-album-never-share-a-genre-fix`, version 1

Songs without an album tag never share a fix; each is offered its own.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb"></a>

## Sound-based genre curation derives ranked suggestions from stored neighbours

Specification `20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb`, version 3

Genre sound curation builds suggestions from stored cold-vector cosine neighbours rather than rerunning model inference. Neighbours by the same artist do not vote and only genre-bearing neighbours vote. Add and remove suggestions are ranked by binomial surprise relative to genre and family prevalence. Suggestions and album-shared fixes are reviewable results. The sound-neighbour index can be rebuilt and cancelled, and is reported stale when its vector signature no longer matches the library. Typical-song examples for each genre rank songs by how many genre-bearing sound-neighbour voters carry the genre, with at most one example per artist; songs without an artist each count as distinct.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_sound_neighbour_comp.py`
- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261221-073410-split-and-rename-report-whether-a-target-tag-was-created-or-merged-into-"></a>

## Split and rename report whether a target tag was created or merged into an existing one

Specification `20261221-073410-split-and-rename-report-whether-a-target-tag-was-created-or-merged-into-`, version 2

Split reports the number moved and whether the target tag was newly created (false when the target is the source's own identity or already exists); rename reports merged-into-existing (true only when the target pre-existed) so the UI can say whether two values were folded together.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)

Proven by:

- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices"></a>

## Tag analytics computes bounded arbitrary-tag co-occurrence matrices

Specification `20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices`, version 4

The authenticated analytics API accepts two ordered sets of tag key/value specifications and returns a matrix whose row and column positions correspond to those input orders. The matrix entry is the number of songs carrying both the row tag and the column tag, including membership inside stored array-valued tags. Each axis is limited to a fixed maximum number of specifications (a constant in nomarr/helpers/constants); oversized input is bounded before computation rather than causing an unbounded query or matrix allocation. Empty axes and tags with no matches return a valid matrix with zero counts. A tag value matches the whole value exactly: 'happy' does not count songs tagged 'not happy'.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)
- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/pg_schema/test_tag_co_occurrence_pg.py`
- `tests/characterization/test_analytics_read_queries_pg.py`

<a id="20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-"></a>

## Tag comparison operators are evaluated in application code over a fixed set

Specification `20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-`, version 1

Tag comparison operators supplied by callers (equality, inequality, contains, not-contains, greater/less than and their or-equal forms) are evaluated in application code over that fixed set; an unrecognized operator falls back to equality instead of reaching SQL.

Serves:

- [Persistence binds values as SQL parameters and does not interpolate caller-controlled SQL](requirements.md#20261221-061056-persistence-binds-values-as-sql-parameters-and-does-not-interpolate-call)

Proven by:

- `tests/unit/components/tagging/test_tag_query_comp.py`

<a id="20261221-061057-tag-curation-keeps-the-user-s-selection-and-reports-failed-mutations"></a>

## Tag curation keeps the user's selection and reports failed mutations

Specification `20261221-061057-tag-curation-keeps-the-user-s-selection-and-reports-failed-mutations`, version 4

The tag-curation UI shall keep the selected tag values while the user changes the search prefix (clearing them when the tag name changes or after a successful merge), and report mutation failures (rename, merge, split, remove, per-song edits) in the UI. Successful actions refresh the affected curation data, and a failed action shall not silently appear successful or leave the editor showing state the server did not accept.

Serves:

- [The UI shows only the result for the current inputs](interface.md#20261222-034755-the-ui-shows-only-the-result-for-the-current-inputs)

<a id="20261223-194624-tag-extraction-waits-out-database-and-library-outages-and-marks-a-song-e"></a>

## Tag extraction waits out database and library outages and marks a song errored only for the song's own fault

Specification `20261223-194624-tag-extraction-waits-out-database-and-library-outages-and-marks-a-song-e`, version 1

The tag extraction thread keeps running until the application stops. After a database fault, an unavailable library folder or a run of failed songs it backs off and retries. A song is marked errored when its file cannot be parsed, or cannot be read while its library folder is available.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/services/test_tag_extraction_batching.py`

<a id="20261221-073410-tag-search-returns-songs-by-exact-value-or-substring-with-a-count"></a>

## Tag search returns songs by exact value or substring with a count

Specification `20261221-073410-tag-search-returns-songs-by-exact-value-or-substring-with-a-count`, version 4

Searching songs by a tag key and a text value returns exact matches within the tag's namespace together with a count; a contains search matches substrings.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Song listings and tag searches return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)

Proven by:

- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s"></a>

## Tag values use one canonical domain representation with explicit empty state

Specification `20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s`, version 3

Tag values crossing Nomarr layers must use the canonical `Tag`/`Tags` domain value objects: a tag has a non-empty name and one or more scalar values, and a collection is non-empty, merges duplicate names, removes duplicate values without conflating different scalar types, and sorts names deterministically. Absence of matching tags is represented as `None`, not as an empty `Tags`. Persistence rows are translated at the persistence boundary, while the library/API tag projection uses its own `FileTag` contract; neither boundary exposes persistence identifiers or row-shaped objects as domain tags.

Serves:

- [Callers speak domain entities; persistence internals stay hidden](requirements.md#20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden)

Proven by:

- `tests/unit/components/library/test_song_tags_comp.py`
- `tests/unit/components/tagging/test_tag_query_comp.py`
- `tests/unit/components/tagging/test_tagging_reader_comp.py`
- `tests/unit/helpers/dataclasses/test_tags_dataclass.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/api/test_library_db.py`

<a id="20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely"></a>

## Tag writes go through a temporary copy that is probed for audio properties and swapped in with an atomic rename

Specification `20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely`, version 4

A tag write goes to a temporary copy of the original in the same directory; before replacement the copy is probed (header read) for duration within one second, sample rate and channel count, and the write aborts if the original changed since the caller read it. Replacement uses an atomic rename. Backup and temp files end in .nomarr-bak and .nomarr-tmp so the scanner never ingests them; pre-existing backups or temps are never overwritten or restored and a collision fails the write.

Serves:

- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)

Proven by:

- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-061005-tag-value-lists-are-returned-most-used-first-ordered-before-pagination"></a>

## Tag-value lists are returned most-used first, ordered before pagination

Specification `20261221-061005-tag-value-lists-are-returned-most-used-first-ordered-before-pagination`, version 2

Listing the values of a tag name (for example genre) orders them by how many songs carry each value, most used first, and applies the offset and limit after that ordering, so any page is a slice of the usage ranking.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-"></a>

## The audio fingerprint of a file changed by another app is compared once per change

Specification `20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-`, version 3

When the safe write finds a file changed since the scan, Nomarr compares the audio fingerprint once per change (an absent or uncomputable fingerprint is indeterminate and stays pending); an unchanged external change keeps its verdict and is not decoded again.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [A file another app changed keeps that app's edits unless the request's overwrite decision chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-073412-the-explanation-is-cached-and-an-unreachable-answer-is-retried-after-ten"></a>

## The explanation is cached and an unreachable answer is retried later

Specification `20261221-073412-the-explanation-is-cached-and-an-unreachable-answer-is-retried-after-ten`, version 4

The explanation is fetched once and cached; when Wikipedia is unreachable the answer says so (state unavailable), is stored as unavailable and asked again after the retry delay (a constant in nomarr/helpers/constants) rather than caching "no article"; the answer also carries the genre's family, song count and example songs (at most one per artist).

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen"></a>

## The genre sound check lists small genres fewest songs first with the genres their voters tell

Specification `20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen`, version 3

Genres carried by few songs are listed fewest songs first (paged, total reported), each with the genres its songs' voters tell (scored against how common each genre is, never the genre itself) and its families; a small genre expands to its songs, each with its own voters (a song missing from the sound index is listed with zero voters); a kept small genre stops being listed and the kept view lists only the kept ones; the include filter applies before paging so totals and pages agree.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261223-084721-the-tag-extraction-worker-hydrates-the-songs-it-extracted-together-in-bo"></a>

## The tag extraction worker hydrates the songs it extracted together, in bounded batches

Specification `20261223-084721-the-tag-extraction-worker-hydrates-the-songs-it-extracted-together-in-bo`, version 1

The tag extraction worker claims songs one at a time, extracts each song's audio metadata on its own, and hydrates the extracted songs together through hydrate_songs_batch, one transaction per batch. A batch is written at once when no more song is claimable, when it holds the batch size, when the maximum wait has passed since its first song was claimed, and on stop or pause; a pause is acknowledged only after the batch in hand is written, and a single new song never waits for a batch to fill. The claims of the songs in the batch are held until the batch is written and then released together. When a batch does not commit, its songs are hydrated one at a time and only the songs that still fail are marked errored; an extraction error marks only its own song. A lifecycle conflict defers the whole batch with back-off: no song is marked errored, the claims are released, and one song is read as a probe until a write succeeds.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/test_tag_batch_hydration_pg.py`
- `tests/unit/components/library/test_metadata_extraction_reads.py`
- `tests/unit/services/test_tag_extraction_batching.py`

<a id="20261223-194624-track-and-disc-numbers-are-read-from-every-container-as-number-or-number"></a>

## Track and disc numbers are read from every container as number or number/total

Specification `20261223-194624-track-and-disc-numbers-are-read-from-every-container-as-number-or-number`, version 1

MP3, MP4 and Vorbis files give the same form; the number/total pairs in MP4 files are read as numbers, so the song's track number is set.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/components/tagging/test_tag_normalization_comp.py`

<a id="20261223-084721-validating-a-scanned-or-claimed-file-s-path-against-its-own-library-read"></a>

## Validating a scanned or claimed file's path against its own library reads no library list from the database

Specification `20261223-084721-validating-a-scanned-or-claimed-file-s-path-against-its-own-library-read`, version 1

A library scan validates every file in a folder against the library being scanned, canonicalising that library's root once per folder. The ML workflow and the tag extraction worker validate a claimed song's path against the library carried in the song's identity. None of them reads the library list per file. Only a song without an identity, or a path the identity's library does not contain, falls back to the full library lookup, which finds the most specific containing root.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/test_path_lookups_pg.py`

<a id="20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-"></a>

## When another app changed only a file's tags, the external-change setting decides what happens

Specification `20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-`, version 4

When another app has changed a file but its audio fingerprint is the same (only its tags changed), the library's external-change setting decides: none leaves the file and Nomarr alone; files puts Nomarr's tags back on the file, after re-reading the file as it is now; database reads the file's tags into Nomarr, reported as done only once they are saved.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [A file another app changed keeps that app's edits unless the request's overwrite decision chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261222-215446-while-the-sound-index-updates-songs-it-does-not-hold-read-as-waiting-for"></a>

## While the sound index updates, songs it does not hold read as waiting for it, and the lists reload when it finishes

Specification `20261222-215446-while-the-sound-index-updates-songs-it-does-not-hold-read-as-waiting-for`, version 1

In Curate's sound check, a song or genre with no sound comparison reads 'Not analysed yet' only when the sound index is up to date; while it is building, stale or failed, it reads 'Waiting for the sound index to finish updating.' When the index becomes up to date, however the update was started, the sound check's lists are read again. The update's progress is shown once: the Advanced 'Sound index' section shows the index state and rebuild only when no update is in progress.

<a id="20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import"></a>

## With a different fingerprint the song is replaced by a re-import

Specification `20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import`, version 5

Different fingerprint, found by the tag writer in a file changed since the last scan or by a scan in the changed file of a song flagged for re-acquiring: the song is replaced by a re-import (staged and applied later when a stage is supplied; failure of an immediate replacement is failed, not success), and replacement is reported as recovery but not as a physical tag write. The replacement row is built from the file's scan snapshot, so it is scanned from the start, in the same transaction as its insert; it owes hydration, processing and a tag write like any new song.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [A file another app changed keeps that app's edits unless the request's overwrite decision chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/characterization/pg_schema/test_song_reimport_scanned_pg.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except-"></a>

## With the Lidarr connection off nothing in the UI mentions Lidarr except Settings; with it on, Curate offers Send to Lidarr

Specification `20261223-055551-with-the-lidarr-connection-off-nothing-in-the-ui-mentions-lidarr-except-`, version 2

The UI asks GET /api/web/lidarr/status and shows Lidarr only where that says enabled and configured: a Send to Lidarr button on each row of Curate's re-acquire list, one for the selected rows, and the outcome of each sent song on its row. With the connection off or incomplete, Curate shows no Lidarr text, button, column or hint. Settings always carries the Lidarr card (on/off, address, API key as a never-shown secret, path mapping, Test connection), which is where the connection is turned on; the card reports what the connection did last (folders waiting, last error).

Serves:

- [Lidarr is an optional connection that is off until the user turns it on](requirements.md#20261223-055551-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on)

Proven by:

- `ui/src/areas/curate/Lidarr.test.tsx`
- `ui/src/areas/settings/Lidarr.test.tsx`
