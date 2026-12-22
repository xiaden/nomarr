"""File and folder scan operations for library scans.

Extracted from scan_lifecycle_comp — owns file-batch upsert, folder
cache management and deleted-file cleanup.

Folder cache upsert, stale cleanup, and file-batch operations use the
``Library`` natural scope and ``LibraryFolder`` values. Storage ids remain
persistence-private.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_song_query_comp import (
    list_songs,
)
from nomarr.components.library.library_song_state_comp import (
    library_has_tagged_files,
)
from nomarr.helpers.constants.db_batches import SONG_INSERT_BATCH
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryFolder
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongRemoval,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.exceptions import DatabaseStateError
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from nomarr.components.library.song_query_types import HydratedSong
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Folder cache
# ---------------------------------------------------------------------------


def _folder_value(
    folder_path: str,
    mtime: int,
    file_count: int,
) -> LibraryFolder:
    """Build the folder-cache value persisted for quick scans."""
    return LibraryFolder(
        path=folder_path,
        mtime=mtime,
        file_count=file_count,
        last_scanned_at=now_ms().value,
    )


# ---------------------------------------------------------------------------
# Batch upsert
# ---------------------------------------------------------------------------


def _library_identity(library: Library) -> LibraryIdentity:
    if library.library_uuid is None:
        raise ValueError(f"Library {library.name!r} has no library_uuid")
    return LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)


def _upsert_batch(db: Database, library: Library, file_docs: list[dict[str, Any]]) -> list[SongIdentity]:
    """Batch-upsert scanned files, ``SONG_INSERT_BATCH`` songs per atomic batch intent.

    Builds one :class:`SongUpsertInput` command per input document and calls
    ``db.library.add_songs_to_library_batch`` once per ``SONG_INSERT_BATCH``
    commands, so no batch holds its row locks past the load limit. State
    initialization for genuinely new rows is create-only and owned by
    persistence; this component neither reads nor repairs song state. Returns a
    :class:`SongIdentity` list in the same order as ``file_docs``.

    """
    if not file_docs:
        return []
    identity = _library_identity(library)
    commands = [
        SongUpsertInput(
            library=identity,
            path=str(doc["path"]),
            scan=SongScanUpdate(
                normalized_path=str(doc.get("normalized_path", doc["path"])),
                file_size=int(doc.get("file_size", 0)),
                modified_time=int(doc.get("modified_time", 0)),
                duration_seconds=doc.get("duration_seconds"),
                is_valid=bool(doc.get("is_valid", True)),
            ),
            last_tagged_at=doc.get("last_tagged_at"),
        )
        for doc in file_docs
    ]
    identities: list[SongIdentity] = []
    for start in range(0, len(commands), SONG_INSERT_BATCH):
        identities.extend(db.library.add_songs_to_library_batch(commands[start : start + SONG_INSERT_BATCH]))
    return identities


# ---------------------------------------------------------------------------
# File snapshots
# ---------------------------------------------------------------------------


_SNAPSHOT_LIMIT = 1_000_000


def snapshot_existing_files(
    db: Database,
    library: Library,
) -> tuple[dict[str, HydratedSong], bool]:
    """Load the pre-scan snapshot of existing library files.

    Args:
        db: Persistence facade.
        library: Natural library scope to snapshot.

    Returns:
        A ``(existing_files, has_tagged_files)`` tuple. ``existing_files`` maps
        each existing file's physical ``path`` to its ``HydratedSong`` carrier
        (semantic ``Song`` plus derived metadata), not a row or raw document.
        ``has_tagged_files`` reports whether the library already has tagged
        files.

    """
    songs, total = list_songs(db, library=library, limit=_SNAPSHOT_LIMIT, offset=0)
    if total > len(songs):
        # A partial snapshot would make the songs left out look new; refuse rather than guess.
        msg = f"Library has {total} songs; a scan snapshot holds at most {_SNAPSHOT_LIMIT}"
        raise RuntimeError(msg)
    existing_files_dict: dict[str, HydratedSong] = {f.song.path: f for f in songs}
    has_tagged_files = library_has_tagged_files(db, library)
    return existing_files_dict, has_tagged_files


# ---------------------------------------------------------------------------
# Batch file operations
# ---------------------------------------------------------------------------


def upsert_scanned_files(
    db: Database,
    library: Library,
    file_entries: list[dict[str, Any]],
) -> list[SongIdentity]:
    """Batch-upsert scanned files; new songs get their initial state, known songs keep theirs.

    Args:
        db: Persistence facade.
        library: Natural library scope being scanned.
        file_entries: Scan entry documents, one per discovered file, keyed by
            ``path``/``normalized_path`` plus scan metadata.

    Returns:
        One semantic ``SongIdentity`` locator per accepted entry, in input
        order; no generated or integer song id crosses this boundary.

    """
    return _upsert_batch(db, library, file_entries)


def remove_deleted_files(db: Database, library: Library, paths: list[str]) -> int:
    """Bulk-delete files that are no longer on disk.

    Paths are resolved within the scanning library.  Relative paths can be
    shared by multiple libraries, so an unscoped lookup could delete another
    library's song.

    Returns the number of files deleted.

    Raises:
        ValueError: If ``library`` has no ``library_uuid`` to build a locator.

    """
    library_identity = _library_identity(library)
    removed = 0
    for path in paths:
        song = db.library.get_song_by_path(path, library)
        if song is None:
            continue
        command = SongRemoval(
            song_identity=SongIdentity(library=library_identity, normalized_path=song.normalized_path),
        )
        if db.library.remove_song(command):
            removed += 1
    return removed


def get_cached_folders(
    db: Database,
    library: Library,
) -> dict[str, LibraryFolder]:
    """Load all cached folder records for a library, keyed by relative path."""
    folders = db.library.list_folders_for_library(library)
    return {folder.path: folder for folder in folders}


def save_folder_record(
    db: Database,
    library: Library,
    rel_path: str,
    mtime: int,
    file_count: int,
) -> None:
    """Upsert a folder cache record matched by its library-scoped path.

    The library root (``rel_path == ""``) has no cache record: folder records need a
    path, and the root's few loose files are cheap to list on every scan. Its files are
    still scanned and the root still counts as reconciled.
    """
    if not rel_path:
        return
    # One indexed path lookup per folder, not a reload of the whole cache (#180).
    db.library.save_library_folder(library, _folder_value(rel_path, mtime, file_count))


def keep_folder_cache_after_own_writes(
    db: Database,
    library: Library,
    rel_path: str,
    before: tuple[int, int] | None,
    after: tuple[int, int] | None,
) -> bool:
    """Carry a folder's cache over Nomarr's own tag writes, so a quick scan still skips it.

    A tag write replaces files by rename, which moves the folder's mtime. ``before`` and
    ``after`` are ``(mtime_ms, audio_file_count)`` read just before the first and just
    after the last write in the folder. The cache moves to ``after`` only when it still
    holds ``before`` (nothing changed the folder since it was cached) and the audio file
    count is unchanged; otherwise it is left alone and the next scan reads the folder.
    """
    if not rel_path or before is None or after is None or before[1] != after[1] or before[0] == after[0]:
        return False
    return db.library.advance_folder_mtime(
        library, rel_path, expected_mtime=before[0], file_count=before[1], new_mtime=after[0]
    )


def cleanup_stale_folders(
    db: Database,
    library: Library,
    existing_folder_rel_paths: set[str],
) -> None:
    """Delete folder cache records that no longer exist on disk."""
    try:
        cached_folders = get_cached_folders(db, library)
        stale_paths = [rel_path for rel_path in cached_folders if rel_path not in existing_folder_rel_paths]
        for stale_path in stale_paths:
            db.library.remove_library_folder(library, stale_path)
    except DatabaseStateError as e:
        logger.warning("[scan] Failed to clean up folder records: %s", e)
