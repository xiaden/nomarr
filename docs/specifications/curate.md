# Curate: tags, formats, duplicates, Lidarr

[All specifications](README.md)

<a id="20261225-230730-a-batch-is-written-when-full-when-it-has-waited-or-when-nothing-more-can"></a>

## A batch is written when full, when it has waited, or when nothing more can be claimed

Specification `20261225-230730-a-batch-is-written-when-full-when-it-has-waited-or-when-nothing-more-can`, version 1

A batch is written when it is full, when it has waited long enough or when no more song can be claimed, so a single new song never waits. A stop or a pause takes effect only after the batch in hand is written, and while writes are refused one song at a time is read as a probe.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)

Proven by:

- `tests/unit/services/test_tag_extraction_batching.py`

<a id="20261225-230613-a-batch-leaves-the-same-rows-as-hydrating-each-song-alone"></a>

## A batch leaves the same rows as hydrating each song alone

Intent `20261225-230613-a-batch-leaves-the-same-rows-as-hydrating-each-song-alone`, version 1

A batch leaves the same rows as hydrating each song alone.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Served by:

- [Songs are hydrated together, and one by one when the batch fails](curate.md#20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits)

Proven by:

- `tests/characterization/test_tag_batch_hydration_pg.py`

<a id="20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import"></a>

## A changed file with other audio becomes a new song

Specification `20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import`, version 6

When the fingerprint differs, everything Nomarr computed belongs to a recording that is gone. The song is replaced by a new record built from the file, in one transaction, and goes through reading, analysis and tag writing like any new song.

Serves:

- [A file another app changed keeps that app's edits unless the user chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-"></a>

## A changed file with the same audio only had its tags edited

Specification `20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-`, version 5

When the fingerprint is the same, the overwrite decision settles it: none leaves the file and Nomarr alone; files puts Nomarr's tags back on the file, after re-reading the file as it is now; database reads the file's tags into Nomarr.

Serves:

- [A file another app changed keeps that app's edits unless the user chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261224-131634-a-conversion-never-turns-a-file-into-something-worse-or-falsely-better"></a>

## A conversion never turns a file into something worse or falsely better

Intent `20261224-131634-a-conversion-never-turns-a-file-into-something-worse-or-falsely-better`, version 2

A file already in the target format is not encoded again, a lossy file is not converted to a lossless format, and the user's choices about lossy and low-bitrate files are followed.

Served by:

- [The conversion plan is worked out without opening audio files](curate.md#20261221-061019-format-curation-offers-a-bounded-dry-run-plan-and-explicit-conversion-co)
- [A converted song keeps a record of what it was made from](curate.md#20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-)

Proven by:

- `tests/unit/components/conversion/test_format_policy_comp.py`

<a id="20261224-131930-a-conversion-writes-the-nomarr-tags-into-the-new-file-itself"></a>

## A conversion writes the Nomarr tags into the new file itself

Specification `20261224-131930-a-conversion-writes-the-nomarr-tags-into-the-new-file-itself`, version 2

The new file would otherwise be written a second time right after it was made. When the song's tags changed while it converted, the file holds old tags and is queued for a write instead. The source's own nom: tags are not copied, because they may be older than the database.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)

Proven by:

- `tests/unit/components/conversion/test_transcode_comp.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261226-024250-a-converted-file-carries-a-note-of-what-it-was-made-from"></a>

## A converted file carries a note of what it was made from

Specification `20261226-024250-a-converted-file-carries-a-note-of-what-it-was-made-from`, version 1

Converting to Opus fills the range above the cut with made-up sound, so a converted file no longer shows for certain that its source was poor. The conversion writes the source's description into the new file as nom:conversionnote.

Serves:

- [The re-acquire list is rebuilt from the files themselves](curate.md#20261226-024246-the-re-acquire-list-is-rebuilt-from-the-files-themselves)

Proven by:

- `tests/unit/components/conversion/test_source_note.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv"></a>

## A converted file is decoded in full before it replaces the original

Specification `20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv`, version 13

An encoder can end without an error and leave a broken file, and so can writing tags or cover art. The check runs on the finished file, after its tags and cover art are in it: it must have the expected codec, last as long as the source within a tolerance, and its audio must decode without any ffmpeg error output. Only the audio is judged: a cover that ffmpeg cannot decode was already so in the source and does not stop the conversion, so ffmpeg is told not to look into the other streams while it opens the file. One message is not an error: the duplicate-timestamp note ("non monotonically increasing dts to muxer"), which appears for files that decode in full.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)
- [A converted file keeps the folder and the name of its source](curate.md#20261225-230643-a-converted-file-keeps-the-folder-and-the-name-of-its-source)

Proven by:

- `tests/unit/components/conversion/test_transcode_comp.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261225-230643-a-converted-file-keeps-the-folder-and-the-name-of-its-source"></a>

## A converted file keeps the folder and the name of its source

Intent `20261225-230643-a-converted-file-keeps-the-folder-and-the-name-of-its-source`, version 1

When a file is converted, it keeps the folder and the name of its source; only the extension changes.

Served by:

- [A restarted conversion leaves out the songs an earlier run finished](curate.md#20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted)
- [A converted file is decoded in full before it replaces the original](curate.md#20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv)
- [The record moves before the file is replaced when the new file has its source's name](curate.md#20261225-230726-the-record-moves-before-the-file-is-replaced-when-the-new-file-has-its-s)

Proven by:

- `tests/unit/components/conversion/test_format_policy_comp.py`

<a id="20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-"></a>

## A converted song keeps a record of what it was made from

Specification `20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-`, version 7

After a conversion the file no longer shows that it came from a poor source. The first source's description is stored once and stays through later conversions, and a source under the quality bars is marked for re-acquiring with a reason. The record belongs to that audio: when the file is replaced by another recording, the record goes.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A conversion never turns a file into something worse or falsely better](curate.md#20261224-131634-a-conversion-never-turns-a-file-into-something-worse-or-falsely-better)

Proven by:

- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `tests/unit/components/conversion/test_format_policy_comp.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes"></a>

## A destructive Curate change is sent only when its undo window closes

Intent `20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes`, version 2

The row leaves the list at once, but the change is sent only when the undo window closes. Undo means it is never sent. Leaving Curate while a change waits sends it.

Serves:

- [Each area of the UI has one job, and Home runs the whole pipeline](requirements.md#20261223-224229-each-area-of-the-ui-has-one-job-and-home-runs-the-whole-pipeline)

Served by:

- [A row that comes back to its list after its change was sent is shown again](curate.md#20261226-060352-a-row-that-comes-back-to-its-list-after-its-change-was-sent-is-shown-aga)

Proven by:

- `ui/src/areas/curate/undo.test.tsx`

<a id="20261226-024246-a-dismissed-song-stays-off-the-re-acquire-list-after-the-library-is-clea"></a>

## A dismissed song stays off the re-acquire list after the library is cleared

Intent `20261226-024246-a-dismissed-song-stays-off-the-re-acquire-list-after-the-library-is-clea`, version 1

Dismissing says that this copy is fine as it is, and that is a decision about the file. Scanning and analysing the same file again does not put it back on the list.

Served by:

- [Dismissing a song marks it dismissed in its note](curate.md#20261226-024250-dismissing-a-song-marks-it-dismissed-in-its-note)

Proven by:

- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `tests/unit/components/conversion/test_source_note.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261226-024250-a-drop-of-12-db-between-15-5-and-19-khz-counts-as-a-lost-top-end"></a>

## A drop of 12 dB between 15.5 and 19 kHz counts as a lost top end

Specification `20261226-024250-a-drop-of-12-db-between-15-5-and-19-khz-counts-as-a-lost-top-end`, version 2

The sharp wall an encoder leaves is gone after a conversion to Opus, but most of the drop is not. The level just below a frequency is compared with the level just above it. Among converted songs whose source is known, 12 dB found 427 of 430 made from a source that was cut and 4 of 500 made from a lossless one. Lo-fi music that is muffled on purpose may be flagged as well.

Serves:

- [A file that sounds worse than its format suggests is recognised and flagged for a better copy](curate.md#20261224-131634-a-file-that-sounds-worse-than-its-format-suggests-is-recognised-and-flag)

Proven by:

- `tests/unit/components/conversion/test_audio_probe_comp.py`

<a id="20261227-055036-a-failed-conversion-never-deletes-another-program-s-file"></a>

## A failed conversion never deletes another program's file

Specification `20261227-055036-a-failed-conversion-never-deletes-another-program-s-file`, version 1

The clean-up after a failed conversion deletes the converted file only while it is still the one Nomarr put there: a file another program put in its place is never deleted.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261225-230703-a-failed-lidarr-request-holds-up-no-other"></a>

## A failed Lidarr request holds up no other

Intent `20261225-230703-a-failed-lidarr-request-holds-up-no-other`, version 1

A request that fails holds up no other.

Served by:

- [Songs wait for Lidarr in a stored line that stands still when Lidarr cannot answer properly](curate.md#20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-)
- [A song whose file changed since the last scan is not sent to Lidarr](curate.md#20261225-230801-a-song-whose-file-changed-since-the-last-scan-is-not-sent-to-lidarr)
- [An album Lidarr has dropped can be sent again](curate.md#20261225-230801-an-album-lidarr-has-dropped-can-be-sent-again)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o"></a>

## A file another app changed keeps that app's edits unless the user chooses otherwise

Intent `20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o`, version 4

Edits another app made to an audio file are kept unless the request's explicit overwrite decision (none, files or database) says otherwise; the default keeps the file. The screen says which side wins and asks before files are written over. The decision applies until the library is scanned: a scan takes the tags of every changed file, and Curate edits not yet written to it are dropped. That is the safest default without a rule per field; someone who edits tags in several apps keeps watching off and scans by hand.

Serves:

- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)

Served by:

- [The audio of a file changed by another app is compared once per change](curate.md#20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-)
- [A changed file with other audio becomes a new song](curate.md#20261221-073412-with-a-different-fingerprint-the-song-is-replaced-by-a-re-import)
- [A changed file with the same audio only had its tags edited](curate.md#20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-)
- [A file whose fingerprint cannot be computed keeps waiting](curate.md#20261225-230745-a-file-whose-fingerprint-cannot-be-computed-keeps-waiting)
- [The overwrite decision is read only from the request body](curate.md#20261225-230750-the-overwrite-decision-is-read-only-from-the-request-body)

Proven by:

- `tests/integration/test_song_hydration_pg.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`

<a id="20261225-230735-a-file-counts-as-changed-for-a-tag-write-the-way-it-does-for-a-scan"></a>

## A file counts as changed for a tag write the way it does for a scan

Specification `20261225-230735-a-file-counts-as-changed-for-a-tag-write-the-way-it-does-for-a-scan`, version 1

The write stops when the original changed since the caller read it. Changed means the same as for a scan: another modified time or another size, also on the second try after the audio was recognised as the same.

Serves:

- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)

Proven by:

- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261226-060352-a-lossless-file-first-measured-in-a-folder-nomarr-sent-to-lidarr-is-lida"></a>

## A file first measured in a folder whose album Lidarr brought in is Lidarr's copy

Specification `20261226-060352-a-lossless-file-first-measured-in-a-folder-nomarr-sent-to-lidarr-is-lida`, version 2

Lidarr may give the new file another name, or convert it before Nomarr sees it, so neither the song's old path nor the file's format tells which copy it is. The folder does, and Nomarr only ever asks Lidarr for lossless releases. A file that was measured before the album was sent is not taken for the new copy. While the download may still be under way, only a lossless file is.

Serves:

- [A song leaves the re-acquire list when Lidarr's lossless copy is no better](curate.md#20261226-060350-a-song-leaves-the-re-acquire-list-when-lidarr-s-lossless-copy-is-no-bett)

Proven by:

- `tests/characterization/pg_schema/test_reacquire_albums_pg.py`
- `tests/unit/components/conversion/test_conversion_record.py`
- `tests/unit/components/conversion/test_format_policy_comp.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple"></a>

## A file that cannot be written is tried a few times and then left for a later run

Specification `20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple`, version 6

Each file gets a bounded number of attempts per run, only for failures that can pass. The count belongs to the run, so a later run starts fresh.

Serves:

- [A filesystem change comes before the database change that depends on it](requirements.md#20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it)
- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)
- [A song with changed tags is always queued for its file](analysis.md#20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file)

Proven by:

- `tests/characterization/test_tag_write_terminal_failure.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`

<a id="20261225-230712-a-file-that-changed-since-the-scan-is-not-deleted-on-old-evidence"></a>

## A file that changed since the scan is not deleted on old evidence

Intent `20261225-230712-a-file-that-changed-since-the-scan-is-not-deleted-on-old-evidence`, version 1

The evidence describes the files as they were scanned, so a file that changed since then proves nothing: a changed copy is not deleted, and when the kept file changed nothing is. Both are checked again right before each deletion.

Serves:

- [Removing duplicates never deletes the last copy](curate.md#20261224-111039-removing-duplicates-never-deletes-the-last-copy)
- [Nomarr removes, hides or merges a song only by the user's choice](curate.md#20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice)

Proven by:

- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261224-131634-a-file-that-sounds-worse-than-its-format-suggests-is-recognised-and-flag"></a>

## A file that sounds worse than its format suggests is recognised and flagged for a better copy

Intent `20261224-131634-a-file-that-sounds-worse-than-its-format-suggests-is-recognised-and-flag`, version 1

A lossless file made from a lossy copy looks perfect by its format and bitrate but has lost its top end. Nomarr tells it from a genuine recording by its sound and offers it for re-acquiring. A genuine lossless file, or a lossy file that keeps its top end, is not flagged.

Served by:

- [A lossy origin shows as a wall in the spectrum, not as missing treble](curate.md#20261224-131930-a-lossy-origin-shows-as-a-wall-in-the-spectrum-not-as-missing-treble)
- [A sample rate too low to hold the top end counts as a lossy source](curate.md#20261224-131930-a-sample-rate-too-low-to-hold-the-top-end-counts-as-a-lossy-source)
- [An Opus file is flagged by bitrate only when it averages well under the target](curate.md#20261224-131930-an-opus-file-is-flagged-by-bitrate-only-when-it-averages-well-under-the-)
- [A drop of 12 dB between 15.5 and 19 kHz counts as a lost top end](curate.md#20261226-024250-a-drop-of-12-db-between-15-5-and-19-khz-counts-as-a-lost-top-end)

Proven by:

- `tests/unit/components/conversion/test_format_policy_comp.py`
- `tests/unit/components/conversion/test_transcode_comp.py`

<a id="20261225-230745-a-file-whose-fingerprint-cannot-be-computed-keeps-waiting"></a>

## A file whose fingerprint cannot be computed keeps waiting

Specification `20261225-230745-a-file-whose-fingerprint-cannot-be-computed-keeps-waiting`, version 1

A fingerprint that cannot be computed leaves the file waiting.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [A file another app changed keeps that app's edits unless the user chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock"></a>

## A file write checks for a scan without taking a lock

Specification `20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock`, version 4

A lock on the library row for each file would make parallel writes queue on it. The job's own admission keeps scans out for its whole run, so the check per file is a plain read that ends its own transaction.

Serves:

- [Slow work never holds a database transaction open](requirements.md#20261222-030520-slow-work-never-holds-a-database-transaction-open)
- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](requirements.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/characterization/test_write_guard_takes_no_lock_pg.py`

<a id="20261225-230708-a-file-s-musicbrainz-ids-are-stored-as-ordinary-tags-of-the-song"></a>

## A file's MusicBrainz IDs are stored as ordinary tags of the song

Intent `20261225-230708-a-file-s-musicbrainz-ids-are-stored-as-ordinary-tags-of-the-song`, version 1

The MusicBrainz identifiers a file already carries are stored as ordinary tags on the song, the same way artist, album and ISRC are.

Proven by:

- `tests/unit/components/library/test_musicbrainz_ids_comp.py`

<a id="20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change"></a>

## A file's own field is rewritten only when its values differ from the database

Specification `20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change`, version 7

Splitting and joining a field that nobody edited would change it: strings such as "Rock; Artcore" or artists such as "Earth, Wind & Fire" stay as they are. Multi-valued fields compare in order. A field whose last value was removed is taken out of the file.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)

Proven by:

- `tests/unit/components/tagging/test_standard_tags_comp.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261225-230754-a-fingerprint-ties-two-songs-only-when-their-lengths-are-known-and-close"></a>

## A fingerprint ties two songs only when their lengths are known and close

Specification `20261225-230754-a-fingerprint-ties-two-songs-only-when-their-lengths-are-known-and-close`, version 1

A fingerprint covers only the first minute, which a radio edit and an extended mix can share, so it counts only when both lengths are known and differ by at most 2 seconds.

Serves:

- [Duplicate songs are found from evidence Nomarr can show](curate.md#20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/unit/components/library/test_duplicate_groups_comp.py`
- `tests/unit/facades/test_duplicates_facade.py`

<a id="20261221-073412-fixes-shared-by-songs-of-an-album-are-offered-once-for-the-album"></a>

## A fix that songs of an album share is offered once for the album

Specification `20261221-073412-fixes-shared-by-songs-of-an-album-are-offered-once-for-the-album`, version 5

Fixes two or more songs of an album share are offered once for the album, and the songs keep only fixes they alone have. Songs without an album tag never share a fix.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261225-230757-a-folder-lidarr-did-not-take-is-retried-after-a-delay-that-doubles-up-to"></a>

## A folder Lidarr did not take is retried after a delay that doubles up to one hour

Specification `20261225-230757-a-folder-lidarr-did-not-take-is-retried-after-a-delay-that-doubles-up-to`, version 1

A folder Lidarr did not take stays queued with its error and is retried after a delay that doubles up to one hour.

Serves:

- [Lidarr hears about every file a conversion or a removal of duplicates changes](curate.md#20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch)
- [An outage of Lidarr holds nothing up](curate.md#20261225-230713-an-outage-of-lidarr-holds-nothing-up)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`

<a id="20261225-230618-a-genre-whose-article-cannot-be-fetched-is-not-an-answer-of-no-article"></a>

## A genre whose article cannot be fetched is not an answer of no article

Intent `20261225-230618-a-genre-whose-article-cannot-be-fetched-is-not-an-answer-of-no-article`, version 1

When Wikipedia cannot be reached, that is not "no article": it is asked again later.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_wiki_comp.py`
- `tests/unit/facades/test_genre_sound.py`

<a id="20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music"></a>

## A genre's article is the first Wikidata result described as music

Specification `20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music`, version 5

The first result for "Rock" is the stone. If the bare name finds nothing musical the lookup asks again for "<name> music"; with still nothing the answer is no article. An answer is cached.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_wiki_comp.py`

<a id="20261225-230658-a-guess-is-not-confirmed-when-confirming-would-switch-the-edition-of-fil"></a>

## A guess is not confirmed when confirming would switch the edition of files Lidarr has

Intent `20261225-230658-a-guess-is-not-confirmed-when-confirming-would-switch-the-edition-of-fil`, version 1

A guess is not confirmed when Lidarr has files of that album from another edition, because confirming would switch the edition.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261225-230658-a-guess-that-lidarr-did-not-keep-is-not-confirmed-again-until-the-song-i"></a>

## A guess that Lidarr did not keep is not confirmed again until the song is sent again

Intent `20261225-230658-a-guess-that-lidarr-did-not-keep-is-not-confirmed-again-until-the-song-i`, version 1

A guess that Lidarr did not keep is not confirmed again until the song is sent again.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit"></a>

## A head output without calibration gets no score tag and no mood

Intent `20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit`, version 6

Raw model output looks like a score but means something else for every head, so it never reaches a file. The score tag is the head output's pooled raw stream rescaled with the calibration Nomarr ships for it; a head Nomarr ships none for gets no score tag and no mood.

Serves:

- [Nomarr's file tags use short names that other music apps can show and filter on](curate.md#20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi)
- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Proven by:

- `tests/unit/components/tagging/test_head_scores_from_outputs.py`

<a id="20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append"></a>

## A head's score is written to files as nom:{label}, with the backbone only when two heads share a label

Specification `20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append`, version 3

The database keeps each score under a versioned key of label, build, backbone and model. In a file that name would change with every model, so the file writer maps it to the label alone. When two registered heads share a label, both get nom:{label}_{backbone}.

Serves:

- [Nomarr's file tags use short names that other music apps can show and filter on](curate.md#20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi)

Proven by:

- `tests/unit/components/tagging/test_file_tag_names_comp.py`
- `tests/unit/components/tagging/test_head_scores_from_outputs.py`
- `tests/unit/components/tagging/test_tag_write_plan_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/helpers/test_tag_key_mapping.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`
- `tests/unit/workflows/navidrome/test_generate_navidrome_config_wf.py`

<a id="20261221-073412-keep-is-stored-per-family-value-or-song-and-is-reversible"></a>

## A kept genre is remembered for a family, a value or a song, and can be undone

Specification `20261221-073412-keep-is-stored-per-family-value-or-song-and-is-reversible`, version 4

A small genre can be kept as a whole without listing its songs. Undoing a dismissal also drops a keep that covers the whole family, since it would go on hiding the suggestion.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261225-230718-a-library-that-writes-no-tags-is-not-converted"></a>

## A library that writes no tags is not converted

Intent `20261225-230718-a-library-that-writes-no-tags-is-not-converted`, version 1

A library that writes no tags is not converted.

Serves:

- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)

Proven by:

- `tests/unit/facades/test_format_conversion_facade.py`

<a id="20261224-131930-a-lossy-origin-shows-as-a-wall-in-the-spectrum-not-as-missing-treble"></a>

## A lossy origin shows as a wall in the spectrum, not as missing treble

Specification `20261224-131930-a-lossy-origin-shows-as-a-wall-in-the-spectrum-not-as-missing-treble`, version 1

Asking how much treble a file has would flag recordings that are naturally dull. Encoders cut with a steep filter, so Nomarr looks for the steepest drop in the long-term spectrum of a minute from the middle of the song: at least 25 dB between neighbouring 500 Hz bands above 8 kHz, with nothing coming back above it. The top band is left out, because a resampler's own rolloff looks the same. A song too short or too quiet to judge has no wall.

Serves:

- [A file that sounds worse than its format suggests is recognised and flagged for a better copy](curate.md#20261224-131634-a-file-that-sounds-worse-than-its-format-suggests-is-recognised-and-flag)

Proven by:

- `tests/unit/components/conversion/test_transcode_comp.py`

<a id="20261225-230735-a-malformed-tag-token-is-answered-with-400-and-a-vanished-tag-with-404"></a>

## A malformed tag token is answered with 400 and a vanished tag with 404

Specification `20261225-230735-a-malformed-tag-token-is-answered-with-400-and-a-vanished-tag-with-404`, version 1

A malformed token is the caller's error (400) and changes nothing; a well-formed token for a tag that no longer exists is 404.

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/helpers/test_tag_handle_codec.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`

<a id="20261225-230754-a-member-unlike-the-suggested-copy-is-flagged-as-possibly-a-different-re"></a>

## A member unlike the suggested copy is flagged as possibly a different recording

Specification `20261225-230754-a-member-unlike-the-suggested-copy-is-flagged-as-possibly-a-different-re`, version 1

A member below 0.95 similarity to it is flagged as possibly a different recording.

Serves:

- [Nomarr removes, hides or merges a song only by the user's choice](curate.md#20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice)

Proven by:

- `tests/unit/components/library/test_duplicate_groups_comp.py`

<a id="20261224-024428-sending-a-song-to-lidarr-can-add-its-missing-artist-unmonitored-on-one-e"></a>

## A missing artist is added to Lidarr only on one exact name match, and unmonitored

Specification `20261224-024428-sending-a-song-to-lidarr-can-add-its-missing-artist-unmonitored-on-one-e`, version 6

The artist is the one the song's top folder is named after, compared without regard to case or look-alike punctuation. It is added only when Lidarr's lookup gives exactly one artist of that name, Lidarr does not have that artist in another folder, and the folder is not shared by many artists. It is added unmonitored, with no search for missing albums, so that sending one song does not make Lidarr fetch a discography.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261225-230754-a-removal-deletes-the-file-first-and-then-its-record"></a>

## A removal deletes the file first and then its record

Specification `20261225-230754-a-removal-deletes-the-file-first-and-then-its-record`, version 1

The file goes first and then its record, so a file that cannot be deleted keeps its record.

Serves:

- [Nomarr removes, hides or merges a song only by the user's choice](curate.md#20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice)

Proven by:

- `tests/characterization/test_duplicates_pg.py`

<a id="20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t"></a>

## A removal is checked again against the group as it is at that moment

Intent `20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t`, version 7

The list on the screen can be old. The kept song and the removed ones must still be in one duplicate group, and each removed song must match the kept one itself and not only through a third copy, or the removal is refused. It is also refused while the library scans or writes tags, and in a library that is set not to change files.

Serves:

- [Removing duplicates never deletes the last copy](curate.md#20261224-111039-removing-duplicates-never-deletes-the-last-copy)
- [Nomarr removes, hides or merges a song only by the user's choice](curate.md#20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice)

Proven by:

- `tests/unit/facades/test_duplicates_facade.py`

<a id="20261221-073412-add-fixes-are-genres-the-voters-tell-that-the-song-lacks-never-respellin"></a>

## A respelling of a genre the song already has is never offered as a new genre

Intent `20261221-073412-add-fixes-are-genres-the-voters-tell-that-the-song-lacks-never-respellin`, version 6

Hip Hop and Hip-Hop are one genre to a listener and two tags to a computer.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted"></a>

## A restarted conversion leaves out the songs an earlier run finished

Specification `20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted`, version 6

They are recognised from their record, before any file is opened. A file that is in the target format but was never assessed is still looked at once. When the target is AAC, a song recorded as ALAC is looked at again as well: both lie in .m4a files, and the record names the source, so it cannot tell an ALAC file that was left as it was from one that became AAC.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)
- [A converted file keeps the folder and the name of its source](curate.md#20261225-230643-a-converted-file-keeps-the-folder-and-the-name-of-its-source)

Proven by:

- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261226-060352-a-row-that-comes-back-to-its-list-after-its-change-was-sent-is-shown-aga"></a>

## A row that comes back to its list after its change was sent is shown again

Specification `20261226-060352-a-row-that-comes-back-to-its-list-after-its-change-was-sent-is-shown-aga`, version 1

A song that was rejected and then put back to review belongs in the list it left. Its row stays hidden only until the lists have been read again.

Serves:

- [A destructive Curate change is sent only when its undo window closes](curate.md#20261224-111040-a-destructive-curate-change-is-sent-only-when-its-undo-window-closes)

Proven by:

- `ui/src/areas/curate/undo.test.tsx`

<a id="20261225-230730-a-run-that-leaves-files-behind-ends-as-partial-and-delays-the-navidrome-"></a>

## A run that leaves files behind ends as partial and delays the Navidrome rescan

Specification `20261225-230730-a-run-that-leaves-files-behind-ends-as-partial-and-delays-the-navidrome-`, version 1

A run that leaves files behind ends as partial, not complete, and Navidrome is asked to rescan only after a full drain.

Serves:

- [A filesystem change comes before the database change that depends on it](requirements.md#20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it)
- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)
- [A song with changed tags is always queued for its file](analysis.md#20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file)

Proven by:

- `tests/characterization/test_tag_write_terminal_failure.py`
- `tests/unit/services/domain/test_library_svc_query.py`
- `tests/unit/services/test_pipeline_jobs.py`

<a id="20261224-131930-a-sample-rate-too-low-to-hold-the-top-end-counts-as-a-lossy-source"></a>

## A sample rate too low to hold the top end counts as a lossy source

Specification `20261224-131930-a-sample-rate-too-low-to-hold-the-top-end-counts-as-a-lossy-source`, version 1

A lossless file is flagged when half its sample rate lies under the cut-off frequency. A cut-off of 0 turns this check and the one for the steep edge off.

Serves:

- [A file that sounds worse than its format suggests is recognised and flagged for a better copy](curate.md#20261224-131634-a-file-that-sounds-worse-than-its-format-suggests-is-recognised-and-flag)

Proven by:

- `tests/unit/components/conversion/test_format_policy_comp.py`

<a id="20261226-024250-a-scan-takes-a-song-s-source-record-from-the-note-in-its-file"></a>

## A scan takes a song's source record from the note in its file

Specification `20261226-024250-a-scan-takes-a-song-s-source-record-from-the-note-in-its-file`, version 1

When the database has no source record for a song, the scan reads nom:conversionnote. A record the database already has is kept, because the file's note may be older.

Serves:

- [The re-acquire list is rebuilt from the files themselves](curate.md#20261226-024246-the-re-acquire-list-is-rebuilt-from-the-files-themselves)

Proven by:

- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `tests/integration/test_song_hydration_pg.py`
- `tests/unit/components/conversion/test_source_note.py`
- `tests/unit/services/test_tag_extraction_worker.py`

<a id="20261224-131930-a-search-by-number-lists-the-closest-values-first-and-each-song-once"></a>

## A search by number lists the closest values first and each song once

Specification `20261224-131930-a-search-by-number-lists-the-closest-values-first-and-each-song-once`, version 1

A song with several numbers counts with the closest one. Values that are not numbers are left out.

Serves:

- [Song and tag listings return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)

Proven by:

- `tests/unit/persistence/database/test_tag_repo.py`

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

Intent `20261222-034755-a-song-carries-at-most-one-side-of-each-opposing-mood-pair`, version 2

When both labels of an opposing pair of one known head would be written for a song, the stronger one is kept. When two heads contradict each other, neither side is written.

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Served by:

- [Opposing moods come from the table of heads, not from a list of words](curate.md#20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table)

<a id="20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li"></a>

## A song is found in Lidarr by its path, not by its tags

Specification `20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li`, version 3

Lidarr knows files by path, and tags of a bad copy are often wrong too. The song's path is translated through lidarr_path_map when one of its prefixes covers it, otherwise by placing the library-relative path under each of Lidarr's root folders. Paths are compared in Unicode NFC, so a name stored decomposed still matches. No match leaves the song unmatched and nothing is sent for it.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)
- [Lidarr hears about every file a conversion or a removal of duplicates changes](curate.md#20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_match_comp.py`
- `tests/unit/components/lidarr/test_lidarr_notice_comp.py`

<a id="20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-"></a>

## A song is worked on by one background worker at a time

Intent `20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-`, version 3

A song's claim is held by one worker, released on success and failure, and left for a later run when busy. A claim whose worker died or whose lease ran out is taken over, and a live worker's claim never is.

Served by:

- [A lock is taken over only when it has expired, and only the lock that was read](explore.md#20261221-073411-distributed-locks-are-exclusive-expire-and-stale-promotion-locks-are-rea)
- [Cleaning up claims leaves the claims of reconcile work alone](workers.md#20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release)
- [A lock is released only by its holder](explore.md#20261225-230613-a-lock-is-released-only-by-its-holder)

Proven by:

- `tests/characterization/pg_schema/test_claim_race_pg.py`
- `tests/characterization/test_tag_batch_hydration_pg.py`
- `tests/unit/components/workers/test_worker_discovery_comp.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/services/test_tag_extraction_batching.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261226-060350-a-song-leaves-the-re-acquire-list-when-lidarr-s-lossless-copy-is-no-bett"></a>

## A song leaves the re-acquire list when Lidarr's lossless copy is no better

Intent `20261226-060350-a-song-leaves-the-re-acquire-list-when-lidarr-s-lossless-copy-is-no-bett`, version 1

When Nomarr had the album fetched again and the lossless copy that came still falls short of the bars, another download would bring the same thing. The song is left out of the list without anyone dismissing it.

Served by:

- [A finished request is kept until the new files of its folder are measured](storage.md#20261226-060352-a-finished-request-is-kept-until-the-new-files-of-its-folder-are-measure)
- [A file first measured in a folder whose album Lidarr brought in is Lidarr's copy](curate.md#20261226-060352-a-lossless-file-first-measured-in-a-folder-nomarr-sent-to-lidarr-is-lida)
- [A song still on the list once its new file was scanned has no better copy](curate.md#20261226-060352-a-new-lossless-file-with-the-same-sound-as-the-old-one-is-no-better-copy)
- [A new recording in the file of a song with no better copy is measured afresh](library.md#20261226-060352-a-new-recording-in-the-file-of-a-song-with-no-better-copy-is-measured-af)
- [A song with no better copy is marked so in its source record and its note](curate.md#20261226-060352-a-song-with-no-better-copy-is-marked-so-in-its-source-record-and-its-not)

Proven by:

- `tests/unit/components/conversion/test_source_note.py`

<a id="20261225-230658-a-song-of-a-new-artist-waits-for-lidarr-s-scan-of-the-artist-s-folder"></a>

## A song of a new artist waits for Lidarr's scan of the artist's folder

Intent `20261225-230658-a-song-of-a-new-artist-waits-for-lidarr-s-scan-of-the-artist-s-folder`, version 1

Songs of a new artist, also of one added by hand, wait until Lidarr has scanned the artist's folder.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261226-060352-a-new-lossless-file-with-the-same-sound-as-the-old-one-is-no-better-copy"></a>

## A song still on the list once its new file was scanned has no better copy

Specification `20261226-060352-a-new-lossless-file-with-the-same-sound-as-the-old-one-is-no-better-copy`, version 2

The scan takes a changed file with the same fingerprint for a file whose tags changed, and does not measure it again. When Lidarr has finished the download of that song and a scan has taken in the changed file, the same sound means that the new copy is the old one.

Serves:

- [A song leaves the re-acquire list when Lidarr's lossless copy is no better](curate.md#20261226-060350-a-song-leaves-the-re-acquire-list-when-lidarr-s-lossless-copy-is-no-bett)

Proven by:

- `tests/unit/components/conversion/test_conversion_record.py`
- `tests/unit/services/test_lidarr_svc.py`

<a id="20261225-230801-a-song-whose-file-changed-since-the-last-scan-is-not-sent-to-lidarr"></a>

## A song whose file changed since the last scan is not sent to Lidarr

Specification `20261225-230801-a-song-whose-file-changed-since-the-last-scan-is-not-sent-to-lidarr`, version 1

A song whose file is gone or changed since the last scan is not sent.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)
- [A failed Lidarr request holds up no other](curate.md#20261225-230703-a-failed-lidarr-request-holds-up-no-other)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261227-060411-a-song-whose-tags-have-not-been-read-yet-is-not-converted"></a>

## A song whose tags have not been read yet is not converted

Specification `20261227-060411-a-song-whose-tags-have-not-been-read-yet-is-not-converted`, version 1

A song whose tags have not been read from its file yet is not converted: the new file would get what the database holds of them, which is nothing or out of date. The other songs of the run are converted.

Serves:

- [Conversion keeps the cover art and every text tag of the source](curate.md#20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source)

Proven by:

- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261226-060352-a-song-with-no-better-copy-is-marked-so-in-its-source-record-and-its-not"></a>

## A song with no better copy is marked so in its source record and its note

Specification `20261226-060352-a-song-with-no-better-copy-is-marked-so-in-its-source-record-and-its-not`, version 1

The mark follows the source's description, as the dismissed mark does, so clearing the library does not lose it. Whether a marked song is on the list is decided when the list is worked out, so the switch needs no new measurement.

Serves:

- [A song leaves the re-acquire list when Lidarr's lossless copy is no better](curate.md#20261226-060350-a-song-leaves-the-re-acquire-list-when-lidarr-s-lossless-copy-is-no-bett)

Proven by:

- `tests/unit/components/conversion/test_source_note.py`

<a id="20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat"></a>

## A song's artist, album and the rest are read from its tags, never from a copy on the song

Specification `20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat`, version 5

Song rows carry no metadata columns, so a tag edit cannot leave an old value behind. Metadata is derived from the stored source tags whenever a song is read.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/components/library/test_tag_hydration_comp.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`

<a id="20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs"></a>

## A song's artists come from ARTISTS, its display artist from ARTIST

Specification `20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs`, version 7

Files often carry both: ARTISTS as a list and ARTIST as one string such as "A feat. B". A song's artists are every value of its ARTISTS field, or its single ARTIST value when it has no ARTISTS field; grouping, matching and playlists use all of them. The display artist is the ARTIST string as the file has it, or the first of ARTISTS when there is none.

Serves:

- [A song reads the same whatever file format it is stored in](library.md#20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in)

Proven by:

- `tests/unit/components/library/test_tag_hydration_comp.py`

<a id="20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set"></a>

## A song's mood tags are replaced as one set

Intent `20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set`, version 1

The three mood tiers and the calibration marker are published together and replace the previous set whole, so a song carries one publication.

Served by:

- [Publishing moods replaces the head scores as well](curate.md#20261221-073410-a-mood-replacement-owns-only-the-three-mood-tiers-and-the-share-tags)
- [Writers of one song's moods take turns on the song's row](curate.md#20261221-102010-mood-replacements-for-the-same-song-serialize-on-the-song-row)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_contract.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261225-230713-a-song-s-moods-and-the-scores-they-came-from-are-replaced-together"></a>

## A song's moods and the scores they came from are replaced together

Intent `20261225-230713-a-song-s-moods-and-the-scores-they-came-from-are-replaced-together`, version 1

Analysing a song again replaces its moods together with the scores they came from.

Served by:

- [A song's moods carry the calibration they were made with](curate.md#20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-"></a>

## A song's moods carry the calibration they were made with

Specification `20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-`, version 8

A song with no record is unproven, never assumed calibrated. The record is written together with the moods, also when no mood applies to the song.

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)
- [A song's moods and the scores they came from are replaced together](curate.md#20261225-230713-a-song-s-moods-and-the-scores-they-came-from-are-replaced-together)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_owner.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`

<a id="20261224-131634-a-song-s-musicbrainz-ids-come-from-its-own-file"></a>

## A song's MusicBrainz IDs come from its own file

Intent `20261224-131634-a-song-s-musicbrainz-ids-come-from-its-own-file`, version 2

The identifiers identify the song to other tools. Nomarr never looks them up, creates or rewrites them.

Served by:

- [MusicBrainz IDs are read from the places Picard writes them, and only real IDs count](library.md#20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic)

<a id="20261225-042940-a-song-s-year-is-the-year-it-first-came-out-whatever-the-file-type"></a>

## A song's year is the year it first came out, whatever the file type

Specification `20261225-042940-a-song-s-year-is-the-year-it-first-came-out-whatever-the-file-type`, version 2

The year is read from the original year or original date in the file, under the names each container and tagger uses for them, and from the release date only when there is no original one. The date of a compilation or a remaster says when that release came out, not when the song did. A year before 1000 is no year: Lidarr writes 0001-01-01 when it does not know a date. The next source is used then, and a song without a real one has no year.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [Conversion keeps the cover art and every text tag of the source](curate.md#20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source)

Proven by:

- `tests/integration/test_training_export_pg.py`
- `tests/unit/components/library/test_song_year_reads.py`
- `tests/unit/components/tagging/test_tag_normalization_comp.py`

<a id="20261224-131634-a-tag-edit-touches-only-the-songs-it-was-asked-for"></a>

## A tag edit touches only the songs it was asked for

Intent `20261224-131634-a-tag-edit-touches-only-the-songs-it-was-asked-for`, version 1

Splitting, merging or renaming for chosen songs leaves the other songs on the old tag. A song that carried both tags of a merge carries the target once.

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261222-034755-a-curation-edit-queues-every-affected-song-s-file-for-rewrite-before-the"></a>

## A tag exists only while a song carries it

Intent `20261222-034755-a-curation-edit-queues-every-affected-song-s-file-for-rewrite-before-the`, version 3

A curation change that takes a tag off its last song removes the tag; tags left without songs in any other way go when a scan cleans up. A definition any song still carries is never deleted.

Serves:

- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)
- [A song with changed tags is always queued for its file](analysis.md#20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-"></a>

## A tag is addressed by a token of its namespace, name and value, value type included

Specification `20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-`, version 5

The text '120' and the number 120 are different tags, so the type is part of the token. The same tag always gets the same token and different tags get different tokens.

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/helpers/dataclasses/test_tags_dataclass.py`
- `tests/unit/helpers/test_tag_handle_codec.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`

<a id="20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely"></a>

## A tag write goes to a temporary copy that is probed before it replaces the original

Specification `20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely`, version 7

The tag library can report success on a broken file. The copy is probed for duration within one second, sample rate and channel count, and swapped in with an atomic rename. A backup or temporary file that already exists is never overwritten; the write fails instead.

Serves:

- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)

Proven by:

- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`

<a id="20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original"></a>

## A tag write replaces the audio file whole or keeps the original

Intent `20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original`, version 3

A failed or refused tag write leaves the original file intact and reports the failure, and a file that changed since it was read is left as it is.

Serves:

- [Writes are idempotent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)
- [A filesystem change comes before the database change that depends on it](requirements.md#20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it)
- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)

Served by:

- [A tag write goes to a temporary copy that is probed before it replaces the original](curate.md#20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely)
- [Tag writes make and remove no folders in the library, so programs that watch it are not disturbed](curate.md#20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt)
- [A file counts as changed for a tag write the way it does for a scan](curate.md#20261225-230735-a-file-counts-as-changed-for-a-tag-write-the-way-it-does-for-a-scan)
- [Backup links of tag writes lie flat in one folder, each with a note of its original](curate.md#20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it)
- [The size and time stored for a file Nomarr wrote are those of the file it put in place](curate.md#20261227-060411-the-size-and-time-stored-for-a-file-nomarr-wrote-are-those-of-the-file-i)

Proven by:

- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261223-053001-a-tag-write-stores-the-rewritten-file-s-modified-time-and-size-together"></a>

## A tag write stores the file's new modified time and size together

Specification `20261223-053001-a-tag-write-stores-the-rewritten-file-s-modified-time-and-size-together`, version 2

A scan treats a file as unchanged only when both match, so a write that stored only one of them would make the next scan read the file again.

Serves:

- [A quick scan skips a folder only when nothing in it can have changed](library.md#20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed)

Proven by:

- `tests/characterization/pg_schema/test_tag_write_size_pg.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner"></a>

## A tag write's backup and temporary files are not ingested by the scanner

Intent `20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner`, version 1

Backup and temporary files of a tag write use names the scanner does not ingest, and existing ones are kept.

Serves:

- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)
- [A filesystem change comes before the database change that depends on it](requirements.md#20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it)
- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)

Served by:

- [Tag writes make and remove no folders in the library, so programs that watch it are not disturbed](curate.md#20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt)
- [Backup links of tag writes lie flat in one folder, each with a note of its original](curate.md#20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it)
- [A temporary file's name does not contain the song's name](curate.md#20261227-060411-a-temporary-file-s-name-does-not-contain-the-song-s-name)

Proven by:

- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`

<a id="20261227-060411-a-temporary-file-s-name-does-not-contain-the-song-s-name"></a>

## A temporary file's name does not contain the song's name

Specification `20261227-060411-a-temporary-file-s-name-does-not-contain-the-song-s-name`, version 1

A temporary file's name does not contain the song's name, which may already be as long as the file system allows. A song with such a name can be tagged and converted like any other.

Serves:

- [A tag write's backup and temporary files are not ingested by the scanner](curate.md#20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner)

Proven by:

- `tests/unit/components/tagging/test_safe_write_comp.py`

<a id="20261225-230657-adding-a-missing-artist-to-lidarr-is-off-by-default"></a>

## Adding a missing artist to Lidarr is off by default

Intent `20261225-230657-adding-a-missing-artist-to-lidarr-is-off-by-default`, version 1

Adding missing artists is off by default.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

<a id="20261224-131930-album-searches-are-15-seconds-apart-also-across-jobs"></a>

## Album searches are 15 seconds apart, also across jobs

Specification `20261224-131930-album-searches-are-15-seconds-apart-also-across-jobs`, version 1

Lidarr asks every indexer on each search, and a batch must not hammer them.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261225-230741-albums-of-shared-fixes-are-ranked-by-the-mean-per-song"></a>

## Albums of shared fixes are ranked by the mean per song

Specification `20261225-230741-albums-of-shared-fixes-are-ranked-by-the-mean-per-song`, version 1

Albums rank by the mean per song, not by the number of songs, so large albums do not always come first.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261224-131930-among-fitting-releases-the-one-with-the-closest-title-is-taken-then-the-"></a>

## Among fitting releases the one with the closest title is taken, then the smaller download

Specification `20261224-131930-among-fitting-releases-the-one-with-the-closest-title-is-taken-then-the-`, version 2

Among fitting releases the one with the closest title is taken, then the smaller download.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_release_comp.py`

<a id="20261225-230801-an-album-lidarr-has-dropped-can-be-sent-again"></a>

## An album Lidarr has dropped can be sent again

Specification `20261225-230801-an-album-lidarr-has-dropped-can-be-sent-again`, version 2

A grabbed song whose album has left Lidarr's queue for an hour without an import can be sent again; it is not sent again by itself.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)
- [A failed Lidarr request holds up no other](curate.md#20261225-230703-a-failed-lidarr-request-holds-up-no-other)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261224-131930-an-album-that-is-already-downloading-or-was-grabbed-before-is-not-grabbe"></a>

## An album that is already downloading or was grabbed before is not grabbed again

Intent `20261224-131930-an-album-that-is-already-downloading-or-was-grabbed-before-is-not-grabbe`, version 2

A second grab would download the same album twice.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with"></a>

## An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles

Intent `20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with`, version 5

Lidarr downloads whole albums, so Curate's re-acquire list shows the flagged songs by album, and an album is sent to Lidarr to fetch a better copy, one album or a whole list at a time. Sending an album covers every flagged song in it, whatever each was flagged for. Lidarr's quality profiles are left as they are. A song that lies directly in the library's folder is an album of its own. Every count of what was sent is in albums, as Lidarr downloads them.

Served by:

- [Nomarr picks the lossless release of the same edition itself and grabs it past Lidarr's profile](curate.md#20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a)
- [A song is found in Lidarr by its path, not by its tags](curate.md#20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li)
- [A missing artist is added to Lidarr only on one exact name match, and unmonitored](curate.md#20261224-024428-sending-a-song-to-lidarr-can-add-its-missing-artist-unmonitored-on-one-e)
- [Songs wait for Lidarr in a stored line that stands still when Lidarr cannot answer properly](curate.md#20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-)
- [Lidarr's own guess for an unmatched file is confirmed only when title and length agree](curate.md#20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t)
- [Album searches are 15 seconds apart, also across jobs](curate.md#20261224-131930-album-searches-are-15-seconds-apart-also-across-jobs)
- [Among fitting releases the one with the closest title is taken, then the smaller download](curate.md#20261224-131930-among-fitting-releases-the-one-with-the-closest-title-is-taken-then-the-)
- [An album that is already downloading or was grabbed before is not grabbed again](curate.md#20261224-131930-an-album-that-is-already-downloading-or-was-grabbed-before-is-not-grabbe)
- [A guess is not confirmed when confirming would switch the edition of files Lidarr has](curate.md#20261225-230658-a-guess-is-not-confirmed-when-confirming-would-switch-the-edition-of-fil)
- [A guess that Lidarr did not keep is not confirmed again until the song is sent again](curate.md#20261225-230658-a-guess-that-lidarr-did-not-keep-is-not-confirmed-again-until-the-song-i)
- [A song of a new artist waits for Lidarr's scan of the artist's folder](curate.md#20261225-230658-a-song-of-a-new-artist-waits-for-lidarr-s-scan-of-the-artist-s-folder)
- [A song whose file changed since the last scan is not sent to Lidarr](curate.md#20261225-230801-a-song-whose-file-changed-since-the-last-scan-is-not-sent-to-lidarr)
- [An album Lidarr has dropped can be sent again](curate.md#20261225-230801-an-album-lidarr-has-dropped-can-be-sent-again)
- [The edition wanted is the one selected in Lidarr for the album](curate.md#20261225-230804-the-edition-wanted-is-the-one-selected-in-lidarr-for-the-album)
- [Lidarr's history says whether a download has arrived](curate.md#20261227-060411-lidarr-s-history-says-whether-a-download-has-arrived)
- [Adding a missing artist to Lidarr is off by default](curate.md#20261225-230657-adding-a-missing-artist-to-lidarr-is-off-by-default)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`
- `tests/characterization/pg_schema/test_reacquire_albums_pg.py`
- `tests/unit/facades/test_format_conversion_facade.py`
- `tests/unit/facades/test_lidarr.py`
- `ui/src/areas/curate/Lidarr.test.tsx`

<a id="20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-"></a>

## An artist edit in Curate changes the same value in artists too

Intent `20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-`, version 4

A file carries both artist and artists. Changing only one would let the next read of the file put the old name back.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Served by:

- [Editing one song's artist or artists changes the same name in the other](curate.md#20261227-061835-editing-one-song-s-artist-or-artists-changes-the-same-name-in-the-other)
- [When one save sets both artist and artists, each is stored as typed](curate.md#20261227-061835-when-one-save-sets-both-artist-and-artists-each-is-stored-as-typed)

Proven by:

- `tests/unit/components/tagging/test_standard_tags_comp.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261230-005335-an-empty-audio-file-is-on-the-re-acquire-list-from-the-moment-a-scan-see"></a>

## An empty audio file is on the re-acquire list from the moment a scan sees it

Intent `20261230-005335-an-empty-audio-file-is-on-the-re-acquire-list-from-the-moment-a-scan-see`, version 1

An audio file without a single byte holds no music. It is on the re-acquire list as soon as a scan has stored it, without waiting for reading or analysis, and leaves it only when the file is replaced or removed: there is nothing to keep, so it cannot be dismissed.

Proven by:

- `tests/characterization/test_quick_scan_in_place_edit_pg.py`
- `ui/src/areas/curate/Lidarr.test.tsx`

<a id="20261224-131930-an-opus-file-is-flagged-by-bitrate-only-when-it-averages-well-under-the-"></a>

## An Opus file is flagged by bitrate only when it averages well under the target

Specification `20261224-131930-an-opus-file-is-flagged-by-bitrate-only-when-it-averages-well-under-the-`, version 1

Opus varies its bitrate, and an encode at the target often averages below it. The bar is 0.7 of the target or the configured Opus bar, whichever is lower. Measured against the target itself, Nomarr's own conversions would be flagged.

Serves:

- [A file that sounds worse than its format suggests is recognised and flagged for a better copy](curate.md#20261224-131634-a-file-that-sounds-worse-than-its-format-suggests-is-recognised-and-flag)

Proven by:

- `tests/unit/components/conversion/test_format_policy_comp.py`

<a id="20261225-230713-an-outage-of-lidarr-holds-nothing-up"></a>

## An outage of Lidarr holds nothing up

Intent `20261225-230713-an-outage-of-lidarr-holds-nothing-up`, version 1

No conversion or removal waits for Lidarr or fails because of it.

Served by:

- [Changed folders wait in a stored queue and are sent to Lidarr in the background](curate.md#20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-)
- [A folder Lidarr did not take is retried after a delay that doubles up to one hour](curate.md#20261225-230757-a-folder-lidarr-did-not-take-is-retried-after-a-delay-that-doubles-up-to)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_notice_comp.py`

<a id="20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it"></a>

## Backup links of tag writes lie flat in one folder, each with a note of its original

Specification `20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it`, version 1

Backup links lie side by side in one folder that stays, under names made for that write. Next to each link lies a small note with the library path of its original, written before the link and removed after it, so that startup can tell whether the original still exists. A link without a note is kept.

Serves:

- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [Tag writes make and remove no folders in the library, so programs that watch it are not disturbed](curate.md#20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt)
- [A tag write's backup and temporary files are not ingested by the scanner](curate.md#20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner)

Proven by:

- `tests/unit/components/library/test_work_dir_backup_notes.py`

<a id="20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-"></a>

## Changed folders wait in a stored queue and are sent to Lidarr in the background

Specification `20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-`, version 5

A conversion adds its folder to a durable queue, one entry per folder, and goes on. A background pass sends due folders as rescan commands, only for folders inside an artist folder Lidarr manages.

Serves:

- [Slow work never holds a database transaction open](requirements.md#20261222-030520-slow-work-never-holds-a-database-transaction-open)
- [Lidarr hears about every file a conversion or a removal of duplicates changes](curate.md#20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch)
- [An outage of Lidarr holds nothing up](curate.md#20261225-230713-an-outage-of-lidarr-holds-nothing-up)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`
- `tests/unit/components/lidarr/test_lidarr_notice_comp.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261226-024246-changing-a-re-acquire-bar-changes-the-list-at-once"></a>

## Changing a re-acquire bar changes the list at once

Intent `20261226-024246-changing-a-re-acquire-bar-changes-the-list-at-once`, version 1

The bars are the user's idea of good enough. After one is changed, the list holds the songs that fall short of the new bars, without a scan, an analysis or a conversion.

Proven by:

- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `tests/unit/components/conversion/test_conversion_record.py`
- `tests/unit/interfaces/web/test_config_if.py`

<a id="20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate"></a>

## Cleaning Nomarr's tags drops only what Nomarr no longer writes

Intent `20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate`, version 8

The maintenance action removes tags in the nom namespace that Nomarr does not write itself, such as keys left by older versions, keeps the mood tiers and head scores, and queues each affected song's file.

Serves:

- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/characterization/pg_schema/test_clean_nom_tags_pg.py`

<a id="20261225-230726-container-cleanup-keeps-itunes-gapless-data-and-leaves-mp4-files-alone"></a>

## Container cleanup keeps iTunes' gapless data and leaves MP4 files alone

Specification `20261225-230726-container-cleanup-keeps-itunes-gapless-data-and-leaves-mp4-files-alone`, version 1

iTunes' own gapless data stays and only the copies ffmpeg makes of it go. MP4 files are left alone.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)

Proven by:

- `tests/unit/components/conversion/test_container_tags_comp.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`

<a id="20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields"></a>

## Container cleanup renames MusicBrainz tags to the file's own format instead of dropping them

Specification `20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields`, version 8

Converters copy MP4 and ID3 fields into Vorbis comments under names no other program reads. Known foreign container fields are removed; MusicBrainz, AcoustID and original-release tags get the names Picard's tag mapping gives them in that format. A tag whose right name already holds a different value keeps its old name, so that no value is lost.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)

Proven by:

- `tests/unit/components/conversion/test_container_tags_comp.py`
- `tests/unit/components/conversion/test_transcode_comp.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`

<a id="20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source"></a>

## Conversion keeps the cover art and every text tag of the source

Intent `20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source`, version 2

Cover art and every text tag of the source are kept, with all their values, under the names the new format has for them: dates, recording and release identifiers, sort names, and fields only one program uses. What describes the old file's encoding or container is left out. A value without any text is not a value and is left out. When a tag is missing from the finished file, the conversion fails and the original stays. A song whose cover art cannot be read is not converted.

Served by:

- [A song's year is the year it first came out, whatever the file type](curate.md#20261225-042940-a-song-s-year-is-the-year-it-first-came-out-whatever-the-file-type)
- [A song whose tags have not been read yet is not converted](curate.md#20261227-060411-a-song-whose-tags-have-not-been-read-yet-is-not-converted)

Proven by:

- `tests/unit/components/conversion/test_tag_carry.py`
- `tests/unit/components/conversion/test_transcode_comp.py`

<a id="20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c"></a>

## Converting or relocating audio keeps each file and its database record consistent

Intent `20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c`, version 5

A converted output is complete before the library path changes. A path collision, a file changed during conversion or any failed step leaves the original in place and no temporary file behind, and a failed database update is reported. A file that takes the place of the original while the database is updated is kept as well: the original is checked again right before it is replaced or deleted, and the record goes back.

Served by:

- [A restarted conversion leaves out the songs an earlier run finished](curate.md#20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted)
- [A converted file is decoded in full before it replaces the original](curate.md#20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv)
- [A failed conversion never deletes another program's file](curate.md#20261227-055036-a-failed-conversion-never-deletes-another-program-s-file)
- [The original is deleted only while the converted file is still in place](curate.md#20261227-055036-the-original-is-deleted-only-while-the-converted-file-is-still-in-place)
- [The size and time stored for a file Nomarr wrote are those of the file it put in place](curate.md#20261227-060411-the-size-and-time-stored-for-a-file-nomarr-wrote-are-those-of-the-file-i)
- [The record moves before the file is replaced when the new file has its source's name](curate.md#20261225-230726-the-record-moves-before-the-file-is-replaced-when-the-new-file-has-its-s)

Proven by:

- `tests/characterization/test_song_move_atomic_intent.py`
- `tests/unit/components/conversion/test_tag_carry.py`
- `tests/unit/components/conversion/test_transcode_comp.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261225-230745-counts-are-named-outcome-thing-from-a-fixed-list-of-outcomes-and-things"></a>

## Counts are named outcome_thing, from a fixed list of outcomes and things

Specification `20261225-230745-counts-are-named-outcome-thing-from-a-fixed-list-of-outcomes-and-things`, version 1

Each count is named outcome_thing, where the outcome is one of: added, changed, removed, missing (asked for but not found), unchanged (found already in the asked-for state, so nothing was done), refused (found but declined by a rule, such as a busy file or a lossy-to-lossy conversion) and failed (tried and went wrong), and the thing is a plural noun with one meaning everywhere: songs (library rows), files (audio files on disk), tags (name and value pairs), song_tags (a song carrying a tag), libraries, vectors, playlists. For example removed_song_tags, missing_files, failed_files.

Serves:

- [Every operation that changes data reports what it changed](requirements.md#20261221-173300-every-operation-that-changes-data-reports-what-it-changed)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261221-042037-curate-answers-from-its-last-reading-and-checks-each-page-against-the-ta"></a>

## Curate answers from its last reading, which is refreshed in the background

Specification `20261221-042037-curate-answers-from-its-last-reading-and-checks-each-page-against-the-ta`, version 5

Reading the whole library takes seconds and tags change all the time. Changes are read in the background, one read at a time and at most one every few minutes; a changed family setting is read at once.

Serves:

- [Web pages answer in under a second when warm](requirements.md#20261221-011205-web-pages-answer-in-under-a-second-when-warm)
- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261225-230726-curate-checks-the-songs-of-a-shown-page-against-the-tags-as-they-are-now"></a>

## Curate checks the songs of a shown page against the tags as they are now

Specification `20261225-230726-curate-checks-the-songs-of-a-shown-page-against-the-tags-as-they-are-now`, version 1

The songs of a page are checked against their current tags before it is shown, so a fix already made is not offered again.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/facades/test_genre_sound.py`

<a id="20261225-230741-curate-offers-edits-only-to-the-tags-that-go-back-into-files"></a>

## Curate offers edits only to the tags that go back into files

Specification `20261225-230741-curate-offers-edits-only-to-the-tags-that-go-back-into-files`, version 1

Only genre, artist, artists, album and title go back into files, so Curate offers edits to these tags only.

Serves:

- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)

Proven by:

- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261226-024250-dismissing-a-song-marks-it-dismissed-in-its-note"></a>

## Dismissing a song marks it dismissed in its note

Specification `20261226-024250-dismissing-a-song-marks-it-dismissed-in-its-note`, version 1

Removing the note would let the next analysis flag the song again by its sound. The song's file is queued for a tag write, so the mark reaches the file.

Serves:

- [A dismissed song stays off the re-acquire list after the library is cleared](curate.md#20261226-024246-a-dismissed-song-stays-off-the-re-acquire-list-after-the-library-is-clea)

Proven by:

- `tests/unit/components/conversion/test_conversion_record.py`
- `tests/unit/facades/test_format_conversion_facade.py`

<a id="20261225-230754-duplicate-groups-tied-by-the-most-trusted-evidence-come-first"></a>

## Duplicate groups tied by the most trusted evidence come first

Specification `20261225-230754-duplicate-groups-tied-by-the-most-trusted-evidence-come-first`, version 1

Groups tied by the most trusted evidence come first.

Serves:

- [Duplicate songs are found from evidence Nomarr can show](curate.md#20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/unit/components/library/test_duplicate_groups_comp.py`

<a id="20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c"></a>

## Duplicate songs are found from evidence Nomarr can show

Intent `20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c`, version 2

Nomarr finds songs that are the same recording held more than once, from evidence it can show.

Served by:

- [Two songs are duplicates by recording ID, by fingerprint, or by near-identical sound, and sound alone is not enough](curate.md#20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show)
- [Removing a duplicate passes its season decision to the kept song](playlists.md#20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song)
- [Removing duplicates never deletes the last copy](curate.md#20261224-111039-removing-duplicates-never-deletes-the-last-copy)
- [A fingerprint ties two songs only when their lengths are known and close](curate.md#20261225-230754-a-fingerprint-ties-two-songs-only-when-their-lengths-are-known-and-close)
- [Duplicate groups tied by the most trusted evidence come first](curate.md#20261225-230754-duplicate-groups-tied-by-the-most-trusted-evidence-come-first)
- [Songs tied through others form one group](curate.md#20261225-230754-songs-tied-through-others-form-one-group)

<a id="20261227-061835-editing-one-song-s-artist-or-artists-changes-the-same-name-in-the-other"></a>

## Editing one song's artist or artists changes the same name in the other

Specification `20261227-061835-editing-one-song-s-artist-or-artists-changes-the-same-name-in-the-other`, version 1

When one song's artist or artists is edited, a name that was renamed or removed there is renamed or removed in the other too. Names that only the other holds stay.

Serves:

- [An artist edit in Curate changes the same value in artists too](curate.md#20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-)

Proven by:

- `tests/unit/services/domain/test_tagging_svc_curation.py`

<a id="20261225-230713-explaining-a-song-s-moods-is-read-only"></a>

## Explaining a song's moods is read-only

Intent `20261225-230713-explaining-a-song-s-moods-is-read-only`, version 1

Reading why a song has its moods changes nothing.

Proven by:

- `tests/unit/workflows/calibration/test_explain_song_moods_wf.py`

<a id="20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce"></a>

## Genre curation suggests fixes and changes genres only when the user accepts one

Intent `20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce`, version 1

Accepted fixes go through the normal tag-write path.

Served by:

- [Unanimous fixes come first](curate.md#20261221-012441-genre-curation-lists-unanimous-fixes-first-with-60-voters-on-both-sides)
- [Curate answers from its last reading, which is refreshed in the background](curate.md#20261221-042037-curate-answers-from-its-last-reading-and-checks-each-page-against-the-ta)
- [A genre no keyword places joins the family its songs otherwise carry](playlists.md#20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically)
- [Songs that sound alike vote on each other's genres, ranked by surprise](curate.md#20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb)
- [A genre's article is the first Wikidata result described as music](curate.md#20261221-073412-a-genre-s-article-is-the-first-wikidata-result-described-as-music)
- [Removal suggestions name a genre family as a whole](curate.md#20261221-073412-a-song-whose-voters-lack-a-genre-family-gets-every-genre-of-that-family-)
- [A respelling of a genre the song already has is never offered as a new genre](curate.md#20261221-073412-add-fixes-are-genres-the-voters-tell-that-the-song-lacks-never-respellin)
- [A fix that songs of an album share is offered once for the album](curate.md#20261221-073412-fixes-shared-by-songs-of-an-album-are-offered-once-for-the-album)
- [A kept genre is remembered for a family, a value or a song, and can be undone](curate.md#20261221-073412-keep-is-stored-per-family-value-or-song-and-is-reversible)
- [Small genres are listed fewest songs first, each with what its songs' neighbours carry](curate.md#20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen)
- [A genre whose article cannot be fetched is not an answer of no article](curate.md#20261225-230618-a-genre-whose-article-cannot-be-fetched-is-not-an-answer-of-no-article)
- [Curate checks the songs of a shown page against the tags as they are now](curate.md#20261225-230726-curate-checks-the-songs-of-a-shown-page-against-the-tags-as-they-are-now)
- [A genre tag is placed by keyword in the first configured family that fits](playlists.md#20261225-230731-a-genre-tag-is-placed-by-keyword-in-the-first-configured-family-that-fit)
- [Albums of shared fixes are ranked by the mean per song](curate.md#20261225-230741-albums-of-shared-fixes-are-ranked-by-the-mean-per-song)

<a id="20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro"></a>

## Keeping both copies is remembered per pair, so a third copy brings the group back

Specification `20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro`, version 4

Every pair of the group is stored as reviewed. A song added to the group has unreviewed pairs, so the group is listed again. A very large group shows only its first songs; keeping it then covers the songs that are not shown too, because nobody could mark those.

Serves:

- [Nomarr removes, hides or merges a song only by the user's choice](curate.md#20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice)

Proven by:

- `tests/characterization/test_duplicates_pg.py`
- `tests/unit/components/library/test_duplicate_groups_comp.py`
- `tests/unit/facades/test_duplicates_facade.py`

<a id="20261226-060350-leaving-out-songs-with-no-better-copy-can-be-switched-off"></a>

## Leaving out songs with no better copy can be switched off

Intent `20261226-060350-leaving-out-songs-with-no-better-copy-can-be-switched-off`, version 1

Someone may want to look for another edition of such a song. With the switch off, every song left out this way is on the list again at once.

Proven by:

- `tests/characterization/pg_schema/test_reacquire_albums_pg.py`
- `tests/unit/components/conversion/test_source_note.py`
- `tests/unit/interfaces/web/test_config_if.py`

<a id="20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch"></a>

## Lidarr hears about every file a conversion or a removal of duplicates changes

Intent `20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch`, version 2

When the connection is on, every file a conversion puts in place and every duplicate removed under a folder Lidarr manages is reported, so that Lidarr does not find files missing and fetch them again. A report that cannot be delivered is kept and retried, also across a restart; a folder changed again while its report is being sent stays queued.

Served by:

- [Changed folders wait in a stored queue and are sent to Lidarr in the background](curate.md#20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-)
- [A song is found in Lidarr by its path, not by its tags](curate.md#20261223-060516-a-song-is-matched-to-its-lidarr-album-by-path-through-the-path-map-or-li)
- [A folder Lidarr did not take is retried after a delay that doubles up to one hour](curate.md#20261225-230757-a-folder-lidarr-did-not-take-is-retried-after-a-delay-that-doubles-up-to)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`
- `tests/unit/components/lidarr/test_lidarr_notice_comp.py`
- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261224-131634-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on"></a>

## Lidarr is an optional connection that is off until the user turns it on

Intent `20261224-131634-lidarr-is-an-optional-connection-that-is-off-until-the-user-turns-it-on`, version 2

With the connection off Nomarr opens no connection to Lidarr, queues nothing for it, and the UI mentions Lidarr only on the Settings card where it is turned on.

Proven by:

- `tests/unit/components/lidarr/test_lidarr_notice_comp.py`
- `tests/unit/facades/test_lidarr.py`
- `ui/src/areas/curate/Lidarr.test.tsx`
- `ui/src/areas/settings/Lidarr.test.tsx`

<a id="20261225-230713-lidarr-s-address-must-be-a-plain-http-or-https-url-without-credentials"></a>

## Lidarr's address must be a plain http or https URL without credentials

Intent `20261225-230713-lidarr-s-address-must-be-a-plain-http-or-https-url-without-credentials`, version 1

Lidarr's address must be a plain http or https URL without credentials; anything else is refused.

Proven by:

- `tests/unit/components/lidarr/test_lidarr_client_comp.py`

<a id="20261227-060411-lidarr-s-history-says-whether-a-download-has-arrived"></a>

## Lidarr's history says whether a download has arrived

Specification `20261227-060411-lidarr-s-history-says-whether-a-download-has-arrived`, version 1

A download has arrived when Lidarr's history shows that a file of the album was put in place since the album was sent. It makes no difference whether a scan has taken the new file in already, and an edited tag alone does not count.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t"></a>

## Lidarr's own guess for an unmatched file is confirmed only when title and length agree

Specification `20261224-072254-sending-a-song-lidarr-has-not-matched-confirms-lidarr-s-own-guess-when-t`, version 4

When Lidarr has no track file for the song, Nomarr asks Lidarr's manual import what it takes the file for. The guess is confirmed when it names a song of the folder's artist that has no file yet, with the same title (brackets, guests and text after a spaced dash left out) and a length within 5 seconds; when either length is unknown the whole titles have to agree. The album may differ from the tags: a wrong album costs an extra download, a wrong song would replace the file with something else.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/services/test_lidarr_svc.py`

<a id="20261225-230713-lidarr-s-own-settings-are-never-changed-by-nomarr"></a>

## Lidarr's own settings are never changed by Nomarr

Intent `20261225-230713-lidarr-s-own-settings-are-never-changed-by-nomarr`, version 1

Lidarr's own settings (quality profiles, cutoffs, indexers) are never changed by Nomarr.

<a id="20261224-131634-mood-and-tag-charts-count-songs-not-tags"></a>

## Mood and tag charts count songs, not tags

Intent `20261224-131634-mood-and-tag-charts-count-songs-not-tags`, version 3

Every count, share and pairing in the charts is a number of songs, and a song counts once however often or in however many tiers it carries a value. A tag value matches as a whole: 'happy' does not count songs tagged 'not happy'. Nothing is left out silently, so an empty cell means no song has both. The charts can be limited to one library, and then count only its songs. A value that holds several moods counts for each of them.

Proven by:

- `tests/characterization/pg_schema/test_mood_tier_counts_pg.py`
- `tests/characterization/pg_schema/test_tag_co_occurrence_pg.py`
- `tests/characterization/test_analytics_read_queries_pg.py`
- `tests/unit/components/analytics/test_analytics_comp.py`
- `tests/unit/components/analytics/test_mood_analysis_comp.py`
- `ui/src/areas/explore/moods.test.ts`

<a id="20261221-073410-mood-labels-are-stored-in-three-inclusive-tiers"></a>

## Mood tiers include each other: strict is also in regular, and regular in loose

Specification `20261221-073410-mood-labels-are-stored-in-three-inclusive-tiers`, version 4

A high-tier output goes into strict, regular and loose; a medium-tier output into regular and loose only. A smart playlist then needs one condition to say "at least this strongly".

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Proven by:

- `tests/unit/components/tagging/test_tagging_aggregation_comp.py`
- `tests/unit/facades/test_library_map.py`

<a id="20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-"></a>

## Moods and scores are never read back from a file

Intent `20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-`, version 6

Mood tiers and scores in a file are copies of what the database says and may be old. Reading a file imports its other tags and leaves the moods and scores in the database in place.

Serves:

- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/integration/test_song_hydration_pg.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/services/test_tag_extraction_worker.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n"></a>

## Moods are always derived from the stored raw scores, and deciding moods never replaces the scores

Intent `20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n`, version 3

Mood tiers and scores come from the raw per-patch output scores stored in the database, so a change to calibration or to a head's thresholds re-decides every affected song without loading models or audio. A song whose moods were not computed against the current calibration counts as outdated.

Served by:

- [The audio frontend reproduces Essentia's exactly and is not tuned](analysis.md#20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front)
- [Mood mixes compare what made each song sound like the mood, not the whole sound](playlists.md#20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr)
- [Changing what a calibration writes makes every song outdated, not only a new calibration](analysis.md#20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s)
- [A song's moods carry the calibration they were made with](curate.md#20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-)
- [Mood tiers include each other: strict is also in regular, and regular in loose](curate.md#20261221-073410-mood-labels-are-stored-in-three-inclusive-tiers)
- [A label's tier is decided by its own three cut-offs, taken from where its scores lie](analysis.md#20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab)
- [A label's share of a song is measured in the way each head was found to work best](research.md#20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-)
- [The mood mix's weights are derived from the shipped heads at image build](research.md#20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads)
- [A head output without calibration gets no score tag and no mood](curate.md#20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit)
- [A song's embeddings are stored as float16, with the loudness of each patch beside them](analysis.md#20261223-075510-a-song-s-embedding-stream-stores-float16-embeddings-with-per-patch-loudn)
- [The mood heads stay on musicnn unless a pre-registered held-out test says otherwise](analysis.md#20261224-131849-the-mood-heads-stay-on-musicnn-unless-a-pre-registered-held-out-test-say)
- [Songs get whole-song mood tiers, and mood shares stay out until one makes better playlists](research.md#20261224-131849-songs-get-whole-song-mood-tiers-and-mood-shares-stay-out-until-one-makes)
- [A song carries at most one side of each opposing mood pair](curate.md#20261222-034755-a-song-carries-at-most-one-side-of-each-opposing-mood-pair)

Proven by:

- `tests/unit/facades/test_calibration_thresholds.py`

<a id="20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a"></a>

## Nomarr picks the lossless release of the same edition itself and grabs it past Lidarr's profile

Specification `20261223-055551-re-acquire-asks-lidarr-for-the-song-s-album-grabs-one-lossless-release-a`, version 9

Lidarr's profiles see the bad copy as good enough and would never replace it. Nomarr runs Lidarr's interactive search for the song's album and posts the grab as Lidarr's own 'download anyway' does. A release is usable when it is FLAC or ALAC, is no discography, and its only rejections are 'the profile does not allow upgrades' or 'existing files'. It is the same edition when its album title contains or is contained in the album's title and its playing time, worked out from the size of its MP3 listing, is within 20 seconds of the edition's. Only when no release fits by playing time is one taken whose playing time is not known. When usable releases exist but none is that edition, nothing is grabbed.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_release_comp.py`
- `tests/unit/services/test_lidarr_svc.py`

<a id="20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice"></a>

## Nomarr removes, hides or merges a song only by the user's choice

Intent `20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice`, version 1

Nomarr never removes, hides or merges a song because it looks like a duplicate: the user sees the group, the evidence and the differences between its files, and chooses which file to keep.

Served by:

- [The suggested copy to keep is the FLAC one, then the higher bitrate](curate.md#20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-)
- [Keeping both copies is remembered per pair, so a third copy brings the group back](curate.md#20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro)
- [A removal is checked again against the group as it is at that moment](curate.md#20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t)
- [Removing a duplicate passes its season decision to the kept song](playlists.md#20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song)
- [Removing duplicates never deletes the last copy](curate.md#20261224-111039-removing-duplicates-never-deletes-the-last-copy)
- [A file that changed since the scan is not deleted on old evidence](curate.md#20261225-230712-a-file-that-changed-since-the-scan-is-not-deleted-on-old-evidence)
- [A member unlike the suggested copy is flagged as possibly a different recording](curate.md#20261225-230754-a-member-unlike-the-suggested-copy-is-flagged-as-possibly-a-different-re)
- [A removal deletes the file first and then its record](curate.md#20261225-230754-a-removal-deletes-the-file-first-and-then-its-record)

Proven by:

- `ui/src/areas/curate/Duplicates.test.tsx`

<a id="20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi"></a>

## Nomarr's file tags use short names that other music apps can show and filter on

Intent `20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi`, version 2

Every tag Nomarr writes into an audio file is named for what it means (a head's label, a mood tier, the ISRC), not for the model build that produced it. Navidrome's custom-tag configuration and smart-playlist fields use the same names, so the file, the configuration and the playlists agree.

Serves:

- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)

Served by:

- [Smart-playlist fields use the names the files carry](playlists.md#20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys)
- [A head's score is written to files as nom:{label}, with the backbone only when two heads share a label](curate.md#20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append)
- [A head output without calibration gets no score tag and no mood](curate.md#20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit)

Proven by:

- `tests/unit/components/tagging/test_tag_write_plan_comp.py`
- `tests/unit/helpers/test_tag_key_mapping.py`
- `tests/unit/workflows/navidrome/test_filter_engine_wf.py`
- `tests/unit/workflows/navidrome/test_generate_navidrome_config_wf.py`
- `tests/unit/workflows/navidrome/test_generate_smart_playlist_wf.py`

<a id="20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain"></a>

## Nomarr's tags use each format's native way to hold several values

Specification `20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain`, version 5

MP3 uses ID3 text frames, MP4 freeform atoms, and FLAC, OGG and Opus Vorbis comments, so other programs can read them. A value that is not a list of texts is written as one JSON text, so that its type survives.

Serves:

- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)
- [A song reads the same whatever file format it is stored in](library.md#20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in)

Proven by:

- `tests/unit/components/tagging/test_tagging_reader_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/workflows/library/test_file_tags_io_wf.py`

<a id="20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table"></a>

## Opposing moods come from the table of heads, not from a list of words

Specification `20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table`, version 4

Labels that are the two classes of one known head are opponents, so a new head brings its own pair.

Serves:

- [A song carries at most one side of each opposing mood pair](curate.md#20261222-034755-a-song-carries-at-most-one-side-of-each-opposing-mood-pair)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_known_models_comp.py`

<a id="20261225-230639-pending-work-stays-discoverable-after-a-restart"></a>

## Pending work stays discoverable after a restart

Intent `20261225-230639-pending-work-stays-discoverable-after-a-restart`, version 1

Pending work stays discoverable after a restart.

<a id="20261221-073410-a-mood-replacement-owns-only-the-three-mood-tiers-and-the-share-tags"></a>

## Publishing moods replaces the head scores as well

Specification `20261221-073410-a-mood-replacement-owns-only-the-three-mood-tiers-and-the-share-tags`, version 7

Scores of old model builds and of heads that are gone would otherwise stay on the song forever. Tags Nomarr does not own, and source metadata such as nom:isrc, are untouched.

Serves:

- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261225-230658-quality-warnings-are-advice-and-never-block-a-conversion"></a>

## Quality warnings are advice and never block a conversion

Intent `20261225-230658-quality-warnings-are-advice-and-never-block-a-conversion`, version 1

Nomarr's warnings about quality are advice and never block a conversion.

<a id="20261221-073412-a-song-whose-voters-lack-a-genre-family-gets-every-genre-of-that-family-"></a>

## Removal suggestions name a genre family as a whole

Specification `20261221-073412-a-song-whose-voters-lack-a-genre-family-gets-every-genre-of-that-family-`, version 4

When a song's voters carry a genre family less often than a random song would, every genre of that family on the song is offered for removal together. A family its voters do carry is never offered for removal.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261224-111039-removing-duplicates-never-deletes-the-last-copy"></a>

## Removing duplicates never deletes the last copy

Intent `20261224-111039-removing-duplicates-never-deletes-the-last-copy`, version 3

A duplicate is deleted only while the kept file still exists; this is checked again before each deletion. Removals run one at a time, so two opposite choices can never each delete the copy the other keeps.

Serves:

- [Duplicate songs are found from evidence Nomarr can show](curate.md#20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)
- [Nomarr removes, hides or merges a song only by the user's choice](curate.md#20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice)

Served by:

- [A removal is checked again against the group as it is at that moment](curate.md#20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t)
- [A file that changed since the scan is not deleted on old evidence](curate.md#20261225-230712-a-file-that-changed-since-the-scan-is-not-deleted-on-old-evidence)

Proven by:

- `tests/unit/facades/test_duplicates_facade.py`
- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen"></a>

## Small genres are listed fewest songs first, each with what its songs' neighbours carry

Specification `20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen`, version 4

Near-duplicates and typos sit among the genres with few songs. The neighbours' genres are scored against how common each genre is, and never include the genre itself.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits"></a>

## Songs are hydrated together, and one by one when the batch fails

Specification `20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits`, version 7

One transaction per song is slow on a first scan, and one bad song must not hold back its batch. When a batch does not commit, its songs are written one at a time and only those that still fail are marked errored.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A batch leaves the same rows as hydrating each song alone](curate.md#20261225-230613-a-batch-leaves-the-same-rows-as-hydrating-each-song-alone)

Proven by:

- `tests/characterization/test_tag_batch_hydration_pg.py`
- `tests/integration/test_song_hydration_pg.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/services/test_tag_extraction_batching.py`

<a id="20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb"></a>

## Songs that sound alike vote on each other's genres, ranked by surprise

Specification `20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb`, version 5

Nearest neighbours in the stored vectors vote; neighbours by the same artist do not, because an artist's songs share their tags' mistakes. Counting votes would always suggest the common genres, so suggestions are ranked by how unlikely the vote is given how common the genre is in the library (a binomial test). No model runs for this.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/ml/vectors/test_ml_sound_neighbour_comp.py`
- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261225-230754-songs-tied-through-others-form-one-group"></a>

## Songs tied through others form one group

Specification `20261225-230754-songs-tied-through-others-form-one-group`, version 1

Songs tied through others form one group.

Serves:

- [Duplicate songs are found from evidence Nomarr can show](curate.md#20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/unit/components/library/test_duplicate_groups_comp.py`

<a id="20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-"></a>

## Songs wait for Lidarr in a stored line that stands still when Lidarr cannot answer properly

Specification `20261224-032104-songs-sent-to-lidarr-wait-in-a-stored-line-that-is-worked-off-one-album-`, version 7

The line survives a restart and is worked off one album folder at a time, songs sent by hand first. It stands still, with the reason shown, while the connection is off or unusable, Lidarr has too many albums in its download queue, or its indexers are paused. When a search finds nothing though no pause is reported, albums that should be found are searched too; when none of them is found either, the line waits, because the indexers are the problem and not the song.

Serves:

- [Every background job can be stopped, and a stopped job ends as cancelled and starts no further work](requirements.md#20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work)
- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)
- [A failed Lidarr request holds up no other](curate.md#20261225-230703-a-failed-lidarr-request-holds-up-no-other)

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`
- `tests/unit/services/test_lidarr_svc.py`
- `ui/src/areas/curate/Lidarr.test.tsx`

<a id="20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt"></a>

## Tag writes make and remove no folders in the library, so programs that watch it are not disturbed

Intent `20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt`, version 4

Other programs watch the library's folders. One of them, Lidarr, stops watching the whole library when a folder disappears while it is being added to its watch, so a tag write makes and removes no folders.

Serves:

- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [A tag write's backup and temporary files are not ingested by the scanner](curate.md#20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner)

Served by:

- [Backup links of tag writes lie flat in one folder, each with a note of its original](curate.md#20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it)

Proven by:

- `tests/unit/components/library/test_work_dir_backup_notes.py`

<a id="20261222-084702-a-batch-of-tag-identities-is-resolved-in-one-query-with-one-condition-pe"></a>

## Tags are looked up with one condition per tag name

Specification `20261222-084702-a-batch-of-tag-identities-is-resolved-in-one-query-with-one-condition-pe`, version 3

PostgreSQL plans a list of (namespace, name, value) triples badly. Conditions grouped by namespace and name, each with its list of values, let a full calibration chunk of about 22,000 tags resolve inside the 30 s statement timeout.

Serves:

- [Work over a library or a result page runs a fixed number of queries and holds one batch in memory](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [A query lists at most 4,000 composite keys](requirements.md#20261225-230622-a-query-lists-at-most-4-000-composite-keys)

Proven by:

- `tests/integration/test_tag_lookup_scale_pg.py`

<a id="20261222-073438-every-temp-file-nomarr-makes-in-a-library-goes-in-root-ignore-nomarr-whi"></a>

## Temporary files of a library live in one work folder that startup empties

Specification `20261222-073438-every-temp-file-nomarr-makes-in-a-library-goes-in-root-ignore-nomarr-whi`, version 2

Temporary copies, backups and conversion files are made in <root>/.ignore/nomarr, on the same filesystem as the songs, because a rename cannot cross filesystems. A song on another filesystem gets its temporary file beside it. At startup, before any write can start, Nomarr empties the folder except a backup whose original file is missing, which is the only copy. Scans never walk .ignore, and Nomarr never deletes anything in it outside its own folder.

Serves:

- [Every library file access stays inside a configured library root, checked on the canonical path](requirements.md#20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked)

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/components/library/test_work_dir_comp.py`

<a id="20261225-230735-the-album-artist-is-albumartist-when-present-otherwise-the-first-artist"></a>

## The album artist is ALBUMARTIST when present, otherwise the first artist

Specification `20261225-230735-the-album-artist-is-albumartist-when-present-otherwise-the-first-artist`, version 1

The album artist is ALBUMARTIST when present, otherwise the first artist.

Serves:

- [A song reads the same whatever file format it is stored in](library.md#20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in)

Proven by:

- `tests/unit/components/library/test_tag_hydration_comp.py`

<a id="20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-"></a>

## The audio of a file changed by another app is compared once per change

Specification `20261221-073412-the-audio-fingerprint-of-a-file-changed-by-another-app-is-compared-once-`, version 5

Comparing means decoding the file, and the file stays changed until someone decides. The verdict is kept, and an unchanged external change is not decoded again.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [A file another app changed keeps that app's edits unless the user chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-061019-format-curation-offers-a-bounded-dry-run-plan-and-explicit-conversion-co"></a>

## The conversion plan is worked out without opening audio files

Specification `20261221-061019-format-curation-offers-a-bounded-dry-run-plan-and-explicit-conversion-co`, version 6

No file is opened, so a whole library is planned in well under a second. It comes from what the database knows and is therefore a prediction: the check for a lossy origin runs only during the conversion.

Serves:

- [A conversion never turns a file into something worse or falsely better](curate.md#20261224-131634-a-conversion-never-turns-a-file-into-something-worse-or-falsely-better)

Proven by:

- `tests/unit/components/conversion/test_format_policy_comp.py`

<a id="20261225-230804-the-edition-wanted-is-the-one-selected-in-lidarr-for-the-album"></a>

## The edition wanted is the one selected in Lidarr for the album

Specification `20261225-230804-the-edition-wanted-is-the-one-selected-in-lidarr-for-the-album`, version 1

When MusicBrainz lacks its length, that of another edition with as many tracks is used, because the playing time is what tells editions apart.

Serves:

- [An album with flagged songs can be sent to Lidarr in one action, without loosening Lidarr's profiles](curate.md#20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with)

Proven by:

- `tests/unit/components/lidarr/test_lidarr_release_comp.py`

<a id="20261225-230713-the-mood-chart-shows-a-mood-and-its-opposite-in-one-row"></a>

## The mood chart shows a mood and its opposite in one row

Intent `20261225-230713-the-mood-chart-shows-a-mood-and-its-opposite-in-one-row`, version 1

The mood chart has one row for a mood and its opposite, in order of the mood's name whatever the counts, and each row is as wide as the library: the opposite on the left, the mood on the right, and the songs that are neither in between. Ranked by count, moods that have nothing to do with each other read as a contest, and a common one looks over-labelled.

Proven by:

- `ui/src/areas/explore/moods.test.ts`

<a id="20261227-055036-the-original-is-deleted-only-while-the-converted-file-is-still-in-place"></a>

## The original is deleted only while the converted file is still in place

Specification `20261227-055036-the-original-is-deleted-only-while-the-converted-file-is-still-in-place`, version 1

The original is deleted only while the converted file Nomarr put beside it is still there, checked right before the delete. When another program changed, replaced or removed that file while the database was updated, the original stays, the record goes back to it and the song is reported as failed.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261225-230750-the-overwrite-decision-is-read-only-from-the-request-body"></a>

## The overwrite decision is read only from the request body

Specification `20261225-230750-the-overwrite-decision-is-read-only-from-the-request-body`, version 1

The decision is read only from the request body; one sent anywhere else is refused, not ignored.

Serves:

- [A file another app changed keeps that app's edits unless the user chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)

Proven by:

- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`

<a id="20261226-024246-the-re-acquire-list-is-rebuilt-from-the-files-themselves"></a>

## The re-acquire list is rebuilt from the files themselves

Intent `20261226-024246-the-re-acquire-list-is-rebuilt-from-the-files-themselves`, version 1

A song belongs on the list because of what its file is, so nobody should have to keep or restore the list by hand. After the library is cleared and scanned and analysed again, the songs that were on it are on it again.

Served by:

- [A converted file carries a note of what it was made from](curate.md#20261226-024250-a-converted-file-carries-a-note-of-what-it-was-made-from)
- [A scan takes a song's source record from the note in its file](curate.md#20261226-024250-a-scan-takes-a-song-s-source-record-from-the-note-in-its-file)
- [Analysis measures the sound of every file that has no source record](analysis.md#20261226-024250-analysis-measures-the-sound-of-every-file-that-has-no-source-record)
- [Writing tags never removes the conversion note](curate.md#20261226-024250-writing-tags-never-removes-the-conversion-note)

Proven by:

- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261225-230703-the-re-acquire-list-shows-what-came-of-each-sent-album-and-when-a-song-l"></a>

## The re-acquire list shows what came of each sent album and when a song leaves it

Intent `20261225-230703-the-re-acquire-list-shows-what-came-of-each-sent-album-and-when-a-song-l`, version 1

The list shows which albums were already sent and what came of them. A song leaves the list when its file is replaced and rescanned, or when it is dismissed, alone or with its album, not when it is sent. When Lidarr has replaced a sent song's file, the list says that the new file is here and that a scan takes it in.

Proven by:

- `tests/characterization/pg_schema/test_lidarr_pg.py`
- `tests/characterization/pg_schema/test_reacquire_albums_pg.py`
- `ui/src/areas/curate/Lidarr.test.tsx`
- `ui/src/areas/curate/reacquireOutcome.test.ts`

<a id="20261226-060350-the-re-acquire-page-says-how-many-songs-it-leaves-out"></a>

## The re-acquire page says how many songs it leaves out

Intent `20261226-060350-the-re-acquire-page-says-how-many-songs-it-leaves-out`, version 1

A song left out without a word would look like a song that is fine. The page gives the number of songs that have no better copy.

Proven by:

- `tests/unit/components/conversion/test_conversion_record.py`
- `tests/unit/facades/test_format_conversion_facade.py`
- `ui/src/areas/curate/Lidarr.test.tsx`

<a id="20261225-230726-the-record-moves-before-the-file-is-replaced-when-the-new-file-has-its-s"></a>

## The record moves before the file is replaced when the new file has its source's name

Specification `20261225-230726-the-record-moves-before-the-file-is-replaced-when-the-new-file-has-its-s`, version 1

When the new file has the name of its source (ALAC to AAC, both .m4a), the song's record is updated first and the file is replaced after it, so a failed database update leaves the original.

Serves:

- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)
- [A converted file keeps the folder and the name of its source](curate.md#20261225-230643-a-converted-file-keeps-the-folder-and-the-name-of-its-source)

<a id="20261227-060411-the-size-and-time-stored-for-a-file-nomarr-wrote-are-those-of-the-file-i"></a>

## The size and time stored for a file Nomarr wrote are those of the file it put in place

Specification `20261227-060411-the-size-and-time-stored-for-a-file-nomarr-wrote-are-those-of-the-file-i`, version 1

The size and time stored for a file Nomarr wrote are those of the file it put in place, read before it is put there. A file another program puts over it right afterwards then differs from what is stored, and the next scan reads it.

Serves:

- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [Converting or relocating audio keeps each file and its database record consistent](curate.md#20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c)

Proven by:

- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`

<a id="20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-"></a>

## The suggested copy to keep is the FLAC one, then the higher bitrate

Specification `20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-`, version 3

One member of a group is marked as the suggested copy to keep: FLAC before anything else, then higher bitrate, larger file, then path.

Serves:

- [Nomarr removes, hides or merges a song only by the user's choice](curate.md#20261225-230708-nomarr-removes-hides-or-merges-a-song-only-by-the-user-s-choice)

Proven by:

- `tests/unit/components/library/test_duplicate_groups_comp.py`

<a id="20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show"></a>

## Two songs are duplicates by recording ID, by fingerprint, or by near-identical sound, and sound alone is not enough

Specification `20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show`, version 5

Sound vectors do not hear language or lyrics, so a match by vectors (cosine similarity of at least 0.995) also needs the same title.

Serves:

- [Duplicate songs are found from evidence Nomarr can show](curate.md#20261224-131634-duplicate-songs-are-found-from-evidence-and-removed-only-by-the-user-s-c)

Proven by:

- `tests/characterization/test_duplicates_pg.py`
- `tests/unit/components/library/test_duplicate_groups_comp.py`
- `tests/unit/facades/test_duplicates_facade.py`

<a id="20261221-012441-genre-curation-lists-unanimous-fixes-first-with-60-voters-on-both-sides"></a>

## Unanimous fixes come first

Specification `20261221-012441-genre-curation-lists-unanimous-fixes-first-with-60-voters-on-both-sides`, version 5

A fix is unanimous when all voters exist and agree completely. These list before all others, however few songs they touch, because they are the ones that need the least thought.

Serves:

- [Genre curation suggests fixes and changes genres only when the user accepts one](curate.md#20261222-034755-genre-curation-suggests-fixes-and-changes-genres-only-when-the-user-acce)

Proven by:

- `tests/unit/components/tagging/test_genre_sound_comp.py`

<a id="20261227-061835-when-one-save-sets-both-artist-and-artists-each-is-stored-as-typed"></a>

## When one save sets both artist and artists, each is stored as typed

Specification `20261227-061835-when-one-save-sets-both-artist-and-artists-each-is-stored-as-typed`, version 1

When one save sets both artist and artists, each is stored as typed and neither follows the other.

Serves:

- [An artist edit in Curate changes the same value in artists too](curate.md#20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-)

Proven by:

- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `ui/src/areas/curate/EditSong.save.test.tsx`

<a id="20261221-102010-mood-replacements-for-the-same-song-serialize-on-the-song-row"></a>

## Writers of one song's moods take turns on the song's row

Specification `20261221-102010-mood-replacements-for-the-same-song-serialize-on-the-song-row`, version 5

The song rows are locked in a fixed order before their mood tags are replaced, so two writers cannot mix their tags or block each other for good.

Serves:

- [A song's mood tags are replaced as one set](curate.md#20261222-034755-a-song-s-mood-tags-are-replaced-as-one-set)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/characterization/test_read_transactions_close_pg.py`
- `tests/unit/persistence/api/test_mood_owner.py`

<a id="20261225-230726-writing-nomarr-s-tags-touches-only-its-own-namespace-and-never-doubles-i"></a>

## Writing Nomarr's tags touches only its own namespace and never doubles it

Specification `20261225-230726-writing-nomarr-s-tags-touches-only-its-own-namespace-and-never-doubles-i`, version 1

Overwriting removes only existing tags in Nomarr's namespace. A key that already carries the namespace does not receive it twice.

Serves:

- [Tags in the nom namespace belong to Nomarr and are not user-editable](requirements.md#20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable)

Proven by:

- `tests/unit/components/tagging/test_isrc_source_metadata.py`

<a id="20261226-024250-writing-tags-never-removes-the-conversion-note"></a>

## Writing tags never removes the conversion note

Specification `20261226-024250-writing-tags-never-removes-the-conversion-note`, version 1

A tag write clears Nomarr's namespace in the file first, and the note is the only copy of its facts once the database is gone. It is written back in every write mode, none included.

Serves:

- [The re-acquire list is rebuilt from the files themselves](curate.md#20261226-024246-the-re-acquire-list-is-rebuilt-from-the-files-themselves)

Proven by:

- `tests/unit/components/tagging/test_conversion_note_write.py`
