"""Fixed bounds of the optional Lidarr connection."""

from __future__ import annotations

#: Seconds a plain Lidarr call (status, artists, a command) may take before it counts as unreachable.
LIDARR_CALL_TIMEOUT_S = 30

#: Seconds an interactive release search may take: Lidarr queries every indexer before it answers.
LIDARR_SEARCH_TIMEOUT_S = 180

#: Seconds to wait between two album searches, so a batch does not hammer the indexers.
LIDARR_SEARCH_PAUSE_S = 15

#: Most albums one re-acquire request may name.
LIDARR_REACQUIRE_MAX_ALBUMS = 500

#: Most records read from Lidarr's download queue in one call.
LIDARR_QUEUE_PAGE = 1000

#: Seconds between looks at the queue of folder notices.
LIDARR_NOTICE_POLL_S = 30

#: Folders sent to Lidarr in one rescan command.
LIDARR_NOTICE_BATCH = 50

#: Seconds before a failed notice is tried again: the first retry, doubling each time up to the cap.
LIDARR_NOTICE_RETRY_S = 60
LIDARR_NOTICE_RETRY_MAX_S = 3600

#: Doublings counted when working out a retry wait; past this the wait is at its cap anyway, and the power stays small.
LIDARR_NOTICE_MAX_DOUBLINGS = 20

#: Most queued notices the connection holds; further folders are dropped with a warning (Lidarr has been away for days).
LIDARR_NOTICE_MAX_QUEUED = 100_000

#: Lidarr's qualities that count as lossless when picking a release to grab.
LIDARR_LOSSLESS_QUALITIES = frozenset({"FLAC", "FLAC 24bit", "ALAC", "ALAC 24bit"})

#: Qualities whose size gives a release's playing time away, with their bits per second, the most exact last.
LIDARR_MP3_BITRATES = (("MP3-128", 128_000), ("MP3-320", 320_000))

#: Seconds a release may run longer or shorter than the edition on disk and still be it. Measured 2026-12-24 on
#: 44 albums: the right edition was within 19 s, and the nearest wrong release 42 s off.
LIDARR_LENGTH_TOLERANCE_S = 20

#: Seconds a file may run longer or shorter than the song Lidarr takes it for. Measured 2026-12-24 on 63 folders:
#: 116 right guesses were within 2.2 s; the wrong ones of another title were mostly further off.
LIDARR_SONG_LENGTH_TOLERANCE_S = 5

#: Rejections a deliberate grab overrides (the profile does not allow upgrades while files exist);
#: any other rejection rules a release out.
LIDARR_OVERRIDABLE_REJECTIONS = (
    "Existing files and the Quality profile does not allow upgrades",
    "Existing files on disk",
)

#: Rejections that mean the release is not the album that was asked for.
LIDARR_OTHER_ALBUM_REJECTIONS = ("Unable to parse albums from release name", "Unknown Artist", "Wrong album")

#: Top folders that hold many artists' songs, so their name is no artist to add (casefolded).
LIDARR_SHARED_FOLDERS = frozenset(
    {"compilations", "various artists", "various", "soundtrack", "soundtracks", "unknown artist", "unknown"}
)

#: Seconds between two artist lookups or adds: each makes Lidarr ask its metadata server.
LIDARR_ARTIST_PAUSE_S = 2

#: Tries of one artist lookup (the metadata server is often briefly busy), and the seconds between them.
LIDARR_LOOKUP_TRIES = 3
LIDARR_LOOKUP_RETRY_S = 10

#: Seconds between looks at songs waiting for Lidarr to scan a new artist's folder.
LIDARR_WAITING_POLL_S = 120

#: The kind of entry in Lidarr's history that says a track file was put in place.
LIDARR_EVENT_FILE_IMPORTED = 3

#: Seconds an album sent to download has to be missing from Lidarr's queue, without an import, to count as dropped.
#: Lidarr's queue is also empty for a while after a restart, and an import takes a moment to reach the files.
LIDARR_DROPPED_AFTER_S = 3600

#: Albums in Lidarr's download queue at which the line waits; a song sent by hand does not wait for it.
LIDARR_MAX_DOWNLOADS = 40

#: Seconds before the line tries again when Lidarr is full, away, or unable to search.
LIDARR_HOLD_S = 60

#: Seconds before the line tries again when Lidarr's searches find nothing at all: someone has to repair an
#: indexer or its login, and every try costs several searches.
LIDARR_BLIND_HOLD_S = 900

#: Artists whose biggest album is searched to tell "nothing for this album" from "searches find nothing".
LIDARR_CONTROL_ARTISTS = 3

#: Seconds Lidarr's list of artists is reused while the line is worked off (thousands of artists make it slow to read).
LIDARR_CATALOG_KEEP_S = 900

#: Latest outcomes returned with the state of the line.
LIDARR_RECENT_REQUESTS = 200

#: Outcomes of a re-acquire request, as stored and shown.
REQUEST_NEXT = "next"  # sent by hand: before everything else in line
REQUEST_SCANNED = "scanned"  # Lidarr has scanned the new artist's folder; to be searched without adding again
REQUEST_IN_LINE = "in_line"  # sent with a whole list
REQUEST_SEARCHING = "searching"
REQUEST_GRABBED = "grabbed"
REQUEST_QUEUED = "queued"
REQUEST_ARRIVED = "arrived"  # Lidarr replaced the file; the next scan takes it in and ends the request
REQUEST_DROPPED = "dropped"  # sent to download, but Lidarr has it no longer and has not imported it
REQUEST_NO_LOSSLESS = "no_lossless"
REQUEST_OTHER_EDITION = "other_edition"  # lossless releases, but none as long as the edition on disk
REQUEST_NOT_IN_LIDARR = "not_in_lidarr"
REQUEST_ARTIST_ADDED = "artist_added"  # waiting for Lidarr to scan the new artist's folder
REQUEST_MATCHED = "matched"  # Lidarr was told its guess for the file is right; waiting for it to take that in
REQUEST_CHANGED = "changed"  # the file is no longer the one Nomarr scanned: probably replaced already
REQUEST_FAILED = "failed"
REQUEST_TAKEN_IN = "taken_in"  # the old file is gone; kept until every song in the folder has a source record

#: Requests waiting for their turn, in the order they are taken.
REQUESTS_WAITING = (REQUEST_NEXT, REQUEST_SCANNED, REQUEST_IN_LINE)

#: Outcomes after which a song can be sent again (as can a song never sent).
REQUESTS_SENDABLE = (
    REQUEST_FAILED,
    REQUEST_DROPPED,
    REQUEST_NO_LOSSLESS,
    REQUEST_OTHER_EDITION,
    REQUEST_NOT_IN_LIDARR,
    REQUEST_CHANGED,
    REQUEST_TAKEN_IN,
)

#: Outcomes of a song sent with success: its album is on its way, or here.
REQUESTS_SENT = (REQUEST_GRABBED, REQUEST_ARRIVED)

#: Outcomes that show the download reached the folder, so what the next measurement finds there is Lidarr's copy.
REQUESTS_DELIVERED = (REQUEST_ARRIVED, REQUEST_TAKEN_IN)

#: Outcomes a song keeps when its album is sent again by hand: it is already downloading or being dealt with.
REQUESTS_KEPT_WHEN_SENT = (
    REQUEST_GRABBED,
    REQUEST_QUEUED,
    REQUEST_ARRIVED,
    REQUEST_SEARCHING,
    REQUEST_ARTIST_ADDED,
    REQUEST_MATCHED,
)
