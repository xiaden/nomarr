"""Timing of the file watcher's self-repair."""

from __future__ import annotations

#: Seconds between checks that every watchable library has a live watcher. A mount that was not
#: up at startup, a dropped network share or a watcher thread that died would otherwise leave
#: the library unwatched until the next settings change. The check is one small query.
WATCHER_RESYNC_SECONDS = 60.0

#: Seconds before a watcher scan that was refused (a scan or tag write already running) is tried
#: again. Long enough that a tag write lasting hours is not retried every debounce period,
#: short enough that new files are picked up soon after the other work ends.
WATCHER_CONFLICT_RETRY_SECONDS = 30.0
