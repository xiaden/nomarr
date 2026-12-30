"""File batch scanner component for library scanning.

Scans a single folder and returns batch-ready file data for DB upsert.
Pass 1 of the two-pass scan: fast disk walk only — no metadata extraction.
Audio tag extraction is handled by the background tag extraction worker.
"""

import logging
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from nomarr.components.infrastructure.path_comp import build_library_path_in_library
from nomarr.helpers.files_helper import is_audio_file, is_unfinished_conversion
from nomarr.helpers.fs_contract import canonicalize, classify_os_error
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Mapping

    from nomarr.components.library.song_query_types import StateTaggedSong
    from nomarr.helpers.dataclasses.library_dataclass import Library

logger = logging.getLogger(__name__)

# Per-file stat failure kinds that indicate the folder's whole medium/storage is
# unavailable. They re-raise OSError (#164 contract): the caller must treat the
# folder as unreconciled, never as an authoritative listing. Every other kind is
# an isolated per-file failure that keeps the folder reconciled.
_MOUNT_LEVEL_KINDS = frozenset({"storage_unavailable", "unconfirmed_missing", "transient_io"})


# Component-local DTOs (not promoted to helpers/dto)
@dataclass
class FileBatchResult:
    """Result of scanning a single folder."""

    file_entries: list[dict[str, Any]]  # Ready for DB upsert (no state fields)
    discovered_paths: set[str]  # All paths found
    new_file_paths: set[str]  # Paths that are new (not in existing_files)
    stats: dict[str, int]  # files_updated, files_failed, files_skipped
    warnings: list[str]
    # Raw ``os.listdir`` names for this folder (audio, non-audio and failed names
    # alike). Key presence is the absence witness's reconciliation authority.
    enumerated_entries: set[str] = field(default_factory=set)


