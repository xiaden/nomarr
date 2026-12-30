# Library, scans and files

[All specifications](README.md)

<a id="20261224-111040-a-scan-the-file-watcher-is-refused-is-tried-again"></a>

## A change the file watcher saw is not lost because the library was busy

Intent `20261224-111040-a-scan-the-file-watcher-is-refused-is-tried-again`, version 3

A scan the file watcher asks for is tried again when it is refused because the library is busy.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/services/test_file_watcher_debounce.py`

<a id="20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca"></a>

## A dead, stalled or interrupted scan releases its library for the next scan

Intent `20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca`, version 3

A library reads as scanning only while a scan is alive. A scan that dies, stalls or is cut off by a restart is reported as interrupted and the next scan can start. Scan status comes from the library's pipeline state and its latest scan record.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](requirements.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Served by:

- [A late write of an older scan changes nothing](library.md#20261225-230648-a-late-write-of-an-older-scan-changes-nothing)

Proven by:

- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/components/library/test_library_song_state_batches.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/components/library/test_work_status_comp.py`
- `tests/unit/persistence/database/test_scan_repo.py`
- `tests/unit/services/test_pipeline_job_endings.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/workflows/library/test_scan_wf_preflight_failure.py`

<a id="20261225-230735-a-directory-named-like-audio-is-walked-as-a-folder"></a>

## A directory named like audio is walked as a folder

Specification `20261225-230735-a-directory-named-like-audio-is-walked-as-a-folder`, version 1

A directory named like audio is walked as a folder, never read as a file.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_file_batch_scanner_comp.py`

<a id="20261225-230735-a-failing-mount-makes-the-folder-uninspected"></a>

## A failing mount makes the folder uninspected

Specification `20261225-230735-a-failing-mount-makes-the-folder-uninspected`, version 1

Failures of the mount (storage unavailable, transient I/O) mark the whole folder uninspected, so its songs are not taken for gone. A listing that fails is tried once more first.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/components/library/test_scan_absence_comp.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261230-005335-a-file-another-program-is-still-converting-is-not-a-song"></a>

## A file another program is still converting is not a song

Intent `20261230-005335-a-file-another-program-is-still-converting-is-not-a-song`, version 1

A file whose name ends in .converted before its format, such as song.converted.opus, is another program's conversion in progress or one that failed. Scans and the file watcher ignore it, whatever the format, and a song already stored for one is removed by the next scan of its folder.

Proven by:

- `tests/characterization/test_quick_scan_in_place_edit_pg.py`
- `tests/unit/services/test_file_watcher_svc.py`

<a id="20261225-230801-a-file-counts-as-changed-when-its-modified-time-or-its-size-differs"></a>

## A file counts as changed when its modified time or its size differs

Specification `20261225-230801-a-file-counts-as-changed-when-its-modified-time-or-its-size-differs`, version 1

A file counts as changed when its modified time or its size differs from what is stored. An unchanged file is left alone.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/components/library/test_file_batch_scanner_comp.py`

<a id="20261225-230658-a-file-watcher-that-is-not-running-is-started-again"></a>

## A file watcher that is not running is started again

Intent `20261225-230658-a-file-watcher-that-is-not-running-is-started-again`, version 1

