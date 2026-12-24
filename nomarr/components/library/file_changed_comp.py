"""Whether a song's file is still the one the last scan saw."""

from __future__ import annotations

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
