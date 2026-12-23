"""Fixed bounds of the optional Lidarr connection."""

from __future__ import annotations

#: Seconds a plain Lidarr call (status, artists, a command) may take before it counts as unreachable.
LIDARR_CALL_TIMEOUT_S = 30

#: Seconds an interactive release search may take: Lidarr queries every indexer before it answers.
LIDARR_SEARCH_TIMEOUT_S = 180

#: Seconds to wait between two album searches, so a batch does not hammer the indexers.
LIDARR_SEARCH_PAUSE_S = 15

#: Most songs one re-acquire request may name.
LIDARR_REACQUIRE_MAX_SONGS = 500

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

#: Rejections a deliberate grab overrides (the profile does not allow upgrades while files exist);
#: any other rejection rules a release out.
LIDARR_OVERRIDABLE_REJECTIONS = (
    "Existing files and the Quality profile does not allow upgrades",
    "Existing files on disk",
)

#: Outcomes of a re-acquire request, as stored and shown.
REQUEST_SEARCHING = "searching"
REQUEST_GRABBED = "grabbed"
REQUEST_QUEUED = "queued"
REQUEST_NO_LOSSLESS = "no_lossless"
REQUEST_NOT_IN_LIDARR = "not_in_lidarr"
REQUEST_FAILED = "failed"