A watcher that never started or that died is started again at the next periodic check.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/services/test_file_watcher_svc.py`

<a id="20261225-230648-a-filter-or-folder-listing-returns-exactly-what-was-asked-for"></a>

## A filter or folder listing returns exactly what was asked for

Intent `20261225-230648-a-filter-or-folder-listing-returns-exactly-what-was-asked-for`, version 1

A filter on artist or album matches the whole value. A folder lists its own songs, or those of its subfolders too when asked.

Served by:

- [In the search box a: and al: take one word, or several in quotes](interface.md#20261226-060352-in-the-search-box-a-and-al-take-one-word-or-several-in-quotes)

Proven by:

- `tests/unit/components/library/test_library_song_query_comp.py`
- `tests/unit/persistence/database/test_song_repo.py`

<a id="20261225-230702-a-folder-counts-as-checked-only-after-the-records-of-its-missing-songs-a"></a>

## A folder counts as checked only after the records of its missing songs are removed

Intent `20261225-230702-a-folder-counts-as-checked-only-after-the-records-of-its-missing-songs-a`, version 1

A folder is remembered as checked only after the records of its missing songs are removed.

Proven by:

- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone"></a>

## A folder that lists empty is not proof that its songs are gone

Intent `20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone`, version 4

A scan that finds no entry in a folder, or finds only Nomarr's own work folder at the library root, leaves the folder's songs recorded, unless the folder's modified time is newer than anything Nomarr recorded at or below it. Then the folder was emptied, and the scan removes its songs. A mount point and the library root never count as emptied. Why: an unmounted share also lists empty, but its bare directory keeps its old time, while removing files updates it. Programs such as Lidarr move an album to a new folder name and leave the old folder behind.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261225-230703-a-full-scan-revisits-every-folder-and-a-quick-scan-leaves-unknown-folder"></a>

## A full scan revisits every folder and a quick scan leaves unknown folders to it

Intent `20261225-230703-a-full-scan-revisits-every-folder-and-a-quick-scan-leaves-unknown-folder`, version 1

A full scan revisits every folder. A quick scan leaves the songs of folders it has no record of to the full scan.

Proven by:

- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261225-230648-a-late-write-of-an-older-scan-changes-nothing"></a>

## A late write of an older scan changes nothing

Intent `20261225-230648-a-late-write-of-an-older-scan-changes-nothing`, version 1

A late write of an older scan changes nothing.

Serves:

- [A dead, stalled or interrupted scan releases its library for the next scan](library.md#20261222-034757-a-dead-stalled-or-interrupted-scan-releases-its-library-for-the-next-sca)

Proven by:

- `tests/unit/persistence/api/test_library_scans_domain.py`
- `tests/unit/persistence/database/test_scan_repo.py`

<a id="20261223-194624-removing-a-library-deletes-its-songs-in-batches-before-the-library-itsel"></a>

## A library is removed songs first, in batches, the library last

Specification `20261223-194624-removing-a-library-deletes-its-songs-in-batches-before-the-library-itsel`, version 3

Deleting everything at once would outlast the statement timeout. An interrupted removal can be requested again and goes on with the songs that are left.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)

Proven by:

- `tests/unit/persistence/database/test_library_repo.py`

<a id="20261225-230638-a-library-name-can-be-part-of-a-web-address"></a>

## A library name can be part of a web address

Intent `20261225-230638-a-library-name-can-be-part-of-a-web-address`, version 1

A name with a slash or a percent sign is refused, because the name is part of web addresses. Any other name comes back from an address exactly as it was.

Proven by:

- `tests/unit/interfaces/api/test_library_id_codec.py`
- `tests/unit/services/domain/test_library_svc_admin.py`

<a id="20261222-034755-a-library-name-is-unique"></a>

## A library name is unique

Intent `20261222-034755-a-library-name-is-unique`, version 3

Creating, renaming or updating a library onto an existing name is refused, including when two creates race.

Proven by:

- `tests/unit/components/library/test_library_admin_comp.py`
- `tests/unit/components/library/test_update_library_metadata_comp.py`
- `tests/unit/persistence/database/test_library_repo.py`
- `tests/unit/services/domain/test_library_svc_admin.py`

<a id="20261224-131634-a-library-stays-the-same-library-when-it-is-renamed-or-moved"></a>

## A library stays the same library when it is renamed or moved

Intent `20261224-131634-a-library-stays-the-same-library-when-it-is-renamed-or-moved`, version 1

A scan, a job or a page that started before the change goes on with the same library and reads its current name and folder.

Proven by:

- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/api/test_library_scans_domain.py`
- `tests/unit/persistence/database/test_scan_repo.py`

