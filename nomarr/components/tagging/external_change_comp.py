"""Files another app changed after Nomarr read them, and what their fingerprint said.

A pending tag write finds the file's modified time no longer matching Nomarr's
record (Lidarr retagging, a tag editor). The writer then fingerprints the audio
to tell "same song, other tags" from "replaced file", which costs a full decode.
Without a decision (overwrite "none") it writes nothing, so the next write run
would decode the same file again, every run.

This remembers each verdict against the file's modified time and size when it
was checked: the same file is not decoded again until it changes, and the count
of files waiting on a decision can be shown (Curate). Held in memory: after a
restart the next write run checks each file once more.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.library_dto import RecoveryEvidence


class ExternalChanges:
    """Fingerprint verdicts for externally changed files, keyed by the file's state when checked."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seen: dict[SongIdentity, tuple[int, int, RecoveryEvidence]] = {}

    def verdict(self, song: SongIdentity, modified_ms: int, size: int) -> RecoveryEvidence | None:
        """The verdict for *song* if its file is unchanged since it was checked."""
        with self._lock:
            seen = self._seen.get(song)
        if seen is None or seen[:2] != (modified_ms, size):
            return None
        return seen[2]

    def remember(self, song: SongIdentity, modified_ms: int, size: int, verdict: RecoveryEvidence) -> None:
        with self._lock:
            self._seen[song] = (modified_ms, size, verdict)

    def forget(self, song: SongIdentity) -> None:
        """The file was written or its change resolved."""
        with self._lock:
            self._seen.pop(song, None)

    def clear(self) -> None:
        with self._lock:
            self._seen.clear()

    def count(self) -> int:
        """Files waiting on a decision (changed by another app, not yet written)."""
        with self._lock:
            return len(self._seen)


EXTERNAL_CHANGES = ExternalChanges()