def scan_folder_files(
    folder_path: Path,
    library_root: Path,
    existing_files: Mapping[str, StateTaggedSong],
    library: Library,
) -> FileBatchResult:
    """Scan all files in a single folder and return batch-ready data.

    Pass 1 of the two-pass scan: fast disk walk only. No audio tag extraction.
    The background tag extraction worker handles Pass 2.

    Args:
        folder_path: Absolute folder path to scan
        library_root: Library root for normalization
        existing_files: Physical path → typed ``StateTaggedSong`` carrier for files
            the database already knows about. Only the carrier's prior
            ``modified_time`` and ``file_size`` are consulted; no row, raw
            document, or integer identity crosses this boundary.
        library: The library being scanned. Its name and root validate every file in
            the folder, so no database read happens per file.

    Returns:
        FileBatchResult with file entries ready for upsert. A folder that is
        readable but contains no audio files yields a successful empty result.

    Raises:
        OSError: When the folder's contents cannot be authoritatively enumerated
            because the directory read (``os.listdir``) fails, or when a per-entry
            ``os.stat`` fails with a mount/storage-level kind (``storage_unavailable``,
            ``unconfirmed_missing``, ``transient_io``). Callers must treat the folder
            as unreconciled for that scan: it is not recorded as reconciled, its
            folder cache state is not updated, and its persisted rows are excluded
            from missing-file cleanup.

    """
    file_entries: list[dict[str, Any]] = []
    discovered_paths: set[str] = set()
    new_file_paths: set[str] = set()
    stats: dict[str, int] = {"files_updated": 0, "files_failed": 0, "files_skipped": 0}
    warnings: list[str] = []

    # Get audio files in this folder (non-recursive). An OSError raised by the
    # directory read (os.listdir) means the folder's contents could not be
    # authoritatively enumerated. It propagates to the caller so the folder is
    # treated as unreconciled rather than as an authoritative empty folder.
    # (The per-file OSError handler inside the loop below is a different contract
    # and stays.)
    filenames = os.listdir(str(folder_path))
    # The names that count as present. An unfinished conversion does not, so a song an earlier
    # scan stored for one is removed like any other whose file is gone.
    enumerated_entries = {name for name in filenames if not is_unfinished_conversion(name)}

    # Enumerate audio entries with a single reusable metadata stat per entry. A
    # per-file stat failure is classified: mount/storage-level kinds re-raise so
    # the caller treats the folder as unreconciled (#164); every other kind is an
    # isolated per-file failure that leaves the entry's name witnessed and the
    # folder reconciled. A non-regular entry is likewise a per-file failure.
    files: list[tuple[str, os.stat_result]] = []
    for name in filenames:
        if not is_audio_file(name):
            continue
        entry_path = os.path.join(str(folder_path), name)
        try:
            entry_stat = os.stat(entry_path)
        except OSError as e:
            if classify_os_error(e) in _MOUNT_LEVEL_KINDS:
                raise
            logger.warning("Failed to stat %s: %s", entry_path, e)
            stats["files_failed"] += 1
            warnings.append(f"Scan failed: {entry_path} - {str(e)[:100]}")
            continue
        if stat.S_ISDIR(entry_stat.st_mode):
            # A folder whose name ends like audio (an artist called "cafe.mp3"): the
            # folder walk scans it on its own; it is not a failed file.
            continue
        if not stat.S_ISREG(entry_stat.st_mode):
            logger.warning("Not a regular file: %s", entry_path)
            stats["files_failed"] += 1
            warnings.append(f"Scan failed: {entry_path} - not a regular file")
            continue
        files.append((entry_path, entry_stat))

    # Canonicalise the library root once for the whole folder. A failure is left to
    # each file, which reports it as its own filesystem fact.
    canonical_root: Path | None
    try:
        canonical_root = canonicalize(library.root_path, strict=False) if files else None
    except OSError:
        canonical_root = None

    # Process each file
    for file_path, file_stat in files:
        try:
            # Validate path
            library_path = build_library_path_in_library(
                file_path, library.name, library.root_path, canonical_root=canonical_root
            )
            if not library_path.is_valid():
                warnings.append(f"Invalid path: {file_path} - {library_path.reason}")
                stats["files_failed"] += 1
                continue

            file_path_str = str(library_path.absolute)

            # Compute normalized_path: POSIX-style relative to library root
            try:
                normalized_path = _compute_normalized_path(Path(file_path_str), library_root)
            except ValueError:
                warning = f"File outside library root: {file_path_str}"
                warnings.append(warning)
                logger.warning(warning)
                stats["files_failed"] += 1
                continue

            discovered_paths.add(file_path_str)

            # Check if the database already knows this file; the metadata stat was
            # taken once during enumeration and is reused here.
            existing_file = existing_files.get(file_path_str)
            modified_time = int(file_stat.st_mtime * 1000)
            file_size = file_stat.st_size

            # Skip unchanged files: a file is unchanged only when BOTH the prior
            # modified_time and file_size match the on-disk values. Size is part of
            # the change signal because a rewrite can preserve mtime (same-second or
            # mtime-preserving edits), and a size-only change is still a content
            # change that must follow modified-file invalidation.
            if (
                existing_file is not None
                and existing_file.candidate.song.modified_time == modified_time
                and existing_file.candidate.song.file_size == file_size
            ):
                stats["files_skipped"] += 1
                continue

            # Prepare batch entry — pure file data, no state fields, no metadata
            # No library_id is stuffed into the batch entry: the library scope is
            # carried by the ``library`` argument to ``upsert_scanned_files``, and
            # ``_upsert_batch`` strips any library_id key from persisted docs anyway.
            file_entry = {
                "path": file_path_str,
                "normalized_path": normalized_path,
                "file_size": file_size,
                "modified_time": modified_time,
                "scanned_at": now_ms().value,
            }
            file_entries.append(file_entry)

            # Track new files and updated files
            if existing_file is None:
                new_file_paths.add(file_path_str)
            else:
                stats["files_updated"] += 1

        except OSError as e:
            logger.exception("Failed to process %s: %s", file_path, e)
            stats["files_failed"] += 1
            warnings.append(f"Scan failed: {file_path} - {str(e)[:100]}")
            continue

    return FileBatchResult(
        file_entries=file_entries,
        discovered_paths=discovered_paths,
        new_file_paths=new_file_paths,
        stats=stats,
        warnings=warnings,
        enumerated_entries=enumerated_entries,
    )


# Helper function (component-private)
def _compute_normalized_path(absolute_path: Path, library_root: Path) -> str:
    """Compute normalized POSIX-style path relative to library root.

    Args:
        absolute_path: Absolute file path
        library_root: Absolute library root path

    Returns:
        POSIX-style relative path (e.g., "Rock/Beatles/track.mp3")

    Raises:
        ValueError: If absolute_path is not under library_root

    """
    relative = absolute_path.relative_to(library_root)
    return relative.as_posix()