<a id="20261225-230735-a-malformed-song-token-is-answered-with-400-and-a-missing-song-with-404"></a>

## A malformed song token is answered with 400 and a missing song with 404

Specification `20261225-230735-a-malformed-song-token-is-answered-with-400-and-a-missing-song-with-404`, version 1

A malformed token is the caller's error (400) and changes nothing; a well-formed token for a song that does not exist is 404.

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/characterization/test_song_move_atomic_intent.py`
- `tests/unit/components/navidrome/test_locator_projection_lifecycle.py`
- `tests/unit/helpers/test_song_locator_codec.py`
- `tests/unit/interfaces/web/test_navidrome_if.py`
- `tests/unit/interfaces/web/test_songs_if.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`

<a id="20261222-023510-an-oserror-is-classified-by-errno-alone"></a>

## A missing file counts as gone only when a listing proves it; errors are classified by errno alone

Specification `20261222-023510-an-oserror-is-classified-by-errno-alone`, version 4

Exception subclasses do not tell an unmounted share from a missing file. ENOENT is therefore only "unconfirmed missing", stale handles and dead hosts are "storage unavailable", and an unknown errno stays unknown. Absence is proven only by the scanner's own listing of the folder in the same pass.

Serves:

- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/infrastructure/test_path_comp.py`
- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/components/library/test_library_admin_comp.py`
- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/components/library/test_library_root_comp.py`
- `tests/unit/components/library/test_scan_absence_comp.py`
- `tests/unit/components/tagging/test_safe_write_comp.py`
- `tests/unit/components/tagging/test_tagging_writer_comp.py`
- `tests/unit/helpers/test_files_helper.py`
- `tests/unit/helpers/test_fs_contract.py`
- `tests/unit/services/test_file_watcher_svc.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`
- `tests/unit/workflows/library/test_scan_wf_preflight_failure.py`

<a id="20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-"></a>

## A moved file is recognised by its audio fingerprint, and only when there is exactly one candidate

Specification `20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-`, version 6

When a scan finds a file gone and a new one with the same stored fingerprint, the record moves to the new path and keeps everything Nomarr knows. It counts as a move only when exactly one candidate is genuinely absent, belongs to the same library, and has a duration within one second when both are known; when the list of candidates is cut short no move is declared at all. A song that cannot be fingerprinted counts as new.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/characterization/test_scan_replaced_reacquire_pg.py`
- `tests/characterization/test_song_move_atomic_intent.py`
- `tests/unit/components/library/test_move_detection_comp.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261226-060352-a-new-recording-in-the-file-of-a-song-with-no-better-copy-is-measured-af"></a>

## A new recording in the file of a song with no better copy is measured afresh

Specification `20261226-060352-a-new-recording-in-the-file-of-a-song-with-no-better-copy-is-measured-af`, version 1

The mark says something about one copy. A scan compares the fingerprint of the changed file of a marked song as it does for a song on the list.

Serves:

