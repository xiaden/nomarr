# Library, scans and files

[All specifications](README.md)

<a id="20261221-073411-a-batch-tag-read-returns-one-entry-per-requested-resolvable-song"></a>

## A batch tag read returns one entry per requested resolvable song

Specification `20261221-073411-a-batch-tag-read-returns-one-entry-per-requested-resolvable-song`, version 3

A batch tag read returns one entry for every requested resolvable song, an empty tuple for a song with no tags.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Song listings and tag searches return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)

Proven by:

- `tests/unit/persistence/api/test_library_db.py`

<a id="20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca"></a>

## A dead, stalled or interrupted scan releases its library for the next scan

Intent `20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca`, version 1

A library reads as scanning only while a scan is alive. A scan that dies, stalls or is cut off by a restart is reported as interrupted and the next scan can start. Scan status comes from the library's pipeline state and its latest scan record.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Served by:

- [Library scan status must derive from canonical pipeline and scan state](library.md#20261221-061019-library-scan-status-must-derive-from-canonical-pipeline-and-scan-state)
- [A library's scan status is read from its most recent scan record](library.md#20261221-073410-a-library-s-scan-status-is-read-from-its-most-recent-scan-record)
- [A scan left in progress is reported as interrupted and recovered on restart or on the next scan](library.md#20261221-073410-a-scan-left-in-progress-is-reported-as-interrupted-and-recovered-on-rest)
- [A scanning library is stale when its scan record has no recent heartbeat](library.md#20261221-073410-a-scanning-library-is-stale-when-its-scan-record-has-no-recent-heartbeat)
- [A quick scan remembers a folder only after its missing songs are removed](library.md#20261224-111040-a-quick-scan-remembers-a-folder-only-after-its-missing-songs-are-removed)

Proven by:

- `tests/unit/components/library/test_library_song_state_batches.py`
- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261221-073410-a-discovered-file-whose-stored-row-cannot-be-rebased-in-place-is-added-a"></a>

## A discovered file whose stored row cannot be rebased in place is added as a new file, never dropped

Specification `20261221-073410-a-discovered-file-whose-stored-row-cannot-be-rebased-in-place-is-added-a`, version 3

If a file keeps its normalized path but its absolute path changed and the stored row cannot be rebased in place, no relocation is applied and the file goes through the normal new-file upsert and is counted as added.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261221-073410-a-file-counts-as-audio-for-scanning-by-its-lower-cased-extension"></a>

## A file counts as audio for scanning by its lower-cased extension

Specification `20261221-073410-a-file-counts-as-audio-for-scanning-by-its-lower-cased-extension`, version 5

A file counts as audio for scanning and path checks when its lower-cased extension is in the supported-audio set (AUDIO_EXTENSIONS, a constant in nomarr/helpers/constants); a file with no extension or any other extension is not audio. The set holds only the formats whose tags Nomarr writes: MP3, M4A, MP4, FLAC, OGG and Opus. Scans and the file watcher use the same set and ignore everything else, WAV, AAC, AIFF, WavPack, APE and WMA included.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/helpers/test_files_helper.py`

<a id="20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic"></a>

## A file's MusicBrainz IDs are read from every container into five canonical source tags

Specification `20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic`, version 1

The identifiers a file carries are read from ID3 (UFID http://musicbrainz.org for the recording, TXXX MusicBrainz ... Id frames for the rest), MP4 freeform MusicBrainz ... Id atoms and Vorbis/Opus MUSICBRAINZ_... comments into the canonical tags musicbrainz_recordingid, musicbrainz_artistid (one value per artist), musicbrainz_albumid (release), musicbrainz_releasegroupid and musicbrainz_workid, lower-case. A value that is not a UUID is ignored; 'Release Track Id' (the track on a release) is not the recording and is not read. The first recording, release, release group and work ID of a file win; all artist IDs are kept, de-duplicated.

Serves:

- [A song's MusicBrainz IDs are source metadata read from its own file](requirements.md#20261223-054046-a-song-s-musicbrainz-ids-are-source-metadata-read-from-its-own-file)

Proven by:

- `tests/unit/components/library/test_musicbrainz_ids_comp.py`

<a id="20261221-073410-a-folder-scan-refreshes-an-existing-song-when-its-modification-time-or-f"></a>

## A folder scan refreshes an existing song when its modification time or file size differs from the stored values

Specification `20261221-073410-a-folder-scan-refreshes-an-existing-song-when-its-modification-time-or-f`, version 3

During a folder scan an existing song is modified, and refreshed, when its modification time or its file size differs from the stored values; a size change with an unchanged modification time counts.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_file_batch_scanner_comp.py`

<a id="20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone"></a>

## A folder that lists empty is not proof that its songs are gone

Specification `20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone`, version 2

A scan that finds no entry in a folder, or finds only Nomarr's own work folder at the library root, leaves the folder's songs recorded, unless the folder's modified time is newer than anything Nomarr recorded at or below it. Then the folder was emptied, and the scan removes its songs. A mount point and the library root never count as emptied. Why: an unmounted share also lists empty, but its bare directory keeps its old time, while removing files updates it. Programs such as Lidarr move an album to a new folder name and leave the old folder behind.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-"></a>

## A label's share of a song (research) is the fraction of audible song it covers, cut by the head's measured mode

Specification `20261221-073411-a-label-s-share-of-a-song-is-the-fraction-of-audible-song-it-covers-cut-`, version 3

"This song is x% happy": a head's per-patch score stream is cut by the mode its measurement supports: embedding (fraction of audible embedding sections whose mean reaches the cut-off), own (the head's own score stream segmented with the head's own threshold) or vocal (gender only: patches the voice head marks sung). Silence never counts, and a song with nothing audible or sung has no value. Each head is read from its chosen class ("Relaxed", not "Not relaxed"), using the same min-max calibration as the mood tiers. The share is a research reading for the mood index and research scripts; it is not written to songs.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/unit/components/ml/segmentation/test_head_share_comp.py`

<a id="20261221-061019-library-scans-enforce-one-active-scan-and-typed-scan-state"></a>

## A library has at most one active scan, enforced by the database

Specification `20261221-061019-library-scans-enforce-one-active-scan-and-typed-scan-state`, version 5

A library has at most one active scan, and the database enforces it, so two scans started at once cannot both run. Recording progress or completion for a library with no scan, or for a scan that is no longer the library's current one, raises.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/unit/persistence/api/test_issue_162_lifecycle_oracles.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_scans_domain.py`
- `tests/unit/persistence/database/test_scan_repo.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/workflows/library/test_scan_setup_wf_pipeline.py`

<a id="20261223-194624-a-library-name-holds-no-slash-and-no-percent-sign"></a>

## A library name holds no slash and no percent sign

Specification `20261223-194624-a-library-name-holds-no-slash-and-no-percent-sign`, version 1

Creating or renaming a library to a name with / or % is refused, and a name made from the folder's name drops the percent sign. Why: the name is part of web addresses.

Serves:

- [A library name is unique](library.md#20261222-034755-a-library-name-is-unique)

Proven by:

- `tests/unit/services/domain/test_library_svc_admin.py`

<a id="20261222-034755-a-library-name-is-unique"></a>

## A library name is unique

Intent `20261222-034755-a-library-name-is-unique`, version 1

Creating, renaming or updating a library onto an existing name is refused, including when two creates race.

Served by:

- [Library names travel in URLs as percent-encoded UTF-8 and round-trip exactly](api.md#20261221-073410-library-names-travel-in-urls-as-percent-encoded-utf-8-and-round-trip-exa)
- [A library name holds no slash and no percent sign](library.md#20261223-194624-a-library-name-holds-no-slash-and-no-percent-sign)

Proven by:

- `tests/unit/components/library/test_library_admin_comp.py`
- `tests/unit/components/library/test_update_library_metadata_comp.py`
- `tests/unit/persistence/database/test_library_repo.py`
- `tests/unit/services/domain/test_library_svc_admin.py`

<a id="20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ"></a>

## A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance

Intent `20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ`, version 1

For one library, incompatible lifecycle work takes turns: a conflicting request is answered with a conflict and the current detail, background work waits and resumes, and a finished or failed operation frees its place.

Served by:

- [A library has at most one active scan, enforced by the database](library.md#20261221-061019-library-scans-enforce-one-active-scan-and-typed-scan-state)
- [Represent independent file-processing dimensions as persisted state axes](library.md#20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes)
- [A library's scan status is read from its most recent scan record](library.md#20261221-073410-a-library-s-scan-status-is-read-from-its-most-recent-scan-record)
- [A scan left in progress is reported as interrupted and recovered on restart or on the next scan](library.md#20261221-073410-a-scan-left-in-progress-is-reported-as-interrupted-and-recovered-on-rest)
- [Clearing library data stops all library work first and never reports success for a failed clear](library.md#20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r)
- [Deleting a library first stops its watcher and quiesces its tasks, and is refused if a task does not stop](library.md#20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is)
- [Changing a library's file-write mode is refused during a tag write, otherwise atomic and counted](build.md#20261222-023510-changing-a-library-s-file-write-mode-is-refused-during-a-tag-write-other)
- [A per-file tag write reads the scan state without taking a lock](build.md#20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock)
- [A dead, stalled or interrupted scan releases its library for the next scan](library.md#20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca)
- [Library lifecycle work is admitted through one shared boundary](library.md#20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary)

Proven by:

- `tests/unit/interfaces/web/test_library_auto_write_toggle.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261223-194624-a-library-watcher-retries-a-refused-scan-and-is-restarted-when-it-is-not"></a>

## A library watcher retries a refused scan and is restarted when it is not running

Specification `20261223-194624-a-library-watcher-retries-a-refused-scan-and-is-restarted-when-it-is-not`, version 1

A change that meets a busy library is scanned after a retry delay (a constant in nomarr/helpers/constants). A watcher that never started or that died is started again at the next periodic check, whose interval is also a constant.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/services/test_file_watcher_svc.py`

<a id="20261221-073411-a-library-with-no-ml-work-left-is-completed-by-an-idle-worker-and-queues"></a>

## A library with no ML work left is completed by an idle worker and queues calibration

Specification `20261221-073411-a-library-with-no-ml-work-left-is-completed-by-an-idle-worker-and-queues`, version 4

When a library has no ML work left the worker moves its ML axis to ML_processed; with enough tagged songs (the internal calibration minimum, a constant in nomarr/helpers/constants) it also moves calibration to not-calibrated and sends one calibration trigger frame to the parent; a library failing with LookupError (deleted) is skipped and later libraries still complete; a broken pipe on the trigger is swallowed.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)
- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/services/infrastructure/test_worker_idle_path_pipeline.py`

<a id="20261221-073410-a-library-s-scan-status-is-read-from-its-most-recent-scan-record"></a>

## A library's scan status is read from its most recent scan record

Specification `20261221-073410-a-library-s-scan-status-is-read-from-its-most-recent-scan-record`, version 3

A library's current scan is its most recent scan record, and its scan status is read from it.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)
- [A dead, stalled or interrupted scan releases its library for the next scan](library.md#20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca)

Proven by:

- `tests/unit/persistence/database/test_scan_repo.py`

<a id="20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file"></a>

## A per-file stat failure that is not mount-level is isolated to that file

Specification `20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file`, version 3

A per-file stat failure that is not mount-level (permission denied, not-a-directory, symlink loop, disk full, read-only, unknown) counts one failed file, adds a warning, keeps the folder reconciled and its other files discovered; a folder whose only audio entries failed is still reported (zero files, nonzero failed) so it can never be classed as vanished. Mount-level kinds (storage unavailable, unconfirmed missing, transient I/O) are not isolated: they mark the folder uninspected.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/components/library/test_folder_analysis_comp.py`

<a id="20261224-111040-a-quick-scan-remembers-a-folder-only-after-its-missing-songs-are-removed"></a>

## A quick scan remembers a folder only after its missing songs are removed

Intent `20261224-111040-a-quick-scan-remembers-a-folder-only-after-its-missing-songs-are-removed`, version 1

A folder is remembered as checked only after the records of its missing songs are removed.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)
- [A dead, stalled or interrupted scan releases its library for the next scan](library.md#20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca)

Proven by:

- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261223-084721-a-scan-deletes-missing-songs-with-one-statement-per-bounded-chunk"></a>

## A scan deletes missing songs with one statement per bounded chunk

Specification `20261223-084721-a-scan-deletes-missing-songs-with-one-statement-per-bounded-chunk`, version 1

Songs whose files are gone are deleted by (library, physical path) with one DELETE per chunk of SONG_DELETE_BATCH paths, after one library lookup per chunk and with no per-song read. The call returns the number of songs removed; paths with no row are skipped, another library's song at the same path is untouched, and derived rows go through the foreign-key cascade. A library without a library_uuid is refused before any delete.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/test_scan_persistence_pg.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`

<a id="20261221-073410-a-scan-left-in-progress-is-reported-as-interrupted-and-recovered-on-rest"></a>

## A scan left in progress is reported as interrupted and recovered on restart or on the next scan

Specification `20261221-073410-a-scan-left-in-progress-is-reported-as-interrupted-and-recovered-on-rest`, version 3

A scan record left in progress is reported as interrupted together with its scan type so a restart can recover it. On startup a library whose pipeline says scanning but has no running scan task returns to not_scanned and its scan record is marked error ("Scan interrupted by server restart"); a record still in progress when a new scan starts is closed as error ("Scan interrupted") so the one-active-scan rule does not block the new scan.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)
- [A dead, stalled or interrupted scan releases its library for the next scan](library.md#20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca)

Proven by:

- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/services/test_pipeline_job_endings.py`
- `tests/unit/services/test_pipeline_jobs.py`

<a id="20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s"></a>

## A scan removes songs whose files are no longer on disk, only within the scanned library

Specification `20261221-061020-a-scan-removes-songs-whose-files-are-no-longer-on-disk-only-within-the-s`, version 3

Files no longer present are removed by looking up each path inside the scanning library only, so a song with the same relative path in another library is never touched.

Serves:

- [Removing or clearing library data leaves nothing built from the removed songs](requirements.md#20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_library_song_mutation_comp.py`
- `tests/unit/persistence/database/test_song_repo.py`

<a id="20261221-073410-a-scan-retries-a-failed-folder-read-once"></a>

## A scan retries a failed folder read once

Specification `20261221-073410-a-scan-retries-a-failed-folder-read-once`, version 3

A folder whose read fails is retried once; if the retry succeeds the folder is reconciled normally (its missing rows removed, no failure counted, no warning).

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261221-073410-a-scan-skips-a-directory-named-like-audio-and-counts-any-other-non-regul"></a>

## A scan skips a directory named like audio and counts any other non-regular audio-named entry as a failed file

Specification `20261221-073410-a-scan-skips-a-directory-named-like-audio-and-counts-any-other-non-regul`, version 3

A directory whose name ends like audio (an artist folder called "cafe.wav") is skipped quietly and left to the folder walk. Any other audio-named entry that is not a regular file (a named pipe) is a failed file with a warning, and its folder is still reported rather than dropped.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/components/library/test_folder_analysis_comp.py`

<a id="20261224-111040-a-scan-the-file-watcher-is-refused-is-tried-again"></a>

## A scan the file watcher is refused is tried again

Intent `20261224-111040-a-scan-the-file-watcher-is-refused-is-tried-again`, version 1

A scan the file watcher asks for is tried again when it is refused because the library is busy.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/services/test_file_watcher_debounce.py`

<a id="20261221-073410-a-scanning-library-is-stale-when-its-scan-record-has-no-recent-heartbeat"></a>

## A scanning library is stale when its scan record has no recent heartbeat

Specification `20261221-073410-a-scanning-library-is-stale-when-its-scan-record-has-no-recent-heartbeat`, version 3

A library whose pipeline state is scanning is stale when its scan record has no heartbeat (or, lacking one, start time) newer than the timeout (default 5 minutes); a recent heartbeat keeps it live.

Serves:

- [A dead, stalled or interrupted scan releases its library for the next scan](library.md#20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca)

Proven by:

- `tests/unit/components/library/test_scan_lifecycle_comp.py`

<a id="20261224-111039-a-season-mark-a-person-decided-or-made-stays-when-the-file-is-replaced-b"></a>

## A season mark a person decided or made stays when the file is replaced by another recording

Intent `20261224-111039-a-season-mark-a-person-decided-or-made-stays-when-the-file-is-replaced-b`, version 1

When a song is re-imported because its file holds other audio, a confirmed or rejected season mark, and one a person made, moves to the new record. A suggestion read from the old file does not.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A song is seasonal on the user's word; inferred seasonal marks are suggestions the user reviews first](requirements.md#20261223-055500-a-song-is-seasonal-on-the-user-s-word-inferred-seasonal-marks-are-sugges)

Proven by:

- `tests/characterization/pg_schema/test_song_reimport_scanned_pg.py`
- `tests/characterization/test_scan_replaced_reacquire_pg.py`

<a id="20261224-111039-a-song-edited-while-its-file-is-being-written-is-written-again"></a>

## A song edited while its file is being written is written again

Intent `20261224-111039-a-song-edited-while-its-file-is-being-written-is-written-again`, version 1

A song whose tags changed while its file was being written stays queued for another write.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/components/library/test_reconciliation_comp.py`

<a id="20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas"></a>

## A song is addressed by a token of its library UUID and path

Specification `20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas`, version 5

Outside persistence a song is addressed only by an opaque token encoding its library's UUID and its normalized library-relative path. The same song always gets the same token, across restarts. A malformed token is the caller's error (400) and changes nothing; a well-formed token for a song that does not exist is 404. Moving a file makes the new token resolve and the old one resolve to nothing, keeping the song's tags and states. A song added again after removal is a new song carrying nothing of the old one.

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/characterization/pg_schema/test_resolve_song_ids_pg.py`
- `tests/characterization/test_ml_write_typed_aggregate.py`
- `tests/characterization/test_song_move_atomic_intent.py`
- `tests/characterization/test_song_semantic_boundary.py`
- `tests/characterization/test_song_typed_boundary_failure_safety.py`
- `tests/integration/test_library_uuid_locator_identity_pg.py`
- `tests/unit/components/library/test_song_carrier_locator_projection.py`
- `tests/unit/components/navidrome/test_locator_projection_lifecycle.py`
- `tests/unit/components/tagging/test_tag_query_comp.py`
- `tests/unit/helpers/dataclasses/test_song_tag_dataclass.py`
- `tests/unit/helpers/test_song_locator_codec.py`
- `tests/unit/interfaces/api/test_library_id_codec.py`
- `tests/unit/interfaces/web/test_songs_if.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/interfaces/web/test_vectors_if.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/persistence/database/test_vector_repo.py`
- `tests/unit/persistence/mappers/test_song_mapper.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/services/domain/test_library_svc_query.py`
- `tests/unit/services/domain/test_library_svc_songs.py`
- `tests/unit/services/domain/test_metadata_svc.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/services/domain/test_tagging_svc_query.py`
- `tests/unit/services/domain/test_tagging_svc_search.py`
- `tests/unit/services/domain/test_vector_search_svc.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip"></a>

## A song whose hydration errored does not hold back tag writing; it is skipped until it is hydrated

Specification `20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip`, version 1

Tag writing for a library is refused while any of its songs is waiting for hydration: not hydrated and not errored. A song that is not hydrated and errored is not waiting (it is retried only through Retry errored), so it does not count toward that refusal. Tag writing never writes a song that is not hydrated: such songs are neither claimed for writing nor counted as remaining write work, so a run with only those left completes. Once the song is hydrated it is written like any other.

Proven by:

- `tests/characterization/test_errored_hydration_write_admission.py`

<a id="20261224-111040-a-tag-value-too-long-to-store-is-cut"></a>

## A tag value too long to store is cut

Intent `20261224-111040-a-tag-value-too-long-to-store-is-cut`, version 1

A tag value longer than the database can hold is cut to fit, so the song still goes through.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/components/metadata/test_entity_seeding_comp.py`

<a id="20261221-073410-a-task-s-completion-hook-runs-before-complete-is-published-and-a-failing"></a>

## A task's completion hook runs before complete is published and a failing hook ends the task in error

Specification `20261221-073410-a-task-s-completion-hook-runs-before-complete-is-published-and-a-failing`, version 3

The completion hook runs before "complete" is published, and if it raises the task ends in error ("on_complete failed: ...") with its result kept; the hook is skipped when the task errors or is cancelled.

Serves:

- [A background task ends complete, cancelled or errored, with one run per task id](workers.md#20261222-034755-a-background-task-ends-complete-cancelled-or-errored-with-one-run-per-ta)

Proven by:

- `tests/unit/services/infrastructure/test_background_task_svc.py`

<a id="20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing"></a>

## Adding songs initialises their state in one transaction or adds nothing

Specification `20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing`, version 3

Adding songs to a library writes the song rows and initialises the processing state of only the genuinely new songs in one transaction: if state initialisation (or the row write) fails the whole add is rolled back with no compensating delete, the error propagates, no song exists without its state, and repeating the same idempotent add succeeds. A batch may span libraries: each library's songs are written under that library, all in the same transaction, so a failure in any library adds nothing from any of them. A batch commits exactly once and returns locators in input order; a command without scan data is refused before any write.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)

Proven by:

- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`

<a id="20261222-023510-an-oserror-is-classified-by-errno-alone"></a>

## An OSError is classified by errno alone

Specification `20261222-023510-an-oserror-is-classified-by-errno-alone`, version 2

Every OSError is classified into a failure kind from its errno alone, never from the exception subclass: ENOENT unconfirmed_missing; EACCES/EPERM permission_denied; ENOTDIR/EISDIR/EEXIST wrong_resource_type; EINVAL/ENAMETOOLONG/ELOOP invalid_path (so a symlink loop is invalid_path); ESTALE/ENOTCONN/EHOSTDOWN/ENODEV/EREMOTEIO/ENXIO storage_unavailable; EIO/ETIMEDOUT/EAGAIN/EINTR transient_io; ENOSPC storage_full; EROFS read_only_fs; a missing or unmapped errno is unknown.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/helpers/test_fs_contract.py`

<a id="20261221-073410-background-task-cleanup-removes-only-finished-tasks"></a>

## Background task cleanup removes only finished tasks

Specification `20261221-073410-background-task-cleanup-removes-only-finished-tasks`, version 3

Cleanup of background tasks removes only finished tasks.

Serves:

- [A background task ends complete, cancelled or errored, with one run per task id](workers.md#20261222-034755-a-background-task-ends-complete-cancelled-or-errored-with-one-run-per-ta)

Proven by:

- `tests/unit/services/infrastructure/test_background_task_svc.py`

<a id="20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t"></a>

## Background tasks allow one running task per id and are stopped through their stop event

Specification `20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t`, version 3

Starting a task id that is already running is refused; cancel signals the task's stop event (false when not running); cancel-and-join signals then waits and is true when the task finished or is unknown, false when it is still running after the timeout.

Serves:

- [A background task ends complete, cancelled or errored, with one run per task id](workers.md#20261222-034755-a-background-task-ends-complete-cancelled-or-errored-with-one-run-per-ta)

Proven by:

- `tests/unit/services/infrastructure/test_background_task_svc.py`

<a id="20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio"></a>

## Browser playback transcodes ALAC to a cached AAC copy

Specification `20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio`, version 2

When a supported MP4-family library audio file contains Apple Lossless audio, playback serves a browser-playable AAC copy instead of the original. Converted copies are cached by source-file version, reused on subsequent playback requests, and old cached copies are pruned to a bounded cache size. Seeking works on the served media; conversion failures are reported rather than returning a misleading successful playback response. Audio using other codecs, or playback without a configured cache, continues to serve the original file.

Serves:

- [Playing a song never changes the library audio](requirements.md#20261221-101950-playing-a-song-never-changes-the-library-audio)

Proven by:

- `tests/unit/components/library/test_playback_audio_comp.py`
- `tests/unit/interfaces/test_song_playback.py`

<a id="20261223-084721-calibration-apply-finds-the-paths-of-the-songs-awaiting-calibration-in-o"></a>

## Calibration apply finds the paths of the songs awaiting calibration in one statement

Specification `20261223-084721-calibration-apply-finds-the-paths-of-the-songs-awaiting-calibration-in-o`, version 1

Starting a calibration apply reads the paths of each enabled library's tagged, not-calibrated songs with one query ordered by normalized path. The number of statements does not grow with the number of songs.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/pg_schema/test_uncalibrated_paths_pg.py`

<a id="20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r"></a>

## Clearing library data stops all library work first and never reports success for a failed clear

Specification `20261221-073410-clearing-library-data-is-refused-when-its-preconditions-fail-and-never-r`, version 5

Clearing library data stops the file watchers, the ML and tag-reading workers, the section and sound index builds and every pipeline job (each library's scan, tag write and format job, and calibration generation and apply), then clears. Afterwards the watchers and the workers that were running start again, also when the clear fails. It needs a configured library root (otherwise refused: "Library root not configured", HTTP 400). If any of that work does not stop in time the clear is refused (HTTP 409) and nothing is cleared. Any other failure answers 500, and a failed or partial clear never answers success. Settings > Maintenance offers it behind a confirmation that says what goes and what stays.

Serves:

- [Every background job can be stopped, and a stopped job ends as cancelled and starts no further work](requirements.md#20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work)
- [Removing or clearing library data leaves nothing built from the removed songs](requirements.md#20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-)
- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/unit/components/library/test_library_admin_comp.py`
- `tests/unit/facades/test_library_clear.py`
- `tests/unit/interfaces/web/test_library_clear_data_if.py`

<a id="20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging"></a>

## Configured library watchers trigger bounded scans without tagging

Specification `20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging`, version 3

When a library watcher is enabled, filesystem changes trigger library scans rather than ML tagging: event-mode changes are filtered to supported audio, playlist, and image files, hidden and temporary files are ignored, and changes are debounced and coalesced into one scan request per affected library (the scan's folder cache limits what is re-walked). Poll mode periodically requests a quick library scan and is suitable for mounts where filesystem events are unreliable. Watchers must not act on paths outside their library root, and switching a library to off must stop its watcher and clear its pending changes.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/services/test_file_watcher_svc.py`
- `tests/unit/services/test_pipeline_jobs.py`

<a id="20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is"></a>

## Deleting a library first stops its watcher and quiesces its tasks, and is refused if a task does not stop

Specification `20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is`, version 3

Deleting a library stops its file watcher if observed, then cancels and joins its three UUID-keyed tasks (scan, tag write, format conversion) before removing persistence state; if a task does not stop within the timeout the delete raises and nothing is deleted, and the API answers 409 with the reason while scan or other work on the library is active.

Serves:

- [Every background job can be stopped, and a stopped job ends as cancelled and starts no further work](requirements.md#20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work)
- [Removing or clearing library data leaves nothing built from the removed songs](requirements.md#20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-)
- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/unit/interfaces/web/test_library_crud_if.py`
- `tests/unit/services/domain/test_library_svc_admin.py`

<a id="20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-"></a>

## Every library has a unique, unchanging UUID that song tokens are built from

Specification `20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-`, version 4

Every library has a required, unique UUID. Song tokens are built from it plus the song's normalized path, so renaming a library or changing its root path changes no token. A library is resolved by its UUID even when the name or path it was given is stale.

Serves:

- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/characterization/test_public_facade_semantic_concurrency.py`
- `tests/integration/test_library_uuid_locator_identity_pg.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/components/library/test_song_carrier_locator_projection.py`
- `tests/unit/components/navidrome/test_locator_projection_lifecycle.py`
- `tests/unit/helpers/test_song_locator_codec.py`
- `tests/unit/interfaces/api/test_library_id_codec.py`
- `tests/unit/persistence/api/test_facade_domain_boundary.py`
- `tests/unit/persistence/api/test_facade_identity_bridge.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_scans_domain.py`
- `tests/unit/persistence/database/test_library_repo.py`
- `tests/unit/persistence/database/test_scan_repo.py`
- `tests/unit/persistence/mappers/test_library_mapper.py`
- `tests/unit/persistence/mappers/test_song_mapper.py`
- `tests/unit/persistence/migrations/test_current_schema_baseline.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261222-034800-filesystem-outcomes-use-one-typed-vocabulary"></a>

## Filesystem outcomes use one typed vocabulary

Specification `20261222-034800-filesystem-outcomes-use-one-typed-vocabulary`, version 1

Path resolution checks validity without existence checks. Failures carry presence (present, absent, unknown), kind and errno; absence counts as proven only with the scanner's same-pass enumeration.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/infrastructure/test_path_comp.py`
- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/components/library/test_library_admin_comp.py`
- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/components/library/test_library_root_comp.py`
- `tests/unit/components/library/test_reconcile_paths_comp.py`
- `tests/unit/components/library/test_scan_absence_comp.py`
- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/helpers/test_files_helper.py`
- `tests/unit/helpers/test_fs_contract.py`
- `tests/unit/services/test_file_watcher_svc.py`
- `tests/unit/workflows/library/test_reconcile_paths_wf.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`
- `tests/unit/workflows/library/test_scan_wf_preflight_failure.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-073410-finding-a-song-by-bare-path-across-all-libraries-returns-it-only-when-ex"></a>

## Finding a song by bare path across all libraries returns it only when exactly one library holds that path

Specification `20261221-073410-finding-a-song-by-bare-path-across-all-libraries-returns-it-only-when-ex`, version 2

Finding a song by bare path across all libraries returns it only when exactly one library holds that path.

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)

Proven by:

- `tests/unit/persistence/database/test_song_repo.py`

<a id="20261221-102010-folder-discovery-measures-up-to-8-folders-at-once-and-returns-them-in-wa"></a>

## Folder discovery measures a fixed number of folders at once and returns them in walk order

Specification `20261221-102010-folder-discovery-measures-up-to-8-folders-at-once-and-returns-them-in-wa`, version 3

Folder discovery measures folders on a fixed number of worker threads at once (DISCOVERY_CONCURRENCY, a constant in nomarr/helpers/constants; each thread measures one folder, one stat per audio file) and returns them in walk order whichever measurement finishes first, so a network mount is not walked one round trip at a time.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`

<a id="20261222-023509-folder-listing-returns-a-folder-s-subtree-or-its-direct-members-scoped-t"></a>

## Folder listing returns a folder's subtree or its direct members, scoped to one library

Specification `20261222-023509-folder-listing-returns-a-folder-s-subtree-or-its-direct-members-scoped-t`, version 2

Listing the songs of a folder returns the folder's whole subtree, and listing the exact folder returns only its direct members; an empty or "." folder means the library root (root-level songs only for the exact form). Both are scoped to one library and never return another library's songs.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Song listings and tag searches return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)

Proven by:

- `tests/characterization/test_scan_persistence_pg.py`
- `tests/unit/persistence/database/test_song_repo.py`

<a id="20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov"></a>

## Folder scan records are stored per library path and stale ones are removed after a scan

Specification `20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov`, version 3

The scan keeps one cached record per folder, found by library and relative path, holding modification time and file count. The library root has no record. After a scan, records for folders that no longer exist on disk are deleted.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/components/library/test_library_scan_file_ops_folder_record.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_songs_folder_domain.py`
- `tests/unit/persistence/database/test_folder_repo.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261223-054122-hydration-stores-a-file-s-musicbrainz-ids-as-ordinary-source-tags-and-ta"></a>

## Hydration stores a file's MusicBrainz IDs as ordinary source tags and tag writes leave them alone

Specification `20261223-054122-hydration-stores-a-file-s-musicbrainz-ids-as-ordinary-source-tags-and-ta`, version 1

Reading a file into the database stores each MusicBrainz identifier as a tag in the default namespace (like the ISRC), replaced on rehydration with the file's current values and absent when the file carries none. They are not in the nom: namespace, and a tag write never rewrites them in the file. Songs read before this existed get them on the next Repair tags.

Serves:

- [A song's MusicBrainz IDs are source metadata read from its own file](requirements.md#20261223-054046-a-song-s-musicbrainz-ids-are-source-metadata-read-from-its-own-file)

Proven by:

- `tests/unit/components/library/test_musicbrainz_ids_comp.py`

<a id="20261221-073411-idle-workers-find-libraries-whose-ml-tagging-has-finished"></a>

## Idle workers find libraries whose ML tagging has finished

Specification `20261221-073411-idle-workers-find-libraries-whose-ml-tagging-has-finished`, version 3

Idle workers ask which libraries have finished ML tagging: a library is reported, with its song count as the tagged count, only when its ML stage is in progress and its count of not-processed songs is zero (counts only, never loading song rows, because this runs on every idle poll).

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/components/library/test_library_records_comp.py`

<a id="20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes"></a>

## Library automation settings have explicit watch and file-write modes

Specification `20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes`, version 3

Each library shall persist and expose explicit watch_mode and file_write_mode settings. watch_mode is one of off, event, or poll and defaults to off; file_write_mode is one of none, minimal, or full and defaults to full. Invalid values shall be rejected at the library component boundary. Changing settings shall update the corresponding automation behavior without requiring callers to manipulate persistence columns directly.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/characterization/test_issue_192_write_mode_transition.py`
- `tests/unit/components/library/test_library_admin_comp.py`
- `tests/unit/components/library/test_library_admin_comp_pipeline.py`
- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/helpers/dataclasses/test_library_domain_contracts.py`
- `tests/unit/interfaces/v1/test_library_types.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/services/test_file_watcher_svc.py`
- `tests/unit/services/test_pipeline_jobs.py`

<a id="20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary"></a>

## Library lifecycle work is admitted through one shared boundary

Specification `20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary`, version 1

Scan, hydration, tag-write and destructive maintenance operations are admitted through one shared boundary that is safe under concurrent callers. Tag writes wait for hydration and scans wait for admitted tag writes.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/characterization/test_hydration_admission_concurrency.py`
- `tests/characterization/test_pipeline_admission_concurrency.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/persistence/api/test_issue_162_lifecycle_oracles.py`
- `tests/unit/persistence/api/test_issue_192_write_mode_transition.py`
- `tests/unit/persistence/database/test_song_hydration_repo.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/workflows/library/test_scan_setup_wf_pipeline.py`
- `tests/unit/workflows/library/test_scan_wf_preflight_failure.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261221-102010-library-list-counts-and-scoped-library-statistics-are-database-aggregate"></a>

## Library list counts and scoped library statistics are database aggregates

Specification `20261221-102010-library-list-counts-and-scoped-library-statistics-are-database-aggregate`, version 1

Library list counts and scoped library statistics (file count, distinct artists and albums, total duration and size, untagged count) are computed by SQL aggregates in the database.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/components/library/test_library_song_query_comp.py`

<a id="20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-"></a>

## Library move detection uses stored audio fingerprints and never deletes source files

Specification `20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-`, version 5

When a full scan finds a library row whose file is gone, it preserves the existing library metadata for a newly discovered file that has the same stored audio fingerprint, by updating that record to the replacement path. A match counts as a move only when exactly one candidate is genuinely absent, belongs to the same library, and has a compatible duration (within one second when both durations are known); an ambiguous match is not a move. The candidate lookup is library-scoped and bounded (the bound is a constant in nomarr/helpers/constants) and reports whether the listing is complete; when it is incomplete no move is declared even if exactly one visible candidate is absent, and the new file is treated as new. Fingerprint-based move detection is used only when the library already holds stored fingerprints; otherwise absent rows are removed by the scan's absence cleanup. Fingerprints for new files may be computed concurrently with a bounded worker pool; failure to compute one (an empty result) skips move detection for that file. Fingerprint computation is bounded to a leading span of the audio (a constant in nomarr/helpers/constants). The scan stores the fingerprints it computed for new songs, so the ML worker does not recompute them.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_move_detection_comp.py`
- `tests/unit/components/ml/audio/test_ml_chromaprint_comp.py`
- `tests/unit/persistence/api/test_library_songs_folder_domain.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261221-061019-library-scan-status-must-derive-from-canonical-pipeline-and-scan-state"></a>

## Library scan status must derive from canonical pipeline and scan state

Specification `20261221-061019-library-scan-status-must-derive-from-canonical-pipeline-and-scan-state`, version 4

Library scan status must use the persisted library pipeline state as the authoritative activity state, while scan documents persist scan progress, timestamps, type, and errors. The externally returned scan status must be derived deterministically from those records: a scanning pipeline state reports scanning; otherwise an error reports error, a completed timestamp reports complete, and the absence of both reports idle. Scan status has one source: the pipeline state and the scan record.

Serves:

- [A dead, stalled or interrupted scan releases its library for the next scan](library.md#20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca)

Proven by:

- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/components/library/test_work_status_comp.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`

<a id="20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr"></a>

## Library scanning supports cached quick and full scans per library and preserves tagged files on moves

Specification `20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr`, version 6

A library scan is requested per library as either a quick scan or a full scan. A quick scan may skip a folder whose filesystem modification time and supported-audio file count are unchanged and in which no known song's file differs on disk in modified time or size, while a full scan revisits every folder. A quick scan reconciles only the folders it walked because they changed or vanished, and defers recovery of untracked folders to the full scan. A scan records what changed on disk; reading audio tags and ML inference are separate background work. On completion a library with at least one song is handed to the background pipeline (ML stage in progress), while a library with no songs returns the ML stage to not-processed so nothing waits on ML work that does not exist. A full scan removes database rows for files that are absent from disk once absence is corroborated, and never treats a folder it could not inspect as vanished. Scan state exposes started, progress, completion, and error outcomes, and a failed scan does not report successful completion. The web API distinguishes a missing library (404), an already-running or conflicting operation (409), and other scan failures (500) rather than collapsing them into one result.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/characterization/test_quick_scan_in_place_edit_pg.py`
- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/components/library/test_scan_absence_comp.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/interfaces/web/test_library_scan_if.py`
- `tests/unit/workflows/library/test_quick_scan_skip_decision.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`
- `tests/unit/workflows/library/test_scan_wf_preflight_failure.py`

<a id="20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters"></a>

## Library song search exposes bounded paginated metadata and tag filters

Specification `20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters`, version 5

The authenticated library browser searches the library's songs by bounded free-text metadata and optional artist, album, tag-key, tag-value and tagged-status filters, returning song metadata and normalized tag values with a total count, limit and offset. Limits and offsets are bounded and the tag-key/value choices come from distinct indexed values, so callers can page through results without an unbounded query or unrestricted database expression. Results are ordered deterministically by artist, then album, then title, compared case-insensitively, with songs lacking a value sorting after those that have one.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/pg_schema/test_song_search_pg.py`
- `tests/unit/components/library/test_library_song_query_comp.py`
- `tests/unit/interfaces/web/test_songs_if.py`
- `tests/unit/services/domain/test_tagging_svc_search.py`

<a id="20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi"></a>

## Metadata browsing exposes bounded read-only entity and relationship navigation

Specification `20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi`, version 2

The authenticated metadata API must expose artists, albums, labels, genres, and years as searchable, paginated entity lists with totals, entity lookup, and paginated song listings per entity. The entity collections are a finite allow-list (artist, album, label, genre, year) and any other collection must be rejected by request validation; list and listing limits are bounded. Traversals must exist from album to artists and from artist to albums, each returning deduplicated entities in display-name order. These endpoints must not mutate library metadata.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)
- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/interfaces/web/test_metadata_if.py`
- `tests/unit/services/domain/test_metadata_svc.py`

<a id="20261221-061018-keep-library-scans-fast-and-decouple-metadata-extraction-from-ml-work"></a>

## Modified files return to pending metadata extraction and unchanged files are left alone

Specification `20261221-061018-keep-library-scans-fast-and-decouple-metadata-extraction-from-ml-work`, version 3

A file that changed on disk is returned to the pending metadata-extraction state so its tags are refreshed by the background extraction pass; an unchanged file is not reprocessed.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261224-111040-moving-a-library-folder-makes-the-next-quick-scan-check-everything"></a>

## Moving a library folder makes the next quick scan check everything

Intent `20261224-111040-moving-a-library-folder-makes-the-next-quick-scan-check-everything`, version 1

Changing the root folder of a library makes its next quick scan check every folder again.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)

Proven by:

- `tests/unit/services/domain/test_library_svc_admin.py`

<a id="20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation"></a>

## Orphaned tag cleanup deletes only tag definitions no song uses

Specification `20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation`, version 5

The maintenance action deletes every tag definition that no song carries and reports how many it found and deleted. A definition any song still carries is never deleted, so the cleanup is safe by design and has no preview mode.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [Every operation that changes data reports what it changed](requirements.md#20261221-173300-every-operation-that-changes-data-reports-what-it-changed)

Proven by:

- `tests/unit/components/library/test_song_tags_comp.py`
- `tests/unit/interfaces/web/test_songs_if.py`
- `tests/unit/persistence/api/test_facade_contracts.py`
- `tests/unit/persistence/api/test_facade_regression.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/workflows/library/test_cleanup_orphaned_tags_wf.py`
- `tests/unit/workflows/library/test_file_tags_io_wf.py`

<a id="20261223-084721-per-folder-scan-progress-is-written-at-most-once-per-interval"></a>

## Per-folder scan progress is written at most once per interval

Specification `20261223-084721-per-folder-scan-progress-is-written-at-most-once-per-interval`, version 1

Both scan workflows record per-folder progress through one throttle: the first value is written at once, later values at most once per SCAN_PROGRESS_INTERVAL_MS (1000 ms), and the completion update always writes the final value. Writes of total, status and error are never throttled. The interval is far below the five minute heartbeat staleness timeout, so a running scan stays fresh.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/components/library/test_scan_progress_throttle.py`

<a id="20261221-073411-pruning-orphaned-songs-deletes-songs-without-an-owning-library-and-retur"></a>

## Pruning orphaned songs deletes songs without an owning library and returns the count

Specification `20261221-073411-pruning-orphaned-songs-deletes-songs-without-an-owning-library-and-retur`, version 3

Pruning orphaned songs deletes every song row with no owning library (with its derived data by cascade) and returns only the number removed, 0 when none.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Removing or clearing library data leaves nothing built from the removed songs](requirements.md#20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-)

Proven by:

- `tests/unit/persistence/api/test_library_db.py`

<a id="20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded"></a>

## Reading the songs in a state is library-scoped, deterministic and bounded

Specification `20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded`, version 3

Reading the songs in a state returns for each song a candidate with its locator, domain Song and sorted state names; duplicates are de-duplicated; an unresolvable library gives an empty result; a song whose owning library is missing is omitted; ordering is (library name, root path, normalized path), or newest activity first with the limit applied by the database; the read restricted to supplied songs of one library (empty input or unknown library gives an empty list) never consults other libraries.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Song listings and tag searches return every match from the library asked for, in a stable order](library.md#20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked)

Proven by:

- `tests/unit/persistence/api/test_library_db.py`

<a id="20261223-084721-recording-scan-progress-is-one-guarded-statement"></a>

## Recording scan progress is one guarded statement

Specification `20261223-084721-recording-scan-progress-is-one-guarded-statement`, version 2

A progress or heartbeat write updates the latest scan of the library, found by the library's UUID, or by its natural key when the caller has no UUID, in a single UPDATE and a single commit, and returns nothing. It never changes an older scan. A missing library raises LookupError; a library with no scan, or whose scan is no longer the latest, raises ValueError.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/characterization/test_scan_persistence_pg.py`
- `tests/unit/persistence/api/test_library_scans_domain.py`

<a id="20261223-194624-removing-a-library-deletes-its-songs-in-batches-before-the-library-itsel"></a>

## Removing a library deletes its songs in batches before the library itself

Specification `20261223-194624-removing-a-library-deletes-its-songs-in-batches-before-the-library-itsel`, version 1

Songs are deleted in batches (a constant in nomarr/helpers/constants), each its own transaction, and the library row goes last. An interrupted removal can be requested again and continues with the songs that are left.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)

Proven by:

- `tests/unit/persistence/database/test_library_repo.py`

<a id="20261221-073410-removing-a-song-by-locator-deletes-only-that-song-and-its-derived-data"></a>

## Removing a song by locator deletes only that song and its derived data

Specification `20261221-073410-removing-a-song-by-locator-deletes-only-that-song-and-its-derived-data`, version 4

Removing a song by locator deletes that song, and its tag edges, state assignments, calibration marker, derived streams and vectors go with it by cascade; nothing else is deleted.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/persistence/api/test_song_failure_safety.py`

<a id="20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes"></a>

## Represent independent file-processing dimensions as persisted state axes

Specification `20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes`, version 4

File processing status is represented by explicit, independently transitionable state axes persisted as per-song state assignments. Each boolean axis has positive and negative poles, initialization places new files at the negative pole for every axis, and transitions validate that both endpoints belong to the same axis while preserving unrelated state assignments. The axes are processed, calibrated, written, tags_current/tags_not_fresh, hydrated, scanned, vectors_extracted and errored; scans and downstream workers transition the axis of the step they finish rather than infer completion from unrelated axes. A library with no stored pipeline rows reads as the defaults (not scanned, not ML processed, not calibrated, not written). Setting a pipeline axis rejects an unknown axis name and a state that does not belong to the axis and returns the resulting state. Libraries can be listed by axis state and are returned as domain Library values.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/characterization/test_song_typed_boundary_failure_safety.py`
- `tests/integration/test_song_upsert_state_boundary_pg.py`
- `tests/unit/components/library/test_library_song_state_comp.py`
- `tests/unit/components/ml/calibration/test_ml_calibration_state_comp.py`
- `tests/unit/helpers/test_file_states.py`
- `tests/unit/persistence/api/test_issue_162_lifecycle_oracles.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`
- `tests/unit/persistence/database/test_pipeline_repo_state_query.py`
- `tests/unit/persistence/database/test_song_state_repo.py`
- `tests/unit/services/infrastructure/test_worker_idle_path_pipeline.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea"></a>

## Rescanning a library never resets the processing state of songs it already knows, except a flagged song whose audio was replaced

Specification `20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea`, version 7

When a scan stores discovered files it separates paths already in the library from new ones. Only new songs get their initial processing state; existing songs keep their ML and calibration state, and a file that changed on disk returns to pending metadata extraction (hydration). A rescan updates only what it read from the file (size, modified time, duration); an existing song keeps its stored audio fingerprint and the time Nomarr first saw it, because a rescan re-reads tags, not audio. The one exception is a changed file whose song is flagged for re-acquiring: the scan fingerprints it, and when the audio is another one the song is re-imported and analysed again. Other changed files are not fingerprinted, because that takes a full decode per file. A new song always goes through ML tagging: songs carry no tagger version, so tags already in a file are never taken as Nomarr's current output.

Serves:

- [A library scan is a fast filesystem pass; reading audio tags and ML tagging are separate background work](requirements.md#20261222-023508-a-library-scan-is-a-fast-filesystem-pass-reading-audio-tags-and-ml-taggi)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/pg_schema/test_rescan_keeps_fingerprint_pg.py`
- `tests/characterization/test_scan_replaced_reacquire_pg.py`
- `tests/characterization/test_song_typed_boundary_failure_safety.py`
- `tests/integration/test_song_upsert_state_boundary_pg.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/persistence/database/test_song_state_repo.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261221-073412-retrying-errored-songs-resets-their-error-and-processed-state"></a>

## Retrying errored songs resets their error and processed state

Specification `20261221-073412-retrying-errored-songs-resets-their-error-and-processed-state`, version 3

Retrying errored songs transitions the selected songs from errored to not-errored and from processed to not-processed so workers pick them up again, and returns the retried count; with explicit songs it retries only those that are errored, with none it retries every errored song in the library.

Serves:

- [A song is worked on by one background worker at a time, and pending work survives restarts](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

Proven by:

- `tests/unit/services/domain/test_library_svc_songs.py`

<a id="20261222-072230-scans-never-walk-the-tag-writer-s-temp-folder-at-the-library-root"></a>

## Scans never walk the shared .ignore folder at the library root

Specification `20261222-072230-scans-never-walk-the-tag-writer-s-temp-folder-at-the-library-root`, version 2

Folder discovery skips .ignore directly under the library root as a whole: it holds Nomarr's work folder and other programs' files, never songs. Other folders whose names start with a dot are scanned as usual; real artist folders use such names.

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`

<a id="20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked"></a>

## Song listings and tag searches return every match from the library asked for, in a stable order

Intent `20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked`, version 1

A read over songs or tags is scoped to the requested library, returns every match or pages through them explicitly, and orders results the same way every time.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Served by:

- [Numeric tag search orders songs by closeness to a target value](curate.md#20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value)
- [Tag search returns songs by exact value or substring with a count](curate.md#20261221-073410-tag-search-returns-songs-by-exact-value-or-substring-with-a-count)
- [A batch tag read returns one entry per requested resolvable song](library.md#20261221-073411-a-batch-tag-read-returns-one-entry-per-requested-resolvable-song)
- [Reading the songs in a state is library-scoped, deterministic and bounded](library.md#20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded)
- [Folder listing returns a folder's subtree or its direct members, scoped to one library](library.md#20261222-023509-folder-listing-returns-a-folder-s-subtree-or-its-direct-members-scoped-t)

Proven by:

- `tests/characterization/test_song_tag_literal_search_pg.py`

<a id="20261221-073410-song-play-links-are-signed-per-song-and-expire"></a>

## Song play links are signed per song and expire

Specification `20261221-073410-song-play-links-are-signed-per-song-and-expire`, version 3

Because the browser audio element cannot send a session header, playback uses short-lived HMAC-signed links: a link plays only the song it was signed for, a changed expiry or signature is refused with 403, and an expired link is refused.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)
- [The browser plays songs through short-lived signed links, not the session](requirements.md#20261222-231257-the-browser-plays-songs-through-short-lived-signed-links-not-the-session)

Proven by:

- `tests/unit/interfaces/test_song_playback.py`

<a id="20261221-061057-song-tag-activity-timestamps-support-recent-tag-status-and-velocity-quer"></a>

## Song tag activity timestamps support recent-tag status and velocity queries

Specification `20261221-061057-song-tag-activity-timestamps-support-recent-tag-status-and-velocity-quer`, version 2

The song persistence model must retain the timestamp of the most recent successful tag write. Tagging operations must update this timestamp, and status and velocity queries must use it together with scan activity where appropriate.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/unit/components/library/test_library_song_query_comp.py`
- `tests/unit/persistence/database/test_song_repo.py`

<a id="20261221-073410-song-timestamp-and-fingerprint-writes-return-a-typed-outcome"></a>

## Song timestamp and fingerprint writes return a typed outcome

Specification `20261221-073410-song-timestamp-and-fingerprint-writes-return-a-typed-outcome`, version 3

Writing a song's modified time, last-tagged time or chromaprint by locator returns a typed outcome rather than raising for business results: UPDATED, UNCHANGED (equal value, no update issued), STALE_VALUE, INVALID_VALUE (non-integer, boolean or negative timestamp, or malformed chromaprint; nothing touched) or MISSING_LOCATOR (library or song no longer resolves; nothing written). Operational failures (retryable, ambiguous commit, other) are raised, not returned. A higher timestamp than the stored one updates the song and a lower one is STALE_VALUE; a chromaprint write may carry a precondition (expect no value, or a specific current value), and a mismatch, or a concurrent change that makes the conditional update touch no row, is STALE_VALUE.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)

Proven by:

- `tests/unit/persistence/api/test_song_failure_safety.py`
- `tests/unit/persistence/api/test_song_recovery_concurrency.py`

<a id="20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple"></a>

## Tag-write reconciliation uses bounded retries and reports partial completion

Specification `20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple`, version 3

A tag-write reconciliation run must terminate as complete when all eligible files are written, partial when files remain pending but no eligible candidate remains, or cancelled when cancellation is requested with work outstanding. Each file receives a bounded number of attempts per run (the retry policy in nomarr/helpers/constants/retry_policy.py), with a fixed bounded, cancellation-responsive delay between retryable failures; non-retryable failures are excluded immediately and exhausted files are excluded for the remainder of that run. Attempt counts and exclusions are run-local, so a later run may retry pending files with a fresh budget. Partial completion is surfaced distinctly while failed files remain unwritten and resumable; the pipeline returns to write-ready, and a Navidrome rescan occurs only after a full drain. The typed filesystem failure facts determine retryability, not human-readable error strings.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Every background job can be stopped, and a stopped job ends as cancelled and starts no further work](requirements.md#20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work)

Proven by:

- `tests/characterization/test_tag_write_terminal_failure.py`
- `tests/unit/components/library/test_work_status_comp.py`
- `tests/unit/services/domain/test_library_svc_query.py`
- `tests/unit/services/infrastructure/test_background_task_svc.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`

<a id="20261221-073412-the-errored-listing-reports-the-true-errored-count-as-its-total"></a>

## The errored listing reports the true errored count as its total

Specification `20261221-073412-the-errored-listing-reports-the-true-errored-count-as-its-total`, version 3

The errored-songs listing returns the errored-state count as its total while the list contains only songs whose locator still resolves, so the total can exceed the list length.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/services/domain/test_library_svc_query.py`

<a id="20261223-084721-the-file-watcher-debounces-events-with-one-thread-however-many-events-ar"></a>

## The file watcher debounces events with one thread however many events arrive

Specification `20261223-084721-the-file-watcher-debounces-events-with-one-thread-however-many-events-ar`, version 1

An event-mode library watcher records only the affected library id and pushes that library's quiet-period deadline forward. A single debounce thread starts one scan per affected library once debounce_seconds pass without events; the thread count and the pending state do not grow with the number of events. An event arriving while the scans are being started is kept for the next quiet period. No scan starts after the watcher stops.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/services/test_file_watcher_debounce.py`

<a id="20261221-073410-the-library-data-reset-is-all-or-nothing"></a>

## The library data reset clears derived library data and calibration, and keeps configuration

Specification `20261221-073410-the-library-data-reset-is-all-or-nothing`, version 5

The reset clears songs, folders, scans, pipeline state, tags and song-tag links, song-state assignments, output streams and vectors (also for libraries with no songs), and the calibration: calibration state and history and the calibration version and last run. It preserves the configured libraries, the ML model registry and outputs, other settings, worker health and claims and the canonical song-state set. Repeating it is harmless; the session stays usable for a retry after a failure, and a committed reset survives closing and reopening the database.

Serves:

- [Removing or clearing library data leaves nothing built from the removed songs](requirements.md#20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-)
- [Research data and library data are cleared separately](requirements.md#20261221-145533-research-data-and-library-data-are-cleared-separately)

Proven by:

- `tests/characterization/pg_schema/test_library_reset_pg.py`

<a id="20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl"></a>

## The Library map screen draws on a canvas and discloses its layers: map, plain explanation, power tools

Specification `20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl`, version 4

The Map tab in Explore draws all points on one canvas (never one DOM node per song), in a mixed order so that no colour always lies on top, with wheel and pinch zoom, drag pan, a colour picker (strongest mood, genre family or one mood), a hover label (title and artist) and a tap that opens the song panel, whose Make a mix like this opens Make a mix with the song filled in. The default view is the map alone; an Explain layer says in plain words that songs which sound alike sit close together and distances are approximate; an Advanced layer holds the sound model and the colouring detail. How the map is laid out and rebuilding it are in Settings, Indexes. What a person picked (a dot, a box, a line) stays when songs arrive, and the page says so when a redraw dropped it. While the layout is missing or building the screen shows the build state with progress instead of an empty map. Text lives in ui/src/copy/.

Serves:

- [Explore shows the whole library as one zoomable map where songs that sound alike sit close together](requirements.md#20261223-055500-explore-shows-the-whole-library-as-one-zoomable-map-where-songs-that-sou)

Proven by:

- `ui/src/areas/explore/libraryMap.test.ts`
- `ui/src/areas/explore/mapDots.test.ts`

<a id="20261223-054503-the-pipeline-status-counts-songs-awaiting-calibration-with-one-count"></a>

## The pipeline status counts songs awaiting calibration with one COUNT

Specification `20261223-054503-the-pipeline-status-counts-songs-awaiting-calibration-with-one-count`, version 1

The per-library pipeline status reports how many tagged songs are not calibrated as a single SQL COUNT over songs that are both processed and not_calibrated; it never loads the songs, because the status is recomputed for every open events stream about once a second. The count equals the number of songs holding both states.

Proven by:

- `tests/characterization/pg_schema/test_count_uncalibrated_pg.py`

<a id="20261222-070920-while-a-scan-is-still-finding-files-its-count-of-audio-files-found-so-fa"></a>

## While a scan is still finding files, its count of audio files found so far grows and the UI shows it

Specification `20261222-070920-while-a-scan-is-still-finding-files-its-count-of-audio-files-found-so-fa`, version 1

Folder discovery reports the running count of audio files it has measured to its caller at most once per DISCOVERY_PROGRESS_INTERVAL_MS, on the calling thread. Quick and full scans write that count as the scan's files_found while files_processed is still 0. The Pipeline stage line reads 'Finding your files… N found' with an indeterminate bar until files are being checked, then 'X of Y files checked' with a determinate bar.

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`
- `ui/src/lib/stage.test.ts`

<a id="20261221-073412-work-status-gives-each-library-one-pipeline-state"></a>

## Work status gives each library one pipeline state

Specification `20261221-073412-work-status-gives-each-library-one-pipeline-state`, version 2

For each library the work status reports one pipeline state: idle when it has no pipeline state; scanning while the scan axis is scanning; otherwise the first incomplete axis in the order scan, ML, calibration, write mapped to scan_ready, ml_ready or ml_running, awaiting_calibration or calibrating, write_ready or writing; done when every axis is terminal.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/unit/components/library/test_work_status_comp.py`
- `tests/unit/services/domain/test_library_svc_query.py`

<a id="20261221-073412-work-status-is-busy-when-any-library-has-stage-work-in-progress-or-pendi"></a>

## Work status is busy when any library has stage work in progress or pending

Specification `20261221-073412-work-status-is-busy-when-any-library-has-stage-work-in-progress-or-pendi`, version 2

The overall status is busy when any library is scanning, ML-processing, calibrating or writing, or work is pending, and not busy when every stage is terminal with nothing pending.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/unit/components/library/test_work_status_comp.py`
- `tests/unit/services/domain/test_library_svc_query.py`

<a id="20261221-073412-work-status-velocity-is-files-per-minute-over-the-recent-tag-window"></a>

## Work status velocity is files per minute over the recent-tag window

Specification `20261221-073412-work-status-velocity-is-files-per-minute-over-the-recent-tag-window`, version 2

Velocity is files per minute over the recent-tag window (zero when nothing was tagged recently, with no time estimate); minutes remaining is pending files divided by velocity.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

Proven by:

- `tests/unit/components/library/test_work_status_comp.py`
