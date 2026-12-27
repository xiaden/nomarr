"""Whether a song's file is still the one the last scan saw."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from nomarr.helpers.dataclasses.song_dataclass import Song


def changed_on_disk(path: Path, song: Song) -> bool:
    """Whether the file is gone or differs from the database's record (a scan should see it first)."""
    try:
        stat = path.stat()
    except OSError:
        return True
    return stat.st_size != song.file_size or int(stat.st_mtime * 1000) != song.modified_time


def file_identity(path: Path) -> tuple[int, int, int]:
    """What changes when another program edits or replaces the file: mtime (ns), size and inode."""
    return identity_of(os.stat(path))


def identity_of(stat: os.stat_result) -> tuple[int, int, int]:
    """:func:`file_identity` of a file whose stat was already read."""
    return stat.st_mtime_ns, stat.st_size, stat.st_ino