- [A song leaves the re-acquire list when Lidarr's lossless copy is no better](curate.md#20261226-060350-a-song-leaves-the-re-acquire-list-when-lidarr-s-lossless-copy-is-no-bett)

Proven by:

- `tests/unit/components/library/test_replaced_files_comp.py`

<a id="20261225-230736-a-play-link-ends-soon-after-its-song"></a>

## A play link ends soon after its song

Specification `20261225-230736-a-play-link-ends-soon-after-its-song`, version 1

A link works for the length of its song and a quarter of an hour more. It is that short because its signature is in the address, which a proxy may log.

Serves:

- [A play link opens one song for a short time and nothing else](api.md#20261224-131634-a-play-link-opens-one-song-for-a-short-time-and-nothing-else)

Proven by:

- `tests/unit/interfaces/test_song_playback.py`

<a id="20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed"></a>

## A quick scan skips a folder only when nothing in it can have changed

Intent `20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed`, version 3

A quick scan may skip a folder whose modified time and audio file count are unchanged and in which no known song's file differs on disk or is no longer there.

Served by:

- [A folder that only Nomarr's own tag writes changed keeps its quick-scan cache](analysis.md#20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-)
- [A tag write stores the file's new modified time and size together](curate.md#20261223-053001-a-tag-write-stores-the-rewritten-file-s-modified-time-and-size-together)

Proven by:

- `tests/characterization/test_quick_scan_in_place_edit_pg.py`
- `tests/unit/components/library/test_library_scan_file_ops_folder_record.py`
- `tests/unit/workflows/library/test_quick_scan_skip_decision.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261226-060350-a-request-refused-because-the-library-is-busy-says-so-in-a-plain-sentenc"></a>

## A request refused because the library is busy says so in a plain sentence

Intent `20261226-060350-a-request-refused-because-the-library-is-busy-says-so-in-a-plain-sentenc`, version 1

The user can only wait for the scan or tag write to end, so the page says that instead of an error number.

Serves:

- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)

Proven by:

- `ui/src/areas/home/FullRescan.test.tsx`
- `ui/src/lib/api.test.ts`

<a id="20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea"></a>

## A rescan re-reads tags but not audio, except for a changed file flagged for a better copy

Specification `20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea`, version 9

Comparing the audio takes a full decode per file, so an existing song keeps its fingerprint and its analysis when its file changes. A changed file whose song is flagged for re-acquiring is fingerprinted, and when the audio is another one the song is imported and analysed again. When that fingerprint cannot be made, the song and its flag stay as they are.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/pg_schema/test_rescan_keeps_fingerprint_pg.py`
- `tests/characterization/pg_schema/test_song_reimport_scanned_pg.py`
- `tests/characterization/test_scan_replaced_reacquire_pg.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261225-230745-a-scan-fingerprints-the-new-files-of-a-folder-together"></a>

## A scan fingerprints the new files of a folder together

Specification `20261225-230745-a-scan-fingerprints-the-new-files-of-a-folder-together`, version 1

The new files of a folder are fingerprinted together too, because each one is a full decode, and each fingerprint is stored with its own song.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/components/library/test_move_detection_comp.py`

<a id="20261221-102010-folder-discovery-measures-up-to-8-folders-at-once-and-returns-them-in-wa"></a>

## A scan measures folders on several threads and returns them in walk order

Specification `20261221-102010-folder-discovery-measures-up-to-8-folders-at-once-and-returns-them-in-wa`, version 6

On a network mount each file costs a round trip, so folders are measured on a fixed number of threads. The result comes in walk order whichever measurement finishes first.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/components/library/test_folder_analysis_comp.py`

<a id="20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo"></a>

## A scan only records what changed on disk; reading tags and analysis follow as separate work

Intent `20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo`, version 2

A library scan walks folders and records what changed on disk. Reading audio tags and analysis are separate background work that the scan only makes pending, so a scan never waits on them.

Served by:

- [A watched library is scanned by file events, or by a timer where events do not arrive](library.md#20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging)
- [Only formats whose tags Nomarr can write count as audio](library.md#20261221-073410-a-file-counts-as-audio-for-scanning-by-its-lower-cased-extension)
- [A scan measures folders on several threads and returns them in walk order](library.md#20261221-102010-folder-discovery-measures-up-to-8-folders-at-once-and-returns-them-in-wa)
- [A change the file watcher saw is not lost because the library was busy](library.md#20261224-111040-a-scan-the-file-watcher-is-refused-is-tried-again)
- [The watcher counts a rename into place and ignores reads](library.md#20261224-131930-the-watcher-counts-a-rename-into-place-and-ignores-reads)
- [A file watcher that is not running is started again](library.md#20261225-230658-a-file-watcher-that-is-not-running-is-started-again)
- [A scan fingerprints the new files of a folder together](library.md#20261225-230745-a-scan-fingerprints-the-new-files-of-a-folder-together)
- [A file counts as changed when its modified time or its size differs](library.md#20261225-230801-a-file-counts-as-changed-when-its-modified-time-or-its-size-differs)
- [The watcher starts a scan only for audio, playlist and image files](library.md#20261225-230804-the-watcher-starts-a-scan-only-for-audio-playlist-and-image-files)

Proven by:

- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261225-230613-a-song-added-again-after-removal-is-a-new-song"></a>

## A song added again after removal is a new song

Intent `20261225-230613-a-song-added-again-after-removal-is-a-new-song`, version 1

A song added again after removal is a new song carrying nothing of the old one.

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/characterization/test_song_typed_boundary_failure_safety.py`
- `tests/unit/components/navidrome/test_locator_projection_lifecycle.py`

<a id="20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas"></a>

## A song is addressed by a token of its library's UUID and its path

Specification `20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas`, version 7

Outside persistence a song is addressed only by an opaque token encoding its library's UUID and its normalized library-relative path. Renaming a library or changing its root folder changes no token. The same song always gets the same token. A path alone names a song only when one library holds it.

Serves:

- [A request naming a missing entity fails closed](requirements.md#20261221-101950-a-request-naming-a-missing-entity-fails-closed)
- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)

Proven by:

- `tests/characterization/pg_schema/test_resolve_song_ids_pg.py`
- `tests/characterization/test_song_semantic_boundary.py`
- `tests/integration/test_library_uuid_locator_identity_pg.py`
- `tests/unit/components/library/test_song_carrier_locator_projection.py`
- `tests/unit/components/navidrome/test_descriptor_match_comp.py`
- `tests/unit/components/navidrome/test_locator_projection_lifecycle.py`
- `tests/unit/components/tagging/test_tag_query_comp.py`
- `tests/unit/helpers/test_song_locator_codec.py`
- `tests/unit/interfaces/web/test_songs_if.py`
- `tests/unit/interfaces/web/test_vectors_if.py`
- `tests/unit/persistence/database/test_library_repo.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/persistence/mappers/test_library_mapper.py`
- `tests/unit/services/domain/test_library_svc_query.py`
- `tests/unit/services/domain/test_library_svc_songs.py`
- `tests/unit/services/domain/test_tagging_svc_query.py`
- `tests/unit/services/domain/test_tagging_svc_search.py`
- `tests/unit/services/test_pipeline_jobs.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in"></a>

## A song reads the same whatever file format it is stored in

Intent `20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in`, version 2

Artist, album, genre, ISRC, MusicBrainz identifiers, track numbers and the rest mean the same and have one form in Nomarr, whether the file is MP3, MP4 or a Vorbis format.

Served by:

- [Nomarr's tags use each format's native way to hold several values](curate.md#20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain)
- [A song's artists come from ARTISTS, its display artist from ARTIST](curate.md#20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs)
- [MusicBrainz IDs are read from the places Picard writes them, and only real IDs count](library.md#20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic)
- [The album artist is ALBUMARTIST when present, otherwise the first artist](curate.md#20261225-230735-the-album-artist-is-albumartist-when-present-otherwise-the-first-artist)

Proven by:

- `tests/unit/components/library/test_tag_hydration_comp.py`
- `tests/unit/components/tagging/test_isrc_source_metadata.py`
- `tests/unit/components/tagging/test_tag_normalization_comp.py`
- `tests/unit/components/tagging/test_tagging_reader_comp.py`

<a id="20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip"></a>

## A song whose hydration failed does not hold back tag writing

Intent `20261222-221213-a-song-whose-hydration-errored-does-not-hold-back-tag-writing-it-is-skip`, version 3

Tag writing waits while songs wait for hydration. A song whose hydration errored is not waiting: it would hold the library back for good. It is skipped, not written, and written like any other once it is hydrated.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](requirements.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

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

<a id="20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging"></a>

## A watched library is scanned by file events, or by a timer where events do not arrive

Specification `20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging`, version 5

Network mounts often deliver no file events, so poll mode asks for a quick scan at an interval instead. In event mode changes are collected until it has been quiet for a while, with one waiting thread and one scan per library however many events arrive. With the mode off nothing is watched, and switching it off drops what was collected.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/services/test_file_watcher_debounce.py`
- `tests/unit/services/test_file_watcher_svc.py`
- `tests/unit/services/test_pipeline_jobs.py`

<a id="20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio"></a>

## ALAC is played from a cached AAC copy

Specification `20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio`, version 5

Chrome and Firefox cannot play Apple Lossless. The copy is made on the first play, kept per version of the source file in a cache of bounded size, and can be sought like the original. Other codecs are served as they are, and a failed conversion is reported. Making room in the cache never removes a copy that is still being made.

Serves:

- [Playing a song never changes the library audio](library.md#20261224-131634-playing-a-song-never-changes-the-library-audio)

Proven by:

- `tests/unit/components/library/test_playback_audio_comp.py`
- `tests/unit/interfaces/test_song_playback.py`

<a id="20261225-230703-changing-the-root-folder-of-a-library-makes-its-next-quick-scan-check-ev"></a>

## Changing the root folder of a library makes its next quick scan check every folder

Intent `20261225-230703-changing-the-root-folder-of-a-library-makes-its-next-quick-scan-check-ev`, version 1

Changing the root folder of a library makes its next quick scan check every folder again.

Proven by:

- `tests/unit/services/domain/test_library_svc_admin.py`

<a id="20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes"></a>

## How far a song is processed is kept as independent yes/no states

Specification `20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes`, version 5

Analysed, calibrated, written, hydrated, scanned and errored change independently, and one status field would need a value for every combination. A change is checked to stay within its own state and leaves the others alone.

Serves:

- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](requirements.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/unit/components/library/test_library_song_state_comp.py`
- `tests/unit/persistence/api/test_issue_162_lifecycle_oracles.py`
- `tests/unit/persistence/api/test_library_regions_domain.py`
- `tests/unit/persistence/database/test_song_state_repo.py`

<a id="20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic"></a>

## MusicBrainz IDs are read from the places Picard writes them, and only real IDs count

Specification `20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic`, version 2

Each container has its own place for them: UFID and TXXX frames in ID3, freeform atoms in MP4, comments in Vorbis formats. A value that is not a UUID is ignored; 'Release Track Id' (the track on a release) is not the recording and is not read. All artist IDs are kept, de-duplicated; of the other IDs the first in the file wins.

Serves:

- [A song reads the same whatever file format it is stored in](library.md#20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in)
- [A song's MusicBrainz IDs come from its own file](curate.md#20261224-131634-a-song-s-musicbrainz-ids-come-from-its-own-file)

Proven by:

- `tests/unit/components/library/test_musicbrainz_ids_comp.py`

<a id="20261225-230708-nomarr-stores-what-a-file-says-and-invents-nothing"></a>

## Nomarr stores what a file says and invents nothing

Intent `20261225-230708-nomarr-stores-what-a-file-says-and-invents-nothing`, version 1

Nomarr stores what the file says and never makes up a value that is missing or malformed.

Proven by:

- `tests/unit/components/library/test_musicbrainz_ids_comp.py`
- `tests/unit/components/library/test_tag_hydration_comp.py`

<a id="20261224-131634-nothing-is-cleared-or-removed-while-work-on-it-is-still-running"></a>

## Nothing is cleared or removed while work on it is still running

Intent `20261224-131634-nothing-is-cleared-or-removed-while-work-on-it-is-still-running`, version 2

Clearing library data or deleting a library is confirmed by the user, who sees first what goes and what stays. It then stops the watchers, workers and jobs that touch it. If any of that work does not stop in time the request is refused and nothing is deleted.

Proven by:

- `tests/unit/facades/test_library_clear.py`
- `tests/unit/interfaces/web/test_library_clear_data_if.py`
- `tests/unit/interfaces/web/test_library_crud_if.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/services/test_file_watcher_svc.py`

<a id="20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file"></a>

## One unreadable entry is a failed file

Specification `20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file`, version 5

A failure that belongs to the entry (permission denied, a symlink loop, a named pipe) counts one failed file, and the other files of the folder are still found.

Serves:

- [A failure is recorded against the song, backbone or head that failed, and the rest carries on](analysis.md#20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/components/library/test_file_batch_scanner_comp.py`
- `tests/unit/components/library/test_folder_analysis_comp.py`
- `tests/unit/workflows/library/test_scan_move_detection.py`

<a id="20261221-073410-a-file-counts-as-audio-for-scanning-by-its-lower-cased-extension"></a>

## Only formats whose tags Nomarr can write count as audio

Specification `20261221-073410-a-file-counts-as-audio-for-scanning-by-its-lower-cased-extension`, version 6

AUDIO_EXTENSIONS holds MP3, M4A, MP4, FLAC, OGG and Opus. Scans and the file watcher ignore everything else, WAV, AAC, AIFF, WavPack, APE and WMA included, because a song whose tags cannot be written would wait for its file forever. The extension decides, in any letter case.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/components/infrastructure/test_path_comp.py`
- `tests/unit/helpers/test_files_helper.py`
- `tests/unit/services/test_file_watcher_svc.py`

<a id="20261221-073410-song-play-links-are-signed-per-song-and-expire"></a>

## Play links are signed with HMAC per song

Specification `20261221-073410-song-play-links-are-signed-per-song-and-expire`, version 6

The server signs the song and the expiry time with a key it makes at start, so nothing is stored and a restart ends every link; signing out or changing the password makes a new key, which ends every link too. A changed expiry or signature is refused with 403.

Serves:

- [A play link opens one song for a short time and nothing else](api.md#20261224-131634-a-play-link-opens-one-song-for-a-short-time-and-nothing-else)

Proven by:

- `tests/unit/interfaces/test_song_playback.py`

<a id="20261224-131634-playing-a-song-never-changes-the-library-audio"></a>

## Playing a song never changes the library audio

Intent `20261224-131634-playing-a-song-never-changes-the-library-audio`, version 1

Playback never modifies, replaces or removes a library audio file; anything the browser needs in another form is served from a separate copy.

Served by:

- [ALAC is played from a cached AAC copy](library.md#20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio)

<a id="20261225-230653-reconciling-the-library-never-deletes-audio-files"></a>

## Reconciling the library never deletes audio files

Intent `20261225-230653-reconciling-the-library-never-deletes-audio-files`, version 2

Reconciling the library never deletes audio files.

Serves:

- [Every library file access stays inside a configured library root, checked on the canonical path](requirements.md#20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked)

<a id="20261223-084721-per-folder-scan-progress-is-written-at-most-once-per-interval"></a>

## Scan progress is written at most once a second

Specification `20261223-084721-per-folder-scan-progress-is-written-at-most-once-per-interval`, version 2

A scan passes thousands of folders a minute and each write would touch the same row. The first and the final value are always written.

Serves:

- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)

Proven by:

- `tests/unit/components/library/test_scan_progress_throttle.py`

<a id="20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked"></a>

## Song and tag listings return every match from the library asked for, in a stable order

Intent `20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked`, version 3

A read over songs or tags is scoped to the requested library, returns every match or pages through them explicitly, and orders results the same way every time.

Serves:

- [Work over a library or a result page runs a fixed number of queries and holds one batch in memory](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Served by:

- [A search by number lists the closest values first and each song once](curate.md#20261224-131930-a-search-by-number-lists-the-closest-values-first-and-each-song-once)
- [A list that got shorter than the page shown goes back to its last page](interface.md#20261226-060352-a-list-that-got-shorter-than-the-page-shown-goes-back-to-its-last-page)

Proven by:

- `tests/characterization/pg_schema/test_next_song_in_state_pg.py`
- `tests/characterization/pg_schema/test_song_conversion_record_pg.py`
- `tests/characterization/pg_schema/test_song_search_pg.py`
- `tests/characterization/test_song_tag_literal_search_pg.py`
- `tests/unit/components/library/test_library_song_query_comp.py`
- `tests/unit/components/tagging/test_tag_stats_comp.py`
- `tests/unit/interfaces/web/test_analytics_if.py`
- `tests/unit/interfaces/web/test_playlist_import_if.py`
- `tests/unit/persistence/api/test_library_db.py`
- `tests/unit/persistence/database/test_song_repo.py`
- `tests/unit/persistence/database/test_tag_repo.py`
- `tests/unit/services/domain/test_metadata_svc.py`

<a id="20261225-230648-tags-come-back-in-a-fixed-order"></a>

## Tags come back in a fixed order

Intent `20261225-230648-tags-come-back-in-a-fixed-order`, version 1

A song's own tags read back in the order they were written. The values of a tag are listed most used first.

Proven by:

- `tests/characterization/test_song_tag_order_pg.py`
- `tests/unit/components/tagging/test_tag_query_comp.py`
- `tests/unit/persistence/database/test_tag_repo.py`

<a id="20261225-230613-the-player-goes-on-with-a-new-link-when-one-ends"></a>

## The player goes on with a new link when one ends

Intent `20261225-230613-the-player-goes-on-with-a-new-link-when-one-ends`, version 1

When a play link ends, the player then goes on from the same place with a new link, as often as needed, playing or paused as it was. A new link that fails at once means the file cannot be played, and that is said.

Serves:

- [A play link opens one song for a short time and nothing else](api.md#20261224-131634-a-play-link-opens-one-song-for-a-short-time-and-nothing-else)

Proven by:

- `ui/src/lib/player.test.tsx`

<a id="20261224-131930-the-watcher-counts-a-rename-into-place-and-ignores-reads"></a>

## The watcher counts a rename into place and ignores reads

Specification `20261224-131930-the-watcher-counts-a-rename-into-place-and-ignores-reads`, version 2

Many tools and Nomarr itself put files in place by renaming, and a scan's own reads would start the next scan.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/services/test_pipeline_jobs.py`

<a id="20261225-230804-the-watcher-starts-a-scan-only-for-audio-playlist-and-image-files"></a>

## The watcher starts a scan only for audio, playlist and image files

Specification `20261225-230804-the-watcher-starts-a-scan-only-for-audio-playlist-and-image-files`, version 1

Hidden and temporary files start nothing, and only audio, playlist and image files count.

Serves:

- [A scan only records what changed on disk; reading tags and analysis follow as separate work](library.md#20261224-131634-a-scan-only-records-what-changed-on-disk-reading-tags-and-analysis-follo)

Proven by:

- `tests/unit/services/test_file_watcher_svc.py`

<a id="20261225-230653-the-web-filesystem-browser-cannot-reach-outside-the-library-root"></a>

## The web filesystem browser cannot reach outside the library root

Intent `20261225-230653-the-web-filesystem-browser-cannot-reach-outside-the-library-root`, version 1

The web filesystem browser only lists, beneath the root, returns names relative to it, and refuses traversal and symlinks that escape; with no library configured it is an error.

Serves:

- [Every library file access stays inside a configured library root, checked on the canonical path](requirements.md#20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked)

Proven by:

- `tests/unit/components/library/test_library_root_comp.py`
- `tests/unit/helpers/test_files_helper.py`
- `tests/unit/interfaces/web/test_fs_if.py`

<a id="20261225-230718-work-stopped-for-a-clear-is-started-again-afterwards"></a>

## Work stopped for a clear is started again afterwards

Intent `20261225-230718-work-stopped-for-a-clear-is-started-again-afterwards`, version 1

What was running before starts again afterwards, also when the clear fails.

Proven by:

- `tests/unit/facades/test_library_clear.py`
