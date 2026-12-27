"""Remove the copies of a song the user chose to remove: the file, then its record.

The user decided which file to keep; this only carries out that decision, and refuses anything that
could take the kept file with it:

- the kept file must exist as a regular file and be the one the last scan saw, or nothing is removed;
- a copy that changed since the last scan is not the recording the evidence was about, so it is reported,
  not removed;
- a copy that is a symbolic link is not removed (deleting through it is how the kept file, or a file
  outside the library, would go), nor one that is the kept file under another name (a hard link, or
  the same folder mounted twice);
- a copy whose file is already gone is reported, not counted as removed; a rescan drops its record.

A removed copy's season decision (a confirmed or rejected mark) passes to the kept song when it has none of
its own, before the file goes; if that fails the file stays. Lidarr is told about the folder of each file
that is gone, as after a conversion.

Both the kept file and each copy are checked again right before its delete, by inode as well as size and time:
another program may have put a different recording there meanwhile that looks the same in the other two.

A file that cannot be deleted keeps its record. A record that cannot be removed after its file went
is reported; the next scan removes it.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

from nomarr.components.infrastructure.path_comp import build_library_path_from_input
from nomarr.components.library.file_changed_comp import changed_on_disk, file_identity, identity_of
from nomarr.components.lidarr.lidarr_notice_comp import note_converted_file
from nomarr.helpers.dataclasses.song_command_dataclass import SongRemoval
from nomarr.helpers.dto.duplicate_dto import RemovalResult
from nomarr.helpers.file_failure_helper import file_failure_text

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

_FAILURE_DEFAULT = "the file could not be deleted; see the Nomarr log"
_COPY_CHANGED = "this file changed since the last scan; scan the library first"
_KEPT_CHANGED = "the file to keep changed since the last scan; scan the library first, then remove copies"


def remove_duplicate_songs_workflow(db: Database, keep: SongIdentity, songs: Sequence[SongIdentity]) -> RemovalResult:
    """Delete each song's file and remove its record, keeping *keep*'s file.

    Raises:
        ValueError: The kept song is unknown, its file is missing, is not a regular file, is a link, or
            changed since the last scan.

    """
    kept = db.library.get_song(keep)
    kept_path = Path(kept.path) if kept is not None else None
    if kept is None or kept_path is None or kept_path.is_symlink() or not kept_path.is_file():
        msg = "The file to keep is missing or is not a regular file; rescan the library before removing copies"
        raise ValueError(msg)
    if changed_on_disk(kept_path, kept):
        raise ValueError(_KEPT_CHANGED)
    kept_stat = kept_path.stat()

    removed = 0
    failed: list[tuple[str, str]] = []
    # Copies that passed every check, with their records and the file each check saw.
    doomed: list[tuple[SongIdentity, Song, tuple[int, int, int]]] = []
    for identity in songs:
        song = db.library.get_song(identity)
        if song is None:
            continue
        path = Path(song.path)
        if not build_library_path_from_input(song.path, db).is_valid():
            failed.append((song.path, "the file is outside the library's folder"))
            continue
        if path.is_symlink():
            failed.append((song.path, "the file is a link; Nomarr does not delete through links"))
            continue
        try:
            stat = path.stat()
        except FileNotFoundError:
            failed.append((song.path, "the file is already gone; a rescan removes it from the list"))
            continue
        except OSError as exc:
            failed.append((song.path, file_failure_text(exc, _FAILURE_DEFAULT)))
            continue
        if os.path.samestat(stat, kept_stat):
            failed.append((song.path, "this is the kept file under another name"))
            continue
        if changed_on_disk(path, song):
            failed.append((song.path, _COPY_CHANGED))
            continue
        doomed.append((identity, song, identity_of(stat)))

    # The season mark lives on the record that is about to go: carry it first, so a failure keeps every file.
    try:
        db.seasonal.carry_decision(keep, [identity for identity, _song, _seen in doomed])
    except Exception:
        logger.exception("[duplicates] Could not carry the season mark of the removed copies to the kept song")
        failed.extend(
            (song.path, "its season mark could not be passed to the kept song; the file was not deleted")
            for _, song, _seen in doomed
        )
        return RemovalResult(removed=0, failed=tuple(failed))

    for identity, song, seen in doomed:
        song_path = song.path
        # The kept file must still be there at the moment of each delete, not only when we started.
        try:
            kept_now = (
                kept_path.is_file()
                and not kept_path.is_symlink()
                and file_identity(kept_path) == identity_of(kept_stat)
            )
        except OSError:
            kept_now = False
        if not kept_now:
            failed.append((song_path, "the file to keep changed or went away; nothing more was deleted"))
            continue
        try:
            if Path(song_path).is_symlink() or file_identity(Path(song_path)) != seen:
                failed.append((song_path, _COPY_CHANGED))
                continue
            Path(song_path).unlink()
        except OSError as exc:
            logger.warning("[duplicates] Could not delete %s: %s", song_path, exc)
            failed.append((song_path, file_failure_text(exc, _FAILURE_DEFAULT)))
            continue
        note_converted_file(db, song_path)  # Lidarr rescans the folder it manages; a no-op when it is off
        try:
            gone = db.library.remove_song(SongRemoval(song_identity=identity))
        except Exception:
            logger.exception("[duplicates] Deleted %s but could not remove its record", song_path)
            gone = False
        if gone:
            removed += 1
            logger.info("[duplicates] Removed duplicate %s", song_path)
        else:
            failed.append((song_path, "the file was deleted but its record stays until the next scan"))
    return RemovalResult(removed=removed, failed=tuple(failed))
